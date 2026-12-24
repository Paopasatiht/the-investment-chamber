"""Period-specific snapshots, immutable forecasts and opt-in next-period reviews."""

import json
import sqlite3
from contextlib import closing
from pathlib import Path

from investment_chamber.tools import filings, statements
from investment_chamber.workflows import period_debate as debate
from investment_chamber.workflows import periods as p

DB = Path("runs/rolling.db")


def archive_source(key):
    item = p.catalog()[key]
    facts = p.load(key)
    packet = json.loads((p.ROOT / item["file"]).read_text())
    return {
        "key": key,
        "company": key.rsplit("-", 2)[0],
        "released": item["released"],
        "end": packet["period_end"],
        "ref": facts["revenue"]["ref"],
        "facts": facts,
        "method": "ชุดบทเรียนที่ตรวจไว้",
        "additional": [],
        "provider": "cache",
    }


def source(key, contact="", upload=None, *, online=False, as_of=None):
    local = key in p.catalog()
    if local and not online and upload is None:
        data = archive_source(key)
    else:
        options = {}
        if as_of:
            options["as_of"] = as_of
        if local:
            options["local"] = lambda: archive_source(key)
        data = filings.fetch(key, contact, upload, **options)
    return prepare(data, as_of=as_of)


def prepare(data, *, as_of=None):
    facts = data["facts"]
    # Fix the historical simulation to the first safe day, even when fetched today.
    statements.validate(statements.enrich(data), as_of)
    data["as_of"] = statements.available(data["released"]).isoformat()
    revenue = facts["revenue"]["value"]
    if "revenue_prior_year" in facts:
        facts["growth"] = {
            "value": round((revenue / facts["revenue_prior_year"]["value"] - 1) * 100, 2),
            "ref": data["ref"],
        }
    if "next_quarter_revenue_guide_mid" in facts:
        data["levels"] = p.bounds(facts)
    else:
        data["baseline"] = (
            "Educational stress test: current quarterly revenue x 0.90, 1.00, 1.10. Not guidance."
        )
        data["levels"] = [round(revenue * f, 6) for f in (0.9, 1, 1.1)]
    statements.enrich(data)
    if "growth" in facts:
        current, prior = facts["revenue"], facts["revenue_prior_year"]
        facts["growth"].update(
            inputs=current["inputs"] + prior["inputs"],
            filed=current["filed"],
            accession=current["accession"],
            start=current["start"],
        )
    return statements.validate(data)


def connect():
    DB.parent.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(DB)
    db.executescript("""
    CREATE TABLE IF NOT EXISTS meetings(id INTEGER PRIMARY KEY,period TEXT NOT NULL,target TEXT NOT NULL,body TEXT NOT NULL,stamp TEXT DEFAULT CURRENT_TIMESTAMP);
    CREATE TABLE IF NOT EXISTS reviews(mid INTEGER PRIMARY KEY,body TEXT NOT NULL,stamp TEXT DEFAULT CURRENT_TIMESTAMP);
    """)
    for table in ("meetings", "reviews"):
        pk = "id" if table == "meetings" else "mid"
        db.execute(f"""CREATE TRIGGER IF NOT EXISTS {table}_replace BEFORE INSERT ON {table}
          WHEN EXISTS(SELECT 1 FROM {table} WHERE {pk}=NEW.{pk})
          BEGIN SELECT RAISE(ABORT,'locked'); END""")
        for op in ("UPDATE", "DELETE"):
            db.execute(
                f"CREATE TRIGGER IF NOT EXISTS {table}_{op} BEFORE {op} ON {table} BEGIN SELECT RAISE(ABORT,'locked'); END"
            )
    return db


def choice(log, src):
    proposed = debate.proposal(log) or "defer"
    if proposed == "defer" or log[-1]["output"].get("decision") != "accept":
        return None
    return src["levels"][["lower", "middle", "upper"].index(proposed)]


def save(brief, src, log, lesson=None):
    if log and debate.kind(log[0]) == "Opening":
        debate.validate(log)
    elif tuple(t["role"] for t in log) != p.ORDER:
        raise ValueError("Incomplete meeting")
    if src["key"] != brief.key:
        raise ValueError("Incomplete meeting")
    statements.validate(src)
    if "นำเข้า" in src["method"] or (lesson and lesson != memory(src)):
        raise ValueError("หลักฐานหรือบทเรียนไม่ผ่านการตรวจ")
    target = p.next_key(brief.key)
    forecast = choice(log, src) if "forecast" in brief.topics else None
    body = {
        "brief": brief.model_dump(),
        "source": src,
        "turns": log,
        "lesson": lesson,
        "forecast": forecast,
        "scenarios_usd_m": dict(zip(("Bear", "Base", "Bull"), src["levels"], strict=True))
        if "forecast" in brief.topics
        else None,
        "source_digest": filings.fingerprint(src),
        "target": target,
    }
    with closing(connect()) as db, db:
        return db.execute(
            "INSERT INTO meetings(period,target,body) VALUES(?,?,?)",
            (brief.key, target, json.dumps(body, ensure_ascii=False)),
        ).lastrowid


