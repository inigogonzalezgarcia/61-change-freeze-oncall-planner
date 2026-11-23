"""Loading: the services with their tier, team, runbook and vendor cover (services.csv), the people who can be on call with
their phone and the last remote access test (people.csv), leave (leave.csv), the on-call rota for the freeze (rota.csv, one
row per day or per block of days and team) and the changes planned around the freeze (changes.csv), plus the freeze policy
(settings.json). Forgiving column names, into plain dataclasses. services.csv, people.csv and rota.csv are required."""
from __future__ import annotations

import csv
import json
import re
import unicodedata
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from pathlib import Path

SERVICE_ALIASES = {
    "name": ["Service", "Name", "Service name"],
    "tier": ["Tier", "Criticality", "Priority"],
    "team": ["Team", "Support team", "Assignment group", "Owner team"],
    "runbook": ["Runbook", "Runbook link", "Procedure"],
    "runbook_reviewed": ["RunbookReviewed", "Runbook reviewed", "Last reviewed"],
    "vendor": ["Vendor", "Supplier", "Provider"],
    "vendor_support": ["VendorSupport", "Vendor support", "Support hours"],
    "vendor_closed": ["VendorClosed", "Vendor closed", "Closed days"],
}
PEOPLE_ALIASES = {
    "name": ["Person", "Name", "Engineer"],
    "team": ["Team", "Group"],
    "phone": ["PhoneOnFile", "Phone", "Mobile", "On-call phone"],
    "access": ["RemoteAccessTested", "Remote access tested", "VPN tested", "AccessTested"],
    "approver": ["Approver", "EmergencyApprover", "Emergency approver", "ECAB"],
    "role": ["Role", "Title"],
}
LEAVE_ALIASES = {"name": ["Person", "Name"], "start": ["Start", "From"], "end": ["End", "To", "Until"], "type": ["Type", "Reason"]}
ROTA_ALIASES = {
    "date": ["Date", "Day"],
    "start": ["Start", "From"],
    "end": ["End", "To", "Until"],
    "team": ["Team", "Group"],
    "primary": ["Primary", "On call", "OnCall", "First line"],
    "secondary": ["Secondary", "Backup", "Second line"],
}
CHANGE_ALIASES = {
    "id": ["Change", "Number", "ID", "Change number"],
    "title": ["Title", "Short description", "Summary"],
    "service": ["Service", "CI", "Business service"],
    "planned": ["Planned", "Planned start", "Start", "Start date"],
    "status": ["Status", "State", "Approval"],
    "exception": ["Exception", "FreezeException", "Freeze exception"],
    "risk": ["Risk", "Impact"],
}
FILES = {"services.csv": "Services", "people.csv": "People", "leave.csv": "Leave", "rota.csv": "On-call rota", "changes.csv": "Changes"}
TIERS = ("critical", "high", "normal")


def _norm(s) -> str:
    s = unicodedata.normalize("NFKD", str(s or "")).encode("ascii", "ignore").decode().lower()
    return re.sub(r"\s+", " ", s).strip()


def key(s) -> str:
    return re.sub(r"[^a-z0-9]+", "", _norm(s))


def yes(v) -> bool:
    return _norm(v) in {"yes", "y", "true", "1", "x", "approved", "si"}


def parse_dt(v) -> datetime | None:
    s = str(v or "").strip()
    for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M", "%Y-%m-%dT%H:%M:%S", "%Y-%m-%dT%H:%M", "%d/%m/%Y %H:%M:%S", "%d/%m/%Y %H:%M",
                "%Y-%m-%d", "%d/%m/%Y"):
        try:
            return datetime.strptime(s, fmt)
        except ValueError:
            pass
    return None


def parse_d(v) -> date | None:
    x = parse_dt(v)
    return x.date() if x else None


def tier(v) -> str:
    t = _norm(v)
    if t in ("critical", "tier 1", "1", "p1", "gold", "mission critical"):
        return "critical"
    if t in ("high", "tier 2", "2", "p2", "silver"):
        return "high"
    return "normal"


def status(v) -> str:
    """approved, pending, draft, cancelled or done."""
    t = _norm(v)
    if t in ("approved", "scheduled", "authorised", "authorized", "implement", "ready"):
        return "approved"
    if t in ("cancelled", "canceled", "rejected", "withdrawn"):
        return "cancelled"
    if t in ("closed", "complete", "completed", "done", "implemented", "review"):
        return "done"
    if t in ("draft", "new", "not requested"):
        return "draft"
    return "pending"


@dataclass
class Service:
    name: str
    tier: str = "normal"
    team: str = ""
    runbook: str = ""
    runbook_reviewed: date | None = None
    vendor: str = ""
    vendor_247: bool = True
    vendor_closed: set = field(default_factory=set)


@dataclass
class Person:
    name: str
    team: str = ""
    phone: bool = False
    access: date | None = None
    approver: bool = False
    role: str = ""


@dataclass
class Leave:
    name: str
    start: date
    end: date
    type: str = ""


@dataclass
class Shift:
    day: date
    team: str
    primary: str = ""
    secondary: str = ""


@dataclass
class Change:
    id: str
    title: str = ""
    service: str = ""
    planned: datetime | None = None
    status: str = "pending"
    exception: bool = False
    risk: str = ""


