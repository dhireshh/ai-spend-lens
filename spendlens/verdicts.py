"""Keep, fix or stop: one plain rule per tool, with the reason in one sentence.

Rules, checked in this order (thresholds can be changed in settings.yaml under `verdicts`):

Seat tools
  STOP  Most seat-months are idle (idle share at or above stop_idle_share).
  Tools in an overlap group (tools that do the same job). Each person's main tool is the one
  they used on the most days. The group's standard is the tool that is the main tool for most people.
    KEEP  The group's standard, unless it fails the idle rules.
    STOP  Another tool in the group that is nobody's main tool.
    FIX   Another tool that is the main tool for only some of its users: keep their seats, cancel the rest.
  FIX   Idle share at or above fix_idle_share.
  KEEP  Otherwise.
Usage tools (APIs)
  FIX   A cost spike with no owner, or unowned spend at or above fix_unowned_share of the tool's spend.
  KEEP  Otherwise.
"""

from __future__ import annotations

from dataclasses import dataclass

import pandas as pd

from spendlens.analysis import has_owner

DEFAULTS = {"stop_idle_share": 0.6, "fix_idle_share": 0.2, "fix_unowned_share": 0.1}
ORDER = {"STOP": 0, "FIX": 1, "KEEP": 2}


@dataclass
class Verdict:
    tool: str
    call: str        # KEEP, FIX or STOP
    reason: str
    monthly_cost_usd: float


def _pct(x: float) -> str:
    return f"{x * 100:.0f}%"


def group_standard(ov: pd.DataFrame, group: str) -> str | None:
    g = ov[ov["group"] == group].drop_duplicates("person_id")
    if g.empty:
        return None
    counts = g["main_tool"].value_counts()
    return sorted(counts.index, key=lambda t: (-counts[t], t))[0]


def _seat_verdict(tool, seats, ov, groups, tool_group, month, fx, t, cur_cost) -> Verdict:
    idle_share = float(seats["idle"].mean())
    cur = seats[seats["month"] == month]
    n_cur = len(cur)
    idle_now = int(cur["idle"].sum())
    mon = month.strftime("%B")
    if idle_share >= t["stop_idle_share"]:
        return Verdict(tool, "STOP", f"{_pct(idle_share)} of its seats sat idle across the period, so most "
                       f"of the NZ${cur_cost * fx:,.0f} a month buys nothing.", cur_cost)

    group = tool_group.get(tool)
    mine = ov[ov["tool"] == tool] if group else ov.iloc[0:0]
    if group and len(mine):
        standard = group_standard(ov, group)
        relies = int((~mine["is_duplicate"]).sum())
        label = group[:-1] if group.endswith("s") else group
        if tool == standard:
            if idle_share < t["fix_idle_share"]:
                return Verdict(tool, "KEEP", f"It is the main {label} for {relies} of its {len(mine)} "
                               f"users; make it the standard.", cur_cost)
        elif relies == 0:
            return Verdict(tool, "STOP", f"None of its {len(mine)} users rely on it most; they all use "
                           f"another {label} more, mostly {mine['main_tool'].mode().iloc[0]}.", cur_cost)
        else:
            cut = mine[mine["is_duplicate"]]
            return Verdict(tool, "FIX", f"Only {relies} of its {len(mine)} users rely on it; keep their "
                           f"seats and cancel the other {len(cut)}, saving NZ${cut['seat_cost_usd'].sum() * fx:,.0f} "
                           f"a month.", cur_cost)

    if idle_share >= t["fix_idle_share"]:
        return Verdict(tool, "FIX", f"{idle_now} of {n_cur} seats were idle in {mon}, costing "
                       f"NZ${cur.loc[cur['idle'], 'seat_cost_usd'].sum() * fx:,.0f}; take back the seats "
                       f"that are not used.", cur_cost)
    avg_days = float(seats["active_days"].mean())
    return Verdict(tool, "KEEP", f"Seats are well used, averaging {avg_days:.1f} active days a month.", cur_cost)


def _usage_verdict(tool, tr, spk, n_months, fx, t, cur_cost) -> Verdict:
    flagged = spk[(spk["tool"] == tool) & spk["flagged"]]
    usage = tr[tr["usage_cost_usd"] > 0]
    unowned = usage[~usage["owner"].map(has_owner)]
    total = usage["usage_cost_usd"].sum()
    unowned_share = unowned["usage_cost_usd"].sum() / total if total else 0.0
    if len(flagged):
        s = flagged.sort_values("increase_pct", ascending=False).iloc[0]
        return Verdict(tool, "FIX", f"{s['source']} jumped {s['increase_pct']:.0f}% in "
                       f"{s['month'].strftime('%B')} and nobody owns it; name an owner and set a "
                       f"spending alert.", cur_cost)
    if unowned_share >= t["fix_unowned_share"]:
        return Verdict(tool, "FIX", f"{_pct(unowned_share)} of its spend has no named owner; "
                       f"name one for each API key.", cur_cost)
    avg = float(tr["total_cost_usd"].sum()) / max(n_months, 1)
    return Verdict(tool, "KEEP", f"Spend has named owners and averages NZ${avg * fx:,.0f} a month.", cur_cost)


def decide(rows: pd.DataFrame, sm: pd.DataFrame, ov: pd.DataFrame, spk: pd.DataFrame,
           groups: dict[str, list[str]], month: pd.Period, fx: float, thresholds: dict | None = None,
           ) -> list[Verdict]:
    t = {**DEFAULTS, **(thresholds or {})}
    tool_group = {tool: g for g, tools in groups.items() for tool in tools}
    n_months = rows["month"].nunique()
    out = []
    for tool in sorted(rows["tool"].unique()):
        tr = rows[rows["tool"] == tool]
        cur_cost = float(tr.loc[tr["month"] == month, "total_cost_usd"].sum())
        seats = sm[sm["tool"] == tool]
        if not seats.empty:
            out.append(_seat_verdict(tool, seats, ov, groups, tool_group, month, fx, t, cur_cost))
        else:
            out.append(_usage_verdict(tool, tr, spk, n_months, fx, t, cur_cost))
    return sorted(out, key=lambda v: (ORDER[v.call], -v.monthly_cost_usd))
