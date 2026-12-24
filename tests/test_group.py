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
        if schema == "Audit":
            return SimpleNamespace(text=json.dumps({"missing": [], "unsupported": ""}))
        if schema == "Answer":
            return SimpleNamespace(text=json.dumps(payload["calculator"]))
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
    session = Meeting("offline", lambda *_: None, question="กำไรจะเกิดซ้ำหรือไม่?")
    log = asyncio.run(session.run(agents))
    assert len(log) == count and log[-1]["output_type"] == "ChairOut"
    assert [e["role"] for e in log[2:5]] == ["quant", "equity", "macro"]
    assert all(agent.calls for agent in agents.values())
    assert agents["risk"].calls[0]["conversation"][-1]["output"] == log[5]["output"]
    assert len(agents["chair"].calls[-2]["conversation"]) == count - 1
    if count == 10:
        forecast = agents["equity"].calls[-1]
        assert "discussion" not in forecast and "question" not in forecast
        assert "gross_margin_non_gaap_ex_H20_pct" in forecast["facts"]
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

    from investment_chamber.agents import intake
    from investment_chamber.workflows import group

    monkeypatch.chdir(tmp_path)
    calls = []

    async def assess(dialogue):
        if len(dialogue) == 1:
            return intake.Review(status="clarify", text="อยากตรวจเรื่องไหนครับ?")
        return intake.Review(status="ready", text=dialogue[-1]["user"])

    monkeypatch.setattr(intake, "assess", assess)

    async def discuss(review, *, approved, update):
        question = review.confirm(approved=approved)
        calls.append(question)
        meeting = Meeting("offline", update, question=question)
        agents = {role: LocalDouble("challenge") for role in ROLES}
        await meeting.run(agents)
        assert all(
            payload["question"] == question
            for role, agent in agents.items()
            for payload in (agent.calls[:-1] if role == "equity" else agent.calls)
        )
        return meeting.log, meeting.save()

    monkeypatch.setattr(group, "run", discuss)
    app = AppTest.from_file(
        str(Path(__file__).resolve().parent / "q2_fixture.py"), default_timeout=15
    ).run()
    app.session_state["group_mode"] = True
    app.run()
    assert not calls and len(app.button) == 4
    app.button(key="suggest_0").click().run()
    assert not calls and not app.session_state["dialogue"] and not app.exception
    app.chat_input[0].set_value("ดู NVIDIA").run()
    assert not calls and not any("ยืนยัน" in b.label for b in app.button)
    app.chat_input[0].set_value("EPS สูงกว่าคาดไหม?").run()
    assert not calls and any("ยืนยัน" in b.label for b in app.button)
    revised = "ถ้าตัด H20 ออก EPS สูงกว่าคาดไหม?"
    app.chat_input[0].set_value(revised).run()
    assert not calls
    next(b for b in app.button if "ยืนยัน" in b.label).click().run()
    assert calls == [revised]
    assert not app.error and not app.exception
    assert len(app.session_state["group_result"][0]) == 12
    next(b for b in app.button if b.label == "เปิดบันทึกการประชุม").click().run()
    assert len(app.expander) == 12 and len(calls) == 1
    app.toggle[0].set_value(True).run()
    next(b for b in app.button if b.label == "เทียบคำคาดที่ล็อกไว้กับงบ Q3").click().run()
    assert app.metric[-1].value == "73.6%" and len(calls) == 1


@pytest.mark.parametrize(
    "status,approved", [("clarify", True), ("outside", True), ("ready", False)]
)
def test_block_unconfirmed(status, approved):
    from investment_chamber.agents.intake import Review
    from investment_chamber.workflows import group

    with pytest.raises(ValueError, match="confirmed"):
        asyncio.run(group.run(Review(status=status, text="ถามเรื่องอะไรครับ?"), approved=approved))


@pytest.mark.parametrize(
    "index,owner,part",
    [(0, "quant", "2.97%"), (1, "quant", "3.96%"), (2, "macro", "56%"), (3, "equity", "58.15%")],
)
def test_suggestion_recall(index, owner, part):
    from investment_chamber.agents.closing import SUGGESTIONS

    agents = {role: LocalDouble("agree") for role in ROLES}
    session = Meeting("offline", lambda *_: None, question=SUGGESTIONS[index])
    log = asyncio.run(session.run(agents))
    assert [e["output_type"] for e in log[-3:]] == ["Recall", "Supplement", "ChairOut"]
    assert log[-2]["role"] == owner
    assert part in log[-1]["output"]["claim"]
    assert not log[-1]["audit"]["missing"]
    assert set(log[-1]["output"]["evidence"]) <= set(log[-1]["sources"])


def test_multiple_gaps():
    agents = {role: LocalDouble("agree") for role in ROLES}
    session = Meeting(
        "offline", lambda *_: None, question="EPS หลังตัด H20 และรายได้ Data Center เท่าไร?"
    )
    log = asyncio.run(session.run(agents))
    assert [e["role"] for e in log if e["output_type"] == "Supplement"] == ["quant", "macro"]
    assert "2.97%" in log[-1]["output"]["claim"] and "56%" in log[-1]["output"]["claim"]


def test_chair_detects_gap_without_keyword():
    class Reviewer(LocalDouble):
        async def run(self, text, options):
            if options["response_format"]["json_schema"]["name"] == "Audit":
                data = json.loads(text)
                return SimpleNamespace(
                    text=json.dumps(
                        {"missing": [] if data["already_answered"] else ["risk"], "unsupported": ""}
                    )
                )
            return await super().run(text, options)

    agents = {role: LocalDouble("agree") for role in ROLES}
    agents["chair"] = Reviewer("agree")
    session = Meeting("offline", lambda *_: None, question="บริษัทพึ่งพาธุรกิจเดียวมากแค่ไหน?")
    log = asyncio.run(session.run(agents))
    assert log[-2]["role"] == "risk" and log[-1]["audit"]["answered"] == ["risk"]


def test_block_wrong_supplement():
    class Invalid(LocalDouble):
        async def run(self, text, options):
            if options["response_format"]["json_schema"]["name"] == "Answer":
                return SimpleNamespace(text='{"metric":"h20","value":0,"comparison":0}')
            return await super().run(text, options)

    agents = {role: LocalDouble("agree") for role in ROLES}
    agents["quant"] = Invalid("agree")
    session = Meeting("offline", lambda *_: None, question="EPS หลังตัด H20?")
    with pytest.raises(Exception, match="verified specialist|failed|exception"):
        asyncio.run(session.run(agents))
    assert session.log[-1]["output_type"] == "Recall"