@dataclass
class Settings:
    organisation: str = "Your organisation"
    review: datetime = field(default_factory=datetime.now)                 # when the review runs
    freeze_start: datetime | None = None
    freeze_end: datetime | None = None
    holidays: list = field(default_factory=list)                          # days that need full cover and should be shared out
    max_consecutive: int = 5                                              # days in a row as primary
    max_days: int = 8                                                     # days as primary in the whole freeze
    max_holidays: int = 1                                                 # holidays as primary per person
    access_days: int = 90                                                 # remote access tested this recently before the freeze
    runbook_months: int = 12
    pending_days: int = 10                                                # changes still not approved and planned this soon
    eve_hours: int = 48                                                   # a change on a critical service this close to the freeze
    score_amber: float = 95.0
    score_red: float = 85.0
    previous_score: float | None = None
    owners: dict = field(default_factory=lambda: {"ops": "IT operations manager", "cab": "Change manager (CAB)", "vendors": "Vendor manager"})


@dataclass
class Data:
    services: list[Service]
    people: list[Person]
    rota: list[Shift]
    leave: list[Leave] = field(default_factory=list)
    changes: list[Change] = field(default_factory=list)
    settings: Settings = field(default_factory=Settings)
    sources: dict = field(default_factory=dict)


def _read(path: Path) -> list[dict]:
    raw = path.read_bytes()
    text = raw.decode("utf-16") if raw.startswith((b"\xff\xfe", b"\xfe\xff")) else raw.decode("utf-8-sig")
    head = text.splitlines()[0] if text else ""
    delim = ";" if head.count(";") > head.count(",") else ","
    return list(csv.DictReader(text.splitlines(), delimiter=delim))


def _rows(path: Path, aliases: dict) -> list[dict]:
    rows = _read(path)
    fields = list(rows[0].keys()) if rows else []
    lower = {_norm(f): f for f in fields if f}
    pick = {}
    for k, names in aliases.items():
        for n in names:
            if _norm(n) in lower:
                pick[k] = lower[_norm(n)]
                break
    return [{k: str(r.get(col) or "").strip() for k, col in pick.items()} for r in rows]


def _days(v) -> set:
    return {x for x in (parse_d(p) for p in re.split(r"[;|]", str(v or ""))) if x}


def _settings(path: Path) -> Settings:
    s = Settings()
    if not path.exists():
        return s
    for k, v in json.loads(path.read_text(encoding="utf-8")).items():
        if k in ("review", "freeze_start", "freeze_end"):
            setattr(s, k, parse_dt(v) or getattr(s, k))
        elif k == "holidays":
            s.holidays = sorted(x for x in (parse_d(h) for h in v) if x)
        elif k == "owners" and isinstance(v, dict):
            s.owners.update(v)
        elif hasattr(s, k):
            setattr(s, k, v)
    return s


def load(folder: Path) -> Data:
    folder = Path(folder)
    hints = {"services.csv": "(the service list with tier and team)", "people.csv": "(who can be on call)", "rota.csv": "(the on-call rota)"}
    for name, hint in hints.items():
        if not (folder / name).exists():
            raise FileNotFoundError(f"{folder / name} not found: see docs/data-format.md {hint}")
    s = _settings(folder / "settings.json")
    if not s.freeze_start or not s.freeze_end or s.freeze_end <= s.freeze_start:
        raise ValueError("settings.json needs freeze_start and freeze_end (freeze_end after freeze_start)")
    d = Data(services=[], people=[], rota=[], settings=s)
    for r in _rows(folder / "services.csv", SERVICE_ALIASES):
        if r.get("name"):
            sup = _norm(r.get("vendor_support"))
            d.services.append(Service(r["name"], tier(r.get("tier")), r.get("team", ""), r.get("runbook", ""), parse_d(r.get("runbook_reviewed")),
                                      r.get("vendor", ""), not sup or "24" in sup, _days(r.get("vendor_closed"))))
    for r in _rows(folder / "people.csv", PEOPLE_ALIASES):
        if r.get("name"):
            ph = r.get("phone", "")
            d.people.append(Person(r["name"], r.get("team", ""), yes(ph) or bool(re.search(r"\d{6,}", ph)), parse_d(r.get("access")),
                                   yes(r.get("approver")), r.get("role", "")))
    f = folder / "leave.csv"
    if f.exists():
        for r in _rows(f, LEAVE_ALIASES):
            a, b = parse_d(r.get("start")), parse_d(r.get("end")) or parse_d(r.get("start"))
            if r.get("name") and a and b:
                d.leave.append(Leave(r["name"], a, b, r.get("type", "")))
        d.sources["leave.csv"] = len(d.leave)
    rows = 0
    for r in _rows(folder / "rota.csv", ROTA_ALIASES):
        a = parse_d(r.get("date")) or parse_d(r.get("start"))
        b = parse_d(r.get("end")) if not r.get("date") else a
        if not a or not r.get("team"):
            continue
        rows += 1
        x = a
        while x <= (b or a):
            d.rota.append(Shift(x, r["team"], r.get("primary", ""), r.get("secondary", "")))
            x += timedelta(days=1)
    f = folder / "changes.csv"
    if f.exists():
        for r in _rows(f, CHANGE_ALIASES):
            if r.get("id"):
                d.changes.append(Change(r["id"], r.get("title", ""), r.get("service", ""), parse_dt(r.get("planned")), status(r.get("status")),
                                        yes(r.get("exception")), _norm(r.get("risk"))))
        d.sources["changes.csv"] = len(d.changes)
    d.sources = {"services.csv": len(d.services), "people.csv": len(d.people), "rota.csv": rows, **d.sources}
    return d
