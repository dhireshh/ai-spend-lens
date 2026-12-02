"""The calculations. Every function takes common-format rows and returns plain tables or dicts."""

from __future__ import annotations

from dataclasses import dataclass

import pandas as pd


def prepare(rows: pd.DataFrame) -> pd.DataFrame:
    rows = rows.copy()
    rows["month"] = rows["date"].dt.to_period("M")
    rows["total_cost_usd"] = rows["seat_cost_usd"] + rows["usage_cost_usd"]
    return rows


def months(rows: pd.DataFrame) -> list[pd.Period]:
    return sorted(rows["month"].unique())


# ---------- spend breakdowns ----------

def spend_by(rows: pd.DataFrame, *keys: str) -> pd.DataFrame:
    out = (rows.groupby(list(keys), as_index=False)[["seat_cost_usd", "usage_cost_usd", "total_cost_usd"]]
           .sum().sort_values("total_cost_usd", ascending=False))
    return out.reset_index(drop=True)


# ---------- idle seats ----------

def seat_months(rows: pd.DataFrame, min_active_days: int) -> pd.DataFrame:
    """One row per paid seat per month: active days, seat cost, idle flag."""
    seats = rows[rows["has_seat"]]
    out = (seats.groupby(["tool", "person_id", "person", "team", "month"], as_index=False)
           .agg(active_days=("active", "sum"), seat_cost_usd=("seat_cost_usd", "sum")))
    out["idle"] = out["active_days"] < min_active_days
    return out


def idle_by_tool_month(sm: pd.DataFrame) -> pd.DataFrame:
    out = (sm.groupby(["tool", "month"], as_index=False)
           .agg(seats=("person_id", "count"), idle_seats=("idle", "sum"),
                seat_cost_usd=("seat_cost_usd", "sum"),
                idle_cost_usd=("seat_cost_usd", lambda s: s[sm.loc[s.index, "idle"]].sum())))
    out["idle_share"] = out["idle_seats"] / out["seats"]
    return out


# ---------- concentration ----------

@dataclass
class Concentration:
    top: pd.DataFrame            # person, team, usage_cost_usd, share
    top_share: float             # share of named token spend from the top n
    named_total_usd: float
    service_total_usd: float     # shared keys such as a chatbot, kept out of the share
    people_with_spend: int


def concentration(rows: pd.DataFrame, top_n: int) -> Concentration:
    tok = rows[rows["usage_cost_usd"] > 0]
    named = tok[~tok["is_service"]]
    per = (named.groupby(["person_id", "person", "team"], as_index=False)["usage_cost_usd"].sum()
           .sort_values("usage_cost_usd", ascending=False).reset_index(drop=True))
    total = float(per["usage_cost_usd"].sum())
    per["share"] = per["usage_cost_usd"] / total if total else 0.0
    top = per.head(top_n)
    return Concentration(
        top=top, top_share=float(top["usage_cost_usd"].sum() / total) if total else 0.0,
        named_total_usd=total,
        service_total_usd=float(tok.loc[tok["is_service"], "usage_cost_usd"].sum()),
        people_with_spend=len(per),
    )


# ---------- overlap ----------

def overlap(sm: pd.DataFrame, groups: dict[str, list[str]], month: pd.Period) -> pd.DataFrame:
    """For each group of tools that do the same job: in `month`, who holds two or more,
    which one each person uses most (their main tool) and what the other seats cost.
    One row per person per tool held, with is_duplicate set for seats beyond the main one."""
    rows = []
    cur = sm[sm["month"] == month]
    for group, tools in groups.items():
        g = cur[cur["tool"].isin(tools)]
        for pid, held in g.groupby("person_id"):
            if len(held) < 2:
                continue
            # Main tool: most active days over the whole period, then this month, then name.
            period_days = sm[(sm["person_id"] == pid) & sm["tool"].isin(held["tool"])].groupby("tool")["active_days"].sum()
            ranked = sorted(held["tool"], key=lambda t: (-period_days.get(t, 0), t))
            main = ranked[0]
            for r in held.itertuples(index=False):
                rows.append({"group": group, "person_id": pid, "person": r.person, "team": r.team,
                             "tool": r.tool, "main_tool": main, "is_duplicate": r.tool != main,
                             "seat_cost_usd": r.seat_cost_usd, "active_days": r.active_days})
    return pd.DataFrame(rows, columns=["group", "person_id", "person", "team", "tool", "main_tool",
                                       "is_duplicate", "seat_cost_usd", "active_days"])


