"""A fiscal-period meeting independent of the fixed classroom replay."""

import hashlib
import json
import re
from datetime import date
from decimal import Decimal
from pathlib import Path
from typing import Literal

from investment_chamber.agents import ROLES, equity
from investment_chamber.agents.closing import ask
from investment_chamber.schemas.contracts import Message, Text
from investment_chamber.tools import filings, statements

ROOT = Path(__file__).resolve().parents[1] / "data"
ORDER = ("macro", "quant", "equity", "risk", "manager", "chair")
TASK = {
    "macro": "Assess Data Center concentration. Do not attribute causes.",
    "quant": "Verify the revenue growth comparison using the prior year in this filing.",
    "equity": "Check reported earnings and margin. Keep GAAP separate from non-GAAP.",
    "risk": "Independently review limits of the evidence. Report to the chair.",
    "manager": "Propose a next-quarter revenue assumption relative to the company's range, based on prior reports. Never claim this is an actual result.",
    "chair": "Respond to the confirmed topics. Review Risk and the manager. Accept the proposal or defer when evidence is insufficient.",
}
SYSTEM = "Use only the supplied fiscal period and facts available on the release date. No future actuals. Choose an evidence key from allowed. Write one short Thai follow-up question without numbers or claims in question_th. Return JSON only."
FIELDS = {
    "gross_profit": "กำไรขั้นต้น",
    "operating_income": "กำไรจากการดำเนินงาน",
    "capex": "รายจ่ายลงทุน",
    "free_cash_flow": "กระแสเงินสดอิสระ",
    "revenue": "รายได้รวม",
    "revenue_prior_year": "รายได้ปีก่อน",
    "gross_margin_gaap_pct": "อัตรากำไรขั้นต้น GAAP",
    "growth": "รายได้โตเทียบปีก่อน",
    "data_center_revenue_rounded": "รายได้ Data Center โดยประมาณ",
    "data_center_growth_yoy_pct": "Data Center โตเทียบปีก่อน",
    "gross_margin_non_gaap_pct": "อัตรากำไรขั้นต้น non-GAAP",
    "eps_non_gaap": "EPS non-GAAP",
    "eps_gaap": "EPS GAAP",
    "net_income_gaap": "กำไรสุทธิ GAAP",
    "cash_from_operations": "เงินสดจากการดำเนินงาน",
    "next_quarter_revenue_guide_mid": "ค่ากลางรายได้งวดถัดไปที่บริษัทคาด",
    "guide_range_pct": "กรอบบวกลบ (%)",
}
TOPICS = {
    "revenue": r"รายได้|ยอดขาย|revenue|sales|เติบโต|โต|growth",
    "eps": r"eps|กำไรต่อหุ้น",
    "margin": r"margin|มาร์จิ้น|อัตรากำไร",
    "cash": r"เงินสด|cash|capex|fcf|รายจ่ายลงทุน",
    "dc": r"data\s*center|ศูนย์ข้อมูล|ดาต้า",
    "profit": r"กำไรขั้นต้น|กำไรจากการดำเนินงาน|gross profit|operating income",
    "net": r"กำไรสุทธิ|net income",
    "forecast": r"next quarter|forecast|คาดการณ์|คาดรายได้|พยากรณ์|ประมาณการ|ถัดไป|ไตรมาสหน้า|guidance|แนวโน้ม",
}


class Brief(Message):
    key: Text
    topics: list[str]
    question: Text


def catalog():
    return json.loads((ROOT / "periods.json").read_text())


def next_key(key):
    ticker, fy, q = key.rsplit("-", 2)
    n = int(q[1:])
    return f"{ticker}-FY{int(fy[2:]) + (n == 4)}-Q{n % 4 + 1}"


