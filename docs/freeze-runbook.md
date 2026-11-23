# Running the freeze review

## Three weeks before the freeze

1. Export the changes for the weeks around the freeze with `scripts/Export-FreezeChanges.ps1` (read-only), and save the rota
   spreadsheet, the leave list and the team list as CSV (see [data-format.md](data-format.md)).
2. Run `python -m freezeplan review data --out output` and open `output/report.html`.
3. Take `freeze-pack.md` to the next CAB: the changes inside the freeze, the ones still waiting for approval and the ones
   planned the day before it starts.

## The week after

1. Send each team lead their lines from `coverage.csv`: days with no primary, no secondary, the same person twice or somebody
   on leave.
2. Name a deputy emergency approver for the days in `approvers.csv` with nobody available, and publish it with the rota.
3. Ask everybody on call to check remote access from home (VPN, MFA, admin accounts, the tools the runbooks use) and to
   confirm their on-call number.
4. Ask the vendors that only work business hours for an emergency number for the freeze, in writing.

## Three days before the freeze

1. Run the review again with the updated files. The list to fix before the freeze should be empty, or every line should
   have a decision written next to it.
2. Publish the rota, the escalation list and the approvers in the place the service desk looks first.

## During the freeze

- An emergency change needs an approver from `approvers.csv` for that day and its rollback written down.
- If a shift changes, update `rota.csv` and run the review again: it takes seconds.

## After the freeze

Keep the score as `previous_score` for next year, and note what went wrong in the post-mortem.
