"""Render the classroom log. Only validated, scripted fields enter the player."""

import json
from pathlib import Path

import streamlit as st

from investment_chamber.agents import ROLES
from investment_chamber.room.live import apply_results, live_turn, resolve

HERE = Path(__file__).parent
CSS = (HERE / "room.css").read_text()
JS = (HERE / "room.js").read_text()
HTML = '<div class="chamber" lang="th"></div>'
player = st.components.v2.component("chamber_replay", html=HTML, css=CSS, js=JS)

DUTIES = {
    "chair": "ตั้งโจทย์และลงมติ",
    "manager": "แบ่งงานและรวมข้อเสนอ",
    "macro": "ดูภาพอุตสาหกรรม",
    "quant": "คำนวณส่วนต่าง EPS",
    "equity": "วิเคราะห์คุณภาพกำไร",
    "risk": "ตรวจสอบอย่างอิสระ",
}


def narrative(event):
    out = event["output"]
    kind = event["output_type"]
    if kind == "Agenda":
        return (
            "เปิดประชุม",
            event["input"]["context"]["question"],
            [("Fund Manager", out["manager_task"]), ("Risk", out["risk_task"])],
        )
    if kind == "Assignments":
        return (
            "มอบหมายงาน",
            "ให้ทีมวิเคราะห์แยกตรวจสามเรื่อง แล้วกลับมาสรุปร่วมกัน",
            [(ROLES[key], out[key]) for key in ("macro", "quant", "equity")],
        )
    title = {
        "MacroOut": "ประเมินอุปสงค์",
        "QuantOut": "ตรวจตัวเลข",
        "EquityOut": "อ่านงบการเงิน",
        "ManagerOut": "เสนอข้อสรุป",
        "RiskOut": "ทบทวนข้อเสนอ",
        "EquityReply": "ชี้แจงหลังตรวจซ้ำ",
        "ChairOut": "ลงมติ",
    }[kind]
    notes = []
    if kind == "QuantOut":
        extra = out["ex_h20_vs_estimate_pct"]
        if extra is not None:
            title = "คำนวณใหม่หลังตัด H20"
            notes.append(("เทียบประมาณการเดิม", f"{extra:+.2f}%"))
        else:
            notes.append(("สูงกว่าคาด", f"{out['eps_surprise_pct']:+.2f}%"))
    if kind == "RiskOut":
        title = "ขอตรวจเพิ่ม" if out["stance"] == "challenge" else "เห็นด้วยกับข้อเสนอ"
    for key, label in [
        ("thesis", "เหตุผล"),
        ("open_question", "คำถามถึง Risk"),
        ("question", "ถามทีม Quant"),
        ("limitation", "ข้อจำกัด"),
    ]:
        if out.get(key):
            notes.append((label, out[key]))
    if kind == "ChairOut":
        notes.append(("ติดตามต่อ", " ".join(out["unresolved"])))
    return title, out["claim"], notes


def payload(log):
    turns = []
    for event in log:
        title, claim, notes = narrative(event)
        turns.append({"role": event["role"], "title": title, "claim": claim, "notes": notes})
    return {"roles": ROLES, "duties": DUTIES, "turns": turns}


def show(log, live=True):
    if not live:
        player(data=payload(log), key=f"replay_{len(log)}", width="stretch", height="content")
        return {}
    key = f"room_{len(log)}"
    records = st.session_state.setdefault(key + "_results", {})
    apply_results(log, records)
    data = payload(log)
    data["live"] = True
    data["focus"] = st.session_state.get(key + "_focus")
    for turn, event in zip(data["turns"], log, strict=True):
        if event["role"] == "equity":
            live_turn(turn, records.get(event["output_type"], {}))
    action = player(
        data=data, key=key, width="stretch", height="content", on_request_change=lambda: None
    )
    msg = action.request
    if isinstance(msg, dict) and msg != data["focus"]:
        resolve(log, msg.get("index"), records)
        st.session_state[key + "_focus"] = msg
        st.rerun()
    return records


def preview(log):
    data = json.dumps(payload(log), ensure_ascii=False).replace("<", "\\u003c")
    script = JS.replace("export default function", "function", 1)
    return f"""<!doctype html><html lang="th"><meta charset="utf-8">
    <meta name="viewport" content="width=device-width,initial-scale=1">
    <title>The Investment Chamber • NVIDIA Q2</title>
    <style>body{{margin:0;background:#edf1f7;padding:clamp(8px,3vw,50px)}}main{{max-width:1300px;margin:auto}}{CSS}</style>
    <main>{HTML}</main><script>{script}
    mount({{parentElement:document,data:{data}}})</script></html>"""
