import sys
from pathlib import Path

import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from spendlens.common import ALL_COLUMNS  # noqa: E402

DEFAULTS = {"person": None, "team": "Team A", "tool": "Tool", "seat_cost_usd": 0.0, "tokens_in": 0,
            "tokens_out": 0, "usage_cost_usd": 0.0, "active": False, "person_id": None, "source": None,
            "is_service": False, "owner": None, "has_seat": False}


def make_rows(records):
    """Build common-format rows from short dicts. person_id defaults to person, source to tool."""
    out = []
    for r in records:
        row = {**DEFAULTS, **r}
        row["person_id"] = row["person_id"] or row["person"]
        row["source"] = row["source"] or row["tool"]
        if row["owner"] is None and not row["is_service"]:
            row["owner"] = row["person_id"]
        row["date"] = pd.Timestamp(row["date"])
        out.append(row)
    return pd.DataFrame(out)[ALL_COLUMNS]


def seat_days(person, tool, month, active_days, price=30.0, team="Team A", days_in_month=30):
    """A seat for a whole 30-day month with the first `active_days` days active."""
    return [{"person": person, "team": team, "tool": tool, "date": f"{month}-{d:02d}",
             "seat_cost_usd": price / days_in_month, "active": d <= active_days, "has_seat": True}
            for d in range(1, days_in_month + 1)]


@pytest.fixture
def rows_factory():
    return make_rows
