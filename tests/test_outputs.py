import re
from pathlib import Path

import pandas as pd
import pytest
from reportlab import rl_config

from spendlens import board_pdf, dashboard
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


def test_no_staff_name_reaches_either_output(demo_inputs, tmp_path, plain_pdf):
    settings, rows, staff = demo_inputs
    r = build(pseudonymise(rows, staff), settings)
    html = dashboard.render(r, tmp_path / "d.html", True).read_text()
    pdf = pdf_text(board_pdf.render(r, tmp_path / "b.pdf", True))
    for name, email in zip(staff["person"], staff["person_id"]):
        assert name not in html and email not in html and name not in pdf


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
    assert not re.search(r"(src|href)\s*=\s*[\"']?(https?:)?//", html)
    assert "@import" not in html and "fetch(" not in html
