import asyncio
import json

import streamlit as st

from investment_chamber.agents import ROLES
from investment_chamber.room.archive import caption, entries
from investment_chamber.workflows import review
from investment_chamber.workflows import scenarios as sc


def report(saved, n):
    facts = saved["inputs"]
    turns = saved["turns"]
    chair = turns[-1]["output"]
    quant = turns[3]["output"]
    st.caption(f"แบบฝึกย้อนหลัง · ใช้ข้อมูลถึง 19 พ.ย. 2025 · {turns[0]['model']} · หน่วยล้านดอลลาร์")
    if "policy" not in saved:
        st.warning(
            "ผลเดิมมีหลักฐาน H20 วันที่ 20 พ.ย. 2025 หลังวันตัดข้อมูล ห้ามใช้ยืนยันผลย้อนหลัง ณ 19 พ.ย. ดูผลทดสอบแยกที่แท็บตรวจหลักฐาน"
        )
    for col, row in zip(st.columns(3), saved["scenarios"], strict=True):
        col.metric(
            row["case"],
            f"{row['total_usd_m']:,}",
            f"{row['vs_guide_mid_usd_m']:+,} เทียบค่ากลางบริษัท",
            delta_color="off",
        )
    st.markdown(
        f"[กรอบบริษัท]({sc.GUIDE}) · รายได้ {quant['guide_low_usd_m']:,}–{quant['guide_high_usd_m']:,} · ค่ากลาง 65,000 · อัตรากำไรขั้นต้น non-GAAP 75% ± 0.5 จุดเปอร์เซ็นต์"
    )
    st.table(
        [
            {
                "กรณี": r["case"],
                "DC โตจาก Q3": f"{r['dc_growth_pct']:+g}%",
                "Data Center": f"{r['dc_usd_m']:,}",
                "อื่น ๆ โต": f"{r['other_growth_pct']:+g}%",
                "รายได้อื่น": f"{r['other_usd_m']:,}",
                "Margin": f"{r['margin_pct']:g}%",
                "H20 จีนใน DC": f"{r['china_h20_in_dc_usd_m']:,}",
            }
            for r in saved["scenarios"]
        ]
    )
    st.caption(
        "กรณีสมมติ 3 แบบ ไม่มีการกำหนดความน่าจะเป็น · Margin คืออัตรากำไรขั้นต้น non-GAAP · รวมยอด H20 ใน Data Center แล้ว"
    )
    with st.expander("วิธีคิดและข้อจำกัด"):
        st.write(
            f"ฐาน Q3 จาก [CFO หน้า 2]({review.CFO}#page=2) · รายได้รวม {facts['Q3_total_usd_m']:,} ลบ Data Center {facts['Q3_DC_usd_m']:,} เหลือธุรกิจอื่น {facts['Q3_other_usd_m']:,} ล้านดอลลาร์"
        )
        st.write("คูณรายได้แต่ละส่วนด้วย (1 + อัตราเติบโตเทียบไตรมาสก่อน) ปัดเป็นล้านดอลลาร์แล้วบวกกัน")
        st.write(
            f"ถ้าธุรกิจอื่นทรงตัว Data Center ต้องโต {facts['dc_growth_to_reach_guide_if_other_flat_pct']}% เพื่อให้รายได้ถึงค่ากลางบริษัท กติกาแบบฝึกกำหนดให้ Bear ต่ำกว่าและ Bull สูงกว่าค่ากลาง ส่วน Base ทีมเป็นผู้เลือก"
        )
        st.write("ยอด H20 เป็นสมมติฐานย่อยภายใน Data Center การไม่เปิดเผยยอดขายต้องจัดเป็นข้อมูลไม่พอ")
    st.subheader("บทเรียนจาก Q3 ที่เปลี่ยนวิธีคาด Q4")
    st.info(
        "มติประธาน · "
        + (
            "รับข้อเสนอ Fund Manager"
            if chair["decision"] == "approve"
            else "ปรับรายได้ธุรกิจอื่นให้ทรงตัวทั้งสามกรณี"
        )
    )
    st.caption(
        "สรุปจากตัวเลขและมติที่บันทึกไว้ · ดูข้อความดิบของโมเดลในแต่ละบทบาท ข้อสันนิษฐานเรื่องสาเหตุยังไม่ได้รับการยืนยัน"
    )
    notes = {
        "macro": "เกณฑ์เดิมบอกได้เพียงว่ารายได้สูงหรือต่ำกว่าฐาน รอบนี้ระบุอัตราเติบโตแยกตามความเร็วในการส่งมอบ และต้องตรวจว่าลูกค้ารายใหญ่กับองค์กรทั่วไปต่างกันอย่างไร",
        "equity": "ผ่านเกณฑ์ไม่ได้แปลว่ารู้สาเหตุ รอบนี้ประเมินระดับอัตรากำไรโดยใช้กรอบบริษัท และติดตามต้นทุนหน่วยความจำกับสัดส่วนสินค้า",
        "risk": "ตรวจยอดขายแยกจากผลกระทบต่อกำไร ยอดที่น้อยยังถือว่ามีการขาย รอบนี้ตั้งสมมติฐานตามข้อจำกัดในการส่งออก ไม่ใช้เอกสารที่เผยแพร่ภายหลังมาตัดสินว่าตอนตั้งต้นควรรู้อะไร",
        "quant": "กรอบบริษัทใช้เปรียบเทียบได้ แต่ใช้แทนความไม่แน่นอนของทีมไม่ได้ จึงตรวจยอดรวมจากธุรกิจสองส่วนเทียบค่ากลาง",
        "manager": "แยกรายได้อื่นออกจาก Data Center เพื่อทดสอบว่าสมมติฐานส่วนนี้เปลี่ยนยอดรวมเท่าไร ยังไม่มีหลักฐานพอสรุปสาเหตุที่พลาดใน Q3",
        "chair": "ตรวจสมมติฐานทีละส่วนก่อนปิดมติ โดยใช้ช่องตัดสินใจที่บันทึกไว้เป็นหลัก",
    }
    proposed = sc.build(facts, {t["role"]: t["output"] for t in turns})
    for turn in turns:
        role = turn["role"]
        old = turn["review"]
        out = turn["output"]
        with st.container(border=True):
            st.markdown(f"**{turn['step']:02} · {ROLES[role]}**")
            st.caption("Q3 · " + old["forecast"] + " → " + old["actual"] + " · " + old["detail"])
            st.text(notes[role])
            if role == "manager":
                st.caption(
                    "รายได้รวมตามข้อเสนอเดิม · "
                    + " / ".join(f"{r['total_usd_m']:,}" for r in proposed)
                )
            with st.popover("ข้อความดิบจาก Qwen4"):
                st.caption("ข้อความจากโมเดล · ยังไม่ได้ยืนยันเหตุผล")
                if role == "chair":
                    st.text(chair["monitor_th"])
                st.text(out["lesson_th"])
                st.text(out["change_th"])
                if role == "chair" and chair["decision"] == "hold_other_flat":
                    st.warning("คำอธิบายอาจต่างจากมติที่เลือก ตารางใช้รายได้อื่นคงที่ตาม hold_other_flat")
                if role in ("manager", "risk"):
                    st.caption("คำอธิบายสาเหตุเป็นสมมติฐานย้อนหลัง ต้องตรวจหลักฐานเพิ่มเติม")
            for k, label in [
                ("dc_growth_pct", "Data Center โต (%)"),
                ("non_gaap_margin_pct", "Margin (%)"),
                ("china_h20_usd_m", "H20 ในจีน (ล้านดอลลาร์)"),
                ("other_growth_pct", "ข้อเสนอรายได้อื่นโต (%)"),
            ]:
                if k in out:
                    st.write(
                        label
                        + " · "
                        + "  /  ".join(f"{c} {v:g}" for c, v in zip(sc.CASES, out[k], strict=True))
                    )
            if role == "quant":
                st.write(
                    f"65,000 × (1 ± 2%) = {out['guide_low_usd_m']:,}–{out['guide_high_usd_m']:,}"
                )

            with st.popover("คำถามเดิมและหลักฐาน"):
                st.text(turn["question"])
                for name, url in turn["refs"].items():
                    st.markdown(f"[{name}]({url})")
    st.download_button(
        "ดาวน์โหลดบทเรียนและสมมติฐาน Q4",
        json.dumps(saved, ensure_ascii=False, indent=2),
        file_name=f"Q4-{n:03d}.json",
        mime="application/json",
        on_click="ignore",
    )


