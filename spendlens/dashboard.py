"""Write dashboard.html: one self-contained file, no internet needed, charts plus tables.

Charts are inline SVG drawn here; a few lines of script add hover tooltips. Every chart has a
table view beside it, so nothing depends on hovering or on colour alone.
"""

from __future__ import annotations

import html
from datetime import date
from pathlib import Path

import pandas as pd

from spendlens.results import Results
from spendlens.verdicts import DEFAULTS as VERDICT_DEFAULTS

DEMO_MARK = "Fictional demo company, synthetic data"
CODE_URL = "https://github.com/dhireshh/ai-spend-lens"
SERIES_URL = "https://github.com/dhireshh"
SERIES_TEXT = "Code for this dashboard: github.com/dhireshh/ai-spend-lens · Part 1 of a series. See all builds: github.com/dhireshh"

CSS = """
.viz-root{color-scheme:light;--surface-1:#ffffff;--page:#f9f9f9;--text-primary:#191919;--text-secondary:#666666;
--grid:#e7e7e7;--axis:#c2c2c2;--border:rgba(11,11,11,.10);--series-1:#257de0;--series-2:#f47230;--muted:#c2c2c2;
--good:#0aac23;--warning:#fbb315;--critical:#dc3c3d;--banner:#fff4d6;--banner-ink:#5c4300}
@media (prefers-color-scheme:dark){:root:where(:not([data-theme="light"])) .viz-root{color-scheme:dark;
--surface-1:#191919;--page:#0b0b0b;--text-primary:#efefef;--text-secondary:#9c9c9c;--grid:#303030;--axis:#474747;
--border:rgba(255,255,255,.10);--series-1:#338ced;--series-2:#e76624;--muted:#5a5a5a;--banner:#3a2e0a;--banner-ink:#ffe3a1}}
*{box-sizing:border-box}
body{margin:0;font-family:system-ui,-apple-system,"Segoe UI",sans-serif;background:var(--page);color:var(--text-primary);line-height:1.45}
.viz-root{background:var(--page);color:var(--text-primary);min-height:100vh}
.banner{position:sticky;top:0;z-index:5;background:var(--banner);color:var(--banner-ink);text-align:center;
font-weight:600;font-size:14px;padding:6px 12px;border-bottom:1px solid var(--border)}
main{max-width:1120px;margin:0 auto;padding:24px 20px 48px}
header h1{font-size:26px;margin:8px 0 4px}
.sub{color:var(--text-secondary);font-size:14px;margin:0}
.card{background:var(--surface-1);border:1px solid var(--border);border-radius:10px;padding:20px 22px;margin:18px 0}
h2{font-size:19px;margin:0 0 4px}
h3{font-size:15px;margin:16px 0 6px}
.lede{color:var(--text-secondary);margin:0 0 14px;font-size:14px}
.heroes{display:grid;grid-template-columns:1fr 1fr;gap:18px}@media (max-width:820px){.heroes{grid-template-columns:1fr}}
.hero-num{font-size:48px;font-weight:650;line-height:1.05;margin:6px 0}
.tiles{display:grid;grid-template-columns:repeat(auto-fit,minmax(200px,1fr));gap:12px;margin-top:16px}
.tile{border:1px solid var(--border);border-radius:8px;padding:12px 14px}
.tile .label{color:var(--text-secondary);font-size:13px}
.tile .value{font-size:26px;font-weight:600;margin:2px 0}
.tile .note{color:var(--text-secondary);font-size:12.5px}
.grid2{display:grid;grid-template-columns:1fr 1fr;gap:18px}
@media (max-width:820px){.grid2{grid-template-columns:1fr}}
table{border-collapse:collapse;width:100%;font-size:13.5px}
th,td{text-align:left;padding:6px 8px;border-bottom:1px solid var(--grid);vertical-align:top}
th{color:var(--text-secondary);font-weight:600;font-size:12.5px}
td.num,th.num{text-align:right;font-variant-numeric:tabular-nums;white-space:nowrap}
details{margin-top:10px}
summary{cursor:pointer;color:var(--text-secondary);font-size:13px}
.call{display:inline-flex;align-items:center;gap:6px;font-weight:700;font-size:12.5px;white-space:nowrap}
.call .dot{width:10px;height:10px;border-radius:50%}
.STOP .dot{background:var(--critical)} .FIX .dot{background:var(--warning)} .KEEP .dot{background:var(--good)}
.legend{display:flex;gap:16px;font-size:12.5px;color:var(--text-secondary);margin:4px 0 6px}
.legend i{display:inline-block;width:12px;height:12px;border-radius:3px;margin-right:6px;vertical-align:-2px}
svg text{fill:var(--text-secondary);font-size:12px;font-family:inherit}
svg .val{fill:var(--text-primary);font-weight:600}
svg .hit{cursor:default} svg .hit:hover,svg .hit:focus{opacity:.8;outline:none}
.gridline{stroke:var(--grid);stroke-width:1} .baseline{stroke:var(--axis);stroke-width:1}
#tip{position:fixed;pointer-events:none;background:var(--surface-1);color:var(--text-primary);border:1px solid var(--border);
border-radius:6px;padding:6px 9px;font-size:12.5px;box-shadow:0 2px 10px rgba(0,0,0,.12);display:none;z-index:10;max-width:260px}
#tip b{display:block;font-size:14px}
footer{color:var(--text-secondary);font-size:12.5px;margin-top:28px;border-top:1px solid var(--grid);padding-top:12px}
footer .series{margin-top:6px} footer .series a{color:inherit}
.main-tool{font-weight:700}
@media print{.banner{position:fixed;top:0;left:0;right:0}main{padding-top:40px}.card{break-inside:avoid}
details{display:block}details>*{display:block}footer .demo{position:fixed;bottom:0;left:0;right:0;text-align:center}}
"""

