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
        "• Clear an unfinished reading: 'cancel reading', 'cancel' or 'never mind'.\n"
        "• Report: 'submit report'. It is accepted only when no flags are open.\n"
        "Every backend outcome is labelled SUCCESS, SIMULATED, FAILED or PENDING_APPROVAL.")
RESOLVE_HINT = ("Reply 'note: <reason>' to keep it with an explanation, 'discard' to remove it, "
                "or send the corrected value (e.g. 'correct it to 41.2 m').")


def new_state() -> dict:
    return {"session_id": str(uuid.uuid4()), "slots": {}, "history": [],
            "awaiting": None, "pending_date": None, "needs_date": False, "pending_clock": None,
            "last_obs_id": None, "pending_correction": None}


def handle_turn(user_text: str, state: dict) -> tuple[str, dict]:
    """Process one user message and return (reply, state). Exceptions become a FAILED reply."""
    state["turn_writes"] = []  # database writes finished in this turn, so a later error is reported honestly
    try:
        state["history"].append(user_text)
        parsed = nlu.parse(user_text, state)
        log.info("turn session=%s intent=%s parsed=%s", state["session_id"], parsed["intent"],
                 {k: parsed[k] for k in REQUIRED_SLOTS})
        if parsed["invalid_target"] and parsed["intent"] in {"correct_value", "resolve_flag"}:
            if parsed["intent"] == "correct_value":
                state["pending_correction"] = None
            return f"[{Status.FAILED}] Give a numeric observation ID, for example #21.", state
        if "target_id" in parsed["ambiguous"]:
            if parsed["intent"] == "correct_value":
                state["pending_correction"] = None
            return f"[{Status.FAILED}] Please give one observation ID at a time.", state
        if pending := state.get("pending_correction"):
            if parsed["intent"] == "unknown":
                return _correction_unit_question(pending), state
            if parsed["intent"] == "log_observation":
                state["pending_correction"] = None
        handler = ROUTES.get(parsed["intent"], _fill_and_save)
        if parsed["intent"] == "correct_value" and state["slots"] and parsed["target_id"] is None:
            handler = _fill_and_save  # "actually 41.2 m" while still collecting -> just replace the slot
        reply = handler(parsed, state)
    except Exception as exc:  # the chat must never crash or claim false success
        log.exception("turn failed")
        if done := state.get("turn_writes"):
            reply = (f"[{Status.FAILED}] Sorry, something went wrong ({exc}) after {', '.join(done)}. "
                     "Check the station history before sending it again.")
        else:
            reply = f"[{Status.FAILED}] Sorry, something went wrong ({exc}). Nothing was saved. Please try again."
    state.pop("turn_writes", None)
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


def _clear_draft(state):
    state.update(slots={}, awaiting=None, pending_date=None, needs_date=False, pending_clock=None)


def _cancel_draft(parsed, state):
    if state.get("pending_correction"):
        state["pending_correction"] = None
        return "I cancelled the pending correction."
    if not state["awaiting"]:
        return "There is no unfinished reading to cancel."
    _clear_draft(state)
    return "I cleared the unfinished reading."


def _skip_save(parsed, state):
    _clear_draft(state)
    state["pending_correction"] = None
    return "OK, I did not save that reading. Nothing is pending."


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
    if parsed["value_error"]:
        slots.pop("value", None)
        slots.pop("unit", None)
    if parsed["intent"] == "correct_value" and parsed["value"] is not None and parsed["unit"] is None:
        slots.pop("unit", None)
    new = {k: parsed[k] for k in REQUIRED_SLOTS if parsed.get(k) is not None}

    if not (new or ambiguity or parsed["date"] or parsed["time_error"] or parsed["value_error"]):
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
    if parsed["value_error"]:
        return _ask(state, "value", f"[{Status.FAILED}] {parsed['value_error']} ")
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
    _clear_draft(state)

    tide_ctx = tide.get_tide(obs["station"], obs["time"])
    flags = validation.validate(obs, tide_ctx, db.validation_history(obs, validation.DUPLICATE_WINDOW))
    saved = db.save_observation(obs, tide_ctx, flags, state["session_id"])
    if saved["status"] != Status.SUCCESS:
        return f"[{Status.FAILED}] Could not save {_describe(obs)}: {saved['reason']}. Nothing was saved. Please send it again."
    state["last_obs_id"] = saved["id"]
    if saved.get("already_saved"):
        return (f"[{Status.SUCCESS}] Already saved as observation #{saved['id']}: {_describe(obs)}. "
                "No new observation was added.")
    state["turn_writes"].append(f"observation #{saved['id']} was saved")
    kind = "as FLAGGED" if flags else "as CLEAN"
    return (f"[{Status.SUCCESS}] Saved observation #{saved['id']} {kind}: {_describe(obs)}{converted}.\n"
            f"{_tide_line(tide_ctx)}\n{_flags_block(flags)}")


