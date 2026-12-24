"""Q2 committee. The model selects interpretations, the host checks facts and renders Thai."""

import json
import time
from decimal import Decimal

from investment_chamber.agents import equity
from investment_chamber.schemas import contracts as c
from investment_chamber.schemas import meeting as m
from investment_chamber.tools.packet import calculate, packet, read

EX = "eps_non_gaap_ex_H20_after_tax"
EST = "adjusted_eps_estimate"
EPS = "eps_non_gaap"
DC = "data_center_revenue_rounded"
GROWTH = "data_center_growth_yoy_pct"
CASH = "cash_from_operations"
CONCERNS = {"reserve": EX, "cash": CASH, "concentration": DC}
TASKS = {
    m.Opening: "As IC Chair select which analyst goes first, second and third. Set the research focus. Risk must independently review the proposal.",
    m.Delegate: "Read the Chair agenda. Allocate complementary checks to all three analysts.",
    m.Sector: "Weigh company demand and export constraints. Pair data_center with data_center_growth_yoy_pct, exports with industry_context.",
    m.Compute: "Decide which baseline metric to emphasize. Copy the two verified calculator percentages exactly in percentage units.",
    m.Recheck: "Answer Risk by checking the ex-H20 EPS. Copy calculator values exactly. Positive surprise means still_above.",
    m.Proposal: "Synthesize the actual three analyst responses. Select the most material inference and a follow-up for Risk. Do not assume future growth.",
    m.IndependentReview: "Report directly to Chair. Independently assess the manager. Agree when supported, challenge a material concern, or request missing evidence. Never force disagreement. Match reserve to eps_non_gaap_ex_H20_after_tax, cash to cash_from_operations, concentration to data_center_revenue_rounded.",
    m.Vote: "Decide whether a recurring source for the beat is established. Consider the independent Risk response and any reply. Use partly_supported with ex_h20 when the adjusted beat survives, or insufficient_evidence with limited_evidence. If Risk still needs data use insufficient_evidence. Select a remaining uncertainty.",
}


def calculations(check=False):
    if not check:
        return calculate("Q2")
    f = read("Q2")["facts"]
    adj, est = (Decimal(str(f[k]["value"])) for k in (EX, EST))
    return {
        "eps_ex_h20": float(adj),
        "ex_h20_vs_estimate_pct": float(round(100 * (adj - est) / est, 2)),
    }


