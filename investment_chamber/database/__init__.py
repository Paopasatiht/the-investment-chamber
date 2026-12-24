"""Local, append-only classroom records."""

import os
from pathlib import Path

from dotenv import load_dotenv

load_dotenv(Path.cwd() / ".env")
DB = Path(os.environ.get("TIC_DB", "investment_chamber.db"))


def init(db):
    db.executescript("""
    CREATE TABLE IF NOT EXISTS meetings(id TEXT PRIMARY KEY,as_of TEXT,target TEXT,chair_decision TEXT,locked_utc TEXT DEFAULT CURRENT_TIMESTAMP);
    CREATE TABLE IF NOT EXISTS forecasts(id TEXT PRIMARY KEY,meeting TEXT REFERENCES meetings(id),owner TEXT,metric TEXT,unit TEXT,rule TEXT,target_json TEXT,assumption TEXT,refs_json TEXT,confidence REAL);
    CREATE TABLE IF NOT EXISTS actuals(period TEXT,metric TEXT,unit TEXT,value_json TEXT,source TEXT,released TEXT,PRIMARY KEY(period,metric));
    CREATE TABLE IF NOT EXISTS evaluations(forecast_id TEXT PRIMARY KEY REFERENCES forecasts(id),period TEXT,metric TEXT,status TEXT,gap REAL,FOREIGN KEY(period,metric) REFERENCES actuals(period,metric));
    CREATE TABLE IF NOT EXISTS lessons(id TEXT PRIMARY KEY,forecast_id TEXT REFERENCES evaluations(forecast_id),observation TEXT,hypothesis TEXT,next_action TEXT);
    CREATE TABLE IF NOT EXISTS lesson_usage(lesson TEXT REFERENCES lessons(id),meeting TEXT REFERENCES meetings(id),owner TEXT,scenario TEXT,dc_usd_m REAL,other_usd_m REAL,total_usd_m REAL,assumption TEXT,PRIMARY KEY(lesson,meeting,scenario));
    """)
    for table in ("meetings", "forecasts", "actuals", "evaluations", "lessons", "lesson_usage"):
        for op in ("UPDATE", "DELETE"):
            db.execute(f"""CREATE TRIGGER IF NOT EXISTS freeze_{table}_{op} BEFORE {op} ON {table}
                        BEGIN SELECT RAISE(ABORT,'locked'); END""")
