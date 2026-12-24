"""Offline scripted role outputs, real Task 02 facts and arithmetic."""

from decimal import Decimal

from investment_chamber.schemas.contracts import (
    Agenda,
    Assignments,
    ChairIn,
    ChairOut,
    Context,
    DecisionIn,
    EquityIn,
    EquityOut,
    EquityReply,
    Fact,
    Finding,
    MacroIn,
    MacroOut,
    ManagerIn,
    ManagerOut,
    QuantIn,
    QuantOut,
    ReplyIn,
    RiskIn,
    RiskOut,
    SynthesisIn,
)
from investment_chamber.tools import packet


def validate(raw, model, allowed):
    result = model.model_validate_json(raw)
    if isinstance(result, Finding) and not set(result.evidence) <= set(allowed):
        raise ValueError("Unknown evidence for this step")
    return result


def run(q, challenge, lesson=""):
    data = packet.read(q)
    facts = {k: Fact(**v) for k, v in data["facts"].items()}
    ctx = Context(
        meeting_id=data["id"] + ("-check" if challenge else "-agree"),
        quarter=q,
        question=data["question"],
        previous_review_question=lesson,
    )
    log = []

    def step(role, request, example, allowed=()):
        # Replace example.model_dump_json() with the model response in Task 04.
        out = validate(example.model_dump_json(), type(example), allowed)
        log.append(
            {
                "step": len(log) + 1,
                "role": role,
                "input_type": type(request).__name__,
                "output_type": type(out).__name__,
                "input": request.model_dump(),
                "output": out.model_dump(),
            }
        )
        return out

    def brief(role, task):
        return {"context": ctx, "task": task, "facts": packet.packet(q, role, lesson)["facts"]}

    agenda = step(
        "chair",
        ChairIn(context=ctx),
        Agenda(manager_task="ประเมินคุณภาพกำไร", risk_task="ตรวจรายการพิเศษและรายงานตรงต่อประธาน"),
    )
    jobs = step(
        "manager",
        ManagerIn(**brief("manager", agenda.manager_task)),
        Assignments(
            macro="ตรวจบริบท Data Center", quant="คำนวณ EPS surprise", equity="ประเมินกำไรและเงินสด"
        ),
    )
    m = MacroIn(**brief("macro", jobs.macro))
    macro = step(
        "macro",
        m,
        MacroOut(
            claim=f"Data Center โต {facts['data_center_growth_yoy_pct'].value:g}% YoY",
            evidence=["data_center_growth_yoy_pct", "industry_context"],
            industry_driver="รายได้ Data Center",
            limitation="ข้อมูลบริษัทเดียวไม่แทนทั้งอุตสาหกรรม",
        ),
        m.facts,
    )

    def calculate(check=False):
        args = brief("quant", risk.question if check else jobs.quant)
        ex = "eps_non_gaap_ex_H20_after_tax"
        if check:
            args["facts"][ex] = facts[ex]
        req = QuantIn(**args, mode="check_h20" if check else "baseline")
        keys = ["eps_non_gaap", "adjusted_eps_estimate", "revenue", "revenue_prior_year"]
        pct = None
        if check:
            keys.append(ex)
            est = Decimal(str(req.facts["adjusted_eps_estimate"].value))
            pct = float(round((Decimal(str(req.facts[ex].value)) / est - 1) * 100, 2))
        return step(
            "quant",
            req,
            QuantOut(
                **packet.calculate(q),
                ex_h20_vs_estimate_pct=pct,
                claim="EPS สูงกว่าคาด" if not check else "หลังตัด H20 ยังสูงกว่าเกณฑ์เดิม",
                evidence=keys,
                limitation="การตัด H20 เป็นการทดสอบความไวเท่านั้น",
            ),
            req.facts,
        )

    quant = calculate()
    e = EquityIn(**brief("equity", jobs.equity))
    equity = step(
        "equity",
        e,
        EquityOut(
            claim="รายได้เติบโตและกระแสเงินสดจากการดำเนินงานเป็นบวก",
            thesis="ธุรกิจมีแรงสนับสนุนจาก Data Center",
            evidence=[
                "revenue",
                "revenue_prior_year",
                "cash_from_operations",
                "data_center_revenue_rounded",
            ],
            limitation="ยังแยกที่มาของกำไรส่วนเกินไม่ได้ทั้งหมด",
        ),
        e.facts,
    )
    reports = SynthesisIn(context=ctx, macro=macro, quant=quant, equity=equity)
    proposal = step(
        "manager",
        reports,
        ManagerOut(
            claim="EPS สูงกว่าคาด แต่ยังยืนยันความยั่งยืนไม่ได้",
            evidence=["eps_non_gaap", "adjusted_eps_estimate", "data_center_growth_yoy_pct"],
            limitation="ข้อมูลเพียงงวดเดียว",
            open_question="ผล H20 อธิบายส่วนต่างทั้งหมดได้ไหม",
        ),
        macro.evidence + quant.evidence + equity.evidence,
    )
    r = RiskIn(**brief("risk", agenda.risk_task), proposal=proposal)
    if challenge and q != "Q2":
        raise ValueError("This specific numeric H20 check requires Q2 disclosures")
    risk = step(
        "risk",
        r,
        RiskOut(
            stance="challenge" if challenge else "agree",
            question="ตัดผล H20 แล้ว EPS ยังสูงกว่าเกณฑ์เดิมเท่าไร" if challenge else None,
            claim=("ต้องตรวจการกลับสำรอง H20" if challenge else "หลังตัด H20 ยังสูงกว่าเกณฑ์เดิม")
            if q == "Q2"
            else "บริษัทระบุว่าผล H20 ไม่มีนัยสำคัญ",
            evidence=[
                "H20_reserve_release",
                "eps_non_gaap_ex_H20_after_tax",
                "adjusted_eps_estimate",
            ]
            if q == "Q2"
            else ["H20_net_effect_disclosure"],
            limitation="ข้อสรุปนี้ครอบคลุมเฉพาะ H20",
        ),
        r.facts,
    )
    reply = None
    if risk.stance != "agree":
        quant = calculate(True)
        reply = step(
            "equity",
            ReplyIn(context=ctx, original=equity, risk=risk, check=quant),
            EquityReply(
                action="revise",
                claim=f"หลังตัด H20 ยังสูงกว่าเกณฑ์เดิม {quant.ex_h20_vs_estimate_pct}%",
                evidence=["eps_non_gaap_ex_H20_after_tax", "adjusted_eps_estimate"],
                limitation="ยังสรุปผลระยะยาวไม่ได้",
            ),
            equity.evidence + risk.evidence + quant.evidence,
        )
    refs = sorted(
        set(proposal.evidence + risk.evidence + quant.evidence + (reply.evidence if reply else []))
    )
    decision = DecisionIn(
        context=ctx,
        proposal=proposal,
        risk=risk,
        quant=quant,
        reply=reply,
        cited_facts={k: facts[k] for k in refs},
    )
    step(
        "chair",
        decision,
        ChairOut(
            verdict="partly_supported",
            claim="H20 อธิบายส่วนต่างทั้งหมดไม่ได้" if q == "Q2" else "EPS สูงกว่าคาดและผล H20 ไม่มีนัยสำคัญ",
            evidence=list(dict.fromkeys(["eps_non_gaap", "adjusted_eps_estimate"] + risk.evidence)),
            limitation="ยังสรุปไม่ได้ว่ากำไรส่วนเกินมาจากธุรกิจหลักทั้งหมด",
            unresolved=["การเติบโตจะต่อเนื่องหรือไม่"],
        ),
        refs,
    )
    return log