def interpret(d, request):
    if isinstance(d, m.Opening):
        return c.Agenda(
            manager_task="ตรวจคุณภาพกำไรและกระแสเงินสด"
            if d.focus == "quality"
            else "ประเมินว่าแรงส่งรายได้และกำไรจะต่อเนื่องหรือไม่",
            risk_task="ตรวจข้อเสนออย่างอิสระและรายงานตรงต่อประธาน",
        )
    if isinstance(d, m.Delegate):
        return c.Assignments(
            macro="ตรวจอุปสงค์ Data Center" if d.macro == "demand" else "แยกผลการส่งออกจากอุปสงค์",
            quant="วัดส่วนต่าง EPS" if d.quant == "beat" else "เทียบการเติบโตกับส่วนต่าง EPS",
            equity="ตรวจเงินสดเทียบกำไร" if d.equity == "cash" else "แยกกำไรที่อาจเกิดซ้ำ",
        )
    if isinstance(d, m.Sector):
        if d.evidence != (GROWTH if d.driver == "data_center" else "industry_context"):
            raise ValueError("evidence must match driver")
        value = request.facts[d.evidence].value
        return c.MacroOut(
            claim=f"รายได้ Data Center โต {value:g}% จากปีก่อน"
            if d.driver == "data_center"
            else value,
            industry_driver="อุปสงค์ Data Center" if d.driver == "data_center" else "ข้อจำกัดการส่งออก",
            evidence=[d.evidence],
            limitation="ข้อมูลบริษัทเดียวไม่พอวัดอุปสงค์ทั้งอุตสาหกรรม",
        )
    if isinstance(d, (m.Compute, m.Recheck)):
        check = isinstance(d, m.Recheck)
        expected = calculations(check)
        if any(getattr(d, k) != v for k, v in expected.items() if k != "eps_beat_usd"):
            raise ValueError("Copy the calculator percentages and values exactly")
        base = calculate("Q2")
        pct = None
        if check:
            pct = d.ex_h20_vs_estimate_pct
            if (d.interpretation == "still_above") != (pct > 0):
                raise ValueError("Interpret the signed percentage correctly")
            claim = f"ตัดผล H20 แล้ว EPS อยู่ที่ {d.eps_ex_h20:.2f} ดอลลาร์ เทียบคาด {pct:+.2f}%"
        else:
            claim = (
                f"EPS เทียบคาด {d.eps_surprise_pct:+.2f}%"
                if d.priority == "eps"
                else f"รายได้เทียบปีก่อน {d.revenue_yoy_pct:+.2f}%"
            )
        return c.QuantOut(
            **base,
            claim=claim,
            ex_h20_vs_estimate_pct=pct,
            evidence=[EPS, EST, "revenue", "revenue_prior_year"] + ([EX] if check else []),
            limitation="ฐานประมาณการเดิมอาจปรับรายการพิเศษต่างจากบริษัท",
        )
    if isinstance(d, m.Proposal):
        text = {
            "demand_support": "ยอดขายที่เพิ่มขึ้นสนับสนุนภาพการเติบโต แต่ยังยืนยันความต่อเนื่องไม่ได้",
            "cash_uncertain": "EPS สูงกว่าคาด แต่ต้องตรวจการเปลี่ยนกำไรเป็นเงินสด",
            "earnings_uncertain": "EPS สูงกว่าคาด แต่ยังแยกผลรายการพิเศษได้ไม่ครบ",
        }[d.position]
        return c.ManagerOut(
            claim=text,
            evidence=list(
                dict.fromkeys(
                    request.macro.evidence + request.quant.evidence + request.equity.evidence
                )
            ),
            limitation="ข้อมูลเพียงหนึ่งไตรมาส",
            open_question="การคืนสำรอง H20 อธิบายส่วนต่างทั้งหมดหรือไม่"
            if d.review == "reserve"
            else "มีหลักฐานพอให้เชื่อว่ากำไรนี้จะเกิดซ้ำไหม",
        )
    if isinstance(d, m.IndependentReview):
        if d.evidence != CONCERNS[d.concern]:
            raise ValueError(f"Use evidence {CONCERNS[d.concern]} for {d.concern}")
        issue = {
            "reserve": "ผลคืนสำรอง H20",
            "cash": "กระแสเงินสดเทียบกับกำไร",
            "concentration": "รายได้ที่พึ่งพา Data Center",
        }[d.concern]
        stance = {
            "agree": "เห็นด้วยกับข้อเสนอ โดยยังต้องติดตาม",
            "challenge": "ขอทบทวน",
            "need_data": "ยังขาดหลักฐานเรื่อง",
        }[d.stance]
        return c.RiskOut(
            stance=d.stance,
            claim=stance + issue,
            question=None
            if d.stance == "agree"
            else f"หลังตัดผล H20 แล้ว EPS ต่างจากคาดเท่าไร และประเมิน{issue}อย่างไร",
            evidence=list(dict.fromkeys([d.evidence, EX, EST])),
            limitation="การตัด H20 ตอบได้เพียงบางส่วนของคำถามเรื่องคุณภาพกำไร",
        )
    if isinstance(d, m.Vote):
        partial = d.verdict == "partly_supported"
        if partial != (d.basis == "ex_h20") or (partial and request.risk.stance == "need_data"):
            raise ValueError(
                "Align verdict and basis. Missing evidence requires insufficient_evidence."
            )
        if request.cited_facts[EX].value <= request.cited_facts[EST].value:
            raise ValueError("Incompatible Q2 comparison")
        return c.ChairOut(
            verdict=d.verdict,
            claim="หลักฐานสนับสนุนบางส่วน ตัดผล H20 แล้ว EPS ยังสูงกว่าเกณฑ์เดิม"
            if partial
            else "หลักฐานยังไม่พอสรุปว่ากำไรส่วนที่สูงกว่าคาดจะเกิดซ้ำ",
            evidence=[EX, EST, EPS],
            limitation="ยังระบุไม่ได้ว่าธุรกิจหลักอธิบายส่วนต่างทั้งหมด",
            unresolved=[
                {
                    "cash": "เงินสดจะโตทันกำไรไหม",
                    "demand": "ยอดขาย Data Center จะโตต่อไหม",
                    "pricing": "อัตรากำไรจะยืนได้หรือไม่",
                }[d.unresolved]
            ],
        )
    raise TypeError(type(d))


