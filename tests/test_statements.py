"""Synthetic documents, no network. Real MAF orchestration with scripted models."""

import asyncio
import json
import sqlite3
from copy import deepcopy
from pathlib import Path

import pytest

from investment_chamber.tools import filings as f
from investment_chamber.tools import statements as st
from investment_chamber.workflows import periods as p
from investment_chamber.workflows import rolling as r


def fixture():
    tags = {}
    for tag, values in {
        "Revenues": [10, 30, 35, 40],
        "OperatingIncomeLoss": [2, 5, 7, 9],
        "GrossProfit": [5, 12, 14, 18],
        "NetIncomeLoss": [1, 3, 4, 6],
        "NetCashProvidedByUsedInOperatingActivities": [3, 8, 10, 9],
        "PaymentsToAcquirePropertyPlantAndEquipment": [1, 3, 4, 7],
        "EarningsPerShareDiluted": [1, 2, 3, 4],
    }.items():
        eps = tag == "EarningsPerShareDiluted"
        rows = []
        for i, val in enumerate(values, 1):
            end = ["2023-12-31", "2024-03-31", "2024-06-30", "2024-09-30"][i - 1]
            rows.append(
                {
                    "fy": 2024,
                    "fp": f"Q{i}" if i < 4 else "FY",
                    "form": "10-Q" if i < 4 else "10-K",
                    "accn": f"0000000001-24-00000{i}",
                    "filed": f"2024-{i * 3 - 1:02d}-01",
                    "start": "2023-10-01",
                    "end": end,
                    "val": val if eps else val * 1000000,
                }
            )
        rows.extend(
            [
                dict(rows[1], filed="2025-01-01", val=999, accn="0000000001-25-000001"),
                dict(rows[1], form="10-Q/A", val=999),
            ]
        )
        tags[tag] = {"units": {"USD/shares" if eps else "USD": rows}}
    return {"entityName": "Example", "cik": 1, "facts": {"us-gaap": tags}}


def test_ytd_and_cutoff():
    key = "XYZ-FY2024-Q2"
    raw = fixture()
    with pytest.raises(ValueError):
        f.sec(key, raw, 1, as_of="2024-05-01T23:59:59-04:00")
    data = f.sec(key, raw, 1, as_of="2024-05-02T00:00:00-04:00")
    assert f.sec(key, raw, 1) == data
    facts = data["facts"]
    assert {k: v["value"] for k, v in facts.items()} == {
        "revenue": 20,
        "gross_profit": 7,
        "gross_margin_gaap_pct": 35,
        "operating_income": 3,
        "net_income_gaap": 2,
        "cash_from_operations": 5,
        "capex": 2,
        "free_cash_flow": 3,
    }
    assert all(v["start"] == "2024-01-01" and v["end"] == "2024-03-31" for v in facts.values())
    assert len(facts["free_cash_flow"]["inputs"]) == 4
    assert f.sec("XYZ-FY2024-Q3", raw, 1)["facts"]["revenue"]["value"] == 5
    assert f.sec("XYZ-FY2024-Q4", raw, 1)["facts"]["free_cash_flow"]["value"] == -4
    facts["capex"]["inputs"][0]["filed"] = "2026-01-01"
    with pytest.raises(ValueError):
        st.validate(data)
    with pytest.raises(ValueError):
        st.cutoff("2024-05-02T00:00:00")


