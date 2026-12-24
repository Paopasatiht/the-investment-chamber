"""Q2 research decisions, independent of the scripted committee."""

from typing import Literal

from pydantic import Field

from investment_chamber.schemas.contracts import (
    EquityDraft,
    EquityOut,
    EquitySuccess,
    Message,
    Text,
)


class ResearchDraft(EquityDraft):
    quarter: Literal["Q2"]
    bull_driver: Literal["demand", "adjusted_earnings"]
    bear_driver: Literal["cash_conversion", "segment_dependence"]
    margin_case: Literal["resilient", "pressure"]
    challenge: Literal["working_capital", "customer_mix", "pricing_power"]


class MarginForecast(Message):
    target: Literal["NVDA-FY26-Q3"] = "NVDA-FY26-Q3"
    metric: Literal["gross_margin_non_gaap_pct"] = "gross_margin_non_gaap_pct"
    unit: Literal["pct"] = "pct"
    threshold: Literal[72] = 72
    rule: Literal["gt", "le"]
    assumption: Text
    evidence: list[Text] = Field(min_length=2)


class ResearchReport(EquityOut):
    revenue_driver: Text
    earnings_quality: Text
    competitive_position: Text
    bull_case: Text
    bear_case: Text
    question_for_risk: Text
    forecast: MarginForecast
    invalidate_if: Text
    speech: Text


class ResearchSuccess(EquitySuccess):
    draft: ResearchDraft
    report: ResearchReport
