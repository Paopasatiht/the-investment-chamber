"""Teaching copy. Read only public templates, never user conversations, .env or runs."""

import streamlit as st

from investment_chamber.agents import ROLES, closing, committee, intake
from investment_chamber.agents.instructions import instructions
from investment_chamber.schemas import meeting as m
from investment_chamber.workflows import periods, review, scenarios, team

BRIEFS = [
    (
        "ตั้งทีม",
        "อยากเห็นว่า Agent ทั้ง 6 ตัวจะคุยกันยังไง แล้ว Input Output ของแต่ละตัวถ้าใช้ Pydantic จะหน้าตาเป็นยังไงอะ",
        "แยกบทบาทและกำหนดสัญญาข้อมูลใน schemas/ ก่อนต่อโมเดล",
    ),
    (
        "คุมวงสนทนา",
        "อยากเห็นว่า IC Chair จะเลือกให้ใครพูดตอนไหน แล้วเราจะรู้ได้ยังไงว่าควรจบการ Debate แล้วอะ",
        "ใช้ Group Chat ใน workflows/group.py แล้วตรวจคำตอบก่อนปิดประชุมใน agents/closing.py",
    ),
    (
        "ตามหลักฐาน",
        "เวลาแต่ละ agent มันตอบฝากระบุ reference จาก เอกสารหรือ data มาด้วยนะมันจะได้ตรวจสอบย้อนกลับได้",
        "ผูกค่ากับรายการหลักฐานใน room/evidence.py แทนการให้โมเดลแต่ง URL",
    ),
    (
        "เก็บคำคาด",
        "ลองค่ดการณ์ ไตรมาสถัดไปแล้วบันทึกไว้แต่เดี๋ยวพอไตรมาสต่อไปมาแล้วเราจะมาเช็คกัน",
        "ล็อกคำคาดใน workflows/team.py แล้วตรวจคนละรอบใน workflows/review.py",
    ),
    (
        "ปรับรอบหน้า",
        "อยากเห็นว่าแต่ละ Agent เรียนรู้อะไรจาก Q3 แล้วเอาบทเรียนไปปรับ Forecast Q4 แบบ Bear / Base / Bull ยังไงอะ",
        "สร้างสามกรณีใน workflows/scenarios.py และตรวจการส่งข้อมูลด้วย workflows/audit.py",
    ),
]
STAGES = ("ประชุม Q2", "คาด Q3", "ตรวจ Q3 ย้อนหลัง", "คาด Q4", "ค้นงบตามคำถาม")
SOURCES = (
    "agents/instructions.py · agents/committee.py · agents/closing.py · prompts/",
    "workflows/team.py",
    "workflows/review.py",
    "workflows/scenarios.py",
    "workflows/periods.py",
)
GROUP = {
    "chair": [m.Opening, m.Vote],
    "manager": [m.Delegate, m.Proposal],
    "macro": [m.Sector],
    "quant": [m.Compute, m.Recheck],
    "risk": [m.IndependentReview],
    "equity": [],
}
INTRO = "คำสั่งจากบทสนทนาคัดเฉพาะส่วนที่เกี่ยวกับงาน แผนพัฒนาเรียบเรียงย้อนหลัง ส่วนคำสั่ง Agent ดึงจากโค้ดปัจจุบัน ข้อมูลรายรอบและประวัติสนทนาไม่ได้แนบ จึงใช้ดูแม่แบบได้ แต่กู้ข้อความครบทุกครั้งในอดีตไม่ได้"
CASES = [
    (
        "รู้ว่าพลาด แล้วรู้ด้วยไหมว่าพลาดเพราะอะไร",
        "Fund Manager ประเมินรายได้ต่ำกว่าผลจริง เรารู้ได้จากการลบเลข แต่ถ้าผมบอกว่าเกิดจากลูกค้าสองกลุ่มเร่งซื้อพร้อมกัน เราต้องเปิดเอกสารหน้าไหนมาพิสูจน์ครับ?",
        "การประมาณการ Q3 ขาดไปเพราะใช้โมเดลการเติบโตแบบเดิมโดยไม่รับฟังสัญญาณ demand ที่เร่งตัวจริงจาก hyperscaler และ enterprise พร้อมกัน",
        "57,006 − 55,080 = 1,926 ล้านดอลลาร์ ผลจริงสูงกว่าขอบบนของ Fund Manager ส่วน 57,006 − 56,160 = 846 ล้านดอลลาร์ คือส่วนต่างจากมติประธาน",
        "รายได้สูงกว่ากรอบที่เสนอ 1,926 ล้านดอลลาร์ สาเหตุยังไม่ยืนยัน ต้องตรวจยอดสั่งซื้อและการส่งมอบแยกตามกลุ่มลูกค้าก่อนสรุป",
        "เก็บเหตุผลดิบไว้ให้ตรวจ แยกข้อความออกจากตัวเลขที่ส่งต่อไปคาด Q4 คำว่า “เพราะ” เป็นเพียงสัญญาณให้ตรวจ ข้อความที่ไม่ถูกเตือนก็ยังไม่ผ่านการยืนยัน",
        "CFO Commentary หน้า 1 · รายได้จริง",
        review.CFO + "#page=1",
    ),
    (
        "ข่าวจริง แต่ตอนนั้นเรารู้แล้วหรือยัง",
        "ลองหยุดเวลาไว้วันที่ 19 พฤศจิกายน ถ้าหลักฐานที่ผมกำลังจะยกขึ้นมาพิมพ์วันที่ 20 เรายังใช้ตัดสินว่าทีมทายผิดได้ไหมครับ?",
        "19 พ.ย. 2025 → ผลเดิมจัด Risk เป็น miss โดยใช้รายงานข่าว SCMP วันที่ 20 พ.ย. มาช่วยระบุว่ายอด H20 เป็นของลูกค้าจีนในไตรมาสนั้น",
        "คำชี้แจงระบุยอด H20 ในไตรมาส ส่วน 10-Q ระบุยอดภายใต้ใบอนุญาตถึงวันรายงาน ขอบเขตเวลาต่างกัน ระบบจึงต้องแยกหลักฐานที่ยืนยันทั้งงวดและพื้นที่",
        "ณ 19 พ.ย. ให้ Risk เป็น pending และยอดเป็น null ห้ามตีความเป็นศูนย์ หลัง 20 พ.ย. จึงใช้ข่าวประกอบการตรวจย้อนหลังได้ โดยแยกผลออกจากข้อมูลตั้งต้นของ Q4",
        "ตรวจวันเผยแพร่ก่อนคำนวณใหม่ด้วย review.results(review.RELEASE) ส่งต่อเฉพาะค่าที่อนุญาต เก็บผลเดิมพร้อมคำเตือนเพื่อให้ตรวจได้ว่าพลาดตรงไหน",
        "SCMP · 20 พ.ย. 2025",
        review.NEWS,
    ),
]


