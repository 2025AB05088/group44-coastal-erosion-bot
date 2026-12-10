"""Dialogue manager: multi-turn slot filling, routing, and reply wording.

Pipeline per turn: nlu.parse -> route by intent -> (ask for missing | tide -> validate -> save) -> reply

State lives in a plain dict (Streamlit keeps it in st.session_state), so every turn is reproducible in tests.
"""
import logging
import uuid
from datetime import date, datetime

from src import db, nlu, report, tide, units, validation
from src.schemas import REQUIRED_SLOTS, Status, local_tz

log = logging.getLogger("coastal")

TYPE_LABEL = {"shoreline": "shoreline", "cliff_top": "cliff top", "beach_elevation": "beach elevation"}
QUESTIONS = {
    "station": "Which station was this? (CE-01 to CE-06)",
    "time": "What time was it measured? (e.g. 'today 10:40' or 'yesterday 6:50am')",
    "type": "What did you measure: shoreline, cliff top or beach elevation?",
    "value": "What was the reading? (number and unit, e.g. 42.7 m)",
    "unit": "Which unit is {value} in: m, cm, mm or ft?",
}
HELP = ("I log coastal-erosion field observations and check them before they go into a field report.\n"
        "• Log: 'CE-03 shoreline 42.7 m at 10:40 today' (I'll ask for anything missing)\n"
        "• History: 'history CE-03'\n"
        "• Change a saved value: 'correct it to 41.2 m'. To replace a station, date, time or measurement type, "
        "discard the old reading by ID and log it again.\n"
        "• Resolve a flagged reading: 'note: <reason>' or 'discard #<id>'.\n"
        "• Report: 'submit report'. It is accepted only when no flags are open.\n"
        "Every action is labelled SUCCESS, SIMULATED, FAILED or PENDING_APPROVAL.")
RESOLVE_HINT = ("Reply 'note: <reason>' to keep it with an explanation, 'discard' to remove it, "
                "or send the corrected value (e.g. 'correct it to 41.2 m').")


def new_state() -> dict:
    return {"session_id": str(uuid.uuid4()), "slots": {}, "history": [],
            "awaiting": None, "pending_date": None, "needs_date": False, "pending_clock": None,
            "last_obs_id": None}


def handle_turn(user_text: str, state: dict) -> tuple[str, dict]:
    """Process one user message and return (reply, state). Never raises."""
    try:
        state["history"].append(user_text)
        parsed = nlu.parse(user_text, state)
        log.info("turn session=%s intent=%s parsed=%s", state["session_id"], parsed["intent"],
                 {k: parsed[k] for k in REQUIRED_SLOTS})
        handler = ROUTES.get(parsed["intent"], _fill_and_save)
        if parsed["intent"] == "correct_value" and state["slots"] and parsed["target_id"] is None:
            handler = _fill_and_save  # "actually 41.2 m" while still collecting -> just replace the slot
        reply = handler(parsed, state)
    except Exception as exc:  # the chat must never crash or claim false success
        log.exception("turn failed")
        reply = f"[{Status.FAILED}] Sorry, something went wrong ({exc}). Nothing was saved. Please try again."
    return reply, state


# ---------- formatting ----------

def _when(time_iso: str) -> str:
    return datetime.fromisoformat(time_iso).astimezone(local_tz()).strftime("%d %b %Y %H:%M %Z")


def _describe(o: dict) -> str:
    return f"{o['station']} {TYPE_LABEL[o['type']]} {o['value_m']:.2f} m at {_when(o['time'])}"


def _tide_line(t: dict) -> str:
    if t["status"] == Status.SUCCESS:
        return f"Tide {t['tide_m']:.2f} m ({t['trend']}) [{Status.SUCCESS}]"
    return f"Tide lookup [{Status.FAILED}]: {t['reason']}"


def _flags_block(flags: list[dict]) -> str:
    if not flags:
        return "No flags: the observation is clean."
    lines = "\n".join(f"⚠ {f['rule']}: {f['message']}" for f in flags)
    return f"{len(flags)} flag(s). This reading blocks report acceptance until resolved:\n{lines}\n{RESOLVE_HINT}"


# ---------- intents ----------

def _help(parsed, state):
    return HELP


def _ask(state, slot: str, prefix: str = "") -> str:
    state["awaiting"] = slot
    question = QUESTIONS[slot].format(value=state["slots"].get("value"))
    if slot == "time" and state.get("needs_date"):
        if clock := state.get("pending_clock"):
            question = f"What date was the {clock} reading taken? Please give the calendar date or say 'yesterday'."
        else:
            question = "What date and time was this measured? (e.g. 'yesterday 07:15' or '2026-11-30 07:15')"
    elif slot == "time" and state["pending_date"]:
        question = f"What time on {date.fromisoformat(state['pending_date']):%d %b}? (e.g. 10:40 or 1040)"
    have = _summary(state["slots"])
    return f"{prefix}{'Got it: ' + have + '. ' if have and not prefix else ''}{question}"


