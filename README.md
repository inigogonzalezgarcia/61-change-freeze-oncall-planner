# Change Freeze & On-call Planner

The question for IT operations three weeks before the year-end change freeze: when something breaks on the 26th of December, will somebody pick up the phone, can they get in, and who can approve the fix? From the service list, the people who can be on call, their leave, the on-call rota and the changes planned around the freeze, it puts together:

- **Rota coverage:** every freeze day for every team that runs a service: a primary, and a different secondary for critical and high services, nobody on leave, nobody missing from the team list, and teams with services but no rota at all.
- **People and approvals:** days in a row and in total as primary, holidays shared out, a phone on file, remote access tested from home, and the days when everybody who can approve an emergency change is on leave.
- **Changes around the freeze:** changes planned inside it without an approved exception, changes still waiting for CAB, and changes on critical services the evening before it starts.
- **Runbooks and vendors:** critical services with no runbook or an old one, and vendors that only work business hours and are closed on freeze days.

Every finding has an owner and a due date, the coverage comes out as a **score** and as a **calendar** team by team and day by day, the fixes come out as a **list to close before the freeze**, the choices (close the holes, take changes to the last CAB, name a deputy approver, rebalance shifts, check phones and access, agree vendor cover) become **decisions**, and `freeze-pack.md` is the page for the last CAB before the freeze.

Python 3.10+, standard library only. It runs with fictional demo data out of the box. A read-only PowerShell script takes the changes from ServiceNow.

