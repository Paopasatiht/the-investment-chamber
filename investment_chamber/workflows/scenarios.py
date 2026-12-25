"""05.6. Frozen Q3 review -> role lessons -> three conditional Q4 estimates."""

import json
import os
import sqlite3
from contextlib import closing
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Literal

from pydantic import Field

from investment_chamber.agents import ROLES
from investment_chamber.agents.closing import ask
from investment_chamber.runtime import model_client
from investment_chamber.schemas.contracts import Message, Text
from investment_chamber.tools.packet import read
from investment_chamber.workflows import review, team

ORDER = ("macro", "equity", "risk", "quant", "manager", "chair")
CASES = ("Bear", "Base", "Bull")
TARGET = "NVDA-FY26-Q4"
GUIDE = review.CFO + "#page=3"


class Lesson(Message):
    lesson_th: Text
    change_th: Text


class Macro(Lesson):
    dc_growth_pct: list[float] = Field(min_length=3, max_length=3)


class Equity(Lesson):
    non_gaap_margin_pct: list[float] = Field(min_length=3, max_length=3)


class Risk(Lesson):
    china_h20_usd_m: list[int] = Field(min_length=3, max_length=3)


class Quant(Lesson):
    guide_low_usd_m: int
    guide_high_usd_m: int


class Manager(Lesson):
    other_growth_pct: list[float] = Field(min_length=3, max_length=3)


class Chair(Lesson):
    decision: Literal["approve", "hold_other_flat"]
    monitor_th: Text


SCHEMA = dict(zip(ORDER, (Macro, Equity, Risk, Quant, Manager, Chair), strict=True))
TASK = {
    "macro": "Choose Data Center QoQ growth percentages for slower, normal and faster shipments. Strictly rising, -50 to 60. Include China H20 in segment. Anchor to dc_growth_to_reach_guide_if_other_flat_pct. For this stress test require Bear growth BELOW this anchor and Bull ABOVE. Slower shipment scenario must not accelerate from Q3.",
    "equity": "Choose non-GAAP gross margin levels in percent around company guidance under cost pressure, normal mix, favorable mix. Prior 72% was a threshold, NOT a point estimate or guidance. No evidence that Q3 margin exceeded company guidance. Strictly rising, 40 to 90.",
    "risk": "Independently estimate China H20 sales USD millions under tight, limited and eased licensing. Nondecreasing, 0 to 5000. Included in Data Center, never add twice. No disclosure is unknown. If pending, do not infer Q3 sales or claim a miss.",
    "quant": "Calculate guidance revenue bounds in USD millions from midpoint and percentage. Benchmark only, not a constraint. Discuss the gap vs prior guidance. You did not make a forecast, only calculated guidance.",
    "manager": "Choose growth percentages QoQ for all revenue outside Data Center under weak, normal, strong conditions. Nondecreasing, -50 to 60. Distinguish assumptions from facts.",
    "chair": "Review proposed totals against guidance and Risk directly. Approve the proposed scenarios or hold only non-DC growth flat across cases if unsupported. Explain why, and specify what to check next.",
}


def path(key):
    return review.path(key).with_name("q4.db")


def inputs(key, *, legacy=False):
    prev = review.load(key)
    if not prev or prev["period"] != "NVDA-FY26-Q3":
        raise ValueError("Review Q3 first")
    q = read("Q3")
    if q["id"] != prev["period"] or q["as_of_us_after_release"] != "2025-11-19":
        raise ValueError("Wrong period")
    if not legacy:
        # Recompute from the original forecasts. Never copy a later review into generation.
        prev = {
            "period": prev["period"],
            "reviewed_utc": prev["reviewed_utc"],
            "rows": review.score(team.load(key), review.results(review.RELEASE)),
            "turns": [
                {"role": role, "point": "ตรวจเฉพาะข้อมูลที่เปิดเผยภายในวันประกาศงบ"} for role in ORDER
            ],
        }
    rows = prev["rows"]
    if any(r["status"] == "pending" for role, r in rows.items() if role != "risk"):
        raise ValueError("Incomplete Q3 evidence")
    mid = q["facts"]["next_quarter_revenue_guide_mid"]["value"]
    pct = q["facts"]["guide_range_pct"]["value"]
    if (mid, pct) != (65000, 2):
        raise ValueError("Check Q3 guidance")
    data = {
        "Q3_total_usd_m": rows["chair"]["value"],
        "Q3_DC_usd_m": rows["macro"]["value"],
        "Q3_margin_pct": rows["equity"]["value"],
        "Q3_DC_growth_qoq_pct": 25,
        "Q4_guide_mid_usd_m": mid,
        "guide_band_pct": pct,
        "Q4_non_gaap_margin_guide_pct": 75,
        "margin_band_pp": 0.5,
    }
    data["Q3_other_usd_m"] = data["Q3_total_usd_m"] - data["Q3_DC_usd_m"]
    data["dc_growth_to_reach_guide_if_other_flat_pct"] = round(
        100 * (mid - data["Q3_total_usd_m"]) / data["Q3_DC_usd_m"], 2
    )
    return prev, data


