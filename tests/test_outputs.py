import re
from pathlib import Path

import pandas as pd
import pytest
from reportlab import rl_config

from spendlens import board_pdf, dashboard, licence_actions
from spendlens.config import load_settings
from spendlens.load import load_all
from spendlens.pseudonyms import mapping, pseudonymise
from spendlens.results import build

ROOT = Path(__file__).resolve().parent.parent


@pytest.fixture(scope="module")
def demo_inputs(tmp_path_factory):
    from demo.generate import generate
    exports = generate(tmp_path_factory.mktemp("demo"))
    settings = load_settings(ROOT / "demo" / "config" / "settings.yaml")
    rows, staff = load_all(settings, exports)
    return settings, rows, staff


def pdf_text(path: Path) -> str:
    return path.read_bytes().decode("latin-1")


@pytest.fixture
def plain_pdf(monkeypatch):
    monkeypatch.setattr(rl_config, "pageCompression", 0)  # so the test can read the text


# ---------- pseudonyms ----------

def test_pseudonyms_are_stable_and_not_alphabetical():
    ids = ["amy@x", "bob@x", "cat@x", "dan@x"]
    m1, m2 = mapping(ids), mapping(list(reversed(ids)))
    assert m1 == m2
    assert sorted(m1.values()) == ["Staff 001", "Staff 002", "Staff 003", "Staff 004"]
    assert [m1[i] for i in ids] != sorted(m1.values())  # numbering does not follow the alphabet


def test_pseudonymise_hides_names_keeps_services_and_results(demo_inputs):
    settings, rows, staff = demo_inputs
    hidden = pseudonymise(rows, staff)
    named = hidden[~hidden["is_service"]]
    assert named["person"].str.match(r"Staff \d{3}$").all()
    assert not set(staff["person"]) & set(hidden["person"])
    assert "Customer service chatbot" in set(hidden["person"])
    a, b = build(rows, settings), build(hidden, settings)
    assert a.recoverable_monthly_usd == pytest.approx(b.recoverable_monthly_usd)
    assert a.concentration.top_share == pytest.approx(b.concentration.top_share)
    assert [(v.tool, v.call) for v in a.verdicts] == [(v.tool, v.call) for v in b.verdicts]
    assert len(a.spikes) == len(b.spikes)


def staff_strings(staff):
    return list(staff["person"]) + list(staff["person_id"])


def test_dashboard_and_pdf_show_no_names_by_default(demo_inputs, tmp_path, plain_pdf):
    settings, rows, staff = demo_inputs
    r = build(rows, settings)   # no pseudonyms: privacy comes from showing teams only
    html = dashboard.render(r, tmp_path / "d.html", False).read_text()
    pdf = pdf_text(board_pdf.render(r, tmp_path / "b.pdf", False))
    for x in staff_strings(staff):
        assert x not in html and x not in pdf
    # personal API key names could identify someone too
    for key in ("Finance forecasting script", "Product description writer", "Roster planner"):
        assert key not in html and key not in pdf
    assert "licence_actions.csv" in html and "licence_actions.csv" in pdf


def test_licence_actions_name_people_and_match_the_headline(demo_inputs, tmp_path):
    settings, rows, staff = demo_inputs
    r = build(rows, settings)
    path = licence_actions.render(r, tmp_path / "la.csv")
    text = path.read_text()
    assert text.startswith("# Fictional demo company: synthetic data.")
    df = pd.read_csv(path, comment="#")
    assert set(df["person"]) <= set(staff["person"]) and df["email"].str.contains("@").all()
    removed = df[df["action"].isin(["Cancel seat", "Take back seat"])]
    assert removed["seat_cost_nzd_month"].sum() == pytest.approx(r.recoverable_monthly_usd * r.fx, abs=0.5)
    assert not removed.duplicated(["person", "tool"]).any()
    checks = df[df["action"] == "Check value of usage"]
    assert set(r.concentration.top["person_id"]) <= set(checks["email"])
    assert checks["seat_cost_nzd_month"].isna().all()        # no seat cost counted twice
    assert (df[df["tool"] == "Microsoft 365 Copilot"]["action"] == "Take back seat").sum() == 50


def test_licence_actions_with_pseudonyms_hide_names_and_emails(demo_inputs, tmp_path):
    settings, rows, staff = demo_inputs
    r = build(pseudonymise(rows, staff), settings)
    text = licence_actions.render(r, tmp_path / "la.csv").read_text()
    for x in staff_strings(staff):
        assert x not in text
    df = pd.read_csv(tmp_path / "la.csv", comment="#")
    assert df["person"].str.match(r"Staff \d{3}$").all() and df["email"].isna().all()


# ---------- labels on every output ----------

def test_demo_mark_and_rate_label_on_dashboard_and_pdf(demo_inputs, tmp_path, plain_pdf):
    settings, rows, _ = demo_inputs
    r = build(rows, settings)
    html = dashboard.render(r, tmp_path / "d.html", False).read_text()
    pdf_path = board_pdf.render(r, tmp_path / "b.pdf", False)
    pdf = pdf_text(pdf_path)
    assert html.count(dashboard.DEMO_MARK) >= 2  # banner at the top and in the footer
    assert dashboard.DEMO_MARK in pdf
    assert "illustrative, set in config" in html and "illustrative, set in config" in pdf
    assert len(re.findall(rb"/Type /Page\b", pdf_path.read_bytes())) == 1  # one page


def test_rate_label_cites_a_source_when_given(demo_inputs):
    settings = load_settings(ROOT / "demo" / "config" / "settings.yaml")
    settings.rate_source, settings.rate_source_date = "Reserve Bank of New Zealand", "28 November 2026"
    assert "Source: Reserve Bank of New Zealand, 28 November 2026" in settings.rate_label
    assert "illustrative" not in settings.rate_label


