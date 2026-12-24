"""Small shared controls and the six live participant states."""

from html import escape
from urllib.parse import quote

import streamlit as st

from investment_chamber.agents import ROLES
from investment_chamber.workflows import period_debate as debate
from investment_chamber.workflows import periods as p

TASKS = {
    "macro": "ดูภาพธุรกิจ",
    "quant": "ตรวจอัตราเติบโต",
    "equity": "วิเคราะห์กำไร",
    "risk": "ทักท้วงหลักฐาน",
    "manager": "เสนอข้อสรุป",
    "chair": "พิจารณามติ",
}


ICONS = {
    "chair": "M3 9 12 3 21 9Z M5 12v6m5-6v6m4-6v6m5-6v6M3 21h18",
    "risk": "M12 2 3.5 5v6q0 7 8.5 11 8.5-4 8.5-11V5zM8 12l3 3 5-6",
    "manager": "M3 7h18v13H3zM8 7V4h8v3M3 11l9 3 9-3M12 12v4",
    "macro": "M22 12a10 10 0 1 1-20 0 10 10 0 1 1 20 0M2 12h20M12 2q-9 10 0 20 9-10 0-20",
    "quant": "M3 3v18h18M6 14l5-6 4 3 6-7m-5 0h5v5M8 18v-1m5 1v-4m5 4v-6",
    "equity": "M14 21H4V3h11l4 4v3M8 8h5M8 12h3M20 15a4 4 0 1 1-8 0 4 4 0 1 1 8 0M19 18l3 3",
}


