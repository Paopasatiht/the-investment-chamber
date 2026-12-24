from pathlib import Path

from streamlit.testing.v1 import AppTest

from investment_chamber.agents import ROLES, committee, intake
from investment_chamber.room.lesson import handout, prompts
from investment_chamber.workflows import review, scenarios, team


def test_teaching_templates(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    lesson = handout()
    assert intake.INSTRUCTIONS in lesson
    assert all(s in lesson for s in committee.TASKS.values())
    for role in ROLES:
        for i, module in enumerate((team, review, scenarios), 1):
            assert prompts(i, role)[0][1] == module.instructions(role)
            assert (module.task_for(role) if i == 2 else module.TASK[role]) in lesson
    assert not any(
        word in lesson.lower()
        for word in (
            "/users/",
            "api_key",
            "127.0.0.1",
            "localhost",
            "bearer ",
            "@",
            "meeting_id",
            "sk-",
        )
    )
    assert "1,926" in lesson and "846" in lesson and review.NEWS in lesson
    assert not (tmp_path / "runs").exists()


def test_lesson_switch(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    app = AppTest.from_file(
        str(Path(__file__).resolve().parents[1] / "app.py"), default_timeout=15
    ).run()
    app.selectbox(key="lesson_stage").select(3).run()
    app.selectbox(key="lesson_role").select("risk").run()
    app.radio(key="lesson_case").set_value("ข้อมูลเกินวันตัด").run()
    assert not app.exception
    assert any(c.value == scenarios.TASK["risk"] for c in app.code)
    assert any("pending" in x.value for x in app.success)
