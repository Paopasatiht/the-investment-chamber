import asyncio
import json
import re
import sqlite3
from contextlib import closing
from datetime import datetime
from pathlib import Path

import streamlit as st

from investment_chamber.agents import ROLES
from investment_chamber.room import conversation, data_first, journal, workspace
from investment_chamber.room.metric_notes import show_notes
from investment_chamber.runtime import CodexError, current_provider
from investment_chamber.tools import filings, statements
from investment_chamber.workflows import period_debate as debate
from investment_chamber.workflows import periods as p
from investment_chamber.workflows import quarter_shelf
from investment_chamber.workflows import rolling as r

EXAMPLES = (
    "NVDA Q4 FY2025 รายได้โตเท่าไร คาดการณ์ไตรมาสถัดไป",
    "Apple Q4 FY2024 รายได้ คาดการณ์ไตรมาสถัดไป",
    "NVDA Q2 FY26 ดู Data Center กับอัตรากำไร",
    "NVIDIA Q3 FY2026 สรุปงบและคาดการณ์ไตรมาสถัดไป",
)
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
    report(b, data["turns"])


def report(b, log, src=None, download_key="period_json", *, show_thread=True):
    if not src:
        src = r.archive_source(b.key)
        if "forecast" in b.topics:
            src["levels"] = p.bounds(src["facts"])
    pred = r.choice(log, src) if "forecast" in b.topics else None
    if show_thread:
        st.html(conversation.thread(b.model_dump(), src, log, finished=True, pred=pred))
        conversation.history_questions(log)
    download(b, log, download_key)


def download(b, log, download_key="period_json"):
    st.download_button(
        "เก็บบันทึก JSON",
        json.dumps(log, ensure_ascii=False, indent=2),
        file_name=b.key + ".json",
        key=download_key,
        on_click="ignore",
    )


def forecast_prompt(key, *, growth=False):
    symbol, year, q = filings.split(key)
    prior = f"Q{q - 1 if q > 1 else 4} FY{year - (q == 1)}"
    topic = "รายได้โตเท่าไรเมื่อเทียบกับปีก่อน และ" if growth else ""
    return f"ใช้ {prior} คาด Q{q} FY{year}", f"{symbol} {prior} {topic}คาดการณ์รายได้ไตรมาสถัดไป"


def provider_help(exc):
    if isinstance(exc, CodexError):
        return str(exc)
    if current_provider() == "local":
        return "ตรวจ Qwen Local และ MLX ที่พอร์ต 8080"
    return "ตรวจการเข้าสู่ระบบ ChatGPT ใน Codex CLI และโควตาที่เหลือ"


