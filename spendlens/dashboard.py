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

DEMO_MARK = "Fictional demo company, synthetic data"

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
.hero-num{font-size:56px;font-weight:650;line-height:1.05;margin:6px 0}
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

def findings(r: Results) -> dict[str, str]:
    """One plain sentence per finding, shared with the PDF."""
    fx = r.fx
    cop = r.copilot_idle
    last = cop[cop["month"] == r.month]
    c = r.concentration
    ov = r.overlap
    out = {}
    if len(cop):
        lc = last.iloc[0]
        out["idle"] = (f"{lc['idle_share']:.0%} of Microsoft 365 Copilot seats were barely used in {mon(r.month)} "
                       f"({int(lc['idle_seats'])} of {int(lc['seats'])} seats had fewer than "
                       f"{r.settings.min_active_days} active days), costing {nzd(lc['idle_cost_usd'], fx)} a month.")
    out["concentration"] = (f"{len(c.top)} people drive {c.top_share:.0%} of named token spend "
                            f"({nzd(c.top['usage_cost_usd'].sum(), fx)} of {nzd(c.named_total_usd, fx)} over the period).")
    if len(ov):
        for group, g in ov.groupby("group"):
            tools = sorted(g["tool"].unique())
            people = g["person_id"].nunique()
            teams = g["team"].value_counts()
            team = teams.index[0]
            dup = g.loc[g["is_duplicate"], "seat_cost_usd"].sum()
            out["overlap"] = (f"{people} people, mostly in {team}, pay for up to {g.groupby('person_id').size().max()} "
                              f"{group} that do the same job ({', '.join(tools)}). "
                              f"The extra seats cost {nzd(dup, fx)} a month.")
            break
    flagged = r.spikes[r.spikes["flagged"]]
    if len(flagged):
        s = flagged.sort_values("increase_pct", ascending=False).iloc[0]
        out["spike"] = (f"{s['source']} ({s['tool']}) jumped {s['increase_pct']:.0f}% in {mon(s['month'])}, from "
                        f"{nzd(s['previous_usd'], fx)} to {nzd(s['spend_usd'], fx)}, and nobody is named as its owner.")
    else:
        out["spike"] = "No cost spike without an owner was found."
    return out


