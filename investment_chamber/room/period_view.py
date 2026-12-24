import asyncio
import json
import sqlite3
from contextlib import closing
from datetime import datetime
from pathlib import Path

import streamlit as st

from investment_chamber.agents import ROLES
from investment_chamber.tools import filings
from investment_chamber.workflows import periods as p
from investment_chamber.workflows import rolling as r

EXAMPLES = (
    "NVDA Q4 FY2025 รายได้โตเท่าไร คาดการณ์ไตรมาสถัดไป",
    "Apple Q4 FY2024 รายได้ คาดการณ์ไตรมาสถัดไป",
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


def report(b, log, src=None, download_key="period_json"):
    facts = src["facts"] if src else p.load(b.key)
    st.subheader(b.key + " · " + log[0]["model"])
    for k in dict.fromkeys(k for topic in b.topics for k in METRICS[topic]):
        if k == "gross_margin_non_gaap_pct" and k not in facts and "gross_margin_gaap_pct" in facts:
            k = "gross_margin_gaap_pct"
        if src and src.get("baseline") and k in METRICS["forecast"]:
            continue
        if k not in facts:
            st.warning(p.FIELDS[k] + " · ไม่มีในชุดข้อมูลนี้")
        else:
            f = facts[k]
            st.markdown(f"{p.display(k, f['value'])} · [งบต้นทาง]({f['ref']})")
    if "revenue" in b.topics:
        st.caption("การเติบโต = (รายได้งวดนี้ ÷ รายได้งวดเดียวกันปีก่อน − 1) × 100")
    if "forecast" in b.topics:
        lo, mid, hi = src["levels"] if src else p.bounds(facts)
        proposed = log[-2]["output"]["scenario"]
        choice = {"lower": lo, "middle": mid, "upper": hi, "defer": None}[proposed]
        label = "แบบฝึก ±10% จากรายได้งวดนี้" if src and src.get("baseline") else "กรอบบริษัท"
        st.write(f"{p.next_key(b.key)} · {label} {lo:,}–{hi:,} ล้านดอลลาร์")
        if choice is None or log[-1]["output"]["decision"] == "defer":
            st.warning("ทีมขอข้อมูลเพิ่มก่อนเลือกตัวเลข")
        else:
            st.info(f"มติจำลอง · {choice:,} ล้านดอลลาร์ จากกรอบที่แสดงด้านบน")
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
        key=download_key,
        on_click="ignore",
    )


def show_period():
    st.subheader("อยากให้ทีมเปิดงบงวดไหนครับ?")
    st.caption("ค้นงบสหรัฐตามปีบัญชี · Apple Investor Relations / SEC EDGAR / เอกสารที่เก็บไว้")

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
    with st.popover("การเชื่อมต่อ SEC และไฟล์ Company Facts"):
        st.caption("ส่งอีเมลเป็น User-Agent เฉพาะตอนดึง SEC · ไม่เก็บลงฐานข้อมูลหรือส่งให้โมเดล")
        contact = st.text_input("อีเมลติดต่อสำหรับ SEC", type="password").strip()
        upload = st.file_uploader("SEC Company Facts JSON · ใช้เพื่ออ่านตัวเลขเท่านั้น", type="json")
        online = st.checkbox("ใช้ SEC แทนชุดบทเรียน NVIDIA ในเครื่อง")
        st.caption(
            "SEC EDGAR MCP · ค้นชื่อบริษัทเพื่อดู ticker หรือค้นรายชื่อเอกสารตาม ticker เอกสารล่าสุดยังไม่ถือเป็นงบของไตรมาสที่ถาม"
        )
        query = st.text_input("ชื่อบริษัทหรือ ticker สำหรับ MCP", max_chars=90)
        form = st.selectbox("ค้นผ่าน MCP", ["", "10-Q", "10-K"], format_func=lambda s: s or "ชื่อบริษัท")
        if st.button("ค้นผ่าน SEC EDGAR MCP"):
            try:
                items = filings.mcp_lookup(query, contact, form)
                if items:
                    st.dataframe(items, hide_index=True)
                else:
                    st.info("ไม่พบเอกสาร")
            except ValueError as e:
                st.warning(str(e))
    if text.strip():
        try:
            b = p.resolve(text.strip(), online=True)
        except ValueError as e:
            st.warning(str(e))
            return
        st.markdown(f"**งบต้นทาง · {b.key}**")
        if "forecast" in b.topics:
            st.write("งวดที่ต้องการคาด · " + p.next_key(b.key))
        local = b.key in p.catalog() and not online and upload is None
        token = (b.key, online, upload.file_id if upload else None)
        if local or st.button("ค้นงบทางการ", type="primary"):
            try:
                with st.spinner("ตรวจวันประกาศและปีบัญชี"):
                    data = r.source(
                        b.key, contact, upload.getvalue() if upload else None, online=online
                    )
                    st.session_state.fetched = (token, data)
            except Exception as exc:  # noqa: BLE001
                st.session_state.pop("fetched", None)
                st.error(
                    str(exc)
                    if type(exc) is ValueError
                    else "อ่านเอกสารไม่สำเร็จ โปรดตรวจไฟล์และการเชื่อมต่อ"
                )
                return
        current = st.session_state.get("fetched")
        if not current or current[0] != token:
            return
        src = current[1]
        sources(src)
        for k in ("revenue", "growth", "eps_gaap", "net_income_gaap", "gross_margin_gaap_pct"):
            if k in src["facts"]:
                st.write(p.display(k, src["facts"][k]["value"]))
        if "นำเข้า" in src["method"]:
            st.warning("ตรวจรูปแบบไฟล์แล้ว ยังไม่ยืนยันที่มาทางออนไลน์ จึงไม่ใช้ล็อกคำคาด")
            return
        lesson = r.memory(src)
        if lesson:
            st.info(
                f"ใช้บทเรียนครั้งที่ {lesson['meeting']} · คาด {lesson['forecast_usd_m']:,} จริง {lesson['actual_usd_m']:,} ล้านดอลลาร์ · คลาดเคลื่อน {lesson['abs_error_pct']}%"
            )
        if src.get("baseline") and "forecast" in b.topics:
            st.caption(
                "ไม่มี Guidance ในชุดนี้ กรอบจำลอง = รายได้ล่าสุด −10% / เท่าเดิม / +10% เป็นแบบฝึกที่กำหนดเอง"
            )
        if st.button("ยืนยันงวดและเริ่มประชุม 6 Agents", type="primary"):
            progress = st.empty()

            def update(role, log):
                if role:
                    progress.warning(f"{len(log) + 1}/6 · {ROLES[role]} กำลังอ่าน {b.key}")

            try:
                log = asyncio.run(p.run(b, update, source=src, lesson=lesson))
                mid = r.save(b, src, log, lesson)
                st.session_state.roll_result = (b, token, mid)
            except Exception as exc:  # noqa: BLE001
                st.error(f"บันทึกไม่สำเร็จ ({type(exc).__name__}) ตรวจ Qwen4 และหลักฐาน")
                return
            finally:
                progress.empty()
        result = st.session_state.get("roll_result")
        if result and result[:2] == (b, token):
            item = r.records()[result[2]]
            report(b, item["turns"], item["source"])
    else:
        st.caption("ตัวอย่างงบในเครื่อง · " + " · ".join(p.catalog()))
        if DB.exists() and st.checkbox("ดูประวัติการประชุมตามงวด"):
            archive()


