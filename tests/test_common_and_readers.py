import json
from datetime import date, datetime, timezone

import pandas as pd
import pytest

from spendlens.common import seat_frame
from spendlens.readers import anthropic, generic_csv, m365_copilot, openai
from spendlens.readers.api_keys import key_lookup, resolve


def test_seat_cost_adds_up_to_one_price_per_month():
    s = seat_frame(["a"], "X", 30.0, date(2026, 6, 1), date(2026, 7, 31))
    by_month = s.groupby(s["date"].dt.month)["seat_cost_usd"].sum()
    assert by_month[6] == pytest.approx(30.0) and by_month[7] == pytest.approx(30.0)
    assert len(s) == 61


def test_unmapped_api_key_is_an_unowned_service():
    r = resolve("key_zzz", key_lookup([], "openai"), "OpenAI")
    assert r["is_service"] and r["owner"] is None and "key_zzz" in r["person"]


def test_person_key_is_owned_by_that_person():
    keys = [{"vendor": "openai", "key_id": "k1", "name": "Script", "person": "Jo@Example.com"}]
    r = resolve("k1", key_lookup(keys, "openai"), "OpenAI")
    assert not r["is_service"] and r["person_id"] == "jo@example.com" and r["owner"] == "jo@example.com"


# ---------- Anthropic ----------

def write(path, doc):
    path.write_text(json.dumps(doc))
    return path


def test_anthropic_cost_is_cents_and_shared_by_matching_tokens(tmp_path):
    usage = {"data": [{"starting_at": "2026-06-01T00:00:00Z", "results": [
        {"api_key_id": "k1", "workspace_id": "w", "model": "m", "uncached_input_tokens": 300,
         "cache_read_input_tokens": 0, "cache_creation": {}, "output_tokens": 100},
        {"api_key_id": "k2", "workspace_id": "w", "model": "m", "uncached_input_tokens": 100,
         "cache_read_input_tokens": 0, "cache_creation": {}, "output_tokens": 300},
    ]}]}
    cost = {"data": [{"starting_at": "2026-06-01T00:00:00Z", "results": [
        {"amount": "400.0", "currency": "USD", "workspace_id": "w", "model": "m", "token_type": "uncached_input_tokens"},
        {"amount": "800.0", "currency": "USD", "workspace_id": "w", "model": "m", "token_type": "output_tokens"},
        {"amount": "100.0", "currency": "USD", "workspace_id": "w", "model": None, "token_type": None},
    ]}]}
    u, c = write(tmp_path / "u.json", usage), write(tmp_path / "c.json", cost)
    keys = [{"vendor": "anthropic", "key_id": "k1", "name": "A", "person": "a@x"},
            {"vendor": "anthropic", "key_id": "k2", "name": "B", "person": "b@x"}]
    df = anthropic.read(u, c, keys).set_index("person_id")
    # input $4.00 split 3:1, output $8.00 split 1:3, untyped $1.00 split by all tokens 400:400
    assert df.loc["a@x", "usage_cost_usd"] == pytest.approx(3.0 + 2.0 + 0.5)
    assert df.loc["b@x", "usage_cost_usd"] == pytest.approx(1.0 + 6.0 + 0.5)
    assert df.loc["a@x", "tokens_in"] == 300 and df.loc["a@x", "tokens_out"] == 100


def test_anthropic_cost_with_no_tokens_is_kept_as_unallocated(tmp_path):
    u = write(tmp_path / "u.json", {"data": []})
    c = write(tmp_path / "c.json", {"data": [{"starting_at": "2026-06-01T00:00:00Z", "results": [
        {"amount": "250", "currency": "USD", "workspace_id": "w", "model": None, "token_type": None}]}]})
    df = anthropic.read(u, c, [])
    assert df["usage_cost_usd"].sum() == pytest.approx(2.5)
    assert df.iloc[0]["is_service"] and df.iloc[0]["owner"] is None


# ---------- OpenAI ----------

def test_openai_reads_unix_seconds_and_joins_cost(tmp_path):
    st = int(datetime(2026, 6, 3, tzinfo=timezone.utc).timestamp())
    u = write(tmp_path / "u.json", {"data": [{"start_time": st, "results": [
        {"api_key_id": "k1", "input_tokens": 1000, "output_tokens": 200}]}]})
    c = write(tmp_path / "c.json", {"data": [{"start_time": st, "results": [
        {"api_key_id": "k1", "amount": {"value": 1.25, "currency": "usd"}}]}]})
    df = openai.read(u, c, [{"vendor": "openai", "key_id": "k1", "name": "Bot", "service": True, "team": "CS"}])
    r = df.iloc[0]
    assert r["date"] == pd.Timestamp("2026-06-03") and r["usage_cost_usd"] == 1.25
    assert r["tokens_in"] == 1000 and r["person"] == "Bot" and r["team"] == "CS" and r["owner"] is None


# ---------- Microsoft 365 Copilot ----------

def test_copilot_weekly_export_becomes_days_and_seats(tmp_path):
    (tmp_path / "lic.csv").write_text("Display name,User principal name,Licenses\n"
                                      "A,a@x,Microsoft 365 E3; Microsoft 365 Copilot\nB,b@x,Microsoft 365 E3\n")
    (tmp_path / "act.csv").write_text("PersonId,MetricDate,Total Copilot active days\n"
                                      "a@x,2026-06-01,3\nb@x,2026-06-01,5\n")
    cfg = {"licences": "lic.csv", "activity": "act.csv", "licence_match": "Copilot"}
    df = m365_copilot.read(cfg, tmp_path, date(2026, 6, 1), date(2026, 6, 30), 30.0, 4)
    assert set(df["person_id"]) == {"a@x"}  # b has no licence
    assert df["active"].sum() == 3
    assert df.loc[df["active"], "date"].dt.day.tolist() == [1, 2, 3]
    assert df["seat_cost_usd"].sum() == pytest.approx(30.0)


# ---------- generic mapper ----------

def test_generic_mapper_reads_cents_truthy_and_activity_columns(tmp_path):
    (tmp_path / "t.csv").write_text("Day,Who,On,Calls,Cents\n"
                                    "2026-06-01,A@X,yes,0,0\n2026-06-02,a@x,no,4,0\n"
                                    "2026-06-03,a@x,no,0,250\n2026-06-04,a@x,no,0,0\n")
    mapper = {"tool": "T", "file": "t.csv", "cost_in_cents": True, "activity_columns": ["Calls"],
              "columns": {"person": "Who", "date": "Day", "active": "On", "usage_cost": "Cents"}}
    df = generic_csv.read(mapper, tmp_path, date(2026, 6, 1), date(2026, 6, 30), {"T": 15.0})
    assert df["active"].sum() == 3
    assert df["usage_cost_usd"].sum() == pytest.approx(2.5)
    assert df["seat_cost_usd"].sum() == pytest.approx(15.0) and set(df["person_id"]) == {"a@x"}


def test_generic_mapper_names_missing_columns(tmp_path):
    (tmp_path / "t.csv").write_text("Date,Email\n2026-06-01,a@x\n")
    mapper = {"tool": "T", "file": "t.csv", "columns": {"person": "Email", "date": "Date", "usage_cost": "Cost"}}
    with pytest.raises(ValueError, match="Cost"):
        generic_csv.read(mapper, tmp_path, date(2026, 6, 1), date(2026, 6, 30), {"T": 1.0})
