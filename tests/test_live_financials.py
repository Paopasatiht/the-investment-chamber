"""Opt in explicitly. No mocks, no cache accepted, no production DB writes."""

import asyncio
import json
import os
from pathlib import Path

import pytest

from investment_chamber.runtime import provider_scope
from investment_chamber.tools import filings
from investment_chamber.workflows import periods, rolling

# Independent quarterly revenue checks in USD millions from official IR releases.
# These amounts are assertions only and must never become a provider or prompt.
CASES = [
    ("NVDA-FY2026-Q1", 44062, 46743),
    ("AAPL-FY2024-Q4", 94930, 124300),
    ("MSFT-FY2025-Q1", 65585, 69632),
    ("AMD-FY2024-Q3", 6819, 7658),
    ("IBM-FY2025-Q1", 14541, 16977),
]


@pytest.mark.skipif(os.getenv("TIC_LIVE_SEC") != "1", reason="requires live SEC")
@pytest.mark.parametrize(("period", "first", "second"), CASES)
def test_live_financials(period, first, second, tmp_path, monkeypatch):
    monkeypatch.setattr(rolling, "DB", tmp_path / "audit.db")
    monkeypatch.setattr(filings, "CACHE", tmp_path / "cache")
    assert filings.email(), "Set TIC_SEC_EMAIL in .env"
    live_model = os.getenv("TIC_LIVE_QWEN") == "1"

    def retrieve(key, expected):
        data = rolling.source(key, online=True)
        assert data["provider"] == "SEC", data.get("fallback")
        assert data["facts"]["revenue"]["value"] == expected
        expected_metrics = json.loads(Path(__file__).with_name("sec_reference.json").read_text())[
            key
        ]
        for metric, reference in expected_metrics.items():
            if metric == "proxy":
                assert "operating_income" not in data["facts"]
                fact = data["estimates"]["operating_income"]
            else:
                fact = data["facts"][metric]
            assert fact["value"] == reference, (key, metric)
            assert fact["inputs"] and fact["accession"] and fact["filed"]
        for fact in data["facts"].values():
            assert fact["inputs"] and fact["accession"] and fact["filed"]
            assert fact["ref"].startswith("https://www.sec.gov/Archives/")
        print(key, data["facts"]["revenue"]["value"], data["ref"], list(data["facts"]))
        return data

    def meet(src):
        b = periods.Brief(key=src["key"], topics=["forecast"], question="คาดรายได้ไตรมาสถัดไป")
        lesson = rolling.memory(src)
        with provider_scope("local"):
            log = asyncio.run(periods.run(b, source=src, lesson=lesson))
        assert all(t["model"] == "Qwen4-35B-A3B-MLX-3bit" for t in log)
        mid = rolling.save(b, src, log, lesson)
        meeting = rolling.records()[mid]
        assert meeting["forecast"] is not None, "Committee deferred, no locked forecast"
        return mid

    start = retrieve(period, first)
    if live_model:
        mid = meet(start)
    actual = retrieve(periods.next_key(period), second)
    if live_model:
        result = rolling.check(mid, actual)
        assert set(result["lessons"]) == set(periods.ORDER)
        following = meet(actual)
        saved = rolling.records()[following]
        assert saved["lesson"]["meeting"] == mid
        assert saved["target"] == periods.next_key(actual["key"])


@pytest.mark.skipif(os.getenv("TIC_LIVE_MCP") != "1", reason="requires live SEC MCP")
def test_live_mcp():
    assert filings.mcp_lookup("AAPL", filings.email(), "10-Q")