def records():
    if not DB.exists():
        return {}
    with closing(connect()) as db:
        return {
            i: dict(json.loads(body), review=json.loads(result) if result else None)
            for i, body, result in db.execute(
                "SELECT m.id,m.body,r.body FROM meetings m LEFT JOIN reviews r ON m.id=r.mid ORDER BY m.id DESC"
            )
        }


def check(mid, actual):
    row = records()[mid]
    if row["review"] or row["forecast"] is None:
        raise ValueError("ต้องมีคำคาดที่ล็อกไว้และยังไม่ได้ตรวจ")
    if (
        actual["key"] != row["target"]
        or row["target"] != p.next_key(row["source"]["key"])
        or actual["released"] <= row["source"]["released"]
    ):
        raise ValueError("หุ้น งวด หรือวันประกาศไม่ตรงกับคำคาด")
    if "นำเข้า" in actual["method"] or "นำเข้า" in row["source"]["method"]:
        raise ValueError("ไฟล์นำเข้าที่ยังไม่ตรวจออนไลน์ใช้ดูได้เท่านั้น")
    statements.validate(actual)
    if row.get("source_digest"):
        statements.validate(row["source"])
        if filings.fingerprint(row["source"]) != row["source_digest"] or statements.cutoff(
            row["source"]["as_of"]
        ) >= statements.available(actual["released"]):
            raise ValueError("หลักฐานเดิมเปลี่ยนหรือคำคาดช้าเกินไป")
    value = actual["facts"]["revenue"]["value"]
    diff = round(value - row["forecast"], 6)
    result = {
        "actual": actual,
        "expected": row["forecast"],
        "difference": diff,
        "error_pct": round(abs(diff) / value * 100, 3),
        "direction": "under" if diff > 0 else "over" if diff < 0 else "equal",
        "inside": row["source"]["levels"][0] <= value <= row["source"]["levels"][-1],
    }
    result["lessons"] = lessons(result)
    with closing(connect()) as db, db:
        db.execute(
            "INSERT INTO reviews(mid,body) VALUES(?,?)",
            (mid, json.dumps(result, ensure_ascii=False)),
        )
    return result


def lessons(result):
    direction = {"under": "ต่ำกว่าจริง", "over": "สูงกว่าจริง", "equal": "ตรงกับผลจริง"}[
        result["direction"]
    ]
    context = f"คาด{direction} คลาดเคลื่อน {result['error_pct']}%"
    return {
        role: f"{context} · {action}"
        for role, action in {
            "macro": "ตรวจแนวโน้มรายได้หลายงวดก่อนอธิบายปัจจัยภายนอก",
            "quant": "เทียบความคลาดเคลื่อนกับการใช้รายได้งวดเดิมเป็นฐาน",
            "equity": "ตรวจว่ากำไรและกระแสเงินสดสนับสนุนสมมติฐานรายได้หรือไม่",
            "risk": "ทดสอบกรณีนอกกรอบเพิ่ม"
            if not result["inside"]
            else "อย่าใช้การเข้าเป้าหนึ่งครั้งเพื่อลดกรอบความเสี่ยง",
            "manager": f"ทบทวนฐานที่เลือก {result['expected']:,} ล้านดอลลาร์ก่อนปรับกรณีถัดไป",
            "chair": "ขอหลักฐานจาก Risk ก่อนรับรองสมมติฐานใหม่",
        }.items()
    }


def memory(src):
    for mid, row in records().items():
        r = row["review"]
        if (
            not r
            or row["target"] != src["key"]
            or r["actual"]["released"] > src["released"]
            or r["actual"]["facts"]["revenue"]["value"] != src["facts"]["revenue"]["value"]
        ):
            continue
        return {
            "meeting": mid,
            "period": row["target"],
            "forecast_usd_m": r["expected"],
            "actual_usd_m": r["actual"]["facts"]["revenue"]["value"],
            "direction": r["direction"],
            "abs_error_pct": r["error_pct"],
            "inside_interval": r["inside"],
            "lessons": lessons(r),
            "task": "Recheck the prior miss before choosing a new scenario. Do not extrapolate one error or invent its cause.",
        }
    return None
