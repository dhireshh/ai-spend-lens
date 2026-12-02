from pathlib import Path

import pandas as pd
import pytest

from conftest import make_rows, seat_days
from spendlens import analysis as an
from spendlens.config import load_settings
from spendlens.load import load_all
from spendlens.results import build
from spendlens.verdicts import decide

ROOT = Path(__file__).resolve().parent.parent
GROUPS = {"coding assistants": ["Cursor", "Kiro", "Codex"]}
M = pd.Period("2026-06")


def verdicts(records, groups=GROUPS):
    rows = an.prepare(make_rows(records))
    sm = an.seat_months(rows, 4)
    ov = an.overlap(sm, groups, M)
    spk = an.spikes(rows, 50, 250)
    return {v.tool: v for v in decide(rows, sm, ov, spk, groups, M, fx=1.7)}


def test_mostly_idle_tool_is_stopped():
    v = verdicts(sum((seat_days(p, "Kiro", "2026-06", 1) for p in "abc"), [])
                 + seat_days("d", "Kiro", "2026-06", 10))
    assert v["Kiro"].call == "STOP"


def test_some_idle_seats_is_fix():
    v = verdicts(seat_days("a", "Copilot", "2026-06", 0) + seat_days("b", "Copilot", "2026-06", 10)
                 + seat_days("c", "Copilot", "2026-06", 10))
    assert v["Copilot"].call == "FIX" and "1 of 3" in v["Copilot"].reason


def test_well_used_tool_is_kept():
    v = verdicts(seat_days("a", "Rovo", "2026-06", 9) + seat_days("b", "Rovo", "2026-06", 12))
    assert v["Rovo"].call == "KEEP"


def test_overlap_keeps_standard_stops_unused_and_trims_partial():
    recs = []
    for p in "abc":
        recs += seat_days(p, "Cursor", "2026-06", 15) + seat_days(p, "Codex", "2026-06", 5)
    recs += seat_days("d", "Cursor", "2026-06", 5) + seat_days("d", "Codex", "2026-06", 15)
    v = verdicts(recs)
    assert v["Cursor"].call == "KEEP"
    assert v["Codex"].call == "FIX" and "Only 1 of its 4" in v["Codex"].reason
    recs2 = []
    for p in "abc":
        recs2 += seat_days(p, "Cursor", "2026-06", 15) + seat_days(p, "Codex", "2026-06", 5)
    assert verdicts(recs2)["Codex"].call == "STOP"


def test_unowned_spike_makes_api_fix_and_owned_steady_api_keep():
    bot = [{"person": "Bot", "is_service": True, "tool": "API", "source": "Bot", "date": d, "usage_cost_usd": v}
           for d, v in (("2026-05-10", 1000.0), ("2026-06-10", 3000.0))]
    v = verdicts(bot)
    assert v["API"].call == "FIX" and "nobody owns it" in v["API"].reason
    owned = [{"person": "a", "tool": "API2", "date": d, "usage_cost_usd": 100.0} for d in ("2026-05-10", "2026-06-10")]
    assert verdicts(owned)["API2"].call == "KEEP"


# ---------- the demo must contain the four findings in the brief ----------

@pytest.fixture(scope="module")
def demo(tmp_path_factory):
    from demo.generate import generate
    exports = generate(tmp_path_factory.mktemp("demo"))
    settings = load_settings(ROOT / "demo" / "config" / "settings.yaml")
    rows, _ = load_all(settings, exports)
    return build(rows, settings)


def test_demo_covers_six_months(demo):
    assert demo.rows["month"].nunique() == 6


def test_demo_about_40_percent_of_copilot_seats_idle(demo):
    idle = demo.copilot_idle
    assert (idle["seats"] == 120).all()
    assert 0.35 <= idle["idle_share"].mean() <= 0.45


def test_demo_top_five_drive_about_70_percent_of_token_spend(demo):
    assert 0.65 <= demo.concentration.top_share <= 0.75


def test_demo_website_team_holds_four_overlapping_coding_tools(demo):
    ov = demo.overlap
    held = ov.groupby("person_id")["tool"].nunique()
    assert len(held) == 12 and (held == 4).all()


def test_demo_one_unowned_chatbot_spike(demo):
    flagged = demo.spikes[demo.spikes["flagged"]]
    assert len(flagged) == 1 and flagged.iloc[0]["source"] == "Customer service chatbot"


