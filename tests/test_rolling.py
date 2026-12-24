import json
import sqlite3
from types import SimpleNamespace

import pytest

from investment_chamber.tools import filings as f
from investment_chamber.workflows import periods as p
from investment_chamber.workflows import rolling as r


def report():
    def financial(fp, start, end, filed, val, seq):
        return {
            "fy": 2024,
            "fp": fp,
            "form": "10-K" if fp == "FY" else "10-Q",
            "start": start,
            "end": end,
            "filed": filed,
            "val": val,
            "accn": f"0000320193-24-{seq:06}",
        }

    rows = [
        financial("Q3", "2023-10-01", "2024-06-29", "2024-08-02", 296105000000, 1),
        financial("Q3", "2024-03-31", "2024-06-29", "2024-08-02", 85777000000, 1),
        financial("FY", "2023-10-01", "2024-09-28", "2024-11-01", 391035000000, 2),
        financial("FY", "2022-09-25", "2023-09-30", "2024-11-01", 383285000000, 2),
    ]
    return {
        "entityName": "Apple Inc.",
        "cik": 320193,
        "facts": {"us-gaap": {"Revenues": {"units": {"USD": rows}}}},
    }


def test_annual_is_not_quarter():
    assert f.sec("AAPL-FY2024-Q3", report(), 320193)["facts"]["revenue"]["value"] == 85777
    q4 = f.sec("AAPL-FY2024-Q4", report(), 320193)
    assert q4["facts"]["revenue"]["value"] == 94930
    assert len(q4["additional"]) == 1
    with pytest.raises(ValueError):
        f.sec("IBM-FY2024-Q4", report(), 51143)
    with pytest.raises(ValueError):
        f.sec("AAPL-FY2025-Q4", report(), 320193)
    changed = report()
    changed["facts"]["us-gaap"]["Revenues"]["units"]["USD"].pop(0)
    with pytest.raises(ValueError):
        f.sec("AAPL-FY2024-Q4", changed, 320193)


def test_sec_input(monkeypatch, tmp_path):
    import sec_edgar_api

    monkeypatch.chdir(tmp_path)
    monkeypatch.delenv("TIC_SEC_EMAIL", raising=False)
    called = []

    def load(self, cik):
        called.append(cik)
        return dict(report(), cik=51143, entityName="IBM")

    monkeypatch.setattr(sec_edgar_api.EdgarClient, "get_company_facts", load)
    data = f.fetch("IBM-FY2024-Q3", "analyst@example.com")
    assert called == ["0000051143"]
    assert "example.com" not in json.dumps(data)
    cached = f.fetch("IBM-FY2024-Q3")
    assert cached["provider"] == "cache"
    assert cached["facts"] == data["facts"]
    with pytest.raises(ValueError):
        f.fetch("IBM-FY2024-Q3", upload=json.dumps(report()))
    with pytest.raises(ValueError):
        f.company_facts(51143, "")


def test_reflection(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    b = p.resolve("Apple Q4 FY2024 คาดการณ์ไตรมาสถัดไป", online=True)
    assert b.key == "AAPL-FY2024-Q4"

    def snap(key, contact, upload):
        year = 2024 if key == b.key else 2025
        return f.package(
            key,
            "Apple",
            f"{year}-10-31",
            f"{year}-09-28",
            "https://www.apple.com",
            {"revenue": 94930 if year == 2024 else 124300},
            "Apple",
        )

    monkeypatch.setattr(f, "fetch", snap)
    src = r.source(b.key)
    log = [
        {"role": role, "output": {"scenario": "middle", "decision": "accept"}} for role in p.ORDER
    ]
    i = r.save(b, src, log)
    actual = r.source(p.next_key(b.key))
    assert r.memory(actual) is None
    with pytest.raises(ValueError):
        r.check(i, {**actual, "key": "NVDA-FY2025-Q1"})
    with pytest.raises(ValueError):
        r.check(i, src)
    assert r.check(i, actual)["difference"] == 29370
    assert r.memory(actual)["abs_error_pct"] == 23.628
    assert r.memory({**actual, "key": "IBM-FY2025-Q1"}) is None
    with pytest.raises(ValueError):
        r.check(i, actual)
    with sqlite3.connect(r.DB) as db, pytest.raises(sqlite3.IntegrityError):
        db.execute("UPDATE meetings SET body='{}'")


def test_mcp(monkeypatch):
    import subprocess
    import sys

    monkeypatch.setenv("TIC_MCP_PYTHON", sys.executable)
    monkeypatch.setattr(f, "_blocked_until", 0)
    monkeypatch.setattr(
        subprocess, "run", lambda *a, **kw: SimpleNamespace(stderr="403", stdout="{}")
    )
    with pytest.raises(ValueError, match="403"):
        f.mcp_lookup("AAPL", "analyst@example.com", "10-Q")
    monkeypatch.setattr(
        subprocess,
        "run",
        lambda *a, **kw: SimpleNamespace(
            stderr="", stdout='{"success":true,"companies":[{"name":"Apple"}]}'
        ),
    )
    with pytest.raises(ValueError, match="พักคำขอ"):
        f.mcp_lookup("Apple", "analyst@example.com")
    monkeypatch.setattr(f, "_blocked_until", 0)
    assert f.mcp_lookup("Apple", "analyst@example.com")[0]["name"] == "Apple"
