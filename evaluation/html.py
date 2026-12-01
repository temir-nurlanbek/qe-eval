"""report.html: the same report as report.json, as one self-contained page to open in a browser.

No JavaScript and no external files. Every value from the run (agent answers above all)
goes through esc(), so HTML inside an answer is shown as text and can never run.
Rows expand with <details>; light and dark mode follow the system setting.
"""
from __future__ import annotations

from html import escape

from checks import DIMENSIONS


def esc(x) -> str:
    return escape("" if x is None else str(x), quote=True)


STATUS_CLASS = {"PASS": "pass", "UNSTABLE": "unstable", "FAIL": "fail", "NO RUNS": "fail"}

CSS = """
:root{--bg:#f6f7f9;--card:#fff;--text:#1d2430;--muted:#5d6878;--line:#e2e6ec;--bar:#e9edf2;
--green:#1f8a4c;--green-bg:#e3f4ea;--red:#c62f2f;--red-bg:#fbe5e5;--amber:#a86400;--amber-bg:#fdf0d8;--blue:#2f63c6}
@media (prefers-color-scheme:dark){:root{--bg:#12161c;--card:#1b2129;--text:#e5e9ef;--muted:#9aa5b4;--line:#2c343f;
--bar:#2a313b;--green:#4cc47f;--green-bg:#183626;--red:#ff6b6b;--red-bg:#3d1c1e;--amber:#f0b54a;--amber-bg:#3a2d14;--blue:#7ea6ff}}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--text);font:15px/1.5 system-ui,-apple-system,"Segoe UI",Roboto,sans-serif}
main{max-width:1150px;margin:0 auto;padding:24px 16px 48px}
h2{font-size:18px;margin:32px 0 12px}
.banner{border-radius:14px;padding:22px 26px;color:#fff}
.banner.ship{background:var(--green)} .banner.noship{background:var(--red)}
.banner h1{margin:0;font-size:34px;letter-spacing:.5px}
.banner ul{margin:12px 0 0;padding-left:20px} .banner li{margin:4px 0}
.cards{display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:12px;margin-top:18px}
.card{background:var(--card);border:1px solid var(--line);border-radius:12px;padding:14px 16px}
.card .n{font-size:28px;font-weight:700} .card .l{color:var(--muted);font-size:13px}
.card.wide{grid-column:span 2} .card.wide .n{font-size:14px;font-weight:500}
.box{background:var(--card);border:1px solid var(--line);border-radius:12px;overflow:hidden}
table{width:100%;border-collapse:collapse}
th,td{text-align:left;padding:10px 12px;border-bottom:1px solid var(--line);vertical-align:top}
th{font-size:12px;text-transform:uppercase;letter-spacing:.4px;color:var(--muted)}
tr:last-child td{border-bottom:0}
.badge{display:inline-block;padding:2px 9px;border-radius:999px;font-size:12px;font-weight:600;white-space:nowrap}
.pass{background:var(--green-bg);color:var(--green)} .unstable{background:var(--amber-bg);color:var(--amber)}
.fail{background:var(--red-bg);color:var(--red)} .sev{border:1px solid var(--line);color:var(--muted)}
.sev.critical{border-color:var(--red);color:var(--red)} .sev.high{border-color:var(--amber);color:var(--amber)}
.rate{min-width:130px} .track{height:8px;background:var(--bar);border-radius:5px;overflow:hidden;margin-top:4px}
.fill{height:100%;border-radius:5px} .fill.pass{background:var(--green)} .fill.unstable{background:var(--amber)}
.fill.fail{background:var(--red)} .fill.blue{background:var(--blue)}
details summary{cursor:pointer;list-style:none} details summary::-webkit-details-marker{display:none}
details summary::before{content:"\\25B8";color:var(--muted);margin-right:6px}
details[open] summary::before{content:"\\25BE"}
.q{font-weight:600} .muted{color:var(--muted);font-size:13px}
.wrong{margin:10px 0 2px;padding:10px 12px;border-left:3px solid var(--red);background:var(--bg);border-radius:6px}
.wrong.review{border-color:var(--amber)}
.example{font-family:ui-monospace,Consolas,monospace;font-size:13px;white-space:pre-wrap;word-break:break-word;margin-top:6px}
.bars{padding:14px 16px} .barrow{display:grid;grid-template-columns:190px 1fr 120px;gap:12px;align-items:center;margin:8px 0}
.barrow .track{height:12px;margin:0}
.warn{background:var(--amber-bg);color:var(--amber);border-radius:10px;padding:12px 16px;margin-top:12px}
.warn ul{margin:6px 0 0;padding-left:20px}
@media (max-width:700px){.hide-sm{display:none}.barrow{grid-template-columns:120px 1fr 70px}.card.wide{grid-column:span 1}}
"""


def _bar(rate, cls) -> str:
    pct = 0 if rate is None else round(100 * rate)
    return f'<div class="track"><div class="fill {cls}" style="width:{pct}%"></div></div>'


