"""Streamlit entry point for the scripted NVDA exercise."""

import streamlit as st

from investment_chamber.agents import ROLES
from investment_chamber.observability import turn_counts
from investment_chamber.tools.packet import calculate
from investment_chamber.workflows.debate import run

st.set_page_config(page_title="The Investment Chamber", layout="centered")
st.caption("NVDA   /   Q2 FY2026     •     CLASSROOM REPLAY")
st.title("The Investment Chamber")
st.write("กำไรต่อหุ้นสูงกว่าคาดเพราะธุรกิจหลัก หรือมีรายการพิเศษช่วย?")
st.info("บทสนทนาจำลองจากงบย้อนหลัง ไม่มีการเรียกโมเดลหรือส่งคำสั่งซื้อขาย")
challenge = st.radio("ให้ Risk ทำอย่างไร", ["ขอให้ตรวจผล H20 เพิ่ม", "เห็นด้วยกับข้อเสนอ"], horizontal=True)
if st.button("เปิดบันทึกการประชุม", type="primary"):
    log = run("Q2", challenge.startswith("ขอ"))
    a, b, c = st.columns(3)
    a.metric("สมาชิก", len(turn_counts(log)))
    b.metric("ขั้นตอน", len(log))
    c.metric("EPS เทียบคาด", f"{calculate('Q2')['eps_surprise_pct']:+.2f}%")
    for event in log:
        with st.expander(f"{event['step']:02} · {ROLES[event['role']]} — {event['output_type']}"):
            st.json(event["output"])
    st.subheader("มติที่ประชุม")
    st.write(log[-1]["output"]["claim"])
    st.caption(log[-1]["output"]["limitation"])
    for key, fact in log[-1]["input"]["cited_facts"].items():
        st.markdown(f"[{key}]({fact['ref']}) · {fact['value']}")
