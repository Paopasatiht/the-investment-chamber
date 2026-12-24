"""Audit the proposed resolution against the approved brief, not just Risk's vote."""

import json
import time
from decimal import Decimal

from pydantic import Field

from investment_chamber.agents import ROLES
from investment_chamber.agents.committee import CASH, DC, EPS, EST, EX, GROWTH, calculations
from investment_chamber.schemas import contracts as c
from investment_chamber.tools.packet import read

CHECK_ANSWER = "Check the requested metric against Q2. Return exactly the verified calculator fields, in percentage units for comparison."
CHECK_COVERAGE = "Compare the confirmed question with the proposed answer. List ONLY requested topics still missing. h20 includes the adjusted EPS comparison. Do not add eps unless separately requested. Never repeat already_answered. If an explicitly requested detail cannot be determined from these topics, put the missing detail in Thai in unsupported, otherwise use an empty string."
SUGGESTIONS = (
    "ถ้าตัดผลกลับสำรอง H20 ออก EPS ยังสูงกว่าคาดกี่ดอลลาร์และกี่เปอร์เซ็นต์?",
    "EPS แบบ non-GAAP ที่รายงานสูงกว่าประมาณการกี่เปอร์เซ็นต์?",
    "รายได้ Data Center อยู่ที่เท่าไร และโตจากปีก่อนกี่เปอร์เซ็นต์?",
    "กระแสเงินสดจากการดำเนินงานคิดเป็นกี่เปอร์เซ็นต์ของกำไรสุทธิ GAAP?",
)
TOPICS = {
    "h20": ("quant", "ส่วนต่าง EPS หลังตัด H20", [EX, EST, EPS]),
    "eps": ("quant", "ส่วนต่าง EPS ที่รายงานเทียบคาด", [EPS, EST]),
    "cash": ("equity", "เงินสดจากการดำเนินงานเทียบกำไรสุทธิ", [CASH, "net_income_gaap"]),
    "data_center": ("macro", "รายได้และการเติบโตของ Data Center", [DC, GROWTH]),
    "margin": (
        "equity",
        "อัตรากำไรขั้นต้นก่อนและหลังตัด H20",
        ["gross_margin_non_gaap_pct", "gross_margin_non_gaap_ex_H20_pct"],
    ),
    "risk": ("risk", "ความเสี่ยงจากการกระจุกตัวของรายได้", [DC, "revenue"]),
    "drivers": (
        "manager",
        "แรงส่งรายได้และข้อจำกัดในการสรุปสาเหตุ",
        ["revenue", "revenue_prior_year", GROWTH],
    ),
}


class Audit(c.Message):
    missing: list[c.Topic]
    unsupported: str = Field(max_length=180)


class Answer(c.Message):
    metric: c.Topic
    value: float
    comparison: float


async def ask(agent, schema, payload, attempts):
    options = {
        "temperature": 0.0,
        "max_tokens": 300,
        "response_format": {
            "type": "json_schema",
            "json_schema": {
                "name": schema.__name__,
                "strict": True,
                "schema": schema.model_json_schema(),
            },
        },
    }
    start = time.monotonic()
    import hashlib

    text = json.dumps(payload, ensure_ascii=False)
    raw = await agent.run(text, options=options)
    attempts.append({"seconds": round(time.monotonic() - start, 3), "accepted": False})
    if schema.__module__.endswith((".team", ".scenarios")):
        attempts[-1]["input_sha256"] = hashlib.sha256(text.encode()).hexdigest()
    return schema.model_validate_json(raw.text)


def required(question):
    q = question.lower()
    result = []
    if "margin" in q or "อัตรากำไรขั้นต้น" in q:
        result.append("margin")
    if "h20" in q and ("margin" not in result or "eps" in q or "กำไรต่อหุ้น" in q):
        result.append("h20")
    if ("eps" in q or "กำไรต่อหุ้น" in q) and (
        "h20" not in result or "ที่รายงาน" in q or "ก่อนและหลัง" in q
    ):
        result.append("eps")
    if "เงินสด" in q or "cash" in q:
        result.append("cash")
    if "data center" in q or "ศูนย์ข้อมูล" in q:
        result.append("data_center")
    return result