def _missing(slots: dict) -> list[str]:
    return [s for s in REQUIRED_SLOTS if s not in slots]


def _target(parsed, state):
    """The observation the user means: '#12' if given, else the last one saved in this conversation."""
    obs_id = parsed["target_id"] if parsed["target_id"] is not None else state["last_obs_id"]
    if obs_id is None:
        return None, f"[{Status.FAILED}] There is no observation in this conversation to change yet."
    obs = db.get_observation(obs_id)
    if obs is None or obs["status"] == "DISCARDED":
        return None, f"[{Status.FAILED}] Observation #{obs_id} was not found."
    if obs["session_id"] != state["session_id"]:
        return None, f"[{Status.FAILED}] Observation #{obs_id} belongs to another session. I can only change your own."
    return obs, None


def _correction_unit_question(pending):
    return (f"Which unit is {pending['value']:g} in for observation #{pending['target_id']}? "
            "Reply with m, cm, mm or ft.")


def _correct(parsed, state):
    state["pending_correction"] = None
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
    if parsed["value_error"]:
        return f"[{Status.FAILED}] {parsed['value_error']}"
    if parsed["value"] is None:
        return f"What is the corrected value for #{obs['id']}? Give one number and unit, e.g. 'correct it to 41.2 m'."
    if parsed["unit"] is None:
        state["pending_correction"] = {"target_id": obs["id"], "value": parsed["value"]}
        return _correction_unit_question(state["pending_correction"])
    new_value = units.to_metres(parsed["value"], parsed["unit"])
    candidate = {**obs, "value_m": new_value}
    tide_ctx = tide.get_tide(obs["station"], obs["time"])
    flags = validation.validate(candidate, tide_ctx, db.validation_history(candidate, validation.DUPLICATE_WINDOW))
    saved = db.update_observation(obs["id"], new_value, flags, reason="user correction")
    if saved["status"] != Status.SUCCESS:
        return f"[{Status.FAILED}] Correction not saved: {saved['reason']}."
    state["turn_writes"].append(f"observation #{obs['id']} was corrected")
    return (f"[{Status.SUCCESS}] Corrected #{obs['id']}: {obs['value_m']:.2f} m -> {new_value:.2f} m "
            f"(old value kept in the audit log).\n{_flags_block(flags)}")


def _resolve(parsed, state):
    discard = parsed["action"] == "discard"
    if discard and parsed["ambiguous"]:
        return f"[{Status.FAILED}] The reading is ambiguous. Use 'discard #<id>' to select one reading."
    if discard and parsed["target_id"] is None and state.get("pending_correction"):
        return (f"[{Status.FAILED}] A correction is waiting for a unit. Say 'cancel' to clear it "
                "or use 'discard #<id>' to remove a saved reading.")
    if discard and parsed["target_id"] is None and state["awaiting"]:
        return (f"[{Status.FAILED}] You have an unfinished reading. Say 'cancel reading' to clear it "
                "or use 'discard #<id>' to remove a saved reading.")
    obs, error = _target(parsed, state)
    if error:
        return error
    if discard:
        if parsed["station"] and parsed["station"] != obs["station"]:
            return (f"[{Status.FAILED}] Observation #{obs['id']} is at {obs['station']}. "
                    f"Use 'discard #<id>' for the {parsed['station']} reading you meant.")
        observed_at = datetime.fromisoformat(obs["time"]).astimezone(local_tz())
        value = units.to_metres(parsed["value"], parsed["unit"]) if parsed["value"] is not None else None
        if (parsed["time_error"] or parsed["value_error"]
                or (parsed["time"] and db.to_utc_iso(parsed["time"]) != obs["time"])
                or (parsed["date"] and date.fromisoformat(parsed["date"]) != observed_at.date())
                or (parsed["type"] and parsed["type"] != obs["type"])
                or (value is not None and value != obs["value_m"])):
            return (f"[{Status.FAILED}] Observation #{obs['id']} does not match those details. "
                    "Use the ID of the reading you meant.")
        done = db.discard_observation(obs["id"])
        if done["status"] != Status.SUCCESS:
            return f"[{Status.FAILED}] Could not discard #{obs['id']}: {done['reason']}."
        if (state.get("pending_correction") or {}).get("target_id") == obs["id"]:
            state["pending_correction"] = None
        return f"[{Status.SUCCESS}] Discarded #{obs['id']}. It stays in the audit log but not in the report."
    if obs["status"] != "FLAGGED":
        return f"Observation #{obs['id']} has no open flags, so there is nothing to resolve."
    if not parsed["note"]:
        return "Please add the reason, e.g. 'note: marker re-surveyed after the storm'."
    done = db.resolve_observation(obs["id"], parsed["note"])
    if done["status"] != Status.SUCCESS:
        return f"[{Status.FAILED}] Could not save the note: {done['reason']}."
    return f"[{Status.SUCCESS}] Kept #{obs['id']} with your note. Its flags are resolved and no longer block the report."