It sits next to [40-change-calendar-risk-review](https://github.com/inigogonzalezgarcia/40-change-calendar-risk-review), the CAB pack for the rest of the year, and [36-major-incident-command-kit](https://github.com/inigogonzalezgarcia/36-major-incident-command-kit), for when the call does come in.

![Report generated from the demo data](docs/report.webp)

## Why

Freezes fail in the small print of the rota, which nobody reads as a whole until the night it is needed:

- the network team has nobody as primary on the weekend after Christmas;
- an engineer is on the rota for five days she is on holiday;
- one person is primary nine days in a row, Christmas and New Year included;
- the three people who can approve an emergency change are all away between the 28th and the 1st;
- a firewall clean-up was approved for the 21st of December without anybody calling it an exception;
- the core banking vendor answers the phone in business hours only;
- two people on call have never tested the VPN from home.

The review reads them together against the freeze policy and turns them into one list to close before the freeze, a few decisions and a calendar that shows the holes. The policy is in `settings.json`; the rules are in `freezeplan/checks.py`.

## What it checks

| Area | Code | Finding | Severity |
|---|---|---|---|
| Rota coverage | UNCOVERED-TEAM, GAP | Team with services and no rota; days with no primary | RED (AMBER for normal services) |
| Rota coverage | NO-BACKUP, SAME-PERSON | No secondary; the same person twice | AMBER (no secondary on a holiday for a critical team: RED) |
| Rota coverage | ON-LEAVE, UNKNOWN-PERSON | On the rota while on leave; a name that is not in the team list | RED; AMBER |
| People and approvals | OVERLOAD, HOLIDAYS | Too many days in a row or in total as primary; more than one holiday | AMBER |
| People and approvals | CONTACT, ACCESS | No phone on file; remote access not tested recently | AMBER |
| People and approvals | NO-APPROVER | Days with every emergency approver on leave | RED |
| Changes around the freeze | IN-FREEZE, PENDING, EVE | Inside the freeze without an exception; not approved and close; the evening before on a critical service | RED for critical and high; AMBER |
| Runbooks and vendors | RUNBOOK, VENDOR | No runbook or an old one; vendor closed on freeze days | AMBER |

Freeze dates, holidays and limits are the organisation's own policy in `settings.json`; the defaults are an example. [docs/data-format.md](docs/data-format.md) has every rule, column, setting and how the score is calculated.

## Outputs

| File | What |
|---|---|
| `report.html` | Score with its trend, tiles, the rota as a calendar, the list to fix before the freeze, decisions, every finding by area, teams, people, changes and approvers |
| `freeze-pack.md` | One page for the last CAB before the freeze: result, the list to fix, headlines, decisions, teams and changes |
| `coverage.csv`, `teams.csv` | One row per team and day (primary, secondary, covered slots, what is wrong); coverage per team |
| `oncall-load.csv`, `approvers.csv` | Days as primary and secondary, longest run, holidays, phone and access per person; approvers available per day |
| `changes-review.csv` | Every change with its tier and a verdict: ok, not approved, eve of the freeze, in the freeze, freeze exception |
| `findings.csv`, `actions.csv` | Every finding with severity, owner and due date; the same as actions with a reference and a done column |

## Try it

```bash
git clone https://github.com/inigogonzalezgarcia/61-change-freeze-oncall-planner.git
cd 61-change-freeze-oncall-planner
python -m freezeplan demo
```

Open `output/report.html` and `output/freeze-pack.md`.

### The demo data

The demo is a made-up bank, Woodgrove Bank, with its IT operations in Madrid. The review runs on Monday 30 November 2026 for a freeze from Friday 18 December at 18:00 to Thursday 7 January 2027 at 08:00: 20 nights, with 25 December, 1 January and 6 January as holidays. Six teams run eleven services, and 15 engineers and 3 managers are in the team list.

Everything is fictional: names, services, vendors, changes and dates. The problems are placed on purpose among rota blocks that are fine:

- **Rota:** Network has no primary on 26 and 27 December; Marta Gil (Identity) is on the rota from the 24th to the 28th, the days she is on holiday; Database has no secondary from 30 December to 2 January; Applications has the same person twice on 2 January; a name on the Network rota is not in the team list; Business Applications runs document management and has no rota at all.
- **People:** Jorge Ruiz is primary nine days in a row and on Christmas and New Year's Day; two engineers have no phone on file and three have not tested remote access for months, or ever; the three emergency approvers are all on leave from 28 December to 1 January.
- **Changes:** a firewall clean-up approved for 21 December with no exception; a draft intranet change on the 28th; a SQL Server update for 9 December still waiting for CAB; the core banking quarterly patch 21 hours before the freeze. Two changes are approved freeze exceptions and are fine.
- **Services:** the payments gateway runbook was last reviewed in March 2025, Network and VPN has none, and the core banking vendor works business hours only.

The result: **RED**; rota coverage 78.3 % (13.1 points down on last year's 91.4 %); 5 days with no emergency approver, 2 changes inside the freeze, 21 things to fix before it, 5 red and 17 amber findings and 6 decisions.

## Use it with your own data

1. Export the changes for the weeks around the freeze (read-only):
   ```powershell
   .\scripts\Export-FreezeChanges.ps1 -Instance contoso.service-now.com -From 2026-12-01 -To 2027-01-31 -OutputFolder .\data
   ```
   It asks for the credentials, makes one GET to the Table API and changes nothing. Add `-ExceptionField` with the field your instance uses to mark a freeze exception.
2. Add the rest, as CSV:
   - `services.csv` from the service catalogue: tier, support team, runbook and vendor cover;
   - `people.csv` from the team list: phone on file, last remote access test, who can approve an emergency change;
   - `leave.csv` from the holiday planner, and `rota.csv` from the rota spreadsheet, one row per day or per block;
   - `data/settings.json`: freeze dates, holidays, limits and owners ([docs/data-format.md](docs/data-format.md)).
3. Build the outputs:
   ```bash
   python -m freezeplan review data/
   ```

[docs/freeze-runbook.md](docs/freeze-runbook.md) has the cycle: three weeks before, the week after, three days before, during and after the freeze.

The files contain names, leave and phone details. Keep them inside your organisation:

- real files at the top level (`services*.csv`, `people*.csv`, `leave*.csv`, `rota*.csv`, `changes*.csv`, `settings.json`, `data/`) and the `output/` folder are excluded from Git by `.gitignore`;
- only the fictional files in `sample_data/` are committed.

## Tests

```bash
pip install -r requirements-dev.txt
python -m pytest -q
```

GitHub Actions runs them on Python 3.10 and 3.12 on every push, checks that the committed sample data is what the simulator writes, and keeps the demo report and a screenshot as build artifacts.

14 tests: the parsers and the freeze days; a good rota with no findings; a rota in blocks; gaps and no secondary on a holiday; leave and the same person twice; a team without a rota and an unknown name; overload, holidays, phone and access; no emergency approver; changes inside, before and on the eve of the freeze; runbooks and vendors; other column names and semicolons; missing files and settings; the demo end to end; and a deterministic demo.

## Next steps

- Read the rota straight from the on-call tool, and leave from the HR system.
- Run it again every time a shift changes, and post the calendar where the service desk looks first.
- Add the vendors' own on-call numbers and check them before the freeze.
- Add the freezes of the rest of the year: quarter close, audits, big launches.

## Background

Built from my work on change and release management:

- process owner for incidents, changes (CAB) and problems;
- CAB, go-live and service acceptance reviews, release management with planning, testing, rollback and post-release checks;
- runbooks and training on incident, change and release processes;
- major incident response and post-mortems, DR/BCP tests and vendor management.

Written from scratch with fictional data; no employer data, systems or exports are used.

## Customisation and contact

Want this adapted to your environment? For example:

- your change tool: ServiceNow, Jira Service Management, EasyVista, HaloITSM;
- your rota and leave sources;
- your freeze policy, holidays and tiers;
- the pack and the calendar in your team's chat or wiki.

Get in touch:

- Website (contact form): [inigogonzalezgarcia.github.io](https://inigogonzalezgarcia.github.io/about.html#contacto)
- LinkedIn: [linkedin.com/in/igonzalez93](https://www.linkedin.com/in/igonzalez93)

## License

MIT
