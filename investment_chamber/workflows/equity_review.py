"""One immutable Q2 memo per local classroom DB, separate from scripted votes."""

import sqlite3
from contextlib import closing
from pathlib import Path

from investment_chamber.schemas.research import ResearchSuccess
from investment_chamber.workflows.reflection import source


def lock(db, result: ResearchSuccess):
    db.executescript("""
    CREATE TABLE IF NOT EXISTS equity_memo (
      id INTEGER PRIMARY KEY CHECK (id=1), body TEXT NOT NULL,
      locked_utc TEXT DEFAULT CURRENT_TIMESTAMP);
    CREATE TRIGGER IF NOT EXISTS equity_no_update BEFORE UPDATE ON equity_memo
      BEGIN SELECT RAISE(ABORT,'locked'); END;
    CREATE TRIGGER IF NOT EXISTS equity_no_delete BEFORE DELETE ON equity_memo
      BEGIN SELECT RAISE(ABORT,'locked'); END;
    CREATE TRIGGER IF NOT EXISTS equity_no_replace BEFORE INSERT ON equity_memo
      WHEN EXISTS(SELECT 1 FROM equity_memo) BEGIN SELECT RAISE(ABORT,'locked'); END;
    """)
    with db:
        db.execute("INSERT INTO equity_memo(id,body) VALUES(1,?)", (result.model_dump_json(),))


def load_memo(db) -> ResearchSuccess:
    row = db.execute("SELECT body FROM equity_memo WHERE id=1").fetchone()
    if not row:
        raise ValueError("Lock Q2 first")
    return ResearchSuccess.model_validate_json(row[0])


def compare(db):
    memo = load_memo(db)
    forecast = memo.report.forecast
    filing = source("Q3")
    actual = filing["facts"][forecast.metric]
    value = actual["value"]
    if (
        filing["id"] != forecast.target
        or actual["ref"] != filing["sources"]["NV"] + "#page=1"
        or type(value) not in (float, int)
        or not 0 <= value <= 100
    ):
        raise ValueError("Invalid Q3 evidence")
    hit = (value > forecast.threshold) == (forecast.rule == "gt")
    return {
        "forecast": forecast.model_dump(),
        "actual_pct": value,
        "source": actual["ref"],
        "gap_pp": round(value - forecast.threshold, 3),
        "status": "hit" if hit else "miss",
        "review": "ตรวจว่าส่วนผสมสินค้าและต้นทุนสนับสนุนสมมติฐานจริงหรือไม่ แม้ทายถูก"
        if hit
        else "แยกผลจากต้นทุน ส่วนผสมสินค้า และรายการพิเศษก่อนปรับสมมติฐาน",
    }


if __name__ == "__main__":
    import json

    with closing(
        sqlite3.connect(Path("runs/equity-Q2.db").resolve().as_uri() + "?mode=ro", uri=True)
    ) as db:
        print(json.dumps(compare(db), ensure_ascii=False, indent=2))
