# The Investment Chamber

**Six AI agents. One investment committee.** Debate, decide, reflect.

ห้องเรียนภาษาไทยสำหรับทดลองวิเคราะห์งบ NVIDIA FY2026 ด้วยทีมจำลอง 6 บทบาท
**04.4 · Group Chat** ให้ Qwen4 ในเครื่องสวมบทบาททั้งหกผ่าน Microsoft Agent Framework
ข้อมูลย้อนหลังสำหรับการสอน ไม่มีการส่งคำสั่งซื้อขาย

## เปิดการประชุมสด

ติดตั้งและเปิดเซิร์ฟเวอร์ในหัวข้อ 04.2 ก่อน หากมี MLX ที่พอร์ต 8080 และโมเดลพร้อมอยู่แล้ว ให้ใช้เซิร์ฟเวอร์เดิม
เปิดอีก Terminal ในโฟลเดอร์โปรเจกต์แล้วรัน

```bash
uv sync --locked --all-extras
.venv/bin/python -m streamlit run app.py
```

เลือก **Group Chat · 6 Agents** แล้วเลือกคำถามแนะนำเพื่อแก้ไขในช่องแชท หรือพิมพ์เอง กดส่งเพื่อให้ IC Chair ทวนด้วย Qwen4 บนเครื่อง ถ้าโจทย์กว้างให้ตอบคำถามเพิ่ม เมื่อโจทย์ตรงแล้วกด **ยืนยันโจทย์และเริ่มประชุม 6 Agents** เฉพาะโจทย์ที่ยืนยันจะถูกส่งให้ทีมและเก็บในบันทึกการประชุม ขอบเขตยังเป็นคุณภาพกำไรเหนือคาดของ NVIDIA Q2 FY2026
รอจนประธานลงมติ จากนั้นคลิกแต่ละคนเพื่อดูข้อความ บทพูด และ JSON
ใช้ `.venv/bin/python -m investment_chamber.workflows.group` หากต้องการรันผ่าน Terminal

- Chair เลือกลำดับ Macro, Quant และ Equity จากหกลำดับที่เป็นไปได้ Fund Manager มอบงานและรวบรวมรายงาน
- GroupChatBuilder แจกจ่ายข้อความที่ตรวจแล้วให้สมาชิก ผ่าน Executor ที่ห่อ Agent แต่ละตัว
- Risk รายงานตรงต่อ Chair หากทักท้วงหรือขอข้อมูลจะให้ Quant ตรวจ H20 และ Equity ชี้แจงก่อนร่างมติ
- ก่อนปิดประชุม Chair เทียบร่างมติกับโจทย์ที่ยืนยันอีกครั้ง ถ้าขาดคำตอบจะเรียกผู้รับผิดชอบกลับทีละประเด็น ตรวจตัวเลขกับข้อมูล Q2 และทวนใหม่ แต่ละประเด็นเรียกได้ครั้งเดียวจาก 7 ประเด็นใน agents/closing.py ข้อมูลที่ไม่พอจะแสดงเป็นข้อจำกัด
- โมเดลเลือกข้อสรุปในกรอบ Pydantic และห้าบทบาทใหม่เขียนคำถามภาษาไทย Python คำนวณตัวเลข ตรวจหลักฐาน และเรียบเรียงบทพูด คำถามเป็นข้อคิดเห็นของโมเดล
- บันทึกใน `runs/NVDA-Q2-*/meeting.json` แยกแต่ละรอบ เมื่อมี Equity รอบสองจึงล็อกคำคาดใน `forecast.db` และเปิดเทียบงบจริงผ่าน Reflection ได้
- การเปิดห้องสดจะไม่อ่านงบ Q3 ก่อนเปรียบเทียบ หากตรวจคำตอบไม่ผ่านสามครั้งจะหยุดก่อนส่งข้อความนั้น การประชุมที่ไม่ครบจะไม่มีมติ

## เริ่มจากศูนย์

