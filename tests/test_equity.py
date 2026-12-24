"""No model server required."""

import asyncio
import json
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from investment_chamber.agents import equity as e


def sample(**changes):
    return json.dumps(
        {
            "quarter": "Q2",
            "eps_non_gaap": 1.05,
            "adjusted_eps_estimate": 1.01,
            "revenue": 46743,
            "revenue_prior_year": 30040,
            "eps_vs_estimate": "above",
            "revenue_yoy": "up",
            "evidence": list(e.KEYS),
            "follow_up": "cash_flow",
            **changes,
        }
    )


@pytest.mark.parametrize(
    "raw,layer",
    [
        ("{", "schema"),
        (sample(revenue="46743"), "schema"),
        (sample(comment="unverified prose"), "schema"),
        (sample(quarter="Q3"), "evidence"),
        (sample(evidence=["fake", *e.KEYS[1:]]), "evidence"),
        (sample(evidence=[e.KEYS[0]] * 4), "evidence"),
        (sample(evidence=list(e.KEYS[:-1])), "evidence"),
        (sample(eps_non_gaap=1.01, adjusted_eps_estimate=1.05), "numerical"),
        (sample(eps_non_gaap=1.08), "numerical"),
        (sample(eps_vs_estimate="below"), "numerical"),
        (sample(revenue_yoy="down"), "numerical"),
        (sample(revenue=46743000), "numerical"),
    ],
)
def test_reject(raw, layer):
    with pytest.raises(e.Rejected) as err:
        e.validate(raw, "Q2", e.inputs("Q2"))
    assert err.value.layer == layer


def test_wrong_page(monkeypatch):
    src = e.packet("Q2", "equity")
    src["facts"]["eps_non_gaap"]["ref"] = src["sources"]["NV"] + "#page=7"
    monkeypatch.setattr(e, "packet", lambda *_: src)
    with pytest.raises(e.Rejected, match="source"):
        e.inputs("Q2")


def test_retry_then_approve():
    fake = AsyncMock()
    fake.run.side_effect = [
        SimpleNamespace(text=sample(eps_vs_estimate="below")),
        SimpleNamespace(text=sample()),
    ]
    result = asyncio.run(e.analyze(fake, "Q2", e.inputs("Q2")))
    assert result.status == "validated"
    assert result.attempts[0].rejected == "numerical"
    assert "+3.96%" in result.report.claim
    assert "Q3" not in fake.run.call_args.args[0]


def test_retry_limit():
    fake = AsyncMock()
    fake.run.return_value = SimpleNamespace(
        text=sample(eps_non_gaap=1.01, adjusted_eps_estimate=1.05)
    )
    result = asyncio.run(e.analyze(fake, "Q2", e.inputs("Q2")))
    assert result.status == "blocked" and not hasattr(result, "report")
    assert fake.run.call_count == 3


def test_decline():
    facts = e.inputs("Q2")
    facts["eps_non_gaap"]["value"] = 0.98
    facts["revenue"]["value"] = 20000
    d = e.validate(
        sample(eps_non_gaap=0.98, revenue=20000, revenue_yoy="down", eps_vs_estimate="below"),
        "Q2",
        facts,
    )
    assert "-2.97%" in e.render(d).claim
    assert "ลดลง" in e.render(d).thesis


def test_six_typed_roles():
    from investment_chamber.agents import ROLES
    from investment_chamber.schemas.contracts import OUTPUT_BY_TASK, Message
    from investment_chamber.workflows.debate import run

    assert {role for role, _ in OUTPUT_BY_TASK} == set(ROLES)
    models = {(role, req.__name__): out for (role, req), out in OUTPUT_BY_TASK.items()}
    for row in run("Q2", True):
        model = models[row["role"], row["input_type"]]
        assert issubclass(model, Message)
        assert model.model_validate(row["output"]).model_dump() == row["output"]
        with pytest.raises(ValueError):
            model.model_validate({**row["output"], "unexpected": "extra"})
