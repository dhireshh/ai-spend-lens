"""Load the run settings (settings.yaml) and the generic tool mappers beside it."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from pathlib import Path
from typing import Any

import yaml


@dataclass
class Settings:
    path: Path
    company: str
    period_start: date
    period_end: date
    usd_to_nzd: float
    rate_date: str
    min_active_days: int
    spike_threshold_pct: float
    spike_min_increase_usd: float
    top_n: int
    overlap_groups: dict[str, list[str]]
    inputs: dict[str, Any]
    api_keys: list[dict[str, Any]]
    verdicts: dict[str, float] = field(default_factory=dict)
    is_demo: bool = False
    scope: dict[str, Any] = field(default_factory=dict)          # company description, tools, not covered
    # Filled in when the exports are read:
    tool_sources: dict[str, str] = field(default_factory=dict)   # tool -> where its data came from
    staff_teams: dict[str, int] = field(default_factory=dict)    # team -> headcount from the staff list
    rate_source: str = ""        # blank means the rate is illustrative
    rate_source_date: str = ""
    mappers: list[dict[str, Any]] = field(default_factory=list)

    @property
    def folder(self) -> Path:
        return self.path.parent

    @property
    def rate_label(self) -> str:
        rate = f"NZ${self.usd_to_nzd:.2f} per US$1"
        if self.rate_source:
            when = f", {self.rate_source_date}" if self.rate_source_date else ""
            return f"Exchange rate {rate}. Source: {self.rate_source}{when}."
        return (f"Exchange rate {rate} is illustrative, set in config (dated {self.rate_date}). "
                f"It is not a market rate.")


def _as_date(value: Any) -> date:
    if isinstance(value, date):
        return value
    return date.fromisoformat(str(value))


def load_settings(path: str | Path) -> Settings:
    path = Path(path).resolve()
    raw = yaml.safe_load(path.read_text())
    currency = raw.get("currency", {})
    idle = raw.get("idle", {})
    spikes = raw.get("spikes", {})
    period = raw["period"]

    mapper_dir = path.parent / raw.get("mappers_folder", "mappers")
    mappers = []
    if mapper_dir.is_dir():
        for mp in sorted(mapper_dir.glob("*.yaml")):
            m = yaml.safe_load(mp.read_text())
            m["_file"] = mp.name
            mappers.append(m)

    return Settings(
        path=path,
        company=raw.get("company", "Client"),
        period_start=_as_date(period["start"]),
        period_end=_as_date(period["end"]),
        usd_to_nzd=float(currency.get("usd_to_nzd", 1.0)),
        rate_date=str(currency.get("rate_date", "not set")),
        min_active_days=int(idle.get("min_active_days", 4)),
        spike_threshold_pct=float(spikes.get("threshold_pct", 50)),
        spike_min_increase_usd=float(spikes.get("min_increase_usd", 0)),
        top_n=int(raw.get("concentration", {}).get("top_n", 5)),
        overlap_groups={k: list(v) for k, v in (raw.get("overlap_groups") or {}).items()},
        inputs=raw.get("inputs", {}),
        api_keys=list(raw.get("api_keys") or []),
        verdicts={k: float(v) for k, v in (raw.get("verdicts") or {}).items()},
        mappers=mappers,
        is_demo=bool(raw.get("demo", False)),
        scope=dict(raw.get("scope") or {}),
        rate_source=str(currency.get("rate_source") or ""),
        rate_source_date=str(currency.get("rate_source_date") or ""),
    )
