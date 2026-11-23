"""The fictional demo: Woodgrove Bank, IT operations in Madrid, reviewing its year-end change freeze on Monday 30 November
2026. The freeze runs from Friday 18 December at 18:00 to Thursday 7 January 2027 at 08:00: 20 nights, with 25 December,
1 January and 6 January as holidays. Six teams run eleven services; five of them have an on-call rota. Every name, figure,
change and date is made up; the problems are placed on purpose among rota blocks that are fine. The output is
deterministic: the same files every run."""
from __future__ import annotations

import csv
import json
from pathlib import Path

SETTINGS = {
    "organisation": "Woodgrove Bank",
    "review": "2026-11-30 09:00",
    "freeze_start": "2026-12-18 18:00",
    "freeze_end": "2027-01-07 08:00",
    "holidays": ["2026-12-25", "2027-01-01", "2027-01-06"],
    "max_consecutive": 5,
    "max_days": 8,
    "max_holidays": 1,
    "access_days": 90,
    "runbook_months": 12,
    "pending_days": 10,
    "eve_hours": 48,
    "previous_score": 91.4,
    "owners": {"ops": "Teresa Lago (Head of IT Operations)", "cab": "Sofía Rey (Change manager)", "vendors": "Andrés Vega (Infrastructure and vendors)"},
}

SERVICES = [  # Service, Tier, Team, Runbook, RunbookReviewed, Vendor, VendorSupport, VendorClosed
    ("Core banking", "critical", "Applications", "wiki/ops/core-banking", "2026-06-15", "Litware Systems", "business hours",
     "2026-12-24;2026-12-25;2026-12-31;2027-01-01;2027-01-06"),
    ("Payments gateway", "critical", "Applications", "wiki/ops/payments-gateway", "2025-03-14", "Proseware Payments", "24x7", ""),
    ("Online banking", "critical", "Applications", "wiki/ops/online-banking", "2026-09-02", "", "", ""),
    ("Active Directory and Entra ID", "critical", "Identity", "wiki/ops/identity", "2026-09-20", "", "", ""),
    ("Microsoft 365", "high", "Identity", "wiki/ops/m365", "2026-08-11", "", "", ""),
    ("Network and VPN", "critical", "Network", "", "", "Fabrikam Networks", "24x7", ""),
    ("Virtual platform", "critical", "Infrastructure", "wiki/ops/virtual-platform", "2026-10-05", "Contoso Hardware", "24x7", ""),
    ("Backup", "high", "Infrastructure", "wiki/ops/backup", "2026-07-01", "", "", ""),
    ("SQL Server clusters", "high", "Database", "wiki/ops/sql-clusters", "2026-05-18", "", "", ""),
    ("Document management", "high", "Business Applications", "wiki/ops/document-management", "2026-02-10", "Adatum Software", "business hours", ""),
    ("Intranet", "normal", "Applications", "", "", "", "", ""),
]

PEOPLE = [  # Person, Team, Role, PhoneOnFile, RemoteAccessTested, Approver
    ("Jorge Ruiz", "Infrastructure", "Systems engineer", "yes", "2026-11-12", "no"),
    ("Ana Torres", "Infrastructure", "Systems engineer", "yes", "2026-10-28", "no"),
    ("Luis Prieto", "Infrastructure", "Systems engineer", "yes", "2026-11-03", "no"),
    ("Elena Vidal", "Network", "Network engineer", "yes", "2026-11-05", "no"),
    ("Pablo Serrano", "Network", "Network engineer", "no", "2026-10-21", "no"),
    ("Irene Molina", "Network", "Network engineer", "yes", "2026-06-10", "no"),
    ("Marta Gil", "Identity", "Identity engineer", "yes", "2026-11-18", "no"),
    ("Sergio Navas", "Identity", "Identity engineer", "yes", "2026-10-30", "no"),
    ("Lucía Ramos", "Identity", "Identity engineer", "yes", "2026-11-09", "no"),
    ("Carlos Pena", "Database", "Database administrator", "yes", "2026-10-14", "no"),
    ("Nuria Calvo", "Database", "Database administrator", "yes", "2026-11-02", "no"),
    ("Diego Ortega", "Database", "Database administrator", "yes", "2026-05-22", "no"),
    ("Raquel Soto", "Applications", "Application support", "yes", "2026-11-16", "no"),
    ("Hugo Marín", "Applications", "Application support", "yes", "", "no"),
    ("Paula Ferrer", "Applications", "Application support", "no", "2026-10-26", "no"),
    ("Teresa Lago", "Management", "Head of IT Operations", "yes", "2026-11-10", "yes"),
    ("Andrés Vega", "Management", "Infrastructure manager", "yes", "2026-11-10", "yes"),
    ("Sofía Rey", "Management", "Change manager", "yes", "2026-11-10", "yes"),
]

LEAVE = [  # Person, Start, End, Type
    ("Marta Gil", "2026-12-24", "2026-12-28", "Holiday"),
    ("Pablo Serrano", "2026-12-28", "2026-12-31", "Holiday"),
    ("Teresa Lago", "2026-12-26", "2027-01-03", "Holiday"),
    ("Andrés Vega", "2026-12-28", "2027-01-06", "Holiday"),
    ("Sofía Rey", "2026-12-23", "2027-01-01", "Holiday"),
    ("Raquel Soto", "2027-01-07", "2027-01-10", "Holiday"),
]

