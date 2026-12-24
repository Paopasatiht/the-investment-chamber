"""Read saved committee decisions without calling SEC or the model."""

import json
import sqlite3
from contextlib import closing
from datetime import datetime
from html import escape
from pathlib import Path
from urllib.parse import urlsplit

import streamlit as st

from investment_chamber.agents import ROLES
from investment_chamber.room.metric_notes import show_notes
from investment_chamber.workflows import rolling

SEC_DB = Path("runs/journal-sec.db")
CHECKS = Path("runs/journal-checks.json")
MONTHS = [
    "ม.ค.",
    "ก.พ.",
    "มี.ค.",
    "เม.ย.",
    "พ.ค.",
    "มิ.ย.",
    "ก.ค.",
    "ส.ค.",
    "ก.ย.",
    "ต.ค.",
    "พ.ย.",
    "ธ.ค.",
]
NAMES = {"NVDA": "NVIDIA", "AAPL": "Apple", "MSFT": "Microsoft"}
WATCH = {
    "free_cash_flow": "เปรียบเทียบกระแสเงินสดจากการดำเนินงานกับเงินลงทุน",
    "gross_margin_gaap_pct": "ดูว่าอัตรากำไรขั้นต้นเพิ่มขึ้นหรือลดลง",
    "capex": "เทียบอัตราการเพิ่มเงินลงทุนกับการเติบโตของรายได้",
    "growth": "ตรวจอัตราเติบโตของรายได้เทียบปีก่อน",
    "next_quarter_revenue_guide_mid": "เทียบรายได้จริงกับกรอบที่บริษัทประกาศ",
}
FIELDS = {
    "revenue": "รายได้",
    "gross_profit": "กำไรขั้นต้น",
    "gross_margin_gaap_pct": "GM %",
    "operating_income": "กำไรดำเนินงาน",
    "net_income_gaap": "กำไรสุทธิ",
    "eps_gaap": "EPS",
    "cash_from_operations": "CFO",
    "capex": "CapEx",
    "free_cash_flow": "FCF",
}


def read_rows(path):
    if not path.is_file():
        return []
    result = []
    with closing(sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)) as db:
        for mid, stamp, body, review in db.execute("""
            SELECT m.id,datetime(m.stamp,'+7 hours'),m.body,r.body
            FROM meetings m LEFT JOIN reviews r ON r.mid=m.id
            ORDER BY m.stamp DESC,m.id DESC"""):
            row = json.loads(body)
            row.update(
                mid=mid,
                stamp=stamp,
                ticker=row["source"]["key"].rsplit("-", 2)[0],
                review=json.loads(review) if review else None,
            )
            result.append(row)
    return result


def prior_for(rows, selected):
    for row in rows:
        if (
            row["ticker"] == selected["ticker"]
            and row["target"] == selected["source"]["key"]
            and (row["stamp"], row["mid"]) < (selected["stamp"], selected["mid"])
        ):
            return row
    return None


def day(s):
    d = datetime.fromisoformat(s[:10])
    return f"{d.day} {MONTHS[d.month - 1]} {d.year}"


def period(key):
    _, year, q = key.rsplit("-", 2)
    return f"{q} {year}"


def amount(v):
    return f"{v:,.3f}".rstrip("0").rstrip(".")


def link(label, url):
    if url and urlsplit(url).scheme == "https":
        st.markdown(f"[{label} ↗]({url})")


def compare(expected, actual):
    diff = actual - expected
    st.markdown(
        f"**รายได้จริง{'สูงกว่า' if diff > 0 else 'ต่ำกว่า' if diff < 0 else 'ตรงกับ'}ที่คาด**"
        + (f" {amount(abs(diff))} ล้านดอลลาร์" if diff else "")
    )
    for label, x, color in [("ทีมคาด", expected, "#94aabe"), ("ผลจริง", actual, "#16836e")]:
        width = 100 * x / max(expected, actual)
        st.html(
            f'<div style="display:flex;justify-content:space-between">{label}<b>{amount(x)}</b></div><div style="background:#e8edf1;border-radius:8px;margin:4px 0 10px"><div style="height:9px;border-radius:8px;background:{color};width:{width:.2f}%"></div></div>'
        )
    st.caption(f"ล้านดอลลาร์สหรัฐ · คลาดเคลื่อน {abs(diff) / actual:.2%} ของรายได้จริง")


