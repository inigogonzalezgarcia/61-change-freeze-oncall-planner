"""The review. For every day of the freeze and every team that runs a service: is there a primary and, for critical and high
services, a different secondary, and are they not on leave that day. Then the people behind the rota (days in a row and in
total as primary, holidays, a phone on file, remote access tested), whether somebody who can approve an emergency change is
around every day, the changes planned inside the freeze without an exception or still not approved right before it, and the
services with an old runbook or a vendor that is closed on freeze days. Each finding has a severity, an owner and a due
date; the ones to fix before the freeze starts come out as a list; a coverage score per team and for the whole freeze;
decisions."""
from __future__ import annotations

from collections import Counter, defaultdict
from dataclasses import dataclass, field
from datetime import date, datetime, time, timedelta

from .model import TIERS, Data, key

AREAS = {"coverage": "Rota coverage", "people": "People and approvals", "changes": "Changes around the freeze", "services": "Runbooks and vendors"}
SEV = {"RED": 0, "AMBER": 1}


@dataclass
class Finding:
    code: str
    severity: str
    area: str
    subject: str
    text: str
    owner: str = ""
    due: datetime | None = None
    action: str = ""
    before: bool = False             # fix it before the freeze starts


@dataclass
class Review:
    findings: list[Finding] = field(default_factory=list)
    days: list[date] = field(default_factory=list)
    coverage: list[dict] = field(default_factory=list)
    teams: list[dict] = field(default_factory=list)
    load: list[dict] = field(default_factory=list)
    changes: list[dict] = field(default_factory=list)
    approvers: list[dict] = field(default_factory=list)
    before: list[dict] = field(default_factory=list)
    decisions: list[dict] = field(default_factory=list)
    score: float = 0.0
    status: str = "GREEN"


def pl(n: int, word: str, plural: str | None = None) -> str:
    return f"{n:g} {word if n == 1 else plural or word + 's'}"


def freeze_days(start: datetime, end: datetime) -> list[date]:
    """Every day whose night falls inside the freeze: a freeze that ends at 08:00 does not count that day."""
    last = end.date() - timedelta(days=1) if end.time() <= time(9, 0) else end.date()
    out, d = [], start.date()
    while d <= last:
        out.append(d)
        d += timedelta(days=1)
    return out


def spans(days) -> list[tuple[date, date]]:
    """Consecutive days grouped: [(first, last), ...]."""
    out: list[list[date]] = []
    for d in sorted(set(days)):
        if out and d - out[-1][1] == timedelta(days=1):
            out[-1][1] = d
        else:
            out.append([d, d])
    return [(a, b) for a, b in out]


def span_text(days) -> str:
    parts = []
    for a, b in spans(days):
        parts.append(f"{a:%a %d %b}" if a == b else f"{a:%a %d}–{b:%a %d %b}" if a.month == b.month else f"{a:%a %d %b}–{b:%a %d %b}")
    return ", ".join(parts)


def longest_run(days) -> tuple[int, date | None, date | None]:
    best = (0, None, None)
    for a, b in spans(days):
        n = (b - a).days + 1
        if n > best[0]:
            best = (n, a, b)
    return best