@st.fragment
def show_scenarios():
    st.subheader("จากบทเรียน Q3 สู่สามกรณีของ Q4 FY2026")
    records = {
        r["number"]: r
        for r in entries()
        if r["meeting_id"] and not r["error"] and review.path(r["meeting_id"]).exists()
    }
    if not records:
        st.info("ตรวจการบ้าน Q3 ให้ครบก่อน")
        return
    n = st.selectbox(
        "เลือกผลประชุม Q3",
        list(records),
        format_func=lambda i: caption(records[i]),
        key="scenario_agenda",
    )
    key = records[n]["meeting_id"]
    if not st.checkbox("เปิดบทเรียนและประมาณการ Q4", key=f"open_q4_{n}"):
        return
    try:
        saved = sc.load(key)
        if saved is None:
            if not st.button("ให้ Qwen4 ประชุมทั้ง 6 คนและบันทึก Q4", key=f"run_q4_{n}"):
                return
            progress = st.empty()

            def update(role, log):
                if role:
                    progress.info(f"{len(log) + 1}/6 · {ROLES[role]} กำลังทบทวน")

            try:
                asyncio.run(sc.run(key, update))
            finally:
                progress.empty()
            saved = sc.load(key)
    except Exception as exc:  # noqa: BLE001
        st.error(f"ยังสรุป Q4 ไม่ได้ ({type(exc).__name__}) ตรวจหลักฐาน Q3 ว่าครบทุกข้อและตรวจ MLX")
        return
    report(saved, n)