def chair_panel(m):
    from investment_chamber.workflows import executive, periods

    turns = m["turns"]
    if len(turns) != 6:
        return
    src = m["source"]
    inputs = executive.packet(m["brief"], src, turns)
    stored = turns[-1].get("executive_summary")
    historic = stored is None
    with st.container(border=True):
        st.markdown("### สรุปจาก IC Chair")
        try:
            if historic:
                path = executive.path_for(inputs)
                if not path.exists():
                    st.caption("ไม่มีบันทึกเหตุผลในวาระนี้ มติเดิมยังคงอยู่")
                    if st.button("ให้ประธานสรุปย้อนหลังด้วยโมเดลในเครื่อง", key="draft_" + path.stem):
                        import asyncio

                        from investment_chamber.agents import equity

                        async def create():
                            async with equity.local_client() as (client, _):
                                await executive.retrospect(client, m)

                        try:
                            with st.spinner("กำลังอ่านหลักฐานของวาระเดิม"):
                                asyncio.run(create())
                        except Exception:  # noqa: BLE001
                            st.warning("ยังสรุปไม่ได้ ตรวจโมเดลและหลักฐานเดิมแล้วลองใหม่")
                            return
                        st.rerun()
                    return
                record = json.loads(path.read_text())
                stored = record["summary"]
            note = executive.validate(stored, inputs)
        except (KeyError, ValueError, OSError):
            st.warning("ตรวจหลักฐานของบทสรุปไม่ได้ จึงแสดงเฉพาะมติเดิม")
            return
        if historic:
            origin = (
                "เรียบเรียงจากมติและหลักฐานเดิม" if record.get("reviewed") else "สร้างโดยโมเดลจากวาระเดิม"
            )
            st.caption(f"สรุปย้อนหลัง · {origin} · ไม่ใช่ถ้อยคำที่ประธานบันทึกตอนลงมติ")
        else:
            st.caption("บันทึกตอนปิดประชุม · ข้อวิเคราะห์ของ AI อิงข้อมูลที่ทีมเห็นในรอบนี้")
        proposed = turns[-2]["output"].get("scenario")
        if inputs["outcome"] != "analysis":
            scenario = {"upper": "Bull", "middle": "Base", "lower": "Bear", "defer": "ชะลอ"}.get(
                proposed, "ไม่ระบุ"
            )
            decision = "รับข้อเสนอ" if m["forecast"] is not None else "ยังไม่รับรองตัวเลข"
            st.markdown(f"Fund Manager เสนอ **{scenario}** · IC Chair **{decision}**")
        for title, body, key in [
            ("เหตุผลที่ให้น้ำหนักกับมตินี้", note.reason_th, note.support),
            ("ข้อจำกัดและความเสี่ยง", note.risk_th, note.risk),
            ("สิ่งที่ต้องตรวจใน " + period(m["target"]), note.watch_th, note.watch),
        ]:
            st.markdown("**" + title + "**")
            st.write(body)
            fact = src["facts"][key]
            label = (
                periods.display(key, fact["value"])
                if key in periods.FIELDS
                else f"{key} · {fact['value']} {fact.get('unit', '')}"
            )
            link("หลักฐาน · " + label, fact["ref"])
            if key == "growth" and "revenue_prior_year" in src["facts"]:
                link("เทียบรายได้งวดเดียวกันปีก่อน", src["facts"]["revenue_prior_year"]["ref"])
        if m["forecast"] is not None:
            st.caption(f"จุดตรวจรายได้ {period(m['target'])} · {amount(m['forecast'])} ล้านดอลลาร์สหรัฐ")