def render(r: Results, out_path: Path, pseudonymised: bool) -> Path:
    s = r.settings
    fx = r.fx
    ms = [m for m in sorted(r.rows["month"].unique())]
    mlabels = [m.strftime("%b") for m in ms]
    f = findings(r)
    rec = r.recoverable_monthly_usd
    demo = s.is_demo
    parts = []

    # Header and headline
    period = f"{r.rows['date'].min():%-d %B %Y} to {r.rows['date'].max():%-d %B %Y}"
    names_note = " Staff names are replaced with pseudonyms." if pseudonymised else ""
    parts.append(f"""<header><h1>AI spend review: {esc(s.company)}</h1>
<p class="sub">{esc(period)}. {esc(s.rate_label)}{esc(names_note)}</p></header>""")

    cop = r.copilot_idle
    last_cop = cop[cop["month"] == r.month]
    c = r.concentration
    flagged = r.spikes[r.spikes["flagged"]]
    tiles = [
        ("Total AI spend", nzd(r.total_usd, fx), f"{usd(r.total_usd)} over {len(ms)} months"),
    ]
    if len(last_cop):
        lc = last_cop.iloc[0]
        tiles.append(("Copilot seats barely used", f"{int(lc['idle_seats'])} of {int(lc['seats'])}",
                      f"{lc['idle_share']:.0%} in {mon(r.month)}"))
    tiles.append((f"Token spend from top {len(c.top)} people", f"{c.top_share:.0%}",
                  f"of {nzd(c.named_total_usd, fx)} named spend"))
    if len(flagged):
        sp = flagged.sort_values("increase_pct", ascending=False).iloc[0]
        tiles.append(("Unowned cost spike", f"+{sp['increase_pct']:.0f}%", f"{sp['source']}, {mon(sp['month'])}"))
    tile_html = "".join(f'<div class="tile"><div class="label">{esc(a)}</div><div class="value">{esc(b)}</div>'
                        f'<div class="note">{esc(n)}</div></div>' for a, b, n in tiles)
    parts.append(f"""<section class="card"><div class="label sub">Seat spend that could be recovered</div>
<div class="hero-num">{nzd(rec, fx)} a month</div>
<p class="lede">goes on seats nobody uses or that duplicate another tool the same person uses more.
That is {nzd(rec * 12, fx)} a year ({usd(rec)} a month as billed), based on {mon(r.month)}.</p>
<div class="tiles">{tile_html}</div></section>""")

    # Keep, fix or stop
    vrows = [[call_badge(v.call), v.tool, nzd(v.monthly_cost_usd, fx), v.reason] for v in r.verdicts]
    parts.append(f"""<section class="card"><h2>Keep, fix or stop</h2>
<p class="lede">One call per tool, with the reason. Monthly cost is {mon(r.month)}. The rules are listed at the end.</p>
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

    # Finding 1: idle seats
    if len(cop):
        used = [(n - i) for n, i in zip(cop["seats"], cop["idle_seats"])]
        idle_chart = columns(mlabels, [("Used", used, "--series-1"), ("Barely used", list(cop["idle_seats"]), "--series-2")],
                             lambda v: f"{v:,.0f} seats", title="Microsoft 365 Copilot seats, used and barely used",
                             width=760, end_label=False)
        idle_tbl = table(["Month", "Seats", "Barely used", "Share", "Cost of idle seats NZD", "USD"],
                         [[mon(x.month), x.seats, x.idle_seats, f"{x.idle_share:.0%}", nzd(x.idle_cost_usd, fx),
                           usd(x.idle_cost_usd)] for x in cop.itertuples()], num_cols={1, 2, 3, 4, 5})
        sm = r.seat_months
        idle_people = sm[(sm["month"] == r.month) & sm["idle"] & (sm["tool"] == "Microsoft 365 Copilot")]
        idle_people = idle_people.sort_values(["team", "person"])
        by_team = idle_people.groupby("team").size().sort_values(ascending=False)
        team_line = ", ".join(f"{t} {n}" for t, n in by_team.items())
        parts.append(f"""<section class="card"><h2>1. Copilot seats that sit idle</h2>
<p class="lede">{esc(f['idle'])} A seat is barely used when it has fewer than {s.min_active_days} active days in a month.
By team in {mon(r.month)}: {esc(team_line)}.</p>
<div class="legend"><span><i style="background:var(--series-1)"></i>Used</span>
<span><i style="background:var(--series-2)"></i>Barely used</span></div>
{idle_chart}{idle_tbl}
{details(f"Table: barely used Copilot seats in {mon(r.month)} ({len(idle_people)})",
         table(["Person", "Team", "Active days"], [[x.person, x.team, int(x.active_days)] for x in idle_people.itertuples()],
               num_cols={2}))}
</section>""")

    # Other idle seats by tool
    oth = r.idle[(r.idle["tool"] != "Microsoft 365 Copilot") & (r.idle["month"] == r.month)]
    if len(oth):
        parts.append(f"""<section class="card"><h2>Idle seats in other tools</h2>
<p class="lede">{mon(r.month)}. Same rule: fewer than {s.min_active_days} active days.</p>
{table(["Tool", "Seats", "Barely used", "Share", "Cost of idle seats NZD"],
       [[x.tool, x.seats, x.idle_seats, f"{x.idle_share:.0%}", nzd(x.idle_cost_usd, fx)] for x in
        oth.sort_values("idle_share", ascending=False).itertuples()], num_cols={1, 2, 3, 4})}</section>""")

    # Finding 2: concentration
    per = (r.rows[(r.rows["usage_cost_usd"] > 0) & ~r.rows["is_service"]]
           .groupby(["person", "team"], as_index=False)["usage_cost_usd"].sum()
           .sort_values("usage_cost_usd", ascending=False).reset_index(drop=True))
    top_n = len(c.top)
    bars = [(f"{p}", v * fx, "--series-1" if i < top_n else "--muted", f"NZ${v * fx:,.0f}")
            for i, (p, v) in enumerate(zip(per["person"].head(12), per["usage_cost_usd"].head(12)))]
    conc_rows = [[i + 1, x.person, x.team, nzd(x.usage_cost_usd, fx), usd(x.usage_cost_usd),
                  f"{x.usage_cost_usd / c.named_total_usd:.1%}"] for i, x in enumerate(per.itertuples())]
    parts.append(f"""<section class="card"><h2>2. A few people drive most token spend</h2>
<p class="lede">{esc(f['concentration'])} Token spend is pay-per-use charges from APIs and usage-billed tools.
Shared services are kept out of this figure: they spent {nzd(c.service_total_usd, fx)} over the period.</p>
<div class="legend"><span><i style="background:var(--series-1)"></i>Top {top_n}</span>
<span><i style="background:var(--muted)"></i>Everyone else</span></div>
{hbars(bars, width=760, label_w=190, title="Token spend by person, top 12, NZD")}
{details(f"Table: token spend by person ({len(per)})", table(["Rank", "Person", "Team", "NZD", "USD", "Share"],
                                                               conc_rows, num_cols={0, 3, 4, 5}))}
</section>""")

    # Finding 3: overlap
    ov = r.overlap
    if len(ov):
        tools = sorted(ov["tool"].unique())
        mat = []
        for pid, g in ov.groupby("person_id"):
            g = g.set_index("tool")
            cells = []
            for t in tools:
                if t not in g.index:
                    cells.append("")
                    continue
                days = int(g.loc[t, "active_days"])
                word = "day" if days == 1 else "days"
                cells.append(f'<span class="main-tool">{days} {word}, main</span>' if not g.loc[t, "is_duplicate"]
                             else f"{days} {word}")
            mat.append([esc(g["person"].iloc[0]), esc(g["team"].iloc[0])] + cells)
        mat.sort(key=lambda x: x[0])
        dup_cost = ov.loc[ov["is_duplicate"]].groupby("tool")["seat_cost_usd"].sum()
        parts.append(f"""<section class="card"><h2>3. Overlapping tools that do the same job</h2>
<p class="lede">{esc(f['overlap'])} Each person's main tool is the one they used on the most days over the period.
Active days are for {mon(r.month)}.</p>
{table(["Person", "Team"] + tools, mat, num_cols=set(range(2, 2 + len(tools))), raw_cols=set(range(0, 2 + len(tools))))}
<h3>Cost of the extra seats in {mon(r.month)}</h3>
{table(["Tool", "Extra seats", "NZD a month"], [[t, int(ov[(ov['tool'] == t) & ov['is_duplicate']].shape[0]),
                                                nzd(dup_cost.get(t, 0), fx)] for t in tools], num_cols={1, 2})}
</section>""")

    # Finding 4: spikes
    m = r.spikes
    spike_html = ""
    if len(flagged):
        sp = flagged.sort_values("increase_pct", ascending=False).iloc[0]
        src = r.rows[(r.rows["source"] == sp["source"])].groupby("month")["usage_cost_usd"].sum().reindex(ms, fill_value=0)
        mark = ms.index(sp["month"])
        spike_html = line(mlabels, [v * fx for v in src], lambda v: f"NZ${v:,.0f}", mark,
                          title=f"{sp['source']} monthly spend, NZD")
        spike_html = f"<h3>{esc(sp['source'])}: monthly spend</h3>{spike_html}"
    spike_rows = [[x.source, x.tool, mon(x.month), nzd(x.previous_usd, fx), nzd(x.spend_usd, fx),
                   f"+{x.increase_pct:.0f}%", r.name_of(x.owner), "Yes" if x.flagged else "No"]
                  for x in m.itertuples()]
    parts.append(f"""<section class="card"><h2>4. Cost spikes with no owner</h2>
<p class="lede">{esc(f['spike'])} A spike is usage spend that rises more than {s.spike_threshold_pct:.0f}% on the month
before and by more than {usd(s.spike_min_increase_usd)}. It is flagged when nobody is named as the owner.</p>
{spike_html}
{table(["Source", "Tool", "Month", "Month before", "Spend", "Rise", "Owner", "Flagged"], spike_rows,
       num_cols={3, 4, 5}) if spike_rows else "<p>No spikes over the threshold.</p>"}
</section>""")

    # Spend by person
    bp = r.by_person.reset_index(drop=True)
    parts.append(f"""<section class="card"><h2>Spend by person</h2>
<p class="lede">Seats plus usage over the period, highest first, for everyone with a seat or usage. Shared services are
not people and are left out.</p>
{table(["Person", "Team", "Seats NZD", "Usage NZD", "Total NZD", "Total USD"],
       [[x.person, x.team, nzd(x.seat_cost_usd, fx), nzd(x.usage_cost_usd, fx), nzd(x.total_cost_usd, fx),
         usd(x.total_cost_usd)] for x in bp.head(15).itertuples()], num_cols={2, 3, 4, 5})}
{details(f"The other {max(len(bp) - 15, 0)} of {len(bp)} people with any AI spend", table(["Person", "Team", "Seats NZD", "Usage NZD", "Total NZD", "Total USD"],
       [[x.person, x.team, nzd(x.seat_cost_usd, fx), nzd(x.usage_cost_usd, fx), nzd(x.total_cost_usd, fx),
         usd(x.total_cost_usd)] for x in bp.iloc[15:].itertuples()], num_cols={2, 3, 4, 5}))}
</section>""")

    # Method
    groups = "; ".join(f"{g}: {', '.join(t)}" for g, t in s.overlap_groups.items()) or "none set"
    parts.append(f"""<section class="card"><h2>How this was worked out</h2>
<table><tbody>
<tr><td>Idle seat</td><td>A paid seat with fewer than {s.min_active_days} active days in a calendar month.</td></tr>
<tr><td>Recoverable seats</td><td>Seats in {mon(r.month)} that were idle, or that duplicate a tool the same person uses
more. Each seat is counted once.</td></tr>
<tr><td>Token spend</td><td>Pay-per-use charges (API usage and usage-billed tools), not seat licences.</td></tr>
<tr><td>Tools that do the same job</td><td>{esc(groups)}.</td></tr>
<tr><td>Spike</td><td>Usage spend up more than {s.spike_threshold_pct:.0f}% and more than
{usd(s.spike_min_increase_usd)} on the month before.</td></tr>
<tr><td>Keep, fix or stop</td><td>Stop: most seats idle, or no one relies on it most among tools that do the same job.
Fix: some idle seats, only some users rely on it, or spend with no owner. Keep: none of these.</td></tr>
<tr><td>Currency</td><td>Vendors bill in US dollars. {esc(s.rate_label)}</td></tr>
<tr><td>Privacy</td><td>Worked out on this computer from export files. Nothing was sent anywhere.</td></tr>
</tbody></table></section>""")

    demo_banner = f'<div class="banner" role="note">{DEMO_MARK}</div>' if demo else ""
    demo_foot = f'<div class="demo"><strong>{DEMO_MARK}.</strong></div>' if demo else ""
    page = f"""<!DOCTYPE html>
<html lang="en-NZ"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>AI spend review: {esc(s.company)}{" (" + DEMO_MARK + ")" if demo else ""}</title>
<style>{CSS}</style></head>
<body><div class="viz-root">{demo_banner}<main>{"".join(parts)}
<footer>{demo_foot}{esc(s.rate_label)} Generated {date.today():%-d %B %Y} by AI spend lens.</footer>
</main><div id="tip" role="tooltip"></div></div><script>{JS}</script></body></html>"""
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(page, encoding="utf-8")
    return out_path