def _summary(slots: dict) -> str:
    """What we already know, in words: 'CE-01, shoreline, 40.1 m'."""
    parts = [slots.get("station"), TYPE_LABEL.get(slots.get("type"))]
    if "value" in slots:
        parts.append(f"{slots['value']:g} {slots.get('unit') or ''}".strip())
    if "time" in slots:
        parts.append(_when(slots["time"]))
    return ", ".join(p for p in parts if p)


def _fill_and_save(parsed, state):
    slots = state["slots"]
    ambiguity = parsed["ambiguous"]
    state["needs_date"] = parsed["needs_date"]
    state["pending_clock"] = parsed["pending_clock"]
    if parsed["date"]:
        state["pending_date"] = parsed["date"]
    elif parsed["needs_date"] or parsed["time"]:
        state["pending_date"] = None
    if parsed["date"] or parsed["time_error"] or "time" in ambiguity or "date" in ambiguity:
        slots.pop("time", None)
    for slot in ambiguity:
        slots.pop(slot, None)
    new = {k: parsed[k] for k in REQUIRED_SLOTS if parsed.get(k) is not None}

    if not new and not ambiguity and not parsed["date"] and not parsed["time_error"]:
        if not slots:
            return "Sorry, I didn't understand that. Type 'help' to see what I can do."
        return _ask(state, state["awaiting"] or _missing(slots)[0], "Sorry, I didn't catch that. ")

    slots.update(new)
    if "station" in new and not db.station_exists(slots["station"]):
        bad = slots.pop("station")
        return _ask(state, "station", f"[{Status.FAILED}] {bad} is not a registered station "
                                      f"(known: {', '.join(db.list_stations())}). ")

    if parsed["time_error"]:
        return _ask(state, "time", f"[{Status.FAILED}] {parsed['time_error']} ")
    if "date" in ambiguity:
        return _ask(state, "time", f"You mentioned more than one date ({', '.join(ambiguity['date'])}). ")
    if ambiguity:
        slot, options = next(iter(ambiguity.items()))
        shown = ", ".join(f"{v[0]} {v[1]}" if isinstance(v, tuple) else str(v) for v in options)
        state["awaiting"] = slot
        return f"You mentioned more than one {slot} ({shown}). Which one is right?"

    if missing := _missing(slots):
        return _ask(state, missing[0])

    value_m = units.to_metres(slots["value"], slots["unit"])
    obs = {"station": slots["station"], "time": slots["time"], "type": slots["type"], "value_m": value_m}
    converted = f" (from {slots['value']:g} {slots['unit']})" if slots["unit"] != "m" else ""
    state.update(slots={}, awaiting=None, pending_date=None, needs_date=False, pending_clock=None)

    tide_ctx = tide.get_tide(obs["station"], obs["time"])
    flags = validation.validate(obs, tide_ctx, db.recent_observations(obs["station"], limit=20))
    saved = db.save_observation(obs, tide_ctx, flags, state["session_id"])
    if saved["status"] != Status.SUCCESS:
        return f"[{Status.FAILED}] Could not save {_describe(obs)}: {saved['reason']}. Nothing was saved. Please send it again."
    state["last_obs_id"] = saved["id"]
    kind = "as FLAGGED" if flags else "as CLEAN"
    return (f"[{Status.SUCCESS}] Saved observation #{saved['id']} {kind}: {_describe(obs)}{converted}.\n"
            f"{_tide_line(tide_ctx)}\n{_flags_block(flags)}")


def _missing(slots: dict) -> list[str]:
    return [s for s in REQUIRED_SLOTS if s not in slots]


def _target(parsed, state):
    """The observation the user means: '#12' if given, else the last one saved in this conversation."""
    obs_id = parsed["target_id"] or state["last_obs_id"]
    if obs_id is None:
        return None, f"[{Status.FAILED}] There is no observation in this conversation to change yet."
    obs = db.get_observation(obs_id)
    if obs is None or obs["status"] == "DISCARDED":
        return None, f"[{Status.FAILED}] Observation #{obs_id} was not found."
    if obs["session_id"] != state["session_id"]:
        return None, f"[{Status.FAILED}] Observation #{obs_id} belongs to another session. I can only change your own."
    return obs, None