def detail(m, rows):
    src = m["source"]
    facts = src["facts"]
    target = period(m["target"])
    pred = m["forecast"]
    chair = m["turns"][-1]["output"]
    accepted = pred is not None
    verdict = (
        f"ทีมคาดรายได้ {target} ที่ {amount(pred)} ล้านดอลลาร์"
        if accepted
        else f"ทีมยังไม่สรุปตัวเลขรายได้ {target}"
        if "forecast" in m["brief"]["topics"]
        else "วาระวิเคราะห์งบ"
    )
    title = f"{NAMES.get(m['ticker'], m['ticker'])} · {period(src['key'])}"
    st.html(f"""<div style="background:#112f40;border-radius:16px;padding:22px;color:#fff">
    <div style="color:#9be3d5;font-weight:600">{escape(title)} · วาระ #{m["mid"]}</div>
    <div style="font-size:1.5rem;line-height:1.4;font-weight:700;margin:8px 0">{escape(verdict)}</div>
    <div style="color:#e0e9ee">รันเมื่อ {day(m["stamp"])} เวลา {m["stamp"][11:]} น. · งบเผยแพร่ {day(src["released"])}</div></div>""")
    st.write("โจทย์ของทีม", m["brief"]["question"])
    chair_panel(m)
    show_notes(src)
    rev = facts["revenue"]["value"]
    growth = facts.get("growth", {}).get("value")
    st.write(
        f"รายได้งวดนี้ **{amount(rev)} ล้านดอลลาร์**"
        + (f" · {growth:+.2f}% เทียบปีก่อน" if growth is not None else "")
    )
    link("เอกสารงบต้นทาง", src.get("ref"))
    left, right = st.columns(2)
    with left.container(border=True):
        st.markdown("#### ครั้งก่อนคาดไว้แค่ไหน")
        prev = prior_for(rows, m)
        if prev:
            st.caption(f"วาระ #{prev['mid']} · {day(prev['stamp'])} · {prev['stamp'][11:]} น.")
        if prev and prev["forecast"] is not None:
            compare(prev["forecast"], rev)
        else:
            st.write(
                "ครั้งก่อนยังไม่มีตัวเลขที่ประธานรับรอง"
                if prev
                else f"ยังไม่มีคำคาดสำหรับ {period(src['key'])} ในชุดนี้"
            )
    with right.container(border=True):
        st.markdown("#### เปิดครั้งหน้า เช็กอะไร")
        if m["review"]:
            st.write("ตรวจผลแล้ว ดูตัวเลขที่บันทึกภายหลังด้านล่าง")
        elif accepted:
            st.write(f"รอตรวจงบ {target} เทียบกับ **{amount(pred)} ล้านดอลลาร์**")
        else:
            st.write("ยังไม่มีตัวเลขที่ล็อกไว้สำหรับวัดความคลาดเคลื่อน")
        st.caption(WATCH.get(chair.get("evidence"), "ติดตามรายได้งวดถัดไปเทียบกับงวดนี้"))
        st.write("ประเด็นจาก IC Chair")
        st.text(m["turns"][-1]["point"])
    if m.get("scenarios_usd_m"):
        with st.container(border=True):
            guide = facts.get("next_quarter_revenue_guide_mid")
            st.markdown("#### กรอบรายได้งวดถัดไป")
            for col, (case, n) in zip(st.columns(3), m["scenarios_usd_m"].items(), strict=True):
                col.metric(case + (" · ทีมเลือก" if n == pred else ""), amount(n))
            if guide:
                link("ล้านดอลลาร์สหรัฐ · กรอบคาดการณ์ของบริษัท", guide["ref"])
            else:
                st.caption("ล้านดอลลาร์สหรัฐ · แบบจำลอง 90% / 100% / 110% ของรายได้งวดนี้")
            if m["target"] == "NVDA-FY2027-Q4":
                st.caption("งวดนี้มี 14 สัปดาห์ สิ้นสุด 31 ม.ค. 2027 · วันสิ้นงวดแยกจากวันประกาศผล")
    if m["review"]:
        with st.container(border=True):
            st.markdown("#### ผลที่บันทึกภายหลัง · " + target)
            actual = m["review"]["actual"]
            compare(pred, actual["facts"]["revenue"]["value"])
            link("งบที่ใช้ตรวจคำคาด", actual.get("ref"))
    with st.expander("คำถามและหลักฐานจากทีม · " + str(len(m["turns"])) + " บทบาท"):
        st.caption("คำถามดิบจากโมเดล อาจมีสมมติฐานที่ยังไม่ได้ยืนยัน")
        for t in m["turns"]:
            o = t["output"]
            st.markdown(
                "**" + ROLES[t["role"]] + "** · " + o.get("scenario", o.get("decision", ""))
            )
            st.text(t["point"])
            key = o.get("evidence")
            f = facts.get(key, {})
            if f:
                link(
                    f"{FIELDS.get(key, key)} · {amount(f['value'])} {f.get('unit', '')}",
                    f.get("ref"),
                )
    with st.expander("ตัวเลขและที่มาของวาระนี้"):
        st.dataframe(
            [
                {
                    "รายการ": FIELDS.get(k, k),
                    "ค่า": amount(v["value"]),
                    "หน่วย": v.get("unit", ""),
                    "วิธี": v.get("method", ""),
                    "ที่มา": v.get("ref"),
                }
                for k, v in facts.items()
            ],
            hide_index=True,
            column_config={"ที่มา": st.column_config.LinkColumn(display_text="เปิดเอกสาร")},
        )


