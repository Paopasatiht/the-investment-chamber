"""Post-challenge Q2 review. Use the disclosed ex-H20 EPS, never estimate tax."""

from decimal import Decimal

from investment_chamber.schemas.research import MarginForecast, ResearchDraft, ResearchReport
from investment_chamber.tools.packet import read

PAGES = {
    "data_center_revenue_rounded": 1,
    "data_center_growth_yoy_pct": 1,
    "eps_non_gaap_ex_H20_after_tax": 1,
    "cash_from_operations": 6,
    "net_income_gaap": 1,
    "gross_margin_non_gaap_pct": 1,
    "gross_margin_non_gaap_ex_H20_pct": 1,
}


def supplement():
    data = read("Q2")
    if data["id"] != "NVDA-FY26-Q2" or data["as_of_us_after_release"] != "2025-08-27":
        raise ValueError("Wrong Q2 filing")
    facts = {}
    for key, page in PAGES.items():
        item = data["facts"].get(key, {})
        n = item.get("value")
        if (
            item.get("ref") != data["sources"]["NV"] + f"#page={page}"
            or type(n) not in (int, float)
            or not Decimal(str(n)).is_finite()
        ):
            raise ValueError(f"Invalid evidence for {key}")
        facts[key] = item
    return facts


def build(d: ResearchDraft, facts, base) -> ResearchReport:
    def val(key):
        return Decimal(str(facts[key]["value"]))

    revenue = val("revenue")
    dc = val("data_center_revenue_rounded")
    growth = val("data_center_growth_yoy_pct")
    cash = val("cash_from_operations")
    profit = val("net_income_gaap")
    adj = val("eps_non_gaap_ex_H20_after_tax")
    estimate = val("adjusted_eps_estimate")
    margin = val("gross_margin_non_gaap_pct")
    core = val("gross_margin_non_gaap_ex_H20_pct")
    # These narratives are specific to the historical Q2 evidence.
    if not (
        0 < dc < revenue
        and growth > 0
        and 0 < cash < profit
        and 0 < estimate < adj <= val("eps_non_gaap")
        and 72 < core <= margin <= 100
    ):
        raise ValueError("Evidence incompatible with this Q2 case")
    driver = (
        f"Data Center ทำรายได้ราว {dc:,.0f} ล้านดอลลาร์ โต {growth}% จากปีก่อน "
        f"คิดเป็นประมาณ {100 * dc / revenue:.1f}% ของรายได้รวม ส่วนอื่นรวมกันราว {revenue - dc:,.0f} ล้านดอลลาร์"
    )
    adjusted = (
        f"เมื่อตัดผลคืนสำรอง H20 หลังภาษี EPS ยังอยู่ที่ {adj:.2f} ดอลลาร์ "
        f"สูงกว่าประมาณการเดิม {adj - estimate:.2f} ดอลลาร์ ({100 * (adj - estimate) / estimate:.2f}%)"
    )
    conversion = (
        f"เงินสดจากการดำเนินงาน {cash:,.0f} ล้านดอลลาร์ คิดเป็น {100 * cash / profit:.1f}% "
        f"ของกำไรสุทธิ GAAP {profit:,.0f} ล้านดอลลาร์"
    )
    bull = {
        "demand": "ถ้าความต้องการ Data Center โตต่อ ธุรกิจหลักจะช่วยหนุนรายได้รวม",
        "adjusted_earnings": "ส่วนต่างกำไรยังเป็นบวกหลังตัดผล H20 จึงมีเหตุผลให้ตรวจว่ากำไรส่วนนี้เกิดซ้ำได้แค่ไหน",
    }[d.bull_driver]
    bear = {
        "cash_conversion": "ถ้าเก็บเงินจากการขายได้ช้าต่อเนื่อง เงินสดอาจโตไม่ทันกำไร",
        "segment_dependence": "ถ้าลูกค้าชะลอลงทุนใน Data Center ธุรกิจอื่นอาจชดเชยยอดขายที่หายไปได้ยาก",
    }[d.bear_driver]
    question = {
        "working_capital": "เงินสดตามกำไรไม่ทันเพราะลูกหนี้หรือสินค้าคงเหลือเพิ่มขึ้น และมีหลักฐานว่าเป็นเพียงชั่วคราวไหม?",
        "customer_mix": "ถ้าลูกค้ารายใหญ่เลื่อนคำสั่งซื้อ เรามีข้อมูลสัดส่วนรายได้รายลูกค้าพอประเมินผลกระทบไหม?",
        "pricing_power": "มีข้อมูลราคาขายเทียบคู่แข่งที่แยกผลของส่วนผสมสินค้าออกจากอำนาจตั้งราคาไหม?",
    }[d.challenge]
    strong = d.margin_case == "resilient"
    assumption = (
        "หากส่วนผสมสินค้ายังใกล้เคียงเดิม อัตรากำไรหลังตัด H20 มีส่วนเผื่อเหนือเกณฑ์เล็กน้อย"
        if strong
        else "หากต้นทุนเพิ่มจนกินส่วนเผื่อหลังตัด H20 อัตรากำไรอาจลดถึงเกณฑ์หรือต่ำกว่า"
    )
    fc = MarginForecast(
        rule="gt" if strong else "le",
        assumption=assumption,
        evidence=["gross_margin_non_gaap_pct", "gross_margin_non_gaap_ex_H20_pct"],
    )
    thesis = (
        f"อัตรากำไรขั้นต้น non-GAAP อยู่ที่ {margin}% หลังตัดผล H20 เหลือ {core}% "
        f"ผมคาดว่าไตรมาสหน้าตัวเลข non-GAAP ที่บริษัทรายงานจะ{'สูงกว่า' if strong else 'ไม่เกิน'} {fc.threshold}%"
    )
    invalid = f"ทบทวนสมมติฐานหาก Q3 รายงานอัตรากำไรขั้นต้น non-GAAP {'ไม่เกิน' if strong else 'สูงกว่า'} {fc.threshold}%"
    limit = (
        "ยังสรุปสาเหตุของช่องว่างเงินสดจากงบไตรมาสเดียวไม่ได้ และยังไม่ทราบว่าประมาณการปรับ H20 เหมือนบริษัทหรือไม่"
    )
    moat = "อัตรากำไรสูงอาจสะท้อนอำนาจตั้งราคา แต่ต้องเทียบราคา ต้นทุน และส่วนแบ่งตลาดกับคู่แข่งหลายไตรมาสก่อนสรุป"
    speech = "\n\n".join(
        [
            f"ประเด็นแรกครับ {base.claim} {adjusted} ดังนั้น H20 อธิบายส่วนต่างได้เพียงบางส่วนเมื่อเทียบกับฐานเดิม",
            f"{driver} {bull} แต่{bear}",
            f"{conversion} {limit}",
            f"{thesis} {assumption} {invalid}",
            f"ขอถามทีม Risk ครับ {question}",
        ]
    )
    return ResearchReport(
        claim=base.claim,
        thesis=thesis,
        evidence=list(facts),
        limitation=limit,
        revenue_driver=driver,
        earnings_quality=adjusted + " " + conversion,
        competitive_position=moat,
        bull_case=bull,
        bear_case=bear,
        question_for_risk=question,
        forecast=fc,
        invalidate_if=invalid,
        speech=speech,
    )