JS = """
(function(){var tip=document.getElementById('tip');
function show(e){var t=e.currentTarget;var r=t.getBoundingClientRect();tip.textContent='';
var b=document.createElement('b');b.textContent=t.getAttribute('data-value');tip.appendChild(b);
tip.appendChild(document.createTextNode(t.getAttribute('data-label')));tip.style.display='block';
var x=(e.clientX||r.left+r.width/2)+12,y=(e.clientY||r.top)+12;
if(x+270>window.innerWidth)x=x-290;tip.style.left=x+'px';tip.style.top=y+'px';}
function hide(){tip.style.display='none';}
document.querySelectorAll('.hit').forEach(function(el){el.addEventListener('pointermove',show);
el.addEventListener('focus',show);el.addEventListener('pointerleave',hide);el.addEventListener('blur',hide);});})();
"""


def esc(x) -> str:
    return html.escape(str(x), quote=True)


def nzd(usd: float, fx: float, decimals: int = 0) -> str:
    return f"NZ${usd * fx:,.{decimals}f}"


def usd(v: float, decimals: int = 0) -> str:
    return f"US${v:,.{decimals}f}"


def nice_max(v: float) -> tuple[float, float]:
    """A clean axis top and step for values up to v."""
    if v <= 0:
        return 1.0, 1.0
    import math
    raw = v / 4
    mag = 10 ** math.floor(math.log10(raw))
    step = next(m * mag for m in (1, 2, 2.5, 5, 10) if m * mag >= raw)
    return step * math.ceil(v / step), step


def compact(v: float) -> str:
    if abs(v) >= 10000:
        return f"{v / 1000:,.0f}K"
    return f"{v:,.0f}"


def bar_path(x0, y, length, thick, r=4) -> str:
    """Horizontal bar, square at the baseline, 4px rounded at the tip."""
    if length <= 0:
        return ""
    r = min(r, length, thick / 2)
    x1 = x0 + length
    return (f"M{x0:.1f},{y:.1f} H{x1 - r:.1f} Q{x1:.1f},{y:.1f} {x1:.1f},{y + r:.1f} "
            f"V{y + thick - r:.1f} Q{x1:.1f},{y + thick:.1f} {x1 - r:.1f},{y + thick:.1f} H{x0:.1f} Z")


def col_path(x, y_base, height, width, r=4, round_top=True) -> str:
    if height <= 0:
        return ""
    r = min(r, height, width / 2) if round_top else 0
    y1 = y_base - height
    return (f"M{x:.1f},{y_base:.1f} V{y1 + r:.1f} Q{x:.1f},{y1:.1f} {x + r:.1f},{y1:.1f} "
            f"H{x + width - r:.1f} Q{x + width:.1f},{y1:.1f} {x + width:.1f},{y1 + r:.1f} V{y_base:.1f} Z")


