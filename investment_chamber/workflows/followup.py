"""Opt-in Q2 forecast. Keep the original minutes unchanged."""

import os
import re
import sqlite3
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory

from investment_chamber.agents import equity
from investment_chamber.runtime import model_client
from investment_chamber.schemas.research import ResearchSuccess
from investment_chamber.workflows.equity_review import load_memo, lock


def destination(meeting_id):
    if not re.fullmatch(r"NVDA-Q2-[a-f0-9]{32}", meeting_id):
        raise ValueError("Expected an NVDA Q2 meeting")
    return Path("runs") / meeting_id / "forecast.db"


def save_once(path, memo, model):
    path.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=path.parent) as tmp:
        candidate = Path(tmp) / "forecast.db"
        with closing(sqlite3.connect(candidate)) as db, db:
            lock(db, memo)
            db.execute("CREATE TABLE origin (meeting_id TEXT, model TEXT, as_of TEXT)")
            db.execute("INSERT INTO origin VALUES (?,?,?)", (path.parent.name, model, "2025-08-27"))
            if load_memo(db) != memo:
                raise ValueError("Forecast verification failed")
        # Atomic publication without replacing another session's forecast.
        os.link(candidate, path)


async def forecast(log):
    from agent_framework import Agent

    from investment_chamber.workflows.group import instructions

    ctx = log[0]["input"]["context"]
    path = destination(ctx["meeting_id"])
    if path.exists() or any("research" in e for e in log):
        raise FileExistsError("Already locked")
    if log[-1]["output_type"] != "ChairOut" or any(
        e["input"]["context"] != ctx or e["input"]["context"]["quarter"] != "Q2" for e in log
    ):
        raise ValueError("Expected a completed Q2 discussion")
    async with model_client() as (client, model):
        analyst = Agent(client=client, name="equity", instructions=instructions("equity"))
        memo = await equity.analyze(
            analyst,
            "Q2",
            equity.inputs("Q2"),
            committee=True,
            question=ctx["question"]
            + " หลังปิดประชุม ให้ตั้งสมมติฐานอัตรากำไรขั้นต้น non-GAAP ไตรมาสถัดไปจากหลักฐานงวดนี้เท่านั้น",
            discussion=[
                {"role": e["role"], "output": e["output"]}
                for e in log
                if e["output_type"] in ("ChairOut", "RiskOut", "Supplement")
            ],
        )
    if not isinstance(memo, ResearchSuccess):
        raise TypeError("No validated forecast")
    save_once(path, memo, model)
    return memo
