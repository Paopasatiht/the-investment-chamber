"""Constrained local model decisions. Arithmetic and source links stay with the host."""

import re
from typing import Literal

from pydantic import Field, field_validator

from investment_chamber.schemas.contracts import Message


class Remark(Message):
    point: str = Field(
        min_length=5,
        description="A single short question in Thai ending in ? No digits, analysis or preamble.",
    )

    @field_validator("point")
    @classmethod
    def check_point(cls, value):
        # Numeric claims must go through the verified fields, never through prose.
        value = value.split("?")[0].strip() + ("?" if "?" in value else "")
        if (
            len(value) > 180
            or not value.endswith("?")
            or re.search("[一-鿿]", value)
            or not re.search("[ก-ฮ]", value)
            or re.search(r"\d|[%$]|https?://", value.replace("H20", ""))
        ):
            raise ValueError("Use a short qualitative Thai sentence without numbers")
        return value


class Opening(Remark):
    order: Literal[
        "macro-quant-equity",
        "macro-equity-quant",
        "quant-macro-equity",
        "quant-equity-macro",
        "equity-macro-quant",
        "equity-quant-macro",
    ]
    focus: Literal["quality", "durability"]


class Delegate(Remark):
    macro: Literal["demand", "exports"]
    quant: Literal["beat", "growth"]
    equity: Literal["cash", "recurring"]


class Sector(Remark):
    driver: Literal["data_center", "exports"]
    evidence: Literal["data_center_growth_yoy_pct", "industry_context"]


class Compute(Remark):
    eps_surprise_pct: float
    revenue_yoy_pct: float
    priority: Literal["eps", "revenue"]


class Recheck(Remark):
    eps_ex_h20: float
    ex_h20_vs_estimate_pct: float
    interpretation: Literal["still_above", "not_above"]


class Proposal(Remark):
    position: Literal["demand_support", "cash_uncertain", "earnings_uncertain"]
    review: Literal["reserve", "sustainability"]


class IndependentReview(Remark):
    stance: Literal["agree", "challenge", "need_data"]
    concern: Literal["reserve", "cash", "concentration"]
    evidence: Literal[
        "eps_non_gaap_ex_H20_after_tax", "cash_from_operations", "data_center_revenue_rounded"
    ]


class Vote(Remark):
    verdict: Literal["partly_supported", "insufficient_evidence"]
    unresolved: Literal["cash", "demand", "pricing"]
    basis: Literal["ex_h20", "limited_evidence"]
