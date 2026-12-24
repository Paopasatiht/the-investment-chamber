"""Evidence-bound Equity Analyst for the NVDA FY26 classroom exercise."""

import argparse
import asyncio
import json
import os
import time
from decimal import Decimal
from pathlib import Path
from urllib.parse import urlsplit

from dotenv import load_dotenv
from pydantic import ValidationError

from investment_chamber.schemas.contracts import EQUITY_KEYS as KEYS
from investment_chamber.schemas.contracts import (
    EquityBlocked,
    EquityDraft,
    EquityOut,
    EquitySuccess,
)
from investment_chamber.tools.packet import packet

FOLLOW_UP = {
    "special_items": "ขอให้ Risk ตรวจรายการพิเศษและผลภาษีในตารางกระทบยอดก่อนสรุปที่มาของกำไร",
    "cash_flow": "ขอให้ตรวจว่ากำไรสุทธิสอดคล้องกับกระแสเงินสดจากการดำเนินงานเพียงใด",
    "concentration": "ขอให้แยกยอดขาย Data Center ออกจากธุรกิจอื่นเพื่อประเมินการกระจุกตัวของรายได้",
}


class Rejected(ValueError):
    def __init__(self, layer, detail):
        self.layer = layer
        super().__init__(detail)


def inputs(q):
    src = packet(q, "equity")
    if src["id"] != f"NVDA-FY26-{q}":
        raise Rejected("evidence", "Wrong period")
    for k in KEYS:
        f = src["facts"].get(k, {})
        expected = (
            src["sources"]["preview"]
            if k == "adjusted_eps_estimate"
            else src["sources"]["NV"] + "#page=1"
        )
        if f.get("ref") != expected or type(f.get("value")) not in (float, int):
            raise Rejected("evidence", f"Missing or inconsistent source for {k}")
    return {k: src["facts"][k] for k in KEYS}


def validate(raw, q, facts) -> EquityDraft:
    try:
        d = EquityDraft.model_validate_json(raw)
    except ValidationError as exc:
        if all(error["loc"][:1] == ("evidence",) for error in exc.errors()):
            raise Rejected("evidence", "Use exactly four input evidence keys.") from exc
        raise Rejected("schema", "Invalid JSON or field types. Match the schema exactly.") from exc
    if d.quarter != q or set(d.evidence) != set(KEYS):
        raise Rejected("evidence", "Use the current quarter and each of the four input keys once.")
    for k in KEYS:
        if Decimal(str(getattr(d, k))) != Decimal(str(facts[k]["value"])):
            raise Rejected("numerical", f"Wrong value for {k}. Copy from the identical key.")
    delta = Decimal(str(d.eps_non_gaap)) - Decimal(str(d.adjusted_eps_estimate))
    growth = d.revenue - d.revenue_prior_year
    if d.eps_vs_estimate != ("above" if delta > 0 else "below" if delta < 0 else "equal"):
        raise Rejected("numerical", "Compare reported EPS against estimated EPS again.")
    if d.revenue_yoy != ("up" if growth > 0 else "down" if growth < 0 else "flat"):
        raise Rejected("numerical", "Compare revenue against revenue_prior_year again.")
    return d


def render(d: EquityDraft) -> EquityOut:
    # Only checked fields enter the published Thai financial statements.
    eps = {"above": "สูงกว่า", "below": "ต่ำกว่า", "equal": "เท่ากับ"}[d.eps_vs_estimate]
    trend = {"up": "เพิ่มขึ้น", "down": "ลดลง", "flat": "ทรงตัว"}[d.revenue_yoy]
    actual, estimate = (Decimal(str(x)) for x in (d.eps_non_gaap, d.adjusted_eps_estimate))
    extra = f" (ส่วนต่าง {(actual - estimate) * 100 / estimate:+.2f}%)" if estimate > 0 else ""
    return EquityOut(
        claim=f"NVIDIA {d.quarter} FY2026 รายงานกำไรต่อหุ้นแบบ non-GAAP {actual:.2f} ดอลลาร์ {eps}ประมาณการ {estimate:.2f} ดอลลาร์{extra}",
        evidence=d.evidence,
        thesis=f"รายได้{trend}เมื่อเทียบกับปีก่อน จาก {d.revenue_prior_year:,} เป็น {d.revenue:,} ล้านดอลลาร์สหรัฐ",
        limitation="ข้อมูลนี้ยังแยกผลของรายการพิเศษออกจากธุรกิจหลักไม่ได้ " + FOLLOW_UP[d.follow_up],
    )