def prompts(stage, role):
    if stage == 4:
        return [
            ("System", f"You are {ROLES[role]}. {periods.SYSTEM}"),
            ("Task · เมื่อขอคาดการณ์", periods.TASK[role]),
        ]
    if stage == 0:
        pairs = [("System · รับโจทย์", intake.INSTRUCTIONS)] if role == "chair" else []
        pairs.append(("System · ห้องประชุม", instructions(role)))
        pairs.extend((schema.__name__, committee.TASKS[schema]) for schema in GROUP[role])
        if role == "chair":
            pairs.append(("ตรวจร่างมติก่อนปิด", closing.CHECK_COVERAGE))
        if role in ("equity", "quant", "macro"):
            pairs.append(("เมื่อถูกเรียกกลับมาตรวจตัวเลข", closing.CHECK_ANSWER))
        return pairs
    module = (team, review, scenarios)[stage - 1]
    task = module.task_for(role) if module is review else module.TASK[role]
    return [("System", module.instructions(role)), ("Task", task)]


def handout():
    lines = ["# The Investment Chamber · ห้องทดลอง Prompt", INTRO, "## จากบรีฟสู่แผนพัฒนา"]
    for title, quote, plan in BRIEFS:
        lines.extend(["### " + title, "> " + quote, plan])
    for i, stage in enumerate(STAGES):
        lines.extend(["## " + stage, SOURCES[i]])
        for role in ROLES:
            lines.append("### " + ROLES[role])
            for label, body in prompts(i, role):
                lines.extend(["**" + label + "**", "~~~text\n" + body.strip() + "\n~~~"])
    lines.append("## บทพูดและตัวอย่างก่อน–หลัง · วาระ 008")
    for title, opening, before, proof, after, fix, name, url in CASES:
        lines.extend(
            [
                "### " + title,
                opening,
                "**ก่อนแก้**",
                before,
                proof,
                "**หลังแก้ · ถ้อยคำเรียบเรียงเพื่อสอน**",
                after,
                fix,
                f"[{name}]({url})",
            ]
        )
    lines.extend(
        [
            f"[10-Q]({review.SEC}) · [คำชี้แจง Q3]({review.CALL})",
            "## สาธิต",
            "เปิดตรวจหลักฐาน เลือกวาระที่มีผลครบ แล้วกดตรวจ เปลี่ยนไฟล์อนาคตและแทรกข้อความสองชุดโดยตรึงคำตอบเดิม ถ้า 6/6 ทั้งสองรอบ แปลว่าข้อความที่ส่งเข้า Agent.run ตรงกันในการทดลองนี้ ยังสรุปไม่ได้ว่าโมเดลไม่เคยเห็นงบจากการฝึก",
        ]
    )
    return "\n\n".join(lines) + "\n"


