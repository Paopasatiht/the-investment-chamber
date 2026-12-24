import asyncio
from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

from investment_chamber.room import conversation, workspace
from investment_chamber.workflows import executive, rolling
from investment_chamber.workflows import period_debate as d
from investment_chamber.workflows import periods as p


@pytest.mark.parametrize("cap", [False, True])
def test_chair_routes_rebuttal_and_vote(monkeypatch, tmp_path, cap):
    pytest.importorskip("agent_framework_orchestrations")
    monkeypatch.chdir(tmp_path)
    b = p.resolve("NVDA Q2 FY2026 คาดรายได้ไตรมาสถัดไป")
    src = rolling.source(b.key)
    updates = []

    async def ask(agent, schema, payload, attempts):
        attempts.append({})
        if schema is d.Opening:
            return schema(
                order="equity-quant-macro", status="ready", answer_th="ประเมินรายได้งวดถัดไป"
            )
        if schema is d.Assignment:
            return schema(macro="วิเคราะห์ธุรกิจ", quant="พิจารณาการเติบโต", equity="พิจารณากำไร")
        if issubclass(schema, d.Route):
            n = payload["completed_rounds"]
            assert payload["previous"][-1]["role"] == "risk"
            assert ("close" in payload["options"]) == (n >= (3 if cap else 1))
            target = (
                ["quant", "equity", "manager", "close"][n]
                if cap
                else ["macro", "manager", "close"][n]
            )
            return schema(
                next_speaker=target,
                coverage="incomplete" if cap or n < 2 else "complete",
                answer_th="ตรวจความเสี่ยงจากสมมติฐาน",
            )
        out = {"evidence": payload["allowed"][0], "answer_th": "ตรวจสอบสมมติฐานรายได้ตามหลักฐาน"}
        if schema.__name__ == "GrowthComparison":
            out["answer_th"] = "รายได้เพิ่มขึ้นจากงวดเดียวกันของปีก่อน"
        if payload["phase"] == "Recall":
            assert "net_income_gaap" in payload["facts"] and "growth" in payload["facts"]
            assert "next_quarter_revenue_guide_mid" not in payload["facts"]
            assert payload["chair_request"] == "ตรวจความเสี่ยงจากสมมติฐาน"
        if payload["phase"] == "Review":
            assert payload["previous"][-1]["role"] == "manager"
        if issubclass(schema, p.Proposal):
            out["scenario"] = "upper" if payload["phase"] == "Proposal" else "middle"
        if issubclass(schema, p.Vote):
            assert payload["latest_proposal"] == "middle"
            out["decision"] = "defer" if cap else "accept"
        return schema(**out)

    monkeypatch.setattr(p, "ask", ask)
    options = {} if cap else {"min_rounds": 1}
    session = p.Session(b, "offline", lambda role, log: updates.append(role), src, **options)
    log = asyncio.run(session.run(dict.fromkeys(p.ORDER)))
    assert [t["role"] for t in log[:7]] == [
        "chair",
        "manager",
        "equity",
        "quant",
        "macro",
        "manager",
        "risk",
    ]
    assert d.rounds(log) == (3 if cap else 2)
    assert len(log) <= d.MAX_TURNS
    assert log[-2]["output"]["next_speaker"] == ("defer" if cap else "close")
    assert log[-1]["output_type"] == "Close"
    assert [r for r in updates if r] == [t["role"] for t in log]
    mid = rolling.save(b, src, log)
    row = rolling.records()[mid]
    assert row["forecast"] == (None if cap else src["levels"][1])
    assert executive.packet(row["brief"], src, log)["outcome"] == ("defer" if cap else "middle")
    html = conversation.thread(row["brief"], src, log, finished=True, pred=row["forecast"])
    assert "เสนอ Bull" in html and "เสนอ Base" in html and "ชี้แจงเพิ่มเติม" in html
    assert "รับรอง Base" in html if not cap else "ยังไม่รับรอง" in html
    with pytest.raises(ValueError):
        rolling.save(b, src, log[:-1])
    with pytest.raises(ValueError):
        d.validate(log[:6] + log[7:])
    with pytest.raises(ValueError):
        d.validate(log[:7] + log[-2:])


def test_recalled_speaker_is_yellow(monkeypatch):
    ui = []
    monkeypatch.setattr(workspace.st, "html", ui.append)
    workspace.monitor([{"role": "risk", "point": "ตรวจความเสี่ยง"}], "risk")
    assert "busy tic-risk" in ui[-1] and "done tic-risk" not in ui[-1]


def test_cash_direction():
    facts = {"net_income_gaap": {"value": 25}, "free_cash_flow": {"value": 10}}
    d.check_claim("กระแสเงินสดอิสระต่ำกว่ากำไรสุทธิ", facts)
    with pytest.raises(ValueError):
        d.check_claim("กระแสเงินสดอิสระสูงกว่ากำไรสุทธิ", facts)


def test_unclear_stops_before_delegation(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.delenv("TIC_SEC_EMAIL", raising=False)

    async def clarify(b):
        raise d.Clarification("ต้องการเปรียบเทียบกับช่วงใด")

    monkeypatch.setattr(p, "intake", clarify)
    monkeypatch.setattr(p, "run", lambda *a, **kw: pytest.fail("Must wait for clarification"))
    app = AppTest.from_file(
        str(Path(__file__).resolve().parents[1] / "app.py"), default_timeout=12
    ).run()
    app.button(key="period_example_2").click().run()
    app.button(key="check_brief").click().run()
    assert not app.exception and any("ขอข้อมูลเพิ่ม" in x.value for x in app.warning)
    assert not any(x.key == "start_reviewed" for x in app.button)
    assert not rolling.DB.exists()
