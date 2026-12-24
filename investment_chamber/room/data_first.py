"""Choose an issuer and a verified fiscal period before drafting a brief."""

import re

import streamlit as st

from investment_chamber.room import journal
from investment_chamber.tools import filings
from investment_chamber.workflows import periods
from investment_chamber.workflows import quarter_shelf as shelf


def clear_question():
    state = st.session_state
    state.pop("checked_brief", None)
    state.period_query = ""
    state.draft_question = ""
    for key in ("roll_result", "missing_period", "resolved_period", "fetched", "shelf_selected"):
        state.pop(key, None)


def choose(key):
    clear_question()
    st.session_state.shelf_pick = key
    st.toast("เลือก " + key + " แล้ว", icon=":material/check_circle:")


def drafts(data):
    facts = data["facts"]
    result = {"สรุปงบ": "สรุปงบไตรมาสนี้"}
    if "growth" in facts:
        result["รายได้และแนวโน้ม"] = "รายได้โตเท่าไรเมื่อเทียบกับปีก่อน และคาดการณ์รายได้ไตรมาสถัดไป"
    if "net_income_gaap" in facts:
        result["กำไรสุทธิ"] = "กำไรสุทธิและรายได้เป็นอย่างไร"
    if "free_cash_flow" in facts:
        result["กระแสเงินสด"] = "กระแสเงินสดและรายจ่ายลงทุนเป็นอย่างไร"
    result["คาดรายได้ " + journal.period(periods.next_key(data["key"]))] = "คาดการณ์รายได้ไตรมาสถัดไป"
    return result


def scope(text, selected):
    if not selected or not text.strip():
        return text
    if re.search(
        r"Q\s*\d|FY\s*\d|20\d\d|ไตรมาส(?:ที่)?\s*\d|รอบก่อน|ครั้งก่อน|previous|last", text, re.IGNORECASE
    ):
        return text
    if re.search(
        r"คาดการณ์|คาดรายได้|พยากรณ์|ประมาณการ|forecast", text, re.IGNORECASE
    ) and not re.search(r"ถัดไป|ไตรมาสหน้า|next quarter", text, re.IGNORECASE):
        text = text.rstrip() + " ไตรมาสถัดไป"
    symbol = filings.split(selected)[0]
    return f"{symbol} {journal.period(selected)} {text.strip()}"


