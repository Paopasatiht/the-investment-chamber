import asyncio
import json

import streamlit as st

from investment_chamber.agents import ROLES
from investment_chamber.room.archive import caption, entries, snapshot
from investment_chamber.room.evidence import citations
from investment_chamber.tools.packet import read
from investment_chamber.workflows import team


def report(saved):
    turns = saved["turns"]
    chair = turns[-1]["output"]
    st.subheader("มติทีม · NVIDIA Q3 FY2026")
    st.success(f"{chair['claim']} · ความมั่นใจ{team.LEVEL[chair['confidence']]}")
    st.write(chair["reason"])
    st.caption(
        "แบบฝึกย้อนหลังจากข้อมูลถึง 27 ส.ค. 2025 · ระดับความมั่นใจเป็นความเห็นของโมเดล ไม่ใช่ความน่าจะเป็นทางสถิติ"
    )
    for view in chair["team_targets"].values():
        st.write("• " + view["claim"])
    st.caption("ช่วงรายได้นับรวมค่าที่ปลายทั้งสองด้าน · หากไม่มีข้อมูล H20 ที่ชัดเจน ให้ค้างการประเมิน")
    st.divider()
    st.subheader("ตรวจที่มาทีละคน")
    packet = read("Q2")
    for turn in turns:
        role = turn["role"]
        out = turn["output"]
        with st.container(border=True):
            st.markdown(f"**{turn['step']:02}　{ROLES[role]}**")
            st.text(out["claim"])
            st.text(out["reason"])
            if role == "chair":
                st.caption(
                    "กติกาแบบฝึก · ประธานเลือกได้ว่าจะรับช่วงเดิมหรือขยายสองด้านด้วยครึ่งความกว้างของกรอบบริษัท ขนาดที่ขยาย = ค่ากลาง × เปอร์เซ็นต์ที่บริษัทให้"
                )
            if role == "equity":
                st.caption("เกณฑ์ 72% มาจากคำคาด Equity ที่ล็อกใน forecast.db ของวาระนี้")
            if role in ("chair", "manager"):
                st.caption("อ่านคำตอบก่อนหน้าจาก " + " · ".join(ROLES[x] for x in turn["inputs"]))
            if out["confidence"]:
                st.caption("ความมั่นใจ" + team.LEVEL[out["confidence"]] + " · สมมติฐานของทีม")
            else:
                st.caption("กรอบอ้างอิงจากบริษัท")
            for item in citations(turn["facts"], {**packet, "facts": turn["facts"]}):
                st.markdown(f"[{item['source']}]({item['url']})　{item['label']} · {item['value']}")
    st.download_button(
        "ดาวน์โหลดคำคาดและแหล่งอ้างอิง",
        json.dumps(saved, ensure_ascii=False, indent=2),
        file_name=saved["meeting_id"] + "-team.json",
        mime="application/json",
        on_click="ignore",
    )


@st.fragment
def show_team():
    st.subheader("Team Forecast")
    st.caption("6 มุมมอง · ข้อมูล Q2 เท่านั้น · บันทึกแยกจากมติเดิม")
    records = {r["number"]: r for r in entries() if snapshot(r)}
    if not records:
        st.info("จบการประชุม Q2 ก่อนจึงจะสร้างคำคาดของทีมได้")
        return
    n = st.selectbox(
        "เลือกวาระต้นทาง",
        list(records),
        format_func=lambda k: caption(records[k]),
        key=f"team_pick_{max(records)}",
    )
    row = records[n]
    st.text(row["question"])
    log, _, margin = snapshot(row)
    if not margin:
        st.info("เลือกวาระนี้ในแท็บวาระการประชุม แล้วให้ Equity ล็อกคำคาดก่อน")
        return
    saved = team.load(row["meeting_id"])
    if saved is None:
        if st.button("เรียก 6 Agents และล็อกคำคาดทีม", key=f"team_{n}"):
            progress = st.empty()

            def update(role, log):
                if role:
                    progress.info(f"{len(log) + 1}/6 · {ROLES[role]} กำลังประเมิน")

            try:
                saved = asyncio.run(team.run(log, update))
            except Exception as exc:  # noqa: BLE001
                st.error(f"ยังแสดงมติไม่ได้ ({type(exc).__name__}) โปรดตรวจ MLX และบันทึกวาระ")
                return
            finally:
                progress.empty()
            st.rerun(scope="fragment")
    else:
        report(saved)
