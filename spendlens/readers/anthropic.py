"""Anthropic (Claude) API usage and cost.

Reads the Admin API report JSON, saved one page per file:
  usage:  GET /v1/organizations/usage_report/messages
          bucket_width=1d, group_by[]=api_key_id, group_by[]=workspace_id, group_by[]=model
  cost:   GET /v1/organizations/cost_report
          group_by[]=workspace_id, group_by[]=description

The cost report cannot be grouped by API key, and its amount is in cents as a decimal string.
So each day's cost for a workspace, model and token type is shared across that day's API keys
in proportion to the tokens of the same type they used. Cost lines with no matching tokens
(eg web search) are shared by total tokens in that workspace and day.
"""

from __future__ import annotations

import glob
import json
from pathlib import Path
from typing import Any, Iterable

import pandas as pd

from spendlens.readers.api_keys import key_lookup, resolve

TOOL = "Anthropic API"
INPUT_TYPES = [
    "uncached_input_tokens",
    "cache_read_input_tokens",
    "cache_creation.ephemeral_5m_input_tokens",
    "cache_creation.ephemeral_1h_input_tokens",
]
OUTPUT_TYPES = ["output_tokens"]


def _pages(pattern: str | Path) -> Iterable[dict[str, Any]]:
    for f in sorted(glob.glob(str(pattern))):
        doc = json.loads(Path(f).read_text())
        for page in doc if isinstance(doc, list) else [doc]:
            yield page


def usage_long(pattern: str | Path) -> pd.DataFrame:
    rows = []
    for page in _pages(pattern):
        for bucket in page.get("data", []):
            day = str(bucket["starting_at"])[:10]
            for r in bucket.get("results", []):
                base = {"date": day, "api_key_id": r.get("api_key_id"),
                        "workspace_id": r.get("workspace_id") or "default", "model": r.get("model")}
                cc = r.get("cache_creation") or {}
                values = {
                    "uncached_input_tokens": r.get("uncached_input_tokens", 0),
                    "cache_read_input_tokens": r.get("cache_read_input_tokens", 0),
                    "cache_creation.ephemeral_5m_input_tokens": cc.get("ephemeral_5m_input_tokens", 0),
                    "cache_creation.ephemeral_1h_input_tokens": cc.get("ephemeral_1h_input_tokens", 0),
                    "output_tokens": r.get("output_tokens", 0),
                }
                for t, v in values.items():
                    if v:
                        rows.append({**base, "token_type": t, "tokens": int(v)})
    return pd.DataFrame(rows, columns=["date", "api_key_id", "workspace_id", "model", "token_type", "tokens"])


def cost_long(pattern: str | Path) -> pd.DataFrame:
    rows = []
    for page in _pages(pattern):
        for bucket in page.get("data", []):
            day = str(bucket["starting_at"])[:10]
            for r in bucket.get("results", []):
                if str(r.get("currency", "USD")).upper() != "USD":
                    raise ValueError(f"Unexpected currency {r.get('currency')} in Anthropic cost report")
                rows.append({"date": day, "workspace_id": r.get("workspace_id") or "default",
                             "model": r.get("model"), "token_type": r.get("token_type"),
                             "cost_usd": float(r["amount"]) / 100.0})  # cents to dollars
    return pd.DataFrame(rows, columns=["date", "workspace_id", "model", "token_type", "cost_usd"])


def allocate_cost(usage: pd.DataFrame, cost: pd.DataFrame) -> pd.DataFrame:
    """Share each cost line across API keys. Returns date, api_key_id, workspace_id, cost_usd."""
    out = []
    if cost.empty:
        return pd.DataFrame(columns=["date", "api_key_id", "workspace_id", "cost_usd"])
    by_type = usage.groupby(["date", "workspace_id", "model", "token_type", "api_key_id"], dropna=False)["tokens"].sum()
    by_day = usage.groupby(["date", "workspace_id", "api_key_id"], dropna=False)["tokens"].sum()
    for line in cost.itertuples(index=False):
        shares = None
        if pd.notna(line.model) and pd.notna(line.token_type):
            try:
                shares = by_type.loc[(line.date, line.workspace_id, line.model, line.token_type)]
            except KeyError:
                shares = None
        if shares is None or shares.sum() == 0:
            try:
                shares = by_day.loc[(line.date, line.workspace_id)]
            except KeyError:
                shares = None
        if shares is None or shares.sum() == 0:
            out.append({"date": line.date, "api_key_id": f"unallocated ({line.workspace_id})",
                        "workspace_id": line.workspace_id, "cost_usd": line.cost_usd})
            continue
        total = shares.sum()
        for key, toks in shares.items():
            out.append({"date": line.date, "api_key_id": key, "workspace_id": line.workspace_id,
                        "cost_usd": line.cost_usd * toks / total})
    return pd.DataFrame(out)


def read(usage_pattern: str | Path, cost_pattern: str | Path, api_keys: list[dict]) -> pd.DataFrame:
    usage = usage_long(usage_pattern)
    cost = cost_long(cost_pattern)
    alloc = allocate_cost(usage, cost)

    tok = usage.assign(
        tokens_in=lambda d: d["tokens"].where(d["token_type"].isin(INPUT_TYPES), 0),
        tokens_out=lambda d: d["tokens"].where(d["token_type"].isin(OUTPUT_TYPES), 0),
    ).groupby(["date", "api_key_id"], dropna=False)[["tokens_in", "tokens_out"]].sum().reset_index()
    money = alloc.groupby(["date", "api_key_id"], dropna=False)["cost_usd"].sum().reset_index()
    df = tok.merge(money, on=["date", "api_key_id"], how="outer").fillna(
        {"tokens_in": 0, "tokens_out": 0, "cost_usd": 0.0})
    return to_rows(df, key_lookup(api_keys, "anthropic"), "Anthropic")


def to_rows(df: pd.DataFrame, lookup: dict, vendor_label: str, tool: str = TOOL) -> pd.DataFrame:
    """Turn per-key, per-day totals into common-format rows (person and team filled in later)."""
    rows = []
    for r in df.itertuples(index=False):
        ident = resolve(r.api_key_id if pd.notna(r.api_key_id) else None, lookup, vendor_label)
        rows.append({
            **ident, "tool": tool, "date": pd.Timestamp(r.date),
            "seat_cost_usd": 0.0, "tokens_in": int(r.tokens_in), "tokens_out": int(r.tokens_out),
            "usage_cost_usd": float(r.cost_usd),
            "active": bool(r.tokens_in or r.tokens_out or r.cost_usd), "has_seat": False,
        })
    return pd.DataFrame(rows)
