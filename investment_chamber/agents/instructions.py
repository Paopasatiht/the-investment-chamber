"""Shared between the live group and classroom viewer."""

from pathlib import Path

from investment_chamber.agents import ROLES


def instructions(role):
    if role == "equity":
        prompts = Path(__file__).resolve().parents[1] / "prompts"
        return (
            (prompts / "equity.md").read_text()
            + "\nOnly for the post-challenge schema: "
            + (prompts / "research.md").read_text()
        )
    return f"You are the {ROLES[role]} at an investment committee. Use only the supplied Q2 data and validated discussion. Return just the required JSON. No trading advice. Respect the task and enum meanings exactly."
