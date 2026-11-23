import csv
import hashlib
import json
from datetime import date, datetime
from pathlib import Path

from freezeplan import simulate
from freezeplan.checks import freeze_days, review, span_text, spans
from freezeplan.cli import OUTPUTS, run
from freezeplan.model import load, status, tier

SETTINGS = {"organisation": "Test", "review": "2026-11-30 09:00", "freeze_start": "2026-12-18 18:00", "freeze_end": "2026-12-23 08:00",
            "holidays": ["2026-12-20"]}
DAYS = ["2026-12-18", "2026-12-19", "2026-12-20", "2026-12-21", "2026-12-22"]


def write(folder: Path, services, people, rota, leave=None, changes=None, settings=None) -> Path:
    folder.mkdir(parents=True, exist_ok=True)
    files = (("services.csv", ["Service", "Tier", "Team", "Runbook", "RunbookReviewed", "Vendor", "VendorSupport", "VendorClosed"], services),
             ("people.csv", ["Person", "Team", "PhoneOnFile", "RemoteAccessTested", "Approver"], people),
             ("rota.csv", ["Date", "Team", "Primary", "Secondary"], rota),
             ("leave.csv", ["Person", "Start", "End"], leave or []),
             ("changes.csv", ["Change", "Title", "Service", "Planned", "Status", "Exception"], changes or []))
    for name, header, rows in files:
        with (folder / name).open("w", newline="", encoding="utf-8") as fh:
            w = csv.writer(fh)
            w.writerow(header)
            w.writerows(rows)
    (folder / "settings.json").write_text(json.dumps({**SETTINGS, **(settings or {})}))
    return folder


SVC = [["Email", "critical", "Ops", "wiki/email", "2026-10-01", "", "", ""]]
PEOPLE = [["Ann", "Ops", "yes", "2026-11-20", "no"], ["Bob", "Ops", "yes", "2026-11-20", "no"], ["Cat", "Ops", "yes", "2026-11-20", "no"],
          ["Boss", "Mgmt", "yes", "2026-11-20", "yes"]]


def rota(pairs=None):
    pairs = pairs or {}
    base = [("Ann", "Bob"), ("Ann", "Bob"), ("Bob", "Cat"), ("Cat", "Ann"), ("Cat", "Ann")]
    return [[dd, "Ops", *pairs.get(dd, base[i])] for i, dd in enumerate(DAYS)]


def codes(folder):
    d = load(folder)
    rv = review(d)
    return d, rv, {f.code for f in rv.findings}


def test_parsers_and_days():
    assert tier("Tier 1") == "critical" and tier("P2") == "high" and tier("") == "normal"
    assert status("Awaiting CAB") == "pending" and status("Scheduled") == "approved" and status("Withdrawn") == "cancelled" and status("New") == "draft"
    assert [str(x) for x in freeze_days(datetime(2026, 12, 18, 18), datetime(2026, 12, 23, 8))] == DAYS          # ends at 08:00: the 23rd does not count
    assert len(freeze_days(datetime(2026, 12, 18, 18), datetime(2026, 12, 23, 18))) == 6
    assert spans([date(2026, 12, 1), date(2026, 12, 2), date(2026, 12, 5)]) == [(date(2026, 12, 1), date(2026, 12, 2)), (date(2026, 12, 5), date(2026, 12, 5))]
    assert span_text([date(2026, 12, 31), date(2027, 1, 1)]) == "Thu 31 Dec–Fri 01 Jan"


def test_a_good_rota_has_no_findings(tmp_path):
    d, rv, c = codes(write(tmp_path, SVC, PEOPLE, rota()))
    assert c == set() and rv.score == 100.0 and rv.status == "GREEN" and not rv.before and len(rv.coverage) == 5


def test_rota_in_blocks_is_expanded(tmp_path):
    f = write(tmp_path, SVC, PEOPLE, [])
    (f / "rota.csv").write_text("Start;End;Team;Primary;Secondary\n2026-12-18;2026-12-19;Ops;Ann;Bob\n2026-12-20;2026-12-22;Ops;Bob;Cat\n", encoding="utf-8")
    d, rv, c = codes(f)
    assert len(d.rota) == 5 and d.sources["rota.csv"] == 2 and c == set()


