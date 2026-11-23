"""Outputs: report.html (score and tiles, what to fix before the freeze, decisions, the rota as a calendar, every finding by
area, teams, people, approvers and changes), freeze-pack.md (one page for the last CAB before the freeze) and the CSVs:
coverage, teams, oncall-load, approvers, changes-review, findings and actions."""
from __future__ import annotations

import csv
import html
from datetime import date
from pathlib import Path

from .checks import AREAS, Review, pl, summary
from .model import FILES, Data

e = html.escape


def write_csv(path: Path, rows: list[dict], header: list[str]) -> None:
    with open(path, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=header, lineterminator="\n", extrasaction="ignore")
        w.writeheader()
        w.writerows([{k: ("" if r.get(k) is None else r.get(k)) for k in header} for r in rows])


def _when(x) -> str:
    return "" if not x else f"{x:%a %d %b %Y}"


def write_findings(rv: Review, path: Path) -> None:
    write_csv(path, [{"severity": f.severity, "area": AREAS[f.area], "code": f.code, "subject": f.subject, "finding": f.text,
                      "before_freeze": "yes" if f.before else "", "owner": f.owner, "due": f.due.strftime("%Y-%m-%d") if f.due else "",
                      "action": f.action} for f in rv.findings],
              ["severity", "area", "code", "subject", "finding", "before_freeze", "owner", "due", "action"])


def write_actions(rv: Review, path: Path) -> None:
    write_csv(path, [{"ref": f"A{n:03d}", "severity": f.severity, "action": f.action, "subject": f.subject, "owner": f.owner,
                      "due": f.due.strftime("%Y-%m-%d") if f.due else "", "done": ""} for n, f in enumerate(rv.findings, 1)],
              ["ref", "severity", "action", "subject", "owner", "due", "done"])


def _trend(d: Data, rv: Review) -> str:
    p = d.settings.previous_score
    if p is None:
        return ""
    diff = round(rv.score - p, 1)
    return f"{'+' if diff >= 0 else ''}{diff} points on last year's freeze ({p} %)"


def _period(d: Data) -> str:
    s = d.settings
    return f"{s.freeze_start:%a %d %b %H:%M} to {s.freeze_end:%a %d %b %Y %H:%M}"


def pack_md(d: Data, rv: Review, title: str) -> str:
    sm = summary(d, rv)
    out = [f"# {title}", "", f"Freeze {_period(d)} · {sm['days']} days ({sm['holidays']} holidays) · {sm['teams']} teams · {sm['people']} people on call · "
           f"reviewed {d.settings.review:%a %d %b %Y}", "",
           f"**Result: {rv.status}** · rota coverage **{rv.score} %**" + (f" · {_trend(d, rv)}" if _trend(d, rv) else ""), "",
           "## Fix before the freeze", ""]
    out += [f"{b['order']}. **{b['subject']}** · {b['code']} ({b['severity']}) → {b['fix']} · {b['owner']} · by {b['by']}" for b in rv.before] or ["Nothing to fix."]
    out += ["", "## Headlines", "",
            f"- {pl(sm['gap_days'], 'team-day')} with no primary and {pl(sm['no_backup_days'], 'team-day')} with no secondary.",
            f"- {pl(sm['no_approver_days'], 'day')} with nobody to approve an emergency change.",
            f"- {pl(sm['in_freeze'], 'change')} planned inside the freeze without an exception; {pl(sm['exceptions'], 'approved exception')}.",
            f"- {sm['red']} red and {sm['amber']} amber findings, {pl(sm['decisions'], 'decision')}.", "", "## Decisions", ""]
    out += [f"{n}. **{x['decision']}** — {x['detail']} · {x['owner']} · by {_when(x['due'])}" for n, x in enumerate(rv.decisions, 1)] or ["None this time."]
    out += ["", "## Teams", "", "| Team | Tier | Services | No primary | No secondary | Coverage |", "|---|---|---:|---:|---:|---:|"]
    out += [f"| {t['team']} | {t['tier']} | {t['services']} | {t['no_primary']} | {t['no_secondary']} | {t['coverage']} % |" for t in rv.teams]
    out += ["", "## Changes around the freeze", "", "| Change | Service | Planned | Status | Verdict |", "|---|---|---|---|---|"]
    out += [f"| {c['change']} {c['title']} | {c['service']} | {c['planned']} | {c['status']}{' (exception)' if c['exception'] else ''} | {c['verdict']} |"
            for c in rv.changes]
    out += ["", "## Sources", ""] + [f"- {FILES[k]} ({k}): {v} rows" for k, v in d.sources.items()]
    out += ["", "## Notes", "", "- Freeze dates, holidays and limits are this organisation's own policy (settings.json).",
            "- Day by day: coverage.csv; people: oncall-load.csv; every finding and action: findings.csv and actions.csv.", ""]
    return "\n".join(out)


