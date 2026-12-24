import asyncio
import json
import sqlite3
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from investment_chamber.agents import equity, research
from investment_chamber.schemas.research import ResearchSuccess
from investment_chamber.workflows import equity_review as review


def meeting(case="resilient", **changes):
    facts = equity.inputs("Q2")
    agent = AsyncMock()
    answer = dict(
        quarter="Q2",
        eps_vs_estimate="above",
        revenue_yoy="up",
        evidence=list(facts),
        follow_up="cash_flow",
        bull_driver="demand",
        bear_driver="segment_dependence",
        margin_case=case,
        challenge="working_capital",
        **{k: v["value"] for k, v in facts.items()},
    )
    agent.run.return_value = SimpleNamespace(text=json.dumps({**answer, **changes}))
    result = asyncio.run(equity.analyze(agent, "Q2", facts, committee=True))
    assert "Q3" not in agent.run.call_args.args[0]
    return result


def test_research(monkeypatch):
    original = research.read

    def only_q2(q):
        assert q == "Q2"
        return original(q)

    monkeypatch.setattr(research, "read", only_q2)
    out = meeting()
    assert isinstance(out, ResearchSuccess)
    assert set(out.sources) == set(out.report.evidence)
    assert set(out.report.forecast.evidence) <= set(out.sources)
    for phrase in ["2.97%", "87.9%", "58.2%", "72.3%", "Risk"]:
        assert phrase in out.report.speech
    assert out.report.forecast.rule == "gt"


def test_invalid_choices():
    for bad in ({"challenge": "buy"}, {"forecast": 100}, {"eps_non_gaap": 1.01}):
        assert meeting(**bad).status == "blocked"


def test_wrong_page(monkeypatch):
    data = research.read("Q2")
    data["facts"]["cash_from_operations"]["ref"] = "bad"
    monkeypatch.setattr(research, "read", lambda q: data)
    with pytest.raises(ValueError, match="cash_from_operations"):
        meeting()


@pytest.mark.parametrize(
    "case,actual,status",
    [("resilient", 72, "miss"), ("pressure", 72, "hit"), ("resilient", 73, "hit")],
)
def test_immutable_and_boundary(case, actual, status, monkeypatch):
    db = sqlite3.connect(":memory:")
    out = meeting(case)
    review.lock(db, out)
    for sql in [
        "UPDATE equity_memo SET body='x'",
        "DELETE FROM equity_memo",
        "INSERT OR REPLACE INTO equity_memo(id,body) VALUES(1,'x')",
    ]:
        with pytest.raises(sqlite3.IntegrityError):
            db.execute(sql)
    with pytest.raises(sqlite3.IntegrityError):
        review.lock(db, out)
    d = review.source("Q3")
    d["facts"]["gross_margin_non_gaap_pct"]["value"] = actual
    monkeypatch.setattr(review, "source", lambda q: d)
    assert review.compare(db)["status"] == status
    db.close()


def test_reveal_only_on_request(tmp_path, monkeypatch):
    from pathlib import Path

    from streamlit.testing.v1 import AppTest

    monkeypatch.chdir(tmp_path)
    Path("runs").mkdir()
    db = sqlite3.connect("runs/equity-Q2.db")
    review.lock(db, meeting())
    db.close()
    app = AppTest.from_file(
        str(Path(__file__).resolve().parents[1] / "app.py"), default_timeout=15
    ).run()
    app.toggle[0].set_value(True).run()
    assert not app.exception and not app.metric
    app.button[-1].click().run()
    assert not app.exception and app.metric[-1].value == "73.6%"
