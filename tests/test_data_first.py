from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

from investment_chamber.room import data_first
from investment_chamber.tools import filings
from investment_chamber.workflows import periods
from investment_chamber.workflows import quarter_shelf as shelf


def company():
    rows = [
        {
            "fy": y,
            "fp": "Q1",
            "form": "10-Q",
            "start": f"{y}-01-01",
            "end": f"{y}-03-31",
            "filed": f"{y}-05-02",
            "accn": f"0001045810-{y % 100:02}-000001",
            "val": v,
        }
        for y, v in [(2023, 100000000), (2024, 125000000)]
    ]
    return {
        "entityName": "NVIDIA",
        "cik": 1045810,
        "facts": {"us-gaap": {"Revenues": {"units": {"USD": rows}}}},
    }


def test_period_cutoff_and_identity(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    rows = shelf.extract("NVDA", company(), 1045810)
    assert list(rows) == ["NVDA-FY2024-Q1", "NVDA-FY2023-Q1"]
    assert rows["NVDA-FY2024-Q1"]["facts"]["growth"]["value"] == 25
    assert "growth" not in rows["NVDA-FY2023-Q1"]["facts"]
    snapshot = "2024-05-02T23:59:59-04:00"
    shelf.store(rows)
    assert (
        list(shelf.cached("NVDA", snapshot))
        == list(shelf.extract("NVDA", company(), 1045810, snapshot))
        == ["NVDA-FY2023-Q1"]
    )
    with pytest.raises(ValueError, match="CIK"):
        shelf.extract("AAPL", company(), 320193)


def test_fetch_once_then_ask(tmp_path, monkeypatch, chair_agenda):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("TIC_SEC_EMAIL", "student@example.com")
    calls = []

    def get(cik, contact):
        calls.append(cik)
        return company()

    monkeypatch.setattr(filings, "company_facts", get)
    monkeypatch.setattr(
        periods, "run", lambda *a, **kw: pytest.fail("Agent started without confirmation")
    )
    app = AppTest.from_file(
        str(Path(__file__).resolve().parents[1] / "app.py"), default_timeout=15
    ).run()
    assert not calls
    next(x for x in app.button if x.label == "ดึงงบ").click().run()
    assert not app.exception and app.button(key="pick_NVDA-FY2024-Q2").disabled
    assert app.text_input(key="period_query").value == ""
    next(x for x in app.button if x.label == "รายได้และแนวโน้ม").click().run()
    assert not any("ยืนยันงวด" in b.label for b in app.button)
    app.button(key="check_brief").click().run()
    assert any("ตรวจโจทย์ผ่านแล้ว" in x.proto.body for x in app.get("html"))
    assert app.button(key="start_reviewed")
    assert not app.exception and app.session_state["fetched"][1]["key"] == "NVDA-FY2024-Q1"
    assert any("Q2 FY2024" in x.proto.body for x in app.get("html"))
    app.text_input(key="period_query").set_value("รายได้โตแค่ไหน").run()
    assert not any("ยืนยันงวด" in b.label for b in app.button)
    app.button(key="check_brief").click().run()
    assert app.button(key="start_reviewed")
    next(x for x in app.selectbox if x.label == "ปีบัญชี").select(2023).run()
    assert not app.exception and app.session_state["shelf_pick"] == "NVDA-FY2023-Q1"
    assert not app.text_input(key="period_query").value and "fetched" not in app.session_state
    assert calls == [1045810] and not Path("runs/rolling.db").exists()


def test_forecast_uses_selected_quarter():
    key = "NVDA-FY2027-Q3"
    assert periods.resolve(data_first.scope("คาดรายได้", key), online=True).key == key
    question = "NVDA Q2 FY2026 รายได้"
    assert data_first.scope(question, key) == question