CSS = """
:root{--bg:#f2eee6;--card:#fbf8f3;--ink:#0e1a24;--muted:#5d6670;--line:#e2dccf;--ok:#1e7a4c;--warn:#a46200;--bad:#b42318;--track:#e8e2d6;--hol:#efe3cf}
@media (prefers-color-scheme:dark){:root{--bg:#0e1a24;--card:#142331;--ink:#f2eee6;--muted:#a9b3bb;--line:#24364a;--ok:#4cc38a;
--warn:#f0a83a;--bad:#f2685c;--track:#2b333b;--hol:#2a3442}}
*{box-sizing:border-box}body{border-top:4px solid #c4672b}h1{font-weight:800;letter-spacing:-.025em;text-transform:uppercase;line-height:1.05}h1::before{content:"IGG · IT Ops toolkit";display:block;font:600 11px/1.4 ui-monospace,SFMono-Regular,Menlo,monospace;letter-spacing:.14em;text-transform:uppercase;color:#c4672b;margin-bottom:10px}body{margin:0;background:var(--bg);color:var(--ink);font:15px/1.5 system-ui,-apple-system,Segoe UI,sans-serif}
main{max-width:1100px;margin:0 auto;padding:28px 18px 60px}h1{font-size:26px;margin:0 0 4px}h2{font-size:18px;margin:34px 0 12px}
.muted{color:var(--muted)}.tiles{display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:10px;margin-top:20px}
.tile{background:var(--card);border:1px solid var(--line);border-radius:10px;padding:14px 16px}.tile b{display:block;font-size:24px}
.overall{display:inline-block;margin-top:14px;padding:6px 14px;border-radius:99px;font-weight:700;border:2px solid currentColor}
table{width:100%;border-collapse:collapse;background:var(--card);border:1px solid var(--line);border-radius:10px;overflow:hidden}
th,td{text-align:left;padding:8px 10px;border-bottom:1px solid var(--line);vertical-align:top}
th{font-size:12px;text-transform:uppercase;letter-spacing:.04em;color:var(--muted)}tr:last-child td{border-bottom:0}.wrap{overflow-x:auto}
.num{text-align:right;font-variant-numeric:tabular-nums;white-space:nowrap}
.pill{display:inline-block;white-space:nowrap;padding:1px 8px;border-radius:99px;font-size:12px;font-weight:600;border:1px solid currentColor}
.red{color:var(--bad)}.amber{color:var(--warn)}.green{color:var(--ok)}td.fix{font-size:13px;color:var(--muted);min-width:200px;max-width:340px}
.bar{display:inline-block;width:90px;height:8px;border-radius:4px;background:var(--track);vertical-align:middle;margin-right:8px;overflow:hidden}
.bar i{display:block;height:100%}.brk{overflow-wrap:anywhere;word-break:break-word}footer{margin-top:40px;font-size:13px}
table.cal th,table.cal td{padding:4px 3px;text-align:center;font-size:11px;border-left:1px solid var(--line)}table.cal td.t{text-align:left;font-size:13px;white-space:nowrap;padding:6px 10px}
table.cal th.h{background:var(--hol)}.c{display:block;width:100%;min-width:22px;height:22px;border-radius:4px;line-height:22px;font-weight:700;color:#fff}
.c.ok{background:var(--ok)}.c.half{background:var(--warn)}.c.none{background:var(--bad)}.legend span{margin-right:14px}
"""


