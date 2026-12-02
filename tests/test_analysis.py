import pandas as pd
import pytest

from conftest import make_rows, seat_days
from spendlens import analysis as an


def prep(records):
    return an.prepare(make_rows(records))


# ---------- spend breakdowns ----------

def test_spend_by_tool_adds_seat_and_usage_cost():
    rows = prep([
        {"person": "a", "tool": "X", "date": "2026-06-01", "seat_cost_usd": 10.0},
        {"person": "a", "tool": "X", "date": "2026-06-02", "usage_cost_usd": 5.0},
        {"person": "b", "tool": "Y", "date": "2026-06-01", "usage_cost_usd": 1.0},
    ])
    out = an.spend_by(rows, "tool").set_index("tool")
    assert out.loc["X", "total_cost_usd"] == 15.0
    assert out.loc["Y", "total_cost_usd"] == 1.0
    assert list(out.index) == ["X", "Y"]  # biggest first


def test_spend_by_month():
    rows = prep([
        {"person": "a", "date": "2026-06-30", "usage_cost_usd": 2.0},
        {"person": "a", "date": "2026-07-01", "usage_cost_usd": 3.0},
    ])
    out = an.spend_by(rows, "month").set_index("month")["total_cost_usd"]
    assert out[pd.Period("2026-06")] == 2.0 and out[pd.Period("2026-07")] == 3.0


# ---------- idle seats ----------

def test_idle_is_fewer_than_four_active_days():
    rows = prep(seat_days("three", "Copilot", "2026-06", 3) + seat_days("four", "Copilot", "2026-06", 4))
    sm = an.seat_months(rows, min_active_days=4).set_index("person")
    assert sm.loc["three", "active_days"] == 3 and bool(sm.loc["three", "idle"])
    assert sm.loc["four", "active_days"] == 4 and not bool(sm.loc["four", "idle"])


def test_idle_cost_per_tool_month():
    rows = prep(seat_days("a", "Copilot", "2026-06", 0) + seat_days("b", "Copilot", "2026-06", 0)
                + seat_days("c", "Copilot", "2026-06", 10))
    idle = an.idle_by_tool_month(an.seat_months(rows, 4)).iloc[0]
    assert idle["seats"] == 3 and idle["idle_seats"] == 2
    assert idle["idle_cost_usd"] == pytest.approx(60.0)
    assert idle["seat_cost_usd"] == pytest.approx(90.0)
    assert idle["idle_share"] == pytest.approx(2 / 3)


def test_usage_rows_without_a_seat_are_not_counted_as_seats():
    rows = prep([{"person": "a", "tool": "API", "date": "2026-06-01", "usage_cost_usd": 9.0, "active": True}])
    assert an.seat_months(rows, 4).empty


# ---------- concentration ----------

def test_concentration_top_n_share_excludes_services():
    recs = [{"person": f"p{i}", "date": "2026-06-01", "usage_cost_usd": float(v)}
            for i, v in enumerate([40, 30, 10, 10, 5, 5])]
    recs.append({"person": "Chatbot", "is_service": True, "date": "2026-06-01", "usage_cost_usd": 1000.0})
    c = an.concentration(prep(recs), top_n=2)
    assert c.top_share == pytest.approx(0.70)
    assert list(c.top["person"]) == ["p0", "p1"]
    assert c.named_total_usd == 100.0
    assert c.service_total_usd == 1000.0
    assert c.people_with_spend == 6


def test_concentration_sums_a_person_across_tools_and_days():
    c = an.concentration(prep([
        {"person": "a", "tool": "X", "date": "2026-06-01", "usage_cost_usd": 3.0},
        {"person": "a", "tool": "Y", "date": "2026-07-01", "usage_cost_usd": 3.0},
        {"person": "b", "tool": "X", "date": "2026-06-01", "usage_cost_usd": 4.0},
    ]), top_n=1)
    assert c.top.iloc[0]["person"] == "a" and c.top_share == pytest.approx(0.6)


# ---------- overlap ----------