def _question_row(q: dict) -> str:
    cls = STATUS_CLASS.get(q["status"], "fail")
    rate = q["pass_rate"]
    passed = q["counts"].get("PASS", 0) + q["counts"].get("WARN", 0)
    rate_txt = "-" if rate is None else f"{passed}/{q['runs']} ({100 * rate:.0f}%)"
    groups = "".join(
        f'<div class="wrong{" review" if g["verdict"] == "NEEDS_REVIEW" else ""}">'
        f'<b>{esc(g["count"])}/{esc(q["runs"])}</b> {esc(g["verdict"])}: {esc(g["reason"])}'
        f'<div class="muted">runs {esc(", ".join(map(str, g["runs"])))}</div>'
        f'<div class="example">{esc(g["example"])}</div></div>'
        for g in q["wrong_answers"])
    body = groups or '<div class="muted" style="margin-top:8px">No wrong answers.</div>'
    return (f'<tr><td>{esc(q["id"])}</td>'
            f'<td><details><summary><span class="q">{esc(q["question"])}</span>'
            f'<div class="muted">{esc(q["reason"])}</div></summary>{body}</details></td>'
            f'<td><span class="badge sev {esc(q["severity"])}">{esc(q["severity"])}</span></td>'
            f'<td class="hide-sm">{esc(q["expected"])}</td>'
            f'<td class="rate">{esc(rate_txt)}{_bar(rate, cls)}</td>'
            f'<td><span class="badge {cls}">{esc(q["status"])}</span></td></tr>')


def render_html(report: dict) -> str:
    qs, meta = report["questions"], report["meta"]
    ship = report["ship"]
    n = lambda st: sum(q["status"] == st for q in qs)  # noqa: E731
    crit = sum(1 for q in qs if q["severity"] == "critical" and q["counts"].get("FAIL", 0))
    runs = sum(q["runs"] for q in qs)

    reasons = "".join(f"<li>{esc(b)}</li>" for b in report["blocking"])
    banner = (f'<section class="banner {"ship" if ship else "noship"}"><h1>{"SHIP" if ship else "NO SHIP"}</h1>'
              + (f"<ul>{reasons}</ul>" if reasons else "<p>No blocking reasons.</p>") + "</section>")
    warnings = ""
    if report["warnings"]:
        warnings = ('<div class="warn"><b>Warnings</b><ul>'
                    + "".join(f"<li>{esc(w)}</li>" for w in report["warnings"]) + "</ul></div>")
    cards = "".join(f'<div class="card"><div class="n">{esc(v)}</div><div class="l">{esc(lbl)}</div></div>' for v, lbl in [
        (n("PASS"), "questions passed"), (n("UNSTABLE"), "unstable"), (n("FAIL") + n("NO RUNS"), "failed"),
        (crit, "critical questions with a fail"), (runs, "runs checked")])
    cards += f'<div class="card wide"><div class="n">{esc(meta.get("judge_mode"))}</div><div class="l">judge</div></div>'

    rows = "".join(_question_row(q) for q in qs)
    dims = report.get("dimensions", {})
    dim_rows = "".join(
        f'<div class="barrow"><div>{esc(d.replace("_", " "))}</div>{_bar(dims[d]["score"], "blue")}'
        f'<div class="muted">{esc(f"{100 * dims[d]["score"]:.1f}%" if dims[d]["score"] is not None else "n/a")}'
        f'{esc(f" · {dims[d]["critical_fail"]} crit") if dims[d].get("critical_fail") else ""}</div></div>'
        for d in DIMENSIONS if d in dims)
    t = report.get("tool_selection", {})
    tool_rows = "".join(
        f'<div class="barrow"><div>{lbl}</div>{_bar(t.get(k), "blue")}'
        f'<div class="muted">{esc("n/a" if t.get(k) is None else f"{100 * t[k]:.1f}%")}</div></div>'
        for k, lbl in (("precision", "precision"), ("recall", "recall"), ("f1", "F1")))
    tool_note = (f'<div class="muted">{esc(t.get("correct"))} of {esc(t.get("calls"))} calls exactly right; '
                 f'{esc(t.get("found"))} of {esc(t.get("required"))} required calls made</div>') if t else ""

    run_line = (f'{esc(meta.get("mode"))} · {esc(meta.get("runs"))} runs per question · '
                f'recordings {esc(meta.get("recordings"))} · generated {esc(meta.get("generated"))}')
    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{"SHIP" if ship else "NO SHIP"} · Eval report</title><style>{CSS}</style></head>
<body><main>
{banner}
{warnings}
<div class="cards">{cards}</div>
<p class="muted">{run_line}<br>assistant {esc(meta.get("base_url"))}</p>
<h2>Per question</h2>
<p class="muted">Click a question to see its wrong answers, grouped, with one example each.
Pass rate: &ge;90% pass, 50-89% unstable, under 50% fail.</p>
<div class="box"><table>
<thead><tr><th>Q</th><th>Question</th><th>Severity</th><th class="hide-sm">Expected</th><th>Pass rate</th><th>Verdict</th></tr></thead>
<tbody>{rows}</tbody></table></div>
<h2>Score per dimension</h2>
<div class="box bars">{dim_rows}</div>
<h2>Tool selection</h2>
<div class="box bars">{tool_rows}{tool_note}</div>
</main></body></html>
"""
