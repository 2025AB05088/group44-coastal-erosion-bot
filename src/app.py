"""Streamlit chat UI.

Owner: M1
Run from the repo root:  streamlit run src/app.py
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))  # so "src" imports work under streamlit

from dotenv import load_dotenv

load_dotenv()  # before importing src modules, so they see .env values

import streamlit as st  # noqa: E402

from src import db  # noqa: E402
from src.dialogue import handle_turn, new_state  # noqa: E402
from src.logging_setup import setup_logging  # noqa: E402

setup_logging()
st.set_page_config(page_title="Group 44 - Coastal-Erosion Field Coordinator", page_icon="🌊")
st.title("🌊 Coastal-Erosion Field Coordinator")
st.caption("Log field observations. Every action is labelled SUCCESS / SIMULATED / FAILED / PENDING_APPROVAL.")

if not Path(db.db_path()).exists():
    st.error(f"Database not found at {db.db_path()}. Run `python data/seed.py` first, then reload.")
    st.stop()

if "state" not in st.session_state:
    st.session_state.state = new_state()
    st.session_state.messages = [("assistant", "Hi! Send a field note, e.g. 'CE-03 shoreline 42.7 m at 10:40 today', "
                                               "or type 'help'.")]

with st.sidebar:
    st.subheader("Conversation memory")
    state = st.session_state.state
    st.json({"session_id": state["session_id"][:8], "collected_slots": state["slots"],
             "waiting_for": state["awaiting"], "pending_date": state["pending_date"],
             "last_observation": state["last_obs_id"]})
    if st.button("New session"):
        del st.session_state["state"]
        st.rerun()

for role, text in st.session_state.messages:
    st.chat_message(role).text(text)

if prompt := st.chat_input("e.g. CE-03 shoreline 42.7 m at 10:40 today"):
    reply, st.session_state.state = handle_turn(prompt, st.session_state.state)
    st.session_state.messages += [("user", prompt), ("assistant", reply)]
    st.rerun()