# ---------- spikes ----------

def has_owner(value) -> bool:
    return isinstance(value, str) and value.strip() != ""


def monthly_by_source(rows: pd.DataFrame) -> pd.DataFrame:
    usage = rows[rows["usage_cost_usd"] > 0]
    owners = usage.groupby("source")["owner"].agg(lambda s: next((o for o in s if has_owner(o)), None))
    out = usage.groupby(["source", "tool", "month"], as_index=False)["usage_cost_usd"].sum()
    out["owner"] = out["source"].map(owners)
    return out


def spikes(rows: pd.DataFrame, threshold_pct: float, min_increase_usd: float) -> pd.DataFrame:
    """Month-on-month jumps in usage spend per source above threshold_pct and min_increase_usd.
    `flagged` is True when the spend has no owner."""
    m = monthly_by_source(rows)
    found = []
    for (source, tool), g in m.groupby(["source", "tool"]):
        g = g.set_index("month")["usage_cost_usd"]
        all_months = pd.period_range(g.index.min(), g.index.max(), freq="M")
        g = g.reindex(all_months, fill_value=0.0)
        owner = m.loc[m["source"] == source, "owner"].iloc[0]
        for prev, cur in zip(all_months[:-1], all_months[1:]):
            before, after = g[prev], g[cur]
            if before <= 0:
                continue
            pct = (after - before) / before * 100
            if pct > threshold_pct and (after - before) > min_increase_usd:
                found.append({"source": source, "tool": tool, "month": cur, "previous_usd": before,
                              "spend_usd": after, "increase_pct": pct, "owner": owner,
                              "flagged": not has_owner(owner)})
    return pd.DataFrame(found, columns=["source", "tool", "month", "previous_usd", "spend_usd",
                                        "increase_pct", "owner", "flagged"])


# ---------- headline ----------

def recoverable_seats(sm: pd.DataFrame, ov: pd.DataFrame, month: pd.Period) -> pd.DataFrame:
    """Seats in `month` that are idle or duplicate another tool the person uses more. Each seat once."""
    cur = sm[sm["month"] == month][["tool", "person_id", "person", "team", "seat_cost_usd", "idle"]]
    dup = ov[ov["is_duplicate"]][["tool", "person_id"]].assign(duplicate=True)
    cur = cur.merge(dup, on=["tool", "person_id"], how="left")
    cur["duplicate"] = cur["duplicate"].fillna(False).astype(bool)
    return cur[cur["idle"] | cur["duplicate"]].reset_index(drop=True)


def value_check_spend(rows: pd.DataFrame, top_people: list[str], month: pd.Period) -> dict[str, float]:
    """Usage spend in `month` that needs a value check: the top people's token spend plus
    usage spend with no named owner. The two parts never overlap, because a named person's
    own spend is always owned by them."""
    cur = rows[(rows["month"] == month) & (rows["usage_cost_usd"] > 0)]
    top = float(cur.loc[cur["person_id"].isin(top_people) & ~cur["is_service"], "usage_cost_usd"].sum())
    unowned = float(cur.loc[~cur["owner"].map(has_owner), "usage_cost_usd"].sum())
    return {"top_people_usd": top, "unowned_usd": unowned, "total_usd": top + unowned}


def idle_by_team(sm: pd.DataFrame, tool: str, month: pd.Period) -> pd.DataFrame:
    """Seats, idle seats and idle share per team for one tool in one month, worst share first."""
    cur = sm[(sm["tool"] == tool) & (sm["month"] == month)]
    out = cur.groupby("team", as_index=False).agg(seats=("person_id", "count"), idle_seats=("idle", "sum"),
                                                  idle_cost_usd=("seat_cost_usd", lambda s: s[cur.loc[s.index, "idle"]].sum()))
    out["idle_share"] = out["idle_seats"] / out["seats"]
    return out.sort_values(["idle_share", "seats"], ascending=[False, False]).reset_index(drop=True)
