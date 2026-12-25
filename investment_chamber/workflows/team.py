"""A separate opt-in MAF discussion. Forecasts are conditional classroom hypotheses."""

import json
import os
import sqlite3
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Literal

from investment_chamber.agents import ROLES
from investment_chamber.agents.closing import ask
from investment_chamber.runtime import model_client
from investment_chamber.schemas.contracts import Message
from investment_chamber.tools.packet import read
from investment_chamber.workflows.equity_review import load_memo
from investment_chamber.workflows.followup import destination

ORDER = ("macro", "equity", "quant", "risk", "manager", "chair")
DC = "data_center_revenue_rounded"
MID = "next_quarter_revenue_guide_mid"
BAND = "guide_range_pct"
KEYS = {
    "macro": [DC, "data_center_growth_yoy_pct", "revenue"],
    "equity": [
        "gross_margin_non_gaap_pct",
        "gross_margin_non_gaap_ex_H20_pct",
        "outlook_non_gaap_margin_pct",
        "outlook_margin_band_pp",
    ],
    "quant": [MID, BAND],
    "risk": ["H20_reserve_release", "industry_context", "outlook_excludes_h20_china"],
}
KEYS["manager"] = list(dict.fromkeys(k for group in KEYS.values() for k in group))
KEYS["chair"] = KEYS["manager"]


class View(Message):
    confidence: Literal["low", "medium", "high"]


class Demand(View):
    direction: Literal["up", "flat_or_down"]


class Margin(View):
    watch: Literal["mix", "cost"]


class Benchmark(Message):
    low: int
    high: int


class Exposure(View):
    china_h20_sales: Literal["reported_sales", "no_sales"]


class Proposal(View):
    low_usd_m: int
    high_usd_m: int
    driver: Literal["demand", "exports", "execution"]


class Decision(View):
    decision: Literal["accept", "widen"]
    critical: Literal["demand", "exports", "execution", "margin"]


SCHEMAS = dict(zip(ORDER, (Demand, Margin, Benchmark, Exposure, Proposal, Decision), strict=True))
TASK = {
    "macro": "Forecast whether Q3 Data Center revenue will exceed rounded Q2 revenue. Consider demand momentum and concentration.",
    "equity": "Keep the locked margin forecast unchanged. Select the main assumption to monitor: product mix or cost pressure. Assess confidence in the locked rule.",
    "quant": "Copy the verified company revenue interval from calculator in whole USD millions. This is a reference, not an independent prediction.",
    "risk": "Predict whether NVIDIA will explicitly report any Q3 H20 sales to China-based customers. Company guidance excludes shipments but is not a guarantee. Missing disclosure will remain pending.",
    "manager": "Use all four views to propose your own plausible Q3 total revenue interval in whole USD millions, not dollars or billions. Select the main driver. Use bounds between 27000 and 81000 with low strictly below high.",
    "chair": "Review all five views. Accept the manager interval or widen both sides by the company guidance half-width if uncertainty warrants it. Select the key assumption to test and team confidence. Retain individual metrics.",
}
REASONS = {
    "demand": "คำสั่งซื้อ Data Center ยังเป็นแรงหนุนหลัก",
    "exports": "ข้อจำกัดการส่งออกอาจลดโอกาสขายเพิ่มเติม",
    "execution": "จังหวะส่งมอบสินค้าอาจทำให้รายได้ต่างจากแผน",
    "margin": "ต้นทุนและสัดส่วนสินค้าต้องไม่กดอัตรากำไรลงมากเกินไป",
}
LEVEL = {"low": "ต่ำ", "medium": "ปานกลาง", "high": "สูง"}