def _pill(x: str) -> str:
    return f"<span class='pill {x.lower()}'>{e(x)}</span>"


def _table(head: list[str], rows: list[str], empty: str = "Nothing to show.", cls: str = "") -> str:
    if not rows:
        rows = [f"<tr><td colspan='{len(head)}'>{e(empty)}</td></tr>"]
    return f"<div class='wrap'><table{f' class={cls!r}' if cls else ''}><tr>" + "".join(f"<th>{e(h)}</th>" for h in head) + "</tr>" + "".join(rows) + "</table></div>"


def _bar(score: float, s) -> str:
    cls = "ok" if score >= s.score_amber else "warn" if score >= s.score_red else "bad"
    return f"<span class='bar'><i style='width:{max(0, min(100, score)):.0f}%;background:var(--{cls})'></i></span>{score} %"


def _calendar(d: Data, rv: Review) -> str:
    hol = set(d.settings.holidays)
    head = "<tr><th></th>" + "".join(f"<th class='{'h' if x in hol else ''}' title='{x:%a %d %b}'>{x:%a}<br>{x.day}</th>" for x in rv.days) + "</tr>"
    rows = []
    teams = [t["team"] for t in rv.teams]
    by = {(r["team"], r["date"]): r for r in rv.coverage}
    for t in teams:
        cells = []
        for x in rv.days:
            r = by.get((t, x.isoformat()))
            if not r:
                cells.append("<td></td>")
                continue
            got, need = (int(v) for v in r["covered"].split("/"))
            cls = "ok" if got == need else "none" if got == 0 or not r["primary"] else "half"
            mark = "✓" if cls == "ok" else "!" if cls == "half" else "✕"
            tip = f"{x:%a %d %b} · {t}: {r['primary'] or 'no primary'} / {r['secondary'] or 'no secondary'} · {r['status']}"
            cells.append(f"<td><span class='c {cls}' title='{e(tip, quote=True)}'>{mark}</span></td>")
        rows.append(f"<tr><td class='t'>{e(t)}</td>{''.join(cells)}</tr>")
    return (f"<div class='wrap'><table class='cal'>{head}{''.join(rows)}</table></div>"
            "<p class='muted small legend'><span>✓ covered</span><span>! partly covered (no secondary, on leave or same person)</span>"
            "<span>✕ no primary</span><span>shaded: holiday</span></p>")


