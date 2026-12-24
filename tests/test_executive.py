import asyncio
import json
from copy import deepcopy

import pytest

from investment_chamber.workflows import executive as e
from investment_chamber.workflows import periods as p
from investment_chamber.workflows import rolling as r


def example():
    src = r.source("NVDA-FY2026-Q2")
    b = p.Brief(key=src["key"], topics=["forecast"], question="คาดรายได้")
    turns = [
        {"role": role, "output": {"evidence": "revenue"}, "point": "ตรวจอะไร"} for role in p.ORDER
    ]
    turns[-2]["output"]["scenario"] = "middle"
    turns[-1]["output"]["decision"] = "accept"
    return {
        "source": src,
        "brief": b.model_dump(),
        "turns": turns,
        "review": {"actual": "FORBIDDEN"},
    }


def note():
    return {
        "reason_th": "ใช้รายได้ปัจจุบันเป็นฐาน",
        "support": "revenue",
        "risk": "growth",
        "risk_th": "การเติบโตอาจชะลอ",
        "watch": "revenue",
        "watch_th": "เทียบรายได้จริงกับฐานเดิม",
    }


def test_summary_guardrails():
    m = example()
    m["source"]["estimates"] = {"proxy": {"value": "FORBIDDEN"}}
    inputs = e.packet(m["brief"], m["source"], m["turns"])
    assert "FORBIDDEN" not in json.dumps(inputs)
    assert inputs["outcome"] == "middle"
    for key, value in [
        ("support", "proxy"),
        ("watch", "future"),
        ("reason_th", "คาดว่า 999"),
        ("decision", "defer"),
    ]:
        with pytest.raises(ValueError):
            e.validate({**note(), key: value}, inputs)
    m["turns"][-1]["output"]["decision"] = "defer"
    assert e.packet(m["brief"], m["source"], m["turns"])["outcome"] == "defer"


def test_retro_once(tmp_path, monkeypatch):
    m = example()
    original = deepcopy(m)
    monkeypatch.setattr(e, "ARCHIVE", tmp_path)
    calls = []

    async def draft(client, inputs):
        calls.append(inputs)
        return note()

    monkeypatch.setattr(e, "draft", draft)
    for _ in range(2):
        assert asyncio.run(e.retrospect(None, m)).model_dump() == note()
    assert len(calls) == 1 and original == m


def test_locked_summary(tmp_path, monkeypatch):
    monkeypatch.setattr(r, "DB", tmp_path / "test.db")
    m = example()
    m["turns"][-1]["executive_summary"] = note()
    mid = r.save(p.Brief.model_validate(m["brief"]), m["source"], m["turns"])
    row = r.records()[mid]
    assert row["turns"][-1]["executive_summary"] == note()
    assert row["forecast"] == m["source"]["levels"][1]