def _has_time_filter(parsed) -> bool:
    return bool(parsed["time"] or parsed["date"] or parsed["time_error"]
                or parsed["ambiguous"].keys() & {"date", "time"})


def _history(parsed, state):
    if "station" in parsed["ambiguous"]:
        return f"[{Status.FAILED}] Which station should I show? Give one station, e.g. 'history CE-03'."
    station = parsed["station"] or state["slots"].get("station")
    if not station:
        return "Which station? e.g. 'history CE-03'."
    if not db.station_exists(station):
        return f"[{Status.FAILED}] {station} is not a registered station (known: {', '.join(db.list_stations())})."
    if _has_time_filter(parsed):
        return (f"[{Status.FAILED}] History shows the latest readings for a station. "
                f"Use 'history {station}' to see them.")
    rows = db.recent_observations(station, limit=5)
    if not rows:
        return f"[{Status.SUCCESS}] No observations recorded for {station} yet."
    lines = []
    for o in rows:
        tide_txt = f", tide {o['tide_m']:.2f} m" if o["tide_m"] is not None else ""
        flags = f" ({', '.join(f['rule'] for f in o['flags'])})" if o["flags"] else ""
        lines.append(f"• #{o['id']} {_when(o['time'])}: {TYPE_LABEL[o['type']]} {o['value_m']:.2f} m{tide_txt}, {o['status']}{flags}")
    return f"[{Status.SUCCESS}] Last {len(rows)} observations for {station}:\n" + "\n".join(lines)


def _submit(parsed, state):
    if not parsed["submit_confirmed"]:
        return "The report is still unsubmitted. To confirm submission, type 'submit report'."
    if _has_time_filter(parsed) or parsed["station"] or parsed["type"] or parsed["ambiguous"]:
        return (f"[{Status.FAILED}] Reports cover all saved readings in this session. "
                "Use 'submit report' for the session report.")
    if state["awaiting"]:
        return (f"[{Status.FAILED}] A reading is still unfinished. "
                "Finish it or say 'cancel reading' before submitting the report.")
    if state.get("pending_correction"):
        return (f"[{Status.FAILED}] A correction is waiting for a unit. "
                "Give the unit or say 'cancel' before submitting the report.")
    result = report.submit_report(state["session_id"])
    if result["status"] == Status.FAILED:
        return f"[{Status.FAILED}] Report not submitted: {result['reason']}."
    state["turn_writes"].append(f"field report #{result['report_id']} was saved")
    if result["status"] == Status.SUCCESS:
        return (f"[{Status.SUCCESS}] Field report #{result['report_id']} ACCEPTED "
                f"with {result['observations']} observation(s).")
    flags = "\n".join(f"⚠ #{f['observation_id']} {f['station']} {f['rule']}: {f['message']}" for f in result["open_flags"])
    return (f"[{Status.PENDING_APPROVAL}] Field report #{result['report_id']} is on hold: "
            f"{len(result['open_flags'])} open flag(s).\n{flags}\n"
            f"[{Status.SIMULATED}] Supervisor notified for review (no real message is sent in Phase I).\n"
            "Resolve each flag ('note #<id>: <reason>', 'discard #<id>' or a correction) and submit again.")


ROUTES = {"help": _help, "submit_report": _submit, "query_history": _history,
          "correct_value": _correct, "resolve_flag": _resolve, "cancel_draft": _cancel_draft,
          "skip_save": _skip_save}
