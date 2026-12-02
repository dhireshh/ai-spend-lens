"""Generic CSV mapper: add any tool with a small YAML file, no new code.

Example mappers/cursor.yaml:

    tool: Cursor                 # must match the name in the seat price list
    file: generic/cursor_usage.csv
    seat: true                   # everyone in the export holds a paid seat for the whole period
    columns:                     # which column holds what; leave out what the export lacks
      person: Email
      date: Date
      tokens_in: Input Tokens
      tokens_out: Output Tokens
      usage_cost: Usage Cost (USD)
      active: Is Active
    activity_columns: [Requests] # optional: any of these above zero also means active that day
    date_format: "%Y-%m-%d"      # optional
    cost_in_cents: false         # optional

A day counts as active if the `active` column says yes, or any token, cost or activity
column is above zero.
"""

from __future__ import annotations

import pandas as pd

from spendlens.common import combine_seats_and_usage, norm_id, seat_frame

TRUTHY = {"true", "yes", "y", "1", "active", "t"}


def _num(series: pd.Series) -> pd.Series:
    cleaned = series.astype(str).str.replace(r"[,$\s]", "", regex=True)
    return pd.to_numeric(cleaned, errors="coerce").fillna(0)


def read_usage(mapper: dict, folder) -> pd.DataFrame:
    cols = mapper.get("columns", {})
    for needed in ("person", "date"):
        if needed not in cols:
            raise ValueError(f"Mapper {mapper.get('_file', mapper.get('tool'))} needs a '{needed}' column")
    raw = pd.read_csv(folder / mapper["file"], dtype=str)
    missing = [c for c in cols.values() if c not in raw.columns]
    missing += [c for c in mapper.get("activity_columns", []) if c not in raw.columns]
    if missing:
        raise ValueError(f"Mapper for {mapper['tool']}: columns {missing} not in {mapper['file']}. "
                         f"Columns found: {list(raw.columns)}")

    out = pd.DataFrame({
        "person_id": raw[cols["person"]].map(norm_id),
        "tool": mapper["tool"],
        "date": pd.to_datetime(raw[cols["date"]], format=mapper.get("date_format")).dt.normalize(),
    })
    out["tokens_in"] = _num(raw[cols["tokens_in"]]).astype("int64") if "tokens_in" in cols else 0
    out["tokens_out"] = _num(raw[cols["tokens_out"]]).astype("int64") if "tokens_out" in cols else 0
    cost = _num(raw[cols["usage_cost"]]) if "usage_cost" in cols else pd.Series(0.0, index=raw.index)
    out["usage_cost_usd"] = cost / 100.0 if mapper.get("cost_in_cents") else cost

    active = pd.Series(False, index=raw.index)
    if "active" in cols:
        active |= raw[cols["active"]].astype(str).str.strip().str.lower().isin(TRUTHY)
    for c in mapper.get("activity_columns", []):
        active |= _num(raw[c]) > 0
    active |= (out["tokens_in"] > 0) | (out["tokens_out"] > 0) | (out["usage_cost_usd"] > 0)
    out["active"] = active
    return out


def read(mapper: dict, folder, start, end, seat_prices: dict[str, float]) -> pd.DataFrame:
    usage = read_usage(mapper, folder)
    seats = pd.DataFrame()
    if mapper.get("seat", True):
        tool = mapper["tool"]
        if tool not in seat_prices:
            raise ValueError(f"No seat price for {tool!r} in the seat price list")
        seats = seat_frame(sorted(usage["person_id"].unique()), tool, seat_prices[tool], start, end)
    return combine_seats_and_usage(seats, usage)