def test_demo_is_the_same_every_run(tmp_path):
    from demo.generate import generate
    a, b = generate(tmp_path / "a"), generate(tmp_path / "b")
    for f in sorted(p.relative_to(a) for p in a.rglob("*") if p.is_file()):
        assert (a / f).read_bytes() == (b / f).read_bytes(), f


# ---------- latest-month basis ----------

def test_idle_rules_use_the_latest_month_not_the_period():
    recs = []
    for p in "abcd":   # idle in May, busy in June (the latest month)
        recs += seat_days(p, "Kiro", "2026-05", 0) + seat_days(p, "Kiro", "2026-06", 12)
    assert verdicts(recs)["Kiro"].call == "KEEP"
    recs = []
    for p in "abc":    # busy in May, idle in June
        recs += seat_days(p, "Kiro", "2026-05", 12) + seat_days(p, "Kiro", "2026-06", 1)
    v = verdicts(recs)["Kiro"]
    assert v.call == "STOP" and "3 of its 3 seats" in v.reason and "June" in v.reason


# ---------- value check ----------

def usage_tool(spend_by_person, tool="Codex", seats="abcdefghij"):
    recs = []
    for p in seats:
        recs += seat_days(p, tool, "2026-06", 10, price=30.0)
    for p, usd in spend_by_person.items():
        recs.append({"person": p, "tool": tool, "date": "2026-06-15", "usage_cost_usd": usd, "active": True})
    return recs


def test_value_check_when_a_few_people_drive_most_usage():
    v = verdicts(usage_tool({"a": 1500.0, "b": 1100.0, "c": 20.0}))["Codex"]
    assert v.value_check is not None and sorted(v.value_check.people) == ["a", "b"]
    assert "About NZ$4,400 a month of usage comes from 2 people, so check what it produces." in v.reason
    assert v.value_check.usage_usd == pytest.approx(2600.0)


def test_no_value_check_when_usage_is_spread_or_small():
    spread = {p: 100.0 for p in "abcdefghij"}            # usage 1000 > seats 300, but 10 people share it
    assert verdicts(usage_tool(spread))["Codex"].value_check is None
    small = {"a": 100.0}                                  # one person, but usage is under half the cost
    assert verdicts(usage_tool(small))["Codex"].value_check is None


def test_value_check_on_an_api_tool_ignores_shared_services():
    recs = [{"person": "Bot", "is_service": True, "tool": "API", "source": "Bot", "date": "2026-06-10",
             "usage_cost_usd": 900.0, "owner": "x@y"},
            {"person": "a", "tool": "API", "date": "2026-06-10", "usage_cost_usd": 100.0}]
    assert verdicts(recs)["API"].value_check is None     # the one person is only 10% of usage


def test_every_verdict_has_a_next_step_and_owner_role(demo):
    for v in demo.verdicts:
        assert v.next_step and v.owner_role, v.tool


# ---------- the demo after review ----------

def test_demo_value_check_headline_is_top_people_plus_unowned(demo):
    vc = demo.value_check
    rows = demo.rows[demo.rows["month"] == demo.month]
    top = rows[rows["person_id"].isin(demo.concentration.top["person_id"])]["usage_cost_usd"].sum()
    unowned = rows[rows["owner"].isna() & (rows["usage_cost_usd"] > 0)]["usage_cost_usd"].sum()
    assert vc["top_people_usd"] == pytest.approx(top) and vc["unowned_usd"] == pytest.approx(unowned)
    assert vc["total_usd"] == pytest.approx(top + unowned) and unowned > 0


def test_demo_codex_keeps_trim_and_adds_value_check(demo):
    v = {x.tool: x for x in demo.verdicts}["Codex"]
    assert v.call == "FIX" and "cancel the other 10" in v.reason
    assert "comes from those 2 people, so check what it produces" in v.reason


def test_demo_kiro_call_matches_the_idle_table(demo):
    idle = demo.idle[(demo.idle["tool"] == "Kiro") & (demo.idle["month"] == demo.month)].iloc[0]
    v = {x.tool: x for x in demo.verdicts}["Kiro"]
    assert f"{int(idle['idle_seats'])} of its {int(idle['seats'])} seats were idle in November" in v.reason


def test_demo_warehouse_copilot_seats_mostly_idle(demo):
    teams = demo.idle_teams().set_index("team")
    assert int(teams.loc["Warehouse and dispatch", "idle_seats"]) == 8
    assert int(teams.loc["Warehouse and dispatch", "seats"]) == 10
