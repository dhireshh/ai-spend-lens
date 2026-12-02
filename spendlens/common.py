"""The common format every reader produces, plus shared helpers.

One row per person, tool and day:
    person, team, tool, date, seat_cost_usd, tokens_in, tokens_out,
    usage_cost_usd, active
Helper columns carried alongside:
    person_id   email (lower case) or the service name for shared API keys
    source      where the spend comes from (a tool seat, or an API key name)
    is_service  True for shared API keys that are not a person (eg a chatbot)
    owner       the named owner of the spend, blank if nobody owns it
    has_seat    True when the row comes from a paid seat
"""

from __future__ import annotations

import calendar
from datetime import date

import pandas as pd

COMMON_COLUMNS = [
    "person", "team", "tool", "date", "seat_cost_usd", "tokens_in", "tokens_out",
    "usage_cost_usd", "active",
]
HELPER_COLUMNS = ["person_id", "source", "is_service", "owner", "has_seat"]
ALL_COLUMNS = COMMON_COLUMNS + HELPER_COLUMNS

USAGE_COLUMNS = ["person_id", "tool", "date", "tokens_in", "tokens_out", "usage_cost_usd", "active"]


def empty_frame() -> pd.DataFrame:
    return pd.DataFrame(columns=ALL_COLUMNS)


def norm_id(value) -> str:
    return str(value).strip().lower() if value is not None and not pd.isna(value) else ""


def days_in_month(d: date) -> int:
    return calendar.monthrange(d.year, d.month)[1]


def seat_frame(holders: list[str], tool: str, monthly_price_usd: float,
               start: date, end: date) -> pd.DataFrame:
    """One row per holder per day, with the monthly seat price spread across the days of the month,
    so any month adds back up to exactly one seat price."""
    days = pd.date_range(start, end, freq="D")
    if not holders or len(days) == 0:
        return pd.DataFrame(columns=["person_id", "tool", "date", "seat_cost_usd", "has_seat"])
    per_day = [monthly_price_usd / days_in_month(d.date()) for d in days]
    frames = []
    for pid in sorted(set(holders)):
        frames.append(pd.DataFrame({
            "person_id": pid, "tool": tool, "date": days, "seat_cost_usd": per_day, "has_seat": True,
        }))
    return pd.concat(frames, ignore_index=True)


def combine_seats_and_usage(seats: pd.DataFrame, usage: pd.DataFrame) -> pd.DataFrame:
    """Outer join seat days with usage days on person, tool and date."""
    usage = usage.copy()
    for c in USAGE_COLUMNS:
        if c not in usage.columns:
            usage[c] = 0 if c not in ("person_id", "tool", "date") else None
    usage = usage[USAGE_COLUMNS]
    if not usage.empty:
        usage = (usage.groupby(["person_id", "tool", "date"], as_index=False)
                 .agg({"tokens_in": "sum", "tokens_out": "sum", "usage_cost_usd": "sum", "active": "max"}))
    if seats.empty:
        out = usage.assign(seat_cost_usd=0.0, has_seat=False)
    elif usage.empty:
        out = seats.assign(tokens_in=0, tokens_out=0, usage_cost_usd=0.0, active=False)
    else:
        out = seats.merge(usage, on=["person_id", "tool", "date"], how="outer")
    out["seat_cost_usd"] = out["seat_cost_usd"].fillna(0.0).astype(float)
    out["has_seat"] = out["has_seat"].fillna(False).astype(bool)
    for c in ("tokens_in", "tokens_out"):
        out[c] = out[c].fillna(0).astype("int64")
    out["usage_cost_usd"] = out["usage_cost_usd"].fillna(0.0).astype(float)
    out["active"] = out["active"].fillna(False).astype(bool)
    return out


def clip_period(df: pd.DataFrame, start: date, end: date) -> pd.DataFrame:
    if df.empty:
        return df
    mask = (df["date"] >= pd.Timestamp(start)) & (df["date"] <= pd.Timestamp(end))
    return df.loc[mask].copy()


def finish(df: pd.DataFrame, staff: pd.DataFrame, *, source: str | None = None) -> pd.DataFrame:
    """Fill person, team, source, owner and service flags from the staff list.
    Rows that already carry these (API key rows) keep them."""
    df = df.copy()
    lookup = staff.set_index("person_id") if not staff.empty else pd.DataFrame(columns=["person", "team"])
    for col, default in (("is_service", False), ("source", source), ("owner", None),
                         ("person", None), ("team", None)):
        if col not in df.columns:
            df[col] = default
    named = ~df["is_service"].astype(bool)
    df.loc[named, "person"] = df.loc[named, "person_id"].map(lookup.get("person", pd.Series(dtype=str)))
    df.loc[named, "team"] = df.loc[named, "person_id"].map(lookup.get("team", pd.Series(dtype=str)))
    df.loc[named & df["person"].isna(), "person"] = df.loc[named & df["person"].isna(), "person_id"]
    df["team"] = df["team"].fillna("Not on staff list")
    # A named person's own spend is owned by that person.
    owner_missing = named & (df["owner"].isna() | (df["owner"] == ""))
    df.loc[owner_missing, "owner"] = df.loc[owner_missing, "person_id"]
    if source is not None:
        df["source"] = df["source"].fillna(source)
    df["source"] = df["source"].fillna(df["tool"])
    df["is_service"] = df["is_service"].astype(bool)
    df["owner"] = df["owner"].astype(object).where(
        df["owner"].map(lambda o: isinstance(o, str) and o.strip() != ""), None)
    return df[ALL_COLUMNS]