def test_gap_and_no_backup(tmp_path):
    f = write(tmp_path, SVC, PEOPLE, rota({"2026-12-19": ("", "Bob"), "2026-12-20": ("Bob", "")}))
    d, rv, c = codes(f)
    gap = next(x for x in rv.findings if x.code == "GAP")
    nob = next(x for x in rv.findings if x.code == "NO-BACKUP")
    assert gap.severity == "RED" and "Sat 19 Dec" in gap.text and nob.severity == "RED" and "holidays included" in nob.text
    assert rv.score == 80.0 and rv.status == "RED"


def test_on_leave_and_same_person(tmp_path):
    f = write(tmp_path, SVC, PEOPLE, rota({"2026-12-22": ("Cat", "Cat")}), leave=[["Ann", "2026-12-18", "2026-12-19"]])
    d, rv, c = codes(f)
    lv = next(x for x in rv.findings if x.code == "ON-LEAVE")
    assert lv.subject == "Ann" and "Fri 18–Sat 19 Dec" in lv.text and "SAME-PERSON" in c and rv.score == 70.0


def test_team_without_a_rota_and_unknown_person(tmp_path):
    svc = SVC + [["Docs", "high", "Records", "wiki/docs", "2026-10-01", "", "", ""]]
    d, rv, c = codes(write(tmp_path, svc, PEOPLE, rota({"2026-12-22": ("Cat", "Zed")})))
    assert {"UNCOVERED-TEAM", "UNKNOWN-PERSON"} <= c
    assert next(t for t in rv.teams if t["team"] == "Records")["coverage"] == 0.0


def test_overload_holidays_contact_and_access(tmp_path):
    ppl = [["Ann", "Ops", "no", "2026-05-01", "no"], ["Bob", "Ops", "yes", "", "no"], ["Boss", "Mgmt", "yes", "2026-11-20", "yes"]]
    f = write(tmp_path, SVC, ppl, [[dd, "Ops", "Ann", "Bob"] for dd in DAYS], settings={"max_consecutive": 3, "holidays": ["2026-12-19", "2026-12-20"]})
    d, rv, c = codes(f)
    assert {"OVERLOAD", "HOLIDAYS", "CONTACT", "ACCESS"} <= c
    acc = {x.subject: x.text for x in rv.findings if x.code == "ACCESS"}
    assert "last tested 01 May 2026" in acc["Ann"] and "never tested" in acc["Bob"]
    assert rv.load[0]["person"] == "Ann" and rv.load[0]["longest_run"] == 5


def test_no_emergency_approver(tmp_path):
    f = write(tmp_path, SVC, PEOPLE, rota(), leave=[["Boss", "2026-12-20", "2026-12-21"]])
    d, rv, c = codes(f)
    ap = next(x for x in rv.findings if x.code == "NO-APPROVER")
    assert ap.severity == "RED" and "Sun 20–Mon 21 Dec" in ap.text and sum(1 for a in rv.approvers if not a["count"]) == 2


def test_changes_inside_before_and_on_the_eve(tmp_path):
    ch = [["C1", "Firewall", "Email", "2026-12-19 20:00", "Approved", "no"],
          ["C2", "Cert", "Email", "2026-12-20 07:00", "Approved", "yes"],
          ["C3", "Patch", "Email", "2026-12-04 21:00", "Awaiting CAB", "no"],
          ["C4", "Upgrade", "Email", "2026-12-17 21:00", "Approved", "no"],
          ["C5", "Old", "Email", "2026-12-15 21:00", "Draft", "no"],
          ["C6", "DNS", "Name resolution", "2026-12-10 21:00", "Approved", "no"],
          ["C7", "Gone", "Email", "2026-12-19 20:00", "Cancelled", "no"]]
    d, rv, c = codes(write(tmp_path, SVC, PEOPLE, rota(), changes=ch))
    v = {x["change"]: x["verdict"] for x in rv.changes}
    assert v == {"C1": "in the freeze", "C2": "freeze exception", "C3": "not approved", "C4": "eve of the freeze", "C5": "not approved", "C6": "ok", "C7": "cancelled"}
    by = {x.subject: x.code for x in rv.findings if x.area == "changes"}
    assert by == {"C1": "IN-FREEZE", "C3": "PENDING", "C4": "EVE", "C6": "UNKNOWN-SERVICE"}       # C5 is more than ten days away
    assert next(x for x in rv.findings if x.code == "PENDING").due == datetime(2026, 12, 2, 12)


