import json

import pytest

from investment_chamber.room import archive, show_group
from investment_chamber.room.guide import guide_data
from investment_chamber.workflows.debate import run


def test_guide_numbers():
    data = guide_data()
    assert data["reported"] == {"eps": "1.05", "cents": 4, "pct": "3.96"}
    assert data["adjusted"] == {"eps": "1.04", "cents": 3, "pct": "2.97"}
    assert data["ratio"] == "58.15"


def test_saved_agendas(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    assert not archive.entries()
    log = run("Q2", False)
    question = log[0]["input"]["context"]["question"]
    number = archive.reserve(question)
    assert archive.snapshot(archive.entries()[0]) is None
    archive.remember(number, log)
    with pytest.raises(ValueError):
        archive.remember(number, [])
    next_number = archive.reserve("ถามเพิ่ม")
    archive.remember(next_number, [], "หยุด")
    failed, complete = archive.entries()
    assert failed["number"] == 2 and archive.snapshot(failed) is None
    assert archive.snapshot(complete)[1] == log[-1]["output"]


def test_old_meeting_import_once(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    log = run("Q2", False)
    log[0]["input"]["context"]["meeting_id"] = "NVDA-Q2-demo"
    path = tmp_path / "runs" / "NVDA-Q2-demo" / "meeting.json"
    path.parent.mkdir(parents=True)
    path.write_text(json.dumps(log))
    assert len(archive.entries()) == len(archive.entries()) == 1
    path.unlink()
    assert archive.snapshot(archive.entries()[0])[0] == log


def test_failure_keeps_previous_speakers(monkeypatch):
    from investment_chamber import room

    calls = []
    monkeypatch.setattr(room, "player", lambda **kwargs: calls.append(kwargs["data"]))
    log = run("Q2", False)[:1]
    log[0].update(
        model="offline",
        attempts=[{"seconds": 1}],
        draft={"order": "quant-macro-equity"},
        point="ถามอะไร?",
    )
    show_group(log, "test", "manager", failure="ตรวจไม่ผ่าน")
    data = calls[0]
    assert data["pending"] == "failed" and data["turns"][-1]["failed"]
    assert [t["role"] for t in data["turns"]] == ["chair", "manager"]


def test_running_meeting_not_imported_twice(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    log = run("Q2", False)
    ctx = log[0]["input"]["context"]
    ctx["meeting_id"] = "NVDA-Q2-ongoing"
    number = archive.reserve(ctx["question"])
    archive.attach(number, ctx["meeting_id"])
    path = tmp_path / "runs" / ctx["meeting_id"] / "meeting.json"
    path.parent.mkdir()
    path.write_text(json.dumps(log))
    assert len(archive.entries()) == 1
    archive.remember(number, log)
    assert archive.snapshot(archive.entries()[0])[1] == log[-1]["output"]
