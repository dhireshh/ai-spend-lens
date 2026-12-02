"""Microsoft 365 Copilot: licence list plus activity.

Licence list: one row per user with their licences (modelled on the admin centre
"Active users" export). The column names are not published, so they are set in settings.yaml.
A user holds a Copilot seat if their licences text contains `licence_match`.

Activity, two formats:
  dashboard_weekly  Copilot Dashboard (Viva Insights) "Export by week": one row per person per
                    week with the number of active days. Column names are set in settings.yaml
                    because Microsoft does not publish them as text. The week is expanded into
                    days by marking the first N days of the week active, so month totals are
                    exact except for weeks that cross a month boundary.
  graph_usage       Graph getMicrosoft365CopilotUsageUserDetail CSV (documented headers). This
                    only gives a last activity date, so active days cannot be counted. It is used
                    as an estimate for the 30 days before the report refresh date only: a seat used
                    in that window is treated as active, otherwise idle.
"""

from __future__ import annotations

from datetime import timedelta

import pandas as pd

from spendlens.common import combine_seats_and_usage, norm_id, seat_frame

TOOL = "Microsoft 365 Copilot"

DEFAULT_LICENCE_COLUMNS = {"person": "User principal name", "licences": "Licenses"}
DEFAULT_WEEKLY_COLUMNS = {"person": "PersonId", "week_start": "MetricDate",
                          "active_days": "Total Copilot active days"}
GRAPH_COLUMNS = {"person": "User Principal Name", "last_activity": "Last Activity Date",
                 "refresh": "Report Refresh Date"}


def read_licences(path, columns: dict | None = None, match: str = "Copilot") -> list[str]:
    cols = {**DEFAULT_LICENCE_COLUMNS, **(columns or {})}
    df = pd.read_csv(path, dtype=str).fillna("")
    has = df[cols["licences"]].str.contains(match, case=False, regex=False)
    return sorted({norm_id(p) for p in df.loc[has, cols["person"]]})


def weekly_to_days(path, columns: dict | None = None) -> pd.DataFrame:
    cols = {**DEFAULT_WEEKLY_COLUMNS, **(columns or {})}
    df = pd.read_csv(path, dtype=str)
    rows = []
    for person, week, n in zip(df[cols["person"]], df[cols["week_start"]], df[cols["active_days"]]):
        start = pd.Timestamp(week)
        n = int(float(n or 0))
        for i in range(min(max(n, 0), 7)):
            rows.append({"person_id": norm_id(person), "tool": TOOL,
                         "date": start + timedelta(days=i), "active": True})
    return pd.DataFrame(rows, columns=["person_id", "tool", "date", "active"])


def graph_to_days(path, min_active_days: int) -> tuple[pd.DataFrame, pd.Timestamp, pd.Timestamp]:
    df = pd.read_csv(path, dtype=str).fillna("")
    refresh = pd.Timestamp(df[GRAPH_COLUMNS["refresh"]].iloc[0])
    window_start = refresh - timedelta(days=29)
    rows = []
    for person, last in zip(df[GRAPH_COLUMNS["person"]], df[GRAPH_COLUMNS["last_activity"]]):
        if not last:
            continue
        last = pd.Timestamp(last)
        if last >= window_start:
            for i in range(min_active_days):
                rows.append({"person_id": norm_id(person), "tool": TOOL,
                             "date": max(last - timedelta(days=i), window_start), "active": True})
    return pd.DataFrame(rows, columns=["person_id", "tool", "date", "active"]), window_start, refresh


def read(cfg: dict, folder, start, end, seat_price: float, min_active_days: int) -> pd.DataFrame:
    tool = cfg.get("tool", TOOL)
    holders = read_licences(folder / cfg["licences"], cfg.get("licence_columns"),
                            cfg.get("licence_match", "Copilot"))
    fmt = cfg.get("activity_format", "dashboard_weekly")
    if fmt == "dashboard_weekly":
        activity = weekly_to_days(folder / cfg["activity"], cfg.get("activity_columns"))
    elif fmt == "graph_usage":
        activity, start, end = graph_to_days(folder / cfg["activity"], min_active_days)
    else:
        raise ValueError(f"Unknown activity_format {fmt!r} for Microsoft 365 Copilot")
    activity = activity.drop_duplicates(["person_id", "date"]).assign(tool=tool)
    # Activity from people without a licence is ignored: we are measuring paid seats.
    activity = activity[activity["person_id"].isin(holders)]
    seats = seat_frame(holders, tool, seat_price, pd.Timestamp(start).date(), pd.Timestamp(end).date())
    return combine_seats_and_usage(seats, activity)
