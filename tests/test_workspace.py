from pathlib import Path

from streamlit.testing.v1 import AppTest

from investment_chamber.room import workspace


def test_nav_and_failure(tmp_path, monkeypatch, chair_agenda):
    monkeypatch.chdir(tmp_path)
    monkeypatch.delenv("TIC_SEC_EMAIL", raising=False)
    calls = []

    async def fail(brief, update, **kwargs):
        calls.append(brief.key)
        update("macro", [])
        raise ValueError("test")

    monkeypatch.setattr(workspace.p, "run", fail)
    app = AppTest.from_file(
        str(Path(__file__).resolve().parents[1] / "app.py"), default_timeout=15
    ).run()
    assert [t.label for t in app.tabs] == ["ห้องประชุม", "Investment Journal"]
    assert not any(x.key == "tools" for x in app.selectbox)

    def panel():
        cards = [
            x.proto.body
            for x in app.get("html")
            if "tic-matrix " in x.proto.body and 'role="status"' in x.proto.body
        ]
        assert len(cards) == 1 and cards[0].count("tic-seat ") == 6
        return cards[0]

    assert panel().count("รอคิว") == 6
    app.text_input(key="period_query").set_value("NVDA").run()
    assert panel().count("รอคิว") == 6 and not calls
    next(x for x in app.button if x.label == "ถามใหม่").click().run()
    app.button(key="period_example_2").click().run()
    draft = app.text_input(key="period_query").value
    assert draft and not calls
    app.session_state["main_navigation"] = "Investment Journal"
    app.run()
    assert not app.exception and not calls
    app.session_state["main_navigation"] = "ห้องประชุม"
    app.run()
    assert app.text_input(key="period_query").value == draft
    assert not any("ยืนยันงวด" in x.label for x in app.button)
    app.button(key="check_brief").click().run()
    assert app.radio(key="debate_minimum").value == 3
    assert not calls
    next(x for x in app.button if "ยืนยันงวด" in x.label).click().run()
    assert calls == ["NVDA-FY2026-Q2"] and not app.exception
    assert "Macro Analyst" in app.error[0].value
    assert "tic-seat failed" in panel()
    next(x for x in app.button if x.label == "ถามใหม่").click().run()
    assert not app.exception and not app.text_input(key="period_query").value


def test_participant_states(monkeypatch):
    rendered = []
    monkeypatch.setattr(workspace.st, "html", rendered.append)
    monkeypatch.setattr(workspace.st, "caption", lambda *_: None)
    workspace.monitor([{"role": "macro", "point": "ทบทวนอะไร"}], "quant")
    assert rendered[0].count("tic-seat ") == 6
    assert "tic-seat busy" in rendered[0] and "tic-seat done" in rendered[0]
    assert "1/6" in rendered[0]


def test_six_agents_progress(monkeypatch):
    rendered = []
    monkeypatch.setattr(workspace.st, "html", rendered.append)
    turns = []
    for i, role in enumerate(workspace.p.ORDER):
        workspace.monitor(turns, role)
        assert rendered[-1].count("tic-seat busy") == 1
        assert rendered[-1].count("tic-seat done") == i
        assert rendered[-1].count("รอคิว") == 5 - i
        turns.append({"role": role, "point": "<script>test</script>"})
        workspace.monitor(turns)
        assert "<script>" not in rendered[-1]
        assert rendered[-1].count("tic-seat done") == i + 1
    workspace.monitor(turns, saved=True)
    assert "6/6" in rendered[-1] and rendered[-1].count("tic-seat done") == 6


def test_missing_source_offers_forecast_without_running(tmp_path, monkeypatch):
    from investment_chamber.room import period_view as view

    monkeypatch.chdir(tmp_path)
    monkeypatch.delenv("TIC_SEC_EMAIL", raising=False)
    calls = []

    def absent(key, *args, **kwargs):
        calls.append(key)
        raise ValueError("SEC · ไม่พบรายได้งวดนี้ใน 10-Q หรือ 10-K ณ เวลาประชุม | ไม่มีงบในเครื่องที่ยืนยันได้")

    monkeypatch.setattr(view.r, "source", absent)
    app = AppTest.from_file(
        str(Path(__file__).resolve().parents[1] / "app.py"), default_timeout=15
    ).run()
    app.text_input(key="period_query").set_value(
        "NVDA Q4 FY2027 รายได้โตเท่าไร คาดการณ์ไตรมาสถัดไป"
    ).run()
    next(b for b in app.button if b.label == "ค้นงบทางการ").click().run()
    assert not app.exception and not app.error and app.warning
    app.run()
    app.button(key="retarget_forecast").click().run()
    assert not app.exception and calls == ["NVDA-FY2027-Q4"]
    brief = workspace.p.resolve(app.text_input(key="period_query").value, online=True)
    assert brief.key == "NVDA-FY2027-Q3" and brief.topics == ["revenue", "forecast"]
    assert not app.warning and not (tmp_path / "runs/rolling.db").exists()
    _, q = view.forecast_prompt("AAPL-FY2027-Q1")
    assert workspace.p.resolve(q, online=True).key == "AAPL-FY2026-Q4"