def test_real_run_has_no_demo_mark(demo_inputs, tmp_path):
    settings, rows, _ = demo_inputs
    settings = load_settings(ROOT / "demo" / "config" / "settings.yaml")
    settings.is_demo = False
    html = dashboard.render(build(rows, settings), tmp_path / "d.html", False).read_text()
    assert dashboard.DEMO_MARK not in html


def test_dashboard_is_self_contained(demo_inputs, tmp_path):
    settings, rows, _ = demo_inputs
    html = dashboard.render(build(rows, settings), tmp_path / "d.html", False).read_text()
    no_links = re.sub(r"<a\s[^>]*>", "", html)  # clickable links are fine; nothing may load from the web
    assert not re.search(r"(src|href)\s*=\s*[\"']?(https?:)?//", no_links)
    assert "@import" not in html and "fetch(" not in html


def test_series_footer_on_demo_dashboard_and_pdf(demo_inputs, tmp_path, plain_pdf):
    settings, rows, _ = demo_inputs
    r = build(rows, settings)
    html = dashboard.render(r, tmp_path / "d.html", False).read_text()
    foot = html[html.index("<footer>"):html.index("</footer>")]
    text = re.sub(r"<[^>]+>", "", foot)
    assert dashboard.SERIES_TEXT in text
    for url in ("https://github.com/dhireshh/ai-spend-lens", "https://github.com/dhireshh"):
        assert re.search(rf'<a href="{re.escape(url)}" target="_blank" rel="noopener">', foot)
    assert dashboard.DEMO_MARK in foot
    assert "github.com/dhireshh/ai-spend-lens" in pdf_text(board_pdf.render(r, tmp_path / "b.pdf", False))


def test_concentration_chart_is_labelled_by_rank_only(demo_inputs, tmp_path):
    settings, rows, _ = demo_inputs
    r = build(rows, settings)
    html = dashboard.render(r, tmp_path / "d.html", False).read_text()
    start = html.index("2. A few people drive most token spend")
    chart = html[html.index("<svg", start):html.index("</svg>", start)]
    labels = re.findall(r'text-anchor="end">([^<]+)</text>', chart)
    assert labels[:5] == ["1", "2", "3", "4", "5"] and labels[5].startswith("Everyone else (")
    assert not any(t in chart for t in r.rows["team"].unique())
    assert "3 in Website and app, 1 in Finance and HR, 1 in Marketing" in html


# ---------- scope ----------

def test_scope_comes_from_config_and_the_staff_list(demo_inputs):
    settings, rows, staff = demo_inputs
    r = build(rows, settings)
    sc = r.scope
    assert sc.sentence == "Ashby Garden Supplies is an online garden supplies business with 200 staff."
    assert sc.headcount == 200 == len(staff)
    assert dict((t, n) for t, n, _ in sc.teams) == staff["team"].value_counts().to_dict()
    assert sc.covered_people == 120 and sc.covered_share == pytest.approx(0.6)
    assert sc.not_covered == ["Personal ChatGPT accounts", "AI features inside Canva", "AI features inside Xero"]
    assert sc.not_covered_text == "personal ChatGPT accounts, AI features inside Canva and AI features inside Xero"
    tools = sc.tools.set_index("tool")
    assert len(tools) == 8
    assert tools.loc["Microsoft 365 Copilot", "seats"] == 120
    assert pd.isna(tools.loc["OpenAI API", "seats"])
    assert tools.loc["OpenAI API", "active_users"] == "2 people and 1 shared service"
    assert tools.loc["Cursor", "source"] == "CSV export (cursor_usage.csv)"
    assert tools["cost_usd"].sum() == pytest.approx(r.rows.loc[r.rows["month"] == r.month, "total_cost_usd"].sum())


def test_scope_config_overrides_headcount_teams_and_source(demo_inputs):
    settings, rows, _ = demo_inputs
    settings = load_settings(ROOT / "demo" / "config" / "settings.yaml")
    settings.staff_teams = {"Customer service": 70}
    settings.scope = {"description": "a test business.", "headcount": 250, "teams": {"A": 200, "B": 50},
                      "tools": {"Cursor": {"source": "Cursor admin export"}}, "not_covered": []}
    sc = build(rows, settings).scope
    assert sc.sentence == "Ashby Garden Supplies is a test business with 250 staff."
    assert [t for t, _, _ in sc.teams] == ["A", "B"]
    assert sc.tools.set_index("tool").loc["Cursor", "source"] == "Cursor admin export"
    assert sc.not_covered_text == "nothing listed"


def test_scope_on_dashboard_after_headline_and_on_pdf(demo_inputs, tmp_path, plain_pdf):
    settings, rows, _ = demo_inputs
    r = build(rows, settings)
    html = dashboard.render(r, tmp_path / "d.html", False).read_text()
    head, scope, calls = (html.index("Usage spend that needs a value check"), html.index("<h2>Scope</h2>"),
                          html.index("<h2>Keep, fix or stop</h2>"))
    assert head < scope < calls
    assert "The totals on this\npage do not include these." in html and "Tools in scope (8)" in html
    assert "AI features inside Xero" in html
    pdf_path = board_pdf.render(r, tmp_path / "b.pdf", False)
    pdf = pdf_text(pdf_path)
    assert "8 tools in scope, covering 60% of staff" in pdf
    assert "The totals do not include these." in pdf and "AI features inside Canva" in pdf
    assert len(re.findall(rb"/Type /Page\b", pdf_path.read_bytes())) == 1
