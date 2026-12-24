from pathlib import Path

from streamlit.testing.v1 import AppTest


def test_replay():
    app = AppTest.from_file(str(Path(__file__).resolve().parents[1] / "app.py")).run()
    for index, steps in enumerate([10, 8]):
        app.radio[0].set_value(app.radio[0].options[index]).run()
        app.button[0].click().run()
        assert not app.exception
        assert len(app.expander) == steps
        assert app.metric[0].value == "6"
