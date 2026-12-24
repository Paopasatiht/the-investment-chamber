"""A single question, its verified figures and the participants' own replies."""

from html import escape
from urllib.parse import urlsplit

import streamlit as st

from investment_chamber.agents import ROLES
from investment_chamber.workflows import period_debate as debate
from investment_chamber.workflows import periods as p

CASES = {"lower": "Bear", "middle": "Base", "upper": "Bull"}
METRICS = {
    "revenue": ["revenue", "revenue_prior_year", "growth"],
    "eps": ["eps_gaap", "eps_non_gaap"],
    "margin": ["gross_margin_gaap_pct", "gross_margin_non_gaap_pct"],
    "dc": ["data_center_revenue_rounded", "data_center_growth_yoy_pct"],
    "net": ["net_income_gaap"],
    "cash": ["cash_from_operations", "capex", "free_cash_flow"],
    "profit": ["gross_profit", "operating_income"],
    "forecast": ["next_quarter_revenue_guide_mid", "guide_range_pct"],
}


def period(key):
    _, year, q = key.rsplit("-", 2)
    return f"{q} {year}"


def number(value):
    return f"{value:,.6f}".rstrip("0").rstrip(".")


def citation(facts, key, label=None):
    fact = facts.get(key)
    if not fact:
        return ""
    text = escape(label or (p.display(key, fact["value"]) if key in p.FIELDS else str(key)))
    ref = fact.get("ref", "")
    if ref and urlsplit(ref).scheme == "https":
        return f'<a href="{escape(ref)}" target="_blank" rel="noopener noreferrer">{text} ↗</a>'
    return text


def answer_lines(brief, src, pred, proposal=None):
    facts = src["facts"]
    topics = brief["topics"]
    lines = []
    for topic in topics:
        if topic == "forecast":
            continue
        keys = [k for k in METRICS.get(topic, []) if k in facts]
        if topic == "revenue" and "revenue" in facts:
            rev = number(facts["revenue"]["value"])
            line = citation(facts, "revenue", f"รายได้ {period(src['key'])} อยู่ที่ {rev} ล้านดอลลาร์")
            if "growth" in facts:
                growth = facts["growth"]["value"]
                direction = "เพิ่มขึ้น" if growth > 0 else "ลดลง" if growth < 0 else "ทรงตัว"
                line += f" · {direction} {abs(growth):.2f}% เทียบปีก่อน"
                if "revenue_prior_year" in facts:
                    prior = number(facts["revenue_prior_year"]["value"])
                    line += " " + citation(facts, "revenue_prior_year", f"(ปีก่อน {prior} ล้านดอลลาร์)")
            else:
                line += " · ข้อมูลไม่พอคำนวณการเติบโตเทียบปีก่อน"
            lines.append(line)
        elif keys:
            lines.append(" · ".join(citation(facts, k) for k in keys))
        elif topic in METRICS:
            lines.append(f"ไม่มีข้อมูล {p.FIELDS[METRICS[topic][0]]} ในงบชุดนี้")
    if "forecast" in topics:
        target = period(p.next_key(src["key"]))
        if pred is None:
            if proposal in CASES and src.get("levels"):
                value = src["levels"][list(CASES).index(proposal)]
                lines.append(
                    f"รายได้ {target} · Fund Manager เสนอกรณี {CASES[proposal]} ที่ {number(value)} ล้านดอลลาร์ แต่ IC Chair ยังไม่รับรองตัวเลขนี้"
                )
            else:
                lines.append(f"ทีมยังไม่รับรองตัวเลขรายได้ {target}")
        else:
            basis = "กรณีจำลองจากรายได้งวดนี้" if src.get("baseline") else "อิงกรอบบริษัท"
            lines.append(f"ทีมคาดรายได้ {target} ที่ {number(pred)} ล้านดอลลาร์ · {basis}")
    return lines