@st.fragment
def show_lesson():
    st.subheader("ถ้า AI บอกว่า “เพราะ” เราเชื่อได้แค่ไหน")
    st.caption(INTRO)
    st.download_button(
        "เก็บ Prompt และบทพูดทั้งสองเคส",
        handout(),
        file_name="Investment-Chamber-Prompts.md",
        mime="text/markdown",
        on_click="ignore",
    )
    with st.popover("บรีฟ Codex จริง 5 ช่วง และแผนที่ใช้พัฒนาระบบ"):
        for title, quote, plan in BRIEFS:
            st.markdown("**" + title + "**")
            st.markdown("> " + quote)
            st.caption(plan)
    left, right = st.columns(2)
    stage = left.selectbox(
        "ช่วงการประชุม",
        range(len(STAGES)),
        index=len(STAGES) - 1,
        format_func=lambda i: STAGES[i],
        key="lesson_stage",
    )
    role = right.selectbox("ผู้พูด", list(ROLES), format_func=lambda r: ROLES[r], key="lesson_role")
    st.caption(SOURCES[stage])
    for label, body in prompts(stage, role):
        st.markdown("**" + label + "**")
        st.code(body.strip(), language=None, wrap_lines=True)
    st.divider()
    st.subheader("ก่อนและหลังแก้ · วาระ 008")
    case = st.radio(
        "เลือกเคส", ["เหตุผลเกินหลักฐาน", "ข้อมูลเกินวันตัด"], horizontal=True, key="lesson_case"
    )
    idx = int(case == "ข้อมูลเกินวันตัด")
    title, opening, before, proof, after, fix, name, url = CASES[idx]
    st.markdown("### " + title)
    st.write(opening)
    a, b = st.columns(2)
    a.markdown("**ก่อนแก้ · " + ("สรุปเหตุการณ์" if idx else "คำตอบดิบของ Fund Manager") + "**")
    a.warning(before)
    b.markdown("**หลังแก้ · ตัวอย่างคำอธิบายสำหรับสอน**")
    b.success(after)
    st.write(proof)
    st.caption(fix)
    st.markdown(
        f"[{name}]({url})"
        + (f" · [10-Q]({review.SEC}) · [คำชี้แจง Q3]({review.CALL})" if idx else "")
    )
    st.info(
        "ลองต่อในแท็บตรวจหลักฐาน · เล่นซ้ำโดยเปลี่ยนข้อมูลอนาคตและตรึงคำตอบเดิม ตัวเลข 6/6 วัดความเหมือนของคำสั่งที่ส่งเข้าโมเดล ไม่ได้วัดความแม่นยำ"
    )