def prepare(role, history, context):
    # Build typed inputs only from messages received through the group chat.
    reports = {h["kind"]: h["output"] for h in history}

    def brief(task):
        return {"context": context, "task": task, "facts": packet("Q2", role)["facts"]}

    if not history:
        return c.ChairIn(context=context), m.Opening
    agenda = reports["Agenda"]
    if role == "manager":
        if "Assignments" not in reports:
            return c.ManagerIn(**brief(agenda["manager_task"])), m.Delegate
        return c.SynthesisIn(
            context=context,
            macro=reports["MacroOut"],
            quant=reports["QuantOut"],
            equity=reports["EquityOut"],
        ), m.Proposal
    jobs = reports["Assignments"]
    if role == "macro":
        return c.MacroIn(**brief(jobs[role])), m.Sector
    if role == "quant":
        if "RiskOut" in reports:
            args = brief(reports["RiskOut"]["question"])
            args["facts"][EX] = read("Q2")["facts"][EX]
            return c.QuantIn(**args, mode="check_h20"), m.Recheck
        return c.QuantIn(**brief(jobs[role]), mode="baseline"), m.Compute
    if role == "equity":
        if "RiskOut" in reports:
            return c.ReplyIn(
                context=context,
                original=reports["EquityOut"],
                risk=reports["RiskOut"],
                check=reports["QuantOut"],
            ), None
        return c.EquityIn(**brief(jobs[role])), None
    if role == "risk":
        return c.RiskIn(
            **brief(agenda["risk_task"]), proposal=reports["ManagerOut"]
        ), m.IndependentReview
    facts = read("Q2")["facts"]
    keys = sorted({k for item in history for k in item["output"].get("evidence", [])})
    return c.DecisionIn(
        context=context,
        proposal=reports["ManagerOut"],
        risk=reports["RiskOut"],
        quant=reports["QuantOut"],
        reply=reports.get("EquityReply"),
        cited_facts={k: facts[k] for k in keys},
    ), m.Vote