def symbol_for(norm, contact=""):
    aliases = {v[0].upper(): k for k, v in filings.KNOWN.items()}
    aliases.update(
        {
            "ALPHABET": "GOOGL",
            "GOOGLE": "GOOGL",
            "เอ็นวีเดีย": "NVDA",
            "เอ็นวิเดีย": "NVDA",
            "แอปเปิล": "AAPL",
            "แอปเปิ้ล": "AAPL",
            "ไมโครซอฟท์": "MSFT",
            "เทสลา": "TSLA",
        }
    )
    for name, key in aliases.items():
        norm = re.sub(r"(?<![A-Z])" + re.escape(name) + r"(?![A-Z])", " " + key + " ", norm)
    ignore = {
        "REVIEW",
        "CHECK",
        "LAST",
        "PREVIOUS",
        "COMPARE",
        "VS",
        "WITH",
        "FREE",
        "OPERATING",
        "PROFIT",
        "CAPEX",
        "FCF",
        "GAAP",
        "NON",
        "EPS",
        "USD",
        "Q",
        "FY",
        "IR",
        "SEC",
        "EDGAR",
        "YOY",
        "DC",
        "CASH",
        "FLOW",
        "INC",
        "CORP",
        "LTD",
        "PLC",
        "SALES",
        "NET",
        "STOCK",
        "FORECAST",
        "NEXT",
        "QUARTER",
        "MARGIN",
        "GROSS",
        "REVENUE",
        "DATA",
        "CENTER",
        "GUIDANCE",
        "INCOME",
        "GROWTH",
        "H",
        "ANALYZE",
        "REPORT",
        "FOR",
        "AND",
        "IN",
        "THE",
        "OF",
        "EARNINGS",
        "SUMMARY",
        "SHOW",
        "ME",
    }
    tokens = re.findall(r"(?<![A-Z])[A-Z]+(?:[.-][A-Z]+)?", norm.replace("NON-GAAP", ""))
    words = [t for t in tokens if t not in ignore]
    symbols = set(words)
    if contact and words and not symbols.intersection(filings.KNOWN):
        return filings.resolve_name(" ".join(words), contact)
    if len(symbols) != 1:
        raise ValueError("ระบุหุ้นสหรัฐหนึ่งตัว เช่น AAPL หรือ MSFT กับปีบัญชีและไตรมาส")
    return symbols.pop()


def comparison(text, contact=""):
    if not re.search(r"เปรียบเทียบ|compare|\bvs\b", text, re.IGNORECASE):
        return None
    qs = re.findall(r"Q\s*([1-4])(?!\d)", text.upper())
    years = re.findall(r"(?<!\d)(20\d\d)(?!\d)", text)
    if (
        len(set(qs)) != 2
        or len(qs) != 2
        or len(years) != 1
        or re.search(TOPICS["forecast"], text, re.IGNORECASE)
    ):
        raise ValueError("ระบุสองไตรมาสในปีบัญชีเดียวกันเพื่อเปรียบเทียบงบจริง")
    symbol = symbol_for(text.upper(), contact)
    return [f"{symbol}-FY{years[0]}-Q{q}" for q in qs]


def resolve(text, *, online=False, contact=""):
    norm = text.upper().translate(str.maketrans("๐๑๒๓๔๕๖๗๘๙", "0123456789"))
    symbol = symbol_for(norm, contact)
    qs = set(re.findall(r"(?:Q|ไตรมาส(?:ที่)?|ไตรมาส\s*ที่)\s*([1-4])(?!\d)", norm))
    years = set(re.findall(r"(?<!\d)(20\d\d)(?!\d)", norm))
    years.update("20" + s for s in re.findall(r"FY\s*(\d\d)(?!\d)", norm))
    pair = re.search(
        rf"Q([1-4])(?:\s*(?:FY)?(20\d{{2}}))?\s*(?:เพื่อ)?(?:คาด(?:การณ์)?(?:รายได้)?|FORECAST|ทำนาย)\s*(?:{re.escape(symbol)}\s*)?Q([1-4])(?:\s*(?:FY)?(20\d{{2}}))?",
        norm,
    )
    if pair and len(qs) == 2:
        a, y1, b, y2 = pair.groups()
        if y1 and y2 or (len(years) == 1 and a != "4"):
            first = f"{symbol}-FY{y1 or y2 or next(iter(years))}-Q{a}"
            second = f"{symbol}-FY{y2 or y1 or next(iter(years))}-Q{b}"
            if next_key(first) != second or (not online and first not in catalog()):
                raise ValueError("ต้องระบุงบต้นทางที่มีและงวดถัดไปติดกัน")
            return Brief(key=first, topics=["forecast"], question=text)
    if len(qs) != 1 or len(years) != 1 or re.search(r"Q\s*[05-9]|Q\d\s*[-/–]\s*\d(?!\d)", norm):
        raise ValueError(
            "ขอปีบัญชีและไตรมาสต้นทางหนึ่งงวด เช่น NVDA Q1 FY2026 ครับ หากจะคาดการณ์ให้ระบุว่า ‘ไตรมาสถัดไป’"
        )
    key = f"{symbol}-FY{years.pop()}-Q{qs.pop()}"
    target = None
    if re.search("FORECAST|คาดการณ์|คาดรายได้|พยากรณ์|ประมาณการ", norm) and not re.search(
        "ถัดไป|ไตรมาสหน้า|NEXT QUARTER", norm
    ):
        if re.search("EPS|กำไร|MARGIN|เงินสด", norm):
            raise ValueError("โหมดตามงวดตอนนี้คาดได้เฉพาะรายได้รวม")
        if re.search("จากงบ|ใช้งบ|อิงงบ", norm):
            raise ValueError("โปรดระบุว่า ‘ไตรมาสถัดไป’ เพื่อแยกงบต้นทางกับงวดที่คาด")
        target = key
        _, fy, q = filings.split(target)
        key = f"{symbol}-FY{fy - (q == 1)}-Q{q - 1 if q > 1 else 4}"
        if not key:
            raise ValueError(f"ยังไม่มีงบไตรมาสก่อนหน้าเพื่อคาด {target}")
    if not online and key not in catalog():
        raise ValueError(f"ยังไม่มีเอกสารที่ตรวจแล้วสำหรับ {key} จึงยังไม่เริ่มประชุมและไม่ใช้งวดอื่นแทน")
    topics = [k for k, pattern in TOPICS.items() if re.search(pattern, text, re.IGNORECASE)]
    if target:
        topics = ["forecast"]
    if re.search(r"H20|ราคาหุ้น|เป้าหมายราคา|ซื้อดี|ขายดี|เทียบคาด|เหนือคาด|สูงกว่าคาด", text, re.IGNORECASE):
        raise ValueError(
            "โหมดนี้ยังไม่มีข้อมูลเพียงพอสำหรับคำถามนี้ ลองถามรายได้ EPS หรืออัตรากำไร หากต้องการเจาะ H20 ใน Q2 ให้ใช้บทเรียนเดิม"
        )
    if not topics:
        if re.search(r"สรุป|วิเคราะห์|ภาพรวม|งบ", text):
            topics = (
                ["revenue", "eps", "margin", "profit", "net", "cash"]
                if online
                else ["revenue", "eps", "margin", "dc"]
            )
        else:
            raise ValueError("อยากให้ทีมดูรายได้ EPS อัตรากำไร หรือคาดรายได้ไตรมาสถัดไปครับ?")
    return Brief(key=key, topics=topics, question=text)