def render(role, draft, facts, prior, margin):
    v = {k: x["value"] for k, x in facts.items()}
    if role == "macro":
        up = draft.direction == "up"
        return {
            "metric": DC,
            "rule": "gt" if up else "le",
            "target": v[DC],
            "unit": "USD_m",
            "claim": f"รายได้ Data Center {'สูงกว่า' if up else 'ไม่เกิน'} {v[DC]:,} ล้านดอลลาร์ เทียบฐาน Q2 ที่ปัดเศษ",
            "reason": "สมมติว่าแรงส่งของคำสั่งซื้อยังต่อเนื่อง" if up else "สมมติว่าแรงส่งเริ่มชะลอ แม้ปีก่อนโตสูง",
        }
    if role == "equity":
        sign = ">" if margin.rule == "gt" else "≤"
        return {
            "metric": margin.metric,
            "rule": margin.rule,
            "target": margin.threshold,
            "unit": "pct",
            "claim": f"อัตรากำไรขั้นต้น non-GAAP {sign} {margin.threshold}% ตามคำคาดเดิม",
            "reason": margin.assumption
            + " · จับตา"
            + ("สัดส่วนสินค้า" if draft.watch == "mix" else "แรงกดดันจากต้นทุน"),
        }
    if role == "risk":
        return {
            "metric": "H20_china_sales",
            "rule": "eq",
            "target": draft.china_h20_sales,
            "unit": "category",
            "claim": ("ไม่มี" if draft.china_h20_sales == "no_sales" else "มี")
            + "ยอดขาย H20 ให้ลูกค้าในจีน",
            "reason": "บริษัทไม่รวมการส่งมอบไปจีนในกรอบคาดการณ์ ต้องตรวจยอดขายที่ระบุชัด หากไม่เปิดเผยให้รอข้อมูล",
        }
    half = v[MID] * v[BAND] // 100
    if role == "quant":
        lo, hi = v[MID] - half, v[MID] + half
        if (draft.low, draft.high) != (lo, hi):
            raise ValueError("Use calculator low and high exactly")
        reason = f"กรอบบริษัท {v[MID]:,} × (1 ± {v[BAND]}%) ใช้เทียบกับคำคาดของทีม"
    elif role == "manager":
        lo, hi = draft.low_usd_m, draft.high_usd_m
        if not v[MID] / 2 <= lo < hi <= v[MID] * 1.5:
            raise ValueError("Check million USD units and interval order")
        reason = REASONS[draft.driver]
    else:
        low, high = prior[-1]["output"]["target"]
        pad = half if draft.decision == "widen" else 0
        lo, hi = low - pad, high + pad
        reason = (
            (f"ขยายกรอบผู้จัดการข้างละ {half:,} ล้านดอลลาร์" if pad else "รับกรอบของผู้จัดการกองทุน")
            + " · "
            + REASONS[draft.critical]
        )
    return {
        "metric": "revenue",
        "rule": "interval",
        "target": [lo, hi],
        "unit": "USD_m",
        "claim": f"รายได้รวม {lo:,}–{hi:,} ล้านดอลลาร์",
        "reason": reason,
    }