def show_period():
    state = st.session_state

    def fill(example):
        state.pop("checked_brief", None)
        if example:
            st.toast("ใส่ร่างคำถามแล้ว • แก้ไขก่อนกดตรวจโจทย์ได้", icon=":material/edit_note:")
        state.period_query = example
        state.draft_question = example
        state.pop("roll_result", None)
        state.pop("fetched", None)
        state.pop("missing_period", None)

    if "period_query" not in state:
        state.period_query = state.get("draft_question", "")
    with st.container(key="agent_panel"):
        team = workspace.TeamPanel()
    shelf_area = st.container()
    composer_area = st.container()
    controls = st.container(horizontal=True, vertical_alignment="center")
    with controls.popover("แหล่งข้อมูล", icon=":material/tune:"):
        st.caption("ส่งอีเมลเป็น User-Agent เฉพาะตอนดึง SEC · ไม่เก็บลงฐานข้อมูลหรือส่งให้โมเดล")
        contact = st.text_input("อีเมลติดต่อสำหรับ SEC", type="password").strip()
        upload = st.file_uploader("SEC Company Facts JSON · ใช้เพื่ออ่านตัวเลขเท่านั้น", type="json")
        contact = filings.email(contact)
        online = st.checkbox("ค้น SEC ก่อนใช้ข้อมูลในเครื่อง", value=bool(contact))
        as_of = (
            st.text_input(
                "จำกัดหลักฐานถึงเวลา ISO 8601 (ไม่บังคับ)", placeholder="2025-02-01T09:00:00+07:00"
            ).strip()
            or None
        )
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
    with shelf_area:
        packet = data_first.show(contact, online, as_of, upload)
    picked = packet["key"] if packet else None
    with composer_area:
        with st.container(key="composer", gap="small"):
            if not state.period_query.strip():
                st.caption(
                    f"ถามทีมเรื่อง {picked} • พิมพ์เฉพาะคำถาม หรือเลือกร่างด้านล่างเพื่อแก้ไข"
                    if picked
                    else "หรือพิมพ์หุ้น ไตรมาส ปีบัญชี และคำถามได้เลย"
                )
            entry, send = st.columns([4.5, 1], vertical_alignment="center")
            text = entry.text_input(
                "คำถามถึง IC Chair",
                placeholder="รายได้โตเท่าไร และไตรมาสหน้าจะเป็นอย่างไร"
                if picked
                else "เช่น NVDA Q2 FY2026 รายได้โตแค่ไหน",
                key="period_query",
                max_chars=500,
                label_visibility="collapsed",
            )
            state.draft_question = text
            submit = send.button("ตรวจโจทย์", key="check_brief", type="primary", width="stretch")
            feedback = st.container()
            if not text.strip():
                with st.container(horizontal=True, key="examples"):
                    examples = (
                        data_first.drafts(packet)
                        if packet
                        else dict(
                            zip(
                                ["คาดรายได้ NVIDIA", "รายได้ Apple", "ดู Data Center", "สรุปงบ NVIDIA"],
                                EXAMPLES,
                                strict=True,
                            )
                        )
                    )
                    for i, (label, s) in enumerate(examples.items()):
                        st.button(
                            label, key=f"period_example_{i}", on_click=fill, args=(s,), help=s
                        )
        text = data_first.scope(text, picked)
        controls = st.container(horizontal=True, vertical_alignment="center")
    signature = (text, picked, online, as_of, upload.file_id if upload else None)
    if state.get("checked_brief") != signature:
        state.pop("checked_brief", None)
    if text.strip():
        controls.button("ถามใหม่", on_click=fill, args=("",), type="tertiary", icon=":material/add:")
    if submit and not text.strip():
        feedback.warning(
            "ยังไม่มีคำถาม • พิมพ์เองหรือเลือกร่างด้านล่าง แล้วกดตรวจโจทย์", icon=":material/edit:"
        )
    if text.strip():
        try:
            if (
                re.search("รอบก่อน|ครั้งก่อน|previous|last", text, re.IGNORECASE)
                and "forecast" in text.lower()
            ):
                if submit:
                    st.toast("ตรวจโจทย์แล้ว • กำลังค้นคำคาดรอบก่อน", icon=":material/history:")
                symbol = p.symbol_for(text.upper())
                for mid, row in r.records().items():
                    if row["forecast"] is not None and filings.split(row["target"])[0] == symbol:
                        if as_of:
                            limit = statements.cutoff(as_of)
                            if statements.available(row["source"]["released"]) > limit:
                                continue
                            if (
                                row["review"]
                                and statements.available(row["review"]["actual"]["released"])
                                > limit
                            ):
                                st.info("ผลจริงยังไม่เผยแพร่ ณ เวลาที่เลือก")
                                return
                        review_item(mid, row, contact, as_of, team=team)
                        return
                st.info("ไม่มีคำคาดที่ล็อกไว้สำหรับ " + symbol)
                return
            resolved = st.session_state.get("resolved_period")
            if resolved and resolved[0] == text:
                keys, b = resolved[1:]
            else:
                try:
                    keys = p.comparison(text)
                    b = None if keys else p.resolve(text.strip(), online=True)
                    candidate = keys[0] if keys else b.key
                    if (
                        candidate != picked
                        and contact
                        and filings.split(candidate)[0] not in filings.KNOWN
                        and not upload
                    ):
                        raise ValueError("ตรวจชื่อบริษัทหรือ ticker กับทะเบียน SEC ก่อนค้นงบ")
                except ValueError:
                    if not contact or not st.button("ค้นชื่อบริษัทจาก SEC"):
                        raise
                    keys = p.comparison(text, contact)
                    b = None if keys else p.resolve(text.strip(), online=True, contact=contact)
                    st.session_state.resolved_period = (text, keys, b)
            if keys:
                if submit:
                    feedback.info(
                        f"อ่านโจทย์ได้แล้ว · {keys[0]} เทียบกับ {keys[1]} · กดเปรียบเทียบงบทางการเพื่อดูตัวเลข",
                        icon=":material/compare_arrows:",
                    )
                if st.button("เปรียบเทียบงบทางการ", type="primary"):
                    try:
                        left, right = [
                            r.source(key, contact, online=online, as_of=as_of) for key in keys
                        ]
                    except ValueError:
                        raise
                    except Exception:  # noqa: BLE001
                        st.error("ยังเปรียบเทียบไม่ได้ ตรวจการเชื่อมต่อและแหล่งข้อมูลของทั้งสองงวด")
                        return
                    for data in (left, right):
                        st.write(data["key"])
                        sources(data)
                    for field, a in left["facts"].items():
                        if field in right["facts"]:
                            other = right["facts"][field]
                            st.write(
                                f"{p.display(field, a['value'])} → {other['value']:,} {other['unit']}"
                            )
                return
        except ValueError as e:
            feedback.warning(f"ยังตรวจไม่ผ่าน · {e}", icon=":material/error_outline:")
            if submit:
                st.toast("แก้คำถามตามคำแนะนำก่อนเริ่มประชุม", icon=":material/edit:")
            return
        if picked and b.key != picked:
            st.info(f"คำถามระบุงบ {b.key} ต่างจากกล่องที่เลือกไว้ ระบบจะค้นตามงวดที่พิมพ์ กรุณาตรวจงบก่อนยืนยัน")
            packet = None
        target = " → " + p.next_key(b.key) if "forecast" in b.topics else ""
        if not submit and "checked_brief" not in state:
            controls.markdown(f"**{b.key}{target}**")
        topics = {
            "revenue": "รายได้",
            "cash": "กระแสเงินสด",
            "eps": "กำไรต่อหุ้น",
            "net": "กำไรสุทธิ",
            "margin": "อัตรากำไร",
            "profit": "กำไรจากธุรกิจ",
            "dc": "Data Center",
            "forecast": "คาดรายได้",
        }
        summary = " · ".join(topics[t] for t in b.topics)
        if submit:
            state.checked_brief = signature
        checked = state.get("checked_brief") == signature
        if not checked:
            feedback.caption("✎  ร่างคำถาม · กดตรวจโจทย์เพื่อยืนยันขอบเขตก่อนส่งให้ทีม")
            controls.caption(summary)
        local = b.key in p.catalog() and not online and upload is None
        token = (b.key, online, as_of, upload.file_id if upload else None)
        forecast = "forecast" in b.topics
        if forecast and not checked:
            st.write(
                f"ทีมจะใช้งบจริง **{journal.period(b.key)}** ของ **{filings.split(b.key)[0]}** เพื่อคาดรายได้ **{journal.period(p.next_key(b.key))}**"
            )
        if state.get("missing_period", (None,))[0] != (token, text):
            state.pop("missing_period", None)
        search = False
        current = state.get("fetched")
        if not current or current[0] != token:
            if packet and checked:
                with st.spinner("ตรวจหลักฐานของงวดที่เลือก"):
                    try:
                        src = quarter_shelf.selected(packet, contact if online else "")
                    except (ValueError, KeyError, TypeError, OSError):
                        feedback.error("ตรวจหลักฐานงวดนี้ไม่ผ่าน กรุณากดดึงงบใหม่")
                        return
                    state.fetched = (token, src)
            if packet and not checked:
                return
            pending = None
            if submit and "missing_period" in state:
                st.toast("ยังไม่พบงบของงวดที่เลือก • ลองเปลี่ยนงวดหรือค้นงบอีกครั้ง", icon=":material/info:")
            if checked and not local and not packet and "missing_period" not in state:
                if submit:
                    st.toast("อ่านโจทย์ได้แล้ว • กดค้นงบทางการเพื่อยืนยันข้อมูล", icon=":material/search:")
                pending = feedback.empty()
                pending.info(
                    f"อ่านโจทย์ได้แล้ว · ต้องค้นงบ {b.key} ก่อนเริ่มประชุม", icon=":material/search:"
                )
            search = not packet and (
                (local and checked) or (not local and st.button("ค้นงบทางการ", type="primary"))
            )
            if search:
                if pending is not None:
                    pending.empty()
                state.checked_brief = signature
                checked = True
                try:
                    state.pop("missing_period", None)
                    with st.spinner("ตรวจวันประกาศและปีบัญชี"):
                        data = r.source(
                            b.key,
                            contact,
                            upload.getvalue() if upload else None,
                            online=online,
                            as_of=as_of,
                        )
                        st.session_state.fetched = (token, data)
                except Exception as exc:  # noqa: BLE001
                    st.session_state.pop("fetched", None)
                    if (
                        type(exc) is ValueError
                        and "ไม่พบรายได้งวดนี้ใน 10-Q หรือ 10-K" in str(exc)
                        and not upload
                    ):
                        state.missing_period = ((token, text), str(exc))
                    else:
                        st.error(
                            str(exc)
                            if type(exc) is ValueError
                            else "อ่านเอกสารไม่สำเร็จ โปรดตรวจไฟล์และการเชื่อมต่อ"
                        )
                        return
            if "missing_period" in state:
                period = journal.period(b.key)
                feedback.warning(
                    f"ยังไม่พบรายได้จริงของ {period} ในเอกสารที่ใช้ได้ ณ เวลาที่เลือก จึงยังไม่เริ่มประชุม"
                )
                if (
                    forecast
                    and set(b.topics) <= {"forecast", "revenue"}
                    and re.search("ถัดไป|ไตรมาสหน้า|next quarter", text, re.IGNORECASE)
                ):
                    label, prompt = forecast_prompt(b.key, growth="revenue" in b.topics)
                    st.write(
                        f"ต้องการคาดรายได้ **{period}** เองใช่ไหม? เลือกใช้งบก่อนหน้าหนึ่งไตรมาส แล้วตรวจคำถามอีกครั้ง"
                    )
                    st.button(
                        label,
                        key="retarget_forecast",
                        on_click=fill,
                        args=(prompt,),
                        type="primary",
                    )
                with st.expander("รายละเอียดการค้นงบ"):
                    st.text(state.missing_period[1])
                return
        current = st.session_state.get("fetched")
        if not current or current[0] != token:
            return
        if not checked:
            return
        src = current[1]
        with st.expander(
            f"ดูงบ · {src['company']} · ประกาศ {src['released']} · {src['method'].replace('ชุดบทเรียน', 'งบในเครื่อง')}"
        ):
            sources(src)
            for k in p.FIELDS:
                if k in src["facts"]:
                    st.write(p.display(k, src["facts"][k]["value"]))
        if "นำเข้า" in src["method"]:
            st.warning("ตรวจรูปแบบไฟล์แล้ว ยังไม่ยืนยันที่มาทางออนไลน์ จึงไม่ใช้ล็อกคำคาด")
            return
        lesson = r.memory(src)
        if lesson:
            st.info(
                f"ใช้ผลตรวจวาระที่ {lesson['meeting']} · คาด {lesson['forecast_usd_m']:,} จริง {lesson['actual_usd_m']:,} ล้านดอลลาร์ · คลาดเคลื่อน {lesson['abs_error_pct']}%"
            )

        result = state.get("roll_result")
        if not result or result[:2] != (b, token):
            if submit or search or state.get("chair_signature") != signature:
                state.pop("chair_agenda", None)
                state.chair_signature = signature
                team.update("chair", [])
                try:
                    with feedback.container(), st.spinner("IC Chair กำลังทวนโจทย์และจัดลำดับผู้พูด…"):
                        state.chair_agenda = asyncio.run(p.intake(b))
                except debate.Clarification as exc:
                    state.chair_note = str(exc)
                except Exception as exc:  # noqa: BLE001
                    team.draw(failed=True)
                    feedback.error(
                        f"IC Chair ยังตรวจโจทย์ไม่ได้ ({type(exc).__name__}) {provider_help(exc)} แล้วกดตรวจโจทย์อีกครั้ง"
                    )
                    state.pop("chair_signature", None)
                    return
                team.update(None, [])
            agenda = state.get("chair_agenda")
            if not agenda:
                feedback.warning("IC Chair ขอข้อมูลเพิ่ม · " + state.chair_note)
                return
            if submit or search:
                st.toast("ตรวจโจทย์ผ่านแล้ว • รอคุณยืนยันเริ่มประชุม", icon=":material/check_circle:")
            ready = feedback.empty()
            with ready.container(), st.container(key="brief_ready"):
                symbol = filings.split(b.key)[0]
                scope = f"{symbol} · {journal.period(b.key)}"
                if forecast:
                    scope += f" → คาดรายได้ {journal.period(p.next_key(b.key))}"
                st.html(
                    f'<div role="status" aria-live="polite" class="tic-verified"><span>✓</span><div><strong>ตรวจโจทย์ผ่านแล้ว</strong><div>{scope}</div></div></div>'
                )
                st.write("**IC Chair**")
                st.text(agenda["output"]["answer_th"])
                st.caption(
                    "ลำดับทีมวิเคราะห์ · "
                    + " → ".join(ROLES[k] for k in agenda["output"]["order"].split("-"))
                )
                st.write("ทีมจะตรวจ " + summary)
                if forecast and src.get("baseline"):
                    st.caption("ไม่มีกรอบจากบริษัท · ใช้กรณีจำลองรายได้งวดนี้ ±10%")
                minimum = st.radio(
                    "จำนวนรอบอภิปรายขั้นต่ำ",
                    tuple(range(1, debate.LIMIT + 1)),
                    index=debate.DEFAULT_ROUNDS - 1,
                    format_func=lambda n: "อัตโนมัติ" if n == 1 else f"{n} รอบ",
                    horizontal=True,
                    key="debate_minimum",
                    help="ประธานทบทวนหลัง Risk ตรวจทุกครั้ง อัตโนมัติให้ทบทวนอย่างน้อยหนึ่งรอบ สูงสุดสามรอบ",
                )
                st.caption("ประธานเลือกคนชี้แจงได้สูงสุด 3 รอบ • ยังไม่ได้เริ่มประชุม")
                start = st.button(
                    "ยืนยันงวดและเริ่มประชุม 6 Agents",
                    type="primary",
                    width="stretch",
                    key="start_reviewed",
                    icon=":material/play_arrow:",
                )
            if not start:
                return
            ready.empty()
            team.start_thread(ready, b, src)
            try:
                with st.spinner("คณะกรรมการกำลังประชุม • รอจนบันทึกแล้วจึงเปลี่ยนแท็บ…", show_time=True):
                    log = asyncio.run(
                        p.run(
                            b,
                            team.update,
                            source=src,
                            lesson=lesson,
                            agenda=agenda,
                            min_rounds=minimum,
                        )
                    )
                    mid = r.save(b, src, log, lesson)
                state.roll_result = (b, token, mid)
                result = state.roll_result
            except Exception as exc:  # noqa: BLE001
                team.draw(failed=True)
                where = (
                    ROLES[team.active]
                    if team.active
                    else (
                        "การบันทึก"
                        if team.turns and debate.kind(team.turns[-1]) == "Close"
                        else "การเชื่อมต่อ"
                    )
                )
                st.error(
                    f"หยุดที่ {where} ({type(exc).__name__}) · ยังไม่มีมติที่บันทึก · {provider_help(exc)}"
                )
                st.button("กลับไปยืนยันงวดอีกครั้ง")
                return
        if submit and result[:2] == (b, token):
            st.toast("วาระนี้มีมติแล้ว • แสดงผลเดิม", icon=":material/check_circle:")
        mid = result[2]
        rows = journal.read_rows(r.DB)
        item = next((m for m in rows if m["mid"] == mid), None)
        if item is None:
            st.warning("ไม่พบวาระที่บันทึกไว้ กรุณาตรวจ Investment Journal")
            return
        team.saved(item["turns"])
        feedback.html(
            conversation.thread(
                item["brief"], item["source"], item["turns"], finished=True, pred=item["forecast"]
            )
        )
        feedback.caption(f"บันทึกวาระ #{mid} ใน Investment Journal แล้ว")
        journal.detail(item, rows, show_thread=False)
        download(b, item["turns"])
    else:
        workspace.recent()
        if DB.exists() and st.checkbox("ดูประวัติการประชุมตามงวด"):
            archive()