def load(key):
    item = catalog()[key]
    packet = json.loads((ROOT / item["file"]).read_text())
    if (
        hashlib.sha256(json.dumps(packet, sort_keys=True, allow_nan=False).encode()).hexdigest()
        != item["sha256"]
        or packet["id"].replace("FY", "FY20") != key
        or packet["as_of_us_after_release"] != item["released"]
        or date.fromisoformat(packet["period_end"]) > date.fromisoformat(item["released"])
    ):
        raise ValueError("ตรวจเอกสารกับปีบัญชีไม่ผ่าน")
    facts = {k: v for k, v in packet["facts"].items() if k in FIELDS}
    url = packet["sources"]["NV"]
    if any(
        v["ref"].split("#")[0] != url or type(v["value"]) not in (float, int)
        for v in facts.values()
    ):
        raise ValueError("หลักฐานไม่ตรงกับงบที่เลือก")

    def val(k):
        return Decimal(str(facts[k]["value"]))

    facts["growth"] = {
        "value": float(round((val("revenue") / val("revenue_prior_year") - 1) * 100, 2)),
        "ref": facts["revenue"]["ref"],
    }
    return facts


def display(k, v):
    unit = (
        "%"
        if k.endswith("_pct") or k == "growth"
        else " ดอลลาร์/หุ้น"
        if k.startswith("eps")
        else " ล้านดอลลาร์"
    )
    return f"{FIELDS[k]} {v:,}{unit}"


def bounds(facts):
    mid = facts["next_quarter_revenue_guide_mid"]["value"]
    band = facts["guide_range_pct"]["value"]
    return [round(mid * (100 + s * band) / 100) for s in (-1, 0, 1)]


class Finding(Message):
    evidence: Text
    question_th: Text


class Proposal(Finding):
    scenario: Literal["lower", "middle", "upper", "defer"]


class Vote(Finding):
    decision: Literal["accept", "defer"]


