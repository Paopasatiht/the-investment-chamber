"""NVIDIA classroom replay with on-demand local Equity inference."""

import streamlit as st

from investment_chamber.agents import ROLES
from investment_chamber.observability import turn_counts
from investment_chamber.room import show
from investment_chamber.tools.packet import calculate
from investment_chamber.workflows.debate import run

st.set_page_config(page_title="The Investment Chamber", layout="wide")
options = ["ขอให้ตรวจผล H20 เพิ่ม", "เห็นด้วยกับข้อเสนอ"]
log = run("Q2", st.session_state.get("risk_path", options[0]) == options[0])
live = st.session_state.get("use_local", True)
records = show(log, live)
st.radio("บทบาทของ Risk ในรอบจำลอง", options, horizontal=True, key="risk_path")
st.checkbox("เรียก Qwen4 บนเครื่องเมื่อถึงคิว Equity Analyst", value=True, key="use_local")
st.caption(
    "อีก 5 บทบาทเป็นบทจำลอง • ย้อนดูคิวเดิมใช้ผลในรอบนี้ • รีเฟรชหน้าเพื่อประชุมใหม่"
    if live
    else "เล่นบทจำลองทั้งหมดโดยไม่เรียกโมเดล"
)
if st.button("เปิดบันทึกการประชุม", icon=":material/description:"):
    a, b, c = st.columns(3)
    a.metric("สมาชิก", len(turn_counts(log)))
    b.metric("ขั้นตอน", len(log))
    c.metric("EPS เทียบคาด", f"{calculate('Q2')['eps_surprise_pct']:+.2f}%")
    for event in log:
        with st.expander(f"{event['step']:02} · {ROLES[event['role']]} — {event['output_type']}"):
            if live and event["role"] == "equity":
                record = records.get(event["output_type"], {})
                if "result" in record:
                    st.json(record["result"].model_dump())
                else:
                    st.caption(record.get("error", "รอเรียก Qwen4 เมื่อถึงคิว"))
            else:
                st.json(event["output"])
    st.subheader("มติที่ประชุม")
    st.write(log[-1]["output"]["claim"])
    st.caption(log[-1]["output"]["limitation"])
    for key, fact in log[-1]["input"]["cited_facts"].items():
        st.markdown(f"[{key}]({fact['ref']}) · {fact['value']}")


def show_research():
    import sqlite3
    from contextlib import closing
    from pathlib import Path

    from investment_chamber.workflows.equity_review import compare, load_memo

    st.divider()
    current = records.get("EquityReply", {}).get("db")
    path = current or Path("runs/equity-Q2.db")
    st.caption("คำคาดจากการประชุมนี้" if current else "บันทึกเดิมจาก CLI แยกจากรอบปัจจุบัน")
    if not path.is_file():
        if live:
            st.caption("เลือกเส้นทางขอตรวจ H20 แล้วเปิดขั้นที่ 9 เพื่อล็อกคำคาดก่อนเทียบงบ")
            return
        st.caption("สร้างบทวิเคราะห์จาก Qwen4 ใน Terminal ก่อน แล้วรีเฟรชหน้านี้")
        st.code(".venv/bin/python -m investment_chamber.agents.equity --committee")
        return
    with closing(sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)) as db:
        memo = load_memo(db)
        st.write(memo.report.thesis)
        if st.button("เทียบคำคาดที่ล็อกไว้กับงบ Q3"):
            result = compare(db)
            status = "ตรงตามคำคาด" if result["status"] == "hit" else "ต่างจากคำคาด"
            st.metric(
                "อัตรากำไรขั้นต้น non-GAAP ใน Q3",
                f"{result['actual_pct']}%",
                f"{result['gap_pp']:+.2f} จุดเปอร์เซ็นต์เทียบเกณฑ์",
                delta_color="off",
            )
            st.write(f"{status} · {result['review']}")
            st.markdown(f"[งบ Q3 ของ NVIDIA]({result['source']})")


if st.toggle("Reflection · เทียบคำคาดกับงบ Q3"):
    show_research()