def brand():
    rules = []
    for role, path in ICONS.items():
        svg = f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="black" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="{path}"/></svg>'
        rules.append(
            f'.tic-{role} .tic-icon{{mask:url("data:image/svg+xml,{quote(svg)}") center/contain no-repeat}}'
        )
    st.html("<style>" + "".join(rules) + "</style>")
    st.html("""
    <style>
    .stMainBlockContainer{max-width:1080px;padding-top:3.6rem;padding-bottom:4rem}
    .qa-thread{display:flex;flex-direction:column;gap:0;background:#fff;color:#18394a;border:1px solid #d9e5e6;border-radius:18px;padding:clamp(12px,2vw,22px);line-height:1.65;overflow-wrap:anywhere;font-size:16px}
    .qa-user{align-self:flex-end;max-width:93%;background:#e8f0fa;color:#15385b;padding:12px 18px;border-radius:16px 16px 3px 16px;margin-bottom:14px}
    .qa-user b,.qa-result b{font-size:13px;color:#416184}
    .qa-result{background:#e9f8f2;color:#11483e;padding:13px 18px;border-radius:3px 16px 16px 16px;margin-bottom:6px;font-weight:600}
    .qa-result b{color:#13725d}
    .qa-result div+div{margin-top:5px}
    .qa-thread a,.qa-thread a:visited{color:inherit;text-decoration:underline;text-decoration-color:#8fbab5;text-underline-offset:3px}
    .qa-thread a:hover{color:#087a62}
    .qa-row{display:flex;gap:12px;padding:15px 2px 13px;align-items:flex-start}
    .qa-row+.qa-row{border-top:1px solid #e5edef}
    .qa-row b{font-size:15px;margin-right:10px}
    .qa-routing{background:#eff5f9;border-left:3px solid #58849c;color:#21435b;padding:6px 12px;font-size:14px;margin-top:3px}.qa-routing b{display:inline-block;min-width:75px}
    .qa-avatar{background:#ebf2f7;color:#305169;flex:0 0 36px;height:36px;display:grid;place-items:center;border-radius:50%}
    .qa-avatar .tic-icon{width:20px;height:20px;grid-row:auto}
    .qa-row.tic-chair .qa-avatar{background:#126554;color:white}
    .qa-row small,.qa-legacy,.qa-progress{font-size:14px;color:#536d7a}
    .qa-legacy,.qa-progress{padding:10px 0 0}
    .qa-tag{display:inline-block;font-size:13px;padding:2px 9px;border-radius:10px;background:#def4e9;color:#125742;font-weight:600}
    .qa-tag.qa-pending{background:#fff1ce;color:#744900}
    @media(max-width:600px){.qa-row{gap:8px}.qa-avatar{flex-basis:28px;height:28px}.qa-user{max-width:100%}.qa-thread{font-size:15px}}
    .tic-brand{display:flex;gap:12px;align-items:center;font-size:21px;letter-spacing:-.55px;font-weight:720}
    .tic-brand span{display:inline-grid;place-items:center;background:#103c41;color:#a5f0d4;border-radius:10px;width:36px;height:36px;font-size:15px;letter-spacing:1px}
    .stTabs [role=tab][aria-selected=true]{color:#168875}
    .stTabs [data-baseweb=tab-highlight]{background:#168875}
    .stButton button[kind=primary]{background:#116958;border-color:#116958;color:white}
    .stButton button[kind=primary]:hover{background:#08483f;color:white}
    .st-key-composer{border-radius:18px;background:rgba(103,163,150,.07);padding:20px}
    .st-key-period_query input{font-size:1.08rem;min-height:52px}
    .st-key-examples button{border-radius:24px;padding:6px 16px}
    .st-key-examples button p{font-size:14px}
    div:has(> .st-key-agent_panel .tic-running){position:sticky;top:3.8rem;z-index:10;background:var(--st-background-color,#fff);padding-block:6px;box-shadow:0 6px 10px -10px #123c4666}
    .st-key-brief_ready{border:1px solid #66c39b;border-left:5px solid #12835f;border-radius:14px;background:#e6faef;padding:16px 18px;color:#0b4838;box-shadow:0 4px 14px #08644810}
    .st-key-brief_ready [data-testid=stCaptionContainer] p{color:#2b6555}
    .tic-verified{display:flex;align-items:center;gap:12px;color:#0b4838;line-height:1.55}
    .tic-verified strong{display:block;font-size:20px}
    .tic-verified span{color:#fff;background:#0e855d;font-size:24px;font-weight:700;border-radius:50%;width:40px;height:40px;display:grid;place-items:center;flex-shrink:0}
    .st-key-check_brief button,.st-key-start_reviewed button{min-height:44px}
    @media(prefers-reduced-motion:no-preference){
      .st-key-composer button,.st-key-issuer_shelf button{transition:transform .13s,box-shadow .13s,background-color .18s}
      .st-key-composer button:not(:disabled):hover,.st-key-issuer_shelf button:not(:disabled):hover{transform:translateY(-2px);box-shadow:0 4px 10px #113e4525}
      .st-key-composer button:not(:disabled):active,.st-key-issuer_shelf button:not(:disabled):active{transform:scale(.96)}
      .st-key-brief_ready{animation:tic-appear .32s ease-out}
      .tic-verified span{animation:tic-check .45s ease-out}
      @keyframes tic-appear{from{opacity:.25;transform:translateY(-7px)}to{opacity:1;transform:none}}
      @keyframes tic-check{0%{transform:scale(.3)}65%{transform:scale(1.15)}100%{transform:scale(1)}}
    }
    .tic-head{display:flex;align-items:center;justify-content:space-between;gap:6px;flex-wrap:wrap;margin-bottom:8px;font-size:14px}
    .tic-head strong{font-size:16px}
    .tic-last{font-size:13px;line-height:1.55;margin:8px 0 0;overflow-wrap:anywhere;max-height:4.7em;overflow:auto}
    .tic-grid{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:18px 12px;position:relative;isolation:isolate}
    .tic-chair{grid-area:1/2}
    .tic-manager{grid-area:2/2}
    .tic-risk{grid-area:2/3}
    .tic-macro{grid-area:3/1}
    .tic-quant{grid-area:3/2}
    .tic-equity{grid-area:3/3}
    .tic-wire{position:relative;z-index:-1;pointer-events:none}
    .tic-wire.top{grid-area:1/2/3/4;margin:0 calc(25% - 3px);background:linear-gradient(#91a8b5,#91a8b5) left center/2px 55% no-repeat}
    .tic-wire.top:before{content:"";position:absolute;inset:22% 0 25% 0;border-top:2px solid #91a8b5;border-right:2px solid #91a8b5;border-radius:0 12px 0 0}
    .tic-wire.bottom{grid-area:2/1/4/4;margin:0 calc(16.6667% - 4px);background:linear-gradient(#91a8b5,#91a8b5) center/2px 55% no-repeat}
    .tic-wire.bottom:before{content:"";position:absolute;inset:calc(50% - 1px) 0 22%;border:2px solid #91a8b5;border-bottom:none;border-radius:8px 8px 0 0}
    .tic-icon{width:25px;height:25px;background:currentColor;grid-row:1/3;align-self:center}
    .tic-matrix{background:#f1f6f8;padding:14px 18px;border:1px solid #dce6ec;border-radius:18px;color:#153247;container-type:inline-size}
    .tic-matrix .tic-grid{max-width:840px;margin:auto}
    .tic-seat{border-radius:12px;padding:9px 11px;display:grid;grid-template-columns:auto 1fr auto;align-items:center;gap:2px 8px;box-shadow:0 2px 3px #17374b08;border:1px solid #d9e3e6;color:#17374b;background:white;font-size:13px}
    .tic-seat b{font-size:14px;grid-column:2/-1;grid-row:1}
    .tic-seat span{grid-row:2;grid-column:2}
    .tic-seat small{grid-column:3;grid-row:2;display:flex;align-items:center;gap:6px;font-size:12px;font-weight:600}
    .tic-seat i{display:inline-grid;place-items:center;font-style:normal;font-size:11px;width:22px;height:22px;border-radius:50%;color:#475d6b;background:#edf2f6}
    .tic-seat.done i{background:#147354;color:white}
    .tic-seat.failed i{background:#b2372a;color:white}
    .tic-seat.busy i{background:#ffdc72;color:#5d4100;outline:2px solid #e5ac22}
    @media(prefers-reduced-motion:no-preference){.tic-seat.busy i{animation:tic-pulse 1.5s ease-in-out infinite}}
    @keyframes tic-pulse{50%{box-shadow:0 0 0 5px #ffd4536b}}

    .tic-seat.done{background:#cbf6dc;border-color:#78d5a7;color:#105739}
    .tic-seat.busy{background:#fff1be;border-color:#eac051;color:#805400}
    .tic-seat.failed{background:#ffe2df;border-color:#ee948b;color:#982820}
    @container(max-width:750px){.tic-seat{grid-template-columns:1fr;justify-items:center;padding:6px 2px;gap:2px;text-align:center}.tic-seat b,.tic-seat small,.tic-seat span,.tic-seat .tic-icon{grid-column:auto;grid-row:auto}.tic-seat .tic-icon{width:18px;height:18px}.tic-seat b{font-size:12px}.tic-seat small,.tic-seat span{font-size:11px}.tic-seat i{width:15px;height:15px;font-size:10px}.tic-head{font-size:12px}.tic-head strong{font-size:14px}}
    @container(max-width:480px){.tic-seat .tic-icon{width:15px;height:15px}.tic-seat small{gap:3px}.tic-seat b{line-height:1.15}.tic-grid{column-gap:6px}.tic-wire.bottom{margin:0 calc(16.6667% - 2px)}.tic-wire.top{margin:0 calc(25% - 1.5px)}}
    @media(max-width:620px){.tic-matrix{padding:10px 7px}.st-key-composer{padding:12px}.stMainBlockContainer{padding-inline:1rem}}
    @media(max-height:500px){div:has(> .st-key-agent_panel .tic-running){position:static}}
    </style>
    <div class="tic-brand"><span>IC</span>The Investment Chamber</div>
    """)