class Session:
    def __init__(self, brief, model, update, source=None, lesson=None):
        self.brief = brief
        self.source = source
        self.lesson = lesson
        if source and source["key"] != brief.key:
            raise ValueError("Wrong issuer or period")
        if source:
            statements.validate(source)
            if "นำเข้า" in source["method"]:
                raise ValueError("Unverified evidence")
        if lesson:
            from investment_chamber.workflows.rolling import memory

            if not source or lesson != memory(source):
                raise ValueError("Invalid prior review")
        self.facts = source["facts"] if source else load(brief.key)
        self.model = model
        self.log = []
        self.update = update

    async def speak(self, agent, role, previous):
        forecast = "forecast" in self.brief.topics
        pool = {
            "macro": ["data_center_revenue_rounded", "data_center_growth_yoy_pct"],
            "quant": ["revenue", "growth"],
            "equity": ["eps_non_gaap", "eps_gaap", "gross_margin_non_gaap_pct", "net_income_gaap"],
        }.get(role, list(self.facts))
        pool = [k for k in pool if k in self.facts] or list(self.facts)
        if not forecast:
            pool = [
                k for k in pool if k not in ("next_quarter_revenue_guide_mid", "guide_range_pct")
            ]
        schema = (
            (Proposal if role == "manager" else Vote if role == "chair" else Finding)
            if forecast
            else Finding
        )
        task = (
            TASK[role]
            if forecast or role not in ("manager", "chair")
            else "Select the strongest disclosed evidence for the requested topics. No forecasts."
        )
        if self.source and self.source.get("baseline"):
            task = {
                "macro": "Evaluate revenue direction only. No causal claims.",
                "equity": "Check GAAP evidence only.",
                "quant": "Check reported revenue in USD millions.",
                "manager": "Choose one simulated revenue scenario from the supplied baseline or defer. This is not company guidance.",
                "chair": "Review risk and the chosen simulation; accept or defer.",
            }.get(role, task)
            if not forecast and role in ("manager", "chair"):
                task = "Select the strongest evidence for the requested topics."
        payload = {
            "period": self.brief.key,
            "published": self.source["released"]
            if self.source
            else catalog()[self.brief.key]["released"],
            "topics": self.brief.topics,
            "task": task,
            "allowed": pool,
            "facts": {
                k: v["value"]
                for k, v in self.facts.items()
                if k not in ("next_quarter_revenue_guide_mid", "guide_range_pct")
            },
            "units": {k: v.get("unit") for k, v in self.facts.items()},
            "previous": [{"role": p["role"], "output": p["output"]} for p in previous],
        }
        if self.lesson:
            payload["verified_prior_review"] = {
                k: v for k, v in self.lesson.items() if k != "lessons"
            }
            payload["role_lesson"] = self.lesson["lessons"][role]
        if forecast:
            if self.source and self.source.get("baseline"):
                payload["scenario_method"] = self.source["baseline"]
            if "next_quarter_revenue_guide_mid" in self.facts:
                payload["company_guidance"] = {
                    k: self.facts[k]["value"]
                    for k in ("next_quarter_revenue_guide_mid", "guide_range_pct")
                }
            payload.update(
                target=next_key(self.brief.key),
                lower_middle_upper_usd_m=self.source["levels"]
                if self.source
                else bounds(self.facts),
            )
        attempts = []
        for _ in range(3):
            try:
                answer = await ask(agent, schema, payload, attempts)
                if answer.evidence not in pool or not any(
                    "ก" <= c <= "๙" for c in answer.question_th
                ):
                    raise ValueError("Invalid evidence")
                attempts[-1]["accepted"] = True
                break
            except ValueError:
                payload["retry"] = "Use an exact allowed key and a short question in Thai."
        else:
            raise ValueError("Invalid report")
        return {
            "role": role,
            "point": answer.question_th,
            "output_type": "PeriodFinding",
            "output": answer.model_dump(exclude={"question_th"}),
            "attempts": attempts,
            "fact": self.facts[answer.evidence],
        }, None

    async def run(self, agents):
        from agent_framework_orchestrations import GroupChatBuilder

        from investment_chamber.workflows.group import Participant, history

        flow = GroupChatBuilder(
            participants=[Participant(r, agents[r], self) for r in ORDER],
            selection_func=lambda state: ORDER[len(history(state.conversation))],
            termination_condition=lambda msgs: len(history(msgs)) == len(ORDER),
            max_rounds=len(ORDER),
        ).build()
        await flow.run(self.brief.key)
        if tuple(x["role"] for x in self.log) != ORDER:
            raise ValueError("Incomplete meeting")
        return self.log


async def run(brief, update=lambda *_: None, *, source=None, lesson=None):
    from agent_framework import Agent

    async with equity.local_client() as (client, model):
        meeting = Session(brief, model, update, source, lesson)
        agents = {
            r: Agent(client=client, name=r, instructions=f"You are {ROLES[r]}. {SYSTEM}")
            for r in ORDER
        }
        turns = await meeting.run(agents)
        if source:
            from investment_chamber.workflows import executive

            try:
                inputs = executive.packet(brief.model_dump(), source, turns)
                turns[-1]["executive_summary"] = await executive.draft(client, inputs)
            except Exception as exc:  # noqa: BLE001
                # Preserve the completed vote even if the optional closing statement fails.
                turns[-1]["summary_error"] = type(exc).__name__
        return turns