def show(contact, online, as_of, upload):
    state = st.session_state
    if upload is not None:
        return None
    st.html("""<style>
    .st-key-quarter_strip button{height:auto;min-height:76px;border-radius:12px;line-height:1.55}
    .st-key-quarter_strip button p{font-size:15px}
    .st-key-quarter_strip button[kind=primary]{background:#126653;color:white}
    .st-key-quarter_strip button:disabled{border:1px dashed #b9c6cd}
    .st-key-quarter_strip [data-testid=stColumn]{min-width:0}
    @media(max-width:650px){.st-key-quarter_strip [data-testid=stColumn]{flex:1 1 40%!important;width:45%!important}}
    </style>""")
    with st.container(border=True, key="issuer_shelf"):
        with st.form("issuer_lookup", border=False):
            entry, action = st.columns([3, 1], vertical_alignment="bottom")
            name = entry.text_input(
                "หุ้นที่ต้องการดูงบ",
                value=state.get("shelf_name", "NVDA"),
                max_chars=65,
                placeholder="เช่น NVIDIA หรือ AAPL",
            )
            fetch = action.form_submit_button("ดึงงบ", type="primary", width="stretch")
        if fetch:
            clear_question()
            state.shelf_name = name.strip()
            state.pop("shelf_result", None)
            state.pop("shelf_pick", None)
        name = state.get("shelf_name", "NVDA")
        context = (name, as_of, online)
        if state.get("shelf_context") != context:
            if "shelf_context" in state:
                clear_question()
            state.shelf_context = context
            state.pop("shelf_result", None)
            state.pop("shelf_pick", None)
        if "shelf_result" not in state:
            try:
                symbol = shelf.ticker(name, contact if fetch and online else "")
                rows = {}
                origin = "SEC · สำเนาในเครื่อง"
                error = ""
                if fetch and online:
                    try:
                        with st.spinner(f"ตรวจงบ {symbol} จาก SEC…"):
                            rows = shelf.fetch(symbol, contact, as_of)
                        origin = "SEC · ดึงสำเร็จ"
                    except (ValueError, KeyError, TypeError, OSError) as exc:
                        error = str(exc) if type(exc) is ValueError else "อ่านข้อมูลงบจาก SEC ไม่ได้"
                    if rows:
                        try:
                            shelf.store(rows)
                        except OSError:
                            st.caption("งบรอบนี้ใช้ได้เฉพาะในหน้านี้")
                if not rows:
                    rows = shelf.cached(symbol, as_of)
                state.shelf_result = (symbol, rows, origin, error)
            except (ValueError, KeyError, OSError) as exc:
                st.warning(str(exc) if type(exc) is ValueError else "ตรวจชื่อบริษัทและแหล่งข้อมูลอีกครั้ง")
                return None
        symbol, rows, origin, error = state.shelf_result
        if error:
            st.warning(error)
        if not rows:
            if not online:
                st.caption("เปิดแหล่งข้อมูลแล้วตั้งอีเมลติดต่อ SEC และเลือกค้น SEC เพื่อดึงงบใหม่")
            elif not error:
                st.caption("กดดึงงบเพื่อดูไตรมาสที่มีข้อมูล ก่อนตั้งคำถาม")
            return None
        if fetch and not error:
            st.toast(f"{symbol} • พบงบ {len(rows)} งวด", icon=":material/inventory_2:")
        latest = next(iter(rows))
        title, year_box = st.columns([3, 1], vertical_alignment="center")
        title.markdown(f"**{symbol} · ล่าสุดในชุดนี้ {journal.period(latest)}**")
        title.caption(f"{origin} · {len(rows)} งวด · เลือกปีบัญชีแล้วกดไตรมาส")
        years = list(dict.fromkeys(filings.split(k)[1] for k in rows))
        if fetch:
            state.pop(f"shelf_year_{symbol}_{latest}", None)
        if state.get("shelf_pick") not in rows:
            state.shelf_pick = latest
        year = year_box.selectbox(
            "ปีบัญชี",
            years,
            index=years.index(filings.split(state.shelf_pick)[1]),
            format_func=lambda y: f"FY{y}",
            key=f"shelf_year_{symbol}_{latest}",
            label_visibility="collapsed",
        )
        if filings.split(state.shelf_pick)[1] != year:
            choose(next(k for k in rows if filings.split(k)[1] == year))
        selected = state.shelf_pick
        with st.container(key="quarter_strip"):
            for q, col in enumerate(st.columns(4, gap="small"), 1):
                key = f"{symbol}-FY{year}-Q{q}"
                stamp = "ไม่มีในชุดนี้" if key not in rows else journal.day(rows[key]["released"])
                col.button(
                    f"**Q{q} FY{year}**  \n{stamp}",
                    key=f"pick_{key}",
                    type="primary" if key == selected else "secondary",
                    width="stretch",
                    disabled=key not in rows,
                    on_click=choose,
                    args=(key,),
                )
        packet = rows[selected]
        facts = packet["facts"]
        growth = facts.get("growth", {}).get("value")
        st.markdown(
            f"**{journal.period(selected)} · รายได้ {journal.amount(facts['revenue']['value'])} ล้านดอลลาร์**"
            + (f"　{growth:+.2f}% เทียบปีก่อน" if growth is not None else "")
        )
        st.caption(
            f"สิ้นงวด {journal.day(packet['end'])} · ยื่น {journal.day(packet['released'])} · [เปิดเอกสาร SEC]({packet['ref']})"
        )
        with st.expander("ดูตัวเลขทั้งหมดก่อนถาม"):
            for key, fact in facts.items():
                if key in periods.FIELDS:
                    st.markdown(f"[{periods.display(key, fact['value'])}]({fact['ref']})")
        return packet
