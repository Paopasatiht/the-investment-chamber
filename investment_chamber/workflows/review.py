"""05.5. Evaluate only after explicit release, from a locked team snapshot."""

import json
import os
import sqlite3
from contextlib import closing
from decimal import Decimal
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Literal

from investment_chamber.agents import ROLES
from investment_chamber.agents.closing import ask
from investment_chamber.runtime import model_client
from investment_chamber.schemas.contracts import Message, Text
from investment_chamber.tools.packet import read
from investment_chamber.workflows import team

ORDER = ("quant", "macro", "equity", "risk", "manager", "chair")
CFO = "https://s201.q4cdn.com/141608511/files/doc_financials/2026/Q326/Q3FY26-CFO-Commentary.pdf"
SEC = "https://www.sec.gov/Archives/edgar/data/1045810/000104581025000230/nvda-20251026.htm"
CALL = "https://statwonk.com/earnings/NVDA/nvda-ir-q3-2026/"
NEWS = "https://www.scmp.com/tech/tech-war/article/3333540/nvidia-revenue-soars-despite-disappointment-china-market-amid-export-restrictions"
LABEL = {
    "hit": "ตรงตามเกณฑ์",
    "miss": "ไม่ตรงตามเกณฑ์",
    "pending": "ยังประเมินไม่ได้",
    "benchmark": "กรอบบริษัท",
}
Status = Literal["hit", "miss", "pending", "benchmark"]


class Audit(Message):
    macro: Status
    equity: Status
    quant: Status
    risk: Status
    manager: Status
    chair: Status


class Comment(Message):
    status: Status
    question_th: Text


def path(key):
    return team.destination(key).with_name("review.db")


# A secondary report confirms the geography and period only on the following day.
RELEASE = "2025-11-19"
CHINA_CONFIRMED = "2025-11-20"


def results(as_of=CHINA_CONFIRMED):
    if as_of not in (RELEASE, CHINA_CONFIRMED):
        raise ValueError("Unsupported evidence date")
    q = read("Q3")
    if (q["id"], q["period_end"], q["as_of_us_after_release"]) != (
        "NVDA-FY26-Q3",
        "2025-10-26",
        "2025-11-19",
    ) or q["units"] != read("Q2")["units"]:
        raise ValueError("Period or units mismatch")

    def fact(key):
        item = q["facts"].get(key)
        if not item or item.get("value") is None:
            return None, {}
        if item["ref"] != q["sources"]["NV"] + "#page=1" or type(item["value"]) not in (int, float):
            raise ValueError("Unexpected source or units")
        return item["value"], {"NVIDIA Q3 · หน้า 1": item["ref"]}

    evidence = q.get("review_evidence", {})
    dc = evidence.get("data_center_usd_m", {})
    china = evidence.get("china_h20_usd_m_approx", {}) if as_of >= CHINA_CONFIRMED else {}
    amount = china.get("value")
    disclosed = (
        set(china.get("sources", [])) == {SEC, CALL, NEWS}
        and type(amount) in (int, float)
        and amount > 0
    )
    return {
        "revenue": fact("revenue"),
        "gross_margin_non_gaap_pct": fact("gross_margin_non_gaap_pct"),
        team.DC: (dc.get("value"), {"CFO · Revenue by Market Platform · Data Center": CFO})
        if dc.get("ref") == CFO
        else (None, {}),
        # The 10-Q alone is cumulative. Require quarter-specific evidence as well.
        "H20_china_sales": (
            amount,
            {
                "10-Q · H20 licenses (ยอดถึงวันรายงาน)": SEC,
                "Earnings call · H20 ใน Q3": CALL,
                "SCMP · ยอดขายในไตรมาสภายใต้ใบอนุญาตจีน": NEWS,
            },
        )
        if disclosed
        else (None, {}),
    }