def sources(src):
    st.write(f"{src['company']} · ประกาศ {src['released']} · {src['method']}")
    st.markdown(
        f"[เอกสารต้นทาง]({src['ref']})"
        + "".join(f" · [อ้างอิง {i}]({url})" for i, url in enumerate(src["additional"], 1))
    )


@st.fragment
def reflection():
    st.subheader("Reflection · ตรวจรายได้งวดถัดไป")
    st.caption("เปิดงบจริงเมื่อกดตรวจเท่านั้น · วาระย้อนหลังเป็นแบบฝึก วันที่บันทึกไม่ใช่วันที่พยากรณ์ในอดีต")
    rows = r.records()
    if not rows:
        st.info("เริ่มในห้องประชุมด้วยคำถามที่มีคำว่า คาดการณ์ไตรมาสถัดไป")
        return
    mid = st.selectbox(
        "วาระที่บันทึก",
        sorted(rows, key=lambda i: rows[i]["forecast"] is None),
        format_func=lambda i: f"{i} · {rows[i]['source']['key']} → {rows[i]['target']}",
        key="roll_id",
    )
    item = rows[mid]
    src = item["source"]
    sources(src)
    if item["forecast"] is None:
        st.info("วาระนี้ไม่มีคำคาดที่ประธานรับรอง")
    else:
        st.write(f"คำคาดที่ล็อกไว้ · {item['target']} · {item['forecast']:,} ล้านดอลลาร์")
        if not item["review"]:
            email = st.text_input("อีเมลสำหรับดึง SEC หากจำเป็น", type="password", key="ref_email")
            if st.button("เปิดงบจริงและตรวจคำคาด", key=f"compare_{mid}"):
                try:
                    actual = r.source(
                        item["target"], email.strip(), online=src["method"].startswith("SEC")
                    )
                    r.check(mid, actual)
                    st.rerun(scope="fragment")
                except Exception as exc:  # noqa: BLE001
                    st.warning(str(exc) if type(exc) is ValueError else "รอเอกสารที่ยืนยันได้")
        else:
            result = item["review"]
            actual = result["actual"]
            sources(actual)
            a, b, c = st.columns(3)
            a.metric("รายได้จริง · ล้านดอลลาร์", f"{actual['facts']['revenue']['value']:,}")
            b.metric("จริงลบคาด", f"{result['difference']:+,}")
            c.metric("ความคลาดเคลื่อนสัมบูรณ์", f"{result['error_pct']}%")
            st.info(
                ("อยู่ในกรอบ" if result["inside"] else "อยู่นอกกรอบ")
                + " · การประชุมที่ใช้งบ "
                + item["target"]
                + " จะรับผลตรวจล่าสุดของหุ้นและงวดนี้ โดยไม่สรุปสาเหตุจากตัวเลขเดียว"
            )
    if item["lesson"]:
        st.caption("ใช้บทเรียนจากวาระ " + str(item["lesson"]["meeting"]))
    with st.popover("เปิดรายงานและหลักฐานเดิม"):
        report(
            p.Brief.model_validate(item["brief"]), item["turns"], src, download_key="review_json"
        )
