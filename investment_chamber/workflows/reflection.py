"""NVDA FY26 replay. Deterministic simulation, no LLM or teacher answer key."""

import json
import sqlite3
import sys
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from investment_chamber.database import DB, init

ROOT = Path(__file__).resolve().parents[1]


class Forecast(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, allow_inf_nan=False)
    owner: Literal["Macro", "Quant", "Equity", "Risk", "Fund Manager"]
    metric: str
    unit: Literal["USD_m", "pct", "category"]
    rule: Literal["gt", "interval", "eq"]
    target: list[float] | str
    assumption: str
    refs: list[str] = Field(min_length=1)
    confidence: float | None = Field(default=None, ge=0, le=1)

    @model_validator(mode="after")
    def check(self):
        t = self.target
        if self.rule == "eq":
            if not isinstance(t, str) or not t:
                raise ValueError("Category required")
        elif (
            not isinstance(t, list)
            or len(t) != (2 if self.rule == "interval" else 1)
            or t != sorted(t)
        ):
            raise ValueError("Invalid threshold or interval")
        return self


def source(q):
    d = json.loads((ROOT / "data" / f"{q}.json").read_text(encoding="utf8"))
    if (
        d["id"] != "NVDA-FY26-" + q
        or d["as_of_us_after_release"] != {"Q2": "2025-08-27", "Q3": "2025-11-19"}[q]
    ):
        raise ValueError("Wrong filing or date")
    return d


def lock(db):
    d = source("Q2")
    f = d["facts"]
    mid = f["next_quarter_revenue_guide_mid"]["value"]
    p = f["guide_range_pct"]["value"] / 100
    dc = "data_center_revenue_rounded"
    gm = "gross_margin_non_gaap_pct"

    def add(owner, metric, unit, rule, target, reason, keys, confidence=None):
        row = Forecast(
            owner=owner,
            metric=metric,
            unit=unit,
            rule=rule,
            target=target,
            assumption=reason,
            refs=[f[k]["ref"] for k in keys],
            confidence=confidence,
        )
        db.execute(
            "INSERT INTO forecasts VALUES (?,?,?,?,?,?,?,?,?,?)",
            (
                "Q2-" + owner,
                "Q2",
                owner,
                metric,
                unit,
                rule,
                json.dumps(row.target),
                reason,
                json.dumps(row.refs),
                confidence,
            ),
        )

    db.execute(
        "INSERT INTO meetings(id,as_of,target,chair_decision) VALUES ('Q2',?,'Q3',?)",
        (
            d["as_of_us_after_release"],
            "IC Chair • รับกรอบทีมเป็นมติจำลอง เก็บกรอบบริษัทแยก ห้ามปรับคำคาดหลังเห็นผล",
        ),
    )
    add(
        "Macro",
        dc,
        "USD_m",
        "gt",
        [f[dc]["value"]],
        "คาดรายได้ Data Center เพิ่ม QoQ ใช้เป็นตัวแทนอุปสงค์ของบริษัท",
        [dc],
    )
    add(
        "Quant",
        "revenue",
        "USD_m",
        "interval",
        [round(mid * (1 - p), 2), round(mid * (1 + p), 2)],
        "กรอบอ้างอิงตาม guidance ไม่ใช่คำทำนายอิสระ",
        ["next_quarter_revenue_guide_mid", "guide_range_pct"],
    )
    add(
        "Equity",
        gm,
        "pct",
        "gt",
        [72],
        "คาดอัตรากำไรขั้นต้น non-GAAP ยังสูงกว่า 72% แม้ผลรายการพิเศษเปลี่ยน",
        [gm, "gross_margin_non_gaap_ex_H20_pct"],
    )
    add(
        "Risk",
        "H20_net_effect_disclosure",
        "category",
        "eq",
        "insignificant",
        "คาดบริษัทระบุว่าผลสุทธิ H20 ไม่มีนัยสำคัญ ไม่ตีความเป็นศูนย์",
        ["H20_reserve_release"],
    )
    add(
        "Fund Manager",
        "revenue",
        "USD_m",
        "interval",
        [53000, 55000],
        "กรอบสมมติรอบกึ่งกลาง guidance เชื่อว่ารายได้จะใกล้แผน",
        ["next_quarter_revenue_guide_mid", dc],
        0.75,
    )


def evaluate(rule, target, x):
    if x is None:
        return "pending", None
    if rule == "eq":
        return ("hit" if x == target else "miss"), None
    if type(x) not in (float, int):
        raise ValueError("Invalid numeric value")
    if rule == "gt":
        return ("hit" if x > target[0] else "miss"), round(x - target[0], 4)
    low, high = target
    return ("hit" if low <= x <= high else "miss"), round(x - min(max(x, low), high), 4)