def render_html(d: Data, rv: Review, title: str) -> str:
    s, sm = d.settings, summary(d, rv)
    h = ["<!doctype html><html lang='en'><head><meta charset='utf-8'><meta name='viewport' content='width=device-width,initial-scale=1'>",
         f"<title>{e(title)}</title><style>{CSS}</style></head><body><main>",
         f"<h1>{e(title)}</h1><p class='muted'>Freeze {e(_period(d))} · {sm['days']} days ({sm['holidays']} holidays) · reviewed {s.review:%a %d %b %Y} · "
         + ", ".join(f"{FILES[k]} ({v})" for k, v in d.sources.items()) + "</p>",
         f"<span class='overall {rv.status.lower()}'>{rv.status} · rota coverage {rv.score} %</span>"
         + (f" <span class='muted'>{e(_trend(d, rv))}</span>" if _trend(d, rv) else ""), "<div class='tiles'>"]
    tiles = [("Rota coverage", f"{rv.score} %"), ("Freeze days", sm["days"]), ("Teams", sm["teams"]), ("People on call", sm["people"]),
             ("Days with no approver", sm["no_approver_days"]), ("Changes in the freeze", sm["in_freeze"]), ("Fix before the freeze", sm["before"]),
             ("Red findings", sm["red"])]
    h += [f"<div class='tile'><span class='muted'>{e(k)}</span><b>{e(str(v))}</b></div>" for k, v in tiles] + ["</div>"]
    h.append("<h2>The rota, day by day</h2>")
    h.append(_calendar(d, rv))
    h.append(f"<h2>Fix before the freeze <span class='muted'>({s.freeze_start:%a %d %b %H:%M})</span></h2>")
    h.append(_table(["#", "", "Code", "What", "Fix", "Owner", "By"], [f"<tr><td class='num'>{b['order']}</td><td>{_pill(b['severity'])}</td><td>{e(b['code'])}</td>"
                    f"<td class='brk'>{e(b['subject'])}</td><td class='fix'>{e(b['fix'])}</td><td>{e(b['owner'])}</td><td class='num'>{e(b['by'])}</td></tr>"
                    for b in rv.before], "Nothing to fix before the freeze."))
    h.append("<h2>Decisions</h2>")
    h.append(_table(["Decision", "Detail", "Owner", "Due"], [f"<tr><td><b>{e(x['decision'])}</b></td><td class='brk'>{e(x['detail'])}</td>"
                    f"<td>{e(x['owner'])}</td><td class='num'>{e(_when(x['due']))}</td></tr>" for x in rv.decisions], "No decisions this time."))
    for area, label in AREAS.items():
        fs = [f for f in rv.findings if f.area == area]
        h.append(f"<h2>{e(label)} <span class='muted'>({len(fs)})</span></h2>")
        h.append(_table(["", "Code", "Finding", "Action", "Owner", "Due"], [f"<tr><td>{_pill(f.severity)}</td><td>{e(f.code)}</td>"
                        f"<td class='brk'>{e(f.text)}</td><td class='fix'>{e(f.action)}</td><td>{e(f.owner)}</td><td class='num'>{e(_when(f.due))}</td></tr>"
                        for f in fs], "Nothing to report."))
    h.append("<h2>Teams</h2>")
    h.append(_table(["Team", "Tier", "Services", "Days on the rota", "No primary", "No secondary", "Coverage"],
                    [f"<tr><td>{e(t['team'])}</td><td>{e(t['tier'])}</td><td class='num'>{t['services']}</td><td class='num'>{t['days_on_rota']}</td>"
                     f"<td class='num'>{t['no_primary']}</td><td class='num'>{t['no_secondary']}</td><td>{_bar(t['coverage'], s)}</td></tr>" for t in rv.teams]))
    h.append("<h2>People on call</h2>")
    h.append(_table(["Person", "Team", "Primary days", "Secondary days", "Longest run", "Holidays", "Phone", "Access tested", "Findings"],
                    [f"<tr><td>{e(p['person'])}</td><td>{e(p['team'])}</td><td class='num'>{p['primary_days']}</td><td class='num'>{p['secondary_days']}</td>"
                     f"<td class='num'>{p['longest_run']}</td><td class='num'>{p['holidays']}</td><td>{e(p['phone'])}</td><td class='num'>{e(p['access_tested'])}</td>"
                     f"<td>{e(p['findings'])}</td></tr>" for p in rv.load]))
    h.append("<h2>Changes around the freeze</h2>")
    h.append(_table(["Change", "Service", "Planned", "Status", "Verdict"], [f"<tr><td class='brk'><b>{e(c['change'])}</b> {e(c['title'])}</td><td>{e(c['service'])}</td>"
                    f"<td class='num'>{e(c['planned'])}</td><td>{e(c['status'])}{' · exception' if c['exception'] else ''}</td><td>{e(c['verdict'])}</td></tr>"
                    for c in rv.changes], "No changes in changes.csv."))
    gaps = [a for a in rv.approvers if not a["count"]]
    h.append("<h2>Emergency approvers</h2>")
    h.append(_table(["Day", "Available"], [f"<tr><td class='num'>{e(date.fromisoformat(a['date']).strftime('%a %d %b'))}</td>"
                    f"<td class='{'red' if not a['count'] else ''}'>{e(a['available'] or 'nobody')}</td></tr>" for a in rv.approvers]))
    h.append(f"<footer class='muted'>Coverage counts the slots the rota needs: a primary every day for every team, and a different secondary for teams "
             f"with critical or high services; a slot held by somebody on leave does not count. {len(gaps)} days without an approver. "
             "Freeze dates, holidays and limits are this organisation's policy (settings.json).</footer></main></body></html>")
    return "\n".join(h)