def score(saved, actuals):
    if (
        saved["as_of"] != "2025-08-27"
        or saved["target"] != "NVDA-FY26-Q3"
        or tuple(t["role"] for t in saved["turns"]) != team.ORDER
    ):
        raise ValueError("Expected locked Q2 team")
    rows = {}
    for turn in saved["turns"]:
        role = turn["role"]
        o = turn["output"]
        metric, unit, rules = {
            "macro": (team.DC, "USD_m", ("gt", "le")),
            "equity": ("gross_margin_non_gaap_pct", "pct", ("gt", "le")),
            "risk": ("H20_china_sales", "category", ("eq",)),
        }.get(role, ("revenue", "USD_m", ("interval",)))
        if (o["metric"], o["unit"]) != (metric, unit) or o["rule"] not in rules:
            raise ValueError("Mismatched forecast")
        value, refs = actuals.get(metric, (None, {}))
        target = o["target"]
        shown = "รอข้อมูล"
        detail = "หลักฐานไม่พอสำหรับงวดและนิยามนี้"
        status = "pending"
        if not refs or (role == "risk" and not {SEC, CALL, NEWS}.issubset(refs.values())):
            value = None
        if value is not None and refs:
            if role == "risk":
                if type(value) not in (int, float) or value <= 0:
                    raise ValueError("Expected positive licensed sales")
                shown = f"มียอดขาย H20 ในจีนประมาณ {value:,} ล้านดอลลาร์"
                value = "reported_sales"
                hit = value == target
                detail = (
                    "ใช้คำชี้แจงไตรมาสนี้และข่าวประกอบ 10-Q ซึ่งระบุยอดถึงวันรายงาน ยอดเล็กน้อยยังนับว่ามีการขาย"
                )
            elif o["rule"] == "interval":
                lo, hi = target
                if lo >= hi:
                    raise ValueError("Invalid interval")
                hit = lo <= value <= hi
                shown = f"{value:,} ล้านดอลลาร์"
                detail = (
                    "อยู่ในกรอบ"
                    if hit
                    else (
                        f"สูงกว่าขอบบน {value - hi:,}"
                        if value > hi
                        else f"ต่ำกว่าขอบล่าง {lo - value:,}"
                    )
                    + " ล้านดอลลาร์"
                )
            else:
                delta = Decimal(str(value)) - Decimal(str(target))
                hit = delta > 0 if o["rule"] == "gt" else delta <= 0
                shown = f"{value:,}" + ("%" if unit == "pct" else " ล้านดอลลาร์")
                detail = f"ผลจริงลบเกณฑ์ {delta:+,}" + (
                    " จุดเปอร์เซ็นต์" if unit == "pct" else " ล้านดอลลาร์ (เทียบเกณฑ์ปัดเศษ)"
                )
            status = "benchmark" if role == "quant" else ("hit" if hit else "miss")
        rows[role] = {
            "forecast": o["claim"],
            "actual": shown,
            "detail": detail,
            "status": status,
            "refs": refs,
            "value": value,
            "unit": unit,
            "metric": metric,
            "rule": o["rule"],
            "target": target,
        }
    return rows


