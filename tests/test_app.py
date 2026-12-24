from pathlib import Path

from streamlit.testing.v1 import AppTest


def test_replay():
    app = AppTest.from_file(
        str(Path(__file__).resolve().parents[1] / "app.py"), default_timeout=15
    ).run()
    app.segmented_control[0].set_value("ซ้อมสอน").run()
    for index, steps in enumerate([10, 8]):
        app.radio[0].set_value(app.radio[0].options[index]).run()
        app.button[0].click().run()
        assert not app.exception
        assert len(app.expander) == steps
        assert app.metric[0].value == "6"


def test_player_follows_debate():
    from investment_chamber.room import payload
    from investment_chamber.workflows.debate import run

    for challenge in (True, False):
        log = run("Q2", challenge)
        view = payload(log)
        assert set(view["roles"]) == set(view["duties"]) == {e["role"] for e in log}
        assert [t["role"] for t in view["turns"]] == [e["role"] for e in log]
        assert view["turns"][-1]["claim"] == log[-1]["output"]["claim"]
        if challenge:
            assert view["turns"][7]["notes"][0][1] == "+2.97%"
        else:
            assert view["turns"][6]["title"] == "เห็นด้วยกับข้อเสนอ"
