from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

from investment_chamber.room import conversation as ui
from investment_chamber.workflows import executive, rolling
from investment_chamber.workflows import periods as p


@pytest.mark.parametrize(
    "bad",
    [
        "รายได้ปีนี้เป็นอย่างไร",
        "รายได้โตไหมครับ",
        "จริงหรือไม่",
        "กำไรเท่าไร?",
        "จะทำอย่างไรดี",
        "กำไรโตสองหลัก",
        "กำไรโต 42%",
        "ขอรายละเอียดเพิ่มเติม？",
    ],
)
def test_reject_questions_and_unverified_figures(bad):
    with pytest.raises(ValueError):
        p.Finding(evidence="revenue", answer_th=bad)


def test_legacy_questions_are_not_answers():
    src = rolling.source("NVDA-FY2026-Q2")
    brief = {"topics": ["revenue", "forecast"], "question": "<b>โจทย์</b>"}
    turns = [
        {"role": role, "point": "ควรถามอะไร", "output": {"evidence": "revenue"}} for role in p.ORDER
    ]
    html = ui.thread(brief, src, turns, finished=True)
    assert "ควรถามอะไร" not in html and "วาระเดิม" in html
    assert "ยังไม่รับรอง" in html and "&lt;b&gt;" in html
    assert "question" in executive.packet(brief, src, turns)["discussion"][0]


def test_live_and_saved_replies(tmp_path, monkeypatch, chair_agenda):
    monkeypatch.chdir(tmp_path)
    monkeypatch.delenv("TIC_SEC_EMAIL", raising=False)
    live = []
    original = ui.thread

    def monitor(*args, **kwargs):
        html = original(*args, **kwargs)
        if not kwargs.get("finished"):
            live.append(html.count("qa-row "))
        return html

    monkeypatch.setattr(ui, "thread", monitor)

    async def meet(brief, update, **kwargs):
        turns = []
        for role in p.ORDER:
            update(role, turns)
            answer = "วิเคราะห์จากรายได้ที่ประกาศแล้ว " + role
            out = {"answer_th": answer, "evidence": "revenue"}
            if role == "manager":
                out["scenario"] = "middle"
            if role == "chair":
                out["decision"] = "accept"
            turns.append({"role": role, "output": out, "point": answer, "model": "offline"})
            update(None, turns)
        return turns

    monkeypatch.setattr(p, "run", meet)
    app = AppTest.from_file(
        str(Path(__file__).resolve().parents[1] / "app.py"), default_timeout=15
    ).run()
    q = "NVDA Q2 FY2026 รายได้โตเท่าไร คาดการณ์ไตรมาสถัดไป"
    app.text_input(key="period_query").set_value(q).run()
    app.button(key="check_brief").click().run()
    app.button(key="start_reviewed").click().run()
    assert set(live) == set(range(7)) and not app.exception

    def thread():
        parts = [x.proto.body for x in app.get("html") if "คุณถาม" in x.proto.body]
        assert len(parts) == 1
        return parts[0]

    first = thread()
    assert first.index(q) < first.index("คำตอบของทีม") < first.index("Macro Analyst")
    assert first.count("วิเคราะห์จากรายได้ที่ประกาศแล้ว") == 6
    assert "46,743" in first and "รับรอง Base" in first and "Q3 FY2026" in first
    assert "https://" in first
    row = rolling.records()[1]
    assert "answer" in executive.packet(row["brief"], row["source"], row["turns"])["discussion"][0]
    app.session_state["main_navigation"] = "Investment Journal"
    app.run()
    assert not app.exception and thread() == first and len(rolling.records()) == 1
