"""Six MAF participants. Only accepted messages enter the shared conversation."""

import asyncio
import contextlib
import json
import sqlite3
from pathlib import Path
from uuid import uuid4

from agent_framework import Agent, Executor, Message, WorkflowContext, handler
from agent_framework_orchestrations import (
    GroupChatBuilder,
    GroupChatParticipantMessage,
    GroupChatRequestMessage,
    GroupChatResponseMessage,
)

from investment_chamber.agents import ROLES, closing, committee, equity
from investment_chamber.agents.intake import Review, assess
from investment_chamber.schemas.contracts import Context, Recall
from investment_chamber.tools.packet import read
from investment_chamber.workflows.equity_review import lock


def history(messages):
    return [json.loads(msg.text) for msg in messages if msg.role == "assistant"]


def select(state):
    turns = history(state.conversation)
    if not turns:
        return "chair"
    if turns[-1]["kind"] == "Recall":
        return turns[-1]["output"]["owner"]
    if turns[-1]["kind"] == "Supplement":
        return "chair"
    order = turns[0]["order"].split("-")
    sequence = ["chair", "manager", *order, "manager", "risk"]
    if len(turns) >= 7:
        if turns[6]["output"]["stance"] != "agree":
            sequence.extend(["quant", "equity"])
        sequence.append("chair")
    return sequence[len(turns)]


def finished(messages):
    turns = history(messages)
    return bool(turns and turns[-1]["role"] == "chair" and turns[-1]["kind"] == "ChairOut")


class Participant(Executor):
    def __init__(self, role, agent, meeting):
        self.role = role
        self.agent = agent
        self.meeting = meeting
        self.messages = []
        super().__init__(id=role)

    @handler
    async def receive(
        self, broadcast: GroupChatParticipantMessage, ctx: WorkflowContext[GroupChatResponseMessage]
    ):
        self.messages.extend(broadcast.messages)

    @handler
    async def respond(
        self, request: GroupChatRequestMessage, ctx: WorkflowContext[GroupChatResponseMessage]
    ):
        previous = history(self.messages)
        if len(previous) != len(self.meeting.log):
            raise RuntimeError("Incomplete group conversation")
        self.meeting.update(self.role, self.meeting.log)
        event, memo = await self.meeting.speak(self.agent, self.role, previous)
        event["step"] = len(previous) + 1
        event["model"] = self.meeting.model
        if memo:
            self.meeting.memo = memo
            event["research"] = memo.model_dump()
        body = {
            "point": event["point"],
            "role": self.role,
            "kind": event["output_type"],
            "output": event["output"],
        }
        if body["kind"] == "Agenda":
            body["order"] = event["draft"]["order"]
        msg = Message(
            role="assistant", contents=[json.dumps(body, ensure_ascii=False)], author_name=self.role
        )
        self.messages.append(msg)
        self.meeting.log.append(event)
        self.meeting.update(None, self.meeting.log)
        await ctx.send_message(GroupChatResponseMessage(message=msg))


class Meeting:
    def __init__(self, model, update, *, question=None):
        self.model = model
        self.update = update
        self.log = []
        self.memo = None
        self.context = Context(
            meeting_id="NVDA-Q2-" + uuid4().hex,
            quarter="Q2",
            question=question or read("Q2")["question"],
            previous_review_question="",
        )

    async def speak(self, agent, role, previous):
        context = self.context
        if previous and previous[-1]["kind"] == "Recall":
            recall = Recall.model_validate(previous[-1]["output"])
            event = await closing.supplement(agent, role, context, recall)
            memo = None
        else:
            event, memo = await committee.speak(agent, role, previous, context)
            if event["output_type"] == "ChairOut":
                event = await closing.check(agent, event, previous, context)
        return event, memo

    async def run(self, agents):
        participants = [Participant(role, agents[role], self) for role in ROLES]
        workflow = GroupChatBuilder(
            participants=participants,
            selection_func=select,
            termination_condition=finished,
            max_rounds=10 + 2 * len(closing.TOPICS),
        ).build()
        await workflow.run(self.context.question)
        if not self.log or self.log[-1]["output_type"] != "ChairOut":
            raise RuntimeError("No validated decision")
        return self.log

    def save(self):
        folder = Path("runs") / self.context.meeting_id
        folder.mkdir(parents=True)
        if self.memo:
            with contextlib.closing(sqlite3.connect(folder / "forecast.db")) as db:
                lock(db, self.memo)
        (folder / "meeting.json").write_text(
            json.dumps(self.log, ensure_ascii=False, indent=2), encoding="utf8"
        )
        return folder


def instructions(role):
    if role == "equity":
        prompts = Path(__file__).resolve().parents[1] / "prompts"
        return (
            (prompts / "equity.md").read_text()
            + "\nOnly for the post-challenge schema: "
            + (prompts / "research.md").read_text()
        )
    return f"You are the {ROLES[role]} at an investment committee. Use only the supplied Q2 data and validated discussion. Return just the required JSON. No trading advice. Respect the task and enum meanings exactly."


async def run(review: Review, *, approved: bool, update=lambda role, log: None):
    question = review.confirm(approved=approved)
    async with equity.local_client() as (client, model):
        agents = {
            role: Agent(client=client, name=role, instructions=instructions(role)) for role in ROLES
        }
        meeting = Meeting(model, update, question=question)
        await meeting.run(agents)
        return meeting.log, meeting.save()


if __name__ == "__main__":

    def progress(role, log):
        print(role or log[-1]["draft"], flush=True)

    dialogue = []
    while True:
        message = input("โจทย์ NVIDIA Q2 หรือคำชี้แจงเพิ่มเติม (Enter เพื่อยกเลิก) > ").strip()
        if not message:
            break
        dialogue.append({"user": message})
        review = asyncio.run(assess(dialogue))
        print("IC Chair ·", review.text)
        dialogue.append({"chair": review.text})
        if (
            review.status == "ready"
            and input("ยืนยันโจทย์และเริ่มประชุม (y/N) > ").strip().lower() == "y"
        ):
            print(asyncio.run(run(review, approved=True, update=progress))[1])
            break
