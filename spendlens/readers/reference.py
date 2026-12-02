"""Staff list and seat price list."""

from __future__ import annotations

from pathlib import Path

import pandas as pd

from spendlens.common import norm_id


def _pick(df: pd.DataFrame, *names: str) -> str:
    lower = {c.strip().lower(): c for c in df.columns}
    for n in names:
        if n.lower() in lower:
            return lower[n.lower()]
    raise ValueError(f"None of the columns {names} found. Columns are: {list(df.columns)}")


def read_staff(path: str | Path) -> pd.DataFrame:
    """Staff list CSV with columns for name, email and team."""
    df = pd.read_csv(path, dtype=str)
    name = _pick(df, "name", "person", "display name")
    email = _pick(df, "email", "user principal name", "upn")
    team = _pick(df, "team", "department")
    out = pd.DataFrame({
        "person_id": df[email].map(norm_id),
        "person": df[name].str.strip(),
        "team": df[team].str.strip(),
    })
    return out.drop_duplicates("person_id")


def read_seat_prices(path: str | Path) -> dict[str, float]:
    """Seat price CSV: tool, monthly price per seat in USD."""
    df = pd.read_csv(path, dtype=str)
    tool = _pick(df, "tool")
    price = _pick(df, "monthly_price_usd", "monthly price", "price")
    return {t.strip(): float(p) for t, p in zip(df[tool], df[price])}
