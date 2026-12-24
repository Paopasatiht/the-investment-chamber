"""Numbered agendas and immutable local snapshots. Reading never calls a model."""

import asyncio
import json
import sqlite3
import time
from contextlib import closing, contextmanager
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import streamlit as st

from investment_chamber.agents import ROLES
from investment_chamber.room import payload, show_group
from investment_chamber.schemas.contracts import ChairOut
from investment_chamber.workflows.equity_review import compare, load_memo
from investment_chamber.workflows.followup import destination
from investment_chamber.workflows.followup import forecast as make_forecast

BANGKOK = ZoneInfo("Asia/Bangkok")


@contextmanager
def database():
    root = Path("runs")
    root.mkdir(exist_ok=True)
    with closing(sqlite3.connect(root / "agendas.sqlite3", timeout=10)) as db, db:
        db.row_factory = sqlite3.Row
        db.execute("""CREATE TABLE IF NOT EXISTS agendas (
            number INTEGER PRIMARY KEY AUTOINCREMENT,
            created REAL NOT NULL, question TEXT NOT NULL,
            meeting_id TEXT UNIQUE, transcript TEXT, error TEXT
        )""")
        yield db


def reserve(question):
    with database() as db:
        return db.execute(
            "INSERT INTO agendas(created,question) VALUES (?,?)", (time.time(), question)
        ).lastrowid


def attach(number, meeting_id):
    """Identify the running meeting before its JSON becomes visible to other tabs."""
    with database() as db:
        db.execute(
            "UPDATE agendas SET meeting_id=? WHERE number=? AND meeting_id IS NULL AND transcript IS NULL",
            (meeting_id, number),
        )


def remember(number, log, error=None):
    meeting_id = log[0]["input"]["context"]["meeting_id"] if log else None
    with database() as db:
        changed = db.execute(
            """UPDATE agendas SET meeting_id=?, transcript=?, error=?
            WHERE number=? AND transcript IS NULL AND (meeting_id IS NULL OR meeting_id=?)""",
            (meeting_id, json.dumps(log, ensure_ascii=False), error, number, meeting_id),
        )
        if not changed.rowcount:
            raise ValueError("Cannot overwrite agenda")


def entries():
    with database() as db:
        known = {row[0] for row in db.execute("SELECT meeting_id FROM agendas")}
        paths = sorted(Path("runs").glob("NVDA-Q2-*/meeting.json"), key=lambda x: x.stat().st_mtime)
        for path in paths:
            if path.parent.name in known:
                continue
            try:
                raw = path.read_text(encoding="utf8")
                log = json.loads(raw)
                ctx = log[0]["input"]["context"]
                if ctx["meeting_id"] != path.parent.name or log[-1]["output_type"] != "ChairOut":
                    continue
                ChairOut.model_validate(log[-1]["output"])
                payload(log)
                db.execute(
                    """INSERT OR IGNORE INTO agendas(created,question,meeting_id,transcript)
                    VALUES(?,?,?,?)""",
                    (path.stat().st_mtime, ctx["question"], ctx["meeting_id"], raw),
                )
            except (ValueError, KeyError, IndexError, TypeError, OSError):
                continue
        return db.execute("SELECT * FROM agendas ORDER BY created DESC, number DESC").fetchall()


def caption(row):
    dt = datetime.fromtimestamp(row["created"], BANGKOK)
    return f"ครั้งที่ {row['number']:03d} · {dt:%d/%m/%Y %H:%M}"


def snapshot(row):
    log = json.loads(row["transcript"] or "[]")
    if row["error"] or not log or log[-1]["output_type"] != "ChairOut":
        return None
    forecast = next((e["research"]["report"]["forecast"] for e in log if "research" in e), None)
    if forecast is None and row["meeting_id"]:
        try:
            path = destination(row["meeting_id"])
            if path.is_file():
                with closing(sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)) as db:
                    forecast = load_memo(db).report.forecast.model_dump()
        except (OSError, sqlite3.Error, ValueError):
            pass
    return log, log[-1]["output"], forecast


def check_homework(row, forecast):
    path = Path("runs") / row["meeting_id"] / "forecast.db"
    if not path.is_file():
        st.caption("ยังไม่มีไฟล์ล็อกคำคาดสำหรับตรวจผลจริง")
        return
    if not st.checkbox("ตรวจการบ้านกับงบ Q3", key=f"homework_{row['number']}"):
        return
    try:
        with closing(sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)) as db:
            if load_memo(db).report.forecast.model_dump() != forecast:
                raise ValueError("Forecast mismatch")
            result = compare(db)
    except (ValueError, sqlite3.Error, OSError):
        st.warning("ตรวจสอบคำคาดที่ล็อกไม่ได้ จึงยังไม่แสดงผล")
        return
    status = "ตรงตามคำคาด" if result["status"] == "hit" else "ต่างจากคำคาด"
    st.write(
        f"ผลจริง {result['actual_pct']}% · {status} · {result['gap_pp']:+.2f} จุดเปอร์เซ็นต์จากเกณฑ์"
    )
    st.caption(result["review"])
    st.markdown(f"[งบ Q3 ของ NVIDIA]({result['source']})")


