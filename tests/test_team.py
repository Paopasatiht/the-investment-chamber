import asyncio
import json
import sqlite3
from types import SimpleNamespace

import pytest

from investment_chamber.room.evidence import citations, references
from investment_chamber.schemas.research import MarginForecast
from investment_chamber.workflows import team


def test_references():
    packet = team.read("Q2")
    assert len(citations(team.KEYS["chair"], packet)) == len(team.KEYS["chair"])
    assert citations(["invented"], packet) == []
    with pytest.raises(ValueError):
        team.render("quant", team.Benchmark(low=1, high=2), packet["facts"], [], None)
    from investment_chamber.workflows.debate import run

    rows = references(run("Q2", False))
    assert all(r["links"] or r["note"] for r in rows)


def test_team(tmp_path, monkeypatch):
    pytest.importorskip("agent_framework_orchestrations")
    monkeypatch.chdir(tmp_path)
    key = "NVDA-Q2-" + "a" * 32
    path = team.destination(key)
    path.parent.mkdir(parents=True)
    sqlite3.connect(path).close()
    margin = MarginForecast(rule="gt", assumption="Stable mix", evidence=team.KEYS["equity"][:2])
    monkeypatch.setattr(
        team, "load_memo", lambda db: SimpleNamespace(report=SimpleNamespace(forecast=margin))
    )
    log = [
        {
            "input": {"context": {"meeting_id": key, "quarter": "Q2"}},
            "output_type": "ChairOut",
            "output": {"claim": "review"},
        }
    ]
    drafts = [
        {"direction": "up", "confidence": "medium"},
        {"watch": "cost", "confidence": "medium"},
        {"low": 52920, "high": 55080},
        {"china_h20_sales": "no_sales", "confidence": "high"},
        {"low_usd_m": 53000, "high_usd_m": 55000, "driver": "demand", "confidence": "medium"},
        {"decision": "widen", "critical": "margin", "confidence": "medium"},
    ]

    class Fake:
        async def run(self, text, options):
            prompt = json.loads(text)
            i = len(prompt["views"])
            assert list(prompt["facts"]) == team.KEYS[team.ORDER[i]]
            return SimpleNamespace(text=json.dumps(drafts[i]))

    meeting = team.Team(log, "offline", lambda *_: None)
    asyncio.run(meeting.run({r: Fake() for r in team.ORDER}))
    turns = team.load(key)["turns"]
    assert all(t["facts"] for t in turns)
    assert turns[-1]["output"]["target"] == [51920, 56080]
    assert set(turns[-1]["output"]["team_targets"]) == {"macro", "risk", "equity"}
    with pytest.raises(FileExistsError):
        team.Team(log, "offline", lambda *_: None)

    from investment_chamber.workflows import review

    saved = team.load(key)
    actuals = review.results()
    rows = review.score(saved, actuals)
    assert [rows[k]["status"] for k in team.ORDER] == [
        "hit",
        "hit",
        "benchmark",
        "miss",
        "miss",
        "miss",
    ]
    assert rows["macro"]["value"] == 51215
    assert "+1.6" in rows["equity"]["detail"]
    assert "926" in rows["chair"]["detail"]
    for v in [51920, 56080]:
        altered = {**actuals, "revenue": (v, actuals["revenue"][1])}
        assert review.score(saved, altered)["chair"]["status"] == "hit"
    assert review.score(saved, {})["equity"]["status"] == "pending"
    assert (
        review.score(saved, {"H20_china_sales": (50, {"10-Q": review.SEC})})["risk"]["status"]
        == "pending"
    )
    with pytest.raises(ValueError):
        review.score({**saved, "target": "NVDA-FY26-Q4"}, actuals)

    class FakeReview:
        async def run(self, text, options):
            p = json.loads(text)
            statuses = {k: v["status"] for k, v in rows.items()}
            answer = (
                statuses
                if p["role"] == "quant"
                else {"status": statuses[p["role"]], "question_th": "ต้องตรวจอะไรเพิ่ม"}
            )
            return SimpleNamespace(text=json.dumps(answer))

    original = meeting.path.read_bytes()
    session = review.Review(key, "offline", lambda *_: None)
    asyncio.run(session.run({r: FakeReview() for r in review.ORDER}))
    assert review.load(key)["rows"] == rows
    assert original == meeting.path.read_bytes()
    with pytest.raises(ValueError):
        review.Review(key, "offline", lambda *_: None)

    from investment_chamber.workflows import scenarios as sc

    decisions = {
        "macro": {"dc_growth_pct": [10, 15.61, 22]},
        "equity": {"non_gaap_margin_pct": [74.5, 75, 75.5]},
        "risk": {"china_h20_usd_m": [0, 150, 800]},
        "quant": {"guide_low_usd_m": 63700, "guide_high_usd_m": 66300},
        "manager": {"other_growth_pct": [0, 5, 12]},
        "chair": {"decision": "hold_other_flat", "monitor_th": "ตรวจยอดขาย"},
    }

    strict_rows = review.score(saved, review.results(review.RELEASE))
    assert strict_rows["risk"]["status"] == "pending"
    assert strict_rows["risk"]["value"] is None

    class FakeScenario:
        async def run(self, text, options):
            p = json.loads(text)
            role = p["role"]
            assert p["your_Q3_review"] == {
                k: strict_rows[role][k]
                for k in ("metric", "unit", "rule", "target", "value", "status")
            }
            assert "previous_question_not_fact" not in p
            assert "lesson_th" not in text
            if role == "chair":
                assert p["proposed"][1]["total_usd_m"] == 65291
                assert "risk" in p["prior_Q4_proposals"]
            return SimpleNamespace(
                text=json.dumps(
                    {"lesson_th": "บทเรียน", "change_th": "ปรับสมมติฐาน", **decisions[role]}
                )
            )

    previous = review.path(key).read_bytes()
    session = sc.Session(key, "offline", lambda *_: None)
    asyncio.run(session.run({r: FakeScenario() for r in sc.ORDER}))
    locked = sc.load(key)
    assert [v["total_usd_m"] for v in locked["scenarios"]] == [62128, 65001, 68273]
    assert previous == review.path(key).read_bytes()
    assert locked["policy"] == "release_only"
    assert review.NEWS not in json.dumps(locked)
    with sqlite3.connect(sc.path(key)) as db:
        changed = json.loads(db.execute("SELECT body FROM scenarios").fetchone()[0])
        changed["scenarios"][0]["total_usd_m"] += 1
        db.execute("UPDATE scenarios SET body=?", (json.dumps(changed),))
    with pytest.raises(ValueError, match="Snapshot mismatch"):
        sc.load(key)
    with pytest.raises(FileExistsError):
        sc.Session(key, "offline", lambda *_: None)


