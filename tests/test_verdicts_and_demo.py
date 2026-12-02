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
