"""Run every analysis once and hold the results for the outputs."""

from __future__ import annotations

from dataclasses import dataclass

import pandas as pd

from spendlens import analysis as an
from spendlens.config import Settings
from spendlens.scope import Scope, build_scope
from spendlens.verdicts import Verdict, decide


@dataclass
class Results:
    settings: Settings
    rows: pd.DataFrame
    month: pd.Period                # latest month in the period, used for "per month now" figures
    by_tool: pd.DataFrame
    by_team: pd.DataFrame
    by_month: pd.DataFrame
    by_tool_month: pd.DataFrame
    seat_months: pd.DataFrame
    idle: pd.DataFrame
    concentration: an.Concentration
    overlap: pd.DataFrame
    spikes: pd.DataFrame
    recoverable: pd.DataFrame
    verdicts: list[Verdict]
    value_check: dict[str, float]     # usage spend that needs a value check, latest month
    scope: Scope

    @property
    def fx(self) -> float:
        return self.settings.usd_to_nzd

    @property
    def recoverable_monthly_usd(self) -> float:
        return float(self.recoverable["seat_cost_usd"].sum())

    @property
    def total_usd(self) -> float:
        return float(self.rows["total_cost_usd"].sum())

    def idle_teams(self, tool: str = "Microsoft 365 Copilot") -> pd.DataFrame:
        return an.idle_by_team(self.seat_months, tool, self.month)

    def team_label(self, source: str) -> str:
        """A spend source without personal detail: shared services keep their name, a personal
        API key becomes its tool and team."""
        hit = self.rows[self.rows["source"] == source]
        if hit.empty or hit["is_service"].iloc[0]:
            return source
        return f"{hit['tool'].iloc[0]} ({hit['team'].iloc[0]})"

    @property
    def copilot_idle(self) -> pd.DataFrame:
        return self.idle[self.idle["tool"] == "Microsoft 365 Copilot"]


def build(rows: pd.DataFrame, settings: Settings) -> Results:
    rows = an.prepare(rows)
    month = an.months(rows)[-1]
    sm = an.seat_months(rows, settings.min_active_days)
    ov = an.overlap(sm, settings.overlap_groups, month)
    spk = an.spikes(rows, settings.spike_threshold_pct, settings.spike_min_increase_usd)
    conc = an.concentration(rows, settings.top_n)
    return Results(
        settings=settings, rows=rows, month=month,
        by_tool=an.spend_by(rows, "tool"), by_team=an.spend_by(rows, "team"),
        by_month=an.spend_by(rows, "month").sort_values("month").reset_index(drop=True),
        by_tool_month=an.spend_by(rows, "tool", "month"),
        seat_months=sm, idle=an.idle_by_tool_month(sm),
        concentration=conc,
        value_check=an.value_check_spend(rows, list(conc.top["person_id"]), month),
        scope=build_scope(rows, settings, month),
        overlap=ov, spikes=spk, recoverable=an.recoverable_seats(sm, ov, month),
        verdicts=decide(rows, sm, ov, spk, settings.overlap_groups, month, settings.usd_to_nzd,
                        settings.verdicts),
    )
