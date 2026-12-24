"""Replay validated decisions in a private process, without modifying locked agendas."""

import argparse
import asyncio
import hashlib
import json
import shutil
from contextlib import chdir
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import patch

from investment_chamber.tools import packet
from investment_chamber.workflows import scenarios, team


class Replay:
    def __init__(self, answer, calls, marker):
        self.answer = answer
        self.calls = calls
        self.marker = marker

    async def run(self, text, options):
        if self.marker in text:
            raise ValueError("Future data in model input")
        payload = json.loads(text)
        if payload.get("role") == "risk" and payload["your_Q3_review"]["status"] != "pending":
            raise ValueError("Late H20 evidence")
        self.calls.append(hashlib.sha256(text.encode()).hexdigest())
        return SimpleNamespace(text=json.dumps(self.answer))


async def trial(key, stage, locked, marker, live=False):
    source = team.destination(key).parent.resolve()
    calls = []
    with TemporaryDirectory() as tmp, chdir(tmp):
        root = Path(tmp)
        folder = team.destination(key).parent
        folder.mkdir(parents=True)
        (root / "data").mkdir()
        for q in ("Q2", "Q3", "Q4"):
            target = root / "data" / (q + ".json")
            if q <= stage:
                shutil.copyfile(packet.ROOT / "data" / target.name, target)
            else:
                target.write_text(json.dumps({"actual": marker}))
        shutil.copyfile(source / "forecast.db", folder / "forecast.db")
        if stage == "Q3":
            for name in ("team.db", "review.db"):
                shutil.copyfile(source / name, folder / name)
        log = json.loads((source / "meeting.json").read_text())
        log[-1]["output"]["claim"] = marker
        with patch.object(packet, "ROOT", root):
            if stage == "Q2":
                if live:
                    return await team.run(log)
                session = team.Team(log, "offline", lambda *_: None)
            else:
                if live:
                    return await scenarios.run(key)
                session = scenarios.Session(key, "offline", lambda *_: None)
                for turn in session.prev["turns"]:
                    turn["point"] = marker
            agents = {}
            for turn in locked["turns"]:
                answer = turn["draft"] if stage == "Q2" else turn["output"]
                if stage == "Q3":
                    answer = {**answer, "lesson_th": "ข้อความทดสอบ " + marker}
                agents[turn["role"]] = Replay(answer, calls, marker)
            record = await session.run(agents)
            if len(calls) != 6:
                raise ValueError("Missing agent calls")
            if stage == "Q3" and record["scenarios"] != locked["scenarios"]:
                raise ValueError("Changed scenarios")
            if stage == "Q2" and [t["output"] for t in record["turns"]] != [
                t["output"] for t in locked["turns"]
            ]:
                raise ValueError("Changed locked forecasts")
    return calls


async def audit(key, live=False):
    report = {"meeting_id": key}
    for stage, module in (("Q2", team), ("Q3", scenarios)):
        locked = module.load(key)
        if not locked:
            raise ValueError("Missing locked session")
        a = await trial(key, stage, locked, "FUTUREALPHA")
        b = await trial(key, stage, locked, "FUTUREBETA")
        if a != b:
            raise ValueError("Changed prompt")
        report[stage] = {"identical_inputs": len(a), "sha256": a}
        if live:
            result = await trial(key, stage, locked, "FUTURELIVE", True)
            if stage == "Q3":
                risk = next(t for t in result["turns"] if t["role"] == "risk")
                if risk["review"]["status"] != "pending":
                    raise ValueError("Late evidence")
                report[stage]["risk_status"] = "pending"
                report[stage]["totals"] = [s["total_usd_m"] for s in result["scenarios"]]
            report[stage]["model"] = result["turns"][0]["model"]
            report[stage]["live_turns"] = len(result["turns"])
            report[stage]["same_first_input"] = (
                a[0] == result["turns"][0]["attempts"][0]["input_sha256"]
            )
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("key")
    parser.add_argument("--live", action="store_true")
    args = parser.parse_args()
    print(json.dumps(asyncio.run(audit(args.key, args.live))))
