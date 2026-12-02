"""What the review covers, and what it does not.

Driven by the `scope` block in settings.yaml:

    scope:
      description: an online garden supplies business   # completes "<company> is ..."
      headcount: 200          # optional; defaults to the staff list
      teams:                  # optional; defaults to the staff list's team counts
        Customer service: 70
      tools:                  # optional per tool: what it is used for, and a data source label
        Cursor: {used_for: Coding assistant, source: Cursor team usage export}
      not_covered:            # tools known or suspected to be in use with no data
        - Personal ChatGPT accounts

Data sources default to what the reader used. "Covered" staff are people on the staff list who
appear anywhere in the data, as a seat holder or a user.
"""

from __future__ import annotations

from dataclasses import dataclass

import pandas as pd


@dataclass
class Scope:
    company: str
    description: str
    headcount: int
    teams: list[tuple[str, int, int]]      # team, headcount, people in the data
    tools: pd.DataFrame                    # tool, used_for, seats, active_users, cost_usd, source
    not_covered: list[str]
    covered_people: int

    @property
    def covered_share(self) -> float:
        return self.covered_people / self.headcount if self.headcount else 0.0

    @property
    def sentence(self) -> str:
        desc = f" is {self.description}" if self.description else ""
        return f"{self.company}{desc} with {self.headcount:,} staff."

    @property
    def not_covered_text(self) -> str:
        items = [x[0].lower() + x[1:] if x[:2] != x[:2].upper() else x for x in self.not_covered]
        if not items:
            return "nothing listed"
        return items[0] if len(items) == 1 else ", ".join(items[:-1]) + " and " + items[-1]


def _users_text(people: int, services: int) -> str:
    parts = [f"{people} {'person' if people == 1 else 'people'}"]
    if services:
        parts.append(f"{services} shared {'service' if services == 1 else 'services'}")
    return " and ".join(parts)


def build_scope(rows: pd.DataFrame, settings, month: pd.Period) -> Scope:
    cfg = settings.scope
    tool_cfg = cfg.get("tools") or {}
    teams_cfg = cfg.get("teams") or settings.staff_teams or {}
    headcount = int(cfg.get("headcount") or sum(teams_cfg.values()) or
                    rows.loc[~rows["is_service"], "person_id"].nunique())

    named = rows[~rows["is_service"] & (rows["team"] != "Not on staff list")]
    in_data = named.groupby("team")["person_id"].nunique()
    teams = [(t, int(n), int(in_data.get(t, 0))) for t, n in
             sorted(teams_cfg.items(), key=lambda kv: (-kv[1], kv[0]))]

    cur = rows[rows["month"] == month]
    out = []
    for tool in sorted(rows["tool"].unique()):
        tr = cur[cur["tool"] == tool]
        seat_holders = tr.loc[tr["has_seat"], "person_id"].nunique()
        act = tr[tr["active"]]
        people = act.loc[~act["is_service"], "person_id"].nunique()
        services = act.loc[act["is_service"], "person_id"].nunique()
        c = tool_cfg.get(tool) or {}
        out.append({
            "tool": tool, "used_for": c.get("used_for", ""),
            "seats": seat_holders if seat_holders else None,
            "active_people": people, "active_services": services,
            "active_users": _users_text(people, services),
            "cost_usd": float(tr["total_cost_usd"].sum()),
            "source": c.get("source") or settings.tool_sources.get(tool, ""),
        })
    tools = pd.DataFrame(out).sort_values("cost_usd", ascending=False).reset_index(drop=True)
    return Scope(company=settings.company, description=str(cfg.get("description", "")).strip().rstrip("."),
                 headcount=headcount, teams=teams, tools=tools,
                 not_covered=[str(x) for x in cfg.get("not_covered") or []],
                 covered_people=named["person_id"].nunique())