def hbars(items: list[tuple[str, float, str, str]], width=520, label_w=170, thick=16, gap=10,
          title="") -> str:
    """Ranked horizontal bars. items: (label, value, colour var, tooltip value text)."""
    vmax = max((v for _, v, _, _ in items), default=0) or 1
    plot_w = width - label_w - 90
    h = len(items) * (thick + gap) + 8
    out = [f'<svg viewBox="0 0 {width} {h}" width="100%" style="max-width:{width}px" role="img" '
           f'aria-label="{esc(title)}">']
    for i, (label, v, colour, tipv) in enumerate(items):
        y = 4 + i * (thick + gap)
        length = plot_w * v / vmax
        short = label if len(label) <= 26 else label[:25] + "…"
        out.append(f'<text x="{label_w - 8}" y="{y + thick - 4}" text-anchor="end">{esc(short)}</text>')
        out.append(f'<path d="{bar_path(label_w, y, length, thick)}" fill="var({colour})"/>')
        out.append(f'<text class="val" x="{label_w + length + 6:.1f}" y="{y + thick - 4}">{esc(tipv)}</text>')
        out.append(f'<rect class="hit" tabindex="0" x="0" y="{y - gap / 2}" width="{width}" height="{thick + gap}" '
                   f'fill="transparent" data-value="{esc(tipv)}" data-label="{esc(label)}"/>')
    out.append(f'<line class="baseline" x1="{label_w}" x2="{label_w}" y1="0" y2="{h}"/>')
    out.append("</svg>")
    return "".join(out)


def columns(labels: list[str], series: list[tuple[str, list[float], str]], fmt, width=520, height=230,
            title="", end_label=True) -> str:
    """Columns over time; several series stack with a 2px surface gap. series: (name, values, colour var)."""
    left, bottom, top = 52, 26, 18
    plot_h = height - bottom - top
    totals = [sum(s[1][i] for s in series) for i in range(len(labels))]
    vmax, step = nice_max(max(totals) if totals else 0)
    band = (width - left - 8) / max(len(labels), 1)
    colw = min(24 * 1.6, band * 0.55)
    base = top + plot_h
    out = [f'<svg viewBox="0 0 {width} {height}" width="100%" style="max-width:{width}px" role="img" '
           f'aria-label="{esc(title)}">']
    t = 0.0
    while t <= vmax + 1e-9:
        y = base - plot_h * t / vmax
        out.append(f'<line class="gridline" x1="{left}" x2="{width - 8}" y1="{y:.1f}" y2="{y:.1f}"/>')
        out.append(f'<text x="{left - 6}" y="{y + 4:.1f}" text-anchor="end">{compact(t)}</text>')
        t += step
    for i, lab in enumerate(labels):
        x = left + i * band + (band - colw) / 2
        y_base = base
        for k, (name, vals, colour) in enumerate(series):
            hgt = plot_h * vals[i] / vmax
            top_seg = k == len(series) - 1 or all(series[j][1][i] == 0 for j in range(k + 1, len(series)))
            gap = 2 if k > 0 and hgt > 2 else 0
            out.append(f'<path d="{col_path(x, y_base - gap, max(hgt - gap, 0), colw, round_top=top_seg)}" '
                       f'fill="var({colour})"/>')
            y_base -= hgt
        tipv = " · ".join(f"{n}: {fmt(v[i])}" for n, v, _ in series)
        out.append(f'<rect class="hit" tabindex="0" x="{left + i * band:.1f}" y="{top}" width="{band:.1f}" '
                   f'height="{plot_h}" fill="transparent" data-value="{esc(fmt(totals[i]))}" '
                   f'data-label="{esc(lab + (" · " + tipv if len(series) > 1 else ""))}"/>')
        out.append(f'<text x="{x + colw / 2:.1f}" y="{height - 8}" text-anchor="middle">{esc(lab)}</text>')
    if end_label and labels:
        i = len(labels) - 1
        x = left + i * band + band / 2
        y = base - plot_h * totals[i] / vmax - 6
        out.append(f'<text class="val" x="{x:.1f}" y="{y:.1f}" text-anchor="middle">{esc(fmt(totals[i]))}</text>')
    out.append(f'<line class="baseline" x1="{left}" x2="{width - 8}" y1="{base}" y2="{base}"/>')
    out.append("</svg>")
    return "".join(out)