def monitor(log, active=None, failed=False, saved=False):
    done = {turn["role"]: turn for turn in log}
    cards = []
    for role in p.ORDER:
        state, label = "", "รอคิว"
        if role == active:
            state, label = ("failed", "ติดปัญหา") if failed else ("busy", "กำลังคิด")
        elif role in done:
            state, label = "done", ("ตอบแล้ว" if not saved else "เสร็จแล้ว")
        badge = {"done": "✓", "failed": "!", "busy": "…"}.get(state, "·")
        cards.append(
            f'<div class="tic-seat {state} tic-{role}"><div class="tic-icon" aria-hidden="true"></div><b>{ROLES[role]}</b><span>{TASKS[role]}</span><small><i>{badge}</i>{label}</small></div>'
        )
    stage = (
        "บันทึกแล้ว"
        if saved
        else "หยุดก่อนบันทึก"
        if failed
        else "กำลังสรุปและบันทึก"
        if log and debate.kind(log[-1]) == "Close"
        else f"{ROLES[active]} กำลังทำงาน"
        if active
        else "กำลังประชุม"
        if done
        else "รอเริ่มประชุม"
    )
    if log and debate.kind(log[0]) == "Opening":
        count = debate.rounds(log)
        if active and not failed:
            _, phase = debate.next_turn(log)
            count += int(phase in ("Revision", "Recall"))
            stage = f"{ROLES[active]} · {debate.PHASES[phase]}"
        elif not saved and not failed and debate.kind(log[-1]) != "Close":
            stage = debate.PHASES[debate.kind(log[-1])]
        stage += f" · {len(log)} ข้อความ" + (f" · รอบ {count}" if count else "")
    running = "tic-running" if (active or done) and not (saved or failed) else ""
    last = ""
    if log and not saved:
        speaker = ROLES[log[-1]["role"]]
        last = f'<div class="tic-last"><b>{speaker}</b> · {escape(log[-1]["point"])}</div>'
    st.html(
        f'<div class="tic-matrix {running}" role="status" aria-live="polite">'
        f'<div class="tic-head"><strong>Six Agents · ทีมวิเคราะห์</strong><span>{stage} · พูดแล้ว {len(done)}/6</span></div>'
        f'<div class="tic-grid"><div class="tic-wire top"></div><div class="tic-wire bottom"></div>{"".join(cards)}</div>{last}</div>'
    )