ROTA = [  # Start, End, Team, Primary, Secondary
    ("2026-12-18", "2026-12-20", "Infrastructure", "Ana Torres", "Luis Prieto"),
    ("2026-12-21", "2026-12-24", "Infrastructure", "Jorge Ruiz", "Ana Torres"),
    ("2026-12-25", "2026-12-29", "Infrastructure", "Jorge Ruiz", "Luis Prieto"),
    ("2026-12-30", "2026-12-31", "Infrastructure", "Luis Prieto", "Ana Torres"),
    ("2027-01-01", "2027-01-01", "Infrastructure", "Jorge Ruiz", "Ana Torres"),
    ("2027-01-02", "2027-01-06", "Infrastructure", "Ana Torres", "Luis Prieto"),
    ("2026-12-18", "2026-12-21", "Network", "Elena Vidal", "Pablo Serrano"),
    ("2026-12-22", "2026-12-25", "Network", "Pablo Serrano", "Irene Molina"),
    ("2026-12-26", "2026-12-27", "Network", "", "Irene Molina"),
    ("2026-12-28", "2026-12-31", "Network", "Irene Molina", "Elena Vidal"),
    ("2027-01-01", "2027-01-03", "Network", "Elena Vidal", "Irene Molina"),
    ("2027-01-04", "2027-01-06", "Network", "Irene Molina", "Alberto Cano"),
    ("2026-12-18", "2026-12-21", "Identity", "Sergio Navas", "Lucía Ramos"),
    ("2026-12-22", "2026-12-24", "Identity", "Lucía Ramos", "Marta Gil"),
    ("2026-12-25", "2026-12-28", "Identity", "Marta Gil", "Sergio Navas"),
    ("2026-12-29", "2027-01-01", "Identity", "Sergio Navas", "Lucía Ramos"),
    ("2027-01-02", "2027-01-06", "Identity", "Lucía Ramos", "Sergio Navas"),
    ("2026-12-18", "2026-12-21", "Database", "Carlos Pena", "Nuria Calvo"),
    ("2026-12-22", "2026-12-25", "Database", "Diego Ortega", "Nuria Calvo"),
    ("2026-12-26", "2026-12-29", "Database", "Nuria Calvo", "Carlos Pena"),
    ("2026-12-30", "2027-01-02", "Database", "Carlos Pena", ""),
    ("2027-01-03", "2027-01-06", "Database", "Nuria Calvo", "Diego Ortega"),
    ("2026-12-18", "2026-12-21", "Applications", "Raquel Soto", "Hugo Marín"),
    ("2026-12-22", "2026-12-25", "Applications", "Hugo Marín", "Paula Ferrer"),
    ("2026-12-26", "2026-12-29", "Applications", "Paula Ferrer", "Raquel Soto"),
    ("2026-12-30", "2027-01-01", "Applications", "Raquel Soto", "Hugo Marín"),
    ("2027-01-02", "2027-01-02", "Applications", "Hugo Marín", "Hugo Marín"),
    ("2027-01-03", "2027-01-06", "Applications", "Paula Ferrer", "Raquel Soto"),
]

CHANGES = [  # Change, Title, Service, Planned, Status, Exception, Risk
    ("CHG-4448", "Hypervisor host firmware, cluster B", "Virtual platform", "2026-12-03 21:00", "Approved", "no", "medium"),
    ("CHG-4452", "SQL Server cumulative update, payments cluster", "SQL Server clusters", "2026-12-09 22:00", "Awaiting CAB", "no", "high"),
    ("CHG-4455", "Entra Connect upgrade", "Active Directory and Entra ID", "2026-12-10 19:00", "Approved", "no", "medium"),
    ("CHG-4457", "Backup retention for year-end copies", "Backup", "2026-12-15 20:00", "Draft", "no", "low"),
    ("CHG-4458", "Core banking quarterly patch", "Core banking", "2026-12-17 21:00", "Approved", "no", "high"),
    ("CHG-4461", "DNS forwarders for the new data centre", "Name resolution", "2026-12-11 20:00", "Approved", "no", "medium"),
    ("CHG-4463", "Firewall rule clean-up, internet edge", "Network and VPN", "2026-12-21 20:00", "Approved", "no", "medium"),
    ("CHG-4466", "Intranet holiday banner and theme", "Intranet", "2026-12-28 10:00", "Draft", "no", "low"),
    ("CHG-4470", "Payments gateway certificate renewal", "Payments gateway", "2026-12-29 07:00", "Approved", "yes", "high"),
    ("CHG-4472", "Core banking year-end close job", "Core banking", "2026-12-31 20:00", "Approved", "yes", "high"),
    ("CHG-4476", "Laptop refresh, second wave", "", "2027-01-11 09:00", "Draft", "no", "low"),
]


def _csv(path: Path, header: list[str], rows: list) -> None:
    with path.open("w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh, lineterminator="\n")
        w.writerow(header)
        w.writerows(rows)


def write(folder: Path) -> Path:
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    _csv(folder / "services.csv", ["Service", "Tier", "Team", "Runbook", "RunbookReviewed", "Vendor", "VendorSupport", "VendorClosed"], SERVICES)
    _csv(folder / "people.csv", ["Person", "Team", "Role", "PhoneOnFile", "RemoteAccessTested", "Approver"], PEOPLE)
    _csv(folder / "leave.csv", ["Person", "Start", "End", "Type"], LEAVE)
    _csv(folder / "rota.csv", ["Start", "End", "Team", "Primary", "Secondary"], ROTA)
    _csv(folder / "changes.csv", ["Change", "Title", "Service", "Planned", "Status", "Exception", "Risk"], CHANGES)
    (folder / "settings.json").write_text(json.dumps(SETTINGS, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return folder