def test_runbook_and_vendor(tmp_path):
    svc = [["Email", "critical", "Ops", "", "", "", "", ""], ["Core", "critical", "Ops", "wiki/core", "2024-01-01", "Litware", "business hours", "2026-12-21"],
           ["Wiki", "normal", "Ops", "", "", "", "", ""]]
    d, rv, c = codes(write(tmp_path, svc, PEOPLE, rota()))
    rb = {x.subject: x.text for x in rv.findings if x.code == "RUNBOOK"}
    assert set(rb) == {"Email", "Core"} and "no runbook" in rb["Email"] and "Jan 2024" in rb["Core"]
    vd = next(x for x in rv.findings if x.code == "VENDOR")
    assert "3 days" in vd.text and "Mon 21 Dec" in vd.text


def test_other_column_names_and_semicolons(tmp_path):
    tmp_path.mkdir(exist_ok=True)
    (tmp_path / "services.csv").write_text("Name;Criticality;Assignment group;Procedure\nEmail;Tier 1;Ops;wiki/email\n", encoding="utf-8")
    (tmp_path / "people.csv").write_text("Engineer;Group;Mobile;VPN tested;ECAB\nAnn;Ops;600111222;2026-11-01;\nBob;Ops;600333444;2026-11-01;\n"
                                         "Boss;Mgmt;600555666;2026-11-01;yes\n", encoding="utf-8")
    (tmp_path / "rota.csv").write_text("Day;Group;On call;Backup\n" + "".join(f"{x};Ops;Ann;Bob\n" for x in DAYS), encoding="utf-8")
    (tmp_path / "settings.json").write_text(json.dumps({**SETTINGS, "max_consecutive": 5}))
    d, rv, c = codes(tmp_path)
    assert d.services[0].tier == "critical" and d.people[0].phone and d.people[2].approver and c == set()


def test_missing_files_and_settings(tmp_path):
    (tmp_path / "services.csv").write_text("Service\nEmail\n")
    try:
        load(tmp_path)
        assert False
    except FileNotFoundError as exc:
        assert "people.csv" in str(exc)
    write(tmp_path, SVC, PEOPLE, rota(), settings={"freeze_end": "2026-12-01 08:00"})
    try:
        load(tmp_path)
        assert False
    except ValueError as exc:
        assert "freeze_end" in str(exc)


def test_demo_end_to_end(tmp_path):
    data = simulate.write(tmp_path / "data")
    sm = run(data, tmp_path / "out")
    for name in OUTPUTS:
        assert (tmp_path / "out" / name).exists(), name
    rv = review(load(data))
    assert {"GAP", "NO-BACKUP", "ON-LEAVE", "SAME-PERSON", "UNCOVERED-TEAM", "UNKNOWN-PERSON", "OVERLOAD", "HOLIDAYS", "CONTACT", "ACCESS",
            "NO-APPROVER", "IN-FREEZE", "PENDING", "EVE", "UNKNOWN-SERVICE", "RUNBOOK", "VENDOR"} <= {f.code for f in rv.findings}
    assert sm["status"] == "RED" and sm["days"] == 20 and sm["teams"] == 6 and sm["no_approver_days"] == 5 and sm["in_freeze"] == 2 and sm["decisions"] == 6
    assert rv.before[0]["subject"] == "CHG-4452"
    assert "✕" in (tmp_path / "out" / "report.html").read_text(encoding="utf-8")


def test_demo_is_deterministic(tmp_path):
    def digest(folder):
        return {p.name: hashlib.sha1(p.read_bytes()).hexdigest() for p in sorted(folder.iterdir())}
    a = run(simulate.write(tmp_path / "a"), tmp_path / "oa")
    b = run(simulate.write(tmp_path / "b"), tmp_path / "ob")
    assert a == b and digest(tmp_path / "a") == digest(tmp_path / "b") and digest(tmp_path / "oa") == digest(tmp_path / "ob")
