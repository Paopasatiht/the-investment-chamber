"""Exercise the real MAF group chat with deterministic offline providers."""

import asyncio
import json
from types import SimpleNamespace

import pytest

from investment_chamber.agents import ROLES, committee
from investment_chamber.schemas import contracts as c

pytest.importorskip("agent_framework_orchestrations")
from investment_chamber.workflows.group import Meeting


class LocalDouble:
    def __init__(self, stance):
        self.stance = stance
        self.calls = []

    async def run(self, text, options):
        payload = json.loads(text.split("\nPrevious validation")[0])
        self.calls.append(payload)
        schema = options["response_format"]["json_schema"]["name"]
        if schema == "equity_review":
            result = {k: payload["facts"][k] for k in c.EQUITY_KEYS}
            result.update(
                quarter="Q2",
                eps_vs_estimate="above",
                revenue_yoy="up",
                evidence=list(c.EQUITY_KEYS),
                follow_up="cash_flow",
            )
            if "bull_driver" in options["response_format"]["json_schema"]["schema"]["properties"]:
                result.update(
                    bull_driver="demand",
                    bear_driver="cash_conversion",
                    margin_case="resilient",
                    challenge="customer_mix",
                )
        else:
            result = {
                "Opening": {"order": "quant-equity-macro", "focus": "quality"},
                "Delegate": {"macro": "demand", "quant": "growth", "equity": "cash"},
                "Sector": {"driver": "data_center", "evidence": committee.GROWTH},
                "Compute": {
                    "priority": "eps",
                    **{k: v for k, v in committee.calculations().items() if k != "eps_beat_usd"},
                },
                "Proposal": {"position": "demand_support", "review": "reserve"},
                "IndependentReview": {
                    "stance": self.stance,
                    "concern": "reserve",
                    "evidence": committee.EX,
                },
                "Recheck": {**committee.calculations(True), "interpretation": "still_above"},
                "Vote": {
                    "verdict": "insufficient_evidence",
                    "unresolved": "cash",
                    "basis": "limited_evidence",
                },
            }[schema]
        if schema != "equity_review":
            result["point"] = "เราควรตรวจหลักฐานเพิ่มเติมหรือไม่?"
        return SimpleNamespace(text=json.dumps(result))


@pytest.mark.parametrize("stance,count", [("agree", 8), ("challenge", 10), ("need_data", 10)])
def test_chat(stance, count, tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    agents = {role: LocalDouble(stance) for role in ROLES}
    session = Meeting("offline", lambda *_: None)
    log = asyncio.run(session.run(agents))
    assert len(log) == count and log[-1]["output_type"] == "ChairOut"
    assert [e["role"] for e in log[2:5]] == ["quant", "equity", "macro"]
    assert all(agent.calls for agent in agents.values())
    assert agents["risk"].calls[0]["conversation"][-1]["output"] == log[5]["output"]
    assert len(agents["chair"].calls[-1]["conversation"]) == count - 1
    if count == 10:
        assert agents["equity"].calls[-1]["discussion"][-1]["output"] == log[7]["output"]
    for e in log:
        request = getattr(c, e["input_type"]).model_validate(e["input"])
        c.OUTPUT_BY_TASK[e["role"], type(request)].model_validate(e["output"])
    folder = session.save()
    assert (folder / "forecast.db").exists() == (count == 10)


def test_invalid_numbers_never_reach_next_speaker():
    class WrongQuant(LocalDouble):
        async def run(self, text, options):
            response = await super().run(text, options)
            obj = json.loads(response.text)
            obj["eps_surprise_pct"] = -3.96
            return SimpleNamespace(text=json.dumps(obj))

    agents = {role: LocalDouble("agree") for role in ROLES}
    agents["quant"] = WrongQuant("agree")
    meeting = Meeting("offline", lambda *_: None)
    with pytest.raises(Exception, match="quant failed|failed|exception"):
        asyncio.run(meeting.run(agents))
    assert len(agents["quant"].calls) == 3
    assert len(meeting.log) == 2 and not agents["equity"].calls


def test_question_checks():
    from investment_chamber.schemas.meeting import Opening

    for point in ["EPS โต 50% จริงไหม?", "ข้อมูลยังไม่จบ", "รายได้เป็นอย่างไร中?"]:
        with pytest.raises(ValueError):
            Opening(point=point, focus="quality", order="quant-equity-macro")


def test_live_button_and_rerun(monkeypatch, tmp_path):
    from pathlib import Path

    from streamlit.testing.v1 import AppTest

    from investment_chamber.workflows import group

    monkeypatch.chdir(tmp_path)
    calls = []

    async def discuss(update):
        calls.append(True)
        meeting = Meeting("offline", update)
        await meeting.run({role: LocalDouble("challenge") for role in ROLES})
        return meeting.log, meeting.save()

    monkeypatch.setattr(group, "run", discuss)
    app = AppTest.from_file(
        str(Path(__file__).resolve().parents[1] / "app.py"), default_timeout=15
    ).run()
    assert not calls
    app.button[0].click().run()
    assert not app.error and not app.exception
    assert len(app.session_state["group_result"][0]) == 10
    app.button[1].click().run()
    assert len(app.expander) == 10 and len(calls) == 1
    app.toggle[0].set_value(True).run()
    app.button[-1].click().run()
    assert app.metric[-1].value == "73.6%" and len(calls) == 1