class TeamPanel:
    """Replace only the contents of one slot, including during a group chat."""

    def __init__(self):
        self.slot = st.empty()
        self.active = None
        self.turns = []
        self.thread_slot = None
        self.draw()

    def start_thread(self, slot, brief, src):
        self.thread_slot = slot
        self.brief = brief.model_dump()
        self.source = src

    def draw(self, **flags):
        with self.slot:
            monitor(self.turns, self.active, **flags)
        if self.thread_slot is not None and not flags.get("saved"):
            from investment_chamber.room.conversation import thread

            self.thread_slot.html(
                thread(
                    self.brief,
                    self.source,
                    self.turns,
                    active=self.active,
                    failed=flags.get("failed", False),
                )
            )

    def update(self, role, log):
        self.active = role
        self.turns = list(log)
        self.draw()

    def saved(self, turns):
        if self.thread_slot is not None:
            self.thread_slot.empty()
            self.thread_slot = None
        self.turns = turns
        self.active = None
        self.draw(saved=True)


def open_journal():
    st.session_state.main_navigation = "Investment Journal"


def recent():
    import sqlite3

    from investment_chamber.room import journal

    try:
        rows = journal.history()
    except (sqlite3.Error, ValueError, KeyError):
        st.caption("อ่านประวัติไม่ได้ ลองตรวจใน Investment Journal")
        return
    if not rows:
        return
    m = rows[0]
    pred = m["forecast"]
    with st.container(border=True):
        left, right = st.columns([3, 1], vertical_alignment="center")
        left.caption(
            "ประชุมล่าสุด · "
            + journal.day(m["stamp"])
            + " เวลา "
            + m["stamp"][11:16]
            + " น. · "
            + m["group"]
        )
        left.markdown(f"**{m['ticker']} · {journal.period(m['source']['key'])}**")
        if pred is not None:
            left.write(f"คาดรายได้ {journal.period(m['target'])} ที่ {journal.amount(pred)} ล้านดอลลาร์")
        else:
            left.text(m["brief"]["question"])
        right.button("ดูมติและหลักฐาน", on_click=open_journal, width="stretch")
