"""Check a local OpenAI-compatible MLX server using only the Q2 classroom inputs."""

import argparse
import json
import os
import re
import time
from http.client import HTTPConnection
from pathlib import Path
from typing import Literal
from urllib.parse import urlsplit

from dotenv import load_dotenv
from pydantic import BaseModel, ConfigDict

from investment_chamber.tools.packet import calculate, packet


class Earnings(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, allow_inf_nan=False)
    quarter: Literal["Q2"]
    eps_non_gaap: float
    adjusted_eps_estimate: float


class ToolArgs(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    quarter: Literal["Q2"]


def request(url, payload=None, timeout=180):
    dst = urlsplit(url)
    if (
        dst.scheme != "http"
        or dst.hostname not in {"127.0.0.1", "localhost", "::1"}
        or dst.username
    ):
        raise ValueError("Use a localhost HTTP endpoint")
    conn = HTTPConnection(dst.hostname, dst.port, timeout=timeout)
    try:
        conn.request(
            "GET" if payload is None else "POST",
            dst.path,
            None if payload is None else json.dumps(payload).encode(),
            {"Content-Type": "application/json"},
        )
        resp = conn.getresponse()
        if resp.status != 200:
            raise ValueError(f"Local endpoint returned HTTP {resp.status}")
        return json.loads(resp.read())
    finally:
        conn.close()


def probe(base, model):
    results = {}

    def ask(label, messages, **opts):
        start = time.monotonic()
        data = request(
            base.rstrip("/") + "/chat/completions",
            dict(
                model=model,
                messages=messages,
                max_tokens=192,
                temperature=0,
                enable_thinking=False,
                stream=False,
                **opts,
            ),
        )
        timings = data.get("timings") or {}
        results[label] = {
            "seconds": round(time.monotonic() - start, 3),
            "completion_tokens": (data.get("usage") or {}).get("completion_tokens"),
            "tokens_per_second": timings.get("predicted_per_second"),
            "mlx_peak_gb": timings.get("peak_memory"),
        }
        return data["choices"][0]["message"]

    def user(prompt):
        return [{"role": "user", "content": prompt}]

    def thai():
        msg = ask("thai", user("อธิบายกำไรต่อหุ้นเป็นภาษาไทยหนึ่งประโยค"))
        if not re.search("[ก-ฮ]{2}", msg.get("content") or ""):
            raise ValueError("No Thai text in reply")
        return msg["content"]

    def structured():
        f = packet("Q2", "quant")["facts"]
        expected = {k: f[k]["value"] for k in ("eps_non_gaap", "adjusted_eps_estimate")}
        messages = user(
            f"Return only JSON for quarter Q2 using these values: {json.dumps(expected)}"
        )
        msg = ask(
            "pydantic",
            messages,
            response_format={
                "type": "json_schema",
                "json_schema": {
                    "name": "earnings",
                    "strict": True,
                    "schema": Earnings.model_json_schema(),
                },
            },
        )
        parsed = Earnings.model_validate_json(msg["content"])
        if parsed.model_dump() != dict(quarter="Q2", **expected):
            raise ValueError("EPS values differ from Q2")
        return parsed.model_dump()

    def tool():
        name = "calculate_earnings_surprise"
        tool_spec = {
            "type": "function",
            "function": {
                "name": name,
                "description": "Compute Q2 earnings surprise in percent",
                "parameters": ToolArgs.model_json_schema(),
            },
        }
        messages = user(
            "Use calculate_earnings_surprise for Q2. Then reply with the exact percentage including %."
        )
        msg = ask("tool_call", messages, tools=[tool_spec], tool_choice="auto")
        calls = msg.get("tool_calls") or []
        if len(calls) != 1 or calls[0]["function"]["name"] != name:
            raise ValueError("Expected exactly one earnings tool call")
        call = calls[0]
        args = ToolArgs.model_validate_json(call["function"]["arguments"])
        value = calculate(args.quarter)["eps_surprise_pct"]
        messages.extend(
            [
                {"role": "assistant", "content": msg.get("content") or "", "tool_calls": calls},
                {
                    "role": "tool",
                    "tool_call_id": call["id"],
                    "content": json.dumps({"eps_surprise_pct": value}),
                },
            ]
        )
        final = ask("tool_result", messages, tools=[tool_spec])
        if not re.search(
            r"(?<![\d.\-])" + re.escape(str(value)) + r"\s*%", final.get("content") or ""
        ):
            raise ValueError("Model failed to return the computed percentage")
        return final["content"]

    checks = {}
    for key, fn in (("thai", thai), ("pydantic", structured), ("tool", tool)):
        try:
            checks[key] = {"ok": True, "result": fn()}
        except (ValueError, TypeError, KeyError, IndexError, OSError) as e:
            checks[key] = {"ok": False, "error": str(e)[:240]}
    return {"model": model, "checks": checks, "metrics": results}


def main():
    load_dotenv(Path.cwd() / ".env")
    parser = argparse.ArgumentParser()
    parser.add_argument("--model", default=os.environ.get("TIC_MODEL", "Qwen4-35B-A3B-MLX-3bit"))
    parser.add_argument(
        "--base", default=os.environ.get("TIC_MODEL_BASE_URL", "http://127.0.0.1:8080/v1")
    )
    args = parser.parse_args()
    result = probe(args.base, args.model)
    output = json.dumps(result, ensure_ascii=False, indent=2)
    Path("runs").mkdir(exist_ok=True)
    Path("runs/probe.json").write_text(output + "\n", encoding="utf8")
    print(output)
    return int(not all(v["ok"] for v in result["checks"].values()))


if __name__ == "__main__":
    raise SystemExit(main())
