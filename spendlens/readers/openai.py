"""OpenAI API usage and cost.

Reads the Admin API JSON, saved one page per file:
  usage:  GET /v1/organization/usage/completions  bucket_width=1d, group_by=api_key_id,model
  costs:  GET /v1/organization/costs              bucket_width=1d, group_by=api_key_id (or project_id)

Timestamps are Unix seconds. input_tokens already includes cached tokens.
Costs are amount.value in the currency given (expected "usd").
If costs are grouped by project instead of key, list the project id in api_keys as key_id.
"""

from __future__ import annotations

from datetime import datetime, timezone

import pandas as pd

from spendlens.readers.anthropic import _pages, to_rows
from spendlens.readers.api_keys import key_lookup

TOOL = "OpenAI API"


def _day(ts) -> str:
    return datetime.fromtimestamp(int(ts), tz=timezone.utc).strftime("%Y-%m-%d")


def usage_frame(pattern) -> pd.DataFrame:
    rows = []
    for page in _pages(pattern):
        for bucket in page.get("data", []):
            day = _day(bucket["start_time"])
            for r in bucket.get("results", []):
                rows.append({"date": day,
                             "api_key_id": r.get("api_key_id") or r.get("project_id"),
                             "tokens_in": int(r.get("input_tokens") or 0),
                             "tokens_out": int(r.get("output_tokens") or 0)})
    df = pd.DataFrame(rows, columns=["date", "api_key_id", "tokens_in", "tokens_out"])
    return df.groupby(["date", "api_key_id"], dropna=False, as_index=False).sum()


def cost_frame(pattern) -> pd.DataFrame:
    rows = []
    for page in _pages(pattern):
        for bucket in page.get("data", []):
            day = _day(bucket["start_time"])
            for r in bucket.get("results", []):
                amount = r.get("amount") or {}
                if str(amount.get("currency", "usd")).lower() != "usd":
                    raise ValueError(f"Unexpected currency {amount.get('currency')} in OpenAI costs")
                rows.append({"date": day,
                             "api_key_id": r.get("api_key_id") or r.get("project_id"),
                             "cost_usd": float(amount.get("value") or 0.0)})
    df = pd.DataFrame(rows, columns=["date", "api_key_id", "cost_usd"])
    return df.groupby(["date", "api_key_id"], dropna=False, as_index=False).sum()


def read(usage_pattern, cost_pattern, api_keys: list[dict]) -> pd.DataFrame:
    df = usage_frame(usage_pattern).merge(cost_frame(cost_pattern), on=["date", "api_key_id"], how="outer")
    df = df.fillna({"tokens_in": 0, "tokens_out": 0, "cost_usd": 0.0})
    return to_rows(df, key_lookup(api_keys, "openai"), "OpenAI", tool=TOOL)
