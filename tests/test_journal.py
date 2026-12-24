import json
import sqlite3
from contextlib import closing
from pathlib import Path

from streamlit.testing.v1 import AppTest

from investment_chamber.room import journal


def test_journal_without_data(tmp_path):
    path = tmp_path / "empty.db"
    assert journal.read_rows(path) == []
    assert not path.exists()


def test_journal_navigation(tmp_path, monkeypatch):
    path = tmp_path / "journal.db"
    monkeypatch.setattr(journal, "SEC_DB", path)
    monkeypatch.setattr(journal, "CHECKS", tmp_path / "unused")
    monkeypatch.setattr(journal.rolling, "DB", tmp_path / "rolling.db")
    with closing(sqlite3.connect(path)) as db, db:
        db.execute("CREATE TABLE meetings (id INTEGER, stamp TEXT, body TEXT)")
        db.execute("CREATE TABLE reviews (mid INTEGER, body TEXT)")
        for i, stamp in enumerate(
            ["2026-01-01 16:00:00", "2026-01-01 17:00:00", "2026-01-01 18:00:00"], 1
        ):
            row = {
                "source": {
                    "key": f"TEST-FY2026-Q{i}",
                    "released": "2025-01-01",
                    "facts": {"revenue": {"value": 100}},
                },
                "turns": [{"role": "chair", "point": "ตรวจอะไร", "output": {}}],
                "brief": {"topics": ["forecast"], "question": "คาดรายได้"},
                "forecast": 100 if i == 1 else None,
                "target": f"TEST-FY2026-Q{i + 1}",
            }
            db.execute("insert into meetings values(?,?,?)", (i, stamp, json.dumps(row)))
    rows = journal.read_rows(path)
    assert journal.prior_for(rows, rows[1])["mid"] == 1
    assert journal.prior_for(rows, rows[2]) is None
    app = AppTest.from_file(
        str(Path(__file__).resolve().parents[1] / "app.py"), default_timeout=12
    ).run()
    app.session_state["main_navigation"] = "Investment Journal"
    app.run()

    def select(label):
        return next(x for x in app.selectbox if x.label == label)

    assert not app.exception
    assert select("วันที่รัน").value == "2026-01-02"
    assert select("รอบที่รัน").value == 3
    select("รอบที่รัน").select(2).run()
    assert select("รอบที่รัน").value == 2
    select("วันที่รัน").select("2026-01-01").run()
    assert select("รอบที่รัน").value == 1
    assert not app.exception