def review(d: Data) -> Review:
    s = d.settings
    rv = Review()
    rv.days = freeze_days(s.freeze_start, s.freeze_end)
    fd = set(rv.days)
    hol = set(s.holidays) & fd
    own = s.owners
    before_due = datetime.combine(s.freeze_start.date() - timedelta(days=3), time(17, 0))
    people = {key(p.name): p for p in d.people}
    leave = defaultdict(set)
    for lv in d.leave:
        x = lv.start
        while x <= lv.end:
            leave[key(lv.name)].add(x)
            x += timedelta(days=1)

    def away(name: str, day: date) -> bool:
        return day in leave.get(key(name), set())

    def add(f: Finding):
        f.due = f.due or (before_due if f.before else datetime.combine(s.review.date() + timedelta(days=7 if f.severity == "RED" else 14), time(17, 0)))
        rv.findings.append(f)

    # --- the teams the services need, and how much cover each one needs
    teams: dict[str, dict] = {}
    for sv in d.services:
        t = teams.setdefault(key(sv.team), {"team": sv.team or "(no team)", "tier": "normal", "services": []})
        t["services"].append(sv.name)
        if TIERS.index(sv.tier) < TIERS.index(t["tier"]):
            t["tier"] = sv.tier
    shifts = defaultdict(dict)
    for sh in d.rota:
        if sh.day in fd:
            shifts[key(sh.team)][sh.day] = sh
    for k in sorted(set(shifts) - set(teams)):
        name = next(sh.team for sh in d.rota if key(sh.team) == k)
        teams[k] = {"team": name, "tier": "normal", "services": []}

    # --- rota coverage, team by team and day by day
    slots = filled = 0
    unknown = defaultdict(set)
    for k, t in sorted(teams.items(), key=lambda kv: (TIERS.index(kv[1]["tier"]), kv[1]["team"])):
        need2 = t["tier"] in ("critical", "high")
        rows = shifts.get(k, {})
        if not rows and t["services"]:
            add(Finding("UNCOVERED-TEAM", "RED" if t["tier"] != "normal" else "AMBER", "coverage", t["team"],
                        f"{t['team']}: nobody on call during the freeze for {', '.join(t['services'])} ({t['tier']})", own["ops"],
                        action="Add the team to the rota, or agree in writing which team covers its services", before=True))
        gap, nob, same, onl = [], [], [], defaultdict(set)
        tslots = tfilled = 0
        for day in rv.days:
            sh = rows.get(day)
            p = sh.primary if sh else ""
            q = sh.secondary if sh else ""
            st = []
            p_ok = bool(p) and not away(p, day)
            q_ok = bool(q) and key(q) != key(p) and not away(q, day)
            for who in (p, q):
                if who and key(who) not in people:
                    unknown[who].add(t["team"])
                if who and away(who, day):
                    onl[who].add(day)
                    st.append(f"{who} on leave")
            if not p:
                gap.append(day)
                st.append("no primary")
            if need2 and not q:
                nob.append(day)
                st.append("no secondary")
            if p and q and key(p) == key(q):
                same.append(day)
                st.append("same person twice")
            need = 2 if need2 else 1
            got = int(p_ok) + (int(q_ok) if need2 else 0)
            tslots += need
            tfilled += got
            if rows or t["services"]:
                rv.coverage.append({"date": day.isoformat(), "team": t["team"], "tier": t["tier"], "primary": p, "secondary": q,
                                    "holiday": "yes" if day in hol else "", "status": "; ".join(st) or "ok", "covered": f"{got}/{need}"})
        if not rows:
            tslots = tfilled = 0
            if t["services"]:
                need = 2 if need2 else 1
                tslots = need * len(rv.days)
        slots += tslots
        filled += tfilled
        if gap and rows:
            add(Finding("GAP", "RED" if t["tier"] != "normal" else "AMBER", "coverage", t["team"],
                        f"{t['team']}: no primary on call on {span_text(gap)}" + (" (holiday)" if set(gap) & hol else ""), own["ops"],
                        action="Name a primary for those days, or a team that covers them", before=True))
        if nob and rows:
            hard = t["tier"] == "critical" and bool(set(nob) & hol)
            add(Finding("NO-BACKUP", "RED" if hard else "AMBER", "coverage", t["team"],
                        f"{t['team']}: no secondary on {span_text(nob)}" + (" (holidays included)" if set(nob) & hol else ""), own["ops"],
                        action="Name a secondary, so a missed call has somewhere to go", before=True))
        if same:
            add(Finding("SAME-PERSON", "AMBER", "coverage", t["team"], f"{t['team']}: the same person is primary and secondary on {span_text(same)}",
                        own["ops"], action="Put somebody else as secondary on those days", before=True))
        for who, dd in sorted(onl.items()):
            add(Finding("ON-LEAVE", "RED" if t["tier"] != "normal" else "AMBER", "coverage", who,
                        f"{who} ({t['team']}) is on the rota on {span_text(dd)} and on leave those days", own["ops"],
                        action="Swap the shifts with somebody who is in", before=True))
        tsc = round(100 * tfilled / tslots, 1) if tslots else 100.0
        rv.teams.append({"team": t["team"], "tier": t["tier"], "services": len(t["services"]), "days_on_rota": len(rows),
                         "no_primary": len(gap), "no_secondary": len(nob), "coverage": tsc, "findings": ""})
    for who, ts in sorted(unknown.items()):
        add(Finding("UNKNOWN-PERSON", "AMBER", "coverage", who, f"{who} is on the {', '.join(sorted(ts))} rota but not in people.csv: no phone, access or leave to check",
                    own["ops"], action="Add them to people.csv, or replace them if they have left", before=True))

    # --- the people behind the rota
    prim, sec = defaultdict(list), defaultdict(list)
    for k, rows in shifts.items():
        for day, sh in rows.items():
            if sh.primary:
                prim[key(sh.primary)].append(day)
            if sh.secondary and key(sh.secondary) != key(sh.primary):
                sec[key(sh.secondary)].append(day)
    access_cut = s.freeze_start.date() - timedelta(days=s.access_days)
    for k in sorted(set(prim) | set(sec), key=lambda k: people[k].name if k in people else k):
        p = people.get(k)
        name = p.name if p else next(sh.primary if key(sh.primary) == k else sh.secondary for sh in d.rota if k in (key(sh.primary), key(sh.secondary)))
        pd, sd = sorted(set(prim[k])), sorted(set(sec[k]))
        run, a, b = longest_run(pd)
        hd = sorted(set(pd) & hol)
        if run > s.max_consecutive or len(pd) > s.max_days:
            add(Finding("OVERLOAD", "AMBER", "people", name, f"{name}: {pl(len(pd), 'day')} as primary in the freeze, {run} in a row "
                        f"({a:%a %d %b}–{b:%a %d %b})" if a else f"{name}: {pl(len(pd), 'day')} as primary", own["ops"],
                        action=f"Spread the shifts: at most {s.max_consecutive} in a row and {s.max_days} in the freeze", before=True))
        if len(hd) > s.max_holidays:
            add(Finding("HOLIDAYS", "AMBER", "people", name, f"{name}: primary on {pl(len(hd), 'holiday')} ({span_text(hd)})", own["ops"],
                        action="Share the holidays out across the team", before=True))
        if p and not p.phone:
            add(Finding("CONTACT", "AMBER", "people", name, f"{name}: on call for {pl(len(set(pd) | set(sd)), 'day')} with no phone number on file",
                        own["ops"], action="Get the on-call number into the rota and the escalation list", before=True))
        if p and (p.access is None or p.access < access_cut):
            add(Finding("ACCESS", "AMBER", "people", name, f"{name}: remote access (VPN, MFA, admin tools) " + (f"last tested {p.access:%d %b %Y}" if p.access else "never tested")
                        + f", {pl(len(set(pd) | set(sd)), 'day')} on call", own["ops"],
                        action="Test it from home before the freeze: VPN, MFA, admin accounts and the tools the runbooks use", before=True))
        tags = sorted({f.code for f in rv.findings if f.subject == name and f.area == "people"})
        rv.load.append({"person": name, "team": p.team if p else "", "primary_days": len(pd), "secondary_days": len(sd), "longest_run": run,
                        "holidays": len(hd), "phone": "yes" if p and p.phone else "no", "access_tested": p.access.isoformat() if p and p.access else "",
                        "findings": " ".join(tags)})
    rv.load.sort(key=lambda r: (-r["primary_days"], r["person"]))

    # --- emergency change approvers
    apps = [p for p in d.people if p.approver]
    none = []
    for day in rv.days:
        av = [p.name for p in apps if not away(p.name, day)]
        rv.approvers.append({"date": day.isoformat(), "available": ", ".join(av), "count": len(av)})
        if not av:
            none.append(day)
    if not apps:
        add(Finding("NO-APPROVER", "RED", "people", "Emergency approvals", "Nobody in people.csv can approve an emergency change", own["cab"],
                    action="Name the emergency approvers for the freeze", before=True))
    elif none:
        add(Finding("NO-APPROVER", "RED", "people", "Emergency approvals", f"Nobody who can approve an emergency change is in on {span_text(none)}"
                    f" ({pl(len(apps), 'approver')}, all on leave those days)", own["cab"],
                    action="Name a deputy approver for those days and publish it with the rota", before=True))

    # --- changes around the freeze
    svc = {key(x.name): x for x in d.services}
    eve = s.freeze_start - timedelta(hours=s.eve_hours)
    soon = s.review + timedelta(days=s.pending_days)
    for c in sorted(d.changes, key=lambda c: (c.planned or datetime.max, c.id)):
        sv = svc.get(key(c.service))
        t = sv.tier if sv else "normal"
        verdict = "ok"
        if c.status in ("cancelled", "done") or not c.planned:
            verdict = c.status if c.planned else "no date"
        elif s.freeze_start <= c.planned < s.freeze_end:
            if c.exception and c.status == "approved":
                verdict = "freeze exception"
            else:
                verdict = "in the freeze"
                add(Finding("IN-FREEZE", "RED" if t != "normal" else "AMBER", "changes", c.id,
                            f"{c.id} {c.title} ({c.service}, {t}): planned {c.planned:%a %d %b %H:%M}, inside the freeze, "
                            + ("approved without a freeze exception" if c.status == "approved" else f"{c.status}, no exception"), own["cab"],
                            action="Move it before or after the freeze, or take it to CAB as an exception with its rollback", before=True))
        elif c.planned < s.freeze_start:
            if c.planned < s.review:
                verdict = "past, not closed" if c.status != "done" else "done"
            elif c.status != "approved":
                verdict = "not approved"
                if c.planned <= soon:
                    add(Finding("PENDING", "AMBER", "changes", c.id, f"{c.id} {c.title} ({c.service}): planned {c.planned:%a %d %b %H:%M}, still {c.status}",
                                own["cab"], due=datetime.combine(c.planned.date() - timedelta(days=2), time(12, 0)),
                                action="Get it to the next CAB, or move it to January", before=True))
            elif c.planned >= eve and t == "critical":
                verdict = "eve of the freeze"
                add(Finding("EVE", "AMBER", "changes", c.id, f"{c.id} {c.title} ({c.service}, critical): {c.planned:%a %d %b %H:%M}, "
                            f"{int((s.freeze_start - c.planned).total_seconds() // 3600)} h before the freeze starts", own["cab"],
                            action="Bring it forward, or keep the implementer and the vendor on call the day after", before=True))
        if c.service and not sv:
            add(Finding("UNKNOWN-SERVICE", "AMBER", "changes", c.id, f"{c.id} {c.title}: service '{c.service}' is not in services.csv, so its team and cover are unknown",
                        own["cab"], action="Link the change to a service in the catalogue"))
        rv.changes.append({"change": c.id, "title": c.title, "service": c.service, "tier": t if sv else "", "planned": c.planned.strftime("%Y-%m-%d %H:%M") if c.planned else "",
                           "status": c.status, "exception": "yes" if c.exception else "", "verdict": verdict})

    # --- runbooks and vendors
    cut = s.freeze_start.date() - timedelta(days=round(s.runbook_months * 30.44))
    for sv in d.services:
        if sv.tier == "normal":
            continue
        if not sv.runbook or (sv.runbook_reviewed and sv.runbook_reviewed < cut):
            add(Finding("RUNBOOK", "AMBER", "services", sv.name, f"{sv.name} ({sv.tier}): " + ("no runbook" if not sv.runbook else
                        f"runbook last reviewed {sv.runbook_reviewed:%b %Y}"), sv.team or own["ops"],
                        action="Review the runbook with whoever is on call: restart, failover, who to call", before=sv.tier == "critical"))
        if sv.vendor and not sv.vendor_247 and sv.tier == "critical":
            closed = sorted(x for x in rv.days if x.weekday() >= 5 or x in sv.vendor_closed)
            if closed:
                add(Finding("VENDOR", "AMBER", "services", sv.name, f"{sv.name}: {sv.vendor} supports business hours only, so no support on "
                            f"{pl(len(closed), 'day')} of the freeze ({span_text([x for x in closed if x.weekday() < 5]) or 'weekends'} and the weekends)",
                            own["vendors"], action="Agree out-of-hours cover or an emergency number for the freeze, in writing", before=True))

    for t in rv.teams:
        t["findings"] = " ".join(sorted({f.code for f in rv.findings if f.subject == t["team"]}))
    rv.teams.sort(key=lambda r: (TIERS.index(r["tier"]), r["coverage"], r["team"]))
    rv.score = round(100 * filled / slots, 1) if slots else 100.0

    # --- before the freeze: everything flagged, earliest due first, red first
    for n, f in enumerate(sorted((f for f in rv.findings if f.before), key=lambda f: (f.due, SEV[f.severity], f.code, f.subject)), 1):
        rv.before.append({"order": n, "severity": f.severity, "code": f.code, "subject": f.subject, "fix": f.action, "owner": f.owner,
                          "by": f.due.strftime("%Y-%m-%d")})

    # --- decisions
    def dec(text, detail, owner, due):
        rv.decisions.append({"decision": text, "detail": detail, "owner": owner, "due": due})
    cov = sorted((f for f in rv.findings if f.code in ("GAP", "NO-BACKUP", "ON-LEAVE", "UNCOVERED-TEAM", "SAME-PERSON", "UNKNOWN-PERSON")),
                 key=lambda f: (SEV[f.severity], f.subject))
    if cov:
        dec(f"Close {pl(len(cov), 'hole')} in the rota and republish it", "; ".join(f"{f.subject} ({f.code})" for f in cov), own["ops"], before_due)
    fr = [f for f in rv.findings if f.code in ("IN-FREEZE", "PENDING", "EVE")]
    if fr:
        dec(f"Take {pl(len(fr), 'change')} to the last CAB before the freeze: move, approve or grant an exception", ", ".join(f.subject for f in fr), own["cab"],
            min(f.due for f in fr))
    ap = [f for f in rv.findings if f.code == "NO-APPROVER"]
    if ap:
        dec("Name a deputy emergency approver for the days nobody can approve", ap[0].text.split(" on ", 1)[-1].split(" (")[0], own["cab"], before_due)
    ld = [f for f in rv.findings if f.code in ("OVERLOAD", "HOLIDAYS")]
    if ld:
        dec(f"Rebalance the shifts of {pl(len({f.subject for f in ld}), 'person', 'people')}", ", ".join(sorted({f.subject for f in ld})), own["ops"], before_due)
    rd = [f for f in rv.findings if f.code in ("ACCESS", "CONTACT")]
    if rd:
        dec(f"Check phone and remote access for {pl(len({f.subject for f in rd}), 'person', 'people')} on call", ", ".join(sorted({f.subject for f in rd})),
            own["ops"], before_due)
    vb = [f for f in rv.findings if f.code in ("VENDOR", "RUNBOOK")]
    if vb:
        dec(f"Agree vendor cover and review the runbooks of {pl(len({f.subject for f in vb}), 'service')}", ", ".join(sorted({f.subject for f in vb})),
            own["vendors"], before_due)

    red = any(f.severity == "RED" for f in rv.findings)
    amber = any(f.severity == "AMBER" for f in rv.findings)
    rv.status = "RED" if red or rv.score < s.score_red else "AMBER" if amber or rv.score < s.score_amber else "GREEN"
    rv.findings.sort(key=lambda f: (SEV[f.severity], list(AREAS).index(f.area), f.code, f.subject))
    return rv


def summary(d: Data, rv: Review) -> dict:
    c = Counter(f.code for f in rv.findings)
    s = d.settings
    return {"status": rv.status, "score": rv.score, "previous": s.previous_score, "days": len(rv.days), "teams": len(rv.teams),
            "people": len(rv.load), "holidays": len(set(s.holidays) & set(rv.days)),
            "gap_days": sum(t["no_primary"] for t in rv.teams), "no_backup_days": sum(t["no_secondary"] for t in rv.teams),
            "no_approver_days": sum(1 for a in rv.approvers if not a["count"]), "in_freeze": c["IN-FREEZE"],
            "exceptions": sum(1 for x in rv.changes if x["verdict"] == "freeze exception"), "before": len(rv.before),
            "red": sum(1 for f in rv.findings if f.severity == "RED"), "amber": sum(1 for f in rv.findings if f.severity == "AMBER"),
            "decisions": len(rv.decisions)}