def test_scenario_checks(tmp_path, monkeypatch):
    from investment_chamber.workflows import scenarios as sc

    monkeypatch.chdir(tmp_path)
    with pytest.raises(ValueError):
        sc.Session("NVDA-Q2-" + "b" * 32, "offline", None)
    with pytest.raises(ValueError):
        sc.validate(
            "macro",
            {"dc_growth_pct": [28, 35, 42]},
            {"dc_growth_to_reach_guide_if_other_flat_pct": 15.61},
        )
    with pytest.raises(ValueError):
        sc.validate("risk", {"china_h20_usd_m": [150, 0, 800]}, {})
    with pytest.raises(ValueError):
        sc.validate(
            "quant",
            {"guide_low_usd_m": 63, "guide_high_usd_m": 66},
            {"Q4_guide_mid_usd_m": 65000, "guide_band_pct": 2},
        )


def test_q3_boundaries(monkeypatch):
    from investment_chamber.workflows import review

    q = team.read("Q3")

    def read(period):
        return q if period == "Q3" else team.read(period)

    monkeypatch.setattr(review, "read", read)
    q.pop("review_evidence")
    assert review.results()["H20_china_sales"] == (None, {})
    assert review.results()[team.DC] == (None, {})
    q["units"] = "USD billions"
    with pytest.raises(ValueError):
        review.results()
    monkeypatch.setattr(review, "read", lambda _: pytest.fail("Q3 before lock"))
    monkeypatch.setattr(team, "load", lambda _: None)
    with pytest.raises(ValueError):
        review.Review("NVDA-Q2-" + "b" * 32, "offline", lambda *_: None)