ใช้ Git และ [uv](https://docs.astral.sh/uv/getting-started/installation/) เพื่อจัดการ Python 3.13 และแพ็กเกจ
รันจากโฟลเดอร์โปรเจกต์ได้โดยไม่ต้องมี API key

```bash
git clone https://github.com/Paopasatiht/the-investment-chamber.git
cd the-investment-chamber
uv sync --locked
uv run streamlit run app.py
```

เปิด http://localhost:8501 เลือก **ซ้อมสอน** ปิดตัวเลือกเรียก Qwen4 แล้วเลือกให้ Risk ขอหลักฐานเพิ่ม แล้วกด **เปิดบันทึกการประชุม**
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

## 04.2 · ทดสอบ Qwen4 บน Mac ที่ใช้ Apple Silicon

ขั้นตอนนี้แยกจากเว็บจำลอง ต้องใช้ Metal และพื้นที่เก็บไฟล์โมเดลประมาณ 25.2 GB ขนาดไฟล์ไม่รวมหน่วยความจำที่ใช้รัน
ใช้ [SolsticeAI/Qwen4-35B-A3B-MLX-3bit](https://huggingface.co/SolsticeAI/Qwen4-35B-A3B-MLX-3bit) รุ่น multimodal ผ่าน mlx-vlm
ไฟล์ scripts/model.json ระบุ revision และรายชื่อไฟล์ข้อมูลที่ดาวน์โหลด น้ำหนักโมเดลอยู่ใน models/ และไม่ถูกส่งเข้า Git

ติดตั้งครั้งแรกหลัง uv sync --locked แล้วเท่านั้น

```bash
uv venv --python 3.13 .venv-mlx
uv pip install --python .venv-mlx/bin/python -r scripts/requirements-mlx.txt
.venv-mlx/bin/python scripts/prepare_model.py --download --verify
```

เมื่อไฟล์ครบ เปิด Terminal ในโฟลเดอร์โปรเจกต์บน Mac แล้วรัน

```bash
zsh Start-Qwen.command
```

สคริปต์ตรวจไฟล์และ Metal เปิด MLX เฉพาะ 127.0.0.1 พอร์ต 8080 จากโมเดลในเครื่อง และจำกัดการสร้างคำตอบครั้งละหนึ่งคำขอ
ถ้าพอร์ตถูกใช้อยู่ ให้ปิดเซิร์ฟเวอร์ที่เปิดไว้ก่อนเริ่ม หยุดด้วย Ctrl+C
ถ้าเจอ No Metal device available ให้ตรวจว่ากำลังรันบน macOS ที่เข้าถึง GPU ได้
กรณีหน่วยความจำตึงให้หยุดเซิร์ฟเวอร์ก่อนลองใหม่ ตรวจ Memory Pressure ใน Activity Monitor

ผลล่าสุดอยู่ที่ runs/probe.json บนเครื่องเท่านั้น มีผลตรวจตัวอักษรไทย, JSON เทียบ EPS จาก Q2 ด้วย Pydantic และการเรียกเครื่องมือคำนวณจริงแล้วนำผลกลับไปตอบ
การตรวจตัวอักษรไทยไม่ได้ประเมินคุณภาพภาษา อ่านคำตอบในรายงานด้วย
seconds วัดเวลาต่อคำขอ ส่วน tokens_per_second และ mlx_peak_gb มาจาก timings ของเซิร์ฟเวอร์เมื่อมีข้อมูล ค่าหลังเป็นหน่วยความจำ MLX ไม่ใช่ RAM รวมทั้งเครื่อง
หากต้องการทดสอบซ้ำขณะเปิดเซิร์ฟเวอร์ ใช้คำสั่งนี้ใน Terminal อีกหน้าต่าง

```bash
.venv/bin/python -m investment_chamber.local_probe --model "$PWD/models/Qwen4-35B-A3B-MLX-3bit"
```

pytest ใช้เซิร์ฟเวอร์จำลองในเครื่อง จึงต้องเปิดโมเดลจริงเพื่อวัดประสิทธิภาพโดยเฉพาะ

## 04.3 · Equity Analyst บน Qwen4

เมื่อเซิร์ฟเวอร์จาก 04.2 พร้อมแล้ว ให้เปิดอีก Terminal ในโฟลเดอร์นี้
ขั้นนี้ใช้ Microsoft Agent Framework ผ่าน OpenAI-compatible API เฉพาะ 127.0.0.1
การเรียกเฉพาะ Equity ยังใช้ได้ในโหมดซ้อมสอน

```bash
uv sync --locked --all-extras
.venv/bin/python -m investment_chamber.agents.equity --quarter Q2
.venv/bin/python -m investment_chamber.agents.equity --quarter Q3
```

ผลล่าสุดแต่ละงวดอยู่ใน runs/equity-Q2.json และ runs/equity-Q3.json
อ่าน attempts เพื่อดูเวลาต่อครั้งและชั้นที่ปฏิเสธคำตอบ หากไม่ผ่าน 3 ครั้ง จะจบด้วย blocked โดยไม่มีรายงาน
ข้อมูลมี EPS ที่รายงาน ประมาณการ EPS รายได้ และรายได้ปีก่อน เครื่องคิดเลขส่งส่วนต่างให้โมเดลช่วยตีความ
โมเดลคืนค่าที่เลือก ทิศทาง ชื่อหลักฐาน และหัวข้อที่ควรตรวจต่อ
ตรวจชนิดข้อมูลด้วย Pydantic ตรวจงวดและชื่อหลักฐานกับชุดข้อมูลพร้อมเลขหน้า แล้วตรวจค่าจริงและทิศทางซ้ำ
Python สร้างรายงานไทยแบบกำหนดรูปประโยคและคำนวณเปอร์เซ็นต์เอง
การตรวจอ้างอิงอาศัยไฟล์ข้อมูลใน repo และไม่ได้ดาวน์โหลดเอกสารใหม่ขณะรัน
ระบบนี้ยังสรุปไม่ได้ว่ารายการพิเศษอธิบายส่วนต่างได้แค่ไหน

### Pydantic output ของแต่ละบทบาท

ระบบเลือก schema ตามบทบาทและงานจาก `OUTPUT_BY_TASK` ก่อนรับข้อความเข้าที่ประชุม
ทุก schema ปฏิเสธฟิลด์ส่วนเกินและใช้ strict mode

| บทบาท | ผลลัพธ์ |
| --- | --- |
| IC Chair | Agenda เปิดประชุม และ ChairOut ลงมติ |
| Fund Manager | Assignments มอบหมายงาน และ ManagerOut สรุปข้อเสนอ |
| Equity Analyst | EquityOut รายงาน และ EquityReply ตอบข้อซักถาม |
| Macro Analyst | MacroOut |
| Quant Analyst | QuantOut |
| Risk | RiskOut |

ใน 04.3 เฉพาะรายงาน Equity Analyst เรียก Qwen จริง โดยตรวจ EquityDraft ก่อนสร้าง EquityOut
ส่วนการซ้อมประชุมยังใช้ข้อมูลจำลองที่ผ่าน schema เดียวกัน

## 04.3.1 · Equity Analyst หลัง Risk ถามเรื่อง H20

สำหรับ NVIDIA Q2 FY2026 โดยเฉพาะ เปิด MLX แล้วรันจากโฟลเดอร์โปรเจกต์

```bash
.venv/bin/python -m investment_chamber.agents.equity --committee
.venv/bin/python -m streamlit run app.py
```

ช่วงเปิดประชุมยังใช้ข้อมูลเดิม เมื่อมาถึงบทวิเคราะห์หลังคำถามของ Risk จึงเพิ่มข้อมูลจากงบ Q2 หน้า 1 และ 6
Qwen เลือกเหตุผลด้านบวก ด้านลบ คำถาม และทิศทางอัตรากำไรจากตัวเลือกใน ResearchDraft
Python ตรวจตัวเลข คำนวณสัดส่วนจากงบ และสร้างบทพูดภาษาไทยใน ResearchReport
ยอด Data Center เป็นตัวเลขปัดเศษ ใช้บอกสัดส่วนรายได้ตามธุรกิจ ส่วนการกระจุกตัวรายลูกค้ายังต้องหาหลักฐานเพิ่ม
การเทียบ EPS หลังตัด H20 ใช้ประมาณการเดิมเป็นฐาน ยังไม่ทราบว่าผู้ประมาณการปรับรายการนี้อย่างไร

อ่าน `runs/equity-Q2-committee.json` หรือดูบันทึกจาก SQLite ในหน้าเว็บ
ระบบล็อกรายงานครั้งแรกใน `runs/equity-Q2.db` แยกจากบทจำลองหกบทบาท
เกณฑ์ 72% มาจากแบบฝึกหัดเดิม โมเดลเลือกว่าจะสูงกว่าหรือไม่เกินเกณฑ์
กดเทียบ Q3 บนเว็บ หรือรัน `.venv/bin/python -m investment_chamber.workflows.equity_review`
ขั้นตอนสร้างรายงานไม่อ่านงบ Q3 การทดสอบย้อนหลังไม่ได้รับรองว่าโมเดลไม่เคยเห็นผลจริงระหว่างฝึก
หากต้องการประชุมใหม่ให้ใช้ไดเรกทอรีทำงานใหม่และเรียก Python ด้วยพาธเต็มเพื่อรักษาบันทึกเดิม

## ผังห้องประชุม

เปิดด้วย `.venv/bin/python -m streamlit run app.py` เลือกไอคอนเพื่อไปยังรอบพูดของแต่ละคน
หรือกดเล่นอัตโนมัติทุก 8 วินาที เส้นในผังคือสายรายงาน ส่วนลำดับผู้พูดมาจากบทจำลองที่ผ่าน Pydantic
ลองกด Risk Analyst ที่ขั้น 7 แล้วเปลี่ยนตัวเลือกใต้ผังเพื่อเทียบการขอตรวจ H20 กับการเห็นด้วย
ปุ่มเปิดบันทึกแสดง JSON ส่วนบทวิเคราะห์ที่ล็อกไว้กับผล Q3 อยู่ใต้สวิตช์ Equity Analyst

### เรียก Equity ระหว่างประชุม

ติดตั้งด้วย `uv sync --locked --all-extras` และเปิด MLX ผ่าน Start-Qwen.command
เมื่อเข้าคิว 5 จะเรียก Equity Analyst ผ่าน Microsoft Agent Framework ส่วนคิว 9 เกิดเมื่อ Risk ขอตรวจ H20
ระบบหยุดรอ Qwen4 และตรวจคำตอบก่อนแสดงสรุป บทพูด และ JSON ในห้องประชุม
Python เรียบเรียงบทพูดจากผลที่ตรวจแล้ว อีกห้าบทบาทยังเล่นตามบทเดิม
ย้อนดูคิวเดิมในเส้นทางเดียวกันใช้ผลในเซสชัน รีเฟรชหน้าเพื่อเรียกใหม่
เมื่อคิว 9 ผ่าน ระบบเก็บคำคาดแยกใน runs/meeting-*.db สำหรับเทียบ Q3 โดยไม่แก้ฐานข้อมูล CLI
หากโมเดลไม่พร้อม กดลองใหม่หรือปิดการเรียก Qwen4 เพื่อเล่นบทจำลองทั้งหกบทบาท

### เปิดใช้ในห้องเรียน

- **ศัพท์ลงทุนฉบับภาพ** มี 8 หัวข้อ ลองค้น H2O, ESP หรือ non-gap แล้วเลือก EPS Surprise เพื่อเทียบผลเมื่อรวมและตัด H20 ออก
- **ห้องประชุม** ใช้การ์ดขาวเมื่อรอ เหลืองเมื่อกำลังคิด เขียวอ่อนเมื่อตอบแล้ว และแดงเมื่อเกิดปัญหา หากมีการเรียกกลับ สถานะจะเปลี่ยนตามคิวล่าสุด
- **วาระการประชุม** เก็บโจทย์ที่ยืนยันเป็นเลขครั้งใน SQLite ที่ `runs/agendas.sqlite3` และบันทึกข้อความ มติ หรือข้อผิดพลาดเมื่อสิ้นสุด นำเข้าประวัติจาก `runs/NVDA-Q2-*/meeting.json` โดยอัตโนมัติ ใช้เวลาประเทศไทย รอบที่ยังไม่มีมติแยกจากรอบที่จบแล้ว
- เลือกสองวาระเพื่อเทียบข้อสรุปและการบ้าน เลือกตรวจเทียบ Q3 ได้เฉพาะวาระที่มีคำคาดและไฟล์ล็อกตรงกัน เก็บสำรองโฟลเดอร์ `runs/` ทั้งชุดไว้ในเครื่อง ข้อมูลนี้ไม่ถูกส่งขึ้น Git

### 05.4 · Team Forecast

เลือกวาระ Q2 ที่ล็อกคำคาด Equity แล้วในแท็บ Team Forecast แล้วเรียก 6 Agents หนึ่งครั้ง เปิดซ้ำได้จาก runs/<meeting_id>/team.db และดาวน์โหลด JSON พร้อมหลักฐานได้
Macro ประเมิน Data Center, Equity ทบทวนเกณฑ์เดิม, Quant ตรวจกรอบบริษัท, Risk ประเมินยอดขาย H20 ในจีน, Fund Manager เสนอช่วงรายได้ และ Chair รับหรือขยายช่วงข้างละ 2% ของค่ากลางบริษัทตามกติกาแบบฝึก
ใช้เฉพาะข้อมูล ณ 27 ส.ค. 2025 ค่าความมั่นใจเป็นความเห็นเชิงคุณภาพ กรณีไม่เปิดเผยยอดขายให้รอข้อมูล
เปิด “แหล่งอ้างอิงและวิธีคำนวณ” ใต้คำตอบในห้องประชุมเพื่อดูตัวเลขและเอกสารหรือคิวที่นำมาใช้

### 05.5 · ตรวจการบ้าน Q3
เปิดแท็บตรวจการบ้าน Q3 เลือกวาระที่ล็อก Team Forecast แล้วกดเปิดงบหรือแสดงผลที่บันทึกไว้ ระบบเก็บการประชุมแยกใน review.db และไม่แก้ team.db
เทียบตัวเลขด้วย Python แล้วให้ Quant ตรวจสถานะ ตามด้วย Macro, Equity, Risk, Fund Manager และ Chair ผ่าน Group Chat ของ Qwen4
นับคำคาดทีม 4 ข้อ กรอบบริษัทและข้อเสนอของผู้จัดการใช้เปรียบเทียบ เกณฑ์ Data Center ของ Q2 ใช้ค่าปัดเศษตามที่ล็อกไว้
กรณี H20 ใช้หลักฐานเฉพาะไตรมาสร่วมกับ 10-Q และข่าวที่ระบุลูกค้าในจีน หากมีเพียงยอดสะสมให้รอข้อมูล คำถามของโมเดลยังเป็นสมมติฐานสำหรับตรวจต่อ
