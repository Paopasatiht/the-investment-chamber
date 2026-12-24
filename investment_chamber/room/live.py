"""Local-only inference for the two distinct Equity turns in a classroom session."""

import asyncio
import sqlite3
from contextlib import closing
from pathlib import Path
from uuid import uuid4

from investment_chamber.agents import equity
from investment_chamber.schemas.contracts import EquityReply, EquitySuccess
from investment_chamber.schemas.research import ResearchSuccess
from investment_chamber.tools.packet import packet
from investment_chamber.workflows.equity_review import lock


def request_equity(kind):
    committee = kind == "EquityReply"
    if kind not in ("EquityOut", "EquityReply"):
        raise ValueError("Unsupported role")
    raw = asyncio.run(equity.run("Q2", committee=committee))
    if raw["status"] == "blocked":
        return {"error": "ตรวจคำตอบไม่ผ่าน 3 ครั้ง จึงระงับรายงาน", "attempts": raw["attempts"]}
    schema = ResearchSuccess if committee else EquitySuccess
    result = schema.model_validate({k: v for k, v in raw.items() if k not in ("model", "quarter")})
    if raw["quarter"] != "Q2" or result.draft.quarter != "Q2":
        raise ValueError("Unexpected quarter")
    data = {"result": result, "model": raw["model"]}
    if committee:
        path = Path("runs") / f"meeting-{uuid4().hex}.db"
        path.parent.mkdir(exist_ok=True)
        with closing(sqlite3.connect(path)) as db:
            lock(db, result)
        data["db"] = path
    return data


def resolve(log, index, records):
    """Accept only server-defined Equity turns. Retry errors only on another click."""
    if type(index) is not int or not 0 <= index < len(log) or log[index]["role"] != "equity":
        return
    kind = log[index]["output_type"]
    if "result" in records.get(kind, {}):
        return
    try:
        records[kind] = request_equity(kind)
    except ImportError:
        records[kind] = {"error": "ยังขาดไลบรารี Agent กรุณารัน uv sync --locked --all-extras"}
    except (ValueError, sqlite3.Error, OSError) as exc:
        records[kind] = {"error": f"ตรวจข้อมูลหรือบันทึกผลไม่สำเร็จ ({type(exc).__name__})"}
    except Exception as exc:  # noqa: BLE001 - provider boundary, strip private request data
        # Provider exceptions may contain a local path or request content.
        records[kind] = {
            "error": f"ติดต่อ Qwen4 ไม่สำเร็จ ({type(exc).__name__}) ตรวจ Start-Qwen.command และพอร์ต 8080"
        }


def apply_results(log, records):
    """Keep the simulated speakers, but replace their Equity inputs and transcript."""
    first = records.get("EquityOut", {}).get("result")
    review = records.get("EquityReply", {}).get("result")
    for event in log:
        kind = event["output_type"]
        if first:
            report = first.report.model_dump()
            if kind == "EquityOut":
                event["output"] = report
            elif kind == "ManagerOut":
                event["input"]["equity"] = report
            elif kind == "EquityReply":
                event["input"]["original"] = report
        if review and kind in ("EquityReply", "ChairOut") and event["input"].get("reply", True):
            reply = EquityReply(
                action="revise",
                claim=review.report.earnings_quality,
                limitation=review.report.limitation,
                evidence=[
                    "eps_non_gaap_ex_H20_after_tax",
                    "adjusted_eps_estimate",
                    "cash_from_operations",
                    "net_income_gaap",
                ],
            ).model_dump()
            if kind == "EquityReply":
                event["sources"] = dict.fromkeys(
                    [*review.report.evidence, *review.report.forecast.evidence]
                )
                event["output"] = reply
            else:
                event["input"]["reply"] = reply
                facts = packet("Q2", "risk")["facts"]
                for key in reply["evidence"]:
                    event["input"]["cited_facts"][key] = facts[key]


def live_turn(turn, record):
    turn.update(live=True, claim="", notes=[])
    if "error" in record:
        turn.update(error=record["error"], attempts=record.get("attempts", []))
    elif "result" in record:
        result = record["result"]
        report = result.report
        seconds = sum(a.seconds for a in result.attempts)
        turn.update(
            model=record["model"],
            seconds=round(seconds, 1),
            claim=report.claim,
            notes=[("เหตุผล", report.thesis), ("ข้อจำกัด", report.limitation)],
            details=result.model_dump(),
        )
        if isinstance(result, ResearchSuccess):
            turn.update(
                claim=report.earnings_quality,
                notes=[
                    ("ที่มาของรายได้", report.revenue_driver),
                    ("ด้านบวก", report.bull_case),
                    ("ความเสี่ยง", report.bear_case),
                    ("คำถามถึง Risk", report.question_for_risk),
                    ("คำคาดที่ล็อกไว้", report.thesis),
                    ("ทบทวนเมื่อ", report.invalidate_if),
                    ("ข้อจำกัด", report.limitation),
                ],
                speech=report.speech,
            )