def _correct(parsed, state):
    obs, error = _target(parsed, state)
    if error:
        return error
    mentioned = {k: parsed[k] for k in ("station", "type", "time") if parsed[k] is not None}
    if "time" in mentioned:
        mentioned["time"] = db.to_utc_iso(mentioned["time"])
    metadata_differs = any(value != obs[key] for key, value in mentioned.items())
    if (metadata_differs or parsed["date"] or parsed["time_error"]
            or parsed["ambiguous"].keys() & {"station", "type", "time", "date"}):
        return (f"[{Status.FAILED}] Only the measurement value of saved observation #{obs['id']} can be corrected. "
                "To change its station, measurement type, date or time, "
                f"use 'discard #{obs['id']}' and log the corrected reading.")
    if parsed["value"] is None or parsed["unit"] is None:
        return f"What is the corrected value for #{obs['id']}? Give one number and unit, e.g. 'correct it to 41.2 m'."
    new_value = units.to_metres(parsed["value"], parsed["unit"])
    candidate = {**obs, "value_m": new_value}
    tide_ctx = tide.get_tide(obs["station"], obs["time"])
    flags = validation.validate(candidate, tide_ctx, db.recent_observations(obs["station"], limit=20))
    saved = db.update_observation(obs["id"], new_value, flags, reason="user correction")
    if saved["status"] != Status.SUCCESS:
        return f"[{Status.FAILED}] Correction not saved: {saved['reason']}."
    return (f"[{Status.SUCCESS}] Corrected #{obs['id']}: {obs['value_m']:.2f} m -> {new_value:.2f} m "
            f"(old value kept in the audit log).\n{_flags_block(flags)}")


def _resolve(parsed, state):
    discard = parsed["action"] == "discard"
    if discard and "station" in parsed["ambiguous"]:
        return f"[{Status.FAILED}] More than one station was mentioned. Use 'discard #<id>' to select a reading."
    obs, error = _target(parsed, state)
    if error:
        return error
    if discard:
        if parsed["station"] and parsed["station"] != obs["station"]:
            return (f"[{Status.FAILED}] Observation #{obs['id']} is at {obs['station']}. "
                    f"Use 'discard #<id>' for the {parsed['station']} reading you meant.")
        done = db.discard_observation(obs["id"])
        if done["status"] != Status.SUCCESS:
            return f"[{Status.FAILED}] Could not discard #{obs['id']}: {done['reason']}."
        return f"[{Status.SUCCESS}] Discarded #{obs['id']}. It stays in the audit log but not in the report."
    if obs["status"] != "FLAGGED":
        return f"Observation #{obs['id']} has no open flags, so there is nothing to resolve."
    if not parsed["note"]:
        return "Please add the reason, e.g. 'note: marker re-surveyed after the storm'."
    done = db.resolve_observation(obs["id"], parsed["note"])
    if done["status"] != Status.SUCCESS:
        return f"[{Status.FAILED}] Could not save the note: {done['reason']}."
    return f"[{Status.SUCCESS}] Kept #{obs['id']} with your note. Its flags are resolved and no longer block the report."


def _history(parsed, state):
    station = parsed["station"] or state["slots"].get("station")
    if not station:
        return "Which station? e.g. 'history CE-03'."
    if not db.station_exists(station):
        return f"[{Status.FAILED}] {station} is not a registered station (known: {', '.join(db.list_stations())})."
    rows = db.recent_observations(station, limit=5)
    if not rows:
        return f"No observations recorded for {station} yet."
    lines = []
    for o in rows:
        tide_txt = f", tide {o['tide_m']:.2f} m" if o["tide_m"] is not None else ""
        flags = f" ({', '.join(f['rule'] for f in o['flags'])})" if o["flags"] else ""
        lines.append(f"• #{o['id']} {_when(o['time'])}: {TYPE_LABEL[o['type']]} {o['value_m']:.2f} m{tide_txt}, {o['status']}{flags}")
    return f"[{Status.SUCCESS}] Last {len(rows)} observations for {station}:\n" + "\n".join(lines)


def _submit(parsed, state):
    result = report.submit_report(state["session_id"])
    if result["status"] == Status.FAILED:
        return f"[{Status.FAILED}] Report not submitted: {result['reason']}."
    if result["status"] == Status.SUCCESS:
        return (f"[{Status.SUCCESS}] Field report #{result['report_id']} ACCEPTED "
                f"with {result['observations']} observation(s).")
    flags = "\n".join(f"⚠ #{f['observation_id']} {f['station']} {f['rule']}: {f['message']}" for f in result["open_flags"])
    return (f"[{Status.PENDING_APPROVAL}] Field report #{result['report_id']} is on hold: "
            f"{len(result['open_flags'])} open flag(s).\n{flags}\n"
            f"[{Status.SIMULATED}] Supervisor notified for review (no real message is sent in Phase I).\n"
            "Resolve each flag ('note #<id>: <reason>', 'discard #<id>' or a correction) and submit again.")


ROUTES = {"help": _help, "submit_report": _submit, "query_history": _history,
          "correct_value": _correct, "resolve_flag": _resolve}