class Team:
    def __init__(self, log, model, update):
        self.ctx = log[0]["input"]["context"]
        if (
            log[-1]["output_type"] != "ChairOut"
            or self.ctx["quarter"] != "Q2"
            or any(e["input"]["context"] != self.ctx for e in log)
        ):
            raise ValueError("Expected completed Q2 minutes")

        path = destination(self.ctx["meeting_id"])
        self.path = path.with_name("team.db")
        if self.path.exists():
            raise FileExistsError("Already locked")
        with closing(sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)) as db:
            self.margin = load_memo(db).report.forecast
        if any(
            e["research"]["report"]["forecast"] != self.margin.model_dump()
            for e in log
            if "research" in e
        ):
            raise ValueError("Locked forecast mismatch")
        packet = read("Q2")
        if packet["id"] != "NVDA-FY26-Q2" or packet["as_of_us_after_release"] != "2025-08-27":
            raise ValueError("Wrong period")
        self.facts = {k: packet["facts"][k] for k in KEYS["chair"]}
        for k, f in self.facts.items():
            page = 2 if k.startswith("outlook_") or k in (MID, BAND) else 1
            if f["ref"] != packet["sources"]["NV"] + f"#page={page}":
                raise ValueError("Unexpected evidence")
        self.log = []
        self.update = update
        self.model = model

    async def speak(self, agent, role, previous):
        if [e["role"] for e in previous] + [role] != list(ORDER[: len(previous) + 1]):
            raise ValueError("Incomplete team")
        facts = {k: self.facts[k] for k in KEYS[role]}
        prompt = {
            "as_of": "2025-08-27",
            "target": "NVDA-FY26-Q3",
            "task": TASK[role],
            "facts": {k: x["value"] for k, x in facts.items()},
            "views": [
                {
                    "role": t["role"],
                    "output": {
                        k: t["output"][k]
                        for k in ("metric", "unit", "rule", "target", "confidence")
                    },
                }
                for t in previous
            ],
        }
        if role in ("equity", "manager", "chair"):
            prompt["locked_margin"] = self.margin.model_dump(
                include={"metric", "target", "rule", "unit", "threshold"}
            )
        if role == "quant":
            mid = facts[MID]["value"]
            half = mid * facts[BAND]["value"] // 100
            prompt["calculator"] = {"low": mid - half, "high": mid + half}
        attempts = []
        for _ in range(3):
            try:
                draft = await ask(agent, SCHEMAS[role], prompt, attempts)
                output = render(role, draft, facts, previous, self.margin)
                attempts[-1]["accepted"] = True
                break
            except ValueError:
                prompt["retry"] = "Recheck the supplied evidence, units and schema."
        else:
            raise ValueError("Unverified team forecast")
        output["confidence"] = getattr(draft, "confidence", None)
        if role == "chair":
            output["team_targets"] = {e["role"]: e["output"] for e in previous[:2] + previous[3:4]}
        return {
            "role": role,
            "point": output["reason"],
            "output_type": type(draft).__name__,
            "output": output,
            "draft": draft.model_dump(),
            "attempts": attempts,
            "facts": facts,
            "inputs": [e["role"] for e in previous],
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
        await chat.run("NVIDIA Q3 FY2026 team forecast based only on the Q2 packet")
        if tuple(e["role"] for e in self.log) != ORDER:
            raise ValueError("Incomplete")
        record = {
            "meeting_id": self.ctx["meeting_id"],
            "as_of": "2025-08-27",
            "target": "NVDA-FY26-Q3",
            "turns": self.log,
        }
        with TemporaryDirectory(dir=self.path.parent) as temp:
            temp_path = Path(temp) / "team.db"
            with closing(sqlite3.connect(temp_path)) as db, db:
                db.executescript("""CREATE TABLE team (id INTEGER PRIMARY KEY CHECK(id=1),body TEXT NOT NULL, locked_utc TEXT DEFAULT CURRENT_TIMESTAMP);
                CREATE TRIGGER no_update BEFORE UPDATE ON team BEGIN SELECT RAISE(ABORT,'locked'); END;
                CREATE TRIGGER no_delete BEFORE DELETE ON team BEGIN SELECT RAISE(ABORT,'locked'); END;
                CREATE TRIGGER no_replace BEFORE INSERT ON team WHEN EXISTS(SELECT 1 FROM team) BEGIN SELECT RAISE(ABORT,'locked'); END;""")
                db.execute(
                    "INSERT INTO team(id,body) VALUES(1,?)",
                    (json.dumps(record, ensure_ascii=False),),
                )
            os.link(temp_path, self.path)
        return record


def instructions(role):
    return f"You are {ROLES[role]}. Only use the given Q2 inputs. Do not use hindsight or actual future data. Return JSON only."


async def run(log, update=lambda *_: None):
    from agent_framework import Agent

    async with model_client() as (client, model):
        team = Team(log, model, update)
        agents = {
            role: Agent(
                client=client,
                name=role,
                instructions=instructions(role),
            )
            for role in ORDER
        }
        return await team.run(agents)


def load(meeting_id):
    path = destination(meeting_id).with_name("team.db")
    if not path.exists():
        return None
    with closing(sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)) as db:
        body, stamp = db.execute("SELECT body,locked_utc FROM team WHERE id=1").fetchone()
    data = json.loads(body)
    if data["meeting_id"] != meeting_id or data["target"] != "NVDA-FY26-Q3":
        raise ValueError("Wrong team record")
    if data["as_of"] != "2025-08-27" or tuple(t["role"] for t in data["turns"]) != ORDER:
        raise ValueError("Unexpected forecast order or date")
    with closing(
        sqlite3.connect(destination(meeting_id).resolve().as_uri() + "?mode=ro", uri=True)
    ) as db:
        margin = load_memo(db).report.forecast
    facts = read("Q2")["facts"]
    prior = []
    for t in data["turns"]:
        role = t["role"]
        evidence = {k: facts[k] for k in KEYS[role]}
        if t["facts"] != evidence:
            raise ValueError("Changed evidence")
        draft = SCHEMAS[role].model_validate(t["draft"])
        expected = render(role, draft, evidence, prior, margin)
        expected["confidence"] = getattr(draft, "confidence", None)
        if role == "chair":
            expected["team_targets"] = {e["role"]: e["output"] for e in prior[:2] + prior[3:4]}
        if t["output"] != expected or t["point"] != expected["reason"]:
            raise ValueError("Forecast does not match recorded decision")
        prior.append(t)
    return dict(data, locked_utc=stamp)
