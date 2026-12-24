"""NVIDIA Group Chat with local Qwen4 and an optional classroom replay."""

import streamlit as st

from investment_chamber.agents import ROLES
from investment_chamber.observability import turn_counts
from investment_chamber.room import archive, show, show_group
from investment_chamber.room.audit_view import show_audit
from investment_chamber.room.guide import show_guide
from investment_chamber.room.lesson import show_lesson
from investment_chamber.room.period_view import reflection, show_period
from investment_chamber.room.review_view import show_review
from investment_chamber.room.scenario_view import show_scenarios
from investment_chamber.room.team_view import show_team
from investment_chamber.tools.packet import calculate
from investment_chamber.workflows.debate import run

st.set_page_config(page_title="The Investment Chamber", layout="wide")


def chair_intake():
    import asyncio

    state = st.session_state
    from investment_chamber.agents.closing import SUGGESTIONS

    dialogue = state.setdefault("dialogue", [])
    review = state.get("review")
    st.subheader("คุยกับ IC Chair ก่อนประชุม")
    st.caption("NVIDIA · Q2 FY2026  /  ประธานจะทวนโจทย์ก่อนส่งให้ Fund Manager และทีม")
    if dialogue and st.button("เริ่มตั้งโจทย์ใหม่"):
        for key in ("dialogue", "review", "group_error", "failed_progress"):
            state.pop(key, None)
        st.rerun()
    with st.container(border=True):
        if not dialogue:
            st.write("อยากให้ทีมตรวจอะไรในงบไตรมาสนี้ครับ?")
            st.caption("เลือกคำถามแนะนำเพื่อใส่ในช่องแชท แก้ข้อความได้ก่อนกดส่ง")

            def preview(question):
                state.brief_draft = question

            columns = st.columns(2)
            for i, question in enumerate(SUGGESTIONS):
                columns[i % 2].button(
                    question,
                    key=f"suggest_{i}",
                    on_click=preview,
                    args=(question,),
                    width="stretch",
                )
        for entry in dialogue:
            speaker, text = next(iter(entry.items()))
            with st.chat_message("user" if speaker == "user" else "assistant"):
                st.caption("คุณ" if speaker == "user" else "IC Chair · Qwen4")
                st.text(text)
        ready = review is not None and review.status == "ready"
        if ready:
            st.write("ผมเข้าใจโจทย์ตรงไหมครับ? ถ้าต้องการแก้ ให้พิมพ์เพิ่มด้านล่าง")
            st.caption("เมื่อยืนยัน ระบบจะบันทึกโจทย์และผลประชุมในเครื่องโดยอัตโนมัติ")
            if st.button("ยืนยันโจทย์และเริ่มประชุม 6 Agents", type="primary"):
                return review
        message = st.chat_input("พิมพ์คำถามหรือขยายความแล้วกด Enter", key="brief_draft", max_chars=800)
        if message and message.strip():
            state.pop("review", None)
            state.pop("group_error", None)
            state.pop("failed_progress", None)
            dialogue.append({"user": message.strip()})
            st.rerun()
        if dialogue and "user" in dialogue[-1]:
            preview_room = st.empty()
            try:
                from investment_chamber.agents.intake import assess

                with preview_room.container():
                    show_group([], "intake_busy", "chair", question="กำลังทวนโจทย์ก่อนส่งงานให้ทีม")
                with st.spinner("IC Chair กำลังทวนโจทย์กับ Qwen4…"):
                    result = asyncio.run(assess(dialogue))
            except Exception as exc:  # noqa: BLE001
                st.error(
                    f"ประธานยังตรวจโจทย์ไม่สำเร็จ ({type(exc).__name__}) ตรวจ MLX พอร์ต 8080 แล้วลองอีกครั้ง ทีมยังไม่ได้รับงาน"
                )
                with preview_room.container():
                    show_group(
                        [], "intake_failed", "chair", failure="ยังทวนโจทย์ไม่สำเร็จ ทีมยังไม่ได้รับงาน"
                    )
                if st.button("ลองทวนโจทย์อีกครั้ง"):
                    st.rerun()
                st.stop()
            state.review = result
            dialogue.append({"chair": result.text})
            st.rerun()
    if "failed_progress" in state:
        progress = state.failed_progress
        show_group(progress["log"], "failed_group", progress["role"], failure=state.group_error)
    else:
        show_group(
            [], "awaiting_group", "chair", waiting=True, question=review.text if review else ""
        )
    st.stop()