@st.fragment
def show_journal():
    st.subheader("บันทึกมติห้องประชุม")
    st.caption("เวลาไทย · เปิดวาระที่บันทึกแล้วโดยไม่เรียกโมเดลซ้ำ")
    c1, c2, c3, c4 = st.columns(4)
    sources = {"ห้องประชุมหลัก": rolling.DB}
    if SEC_DB.is_file():
        sources = {"รอบทดสอบ SEC": SEC_DB, **sources}
    group = c1.selectbox("ชุดการประชุม", list(sources), key="journal_group")
    try:
        rows = read_rows(sources[group])
    except (sqlite3.Error, ValueError, KeyError):
        st.warning("อ่านประวัติชุดนี้ไม่ได้ โปรดตรวจฐานข้อมูล")
        return
    if not rows:
        st.info("ยังไม่มีวาระในชุดนี้ เริ่มจากห้องประชุม → ค้นงบตามคำถาม")
        return
    symbols = list(dict.fromkeys(m["ticker"] for m in rows))
    sym = c2.selectbox(
        "หุ้น",
        symbols,
        format_func=lambda x: f"{NAMES[x]} · {x}" if x in NAMES else x,
        key=f"journal_stock_{group}",
    )
    matches = [m for m in rows if m["ticker"] == sym]
    days = list(dict.fromkeys(m["stamp"][:10] for m in matches))
    pick = c3.selectbox("วันที่รัน", days, format_func=day, key=f"journal_day_{group}_{sym}")
    runs = {m["mid"]: m for m in matches if m["stamp"][:10] == pick}
    mid = c4.selectbox(
        "รอบที่รัน",
        list(runs),
        format_func=lambda i: (
            f"{runs[i]['stamp'][11:]} · #{i}" + (" ล่าสุด" if i == matches[0]["mid"] else "")
        ),
        key=f"journal_run_{group}_{sym}_{pick}",
    )
    detail(runs[mid], matches)
    with st.expander(f"ประวัติ {sym} · {len(matches)} วาระ"):
        st.dataframe(
            [
                {
                    "วาระ": m["mid"],
                    "เวลาไทย": m["stamp"],
                    "งบ": period(m["source"]["key"]),
                    "งวดเป้าหมาย": period(m["target"]),
                    "รายได้ที่คาด (ล้านดอลลาร์)": amount(m["forecast"])
                    if m["forecast"] is not None
                    else "ไม่ได้ล็อกคำคาด",
                }
                for m in matches
            ],
            hide_index=True,
        )
    if sources[group] == SEC_DB and CHECKS.is_file():
        with st.expander("ตารางตรวจงบ SEC · ชุดตรวจย้อนหลัง 10 งวด"):
            st.caption(
                "ล้านดอลลาร์ ยกเว้น GM (%) และ EPS (ดอลลาร์ต่อหุ้น) · ค่าประมาณกำไรดำเนินงาน IBM แยกจากงบที่บริษัทแจ้ง"
            )
            checks = json.loads(CHECKS.read_text())
            st.dataframe(
                [
                    {
                        "งวด": d["k"],
                        **{v: d["vals"].get(k) for k, v in FIELDS.items()},
                        "ประมาณการ IBM": d["vals"].get("proxy"),
                        "SEC": d["ref"],
                    }
                    for d in checks
                ],
                hide_index=True,
                column_config={"SEC": st.column_config.LinkColumn(display_text="เปิดงบ")},
            )
            st.caption(
                "IBM ใช้กำไรขั้นต้น − SG&A − R&D + รายได้ทรัพย์สินทางปัญญาและงานพัฒนาเฉพาะลูกค้า · FCF = CFO − CapEx โดย NVIDIA รวมสินทรัพย์ไม่มีตัวตน"
            )
            link(
                "EPS Q4 Apple จาก 8-K",
                "https://www.sec.gov/Archives/edgar/data/320193/000032019324000120/a8-kex991q4202409282024.htm",
            )
            link(
                "EPS Q4 AMD จาก 8-K",
                "https://www.sec.gov/Archives/edgar/data/2488/000000248825000009/q42024991.htm",
            )
