import asyncio
import json
import sqlite3
from contextlib import closing
from datetime import datetime
from pathlib import Path

import streamlit as st

from investment_chamber.agents import ROLES
from investment_chamber.workflows import periods as p

EXAMPLES = (
    "NVDA Q4 FY2025 รายได้โตเท่าไร คาดการณ์ไตรมาสถัดไป",
    "NVIDIA ไตรมาสที่ 1 ปี 2026 กำไรต่อหุ้น",
    "NVDA Q2 FY26 ดู Data Center กับอัตรากำไร",
    "NVIDIA Q3 FY2026 สรุปงบและคาดการณ์ไตรมาสถัดไป",
)
METRICS = {
    "revenue": ["revenue", "revenue_prior_year", "growth"],
    "eps": ["eps_gaap", "eps_non_gaap"],
    "margin": ["gross_margin_non_gaap_pct"],
    "dc": ["data_center_revenue_rounded", "data_center_growth_yoy_pct"],
    "net": ["net_income_gaap"],
    "cash": ["cash_from_operations"],
    "forecast": ["next_quarter_revenue_guide_mid", "guide_range_pct"],
}
DB = Path("runs/periods.db")


def save(brief, log):
    DB.parent.mkdir(exist_ok=True)
    data = json.dumps(
        {"brief": brief.model_dump(), "turns": log, "source": p.catalog()[brief.key]},
        ensure_ascii=False,
    )
    with closing(sqlite3.connect(DB)) as db, db:
        db.execute(
            "CREATE TABLE IF NOT EXISTS meetings(id INTEGER PRIMARY KEY, label TEXT, body TEXT)"
        )
        label = f"{brief.key} · {datetime.now():%Y-%m-%d %H:%M}"
        return db.execute("INSERT INTO meetings(label,body) VALUES(?,?)", (label, data)).lastrowid


def archive():
    if not DB.exists():
        return
    with closing(sqlite3.connect(DB)) as db:
        records = dict(db.execute("SELECT id,label FROM meetings ORDER BY id DESC"))
        if not records:
            return
        pick = st.selectbox(
            "เปิดประชุมย้อนหลังตามงวด",
            list(records),
            format_func=lambda i: f"{i} · {records[i]}",
            key="period_history",
        )
        data = json.loads(db.execute("SELECT body FROM meetings WHERE id=?", (pick,)).fetchone()[0])
    b = p.Brief.model_validate(data["brief"])
    if data["source"] != p.catalog().get(b.key):
        st.warning("เวอร์ชันเอกสารเปลี่ยนแล้ว")
        return
    st.text(b.question)
    report(b, data["turns"])


def report(b, log):
    facts = p.load(b.key)
    st.subheader(b.key + " · " + log[0]["model"])
    for k in dict.fromkeys(k for topic in b.topics for k in METRICS[topic]):
        if k not in facts:
            st.warning(p.FIELDS[k] + " · ไม่มีในชุดข้อมูลนี้")
        else:
            f = facts[k]
            st.markdown(f"{p.display(k, f['value'])} · [งบต้นทาง]({f['ref']})")
    if "revenue" in b.topics:
        st.caption("การเติบโต = (รายได้งวดนี้ ÷ รายได้งวดเดียวกันปีก่อน − 1) × 100")
    if "forecast" in b.topics:
        lo, mid, hi = p.bounds(facts)
        proposed = log[-2]["output"]["scenario"]
        choice = {"lower": lo, "middle": mid, "upper": hi, "defer": None}[proposed]
        st.write(f"{p.next_key(b.key)} · กรอบบริษัท {lo:,}–{hi:,} ล้านดอลลาร์")
        if choice is None or log[-1]["output"]["decision"] == "defer":
            st.warning("ทีมขอข้อมูลเพิ่มก่อนเลือกตัวเลข")
        else:
            st.info(f"มติจำลอง · {choice:,} ล้านดอลลาร์ จากการเลือกขอบล่าง ค่ากลาง หรือขอบบนของกรอบบริษัท")
    st.caption("ตัวเลขมาจากเอกสารหรือสูตร ส่วนคำถามของโมเดลยังต้องตรวจหลักฐาน")
    for t in log:
        k = t["output"]["evidence"]
        f = facts[k]
        with st.container(border=True):
            st.markdown(f"**{ROLES[t['role']]}** · [{p.display(k, f['value'])}]({f['ref']})")
            st.text(t["point"])
    st.download_button(
        "เก็บบันทึก JSON",
        json.dumps(log, ensure_ascii=False, indent=2),
        file_name=b.key + ".json",
        key="period_json",
        on_click="ignore",
    )


def show_period():
    st.subheader("อยากให้ทีมเปิดงบงวดไหนครับ?")
    st.caption("ค้นจากงบ NVIDIA ในเครื่อง · ใช้ปีบัญชีของบริษัท · เลือกตัวอย่างแล้วแก้ไขได้")

    def fill(example):
        st.session_state.period_query = example

    cols = st.columns(2)
    for i, s in enumerate(EXAMPLES):
        cols[i % 2].button(s, key=f"period_example_{i}", on_click=fill, args=(s,), width="stretch")
    text = st.text_input(
        "คำถามถึง IC Chair",
        placeholder="เช่น NVDA Q1 FY2026 รายได้โตเท่าไร",
        key="period_query",
        max_chars=500,
    )
    if text.strip():
        try:
            b = p.resolve(text.strip())
            facts = p.load(b.key)
        except ValueError as e:
            st.warning(str(e))
            return
        st.markdown(
            f"**งบต้นทาง · {b.key}**　ประกาศ {p.catalog()[b.key]['released']}　[ตรวจเอกสาร]({facts['revenue']['ref']})"
        )
        st.write(
            "หัวข้อที่ตรวจได้ · "
            + " · ".join(p.FIELDS[METRICS[k][0]] for k in b.topics if METRICS[k][0] in facts)
        )
        if "cash" in b.topics and "cash_from_operations" not in facts:
            st.warning("งวดนี้ไม่มีข้อมูลกระแสเงินสดในชุดที่ตรวจแล้ว")
            if len(b.topics) == 1:
                return
        if "forecast" in b.topics:
            st.write("งวดที่ต้องการคาด · " + p.next_key(b.key))
        if st.button("ยืนยันงวดและเริ่มประชุม 6 Agents", type="primary"):
            status = st.empty()

            def update(role, log):
                if role:
                    status.warning(f"{len(log) + 1}/6 · {ROLES[role]} กำลังอ่าน {b.key}")

            try:
                log = asyncio.run(p.run(b, update))
                save(b, log)
            except Exception as exc:  # noqa: BLE001
                st.error(f"ยังบันทึกผลไม่ได้ ({type(exc).__name__}) ตรวจ Qwen4 และเอกสาร")
                return
            finally:
                status.empty()
            st.session_state.period_result = (b, log)
        result = st.session_state.get("period_result")
        if result and result[0] == b:
            report(*result)
    else:
        st.caption("งวดที่มี · " + " · ".join(p.catalog()))
        if DB.exists() and st.checkbox("ดูประวัติการประชุมตามงวด"):
            archive()
