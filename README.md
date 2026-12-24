# The Investment Chamber

**Six AI agents. One investment committee.** Debate, decide, reflect.

ห้องเรียนภาษาไทยสำหรับทดลองวิเคราะห์งบ NVIDIA FY2026 ด้วยทีมจำลอง 6 บทบาท
ลองให้ Risk เห็นด้วยหรือทักท้วง แล้วดูว่าหลักฐาน H20 เปลี่ยนข้อสรุปอย่างไร

**สถานะ 04.1** เว็บเล่นบทสนทนาที่เตรียมไว้ มีตัวอย่างคำนวณและแบบฝึกหัด SQLite แยกใน Terminal
ยังไม่มีการเรียก LLM หรือส่งข้อมูลไปบริการภายนอก การทดลองนี้ใช้ข้อมูลย้อนหลังและคำพยากรณ์สมมติสำหรับการศึกษา

## เริ่มจากศูนย์

ใช้ Git และ [uv](https://docs.astral.sh/uv/getting-started/installation/) เพื่อจัดการ Python 3.13 และแพ็กเกจ
รันจากโฟลเดอร์โปรเจกต์ได้โดยไม่ต้องมี API key

```bash
git clone https://github.com/Paopasatiht/the-investment-chamber.git
cd the-investment-chamber
uv sync --locked
uv run streamlit run app.py
```

เปิด http://localhost:8501 เลือกให้ Risk ขอหลักฐานเพิ่ม แล้วกด **เปิดบันทึกการประชุม**
ลองเปลี่ยนเป็นเห็นด้วยแล้วเปิดอีกครั้ง เปรียบเทียบ 10 กับ 8 ขั้นตอน และกดดูหลักฐานใต้รายงาน
ถ้ามี Python 3.13 อยู่แล้ว ใช้ virtual environment และ `python -m pip install -e .` ตามด้วย `python -m streamlit run app.py` ได้เช่นกัน

## แบบฝึกหัด Forecast → Actual → Reflection

เปิด Terminal อีกหน้าต่างใน repo เดิม ลองตอบก่อนเปิด Q3 ว่าจะวัดความแม่นยำของช่วงรายได้อย่างไร

```bash
uv run python -m investment_chamber.workflows.reflection lock
uv run python -m investment_chamber.workflows.reflection show
uv run python -m investment_chamber.workflows.reflection compare
uv run python -m investment_chamber.workflows.reflection reflect
uv run python -m investment_chamber.workflows.reflection plan
uv run python -m investment_chamber.workflows.reflection show
```

แต่ละขั้นเขียนครั้งเดียวต่อฐานข้อมูล ยกเว้น show ที่เรียกซ้ำได้
ระบบล็อกกรอบรายได้จำลองของทีมแยกจาก guidance ของบริษัท ก่อนอ่านผล Q3
จากนั้นบันทึกข้อสังเกตและสมมติฐาน แล้วแยก Data Center จากรายได้อื่นในการจำลอง Q4 สามสถานการณ์
หากต้องการเริ่มใหม่ให้คัดลอก .env.example เป็น .env แล้วตั้ง TIC_DB เป็นชื่อฐานข้อมูลใหม่
ค่าเริ่มต้นคือ investment_chamber.db ส่วนค่าของโมเดลในตัวอย่างจะใช้ในระยะต่อไป

## โครงสร้างและแผนพัฒนา

| ส่วน | หน้าที่ |
|---|---|
| investment_chamber/agents และ prompts | บทบาทของประธาน ผู้จัดการกองทุน Macro, Quant, Equity และ Risk |
| data และ tools | ข้อมูลตามงวด การเลือกหลักฐานตามบทบาท และการคำนวณ |
| schemas | ตรวจข้อความระหว่างบทบาทด้วย Pydantic |
| workflows | จำลองการประชุมและทบทวนผลตามลำดับเวลา |
| database และ observability | เก็บข้อมูลใน SQLite และนับการพูดแต่ละบทบาท |
| tests | ตรวจสัญญาข้อมูล ลำดับเวลา การล็อกข้อมูล และหน้า Streamlit |

ขั้นต่อไปคือทดสอบโมเดลบนเครื่อง เชื่อม Microsoft Agent Framework และเพิ่ม tracing
ติดตั้งชุดพัฒนาแบบเต็มด้วย `uv sync --locked --all-extras` ส่วนการรันเดโมทั่วไปไม่ต้องใช้ extras

```bash
uv run pytest -q
uv run ruff check .
uv run ruff format --check .
```

## ที่มาของข้อมูล

- แนวคิด A3, B3 และ C2 จาก [Agentic Quantitative Trading, Figure 2](https://arxiv.org/abs/2608.31041)
- NVIDIA [Q2](https://nvidianews.nvidia.com/_gallery/download_pdf/68af69043d6332f1d02dec91/) และ [Q3](https://nvidianews.nvidia.com/_gallery/download_pdf/691e34d93d633290a88deeef/)
- ค่าคาดการณ์ EPS ก่อนประกาศจาก StockStory มี URL และวันที่ใน data ของแต่ละงวด
- หน่วยเป็นล้านดอลลาร์สหรัฐ ยกเว้น EPS เป็นดอลลาร์ต่อหุ้น และอัตราเป็นเปอร์เซ็นต์ ตัวเลข Data Center ปัดเศษตามรายงาน