def sources(src):
    show_notes(src)
    if src.get("fallback"):
        st.caption("ใช้ " + src["provider"] + " · " + " | ".join(src["fallback"]))
    if src.get("as_of"):
        st.caption("เวลาจำลอง " + src["as_of"])
        with st.expander("ที่มา หน่วย และวิธีคำนวณรายตัว"):
            st.json(src["facts"])
    st.write(
        f"{src['company']} · ประกาศ {src['released']} · {src['method'].replace('ชุดบทเรียน', 'งบในเครื่อง')}"
    )
    st.markdown(
        f"[เอกสารต้นทาง]({src['ref']})"
        + "".join(f" · [อ้างอิง {i}]({url})" for i, url in enumerate(src["additional"], 1))
    )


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
    review_item(mid, rows[mid])


def review_item(mid, item, contact=None, as_of=None, *, team=None):
    src = item["source"]
    sources(src)
    if item["forecast"] is None:
        st.info("วาระนี้ไม่มีคำคาดที่ประธานรับรอง")
    else:
        st.write(f"คำคาดที่ล็อกไว้ · {item['target']} · {item['forecast']:,} ล้านดอลลาร์")
        if not item["review"]:
            email = (
                contact
                if contact is not None
                else st.text_input("อีเมลสำหรับดึง SEC หากจำเป็น", type="password", key="ref_email")
            )
            if st.button("เปิดงบจริงและตรวจคำคาด", key=f"compare_{mid}_{contact is None}"):
                try:
                    actual = r.source(item["target"], email.strip(), online=True, as_of=as_of)
                    r.check(mid, actual)
                    st.rerun()
                except Exception as exc:  # noqa: BLE001
                    st.warning(str(exc) if type(exc) is ValueError else "รอเอกสารที่ยืนยันได้")
        else:
            result = item["review"]
            actual = result["actual"]
            sources(actual)
            for role, lesson in r.lessons(result).items():
                st.write(f"{ROLES[role]} · {lesson}")
            symbol, fy, q = filings.split(item["target"])
            question = f"{symbol} Q{q} FY{fy} คาดการณ์ไตรมาสถัดไป"
            st.caption(f"คำถามสำหรับรอบถัดไป · {question}")
            if actual.get("as_of") and st.button(
                "ประชุม 6 Agents เพื่อคาด " + p.next_key(item["target"]),
                key=f"continue_{mid}_{contact is None}",
            ):
                try:
                    brief = p.Brief(key=item["target"], topics=["forecast"], question=question)
                    memory = r.memory(actual)
                    if not memory or memory["meeting"] != mid:
                        raise ValueError("กรุณาเลือกผลตรวจล่าสุดของงวดนี้")
                    if team is None:
                        team = workspace.TeamPanel()
                    team.start_thread(st.empty(), brief, actual)
                    with st.spinner("ทบทวนผลจริงและกรณี Bear / Base / Bull"):
                        turns = asyncio.run(p.run(brief, team.update, source=actual, lesson=memory))
                        next_id = r.save(brief, actual, turns, memory)
                    team.saved(turns)
                    st.success(f"บันทึกวาระ {next_id} แล้ว")
                    report(brief, turns, actual, download_key=f"next_{next_id}")
                except Exception as exc:  # noqa: BLE001
                    if team is not None:
                        team.draw(failed=True)
                    st.error(str(exc) if type(exc) is ValueError else provider_help(exc))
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
        st.caption("ใช้ผลตรวจจากวาระ " + str(item["lesson"]["meeting"]))
    with st.popover("เปิดรายงานและหลักฐานเดิม" if contact is not None else "ดาวน์โหลดบันทึกเดิม"):
        report(
            p.Brief.model_validate(item["brief"]),
            item["turns"],
            src,
            download_key="review_json" if contact is None else "query_review_json",
            show_thread=contact is not None,
        )
