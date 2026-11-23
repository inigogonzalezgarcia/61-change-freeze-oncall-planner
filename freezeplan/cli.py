"""Command line: `demo` writes the fictional Woodgrove Bank data to sample_data/ and builds the outputs; `review` runs on your
own files."""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

from . import report, simulate
from .checks import pl, review, summary
from .model import load

OUTPUTS = ("report.html", "freeze-pack.md", "coverage.csv", "teams.csv", "oncall-load.csv", "approvers.csv", "changes-review.csv", "findings.csv", "actions.csv")


def run(data: Path, out: Path, title: str | None = None) -> dict:
    d = load(data)
    rv = review(d)
    title = title or f"{d.settings.organisation} · change freeze and on-call"
    out.mkdir(parents=True, exist_ok=True)
    (out / "report.html").write_text(report.render_html(d, rv, title), encoding="utf-8")
    (out / "freeze-pack.md").write_text(report.pack_md(d, rv, title), encoding="utf-8")
    report.write_csv(out / "coverage.csv", rv.coverage, ["date", "team", "tier", "holiday", "primary", "secondary", "covered", "status"])
    report.write_csv(out / "teams.csv", rv.teams, ["team", "tier", "services", "days_on_rota", "no_primary", "no_secondary", "coverage", "findings"])
    report.write_csv(out / "oncall-load.csv", rv.load, ["person", "team", "primary_days", "secondary_days", "longest_run", "holidays", "phone", "access_tested", "findings"])
    report.write_csv(out / "approvers.csv", rv.approvers, ["date", "count", "available"])
    report.write_csv(out / "changes-review.csv", rv.changes, ["change", "title", "service", "tier", "planned", "status", "exception", "verdict"])
    report.write_findings(rv, out / "findings.csv")
    report.write_actions(rv, out / "actions.csv")
    return summary(d, rv)


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="freezeplan", description=__doc__)
    sub = p.add_subparsers(dest="cmd", required=True)
    dm = sub.add_parser("demo", help="write the fictional data to sample_data/ and build the outputs")
    dm.add_argument("--data", type=Path, default=Path("sample_data"))
    dm.add_argument("--out", type=Path, default=Path("output"))
    rv = sub.add_parser("review", help="build the outputs from your own files")
    rv.add_argument("data", type=Path, help="folder with services.csv, people.csv, rota.csv and optionally leave.csv and changes.csv")
    rv.add_argument("--out", type=Path, default=Path("output"))
    rv.add_argument("--title", help="title of the report and the pack")
    a = p.parse_args(argv)
    try:
        if a.cmd == "demo":
            simulate.write(a.data)
            sm = run(a.data, a.out)
        else:
            sm = run(a.data, a.out, a.title)
    except (FileNotFoundError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    print(f"{sm['status']}: rota coverage {sm['score']} % over {pl(sm['days'], 'freeze day')} and {pl(sm['teams'], 'team')}, "
          f"{pl(sm['gap_days'], 'team-day')} with no primary, {pl(sm['no_approver_days'], 'day')} with no emergency approver, "
          f"{pl(sm['in_freeze'], 'change')} inside the freeze, {sm['before']} to fix before it, {sm['red']} red and {sm['amber']} amber findings, "
          f"{pl(sm['decisions'], 'decision')}")
    print(f"outputs in {a.out}/: {', '.join(OUTPUTS)}")
    return 0
