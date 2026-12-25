"""Six-agent workspace and saved decisions."""

import streamlit as st

from investment_chamber.room import journal, workspace
from investment_chamber.room.period_view import show_period
from investment_chamber.runtime import current_provider, provider_scope


def reset_agenda():
    for key in ("checked_brief", "chair_signature", "chair_agenda", "chair_note"):
        st.session_state.pop(key, None)


st.set_page_config(page_title="The Investment Chamber", layout="wide")
workspace.brand()
providers = {"chatgpt": "ChatGPT · GPT-6.3 Astra Light", "local": "Qwen Local"}
provider = st.radio(
    "โมเดลของคณะกรรมการ",
    list(providers),
    index=list(providers).index(current_provider()),
    format_func=providers.get,
    horizontal=True,
    key="committee_provider",
    on_change=reset_agenda,
)
if provider == "chatgpt":
    st.caption(
        "เมื่อกดตรวจโจทย์ ค้นงบทางการ เริ่มประชุม หรือขอสรุปย้อนหลัง ระบบจะส่งคำถาม หลักฐานทางการเงิน "
        "และบทสนทนาที่เกี่ยวข้องไปยัง ChatGPT ผ่าน Codex CLI โดยใช้โควตาตามแพ็กเกจ ไม่ต้องใช้ API key"
    )
else:
    st.caption("คณะกรรมการใช้ Qwen บนเครื่องผ่าน MLX · เปิด Start-Qwen.command ก่อนตรวจโจทย์")
with provider_scope(provider):
    room_tab, journal_tab = st.tabs(
        ["ห้องประชุม", "Investment Journal"], key="main_navigation", on_change="rerun"
    )
    if journal_tab.open:
        with journal_tab:
            journal.show_journal()
    else:
        with room_tab:
            show_period()