def summary(row, label):
    from investment_chamber.room.evidence import citations, references
    from investment_chamber.tools.packet import read

    with st.container(border=True):
        st.caption(f"{label} · {caption(row)}")
        st.text(row["question"])
        value = snapshot(row)
        if not value:
            st.warning(row["error"] or "บันทึกโจทย์แล้ว · ยังไม่มีมติ")
            return
        log, vote, forecast = value
        st.markdown("**มติ IC Chair**")
        st.text(vote["claim"])
        st.caption(vote["limitation"])
        for event in log:
            if event["output_type"] == "RiskOut":
                st.text("Risk · " + event["output"]["claim"])
        st.markdown("**การบ้านสำหรับ Q3**")
        if forecast:
            sign = ">" if forecast["rule"] == "gt" else "≤"
            st.text(f"อัตรากำไรขั้นต้น non-GAAP {sign} {forecast['threshold']}%")
            st.caption(forecast["assumption"])
            if not any("research" in e for e in log):
                st.caption("Equity Analyst · ล็อกเพิ่มหลังประชุมจากข้อมูล Q2 ในแบบฝึกย้อนหลัง")
            check_homework(row, forecast)
        else:
            st.caption("รอบนี้ไม่มีคำคาดที่ล็อกไว้")
            if st.button("ให้ Equity คาดและล็อกอัตรากำไร Q3", key=f"predict_{row['number']}"):
                try:
                    with st.spinner("กำลังให้ Qwen4 ประเมินจากข้อมูล Q2"):
                        asyncio.run(make_forecast(log))
                except FileExistsError:
                    st.info("มีคำคาดบันทึกไว้แล้ว")
                except Exception as exc:  # noqa: BLE001
                    st.error(f"ยังล็อกคำคาดไม่ได้ ({type(exc).__name__}) ตรวจ MLX และลองใหม่")
                else:
                    st.rerun(scope="fragment")
        with st.popover("หลักฐานของวาระนี้"):
            for index, (event, ref) in enumerate(zip(log, references(log), strict=True), 1):
                st.markdown(f"**{index} · {event['role']}**")
                if ref["note"]:
                    st.text(ref["note"])
                for item in ref["links"]:
                    st.markdown(
                        f"[{item['source']}]({item['url']}) · {item['label']} {item['value']}"
                    )
            if forecast:
                st.markdown("**คำคาด Equity ที่ล็อกไว้**")
                for item in citations(forecast.get("evidence", []), read("Q2")):
                    st.markdown(
                        f"[{item['source']}]({item['url']}) · {item['label']} {item['value']}"
                    )
        st.text("ติดตาม · " + " / ".join(vote["unresolved"]))


@st.fragment
def show_archive():
    st.subheader("วาระการประชุม")
    st.caption(
        "NVIDIA · Q2 FY2026   /   เวลาไทย   /   การย้อนดูไม่เรียกโมเดล · กดสร้างคำคาดจึงเรียก Qwen4"
    )
    rows = entries()
    if not rows:
        st.info("เมื่อยืนยันโจทย์ครั้งแรก ระบบจะบันทึกวาระที่นี่")
        return
    records = {r["number"]: r for r in rows}

    def describe(n):
        row = records[n]
        tag = " · ยังไม่มีมติ" if not snapshot(row) else ""
        return caption(row) + tag + " · " + row["question"]

    done = [n for n, r in records.items() if snapshot(r)]
    choice = st.selectbox(
        "วาระที่ต้องการดู",
        list(records),
        index=list(records).index(done[0]) if done else 0,
        format_func=describe,
        key=f"agenda_{rows[0]['number']}",
    )
    current = records[choice]
    older = [n for n in list(records)[list(records).index(choice) + 1 :] if n in done]
    if older:
        other = st.selectbox("เทียบกับวาระก่อนหน้า", older, format_func=describe, key=f"prior_{choice}")
        prior = records[other]
        if current["question"] != prior["question"]:
            st.caption("ทั้งสองรอบใช้ข้อความโจทย์ต่างกัน โปรดเทียบขอบเขตก่อนสรุปว่าทีมเปลี่ยนมุมมอง")
        left, right = st.columns(2)
        with left:
            summary(current, "ล่าสุด" if choice == done[0] else "รอบที่เลือก")
        with right:
            summary(prior, "ครั้งก่อน" if other == older[0] else "รอบเทียบ")
        now, previous = snapshot(current), snapshot(prior)
        if now and previous:
            changes = [
                label
                for label, a, b in [
                    ("ข้อความมติ", now[1]["claim"], previous[1]["claim"]),
                    ("ระดับการสนับสนุน", now[1]["verdict"], previous[1]["verdict"]),
                    ("ประเด็นติดตาม", now[1]["unresolved"], previous[1]["unresolved"]),
                    ("คำคาดหรือสมมติฐาน", now[2], previous[2]),
                ]
                if a != b
            ]
            st.info(
                "สิ่งที่ต่างกัน · " + " · ".join(changes) if changes else "มติ ประเด็นติดตาม และคำคาดตรงกัน"
            )
    else:
        summary(current, "รอบที่เลือก")
    result = snapshot(current)
    if result:
        log = result[0]
        st.caption(
            f"ย้อนดูครั้งที่ {choice:03d} · {len({e['role'] for e in log})} คน · {len(log)} ข้อความ"
        )
        show_group(log, f"archive_{choice}")
        for e in log:
            if "research" in e:
                st.caption("สมมติฐานของ " + ROLES[e["role"]] + " ที่ต้องทบทวน")
                st.text(e["research"]["report"]["invalidate_if"])
