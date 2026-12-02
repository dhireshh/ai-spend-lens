"""Run every analysis once and hold the results for the outputs."""

from __future__ import annotations

from dataclasses import dataclass

import pandas as pd

from spendlens import analysis as an
from spendlens.config import Settings
from spendlens.verdicts import Verdict, decide


@dataclass
class Results:
    settings: Settings
    rows: pd.DataFrame
    month: pd.Period                # latest month in the period, used for "per month now" figures
    by_tool: pd.DataFrame
    by_team: pd.DataFrame
    by_person: pd.DataFrame
    by_month: pd.DataFrame
    by_tool_month: pd.DataFrame
    seat_months: pd.DataFrame
    idle: pd.DataFrame
    concentration: an.Concentration
    overlap: pd.DataFrame
    spikes: pd.DataFrame
    recoverable: pd.DataFrame
    verdicts: list[Verdict]

    @property
    def fx(self) -> float:
        return self.settings.usd_to_nzd

    @property
    def recoverable_monthly_usd(self) -> float:
        return float(self.recoverable["seat_cost_usd"].sum())

    @property
    def total_usd(self) -> float:
        return float(self.rows["total_cost_usd"].sum())

    def name_of(self, person_id) -> str:
        if not isinstance(person_id, str) or not person_id:
            return "Nobody"
        hit = self.rows.loc[self.rows["person_id"] == person_id, "person"]
        return str(hit.iloc[0]) if len(hit) else person_id

    @property
    def copilot_idle(self) -> pd.DataFrame:
        return self.idle[self.idle["tool"] == "Microsoft 365 Copilot"]


def build(rows: pd.DataFrame, settings: Settings) -> Results:
    rows = an.prepare(rows)
    month = an.months(rows)[-1]
    sm = an.seat_months(rows, settings.min_active_days)
    ov = an.overlap(sm, settings.overlap_groups, month)
    spk = an.spikes(rows, settings.spike_threshold_pct, settings.spike_min_increase_usd)
    return Results(
        settings=settings, rows=rows, month=month,
        by_tool=an.spend_by(rows, "tool"), by_team=an.spend_by(rows, "team"),
        by_person=an.spend_by(rows[~rows["is_service"]], "person", "team"),
        by_month=an.spend_by(rows, "month").sort_values("month").reset_index(drop=True),
        by_tool_month=an.spend_by(rows, "tool", "month"),
        seat_months=sm, idle=an.idle_by_tool_month(sm),
        concentration=an.concentration(rows, settings.top_n),
        overlap=ov, spikes=spk, recoverable=an.recoverable_seats(sm, ov, month),
        verdicts=decide(rows, sm, ov, spk, settings.overlap_groups, month, settings.usd_to_nzd,
                        settings.verdicts),
    )
