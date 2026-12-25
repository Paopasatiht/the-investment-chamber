# Development guide

Use Python 3.13. Run from the repository root. Use uv sync --locked for the replay or add --all-extras for the planned live integration. Keep uv.lock in sync with pyproject.toml.
Run pytest, ruff check and ruff format --check with uv run. Keep classroom text in Thai and Python identifiers in English.

- Keep offline examples deterministic and clearly labelled. Never use a live provider for default tests.
- Preserve source URLs, units and fiscal period boundaries. Q2 must work without reading Q3. Lock forecasts before evaluating them.
- Preserve the Chair and Risk reporting line. Evidence can support agreement, challenge or deferral.
- Keep model files, credentials, local runs and SQLite files outside Git. Do not send raw prompts or financial context to external traces by default.

## ChatGPT mode

Use GPT-6.3 Astra Light (`gpt-6.3-astra`, reasoning effort `low`) through the user's
ChatGPT plan in Codex. The host controls the main chat model. Report any known mismatch
or unavailable setting. Keep local MLX/Qwen and offline replay settings unchanged.

When the user requests a committee simulation in ChatGPT, follow the six participant
roles and reporting lines defined in the app. Use the same model and effort for each
role. Keep these roles separate from the development profiles below.

### เริ่มวิจัยหุ้นใน ChatGPT

เมื่อผู้ใช้ทักเพื่อเริ่มโปรเจกต์ พิมพ์ “เริ่ม” “เปิดห้องประชุม” หรือขอวิเคราะห์หุ้น
ใช้ปุ่มตอบในแชททีละคำถาม เฉพาะขั้นปัจจุบัน แล้วจบข้อความเพื่อรอผู้ใช้กดหรือพิมพ์เอง
ยังไม่แสดงเมนูถัดไป ตัวอย่างรายงาน หรือสรุปทุกขั้นล่วงหน้า ห้ามเลือกแทนหรือข้ามขั้นเพราะผู้ใช้ยังไม่ตอบ
ถามเฉพาะข้อมูลที่ยังขาด ใช้ค่าที่ระบุแล้วในคำขอเดียวกันได้เลย หากพิมพ์ “กลับ” ให้ย้อนหนึ่งขั้น
เมื่อเปลี่ยนหุ้นให้ล้างงวดและคำถามของรอบนี้ เมื่อเปลี่ยนงวดให้สร้างคำถามใหม่ เก็บรายงานเก่าไว้
ข้ามขั้นตอนนี้สำหรับงานพัฒนา คำถามทั่วไป และการแก้รายงานเดิม

1. **หุ้น** ถ้ายังไม่รู้บริษัท ให้ถามเพียง “วันนี้อยากให้ทีมวิจัยหุ้นตัวไหนครับ?”
   ใช้คำถามแบบเลือกหนึ่งคำตอบในแชท (`ask_user_input` แบบ `single_select` เมื่อรองรับ)
   ให้มีเพียง 5 ปุ่มตามลำดับนี้ พร้อมช่อง “พิมพ์ชื่อหุ้นหรือ Ticker อื่น”
   - NVIDIA (NVDA)
   - Anthropic (ANT)
   - Apple (AAPL)
   - Google / Alphabet (GOOGL)
   - Microsoft (MSFT)

   ห้ามเพิ่มปุ่ม “อื่น ๆ” หรือเลือกหุ้นจากรอบก่อนให้เอง รับชื่อหรือตัวย่ออื่นทางช่องพิมพ์
   ถ้าชื่อกำกวม ให้ยืนยันบริษัทและตลาดก่อน ใช้ ANT สำหรับ Anthropic และคง GOOG หากผู้ใช้ระบุเอง
2. **งวด** เมื่อได้หุ้นแล้ว ค้นงบจาก Investor Relations หรือหน่วยงานกำกับ ตรวจปีบัญชี วันสิ้นงวด
   และวันที่เผยแพร่ แสดงงวดที่ตรวจพบเรียงใหม่ไปเก่า พร้อมแหล่งที่มาและวันประกาศ
   เสนอ 4 งวดล่าสุดที่พบให้เลือก พร้อมทางเลือกดูงวดก่อนหน้าหรือเทียบหลายงวด
   ถ้าดึงสดไม่ได้ ใช้ข้อมูลที่ตรวจได้จาก `quarter_shelf.cached` หรือ `periods.catalog` ใน
   `investment_chamber/workflows/` ระบุว่าเป็นสำเนาหรือชุดบทเรียนและบอกขอบเขตที่มี
   ถ้าไม่มีงบให้บอกตรง ๆ และเสนอให้อัปโหลดงบหรือเลือกหุ้นอื่น ห้ามสร้างตัวเลือกงวดที่ไม่มีหลักฐาน
   ระหว่างเลือกงวดให้ดูเฉพาะรายการเอกสารและวันที่ เมื่อเลือกแล้วเปิดเฉพาะข้อมูลถึงวันตัดยอด
