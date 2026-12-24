"""Typed messages for one NVIDIA meeting. Routing belongs to the host."""

from typing import Annotated, Literal, get_args

from pydantic import BaseModel, ConfigDict, Field, model_validator

Text = Annotated[str, Field(min_length=1)]


class Message(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, allow_inf_nan=False)


class Fact(Message):
    value: float | str
    ref: Text


class Context(Message):
    meeting_id: Text
    quarter: Literal["Q2", "Q3"]
    question: Text
    previous_review_question: str

    @model_validator(mode="after")
    def check_round(self):
        if self.quarter == "Q2" and self.previous_review_question:
            raise ValueError("No prior feedback for the first meeting")
        return self


class Brief(Message):
    context: Context
    task: Text
    facts: dict[str, Fact]


class Finding(Message):
    claim: Text
    evidence: list[Text] = Field(min_length=1)
    limitation: Text


class ChairIn(Message):
    context: Context


class Agenda(Message):
    manager_task: Text
    risk_task: Text


class ManagerIn(Brief):
    pass


class Assignments(Message):
    macro: Text
    quant: Text
    equity: Text


class MacroIn(Brief):
    pass


class MacroOut(Finding):
    industry_driver: Text


class QuantIn(Brief):
    mode: Literal["baseline", "check_h20"]


class QuantOut(Finding):
    eps_beat_usd: float
    eps_surprise_pct: float
    revenue_yoy_pct: float
    ex_h20_vs_estimate_pct: float | None


class EquityIn(Brief):
    pass


class EquityOut(Finding):
    thesis: Text


class SynthesisIn(Message):
    context: Context
    macro: MacroOut
    quant: QuantOut
    equity: EquityOut


class ManagerOut(Finding):
    open_question: Text


class RiskIn(Brief):
    proposal: ManagerOut


class RiskOut(Finding):
    stance: Literal["agree", "challenge", "need_data"]
    question: Text | None

    @model_validator(mode="after")
    def check_question(self):
        if (self.stance == "agree") != (self.question is None):
            raise ValueError("Only agreement skips follow-up")
        return self


class ReplyIn(Message):
    context: Context
    original: EquityOut
    risk: RiskOut
    check: QuantOut | None


class EquityReply(Finding):
    action: Literal["maintain", "revise", "defer"]


class DecisionIn(Message):
    context: Context
    proposal: ManagerOut
    risk: RiskOut
    quant: QuantOut
    reply: EquityReply | None
    cited_facts: dict[str, Fact]

    @model_validator(mode="after")
    def check_reply(self):
        if self.risk.stance != "agree" and not self.reply:
            raise ValueError("Unanswered risk question")
        return self


class ChairOut(Finding):
    verdict: Literal["supported", "partly_supported", "insufficient_evidence"]
    unresolved: list[Text]


EvidenceKey = Literal["eps_non_gaap", "adjusted_eps_estimate", "revenue", "revenue_prior_year"]
EQUITY_KEYS = get_args(EvidenceKey)


class EquityDraft(Message):
    quarter: Literal["Q2", "Q3"]
    eps_non_gaap: float
    adjusted_eps_estimate: float
    revenue: int
    revenue_prior_year: int
    eps_vs_estimate: Literal["above", "below", "equal"]
    revenue_yoy: Literal["up", "down", "flat"]
    evidence: list[EvidenceKey] = Field(min_length=4, max_length=4)
    follow_up: Literal["special_items", "cash_flow", "concentration"]


class AcceptedAttempt(Message):
    seconds: float = Field(ge=0)
    accepted: Literal[True]


class FailedAttempt(Message):
    seconds: float = Field(ge=0)
    rejected: Literal["schema", "evidence", "numerical"]
    reason: Text


class EquitySuccess(Message):
    status: Literal["validated"] = "validated"
    attempts: list[FailedAttempt | AcceptedAttempt]
    draft: EquityDraft
    report: EquityOut
    sources: dict[str, Text]


class EquityBlocked(Message):
    status: Literal["blocked"] = "blocked"
    attempts: list[FailedAttempt]


# Choose the receiving contract from role and task, never from model-supplied type names.
OUTPUT_BY_TASK: dict[tuple[str, type[Message]], type[Message]] = {
    ("chair", ChairIn): Agenda,
    ("chair", DecisionIn): ChairOut,
    ("manager", ManagerIn): Assignments,
    ("manager", SynthesisIn): ManagerOut,
    ("macro", MacroIn): MacroOut,
    ("quant", QuantIn): QuantOut,
    ("equity", EquityIn): EquityOut,
    ("equity", ReplyIn): EquityReply,
    ("risk", RiskIn): RiskOut,
}


Topic = Literal["h20", "eps", "cash", "data_center", "margin", "risk", "drivers"]


class RecallIn(Message):
    context: Context
    candidate: ChairOut


class Recall(Message):
    topic: Topic
    owner: Literal["quant", "equity", "macro", "risk", "manager"]
    claim: Text


class SupplementIn(Brief):
    topic: Topic


class Supplement(Finding):
    topic: Topic


OUTPUT_BY_TASK["chair", RecallIn] = Recall
for specialist in ("quant", "equity", "macro", "risk", "manager"):
    OUTPUT_BY_TASK[specialist, SupplementIn] = Supplement