def growth(base, pct):
    return int(
        (Decimal(base) * (1 + Decimal(str(pct)) / 100)).quantize(Decimal(1), rounding=ROUND_HALF_UP)
    )


def build(data, views, flat=False):
    result = []
    for i, case in enumerate(CASES):
        dc_pct = views["macro"]["dc_growth_pct"][i]
        other_pct = 0 if flat else views["manager"]["other_growth_pct"][i]
        dc = growth(data["Q3_DC_usd_m"], dc_pct)
        other = growth(data["Q3_other_usd_m"], other_pct)
        total = dc + other
        result.append(
            {
                "case": case,
                "dc_growth_pct": dc_pct,
                "other_growth_pct": other_pct,
                "dc_usd_m": dc,
                "other_usd_m": other,
                "total_usd_m": total,
                "vs_guide_mid_usd_m": total - data["Q4_guide_mid_usd_m"],
                "margin_pct": views["equity"]["non_gaap_margin_pct"][i],
                "china_h20_in_dc_usd_m": views["risk"]["china_h20_usd_m"][i],
            }
        )
    if not result[0]["total_usd_m"] < result[1]["total_usd_m"] < result[2]["total_usd_m"]:
        raise ValueError("Overlapping scenarios")
    if not result[0]["total_usd_m"] < data["Q4_guide_mid_usd_m"] < result[2]["total_usd_m"]:
        raise ValueError("Bear and Bull must stress both sides of the guide midpoint")
    return result


def validate(role, out, data):
    for k, v in out.items():
        if k.endswith("_th") and (
            not any("ก" <= c <= "๙" for c in v)
            or any(c.isdigit() for c in v.replace("H20", "").replace("Q3", "").replace("Q4", ""))
        ):
            raise ValueError(
                "Thai prose only with no digits in any text field. Use numbers only in numeric fields."
            )
    if role == "quant":
        if [out["guide_low_usd_m"], out["guide_high_usd_m"]] != [
            growth(data["Q4_guide_mid_usd_m"], s * data["guide_band_pct"]) for s in (-1, 1)
        ]:
            raise ValueError("Recalculate guide in USD millions")
    elif role != "chair":
        values = next(v for v in out.values() if isinstance(v, list))
        if (
            role == "macro"
            and not values[0]
            < min(25, data["dc_growth_to_reach_guide_if_other_flat_pct"])
            <= data["dc_growth_to_reach_guide_if_other_flat_pct"]
            < values[2]
        ):
            raise ValueError("Bear below implied DC growth, Bull above")
        lo, hi = {"macro": (-50, 60), "manager": (-50, 60), "risk": (0, 5000), "equity": (40, 90)}[
            role
        ]
        if (
            values != sorted(values)
            or values[0] < lo
            or values[-1] > hi
            or (role in ("macro", "equity") and len(set(values)) != 3)
        ):
            raise ValueError("Check order and bounds")