def group_room():
    import asyncio
    from uuid import uuid4

    state = st.session_state
    run_id = uuid4().hex
    if "group_result" in state:
        log, folder = state.group_result
        st.caption(f"วาระครั้งที่ {state.agenda_no:03d} · บันทึกแล้ว · เปิดเทียบในแท็บวาระการประชุม")
        st.text(log[0]["input"]["context"]["question"])
        if st.button("ตั้งโจทย์ประชุมใหม่"):
            for key in ("group_result", "dialogue", "review", "group_error", "failed_progress"):
                state.pop(key, None)
            st.rerun()
    else:
        if "group_error" in state:
            st.error(state.group_error)
        intake_panel = st.empty()
        with intake_panel.container():
            review = chair_intake()
        state.agenda_no = archive.reserve(review.confirm(approved=True))
        intake_panel.text(f"วาระครั้งที่ {state.agenda_no:03d} · {review.text}")
        state.pop("failed_progress", None)
        stage = st.empty()
        state.pop("group_result", None)
        state.pop("group_error", None)
        progress = {"role": "chair", "log": []}

        def update(role, log):
            if log and not progress["log"]:
                archive.attach(state.agenda_no, log[0]["input"]["context"]["meeting_id"])
            progress["log"] = list(log)
            if role:
                progress["role"] = role
                with stage.container():
                    show_group(log, f"{run_id}_{len(log)}", role, question=review.text)

        try:
            from investment_chamber.workflows.group import run as discuss

            log, folder = asyncio.run(discuss(review, approved=True, update=update))
            state.group_result = (log, folder)
        except ImportError:
            state.group_error = "ต้องติดตั้งส่วนเสริมก่อนด้วย uv sync --locked --all-extras"
        except Exception as exc:  # noqa: BLE001 - don't send provider traces or prompts to the browser
            state.group_error = f"หยุดที่ {ROLES[progress['role']]} หลังผ่าน {len(progress['log'])} ข้อความ ({type(exc).__name__}) ตรวจ MLX ที่พอร์ต 8080 และลองใหม่ ไม่มีการใช้คำตอบจำลองแทน"
        if "group_error" in state:
            state.failed_progress = progress
            archive.remember(state.agenda_no, progress["log"], state.group_error)
        else:
            archive.remember(state.agenda_no, log)
        st.rerun()
    show_group(log, folder.name)
    if not (folder / "forecast.db").exists():
        st.info(
            "IC Chair · อยากให้ทีมคาดอัตรากำไรขั้นต้น non-GAAP ไตรมาสหน้าด้วยไหมครับ? เลือกสร้างคำคาดในแท็บวาระการประชุมได้เลย"
        )
    st.caption(f"ประชุมครบ {len(log)} ข้อความ · เลือกดูบทพูดหรือ JSON ในแต่ละคิว · การย้อนดูไม่เรียกโมเดลซ้ำ")
    return log, folder


(
    room_tab,
    journal_tab,
    rolling_tab,
    guide_tab,
    archive_tab,
    team_tab,
    review_tab,
    scenario_tab,
    audit_tab,
    lesson_tab,
) = st.tabs(
    [
        "ห้องประชุม",
        "Investment Journal",
        "Reflection ตามงวด",
        "ศัพท์ลงทุนฉบับภาพ",
        "วาระการประชุม",
        "Team Forecast",
        "ตรวจการบ้าน Q3",
        "บทเรียนและ Q4",
        "ตรวจหลักฐาน",
        "สคริปต์และ Prompt",
    ],
    key="main_navigation",
    on_change="rerun",
)
if journal_tab.open:
    from investment_chamber.room.journal import show_journal

    with journal_tab:
        show_journal()
with rolling_tab:
    reflection()
with lesson_tab:
    show_lesson()
with audit_tab:
    show_audit()
with scenario_tab:
    show_scenarios()
with review_tab:
    show_review()
with team_tab:
    show_team()
with archive_tab:
    archive.show_archive()
with guide_tab:
    show_guide()

with room_tab:
    mode = st.segmented_control(
        "รูปแบบประชุม",
        ["ค้นงบตามคำถาม", "บทเรียน Q2 · 6 Agents", "ซ้อมสอน"],
        default="ค้นงบตามคำถาม",
        required=True,
        label_visibility="collapsed",
    )
    if mode == "ค้นงบตามคำถาม":
        show_period()
        st.stop()
    group_mode = mode == "บทเรียน Q2 · 6 Agents"
    if group_mode:
        log, folder = group_room()
        live = False
        records = {"EquityReply": {"db": folder / "forecast.db"}}
    else:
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
            with st.expander(
                f"{event['step']:02} · {ROLES[event['role']]} — {event['output_type']}"
            ):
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
        if path.is_file():
            st.caption("คำคาดจากการประชุมนี้" if current else "บันทึกเดิมจาก CLI แยกจากรอบปัจจุบัน")
        if group_mode and not path.is_file():
            st.info("รอบนี้ Risk เห็นด้วย จึงไม่มีการเรียก Equity รอบสองเพื่อล็อกคำคาด")
            return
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
