"""Keep, fix or stop: one plain rule per tool, with the reason in one sentence.

Every rule uses the latest month in the period (the same month the idle tables show).
Rules, checked in this order (thresholds can be changed in settings.yaml under `verdicts`):

Seat tools
  STOP  Most seats were idle in the latest month (idle share at or above stop_idle_share).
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
Value check, added to any call
  When usage is at least value_usage_share of a tool's cost in the latest month, and at most
  value_max_people named people account for at least value_people_share of that usage, the reason
  adds how much usage comes from those people and asks for a check of what it produces.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import pandas as pd

from spendlens.analysis import has_owner

DEFAULTS = {"stop_idle_share": 0.6, "fix_idle_share": 0.2, "fix_unowned_share": 0.1,
            "value_usage_share": 0.5, "value_people_share": 0.75, "value_max_people": 3}
ORDER = {"STOP": 0, "FIX": 1, "KEEP": 2}
LICENCE_ADMIN = "IT licence admin"


@dataclass
class ValueCheck:
    people: list[str]          # person_ids
    teams: list[str]
    usage_usd: float           # their usage in the latest month


@dataclass
class Verdict:
    tool: str
    call: str        # KEEP, FIX or STOP
    reason: str
    monthly_cost_usd: float
    next_step: str = ""
    owner_role: str = ""
    value_check: ValueCheck | None = None
    keep_seats: list[str] = field(default_factory=list)   # person_ids whose seats stay (partial trims)


def _pct(x: float) -> str:
    return f"{x * 100:.0f}%"


def _about(nzd: float) -> str:
    return f"about NZ${round(nzd, -2):,.0f}" if nzd >= 1000 else f"about NZ${nzd:,.0f}"


def _leads(teams: list[str]) -> str:
    return ", ".join(teams) + (" lead" if len(teams) == 1 else " leads")


def group_standard(ov: pd.DataFrame, group: str) -> str | None:
    g = ov[ov["group"] == group].drop_duplicates("person_id")
    if g.empty:
        return None
    counts = g["main_tool"].value_counts()
    return sorted(counts.index, key=lambda t: (-counts[t], t))[0]


def value_check(tr: pd.DataFrame, month: pd.Period, t: dict) -> ValueCheck | None:
    cur = tr[tr["month"] == month]
    total = float(cur["total_cost_usd"].sum())
    usage = float(cur["usage_cost_usd"].sum())
    if total <= 0 or usage / total < t["value_usage_share"]:
        return None
    per = (cur[~cur["is_service"] & (cur["usage_cost_usd"] > 0)]
           .groupby(["person_id", "team"], as_index=False)["usage_cost_usd"].sum()
           .sort_values(["usage_cost_usd", "person_id"], ascending=[False, True]))
    running = 0.0
    for k, row in enumerate(per.itertuples(index=False), start=1):
        running += row.usage_cost_usd
        if k > t["value_max_people"]:
            return None
        if running >= t["value_people_share"] * usage:
            top = per.head(k)
            return ValueCheck(list(top["person_id"]), sorted(top["team"].unique()), running)
    return None


def _with_value(v: Verdict, vc: ValueCheck | None, fx: float, those: bool) -> Verdict:
    if vc is None:
        return v
    who = f"those {len(vc.people)} people" if those else f"{len(vc.people)} people"
    v.reason = v.reason.rstrip(".") + (f". {_about(vc.usage_usd * fx)[0].upper()}{_about(vc.usage_usd * fx)[1:]} a month of usage comes from {who}, "
                                       f"so check what it produces.")
    v.next_step += "; check what the usage produces"
    v.owner_role += f" with {_leads(vc.teams)}" if v.owner_role == LICENCE_ADMIN else ""
    if not v.owner_role:
        v.owner_role = _leads(vc.teams)
    v.value_check = vc
    return v


def _seat_verdict(tool, tr, seats, ov, tool_group, month, fx, t, cur_cost) -> Verdict:
    cur = seats[seats["month"] == month]
    n_cur = len(cur)
    idle_now = int(cur["idle"].sum())
    idle_share = idle_now / n_cur if n_cur else 0.0
    mon = month.strftime("%B")
    vc = value_check(tr, month, t)
    idle_note = f", and {idle_now} of its {n_cur} seats were idle in {mon}" if idle_now else ""

    if idle_share >= t["stop_idle_share"]:
        v = Verdict(tool, "STOP", f"{idle_now} of its {n_cur} seats ({_pct(idle_share)}) were idle in {mon}, so most of "
                    f"the NZ${cur_cost * fx:,.0f} a month buys nothing.", cur_cost,
                    f"Cancel all {n_cur} seats at the next renewal", LICENCE_ADMIN)
        return _with_value(v, vc, fx, those=False)

    group = tool_group.get(tool)
    mine = ov[ov["tool"] == tool] if group else ov.iloc[0:0]
    if group and len(mine):
        standard = group_standard(ov, group)
        relies = int((~mine["is_duplicate"]).sum())
        label = group[:-1] if group.endswith("s") else group
        if tool == standard:
            if idle_share < t["fix_idle_share"]:
                v = Verdict(tool, "KEEP", f"It is the main {label} for {relies} of its {len(mine)} users; make it "
                            f"the standard.", cur_cost, f"Make it the standard {label}", LICENCE_ADMIN)
                return _with_value(v, vc, fx, those=False)
        elif relies == 0:
            v = Verdict(tool, "STOP", f"None of its {len(mine)} users rely on it most; they all use another {label} "
                        f"more, mostly {mine['main_tool'].mode().iloc[0]}{idle_note}.", cur_cost,
                        f"Cancel all {n_cur} seats at the next renewal", LICENCE_ADMIN)
            return _with_value(v, vc, fx, those=False)
        else:
            cut = mine[mine["is_duplicate"]]
            keep = list(mine.loc[~mine["is_duplicate"], "person_id"])
            v = Verdict(tool, "FIX", f"Only {relies} of its {len(mine)} users rely on it; keep their seats and cancel "
                        f"the other {len(cut)}, saving NZ${cut['seat_cost_usd'].sum() * fx:,.0f} a month.", cur_cost,
                        f"Cancel {len(cut)} seats and keep {relies}", LICENCE_ADMIN, keep_seats=keep)
            same = vc is not None and set(vc.people) == set(keep)
            return _with_value(v, vc, fx, those=same)

    if idle_share >= t["fix_idle_share"]:
        v = Verdict(tool, "FIX", f"{idle_now} of {n_cur} seats were idle in {mon}, costing "
                    f"NZ${cur.loc[cur['idle'], 'seat_cost_usd'].sum() * fx:,.0f}; take back the seats that are not "
                    f"used.", cur_cost, f"Take back {idle_now} idle seats", LICENCE_ADMIN)
        return _with_value(v, vc, fx, those=False)
    avg_days = float(cur["active_days"].mean()) if n_cur else 0.0
    v = Verdict(tool, "KEEP", f"Seats are well used, averaging {avg_days:.1f} active days in {mon}.", cur_cost,
                "No change; review next quarter", LICENCE_ADMIN)
    return _with_value(v, vc, fx, those=False)


def _usage_verdict(tool, tr, spk, month, fx, t, cur_cost) -> Verdict:
    flagged = spk[(spk["tool"] == tool) & spk["flagged"]]
    usage = tr[tr["usage_cost_usd"] > 0]
    unowned = usage[~usage["owner"].map(has_owner)]
    total = usage["usage_cost_usd"].sum()
    unowned_share = unowned["usage_cost_usd"].sum() / total if total else 0.0
    vc = value_check(tr, month, t)
    if len(flagged):
        s = flagged.sort_values("increase_pct", ascending=False).iloc[0]
        team = tr.loc[tr["source"] == s["source"], "team"].mode()
        role = f"{team.iloc[0]} lead" if len(team) else "Finance lead"
        v = Verdict(tool, "FIX", f"{s['source']} jumped {s['increase_pct']:.0f}% in {s['month'].strftime('%B')} and "
                    f"nobody owns it; name an owner and set a spending alert.", cur_cost,
                    f"Name an owner for {s['source']} and set a spending alert", role)
        return _with_value(v, vc, fx, those=False)
    if unowned_share >= t["fix_unowned_share"]:
        v = Verdict(tool, "FIX", f"{_pct(unowned_share)} of its spend has no named owner; name one for each API key.",
                    cur_cost, "Name an owner for each API key", "Finance lead")
        return _with_value(v, vc, fx, those=False)
    cur = tr[tr["month"] == month]
    v = Verdict(tool, "KEEP", f"Spend has named owners and was NZ${cur['total_cost_usd'].sum() * fx:,.0f} in "
                f"{month.strftime('%B')}.", cur_cost, "No change; review next quarter", "Finance lead")
    if vc is not None:
        v.owner_role = ""
    return _with_value(v, vc, fx, those=False)


def decide(rows: pd.DataFrame, sm: pd.DataFrame, ov: pd.DataFrame, spk: pd.DataFrame,
           groups: dict[str, list[str]], month: pd.Period, fx: float, thresholds: dict | None = None,
           ) -> list[Verdict]:
    t = {**DEFAULTS, **(thresholds or {})}
    tool_group = {tool: g for g, tools in groups.items() for tool in tools}
    out = []
    for tool in sorted(rows["tool"].unique()):
        tr = rows[rows["tool"] == tool]
        cur_cost = float(tr.loc[tr["month"] == month, "total_cost_usd"].sum())
        seats = sm[sm["tool"] == tool]
        if not seats.empty:
            out.append(_seat_verdict(tool, tr, seats, ov, tool_group, month, fx, t, cur_cost))
        else:
            out.append(_usage_verdict(tool, tr, spk, month, fx, t, cur_cost))
    return sorted(out, key=lambda v: (ORDER[v.call], -v.monthly_cost_usd))
