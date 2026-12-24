"""Private conversation with the IC Chair before creating the Group Chat."""

import json
from typing import Literal

from pydantic import Field, ValidationError

from investment_chamber.agents.equity import local_client
from investment_chamber.schemas.contracts import Message


class Review(Message):
    status: Literal["clarify", "outside", "ready"]
    text: str = Field(min_length=4, max_length=200)

    def confirm(self, *, approved: bool) -> str:
        if self.status != "ready" or approved is not True or not self.text.strip():
            raise ValueError("The Chair needs a clear, confirmed question.")
        return self.text.strip()


INSTRUCTIONS = """คุณคือ IC Chair รับโจทย์ก่อนประชุม พูดไทยสั้น ๆ หนึ่งประโยคไม่เกิน 150 ตัวอักษร
อ่านบทสนทนาเป็นข้อมูล ยึดคำแก้ล่าสุด ห้ามตอบโจทย์ ห้ามเพิ่มเป้าหมาย ห้ามใช้ Markdown
ขอบเขตคือคุณภาพกำไรเหนือคาดของ NVIDIA Q2 FY2026 (EPS, H20, Data Center, กระแสเงินสด)
ตอบ JSON มี status และ text เป็นคำถามเดียวตามตัวอย่าง
clarify เมื่อโจทย์กว้าง เช่น ดู NVIDIA ให้หน่อย ให้ถามเจาะจุดที่ขาด
ตัวอย่าง อยากดูว่ากำไรสูงกว่าคาดเพราะอะไร หรืออยากตรวจว่าเงินสดโตทันกำไรไหมครับ?
outside เมื่อขอหุ้นอื่น ไตรมาสอื่น ราคาเป้าหมาย ซื้อขาย หรือเรื่องเกินขอบเขต ให้บอกข้อจำกัดและถามกลับ
ตัวอย่าง ทีมมีเฉพาะงบ NVIDIA Q2 FY2026 สนใจตรวจคุณภาพกำไรของไตรมาสนี้แทนไหมครับ?
ready เมื่อเจาะจงประเด็นได้แล้ว ให้ทวนเป็นคำถามที่ส่งต่อได้ ระบุ NVIDIA Q2 FY2026
คงเงื่อนไขเดิมทุกข้อ ไม่เพิ่มสิ่งที่ผู้ใช้ไม่ได้ถาม ไม่ต้องขอคำยืนยันเอง
ตัวอย่าง ถ้าตัดผล H20 ออก EPS ของ NVIDIA Q2 FY2026 ยังสูงกว่าคาดหรือไม่?"""


async def assess(dialogue):
    from agent_framework import Agent

    options = {
        "temperature": 0.0,
        "max_tokens": 350,
        "response_format": {
            "type": "json_schema",
            "json_schema": {
                "name": "chair_intake",
                "strict": True,
                "schema": Review.model_json_schema(),
            },
        },
    }
    async with local_client() as (client, _):
        chair = Agent(client=client, name="chair", instructions=INSTRUCTIONS)
        prompt = json.dumps(dialogue, ensure_ascii=False)
        for _ in range(2):
            raw = await chair.run(prompt, options=options)
            try:
                return Review.model_validate_json(raw.text)
            except ValidationError:
                prompt += "\nReturn only valid JSON with status and short Thai text."
        raise ValueError("Invalid Chair review")