async def speak(agent, role, history, context):
    request, schema = prepare(role, history, context)
    expected = c.OUTPUT_BY_TASK[role, type(request)]
    # Exclude URLs from the model prompt, retain them for source checks and the classroom.
    discussion = [
        {"role": item["role"], "remark": item["point"], "output": item["output"]}
        for item in history
    ]
    memo = None
    if role == "equity":
        review = isinstance(request, c.ReplyIn)
        res = await equity.analyze(
            agent,
            "Q2",
            equity.inputs("Q2"),
            committee=review,
            discussion=discussion,
            question=context.question,
        )
        if res.status != "validated":
            raise ValueError("Equity validation failed after three attempts")
        attempts = [a.model_dump() for a in res.attempts]
        draft = res.draft
        if review:
            memo = res
            output = c.EquityReply(
                action="revise",
                claim=res.report.earnings_quality + " " + res.report.revenue_driver,
                evidence=[EX, EST, CASH, "net_income_gaap", DC, "revenue", GROWTH],
                limitation=res.report.limitation,
            )
        else:
            output = res.report
    else:
        prompt = {
            "question": context.question,
            "task": TASKS[schema],
            "conversation": discussion,
            "point_instruction": "point ให้ถามทีมสั้น ๆ เพียงคำถามเดียว ภาษาไทย จบด้วย ? ภายในสิบคำ ห้ามใช้ตัวเลข ห้ามเกริ่นหรืออธิบาย ถามให้ตรงหน้าที่ของคุณและต่อจากผู้พูดล่าสุด ห้ามถามซ้ำ",
        }
        if isinstance(request, c.Brief):
            prompt["assignment"] = request.task
            prompt["facts"] = {k: v.value for k, v in request.facts.items()}
        if isinstance(request, c.QuantIn):
            prompt["calculator"] = calculations(schema == m.Recheck)
            if schema == m.Recheck:
                prompt["point_instruction"] = (
                    "Put the numeric answer only in the calculator fields. In point ask Equity a short Thai "
                    "FOLLOW-UP QUESTION ending with '?' about uncertainty, e.g. กำไรส่วนนี้เกิดซ้ำได้ไหม? "
                    "Never put the conclusion in point."
                )
        if isinstance(request, c.DecisionIn):
            prompt["evidence"] = {k: v.value for k, v in request.cited_facts.items()}
        shape = schema.model_json_schema()
        fields = shape["properties"]
        fields["point"] = fields.pop("point")
        shape["required"] = list(fields)
        options = {
            "temperature": 0.0,
            "max_tokens": 300,
            "response_format": {
                "type": "json_schema",
                "json_schema": {
                    "name": schema.__name__,
                    "strict": True,
                    "schema": shape,
                },
            },
        }
        attempts = []
        for _ in range(3):
            start = time.monotonic()
            raw = await agent.run(json.dumps(prompt, ensure_ascii=False), options=options)
            attempt = {"seconds": round(time.monotonic() - start, 3)}
            attempts.append(attempt)
            try:
                draft = schema.model_validate_json(raw.text)
                output = interpret(draft, request)
            except ValueError as exc:
                prompt["correction"] = (
                    "Ask ONE short Thai question ending in ? No numbers. "
                    + str(exc).splitlines()[0][:130]
                )
                if schema == m.Recheck:
                    prompt["correction"] += " Use point: ต้องตรวจปัจจัยใดเพิ่มอีกบ้าง?"
                attempt["rejected"] = prompt["correction"]
                continue
            attempt["accepted"] = True
            break
        else:
            raise ValueError(f"{role} failed {schema.__name__}: {attempts[-1]['rejected']}")
    output = expected.model_validate(output.model_dump())
    facts = read("Q2")["facts"]
    keys = getattr(output, "evidence", [])
    if isinstance(request, c.Brief) and not set(keys) <= set(request.facts):
        raise ValueError("Evidence outside packet")
    if isinstance(request, c.DecisionIn) and not set(keys) <= set(request.cited_facts):
        raise ValueError("Evidence outside committee record")
    sources = {k: facts[k]["ref"] for k in keys}
    filing = read("Q2")["sources"]
    if any(
        url
        != (
            filing["preview"]
            if key == EST
            else filing["NV"] + ("#page=6" if key == CASH else "#page=1")
        )
        for key, url in sources.items()
    ):
        raise ValueError("Missing source")
    point = (res.report.bear_case if review else output.thesis) if role == "equity" else draft.point
    return {
        "role": role,
        "input_type": type(request).__name__,
        "input": request.model_dump(),
        "output_type": expected.__name__,
        "output": output.model_dump(),
        "draft": draft.model_dump(),
        "point": point,
        "attempts": attempts,
        "sources": sources,
    }, memo