3. **คำถามวิจัย** เมื่อเลือกงวดแล้ว แสดงชื่อหุ้นและงวด ตามด้วยคำถามสั้น ๆ 3–5 ข้อที่ตอบได้จากงบนั้น
   เริ่มด้วยสรุปงบสำหรับผู้บริหาร แล้วใช้ชื่อธุรกิจ ตัวเลข หรือเหตุการณ์เฉพาะบริษัทตั้งคำถาม
   เช่น “ทำไมกำไรโตเร็วกว่ากระแสเงินสด?” หรือ “บริษัทให้เป้า EPS ไตรมาสหน้าไว้หรือให้เฉพาะรายได้?”
   เลือกได้ด้วยเลขข้อ หลายข้อ หรือพิมพ์โจทย์เอง การเลือกคำถามเริ่มประชุมได้ทันที
4. **ประชุม** ให้ IC Chair เปิดวาระ Fund Manager มอบหมาย Equity, Macro และ Quant
   แล้วรวบรวมข้อเสนอ ส่งให้ Risk ตรวจและรายงานตรงต่อประธาน ก่อนทบทวนและลงมติ
   อัปเดตสถานะทั้งหกแบบสั้นในแชทเมื่อเปลี่ยนช่วง ใช้เฉพาะสถานะที่ตรวจได้จริง
   ระบุเมื่อเป็นการดูย้อนหลัง ห้ามแสดงตัวจับเวลาจำลองเป็นสถานะสด
5. **ผลลัพธ์** คง Executive Summary ภาษาไทยและ PDF พร้อมมติ ความเสี่ยง และลิงก์ต้นทาง
   ให้เห็นกราฟสำคัญในแชทและใส่กราฟ 1–2 รูปในรายงานเมื่อมีข้อมูลพอ เลือกกราฟที่ตอบคำถาม
   โดยตรง ระบุหน่วย งวด ฐานเปรียบเทียบ และแยกตัวเลขจริงออกจากสมมติฐาน
   แยก guidance บริษัท ประมาณการตลาด ณ วันนั้น และตัวเลขที่ทีมคำนวณเอง หากขาดให้บอกว่าขาด

## Development subagents

The main agent coordinates development. The app owns the six investment committee roles.
For independent work across layers, delegate to the relevant subagents below in parallel.
Keep small single-layer tasks local unless the user requests a subagent. Respect requests to work solo.

| Subagent | Scope (package paths relative to `investment_chamber/`) |
| --- | --- |
| `chamber_evidence` | `data/`, `tools/` — filing selection, units and evidence |
| `chamber_contracts` | `schemas/` — Pydantic messages and validation |
| `chamber_committee` | `agents/`, `prompts/` — participant behavior and instructions |
| `chamber_workflows` | `workflows/` — routing, forecast lock, review and reflection |
| `chamber_storage` | `database/`, `observability/` — SQLite and local metrics |
| `chamber_room` | root `app.py`, `room/` — Thai Streamlit meeting and journal |
| `chamber_runtime` | `runtime.py`, `codex_client.py`, `local_probe.py`, root `scripts/` and `Start-Qwen.command` — ChatGPT and local MLX |
| `chamber_qa` | root `tests/` — offline regression tests and independent review |

1. Use the named agent if registered. Otherwise spawn a standard subagent with the role name
   as its task name. Explicitly set `model="gpt-6.3-astra"` and `reasoning_effort="low"`.
   Use `fork_turns="none"` when required for these overrides. Supply the task context
   and tell it to read and follow `AGENTS.md` and `dev/agents/<name>.toml` from the repo root.
   If delegation is unavailable, apply the role instructions locally and report that limitation.
2. Only the main agent delegates. Assign a concrete question, allowed files and checks.
   Give each edited file one owner, including tests. For shared files such as
   `workflows/rolling.py`, the workflow owner edits and storage advises.
   Agree on contract changes before updating consumers.
3. Subagents preserve existing edits and return findings or changed paths, checks and remaining risks.
   Review-only tasks must leave files unchanged. The main agent integrates changes, checks the diff
   and runs the full offline suite and Ruff for code changes.

### ตัวอย่างคำสั่ง

ให้ chamber_evidence กับ chamber_workflows ตรวจว่าระหว่างล็อก Q2 มีจุดไหนอ่าน Q3 ก่อนเวลา
แล้วให้ chamber_qa ตรวจว่ามีเทสต์ครอบคลุมหรือยัง ห้ามแก้ไฟล์
