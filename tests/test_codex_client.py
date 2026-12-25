"""Test the actual Agent Framework path without a provider, credentials or network."""

import asyncio
import json
import subprocess
from contextlib import asynccontextmanager

import pytest

from investment_chamber import runtime
from investment_chamber.workflows import periods, rolling


@pytest.fixture
def cli(monkeypatch):
    pytest.importorskip("agent_framework")
    from investment_chamber import codex_client

    calls = []
    monkeypatch.setenv("OPENAI_API_KEY", "not-a-key")
    monkeypatch.setenv("CODEX_API_KEY", "not-a-key")
    monkeypatch.setenv("TIC_PROVIDER", "chatgpt")

    def install(reply, status="Logged in using ChatGPT"):
        def invoke(cmd, **kw):
            calls.append((cmd, kw))
            assert not {"OPENAI_API_KEY", "CODEX_API_KEY", "TIC_SEC_EMAIL"} & kw["env"].keys()
            if cmd[1:] == ["login", "status"]:
                assert not kw["input"]
                return subprocess.CompletedProcess(cmd, 0, "", status + "\n")
            assert cmd[:2] == ["codex", "exec"] and cmd[-1] == "-"
            assert cmd[cmd.index("--model") + 1] == "gpt-6.3-astra"
            assert cmd[cmd.index("--effort") + 1] == "low"
            assert cmd[cmd.index("--sandbox") + 1] == "read-only"
            assert cmd[cmd.index("--web-search") + 1] == "disabled"
            assert {"--ephemeral", "--no-subagents", "--ignore-user-config"} <= set(cmd)
            root = kw["cwd"]
            assert list(root.iterdir()) == [root / "schema.json"]
            schema = json.loads((root / cmd[cmd.index("--output-schema") + 1]).read_text())
            result = reply(schema, kw["input"])
            if result is None:
                return subprocess.CompletedProcess(cmd, 1, "", "private error from CLI")
            (root / cmd[cmd.index("--output-last-message") + 1]).write_text(result)
            return subprocess.CompletedProcess(cmd, 0, "", "")

        monkeypatch.setattr(codex_client.subprocess, "run", invoke)
        return calls

    return install


def test_meeting_through_codex(cli, monkeypatch, tmp_path):
    pytest.importorskip("agent_framework_orchestrations")
    monkeypatch.chdir(tmp_path)

    def turn(schema, prompt):
        name = schema["title"]
        messages = json.loads(prompt.split("\nMessages:\n")[-1])
        payload = json.loads(messages[-1]["text"])
        if name == "Opening":
            assert "IC Chair" in prompt
            out = {
                "order": "equity-quant-macro",
                "status": "ready",
                "answer_th": "ตรวจรายได้งวดถัดไป",
            }
        elif name == "Assignment":
            out = {"macro": "วิเคราะห์ธุรกิจ", "quant": "ตรวจการเติบโต", "equity": "พิจารณากำไร"}
        elif name == "ChairRoute":
            out = {
                "next_speaker": "close" if payload["completed_rounds"] else "manager",
                "coverage": "complete",
                "answer_th": "ตรวจความเสี่ยงจากสมมติฐาน",
            }
        elif name == "MeetingSummary":
            out = {
                "support": "revenue",
                "risk": "growth",
                "watch": "revenue",
                "reason_th": "รายได้สนับสนุนข้อเสนอ",
                "risk_th": "การเติบโตอาจเปลี่ยนแปลง",
                "watch_th": "ติดตามรายได้ในงวดถัดไป",
            }
        else:
            out = {"evidence": payload["allowed"][0], "answer_th": "ตรวจสอบสมมติฐานตามหลักฐาน"}
            if name == "GrowthComparison":
                out["answer_th"] = "รายได้เพิ่มขึ้นจากงวดเดียวกันของปีก่อน"
            if "scenario" in schema["properties"]:
                out["scenario"] = "middle"
            if "decision" in schema["properties"]:
                out["decision"] = "accept"
        return json.dumps(out)

    calls = cli(turn)
    brief = periods.resolve("NVDA Q2 FY2026 คาดรายได้ไตรมาสถัดไป")
    src = rolling.source(brief.key)
    agenda = asyncio.run(periods.intake(brief))
    log = asyncio.run(periods.run(brief, source=src, agenda=agenda, min_rounds=1))
    assert {event["role"] for event in log} == set(periods.ORDER)
    assert {event["model"] for event in log} == {"gpt-6.3-astra"}
    assert log[-1]["executive_summary"]["support"] == "revenue"
    assert len(calls) == 2 * (len(log) + 1)
    assert all(not kw["cwd"].exists() for _, kw in calls)


@pytest.mark.parametrize("status", ["Not logged in", "Logged in using an API key"])
def test_refuse_other_login(cli, status):
    calls = cli(None, status)
    with pytest.raises(runtime.CodexError, match="codex login"):
        asyncio.run(periods.intake(periods.resolve("NVDA Q2 FY2026 รายได้")))
    assert len(calls) == 1


@pytest.mark.parametrize("reply", [None, "not json", "[]"])
def test_no_fallback_or_private_errors(cli, reply):
    calls = cli(lambda *_: reply)
    with pytest.raises(runtime.CodexError) as error:
        asyncio.run(periods.intake(periods.resolve("NVDA Q2 FY2026 รายได้")))
    assert "private" not in str(error.value) and len(calls) == 2


def test_provider_scope(monkeypatch):
    @asynccontextmanager
    async def local():
        yield "local-client", "Qwen"

    async def run():
        with runtime.provider_scope("local"):
            async with runtime.model_client() as client:
                assert client == ("local-client", "Qwen")
            assert runtime.current_provider() == "local"

    monkeypatch.setattr(runtime, "local_client", local)
    monkeypatch.setenv("TIC_PROVIDER", "chatgpt")
    asyncio.run(run())
    assert runtime.current_provider() == "chatgpt"
    monkeypatch.setenv("TIC_PROVIDER", "typo")
    with pytest.raises(ValueError, match="TIC_PROVIDER"):
        runtime.current_provider()