def line(labels: list[str], values: list[float], fmt, mark: int | None, width=520, height=230, title="") -> str:
    left, bottom, top = 52, 26, 22
    plot_h = height - bottom - top
    vmax, step = nice_max(max(values) if values else 0)
    band = (width - left - 24) / max(len(labels) - 1, 1)
    base = top + plot_h
    pts = [(left + 8 + i * band, base - plot_h * v / vmax) for i, v in enumerate(values)]
    out = [f'<svg viewBox="0 0 {width} {height}" width="100%" style="max-width:{width}px" role="img" '
           f'aria-label="{esc(title)}">']
    t = 0.0
    while t <= vmax + 1e-9:
        y = base - plot_h * t / vmax
        out.append(f'<line class="gridline" x1="{left}" x2="{width - 8}" y1="{y:.1f}" y2="{y:.1f}"/>')
        out.append(f'<text x="{left - 6}" y="{y + 4:.1f}" text-anchor="end">{compact(t)}</text>')
        t += step
    area = f"M{pts[0][0]:.1f},{base} " + " ".join(f"L{x:.1f},{y:.1f}" for x, y in pts) + f" L{pts[-1][0]:.1f},{base} Z"
    out.append(f'<path d="{area}" fill="var(--series-1)" opacity="0.1"/>')
    out.append('<path d="' + "M" + " L".join(f"{x:.1f},{y:.1f}" for x, y in pts) +
               '" fill="none" stroke="var(--series-1)" stroke-width="2" stroke-linejoin="round" stroke-linecap="round"/>')
    for i, ((x, y), lab) in enumerate(zip(pts, labels)):
        if i == mark:
            out.append(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="5" fill="var(--critical)" stroke="var(--surface-1)" stroke-width="2"/>')
            out.append(f'<text class="val" x="{x:.1f}" y="{y - 10:.1f}" text-anchor="middle">{esc(fmt(values[i]))}</text>')
        out.append(f'<text x="{x:.1f}" y="{height - 8}" text-anchor="middle">{esc(lab)}</text>')
        out.append(f'<rect class="hit" tabindex="0" x="{x - band / 2:.1f}" y="{top}" width="{band:.1f}" height="{plot_h}" '
                   f'fill="transparent" data-value="{esc(fmt(values[i]))}" data-label="{esc(lab)}"/>')
    out.append(f'<line class="baseline" x1="{left}" x2="{width - 8}" y1="{base}" y2="{base}"/>')
    out.append("</svg>")
    return "".join(out)


def table(headers: list[str], rows: list[list], num_cols: set[int] = frozenset(), raw_cols: set[int] = frozenset()) -> str:
    th = "".join(f'<th class="num">{esc(h)}</th>' if i in num_cols else f"<th>{esc(h)}</th>"
                 for i, h in enumerate(headers))
    body = []
    for r in rows:
        tds = []
        for i, v in enumerate(r):
            content = v if i in raw_cols else esc(v)
            tds.append(f'<td class="num">{content}</td>' if i in num_cols else f"<td>{content}</td>")
        body.append("<tr>" + "".join(tds) + "</tr>")
    return f"<table><thead><tr>{th}</tr></thead><tbody>{''.join(body)}</tbody></table>"


def details(label: str, inner: str) -> str:
    return f"<details><summary>{esc(label)}</summary>{inner}</details>"


def call_badge(call: str) -> str:
    return f'<span class="call {call}"><span class="dot"></span>{call}</span>'


def mon(p: pd.Period) -> str:
    return p.strftime("%b %Y")


# ---------------- sections ----------------
# Privacy: nothing below prints a person's name or email. People appear as teams, counts or
# ranks. Named people go only to licence_actions.csv.

def headlines(r: Results) -> dict[str, str]:
    """The two headline numbers and their explanations, shared with the PDF."""
    fx = r.fx
    rec = r.recoverable_monthly_usd
    vc = r.value_check
    n = len(r.concentration.top)
    return {
        "seat_label": "Seat spend that could be recovered",
        "seat_value": f"{nzd(rec, fx)} a month",
        "seat_note": (f"Seats nobody uses or that duplicate another tool the same person uses more. "
                      f"{nzd(rec * 12, fx)} a year ({usd(rec)} a month as billed)."),
        "usage_label": "Usage spend that needs a value check",
        "usage_value": f"{nzd(vc['total_usd'], fx)} a month",
        "usage_note": (f"Token spend by the top {n} people ({nzd(vc['top_people_usd'], fx)}) plus spend with no "
                       f"named owner ({nzd(vc['unowned_usd'], fx)}). Not waste, but nobody has checked what it buys."),
        "basis": f"Both based on {mon(r.month)}.",
    }


def findings(r: Results) -> dict[str, str]:
    """One plain sentence per finding, shared with the PDF. Team level only."""
    fx = r.fx
    cop = r.copilot_idle
    last = cop[cop["month"] == r.month]
    c = r.concentration
    ov = r.overlap
    out = {}
    if len(last):
        lc = last.iloc[0]
        teams = r.idle_teams()
        worst = teams[teams["seats"] >= 5].head(1)
        worst_txt = ""
        if len(worst):
            w = worst.iloc[0]
            worst_txt = (f" The worst team is {w['team']}: {int(w['idle_seats'])} of its {int(w['seats'])} "
                         f"Copilot seats were barely used.")
        out["idle"] = (f"{lc['idle_share']:.0%} of Microsoft 365 Copilot seats were barely used in {mon(r.month)} "
                       f"({int(lc['idle_seats'])} of {int(lc['seats'])} seats had fewer than "
                       f"{r.settings.min_active_days} active days), costing {nzd(lc['idle_cost_usd'], fx)} a month."
                       f"{worst_txt}")
    teams = c.top["team"].value_counts()
    team_txt = ", ".join(f"{n} in {t}" for t, n in teams.items())
    out["concentration"] = (f"{len(c.top)} people ({team_txt}) drive {c.top_share:.0%} of named token spend "
                            f"({nzd(c.top['usage_cost_usd'].sum(), fx)} of {nzd(c.named_total_usd, fx)} over the period).")
    if len(ov):
        group, g = next(iter(ov.groupby("group")))
        tools = sorted(g["tool"].unique())
        team = g["team"].value_counts().index[0]
        dup = g.loc[g["is_duplicate"], "seat_cost_usd"].sum()
        out["overlap"] = (f"{g['person_id'].nunique()} people, mostly in {team}, pay for up to "
                          f"{g.groupby('person_id').size().max()} {group} that do the same job ({', '.join(tools)}). "
                          f"The extra seats cost {nzd(dup, fx)} a month.")
    flagged = r.spikes[r.spikes["flagged"]]
    if len(flagged):
        s = flagged.sort_values("increase_pct", ascending=False).iloc[0]
        out["spike"] = (f"{r.team_label(s['source'])} ({s['tool']}) jumped {s['increase_pct']:.0f}% in "
                        f"{mon(s['month'])}, from {nzd(s['previous_usd'], fx)} to {nzd(s['spend_usd'], fx)}, and "
                        f"nobody is named as its owner.")
    else:
        out["spike"] = "No cost spike without an owner was found."
    return out


def render(r: Results, out_path: Path, pseudonymised: bool) -> Path:
    s = r.settings
    fx = r.fx
    ms = sorted(r.rows["month"].unique())
    mlabels = [m.strftime("%b") for m in ms]
    f = findings(r)
    hl = headlines(r)
    demo = s.is_demo
    parts = []

    period = f"{r.rows['date'].min():%-d %B %Y} to {r.rows['date'].max():%-d %B %Y}"
    parts.append(f"""<header><h1>AI spend review: {esc(s.company)}</h1>
<p class="sub">{esc(period)}. {esc(s.rate_label)} Teams only: named people are in licence_actions.csv, for the
licence admin.</p></header>""")

    cop = r.copilot_idle
    last_cop = cop[cop["month"] == r.month]
    c = r.concentration
    flagged = r.spikes[r.spikes["flagged"]]
    tiles = [("Total AI spend", nzd(r.total_usd, fx), f"{usd(r.total_usd)} over {len(ms)} months")]
    if len(last_cop):
        lc = last_cop.iloc[0]
        tiles.append(("Copilot seats barely used", f"{int(lc['idle_seats'])} of {int(lc['seats'])}",
                      f"{lc['idle_share']:.0%} in {mon(r.month)}"))
    tiles.append((f"Token spend from top {len(c.top)} people", f"{c.top_share:.0%}",
                  f"of {nzd(c.named_total_usd, fx)} named spend"))
    if len(flagged):
        sp = flagged.sort_values("increase_pct", ascending=False).iloc[0]
        tiles.append(("Unowned cost spike", f"+{sp['increase_pct']:.0f}%",
                      f"{r.team_label(sp['source'])}, {mon(sp['month'])}"))
    tile_html = "".join(f'<div class="tile"><div class="label">{esc(a)}</div><div class="value">{esc(b)}</div>'
                        f'<div class="note">{esc(n)}</div></div>' for a, b, n in tiles)
    parts.append(f"""<section class="card"><div class="heroes">
<div><div class="sub">{esc(hl['seat_label'])}</div><div class="hero-num">{esc(hl['seat_value'])}</div>
<p class="lede">{esc(hl['seat_note'])}</p></div>
<div><div class="sub">{esc(hl['usage_label'])}</div><div class="hero-num">{esc(hl['usage_value'])}</div>
<p class="lede">{esc(hl['usage_note'])}</p></div></div>
<p class="lede">{esc(hl['basis'])}</p>
<div class="tiles">{tile_html}</div></section>""")

    # Scope: straight after the headline
    sc = r.scope
    team_rows = [[t, n, k] for t, n, k in sc.teams]
    tool_rows = [[x.tool, x.used_for, f"{int(x.seats):,}" if pd.notna(x.seats) else "Pay per use", x.active_users,
                  nzd(x.cost_usd, fx), x.source] for x in sc.tools.itertuples()]
    nc_items = "".join(f"<li>{esc(x)}</li>" for x in sc.not_covered) or "<li>Nothing listed in the settings.</li>"
    parts.append(f"""<section class="card"><h2>Scope</h2>
<p class="lede">{esc(sc.sentence)} The data covers {sc.covered_people:,} of {sc.headcount:,} staff
({sc.covered_share:.0%}): everyone who holds a seat or used a tool below.</p>
<div class="grid2"><div><h3>Teams</h3>{table(["Team", "Staff", "In the data"], team_rows, num_cols={1, 2})}</div>
<div><h3>Not covered</h3><p class="lede">Known or suspected to be in use, with no data. <strong>The totals on this
page do not include these.</strong></p><ul class="lede">{nc_items}</ul></div></div>
<h3>Tools in scope ({len(sc.tools)})</h3>
{table(["Tool", "Used for", "Seats", f"Active users, {mon(r.month)} (any use)", f"Cost, {mon(r.month)}", "Data source"],
       tool_rows, num_cols={2, 4})}
</section>""")

    vrows = [[call_badge(v.call), v.tool, nzd(v.monthly_cost_usd, fx), v.reason] for v in r.verdicts]
    parts.append(f"""<section class="card"><h2>Keep, fix or stop</h2>
<p class="lede">One call per tool, with the reason. Every call and its cost is based on {mon(r.month)}. The rules are
listed at the end.</p>
{table(["Call", "Tool", "Cost a month", "Why"], vrows, num_cols={2}, raw_cols={0})}</section>""")

    # Where the money goes
    bm = r.by_month
    month_chart = columns(mlabels, [("Spend", [v * fx for v in bm["total_cost_usd"]], "--series-1")],
                          lambda v: f"NZ${v:,.0f}", title="Total AI spend by month, NZD")
    bt = r.by_tool
    tool_chart = hbars([(t, v * fx, "--series-1", f"NZ${v * fx:,.0f}") for t, v in zip(bt["tool"], bt["total_cost_usd"])],
                       title="Spend by tool over the period, NZD")
    bteam = r.by_team
    team_chart = hbars([(t, v * fx, "--series-1", f"NZ${v * fx:,.0f}") for t, v in zip(bteam["team"], bteam["total_cost_usd"])],
                       width=760, label_w=190, title="Spend by team over the period, NZD")
    tm = r.by_tool_month.pivot_table(index="tool", columns="month", values="total_cost_usd", aggfunc="sum", fill_value=0)
    tm = tm.loc[bt["tool"]]
    tm_rows = [[t] + [nzd(tm.loc[t, m], fx) for m in ms] + [nzd(tm.loc[t].sum(), fx), usd(tm.loc[t].sum())]
               for t in tm.index]
    parts.append(f"""<section class="card"><h2>Where the money goes</h2>
<p class="lede">Seat licences plus usage charges, in NZ dollars. Shared services such as a chatbot count under the team
that runs them.</p>
<div class="grid2"><div><h3>By month</h3>{month_chart}</div><div><h3>By tool</h3>{tool_chart}</div></div>
<h3>By team</h3>{team_chart}
{details("Table: spend by tool and month", table(["Tool"] + mlabels + ["Total NZD", "Total USD"], tm_rows,
                                                    num_cols=set(range(1, len(ms) + 3))))}
{details("Table: spend by team", table(["Team", "Seats NZD", "Usage NZD", "Total NZD", "Total USD"],
     [[t, nzd(a, fx), nzd(b, fx), nzd(a + b, fx), usd(a + b)] for t, a, b in
      zip(bteam["team"], bteam["seat_cost_usd"], bteam["usage_cost_usd"])], num_cols={1, 2, 3, 4}))}
</section>""")

    # Finding 1: idle seats, by team
    if len(cop):
        used = [(n - i) for n, i in zip(cop["seats"], cop["idle_seats"])]
        idle_chart = columns(mlabels, [("Used", used, "--series-1"), ("Barely used", list(cop["idle_seats"]), "--series-2")],
                             lambda v: f"{v:,.0f} seats", title="Microsoft 365 Copilot seats, used and barely used",
                             width=760, end_label=False)
        idle_tbl = table(["Month", "Seats", "Barely used", "Share", "Cost of idle seats NZD", "USD"],
                         [[mon(x.month), x.seats, x.idle_seats, f"{x.idle_share:.0%}", nzd(x.idle_cost_usd, fx),
                           usd(x.idle_cost_usd)] for x in cop.itertuples()], num_cols={1, 2, 3, 4, 5})
        teams = r.idle_teams()
        team_tbl = table(["Team", "Copilot seats", "Barely used", "Share", "Cost of idle seats NZD"],
                         [[x.team, x.seats, x.idle_seats, f"{x.idle_share:.0%}", nzd(x.idle_cost_usd, fx)]
                          for x in teams.itertuples()], num_cols={1, 2, 3, 4})
        parts.append(f"""<section class="card"><h2>1. Copilot seats that sit idle</h2>
<p class="lede">{esc(f['idle'])} A seat is barely used when it has fewer than {s.min_active_days} active days in a month.</p>
<div class="legend"><span><i style="background:var(--series-1)"></i>Used</span>
<span><i style="background:var(--series-2)"></i>Barely used</span></div>
{idle_chart}{idle_tbl}
<h3>By team, {mon(r.month)}</h3>{team_tbl}
</section>""")

    oth = r.idle[(r.idle["tool"] != "Microsoft 365 Copilot") & (r.idle["month"] == r.month)]
    if len(oth):
        parts.append(f"""<section class="card"><h2>Idle seats in other tools</h2>
<p class="lede">{mon(r.month)}, the same month the calls use. Same rule: fewer than {s.min_active_days} active days.</p>
{table(["Tool", "Seats", "Barely used", "Share", "Cost of idle seats NZD"],
       [[x.tool, x.seats, x.idle_seats, f"{x.idle_share:.0%}", nzd(x.idle_cost_usd, fx)] for x in
        oth.sort_values("idle_share", ascending=False).itertuples()], num_cols={1, 2, 3, 4})}</section>""")

    # Finding 2: concentration, by rank and team
    per = (r.rows[(r.rows["usage_cost_usd"] > 0) & ~r.rows["is_service"]]
           .groupby(["person_id", "team"], as_index=False)["usage_cost_usd"].sum()
           .sort_values(["usage_cost_usd", "person_id"], ascending=[False, True]).reset_index(drop=True))
    top_n = len(c.top)
    # Bars are labelled by rank only; the team mix is in the finding sentence and the table below.
    bars = [(f"{i + 1}", v * fx, "--series-1", f"NZ${v * fx:,.0f}")
            for i, v in enumerate(per["usage_cost_usd"].head(top_n))]
    rest = per.iloc[top_n:]
    if len(rest):
        rest_usd = float(rest["usage_cost_usd"].sum())
        bars.append((f"Everyone else ({len(rest)} people)", rest_usd * fx, "--muted", f"NZ${rest_usd * fx:,.0f}"))
    by_team_tok = (per.groupby("team").agg(people=("person_id", "count"), usd=("usage_cost_usd", "sum"))
                   .sort_values("usd", ascending=False))
    top_by_team = per.head(top_n)["team"].value_counts()
    tok_rows = [[t, int(x.people), int(top_by_team.get(t, 0)), nzd(x.usd, fx), usd(x.usd),
                 f"{x.usd / c.named_total_usd:.0%}"] for t, x in by_team_tok.iterrows()]
    parts.append(f"""<section class="card"><h2>2. A few people drive most token spend</h2>
<p class="lede">{esc(f['concentration'])} Token spend is pay-per-use charges from APIs and usage-billed tools.
Shared services are kept out of this figure: they spent {nzd(c.service_total_usd, fx)} over the period. The chart
shows the top {top_n} by rank only.</p>
<div class="legend"><span><i style="background:var(--series-1)"></i>Top {top_n}</span>
<span><i style="background:var(--muted)"></i>Everyone else, together</span></div>
{hbars(bars, width=760, label_w=210, title=f"Token spend of the top {top_n} people by rank, and everyone else together, NZD")}
<h3>By team</h3>
{table(["Team", "People with token spend", f"In the top {top_n}", "NZD", "USD", "Share"], tok_rows, num_cols={1, 2, 3, 4, 5})}
</section>""")

    # Finding 3: overlap, by tool
    ov = r.overlap
    if len(ov):
        rows3 = []
        for t in sorted(ov["tool"].unique()):
            g = ov[ov["tool"] == t]
            rows3.append([t, len(g), int((~g["is_duplicate"]).sum()), int(g["is_duplicate"].sum()),
                          f"{g['active_days'].mean():.1f}", nzd(g.loc[g["is_duplicate"], "seat_cost_usd"].sum(), fx)])
        held = ov.groupby("person_id")["tool"].count().value_counts().sort_index(ascending=False)
        held_txt = "; ".join(f"{n} {'person holds' if n == 1 else 'people hold'} {k} of these tools" for k, n in held.items())
        parts.append(f"""<section class="card"><h2>3. Overlapping tools that do the same job</h2>
<p class="lede">{esc(f['overlap'])} Each person's main tool is the one they used on the most days over the period.
{esc(held_txt)}.</p>
{table(["Tool", "Seats held by people with overlap", "Main tool for", "Extra seats",
        f"Average active days, {mon(r.month)}", "Extra seats NZD a month"], rows3, num_cols={1, 2, 3, 4, 5})}
</section>""")

    # Finding 4: spikes
    spike_html = ""
    if len(flagged):
        sp = flagged.sort_values("increase_pct", ascending=False).iloc[0]
        src = r.rows[(r.rows["source"] == sp["source"])].groupby("month")["usage_cost_usd"].sum().reindex(ms, fill_value=0)
        spike_html = line(mlabels, [v * fx for v in src], lambda v: f"NZ${v:,.0f}", ms.index(sp["month"]),
                          title=f"{r.team_label(sp['source'])} monthly spend, NZD")
        spike_html = f"<h3>{esc(r.team_label(sp['source']))}: monthly spend</h3>{spike_html}"
    spike_rows = [[r.team_label(x.source), x.tool, mon(x.month), nzd(x.previous_usd, fx), nzd(x.spend_usd, fx),
                   f"+{x.increase_pct:.0f}%", "No" if x.flagged else "Yes", "Yes" if x.flagged else "No"]
                  for x in r.spikes.itertuples()]
    parts.append(f"""<section class="card"><h2>4. Cost spikes with no owner</h2>
<p class="lede">{esc(f['spike'])} A spike is usage spend that rises more than {s.spike_threshold_pct:.0f}% on the month
before and by more than {usd(s.spike_min_increase_usd)}. It is flagged when nobody is named as the owner.</p>
{spike_html}
{table(["Source", "Tool", "Month", "Month before", "Spend", "Rise", "Owner named", "Flagged"], spike_rows,
       num_cols={3, 4, 5}) if spike_rows else "<p>No spikes over the threshold.</p>"}
</section>""")

    t = {**VERDICT_DEFAULTS, **s.verdicts}
    groups = "; ".join(f"{g}: {', '.join(x)}" for g, x in s.overlap_groups.items()) or "none set"
    parts.append(f"""<section class="card"><h2>How this was worked out</h2>
<table><tbody>
<tr><td>Idle seat</td><td>A paid seat with fewer than {s.min_active_days} active days in a calendar month.</td></tr>
<tr><td>Seat spend that could be recovered</td><td>Seats in {mon(r.month)} that were idle, or that duplicate a tool the
same person uses more. Each seat is counted once.</td></tr>
<tr><td>Usage spend that needs a value check</td><td>In {mon(r.month)}: token spend by the top {len(c.top)} people over
the period, plus usage spend with no named owner.</td></tr>
<tr><td>Token spend</td><td>Pay-per-use charges (API usage and usage-billed tools), not seat licences.</td></tr>
<tr><td>Tools that do the same job</td><td>{esc(groups)}.</td></tr>
<tr><td>Spike</td><td>Usage spend up more than {s.spike_threshold_pct:.0f}% and more than
{usd(s.spike_min_increase_usd)} on the month before.</td></tr>
<tr><td>Keep, fix or stop</td><td>Based on {mon(r.month)}. Stop: {t['stop_idle_share']:.0%} or more of seats idle, or no
one relies on it most among tools that do the same job. Fix: {t['fix_idle_share']:.0%} or more of seats idle, only some
users rely on it, or spend with no owner. Keep: none of these. When usage is at least {t['value_usage_share']:.0%} of a
tool's cost and {int(t['value_max_people'])} or fewer people make up {t['value_people_share']:.0%} or more of it, the
call also asks for a check of what that usage produces.</td></tr>
<tr><td>Currency</td><td>Vendors bill in US dollars. {esc(s.rate_label)}</td></tr>
<tr><td>Privacy</td><td>Worked out on this computer from export files. Nothing was sent anywhere. This page shows teams
only; named people are in licence_actions.csv{", which uses pseudonyms" if pseudonymised else ""}.</td></tr>
</tbody></table></section>""")

    demo_banner = f'<div class="banner" role="note">{DEMO_MARK}</div>' if demo else ""
    demo_foot = f'<div class="demo"><strong>{DEMO_MARK}.</strong></div>' if demo else ""
    link = '<a href="{0}" target="_blank" rel="noopener">{1}</a>'
    series_foot = ('<div class="series">Code for this dashboard: '
                   + link.format(CODE_URL, "github.com/dhireshh/ai-spend-lens")
                   + ' · Part 1 of a series. See all builds: '
                   + link.format(SERIES_URL, "github.com/dhireshh") + '</div>') if demo else ""
    page = f"""<!DOCTYPE html>
<html lang="en-NZ"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>AI spend review: {esc(s.company)}{" (" + DEMO_MARK + ")" if demo else ""}</title>
<style>{CSS}</style></head>
<body><div class="viz-root">{demo_banner}<main>{"".join(parts)}
<footer>{demo_foot}{esc(s.rate_label)} Generated {date.today():%-d %B %Y} by AI spend lens.{series_foot}</footer>
</main><div id="tip" role="tooltip"></div></div><script>{JS}</script></body></html>"""
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(page, encoding="utf-8")
    return out_path