def test_provider_resolution_and_cache(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    Path(".env").write_text("TIC_SEC_EMAIL=dev@example.org")
    monkeypatch.delenv("TIC_SEC_EMAIL", raising=False)
    monkeypatch.setattr(
        f,
        "directory",
        lambda contact: [{"title": "Example Brands Inc.", "ticker": "XYZ", "cik_str": 1}],
    )
    b = p.resolve("วิเคราะห์ Example Brands Q2 FY2024", online=True, contact=f.email())
    assert b.key == "XYZ-FY2024-Q2"
    assert p.comparison("เปรียบเทียบ Microsoft Q1 กับ Q2 FY2025") == [
        "MSFT-FY2025-Q1",
        "MSFT-FY2025-Q2",
    ]
    assert p.resolve("Apple Q4 FY2024 forecast AAPL Q1 FY2025", online=True).key == "AAPL-FY2024-Q4"
    monkeypatch.setattr(f, "company_facts", lambda cik, contact: fixture())
    assert f.fetch(b.key)["provider"] == "SEC"

    def blocked(*args):
        raise ValueError("HTTP 403")

    monkeypatch.setattr(f, "company_facts", blocked)
    assert f.fetch(b.key)["provider"] == "cache"
    with pytest.raises(ValueError, match="403"):
        f.fetch(b.key, as_of="2024-04-30T08:00:00Z")
    monkeypatch.setitem(
        f.IR,
        "XYZ",
        lambda key: f.package(
            key, "Example", "2024-04-30", "2024-03-31", "https://example.org", {"revenue": 20}, "IR"
        ),
    )
    assert f.fetch(b.key)["provider"] == "IR"


def test_group_review(tmp_path, monkeypatch):
    pytest.importorskip("agent_framework_orchestrations")
    monkeypatch.chdir(tmp_path)
    prompts = []

    async def scripted(agent, schema, payload, attempts):
        prompts.append(deepcopy(payload))
        attempts.append({})
        extras = (
            {"scenario": "middle"}
            if schema is p.Proposal
            else {"decision": "accept"}
            if schema is p.Vote
            else {}
        )
        return schema(question_th="ตรวจอะไรเพิ่ม", evidence=payload["allowed"][0], **extras)

    monkeypatch.setattr(p, "ask", scripted)

    def meet(key):
        b = p.Brief(key=key, topics=["forecast"], question="คาดรายได้")
        src = r.source(key)
        lesson = r.memory(src)
        session = p.Session(b, "scripted", lambda *_: None, src, lesson)
        log = asyncio.run(session.run(dict.fromkeys(p.ORDER)))
        return r.save(b, src, log, lesson)

    mid = meet("NVDA-FY2025-Q4")
    assert len(prompts) == 6 and "44062" not in json.dumps(prompts)
    result = r.check(mid, r.source("NVDA-FY2026-Q1"))
    assert set(result["lessons"]) == set(p.ORDER)
    second = meet("NVDA-FY2026-Q1")
    assert len(prompts) == 12
    assert all("role_lesson" in x for x in prompts[6:])
    row = r.records()[second]
    assert row["target"] == "NVDA-FY2026-Q2" and row["lesson"]["meeting"] == mid
    assert set(row["scenarios_usd_m"]) == {"Bear", "Base", "Bull"}
    with sqlite3.connect(r.DB) as conn, pytest.raises(sqlite3.IntegrityError):
        conn.execute("INSERT OR REPLACE INTO meetings VALUES(1,'x','y','{}','z')")


def test_ui_comparison_and_review(tmp_path, monkeypatch):
    from streamlit.testing.v1 import AppTest

    monkeypatch.chdir(tmp_path)
    monkeypatch.delenv("TIC_SEC_EMAIL", raising=False)
    app = AppTest.from_file(
        str(Path(__file__).resolve().parents[1] / "app.py"), default_timeout=15
    ).run()
    app.text_input(key="period_query").set_value("ตรวจสอบ Forecast รอบก่อนของ AMD").run()
    assert not app.exception and any("AMD" in box.value for box in app.info)
    app.text_input(key="period_query").set_value("เปรียบเทียบ Microsoft Q1 กับ Q2 FY2025").run()
    assert not app.exception and any("เปรียบเทียบ" in button.label for button in app.button)


def test_sec_transport_no_retry_or_contact_in_errors(monkeypatch):
    from requests import Response
    from requests.adapters import HTTPAdapter

    monkeypatch.setattr(f, "_blocked_until", 0)
    sent = []

    def deny(self, request, **kwargs):
        sent.append(request)
        assert kwargs["timeout"] == (8, 35)
        assert self.max_retries.total == 0
        response = Response()
        response.status_code = 403
        response.url = request.url
        response._content = b"denied"
        return response

    monkeypatch.setattr(HTTPAdapter, "send", deny)
    with pytest.raises(ValueError, match="HTTP 403") as exc:
        f.company_facts(1, "test@example.org")
    assert "@" not in str(exc.value)
    assert sent[0].url == "https://data.sec.gov/api/xbrl/companyfacts/CIK0000000001.json"
    assert sent[0].headers["User-Agent"].endswith(" test@example.org")
    with pytest.raises(ValueError, match="พักคำขอ"):
        f.company_facts(1, "test@example.org")
    assert len(sent) == 1