async def analyze(agent, q, facts) -> EquitySuccess | EquityBlocked:
    values = {k: v["value"] for k, v in facts.items()}
    eps_delta = Decimal(str(values["eps_non_gaap"])) - Decimal(str(values["adjusted_eps_estimate"]))
    prompt = json.dumps(
        {
            "quarter": q,
            "facts": values,
            "calculator": {
                "actual_minus_estimated_cents": str(eps_delta * 100),
                "current_minus_prior_revenue_millions": values["revenue"]
                - values["revenue_prior_year"],
            },
        }
    )
    options = {
        "temperature": 0.0,
        "max_tokens": 320,
        "response_format": {
            "type": "json_schema",
            "json_schema": {
                "name": "equity_review",
                "strict": True,
                "schema": EquityDraft.model_json_schema(),
            },
        },
    }
    history = []
    feedback = ""
    for _ in range(3):
        start = time.monotonic()
        response = await agent.run(prompt + feedback, options=options)
        attempt = {"seconds": round(time.monotonic() - start, 3)}
        history.append(attempt)
        try:
            draft = validate(response.text, q, facts)
        except Rejected as err:
            attempt.update(rejected=err.layer, reason=str(err))
            feedback = "\nPrevious validation failed. " + str(err)
            continue
        attempt["accepted"] = True
        return EquitySuccess(
            attempts=history,
            draft=draft,
            report=render(draft),
            sources={k: v["ref"] for k, v in facts.items()},
        )
    return EquityBlocked(attempts=history)


async def run(q):
    import httpx
    from agent_framework import Agent
    from agent_framework.openai import OpenAIChatCompletionClient
    from openai import AsyncOpenAI

    load_dotenv(Path.cwd() / ".env")
    base = os.getenv("TIC_MODEL_BASE_URL", "http://127.0.0.1:8080/v1").rstrip("/")
    u = urlsplit(base)
    if (
        u.scheme != "http"
        or u.hostname != "127.0.0.1"
        or u.path != "/v1"
        or u.username
        or u.query
        or u.fragment
    ):
        raise ValueError("Expected a local MLX endpoint at http://127.0.0.1:PORT/v1")
    facts = inputs(q)
    async with httpx.AsyncClient(trust_env=False, follow_redirects=False, timeout=120) as http:
        health = await http.get(base[:-3] + "/health")
        health.raise_for_status()
        h = health.json()
        model = h.get("loaded_model")
        if (
            not h.get("model_ready")
            or not model
            or Path(model).name != os.getenv("TIC_MODEL", "Qwen4-35B-A3B-MLX-3bit")
        ):
            raise RuntimeError("Expected local Qwen checkpoint is not ready.")
        sdk = AsyncOpenAI(api_key="local", base_url=base, http_client=http, max_retries=0)
        client = OpenAIChatCompletionClient(model=model, async_client=sdk)
        instructions = (Path(__file__).resolve().parents[1] / "prompts/equity.md").read_text(
            encoding="utf8"
        )
        agent = Agent(client=client, name="EquityAnalyst", instructions=instructions)
        result = await analyze(agent, q, facts)
        return {"model": Path(model).name, "quarter": q, **result.model_dump()}


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--quarter", choices=["Q2", "Q3"], default="Q2")
    args = parser.parse_args()
    result = asyncio.run(run(args.quarter))
    output = json.dumps(result, ensure_ascii=False, indent=2)
    Path("runs").mkdir(exist_ok=True)
    Path(f"runs/equity-{args.quarter}.json").write_text(output + "\n", encoding="utf8")
    print(output)
    raise SystemExit(int(result["status"] != "validated"))