class Session:
    def __init__(self, key, model, update):
        if path(key).exists():
            raise FileExistsError("Already saved")
        self.prev, self.data = inputs(key)
        self.key, self.model, self.update = key, model, update
        self.log = []

    async def speak(self, agent, role, previous):
        if tuple(t["role"] for t in previous) + (role,) != ORDER[: len(previous) + 1]:
            raise ValueError("Wrong sequence")
        views = {t["role"]: t["output"] for t in previous}
        row = self.prev["rows"][role]
        old = next(t["point"] for t in self.prev["turns"] if t["role"] == role)
        prompt = {
            "role": role,
            "task": TASK[role],
            "facts": self.data,
            "your_Q3_review": {
                k: row[k] for k in ("metric", "unit", "rule", "target", "value", "status")
            },
            "prior_Q4_proposals": {
                r: {k: v for k, v in o.items() if not k.endswith("_th")} for r, o in views.items()
            },
            "order": ["Bear", "Base", "Bull"],
            "as_of": "2025-11-19",
        }
        if role == "chair":
            prompt["proposed"] = build(self.data, views)
        attempts = []
        for _ in range(3):
            try:
                out = (await ask(agent, SCHEMA[role], prompt, attempts)).model_dump()
                validate(role, out, self.data)
                if role == "manager":
                    build(self.data, {**views, "manager": out})
                attempts[-1]["accepted"] = True
                break
            except ValueError:
                prompt["retry"] = (
                    "Check units, ordering, stress conditions and schema. Thai prose without digits."
                )
        else:
            raise ValueError("Invalid scenario from " + role)
        return {
            "role": role,
            "point": out["lesson_th"],
            "output_type": "Lesson",
            "output": out,
            "attempts": attempts,
            "review": row,
            "question": old,
            "refs": {
                **row["refs"],
                "CFO · Q3 หน้า 1–2": review.CFO,
                "CFO · Q4 Outlook หน้า 3": GUIDE,
            },
        }, None

    async def run(self, agents):
        from agent_framework_orchestrations import GroupChatBuilder

        from investment_chamber.workflows.group import Participant, history

        chat = GroupChatBuilder(
            participants=[Participant(r, agents[r], self) for r in ORDER],
            selection_func=lambda s: ORDER[len(history(s.conversation))],
            termination_condition=lambda msgs: len(history(msgs)) == len(ORDER),
            max_rounds=len(ORDER),
        ).build()
        await chat.run("Apply the Q3 review to Q4 scenarios without actual Q4 results.")
        views = {t["role"]: t["output"] for t in self.log}
        if tuple(views) != ORDER:
            raise ValueError("Incomplete team")
        record = {
            "meeting_id": self.key,
            "reviewed_utc": self.prev["reviewed_utc"],
            "policy": "release_only",
            "as_of": "2025-11-19",
            "target": TARGET,
            "inputs": self.data,
            "turns": self.log,
            "scenarios": build(self.data, views, views["chair"]["decision"] == "hold_other_flat"),
        }
        dst = path(self.key)
        with TemporaryDirectory(dir=dst.parent) as tmp:
            candidate = Path(tmp) / dst.name
            with closing(sqlite3.connect(candidate)) as db, db:
                db.execute(
                    "CREATE TABLE scenarios(id INTEGER PRIMARY KEY CHECK(id=1),body TEXT NOT NULL,stamp TEXT DEFAULT CURRENT_TIMESTAMP)"
                )
                db.execute(
                    "INSERT INTO scenarios(id,body) VALUES(1,?)",
                    (json.dumps(record, ensure_ascii=False),),
                )
            os.link(candidate, dst)
        return record


def load(key):
    dst = path(key)
    if not dst.exists():
        return None
    with closing(sqlite3.connect(dst.resolve().as_uri() + "?mode=ro", uri=True)) as db:
        body, stamp = db.execute("SELECT body,stamp FROM scenarios WHERE id=1").fetchone()
    record = json.loads(body)
    legacy = "policy" not in record
    if not legacy and record["policy"] != "release_only":
        raise ValueError("Unknown policy")
    prev, data = inputs(key, legacy=legacy)
    if record["as_of"] != "2025-11-19" or tuple(t["role"] for t in record["turns"]) != ORDER:
        raise ValueError("Wrong scenario date or roles")
    views = {}
    for turn in record["turns"]:
        role = turn["role"]
        views[role] = SCHEMA[role].model_validate(turn["output"]).model_dump()
        validate(role, views[role], data)
        if turn["refs"] != {
            **prev["rows"][role]["refs"],
            "CFO · Q3 หน้า 1–2": review.CFO,
            "CFO · Q4 Outlook หน้า 3": GUIDE,
        }:
            raise ValueError("Invalid evidence links")
        if turn["review"] != prev["rows"][role]:
            raise ValueError("Changed review")
    if (
        tuple(views) != ORDER
        or record["meeting_id"] != key
        or record["target"] != TARGET
        or record["reviewed_utc"] != prev["reviewed_utc"]
        or record["inputs"] != data
        or record["scenarios"]
        != build(data, views, views["chair"]["decision"] == "hold_other_flat")
    ):
        raise ValueError("Snapshot mismatch")
    build(data, views)
    return dict(record, locked_utc=stamp)


def instructions(role):
    return f"You are {ROLES[role]}. Only use supplied facts as of Q3 FY26. Never use Q4 actuals. Return JSON only. lesson_th: one short Thai sentence about your Q3 error or limitation. change_th: one short Thai sentence on how it changes Q4 assumptions. Write natural Thai only. No numbers in lesson_th or change_th, no claims of causation or unsupported events. Emphasize methods, conditional assumptions and uncertainty. No unsupported causes, invented events or jargon. Arrays are numbers in Bear,Base,Bull order."


async def run(key, update=lambda *_: None):
    from agent_framework import Agent

    async with model_client() as (client, model):
        session = Session(key, model, update)
        agents = {
            r: Agent(
                client=client,
                name=r,
                instructions=instructions(r),
            )
            for r in ORDER
        }
        return await session.run(agents)
