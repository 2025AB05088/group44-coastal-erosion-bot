"""Streamlit chat UI.

Run from the repo root:  streamlit run src/app.py
"""
import re
import sqlite3
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))  # so "src" imports work under streamlit

from dotenv import load_dotenv

load_dotenv()  # before importing src modules, so they see .env values

import streamlit as st  # noqa: E402

from data import seed  # noqa: E402
from src import db  # noqa: E402
from src.dialogue import handle_turn, new_state  # noqa: E402
from src.logging_setup import setup_logging  # noqa: E402
from src.schemas import local_tz  # noqa: E402

STATUS_COLOUR = {"SUCCESS": "green", "SIMULATED": "blue", "PENDING_APPROVAL": "orange", "FAILED": "red"}
SLOT_LABEL = {"station": "Station", "time": "Time", "type": "Measurement", "value": "Value", "unit": "Unit"}
EXAMPLES = ["CE-03 shoreline 42.7 m at 10:40 today", "CE-05 cliff top 1250 cm yesterday 9am",
            "show history for CE-01", "help"]
_MD_SPECIAL = re.compile(r"([\\`*_~$#<>|\[\]])")
_TAG = re.compile(r"\[(" + "|".join(STATUS_COLOUR) + r")\]")


def to_markdown(reply: str) -> str:
    """Bot text -> safe Markdown: escape user/bot text, turn [STATUS] tags into coloured badges, keep line breaks."""
    parts = _TAG.split(reply)  # even items: plain text, odd items: status names
    md = "".join(f":{STATUS_COLOUR[p]}-badge[{p}]" if i % 2 else _MD_SPECIAL.sub(r"\\\1", p)
                 for i, p in enumerate(parts))
    return md.replace("\n", "  \n")


def _slot_text(key: str, value) -> str:
    if key == "time":
        try:
            return datetime.fromisoformat(value).astimezone(local_tz()).strftime("%d %b, %H:%M")
        except (TypeError, ValueError):
            return str(value)
    return str(value).replace("_", " ")


setup_logging()
st.set_page_config(page_title="Group 44 - Coastal-Erosion Field Coordinator", page_icon="🌊")
st.title("Coastal-Erosion Field Coordinator")
st.caption("Group 44: log, check and report shoreline, cliff-top and beach-elevation readings.")
st.markdown("Status labels: :green-badge[SUCCESS] saved, :blue-badge[SIMULATED] notice only, "
            ":orange-badge[PENDING_APPROVAL] report on hold, :red-badge[FAILED] nothing saved")

def _db_ready() -> bool:
    """True when the database exists and its synthetic tide table still covers the next hour."""
    if not Path(db.db_path()).exists():
        return False
    soon = (datetime.now(timezone.utc) + timedelta(hours=1)).replace(microsecond=0).isoformat()
    conn = db.connect()
    try:
        last = conn.execute("SELECT MAX(observed_at) FROM tide_readings").fetchone()[0]
    except sqlite3.Error:
        return False
    finally:
        conn.close()
    return bool(last) and last >= soon


if not _db_ready():
    # Missing or out of date (tides only run 2 days ahead): rebuild the synthetic data, seed 44.
    # ponytail: rebuilding also clears observations saved earlier; fine for a synthetic demo.
    seed.build()
    st.toast("Synthetic database rebuilt for today (seed 44).")

if "state" not in st.session_state:
    st.session_state.state = new_state()
    st.session_state.messages = [("assistant", "Hi! Send a field note, e.g. 'CE-03 shoreline 42.7 m at 10:40 today', "
                                               "or type 'help'.")]

with st.sidebar:
    state = st.session_state.state
    session_obs = db.session_observations(state["session_id"])
    latest = session_obs[-1] if session_obs else None
    fields = state["slots"]

    st.header("Conversation memory")
    if latest and not fields and state["awaiting"] is None:
        fields = {
            "station": latest["station"],
            "time": latest["time"],
            "type": latest["type"],
            "value": latest["value_m"],
            "unit": "m",
        }
        st.caption("Showing the latest saved observation in this session.")
    else:
        st.caption("Showing the fields collected for the current observation.")

    for key, label in SLOT_LABEL.items():
        value, waiting = fields.get(key), state["awaiting"] == key
        if value is not None:
            st.markdown(f"**{label}:** {to_markdown(_slot_text(key, value))}")
        elif waiting:
            st.markdown(f"**{label}:** :orange[waiting for your answer]")
        else:
            st.markdown(f"**{label}:** :gray[not given yet]")
    st.caption(f"Date carried over: {state['pending_date'] or 'none'}  \n"
               f"Latest saved observation: {'#' + str(latest['id']) if latest else 'none'}")

    st.subheader("This session's observations")
    if session_obs:
        st.dataframe([{"#": o["id"], "Station": o["station"], "m": round(o["value_m"], 2),
                       "Status": o["status"]} for o in session_obs],
                     hide_index=True, width="stretch")
    else:
        st.caption("None yet. They are listed here and go into your field report.")

    with st.expander("Stations"):
        st.dataframe([{"Station": s[0], "Name": s[1], "Tide gauge": "yes" if s[5] else "offline"}
                      for s in seed.STATIONS], hide_index=True, width="stretch")
    with st.expander("Raw state (JSON)"):
        st.json({k: v for k, v in state.items() if k != "history"} | {"turns": len(state["history"])})

    if st.button("New session", type="primary", width="stretch"):
        for key in ("state", "example"):
            st.session_state.pop(key, None)
        st.rerun()
    st.caption("Data: synthetic only (seed 44). Times: IST.")

for role, text in st.session_state.messages:
    st.chat_message(role).markdown(to_markdown(text))

prompt = st.chat_input("e.g. CE-03 shoreline 42.7 m at 10:40 today")
if len(st.session_state.messages) == 1:  # fresh chat: offer one-click examples
    prompt = prompt or st.pills("Try an example", EXAMPLES, key="example")

if prompt:
    reply, st.session_state.state = handle_turn(prompt, st.session_state.state)
    st.session_state.messages += [("user", prompt), ("assistant", reply)]
    st.rerun()