class Review:
    def __init__(self, key, model, update):
        self.key = key
        self.model = model
        self.update = update
        self.log = []
        self.saved = team.load(key)
        if not self.saved or path(key).exists():
            raise ValueError("Missing forecast or already reviewed")
        self.rows = score(self.saved, results())

    async def speak(self, agent, role, previous):
        if role != ORDER[len(previous)]:
            raise ValueError("Out of order")
        checks = {k: r["status"] for k, r in self.rows.items()}
        task = task_for(role)
        prompt = {
            "task": task,
            "role": role,
            "period": "NVDA-FY26-Q3",
            "comparisons": self.rows
            if role in ("chair", "quant", "manager")
            else {role: self.rows[role]},
            "previous": previous,
        }
        attempts = []
        for _ in range(3):
            try:
                draft = await ask(agent, Audit if role == "quant" else Comment, prompt, attempts)
                if role == "quant":
                    if draft.model_dump() != checks:
                        raise ValueError("Recheck every status")
                    point = "ตรวจครบทั้งหกบทบาท แยกกรอบบริษัทออกจากคำคาดทีม"
                else:
                    point = draft.question_th
                    if draft.status != checks[role] or not any("ก" <= c <= "๙" for c in point):
                        raise ValueError("Return correct status and Thai question")
                attempts[-1]["accepted"] = True
                break
            except ValueError as exc:
                prompt["retry"] = str(exc).splitlines()[0]
        else:
            raise ValueError("Review failed validation")
        return {
            "role": role,
            "point": point,
            "output_type": "Review",
            "output": draft.model_dump(),
            "attempts": attempts,
        }, None

    async def run(self, agents):
        from agent_framework_orchestrations import GroupChatBuilder

        from investment_chamber.workflows.group import Participant, history

        chat = GroupChatBuilder(
            participants=[Participant(r, agents[r], self) for r in ORDER],
            selection_func=lambda s: ORDER[len(history(s.conversation))],
            termination_condition=lambda messages: len(history(messages)) == len(ORDER),
            max_rounds=len(ORDER),
        ).build()
        await chat.run("Review locked Q2 forecasts against Q3 disclosures only.")
        if tuple(t["role"] for t in self.log) != ORDER:
            raise ValueError("Incomplete review")
        record = {
            "meeting_id": self.key,
            "forecast_locked": self.saved["locked_utc"],
            "period": "NVDA-FY26-Q3",
            "rows": self.rows,
            "turns": self.log,
        }
        dst = path(self.key)
        with TemporaryDirectory(dir=dst.parent) as tmp:
            candidate = Path(tmp) / dst.name
            with closing(sqlite3.connect(candidate)) as db, db:
                db.execute(
                    "CREATE TABLE review (id INTEGER PRIMARY KEY CHECK(id=1), body TEXT NOT NULL, stamp TEXT DEFAULT CURRENT_TIMESTAMP)"
                )
                db.execute(
                    "INSERT INTO review(id,body) VALUES(1,?)",
                    (json.dumps(record, ensure_ascii=False),),
                )
            os.link(candidate, dst)
        return record


def load(key):
    dst = path(key)
    if not dst.exists():
        return None
    with closing(sqlite3.connect(dst.resolve().as_uri() + "?mode=ro", uri=True)) as db:
        body, stamp = db.execute("SELECT body,stamp FROM review WHERE id=1").fetchone()
    data = json.loads(body)
    saved = team.load(key)
    if (
        not saved
        or data["meeting_id"] != key
        or data["forecast_locked"] != saved["locked_utc"]
        or data["period"] != saved["target"]
        or data["rows"] != score(saved, results())
    ):
        raise ValueError("Review mismatch")
    if tuple(t["role"] for t in data["turns"]) != ORDER:
        raise ValueError("Unexpected review order")
    expected = {k: v["status"] for k, v in data["rows"].items()}
    for t in data["turns"]:
        role = t["role"]
        if role == "quant":
            if t["output"] != expected:
                raise ValueError("Audit status mismatch")
        elif Comment.model_validate(t["output"]).status != expected[role]:
            raise ValueError("Review status mismatch")
    return dict(data, reviewed_utc=stamp)


def instructions(role):
    return f"You are {ROLES[role]}. Validate using only supplied evidence. Return JSON only."


def task_for(role):
    return (
        "Audit all comparisons and return the six status codes. Quant is a benchmark, not a prediction."
        if role == "quant"
        else "Confirm your status and ask one concise Thai question to investigate the result. No numbers, no claims or recommendations."
    )


async def run(key, update=lambda *_: None):
    from agent_framework import Agent

    async with model_client() as (client, model):
        meeting = Review(key, model, update)
        agents = {
            r: Agent(
                client=client,
                name=r,
                instructions=instructions(r),
            )
            for r in ORDER
        }
        return await meeting.run(agents)
