"""Streamlit custom component integration and read-only status signal extractor for the 3D AI robot companion."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any, MutableMapping

import streamlit as st
import streamlit.components.v1 as components

COMPONENT_DIST_DIR = (
    Path(__file__).resolve().parents[1] / "frontend" / "robot_companion" / "dist"
)
ROBOT_FALLBACK_SVG_PATH = (
    Path(__file__).resolve().parents[1] / "assets" / "robot" / "robot-fallback.svg"
)

ALLOWED_EVENT_TYPES = frozenset(
    {
        "APP_READY",
        "PAGE_CHANGED",
        "ANALYSIS_STARTED",
        "ANALYSIS_RUNNING",
        "ANALYSIS_COMPLETED",
        "ANALYSIS_PARTIAL",
        "ANALYSIS_FAILED",
        "DATASET_LOADED",
        "SESSION_RESTORED",
    }
)

if (COMPONENT_DIST_DIR / "index.html").is_file():
    _robot_component = components.declare_component(
        "talentmatch_robot_companion",
        path=str(COMPONENT_DIST_DIR),
    )
else:
    _robot_component = None


def is_robot_companion_enabled() -> bool:
    """Return True unless disabled via environment variable."""
    raw = str(os.environ.get("TALENTMATCH_ROBOT_ENABLED", "true")).strip().lower()
    return raw not in {"0", "false", "no", "off"}


def _safe_candidate_count(state: MutableMapping[str, Any]) -> int:
    df = state.get("candidates_df")
    if df is None:
        return 0
    try:
        return int(len(df))
    except Exception:
        return 0


def extract_robot_status_signal(state: MutableMapping[str, Any]) -> dict[str, Any]:
    """Build a strictly non-sensitive, deduplicated status payload for the 3D companion.

    Never reads or returns candidate records, job descriptions, evaluations, or API credentials.
    """
    theme_mode = "light" if str(state.get("theme_mode", "dark")).lower() == "light" else "dark"
    reduced_motion = bool(state.get("reduced_motion", False))
    current_page = str(state.get("current_page", "Overview") or "Overview")
    analysis_status = str(state.get("analysis_status", "idle") or "idle").lower()
    in_progress = bool(state.get("analysis_in_progress", False))
    has_dataset = _safe_candidate_count(state) > 0
    restored = bool(state.get("_persistence_restored", False) and state.get("_restored_notice"))

    prev = state.get("_robot_prev_state")
    seq = int(state.get("_robot_event_seq", 0))
    last_payload = state.get("_robot_last_payload")

    if not isinstance(prev, dict):
        event_type = "SESSION_RESTORED" if restored else "APP_READY"
        seq += 1
    else:
        prev_status = prev.get("analysis_status", "idle")
        prev_running = bool(prev.get("in_progress", False))
        prev_dataset = bool(prev.get("has_dataset", False))
        prev_restored = bool(prev.get("restored", False))
        prev_page = prev.get("current_page", "Overview")

        running_now = in_progress or analysis_status in {"preparing", "evaluating", "waiting_quota"}
        running_prev = prev_running or prev_status in {"preparing", "evaluating", "waiting_quota"}

        if running_now and not running_prev:
            event_type = "ANALYSIS_STARTED"
            seq += 1
        elif running_now and running_prev and analysis_status != prev_status:
            event_type = "ANALYSIS_RUNNING"
            seq += 1
        elif analysis_status != prev_status and analysis_status == "completed":
            event_type = "ANALYSIS_COMPLETED"
            seq += 1
        elif analysis_status != prev_status and analysis_status == "partial":
            event_type = "ANALYSIS_PARTIAL"
            seq += 1
        elif analysis_status != prev_status and analysis_status == "failed":
            event_type = "ANALYSIS_FAILED"
            seq += 1
        elif has_dataset and not prev_dataset:
            event_type = "DATASET_LOADED"
            seq += 1
        elif restored and not prev_restored:
            event_type = "SESSION_RESTORED"
            seq += 1
        elif current_page != prev_page:
            event_type = "PAGE_CHANGED"
            seq += 1
        elif isinstance(last_payload, dict):
            event_type = str(last_payload.get("event_type", "APP_READY"))
        else:
            event_type = "APP_READY"
            seq += 1

    if event_type not in ALLOWED_EVENT_TYPES:
        event_type = "APP_READY"

    event_payload = {
        "event_id": f"{event_type}:{seq}",
        "event_type": event_type,
        "page": current_page,
    }

    state["_robot_prev_state"] = {
        "current_page": current_page,
        "analysis_status": analysis_status,
        "in_progress": in_progress,
        "has_dataset": has_dataset,
        "restored": restored,
    }
    state["_robot_event_seq"] = seq
    state["_robot_last_payload"] = event_payload

    return {
        "theme_mode": theme_mode,
        "reduced_motion": reduced_motion,
        "event_payload": event_payload,
    }


def _render_static_fallback() -> None:
    """Render static inline vector mascot fallback if WebGL bundle is absent or disabled."""
    if ROBOT_FALLBACK_SVG_PATH.is_file():
        svg_text = " ".join(ROBOT_FALLBACK_SVG_PATH.read_text(encoding="utf-8").splitlines())
        st.markdown(
            f'<div class="tm-robot-fallback-slot" aria-label="TalentMatch AI Assistant">{svg_text}</div>',
            unsafe_allow_html=True,
        )


def render_robot_companion(enabled: bool | None = None) -> dict[str, Any]:
    """Render the transparent 3D robot companion exclusively inside the sidebar header slot."""
    is_enabled = is_robot_companion_enabled() if enabled is None else bool(enabled)
    signal = extract_robot_status_signal(st.session_state)

    if not is_enabled:
        return {"rendered": False, "mode": "disabled", "signal": signal}

    if _robot_component is None:
        _render_static_fallback()
        return {"rendered": True, "mode": "static_fallback", "signal": signal}

    _robot_component(
        theme_mode=signal["theme_mode"],
        reduced_motion=signal["reduced_motion"],
        event_payload=signal["event_payload"],
        key="talentmatch_robot_companion",
        default=None,
    )
    return {"rendered": True, "mode": "webgl_component", "signal": signal}