def thread(brief, src, turns, *, finished=False, pred=None, active=None, failed=False):
    facts = src["facts"]
    parts = [
        f'<section class="qa-thread"><div class="qa-user"><b>คุณถาม</b><div>{escape(brief["question"])}</div></div>'
    ]
    proposal = debate.proposal(turns)
    if finished:
        lines = answer_lines(brief, src, pred, proposal)
        parts.append(
            '<div class="qa-result"><b>คำตอบของทีม</b>'
            + "".join(f"<div>{line}</div>" for line in lines)
            + "</div>"
        )
    old = any(not t["output"].get("answer_th") for t in turns)
    if old:
        parts.append(
            '<div class="qa-legacy">วาระเดิมบันทึกเฉพาะคำถามและหลักฐาน ด้านล่างแสดงข้อมูลที่แต่ละคนเลือกไว้</div>'
        )
    if turns and debate.kind(turns[0]) == "Opening":
        parts.append(
            f'<div class="qa-legacy">บันทึกการประชุม · {len(turns)} ข้อความ · ทบทวนข้อเสนอ {debate.rounds(turns)} รอบ</div>'
        )
        routes = [t["output"] for t in turns if debate.kind(t) == "Route"]
        for i, route in enumerate(routes, 1):
            selected = route["next_speaker"]
            if selected in ROLES:
                parts.append(
                    f'<div class="qa-routing"><b>รอบ {i}</b> ประธานเรียก {ROLES[selected]} ชี้แจง</div>'
                )
            else:
                result = "ส่งลงมติ" if selected == "close" else "ชะลอมติ"
                check = "ตอบครบ" if route["coverage"] == "complete" else "ยังมีประเด็นค้าง"
                parts.append(f'<div class="qa-routing"><b>ตรวจโจทย์</b> {check} · {result}</div>')
    for t in turns:
        role, out = t["role"], t["output"]
        text = escape(out.get("answer_th", ""))
        stage = debate.kind(t)
        phase = debate.PHASES.get(stage, "")
        if phase:
            phase = f"{t.get('step', '')} · {phase}"
            if t.get("round"):
                phase += f" · รอบ {t['round']}"
        if stage == "Route":
            target = out["next_speaker"]
            phase += " → " + ROLES.get(target, "ลงมติ" if target == "close" else "ชะลอมติ")
            if out.get("incomplete_override"):
                phase += " · ระบบระงับการปิดเพราะตอบยังไม่ครบ"
        if stage == "Assignment":
            text = "<br>".join(f"{ROLES[k]} · {escape(out[k])}" for k in debate.ANALYSTS)
        labels = []
        if role == "manager" and "scenario" in out:
            case = CASES.get(out["scenario"])
            labels.append("เสนอ " + case if case else "ชะลอการเสนอ")
        if role == "chair" and "decision" in out:
            case = CASES.get(proposal)
            labels.append(
                "รับรอง " + case if case and out["decision"] == "accept" else "ยังไม่รับรองตัวเลข"
            )
        if out.get("scenario") in CASES and src.get("levels") and role == "manager":
            value = src["levels"][list(CASES).index(out["scenario"])]
            labels.append(f"{number(value)} ล้านดอลลาร์")
        key = out.get("evidence")
        ref = citation(facts, key)
        if key == "free_cash_flow" and "กำไรสุทธิ" in text and "net_income_gaap" in facts:
            ref += " · " + citation(facts, "net_income_gaap")
        if key == "growth" and "revenue_prior_year" in facts:
            ref += " · " + citation(facts, "revenue_prior_year")
        badge = (
            "qa-tag qa-pending"
            if out.get("decision") == "defer" or out.get("scenario") == "defer"
            else "qa-tag"
        )
        tag = f'<span class="{badge}">' + " · ".join(labels) + "</span>" if labels else ""
        parts.append(
            f'<article class="qa-row tic-{role}"><div class="qa-avatar"><div class="tic-icon"></div></div><div><small style="display:block">{escape(phase)}</small><b>{ROLES[role]}</b>{tag}<div>{text}</div><small>{ref}</small></div></article>'
        )
    if not finished:
        status = (
            "หยุดก่อนบันทึก"
            if failed
            else f"{ROLES[active]} กำลังตอบ…"
            if active
            else "กำลังรวบรวมคำตอบ…"
        )
        parts.append(f'<div class="qa-progress" role="status">{status}</div>')
    return "".join(parts) + "</section>"


def history_questions(turns):
    old = [t for t in turns if not t["output"].get("answer_th")]
    if old:
        with st.expander("คำถามติดตามเดิมจากโมเดล"):
            for t in old:
                st.markdown(f"**{ROLES[t['role']]}**")
                st.text(t["point"])
