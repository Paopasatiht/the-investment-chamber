"""Explicit opt-in audit. No next-quarter reads during initial page rendering."""

import json
import subprocess
import sys

import streamlit as st

from investment_chamber.agents import ROLES
from investment_chamber.room.archive import caption, entries
from investment_chamber.workflows import scenarios as sc


def flags(out):
    # Prioritize human checks; lack of keywords is never evidence of truth.
    text = " ".join(v for k, v in out.items() if k.endswith("_th"))
    issues = []
    if any(
        w in text.lower()
        for w in (
            "เพราะ",
            "เกิดจาก",
            "เนื่องจาก",
            "ทำให้",
            "ส่งผล",
            "เหตุจาก",
            "สาเหตุ",
            "because",
            "caused by",
        )
    ):
        issues.append("อ้างเหตุและผล · ตัวเลขในงบอย่างเดียวพิสูจน์สาเหตุไม่ได้")
    if out.get("decision") == "hold_other_flat" and any(
        w in text.lower() for w in ("กว้างขึ้น", "เพิ่มขึ้น", "เร่งตัว", "ขยาย", "widen", "increase")
    ):
        issues.append("ตรวจถ้อยคำกับมติ · ระบบใช้รายได้อื่นคงที่ทั้งสามกรณี")
    return issues or ["ยังไม่ได้ยืนยันข้อความ · ตรวจเอกสารก่อนอ้างเป็นข้อเท็จจริง"]


@st.fragment
def show_audit():
    st.subheader("ตรวจหลักฐานและข้อมูลข้ามไตรมาส")
    st.caption("ทดสอบแบบฝึก NVIDIA · แยกข้อเท็จจริงในงบ ผลคำนวณ สมมติฐาน และคำอธิบายของโมเดล")
    records = {
        r["number"]: r
        for r in entries()
        if r["meeting_id"] and not r["error"] and sc.path(r["meeting_id"]).exists()
    }
    if not records:
        st.info("เปิดใช้ได้เมื่อมีผลประชุม Q4 ที่บันทึกแล้ว")
        return
    n = st.selectbox(
        "วาระสำหรับทดสอบ", list(records), format_func=lambda i: caption(records[i]), key="audit_pick"
    )
    key = records[n]["meeting_id"]
    st.write("ทดสอบสองครั้งโดยเปลี่ยนไฟล์งบอนาคตและข้อความแทรกในประวัติ ใช้คำตอบเดิมเพื่อให้เทียบคำสั่งได้ตรงกัน")
    if not st.button("ตรวจวาระนี้โดยไม่เรียกโมเดล", key=f"audit_run_{n}"):
        return
    try:
        with st.spinner("เปิดฐานข้อมูลใหม่ ตรวจสูตร และเล่นซ้ำในพื้นที่ชั่วคราว"):
            result = subprocess.run(
                [sys.executable, "-m", "investment_chamber.workflows.audit", key],
                capture_output=True,
                text=True,
                check=True,
                timeout=90,
            )
            report = json.loads(result.stdout)
            saved = sc.load(key)
    except (subprocess.SubprocessError, ValueError, OSError, KeyError):
        st.error("ตรวจไม่ผ่าน · ตรวจเวอร์ชันชุดข้อมูล แหล่งอ้างอิง ผลคำนวณ และไฟล์วาระ ห้ามใช้ผลนี้ยืนยันคำคาด")
        return
    if "policy" not in saved:
        st.warning(
            "พบหลักฐานเกินวันตัดข้อมูลในวาระเดิม · ข่าว SCMP วันที่ 20 พ.ย. ถูกใช้กับข้อมูลถึง 19 พ.ย. 2025 รอบทดสอบแยกยอด H20 เป็น ‘ยังประเมินไม่ได้’ และตรึงคำตอบเดิมเพื่อตรวจเฉพาะการส่งข้อมูล"
        )
        st.markdown(f"[ตรวจวันที่ข่าว SCMP]({sc.review.NEWS})")
    cols = st.columns(2)
    for col, q, title in zip(cols, ("Q2", "Q3"), ("ใช้ Q2 คาด Q3", "ใช้ Q3 คาด Q4"), strict=True):
        col.metric(title, f"{report[q]['identical_inputs']} / 6 คำสั่งตรงกัน")
    st.success("สูตรและหลักฐานที่บันทึกไว้ตรงกับการคำนวณซ้ำ · ผลทดสอบนี้ใช้โค้ดปัจจุบัน")
    st.caption("การทดสอบนี้ไม่ตรวจความจำจากการฝึกโมเดล และไม่สามารถกู้คำสั่งต้นฉบับที่ไม่ได้บันทึกไว้")
    live_file = sc.path(key).with_name("audit-live.json")
    if live_file.exists():
        try:
            live = json.loads(live_file.read_text())
            if (
                live["meeting_id"] == key
                and all(
                    live[q]["sha256"] == report[q]["sha256"] and live[q]["live_turns"] == 6
                    for q in ("Q2", "Q3")
                )
                and live["Q3"]["risk_status"] == "pending"
            ):
                st.subheader("ผลทดสอบแยกด้วย Qwen4 · บันทึกไว้แล้ว")
                st.caption(
                    "ใช้คำคาดเดิมตอนตรวจ Q3 และให้ H20 เป็นข้อมูลรอยืนยัน ณ 19 พ.ย. · ตัวเลขนี้ไม่เขียนทับมติเดิม"
                )
                st.table(
                    [
                        {
                            "กรณี": r["case"],
                            "วาระเดิม (ล้านดอลลาร์)": r["total_usd_m"],
                            "ทดสอบใหม่ (ล้านดอลลาร์)": v,
                        }
                        for r, v in zip(saved["scenarios"], live["Q3"]["totals"], strict=True)
                    ]
                )
                st.caption("รอบใหม่เปลี่ยนทั้งข้อมูลและคำสั่ง จึงแยกผลจากข่าว H20 เพียงอย่างเดียวไม่ได้")
                report["recorded_live"] = live
        except (ValueError, TypeError, KeyError):
            st.warning("ไม่สามารถตรวจรายงานทดสอบสดได้")
    st.subheader("ตรวจเหตุผลที่โมเดลเสนอ")
    st.write(
        "ทุกข้อความด้านล่างเป็นคำอธิบายที่ยังไม่ได้ยืนยัน ระบบค้นคำเพื่อช่วยชี้จุดตรวจ และกันข้อความเหล่านี้ออกจากข้อมูลคำนวณของ Agent ถัดไป"
    )
    for t in saved["turns"]:
        o = t["output"]
        row = t["review"]
        with st.expander(
            ROLES[t["role"]] + " · " + flags(o)[0].split(" · ")[0],
            expanded=t["role"] in ("manager", "chair"),
        ):
            st.caption("ผลตรวจเดิมรวมข่าว 20 พ.ย. · " + row["actual"] + " · " + row["detail"])
            for label, url in row["refs"].items():
                st.markdown(f"[{label}]({url})")
            st.text(o["lesson_th"])
            st.text(o["change_th"])
            for issue in flags(o):
                st.warning(issue)
    st.download_button(
        "ดาวน์โหลดผลเทียบคำสั่ง",
        json.dumps(report, indent=2),
        file_name=f"audit-{n:03d}.json",
        mime="application/json",
        on_click="ignore",
    )
