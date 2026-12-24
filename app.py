"""Six-agent workspace and saved decisions."""

import streamlit as st

from investment_chamber.room import journal, workspace
from investment_chamber.room.period_view import show_period

st.set_page_config(page_title="The Investment Chamber", layout="wide")
workspace.brand()
room_tab, journal_tab = st.tabs(
    ["ห้องประชุม", "Investment Journal"], key="main_navigation", on_change="rerun"
)
if journal_tab.open:
    with journal_tab:
        journal.show_journal()
else:
    with room_tab:
        show_period()
