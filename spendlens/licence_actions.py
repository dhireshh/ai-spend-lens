"""Write licence_actions.csv: the named list for the licence admin.

The dashboard and board summary show teams only. This file is the one place that names
people, one row per person, tool and action, for the latest month:

  Cancel seat           the tool's call is STOP, or the seat duplicates a tool the person uses more
  Take back seat        the seat was idle (fewer active days than the idle limit)
  Keep seat             a trimmed tool's seat that the person relies on
  Check value of usage  one of the few people behind most of a tool's usage, or one of the
                        top token spenders in the headline

With --pseudonymise the names are pseudonyms and the email column is left empty.
"""

from __future__ import annotations

import csv
from pathlib import Path

import pandas as pd

from spendlens.results import Results

COLUMNS = ["person", "email", "team", "tool", "action", "reason", "active_days", "seat_cost_nzd_month",
           "usage_nzd_month", "tool_call"]


def actions(r: Results) -> pd.DataFrame:
    fx = r.fx
    m = r.month
    mon = m.strftime("%B %Y")
    sm = r.seat_months[r.seat_months["month"] == m]
    usage = (r.rows[(r.rows["month"] == m) & ~r.rows["is_service"]]
             .groupby(["person_id", "tool"])["usage_cost_usd"].sum())
    calls = {v.tool: v for v in r.verdicts}
    dup = r.overlap[r.overlap["is_duplicate"]].set_index(["person_id", "tool"])["main_tool"]
    out = []

    def add(pid, person, team, tool, action, reason):
        seat = sm[(sm["person_id"] == pid) & (sm["tool"] == tool)]
        if action == "Check value of usage":
            seat = seat.iloc[0:0]   # the seat is listed on its own row; do not count its cost twice
        out.append({
            "person_id": pid, "person": person, "team": team, "tool": tool, "action": action, "reason": reason,
            "active_days": int(seat["active_days"].iloc[0]) if len(seat) else "",
            "seat_cost_nzd_month": round(float(seat["seat_cost_usd"].sum()) * fx, 2) if len(seat) else "",
            "usage_nzd_month": round(float(usage.get((pid, tool), 0.0)) * fx, 2),
            "tool_call": calls[tool].call if tool in calls else "",
        })

    for x in sm.itertuples(index=False):
        v = calls.get(x.tool)
        key = (x.person_id, x.tool)
        if v and v.call == "STOP":
            add(x.person_id, x.person, x.team, x.tool, "Cancel seat", f"{x.tool} is a STOP call")
        elif key in dup.index:
            add(x.person_id, x.person, x.team, x.tool, "Cancel seat", f"Mainly uses {dup[key]}")
        elif x.idle:
            add(x.person_id, x.person, x.team, x.tool, "Take back seat",
                f"{int(x.active_days)} active days in {mon}")
        elif v and x.person_id in v.keep_seats:
            add(x.person_id, x.person, x.team, x.tool, "Keep seat", f"Relies on {x.tool} most")

    checks = set()
    for v in r.verdicts:
        if v.value_check:
            checks |= {(p, v.tool) for p in v.value_check.people}
    # Top token spenders: one row per tool that carries at least a tenth of their own usage.
    top = set(r.concentration.top["person_id"])
    own = usage.groupby(level="person_id").sum()
    for (pid, tool), u in usage.items():
        if pid in top and u > 0 and u >= 0.1 * own[pid]:
            checks.add((pid, tool))
    people = r.rows.drop_duplicates("person_id").set_index("person_id")
    for pid, tool in sorted(checks):
        u = usage.get((pid, tool), 0.0) * fx
        add(pid, people.loc[pid, "person"], people.loc[pid, "team"], tool, "Check value of usage",
            f"NZ${u:,.0f} of usage in {mon}")

    df = pd.DataFrame(out)
    if df.empty:
        return pd.DataFrame(columns=COLUMNS)
    df["email"] = df["person_id"].where(df["person_id"].str.contains("@"), "")
    order = {"Cancel seat": 0, "Take back seat": 1, "Check value of usage": 2, "Keep seat": 3}
    df = df.sort_values(by=["action", "tool", "team", "person"], key=lambda c: c.map(order) if c.name == "action" else c)
    return df[COLUMNS].reset_index(drop=True)


def render(r: Results, out_path: Path) -> Path:
    out_path.parent.mkdir(parents=True, exist_ok=True)
    df = actions(r)
    s = r.settings
    rate = (f"NZ${s.usd_to_nzd:.2f} per US$1 from {s.rate_source}" if s.rate_source
            else f"NZ${s.usd_to_nzd:.2f} per US$1 (illustrative rate set in config)")
    notes = []
    if s.is_demo:
        notes.append("Fictional demo company: synthetic data.")
    notes.append(f"Licence actions for {r.month.strftime('%B %Y')}. Amounts in NZD at {rate}.")
    notes.append("Contains staff names: share only with the licence admin.")
    with out_path.open("w", newline="", encoding="utf-8") as f:
        for n in notes:
            f.write("# " + n.replace(",", "") + "\n")   # comment lines a CSV reader can skip
        df.to_csv(f, index=False)
    return out_path