def overlap_rows():
    return prep(
        seat_days("a", "Cursor", "2026-06", 18) + seat_days("a", "Kiro", "2026-06", 2)
        + seat_days("a", "Codex", "2026-06", 5)
        + seat_days("b", "Cursor", "2026-06", 3) + seat_days("b", "Codex", "2026-06", 15)
        + seat_days("c", "Cursor", "2026-06", 12)           # only one tool: no overlap
        + seat_days("c", "Rovo", "2026-06", 9)              # not in the group
    )


def test_overlap_finds_main_tool_and_duplicates():
    sm = an.seat_months(overlap_rows(), 4)
    ov = an.overlap(sm, {"coding": ["Cursor", "Kiro", "Codex"]}, pd.Period("2026-06"))
    assert set(ov["person_id"]) == {"a", "b"}
    a = ov[ov["person_id"] == "a"].set_index("tool")
    assert set(a["main_tool"]) == {"Cursor"}
    assert not a.loc["Cursor", "is_duplicate"] and a.loc["Kiro", "is_duplicate"] and a.loc["Codex", "is_duplicate"]
    b = ov[ov["person_id"] == "b"].set_index("tool")
    assert set(b["main_tool"]) == {"Codex"} and b.loc["Cursor", "is_duplicate"]
    assert ov["is_duplicate"].sum() == 3
    assert ov.loc[ov["is_duplicate"], "seat_cost_usd"].sum() == pytest.approx(90.0)


# ---------- spikes ----------

def monthly(source, values, owner=None, service=True):
    recs = []
    for month, v in values.items():
        recs.append({"person": source, "is_service": service, "owner": owner, "tool": "API", "source": source,
                     "date": f"{month}-15", "usage_cost_usd": float(v)})
    return recs


def test_spike_over_threshold_with_no_owner_is_flagged():
    rows = prep(monthly("bot", {"2026-06": 1000, "2026-07": 1100, "2026-08": 3000}))
    s = an.spikes(rows, threshold_pct=50, min_increase_usd=250)
    assert len(s) == 1
    row = s.iloc[0]
    assert row["month"] == pd.Period("2026-08") and row["increase_pct"] == pytest.approx(172.727, rel=1e-3)
    assert bool(row["flagged"])


def test_spike_with_owner_is_listed_but_not_flagged():
    rows = prep(monthly("bot", {"2026-06": 1000, "2026-07": 2000}, owner="jo@x"))
    s = an.spikes(rows, 50, 250)
    assert len(s) == 1 and not bool(s.iloc[0]["flagged"])


def test_spike_needs_both_percent_and_dollars():
    small = prep(monthly("tiny", {"2026-06": 10, "2026-07": 100}))       # +900% but only $90
    assert an.spikes(small, 50, 250).empty
    exactly = prep(monthly("edge", {"2026-06": 1000, "2026-07": 1500}))  # exactly 50%: not over
    assert an.spikes(exactly, 50, 0).empty


def test_spike_skips_a_month_starting_from_zero():
    rows = prep(monthly("new", {"2026-06": 0.0, "2026-07": 5000}))
    assert an.spikes(rows, 50, 250).empty


def test_spike_across_a_missing_month_is_measured_from_zero_and_skipped():
    rows = prep(monthly("gap", {"2026-06": 1000, "2026-08": 3000}))
    assert an.spikes(rows, 50, 250).empty


# ---------- headline ----------

def test_recoverable_counts_a_seat_once_even_if_idle_and_duplicate():
    rows = overlap_rows()
    sm = an.seat_months(rows, 4)
    month = pd.Period("2026-06")
    ov = an.overlap(sm, {"coding": ["Cursor", "Kiro", "Codex"]}, month)
    rec = an.recoverable_seats(sm, ov, month)
    # a: Kiro (idle and duplicate), Codex (duplicate); b: Cursor (idle and duplicate). c is fine.
    assert sorted(zip(rec["person_id"], rec["tool"])) == [("a", "Codex"), ("a", "Kiro"), ("b", "Cursor")]
    assert rec["seat_cost_usd"].sum() == pytest.approx(90.0)
