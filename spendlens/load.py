"""Read every input named in settings.yaml into one common-format table."""

from __future__ import annotations

import json
from pathlib import Path

import pandas as pd

from spendlens.common import ALL_COLUMNS, clip_period, finish
from spendlens.config import Settings
from spendlens.readers import anthropic, generic_csv, m365_copilot, openai
from spendlens.readers.reference import read_seat_prices, read_staff


def load_all(settings: Settings, exports: str | Path) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Return (rows, staff). rows is in the common format, clipped to the settings period."""
    exports = Path(exports)
    inputs = settings.inputs
    staff = read_staff(exports / inputs.get("staff", "staff.csv"))
    prices = read_seat_prices(exports / inputs.get("seat_prices", "seat_prices.csv"))
    start, end = settings.period_start, settings.period_end
    if inputs.get("api_keys_file"):
        settings.api_keys = settings.api_keys + json.loads((exports / inputs["api_keys_file"]).read_text())
    settings.staff_teams = staff["team"].value_counts().to_dict()
    sources = settings.tool_sources = {}
    parts = []

    if "anthropic" in inputs:
        c = inputs["anthropic"]
        parts.append(finish(anthropic.read(exports / c["usage"], exports / c["cost"], settings.api_keys), staff))
        sources[anthropic.TOOL] = "Anthropic Admin API usage and cost reports"
    if "openai" in inputs:
        c = inputs["openai"]
        parts.append(finish(openai.read(exports / c["usage"], exports / c["costs"], settings.api_keys), staff))
        sources[openai.TOOL] = "OpenAI Admin API usage and costs"
    if "m365_copilot" in inputs:
        c = inputs["m365_copilot"]
        tool = c.get("tool", m365_copilot.TOOL)
        if tool not in prices:
            raise ValueError(f"No seat price for {tool!r} in the seat price list")
        parts.append(finish(m365_copilot.read(c, exports, start, end, prices[tool],
                                              settings.min_active_days), staff, source=tool))
        sources[tool] = ("Microsoft 365 licence list and Copilot Dashboard weekly export"
                         if c.get("activity_format", "dashboard_weekly") == "dashboard_weekly"
                         else "Microsoft 365 licence list and Graph usage report (estimate)")
    for mapper in settings.mappers:
        parts.append(finish(generic_csv.read(mapper, exports, start, end, prices), staff, source=mapper["tool"]))
        sources[mapper["tool"]] = f"CSV export ({Path(mapper['file']).name})"

    parts = [p for p in parts if not p.empty]
    rows = pd.concat(parts, ignore_index=True) if parts else pd.DataFrame(columns=ALL_COLUMNS)
    rows["date"] = pd.to_datetime(rows["date"])
    return clip_period(rows, start, end).reset_index(drop=True), staff