def calculate_answer(topic, facts):
    v, w, *_ = [Decimal(str(facts[k].value)) for k in TOPICS[topic][2]]
    if topic in ("h20", "eps"):
        pct = (
            calculations(True)["ex_h20_vs_estimate_pct"]
            if topic == "h20"
            else calculations()["eps_surprise_pct"]
        )
        label = "หลังตัดผล H20" if topic == "h20" else "ที่รายงาน"
        text = f"EPS non-GAAP {label} {v:.2f} ดอลลาร์ เทียบคาด {w:.2f} ดอลลาร์ สูงกว่า {v - w:.2f} ดอลลาร์ต่อหุ้น (+{pct:.2f}%)"
    elif topic == "data_center":
        pct = w
        text = f"Data Center มีรายได้ประมาณ {v:,.0f} ล้านดอลลาร์ โต {float(w):g}% จากปีก่อน"
    elif topic == "margin":
        pct = w
        text = f"อัตรากำไรขั้นต้น non-GAAP {v}% เมื่อตัดผล H20 เหลือ {w}% ลดลง {v - w:.1f} จุดเปอร์เซ็นต์"
    elif topic == "drivers":
        pct = calculations()["revenue_yoy_pct"]
        text = f"รายได้โต {pct:.2f}% จากปีก่อน โดย Data Center โต {facts[GROWTH].value:g}% ยังแยกผลต่อ EPS ของแต่ละปัจจัยไม่ได้"
    else:
        pct = round(100 * v / w, 2)
        text = (
            f"เงินสดจากการดำเนินงาน {v:,.0f} ล้านดอลลาร์ คิดเป็น {pct:.2f}% ของกำไรสุทธิ GAAP {w:,.0f} ล้านดอลลาร์ ยังเปรียบเทียบอัตราเติบโตไม่ได้หากขาดเงินสดปีก่อน"
            if topic == "cash"
            else f"รายได้ Data Center คิดเป็นประมาณ {pct:.2f}% ของรายได้รวม จึงต้องติดตามความเสี่ยงจากการพึ่งพาธุรกิจนี้"
        )
    return Answer(metric=topic, value=float(v), comparison=float(pct)), text


async def supplement(agent, role, context, recall):
    topic = recall.topic
    owner, _, keys = TOPICS[topic]
    if role != owner or owner != recall.owner:
        raise ValueError("Incorrect specialist")
    facts = read("Q2")["facts"]
    request = c.SupplementIn(
        context=context, task=recall.claim, topic=topic, facts={k: facts[k] for k in keys}
    )
    expected, text = calculate_answer(topic, request.facts)
    attempts = []
    for _ in range(3):
        try:
            answer = await ask(
                agent,
                Answer,
                {
                    "question": context.question,
                    "task": recall.claim,
                    "facts": {k: v.value for k, v in request.facts.items()},
                    "instruction": CHECK_ANSWER,
                    "calculator": expected.model_dump(),
                },
                attempts,
            )
            if answer == expected:
                attempts[-1]["accepted"] = True
                break
        except ValueError:
            continue
    else:
        raise ValueError("No verified specialist answer")
    output = c.Supplement(
        topic=topic,
        claim=text,
        evidence=keys,
        limitation="ใช้ประมาณการเดิมเป็นฐาน" if topic in ("h20", "eps") else "อ้างอิงเฉพาะข้อมูลที่มีในงบ Q2",
    )
    return {
        "role": role,
        "input_type": "SupplementIn",
        "input": request.model_dump(),
        "output_type": "Supplement",
        "output": output.model_dump(),
        "point": recall.claim,
        "draft": answer.model_dump(),
        "attempts": attempts,
        "sources": {k: request.facts[k].ref for k in keys},
    }


async def check(agent, event, history, context):
    extras = {h["output"]["topic"]: h["output"] for h in history if h["kind"] == "Supplement"}
    candidate = c.ChairOut.model_validate(event["output"])
    if extras:
        candidate.claim = "\n".join([x["claim"] for x in extras.values()] + [candidate.claim])
        candidate.evidence = list(
            dict.fromkeys(candidate.evidence + [k for x in extras.values() for k in x["evidence"]])
        )
    payload = {
        "question": context.question,
        "candidate": candidate.claim,
        "already_answered": list(extras),
        "topics": {k: v[1] for k, v in TOPICS.items()},
        "instruction": CHECK_COVERAGE,
    }
    for _ in range(3):
        try:
            audit = await ask(agent, Audit, payload, event["attempts"])
            event["attempts"][-1]["accepted"] = True
            break
        except ValueError:
            continue
    else:
        raise ValueError("Invalid closing audit")
    missing = [
        k for k in dict.fromkeys(required(context.question) + audit.missing) if k not in extras
    ]
    event["audit"] = {"review": audit.model_dump(), "missing": missing, "answered": list(extras)}
    if missing:
        topic = missing[0]
        owner, label, _ = TOPICS[topic]
        request = c.RecallIn(context=context, candidate=candidate)
        recall = c.Recall(
            owner=owner, topic=topic, claim=f"ร่างมติยังขาด{label} ขอให้ {ROLES[owner]} ตรวจและตอบเพิ่ม"
        )
        event.update(
            input_type="RecallIn",
            input=request.model_dump(),
            output_type="Recall",
            output=recall.model_dump(),
            point=recall.claim,
        )
    else:
        if audit.unsupported.strip():
            candidate.unresolved.append(audit.unsupported)
            candidate.limitation += " · ข้อมูลไม่พอตอบเรื่อง " + audit.unsupported
            candidate.verdict = "insufficient_evidence"
        event["output"] = candidate.model_dump()
        event["sources"] = {k: event["input"]["cited_facts"][k]["ref"] for k in candidate.evidence}
    return event
