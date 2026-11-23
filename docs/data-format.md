# Data format

Five CSV files and a settings file in one folder. Comma or semicolon, UTF-8 or UTF-16 (Excel's "Unicode text" works). Column
names are forgiving: the names in brackets are also accepted. `services.csv`, `people.csv` and `rota.csv` are required;
`leave.csv` and `changes.csv` are optional, and without them the leave and change checks have nothing to look at.

## services.csv: what has to be covered

| Column | Meaning |
|---|---|
| Service (Name, Service name) | The service as people know it |
| Tier (Criticality, Priority) | `critical`, `high` or `normal` (also Tier 1/2, P1/P2, Gold/Silver) |
| Team (Support team, Assignment group, Owner team) | The team that is called when it breaks; the rota uses the same name |
| Runbook (Runbook link, Procedure) | Where the runbook is; empty means there is none |
| RunbookReviewed (Last reviewed) | Date the runbook was last reviewed |
| Vendor (Supplier, Provider) | The vendor behind it, if any |
| VendorSupport (Support hours) | `24x7` or `business hours`; empty counts as 24x7 |
| VendorClosed (Closed days) | Days the vendor is closed, separated by `;` (weekends count as closed for business hours) |

A team needs a primary every day of the freeze. If any of its services is critical or high, it also needs a secondary who
is a different person.

## people.csv: who can be on call

| Column | Meaning |
|---|---|
| Person (Name, Engineer) | As written in the rota |
| Team (Group) | Their team |
| PhoneOnFile (Phone, Mobile) | `yes`, or a number: something the service desk can call |
| RemoteAccessTested (VPN tested) | Date they last checked from home that VPN, MFA and admin access work |
| Approver (Emergency approver, ECAB) | `yes` if they can approve an emergency change during the freeze |

## leave.csv

| Column | Meaning |
|---|---|
| Person (Name) | As in people.csv |
| Start (From), End (To, Until) | First and last day away, both included |

## rota.csv: the on-call rota

One row per day, or one row per block of days, per team.

| Column | Meaning |
|---|---|
| Date (Day), or Start and End | The day, or the first and last day of the block |
| Team (Group) | As in services.csv |
| Primary (On call) | First call |
| Secondary (Backup) | Who is called if the primary does not answer |

## changes.csv: the changes around the freeze

`scripts/Export-FreezeChanges.ps1` writes it from ServiceNow (read-only). Any other tool works if it has these columns.

| Column | Meaning |
|---|---|
| Change (Number, ID) | Change number |
| Title (Short description) | What it is |
| Service (Business service, CI) | As in services.csv, to know its tier |
| Planned (Planned start, Start) | Planned start, date and time |
| Status (State, Approval) | Approved/scheduled, awaiting CAB, draft, cancelled or closed |
| Exception (Freeze exception) | `yes` if CAB approved it as a freeze exception |

## settings.json

| Setting | Default | Meaning |
|---|---|---|
| organisation | | Name in the title |
| review | now | When the review runs (`2026-11-30 09:00`) |
| freeze_start, freeze_end | required | Start and end of the freeze, date and time. A freeze that ends at 09:00 or earlier does not count that day |
| holidays | [] | Days that need full cover and should be shared out |
| max_consecutive | 5 | Days in a row as primary |
| max_days | 8 | Days as primary in the whole freeze |
| max_holidays | 1 | Holidays as primary per person |
| access_days | 90 | Remote access tested within this many days before the freeze |
| runbook_months | 12 | Runbook reviewed within this many months |
| pending_days | 10 | A change not approved and planned within this many days of the review is flagged |
| eve_hours | 48 | An approved change on a critical service this close to the freeze is flagged |
| score_amber, score_red | 95, 85 | Coverage below these turns the result amber or red |
| previous_score | | Last year's coverage, for the trend |
| owners | | `ops`, `cab` and `vendors`: who owns each kind of finding |

## The checks

| Code | When | Severity |
|---|---|---|
| UNCOVERED-TEAM | A team with critical or high services has no rota at all | RED (AMBER for normal) |
| GAP | Days with no primary | RED (AMBER for teams with only normal services) |
| NO-BACKUP | Days with no secondary, for teams that need one | AMBER (RED for critical teams on holidays) |
| SAME-PERSON | Primary and secondary are the same person | AMBER |
| ON-LEAVE | Somebody on the rota on a day they are on leave | RED (AMBER for normal) |
| UNKNOWN-PERSON | A name in the rota that is not in people.csv | AMBER |
| OVERLOAD | More than `max_consecutive` days in a row or `max_days` in total as primary | AMBER |
| HOLIDAYS | Primary on more than `max_holidays` holidays | AMBER |
| CONTACT | On call with no phone on file | AMBER |
| ACCESS | On call with remote access not tested in `access_days` | AMBER |
| NO-APPROVER | Days when every emergency approver is on leave | RED |
| IN-FREEZE | Change planned inside the freeze without an approved exception | RED for critical and high services, AMBER otherwise |
| PENDING | Not approved and planned within `pending_days` | AMBER |
| EVE | Approved change on a critical service within `eve_hours` of the freeze | AMBER |
| UNKNOWN-SERVICE | Change for a service that is not in services.csv | AMBER |
| RUNBOOK | Critical or high service with no runbook or an old one | AMBER |
| VENDOR | Critical service whose vendor is business hours only and closed on freeze days | AMBER |

Everything except UNKNOWN-SERVICE, and RUNBOOK for high services, goes on the list to fix before the freeze, due three days
before it starts (PENDING: two days before the change).

## The score

Rota coverage counts slots: one primary per team per freeze day, plus one secondary for teams with critical or high
services. A slot is filled when somebody is named, is not on leave that day and, for the secondary, is not the primary. A
team with services and no rota counts all its slots as empty. The result is RED with any red finding or coverage below
`score_red`, AMBER with any amber finding or coverage below `score_amber`, otherwise GREEN.
