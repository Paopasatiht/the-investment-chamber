"""Opt in to a local scripted agenda for offline Streamlit tests."""

import pytest


@pytest.fixture
def chair_agenda(monkeypatch):
    from investment_chamber.workflows import periods

    async def prepare(brief):
        return {
            "brief": brief.model_dump(),
            "output": {
                "status": "ready",
                "order": "quant-equity-macro",
                "answer_th": "ตรวจงบตามประเด็นที่เลือก",
            },
            "attempts": [],
        }

    monkeypatch.setattr(periods, "intake", prepare)