def compare(db):
    meeting = db.execute("SELECT as_of,target FROM meetings WHERE id='Q2'").fetchone()
    if not meeting:
        raise ValueError("Lock Q2 first")
    d = source("Q3")
    if meeting[1] != "Q3" or meeting[0] >= d["as_of_us_after_release"]:
        raise ValueError("Invalid chronology")
    units = {
        "revenue": "USD_m",
        "data_center_revenue_rounded": "USD_m",
        "gross_margin_non_gaap_pct": "pct",
        "H20_net_effect_disclosure": "category",
    }
    for metric, unit in units.items():
        fact = d["facts"].get(metric, {})
        if fact.get("value") is None or not fact.get("ref"):
            continue
        db.execute(
            "INSERT INTO actuals VALUES ('Q3',?,?,?,?,?)",
            (metric, unit, json.dumps(fact["value"]), fact["ref"], d["as_of_us_after_release"]),
        )
    for id_, metric, unit, rule, t in db.execute(
        "SELECT id,metric,unit,rule,target_json FROM forecasts WHERE meeting='Q2'"
    ):
        a = db.execute(
            "SELECT value_json FROM actuals WHERE period='Q3' AND metric=? AND unit=?",
            (metric, unit),
        ).fetchone()
        if not a:
            raise ValueError(f"Pending {metric} • supply missing evidence before retrying")
        status, gap = evaluate(rule, json.loads(t), json.loads(a[0]))
        db.execute("INSERT INTO evaluations VALUES (?,'Q3',?,?,?)", (id_, metric, status, gap))


def reflect(db):
    r = db.execute("SELECT gap FROM evaluations WHERE forecast_id='Q2-Fund Manager'").fetchone()
    if not r:
        raise ValueError("Compare first")
    if r[0] <= 0:
        raise ValueError("This replay lesson applies only to a high-side miss")
    db.execute(
        "INSERT INTO lessons VALUES (?,?,?,?,?)",
        (
            "L1",
            "Q2-Fund Manager",
            f"รายได้จริงสูงกว่าขอบบนของทีม {r[0]:,.0f} ล้านดอลลาร์",
            "อาจประเมิน Data Center ต่ำ แต่กรอบเดิมไม่มีประมาณการแยกธุรกิจ จึงยังพิสูจน์สาเหตุไม่ได้",
            "ให้ Equity แยก Data Center กับรายได้อื่น และ Fund Manager เสนอ Bear/Base/Bull เทียบ guidance",
        ),
    )


def plan(db):
    if not db.execute("SELECT 1 FROM lessons WHERE id='L1'").fetchone():
        raise ValueError("Reflect first")
    d = source("Q3")
    f = d["facts"]
    mid = f["next_quarter_revenue_guide_mid"]["value"]
    other = f["revenue"]["value"] - f["data_center_revenue_rounded"]["value"]
    db.execute(
        "INSERT INTO meetings(id,as_of,target,chair_decision) VALUES ('Q3',?,'Q4',?)",
        (d["as_of_us_after_release"], "IC Chair • ล็อกตัวอย่างสถานการณ์ ยังไม่ประเมิน Q4"),
    )
    for scenario, shock in [("Bear", -0.10), ("Base", 0), ("Bull", 0.10)]:
        dc = round((mid - other) * (1 + shock), 1)
        db.execute(
            "INSERT INTO lesson_usage VALUES ('L1','Q3','Fund Manager',?,?,?,?,?)",
            (
                scenario,
                dc,
                other,
                dc + other,
                f"จำลองรายได้อื่นคงที่เท่า Q3 ใช้ guidance กลาง {mid} เป็นฐาน ปรับเฉพาะ Data Center {shock:+.0%}",
            ),
        )


def report(db):
    db.row_factory = sqlite3.Row
    out = {}
    for table in ["meetings", "forecasts", "actuals", "evaluations", "lessons", "lesson_usage"]:
        out[table] = [dict(row) for row in db.execute("SELECT * FROM " + table)]
    for row in out["forecasts"] + out["actuals"]:
        for k in list(row):
            if k.endswith("_json"):
                row[k[:-5]] = json.loads(row.pop(k))
    return out


if __name__ == "__main__":
    with sqlite3.connect(DB) as db:
        db.execute("PRAGMA foreign_keys=ON")
        init(db)
        cmd = sys.argv[1]
        if cmd == "show":
            print(json.dumps(report(db), ensure_ascii=False, indent=2))
        else:
            {"lock": lock, "compare": compare, "reflect": reflect, "plan": plan}[cmd](db)
            print(cmd, "OK")
