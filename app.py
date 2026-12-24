"""Streamlit entry point for the scripted NVDA exercise."""

import streamlit as st

from investment_chamber.agents import ROLES
from investment_chamber.observability import turn_counts
from investment_chamber.room import show
from investment_chamber.tools.packet import calculate
from investment_chamber.workflows.debate import run

st.set_page_config(page_title="The Investment Chamber", layout="wide")
options = ["ขอให้ตรวจผล H20 เพิ่ม", "เห็นด้วยกับข้อเสนอ"]
log = run("Q2", st.session_state.get("risk_path", options[0]) == options[0])
show(log)
st.radio("บทบาทของ Risk ในรอบจำลอง", options, horizontal=True, key="risk_path")
st.caption(
    "บทจำลองจากงบย้อนหลัง • เลือกตัวเลขเพื่อข้ามขั้น หรือเล่นอัตโนมัติทุก 8 วินาที • ไม่มีการเรียกโมเดลระหว่างเล่น"
)
if st.button("เปิดบันทึกการประชุม", icon=":material/description:"):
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


def show_research():
    import sqlite3
    from contextlib import closing
    from pathlib import Path

    from investment_chamber.workflows.equity_review import compare, load_memo

    st.divider()
    st.subheader("หลังทีม Risk ถามเรื่อง H20")
    path = Path("runs/equity-Q2.db")
    if not path.is_file():
        st.caption("สร้างบทวิเคราะห์จาก Qwen4 ใน Terminal ก่อน แล้วรีเฟรชหน้านี้")
        st.code(".venv/bin/python -m investment_chamber.agents.equity --committee")
        return
    with closing(sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)) as db:
        memo = load_memo(db)
        st.caption("บันทึกการรันในเครื่อง · Qwen เลือกสมมติฐาน · Python คำนวณและเรียบเรียง")
        st.write(memo.report.speech)
        with st.expander("บริษัทมีความได้เปรียบระยะยาวหรือยัง"):
            st.write(memo.report.competitive_position)
        with st.expander("หลักฐานและ JSON ที่ผ่าน Pydantic"):
            for key, ref in memo.sources.items():
                st.markdown(f"[{key}]({ref})")
            st.json(memo.model_dump())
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


if st.toggle("เปิดบทวิเคราะห์ Equity Analyst หลังคำถามของ Risk"):
    show_research()
