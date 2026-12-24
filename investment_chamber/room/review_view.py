import asyncio
import json

import streamlit as st

from investment_chamber.agents import ROLES
from investment_chamber.room.archive import caption, entries
from investment_chamber.workflows import review, team


@st.fragment
def show_review():
    st.subheader("ตรวจการบ้าน · NVIDIA Q3 FY2026")
    records = {
        r["number"]: r
        for r in entries()
        if r["meeting_id"] and not r["error"] and team.load(r["meeting_id"])
    }
    if not records:
        st.info("ล็อกคำคาดใน Team Forecast ก่อนเปิดงบไตรมาสถัดไป")
        return
    n = st.selectbox(
        "วาระที่ล็อกคำคาดแล้ว",
        list(records),
        format_func=lambda n: caption(records[n]),
        key="review_agenda",
    )
    key = records[n]["meeting_id"]
    st.caption("แบบฝึกย้อนหลัง · คำคาด ณ 27 ส.ค. 2025 เทียบงวดสิ้นสุด 26 ต.ค. 2025 ประกาศ 19 พ.ย. 2025")
    try:
        if not review.path(key).exists():
            if not st.button("เปิดงบ Q3 และประชุมตรวจการบ้านด้วย Qwen4", key=f"release_{n}"):
                return
            progress = st.empty()

            def update(role, log):
                if role:
                    progress.info(f"{len(log) + 1}/6 · {ROLES[role]} กำลังตรวจ")

            asyncio.run(review.run(key, update))
            progress.empty()
        elif not st.checkbox("แสดงผลประชุมที่บันทึกไว้", key=f"show_review_{n}"):
            st.caption("เปิดดูผลได้ทันทีโดยไม่เรียกโมเดลซ้ำ")
            return
        saved = review.load(key)
    except Exception as exc:  # noqa: BLE001
        st.error(f"เปิดผลไม่ได้ ({type(exc).__name__}) ตรวจวาระ หลักฐาน และการเชื่อมต่อ MLX ก่อนลองใหม่")
        return
    st.caption("ผลตรวจย้อนหลังรวมข่าว H20 วันที่ 20 พ.ย. 2025 หากตัดข้อมูล ณ 19 พ.ย. ข้อนี้ยังประเมินไม่ได้")
    rows = saved["rows"]
    chair = rows["chair"]
    for col, title, val in zip(
        st.columns(3),
        ["กรอบทีม (ล้านดอลลาร์)", "ผลจริง (ล้านดอลลาร์)", "เทียบกรอบทีม"],
        [
            f"{chair['target'][0]:,}–{chair['target'][1]:,}",
            f"{chair['value']:,}" if chair["value"] is not None else "รอข้อมูล",
            review.LABEL[chair["status"]],
        ],
        strict=True,
    ):
        col.metric(title, val)
    st.info(chair["detail"])
    st.caption("ตรวจ 4 คำคาดของทีม · กรอบบริษัทของ Quant และข้อเสนอ Fund Manager แสดงไว้เปรียบเทียบ")
    st.table(
        [
            {
                "บทบาท": ROLES[k],
                "คำคาดจาก Q2": rows[k]["forecast"],
                "ผลจริง Q3": rows[k]["actual"],
                "ผลตรวจ": review.LABEL[rows[k]["status"]],
            }
            for k in ("macro", "equity", "risk", "chair", "manager", "quant")
        ]
    )
    st.subheader("บันทึกการตรวจและหลักฐาน")
    st.caption(
        saved["turns"][0]["model"]
        + " · ระบบคำนวณส่วนต่างตามกติกาเดิมและตรวจคำตอบของโมเดล คำถามของแต่ละคนเป็นข้อสงสัยที่ยังต้องหาหลักฐาน"
    )
    for turn in saved["turns"]:
        role = turn["role"]
        row = rows[role]
        with st.container(border=True):
            st.markdown(f"**{turn['step']:02} · {ROLES[role]} · {review.LABEL[row['status']]}**")
            st.write(row["forecast"] + " → " + row["actual"])
            st.text(row["detail"])
            for name, url in row["refs"].items():
                st.markdown(f"[{name}]({url})")
            st.text(turn["point"])
    st.download_button(
        "ดาวน์โหลดผลตรวจพร้อมแหล่งอ้างอิง",
        json.dumps(saved, ensure_ascii=False, indent=2),
        file_name=f"review-{n:03d}.json",
        mime="application/json",
        on_click="ignore",
    )
