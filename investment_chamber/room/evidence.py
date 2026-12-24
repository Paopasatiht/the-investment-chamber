"""Only link to evidence in the local case packet, never model-generated URLs."""

from investment_chamber.tools.packet import read

LABELS = {
    "adjusted_eps_estimate": "EPS คาด",
    "eps_non_gaap": "EPS non-GAAP",
    "eps_gaap": "EPS ตาม GAAP",
    "eps_non_gaap_ex_H20_after_tax": "EPS หลังตัด H20 และภาษี",
    "revenue": "รายได้รวม",
    "revenue_prior_year": "รายได้ปีก่อน",
    "data_center_revenue_rounded": "รายได้ Data Center โดยประมาณ",
    "data_center_growth_yoy_pct": "Data Center โตเทียบปีก่อน",
    "gross_margin_non_gaap_pct": "อัตรากำไรขั้นต้น non-GAAP",
    "gross_margin_non_gaap_ex_H20_pct": "อัตรากำไรหลังตัด H20",
    "cash_from_operations": "กระแสเงินสดจากการดำเนินงาน",
    "net_income_gaap": "กำไรสุทธิ GAAP",
    "H20_reserve_release": "กลับสำรอง H20",
    "industry_context": "ยอดขาย H20 งวดนี้",
    "outlook_excludes_h20_china": "สมมติฐานบริษัท",
    "next_quarter_revenue_guide_mid": "ค่ากลางรายได้ Q3",
    "guide_range_pct": "ช่วงบวกลบของรายได้",
    "outlook_non_gaap_margin_pct": "ค่ากลางอัตรากำไรขั้นต้น Q3",
    "outlook_margin_band_pp": "ช่วงบวกลบของอัตรากำไร Q3",
}


def citations(keys, packet):
    result = []
    for key in dict.fromkeys(keys):
        if key not in packet["facts"]:
            continue
        item = packet["facts"][key]
        value = item["value"]
        url = item["ref"]
        if url == packet["sources"].get("preview"):
            source = "StockStory · " + packet["sources"]["preview_date"]
        elif url.startswith(packet["sources"]["NV"] + "#page="):
            source = "NVIDIA · หน้า " + url.split("=")[-1]
        else:
            continue
        if isinstance(value, (int, float)):
            unit = " ล้านดอลลาร์"
            if key.endswith("_pct"):
                unit = "%"
            elif key.endswith("_pp"):
                unit = " จุดเปอร์เซ็นต์"
            elif "eps" in key:
                unit = " ดอลลาร์/หุ้น"
            value = f"{value:,}{unit}"
        result.append(
            {
                "label": LABELS.get(key, key),
                "value": value,
                "key": key,
                "source": source,
                "url": url,
            }
        )
    return result


def references(log):
    filing = read("Q2")
    rows = []
    for i, event in enumerate(log):
        kind = event["output_type"]
        keys = list(event["output"].get("evidence", [])) + list(event.get("sources", {}))
        if "research" in event:
            report = event["research"]["report"]
            keys.extend(report["evidence"])
            keys.extend(report["forecast"]["evidence"])
        note = ""
        if kind == "Agenda":
            note = "โจทย์ที่ยืนยันกับประธาน · " + event["input"]["context"]["question"]
        elif kind == "Assignments":
            note = "อิงคำสั่งประธานในคิวที่ 1"
        elif kind == "Recall":
            note = "ตรวจร่างมติกับโจทย์ในคิวที่ 1"
        elif kind == "Supplement":
            note = f"คำขอจากประธานในคิวที่ {i}"
        elif kind == "ChairOut":
            note = "อิงคำตอบคิว " + ", ".join(
                str(j + 1)
                for j, e in enumerate(log[:i])
                if e["output_type"]
                in ("ManagerOut", "RiskOut", "QuantOut", "Supplement", "EquityReply")
            )
        elif kind == "ManagerOut":
            note = "รวมรายงาน Macro, Quant และ Equity จากคิว 3–5"
        if "adjusted_eps_estimate" in keys and any(k.startswith("eps_non_gaap") for k in keys):
            note += " · ส่วนต่าง (%) = (EPS ที่เลือก ÷ EPS คาด − 1) × 100"
        rows.append({"note": note.strip(" ·"), "links": citations(keys, filing)})
    return rows
