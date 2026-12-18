"""Automated tests for the TalentMatch AI 3D robot companion asset, component bridge, and UI integration."""

from __future__ import annotations

import json
import struct
from pathlib import Path
from unittest.mock import MagicMock, patch

import pandas as pd
from streamlit.testing.v1 import AppTest

from components.robot_companion import (
    ALLOWED_EVENT_TYPES,
    COMPONENT_DIST_DIR,
    ROBOT_FALLBACK_SVG_PATH,
    extract_robot_status_signal,
    render_robot_companion,
)
from core.persistence import PersistenceStore
from core.session_state import NAV_PAGES

ROOT = Path(__file__).resolve().parents[1]
GLB_PATH = COMPONENT_DIST_DIR / "models" / "talentmatch_robot.glb"


def test_robot_glb_asset_valid_and_compact():
    """Verify generated GLB exists, is compact (<1MB), has valid glTF 2.0 chunks, and defines all required joints."""
    assert GLB_PATH.is_file()
    raw = GLB_PATH.read_bytes()
    assert len(raw) < 1_000_000

    magic, version, total_len = struct.unpack("<III", raw[:12])
    assert magic == 0x46546C67  # 'glTF'
    assert version == 2
    assert total_len == len(raw)

    json_len, json_type = struct.unpack("<II", raw[12:20])
    assert json_type == 0x4E4F534A  # 'JSON'
    gltf = json.loads(raw[20 : 20 + json_len].decode("utf-8").strip())

    node_names = {n["name"] for n in gltf["nodes"]}
    required_joints = {
        "RobotRoot",
        "BodyRoot",
        "Torso",
        "HeadPivot",
        "HeadShell",
        "FaceVisor",
        "LeftShoulder",
        "LeftElbow",
        "LeftHand",
        "RightShoulder",
        "RightElbow",
        "RightHand",
        "LeftWheelPivot",
        "LeftWheel",
        "LeftWheelHub",
        "RightWheelPivot",
        "RightWheel",
        "RightWheelHub",
    }
    assert required_joints.issubset(node_names)
    assert any(anim.get("name") == "BootGreet" for anim in gltf.get("animations", []))


def test_bundled_vendor_and_license_files_present():
    """Verify self-contained Three.js ES modules and legal licenses exist without external runtime dependency."""
    required = [
        COMPONENT_DIST_DIR / "index.html",
        COMPONENT_DIST_DIR / "styles.css",
        COMPONENT_DIST_DIR / "vendor" / "three.module.min.js",
        COMPONENT_DIST_DIR / "vendor" / "GLTFLoader.js",
        COMPONENT_DIST_DIR / "vendor" / "BufferGeometryUtils.js",
        COMPONENT_DIST_DIR / "vendor" / "THREE_LICENSE.txt",
        COMPONENT_DIST_DIR / "src" / "main.js",
        COMPONENT_DIST_DIR / "src" / "renderer.js",
        COMPONENT_DIST_DIR / "src" / "robotModel.js",
        COMPONENT_DIST_DIR / "src" / "animationController.js",
        COMPONENT_DIST_DIR / "src" / "behaviorController.js",
        COMPONENT_DIST_DIR / "src" / "expressions.js",
        COMPONENT_DIST_DIR / "src" / "locomotionMath.js",
        ROOT / "frontend" / "robot_companion" / "package.json",
        ROBOT_FALLBACK_SVG_PATH,
        ROOT / "assets" / "robot" / "model-license.txt",
    ]
    for path in required:
        assert path.is_file(), f"Missing asset/module: {path}"


def test_robot_signal_extraction_privacy_and_deduplication():
    """Verify signal extractor emits non-sensitive metadata only and deduplicates unchanged reruns."""
    state: dict = {
        "theme_mode": "dark",
        "reduced_motion": False,
        "current_page": "Overview",
        "analysis_status": "idle",
        "analysis_in_progress": False,
        "candidates_df": pd.DataFrame([{"candidate_id": "CAN-001", "skills": "Python"}]),
        "job_description": "Confidential JD text that must not leak",
        "evaluations": {"CAN-001": {"must_have_score": 45}},
        "groq_api_key": "gsk_secret_placeholder",
    }

    sig1 = extract_robot_status_signal(state)
    assert set(sig1.keys()) == {"theme_mode", "reduced_motion", "event_payload"}
    assert sig1["event_payload"]["event_type"] == "APP_READY"
    assert sig1["event_payload"]["event_type"] in ALLOWED_EVENT_TYPES
    serialized = json.dumps(sig1)
    assert "CAN-001" not in serialized
    assert "Confidential" not in serialized
    assert "gsk_" not in serialized

    # Benign rerun with identical state keeps exact same event_id (no replay)
    sig2 = extract_robot_status_signal(state)
    assert sig2["event_payload"]["event_id"] == sig1["event_payload"]["event_id"]

    # Transition to ANALYSIS_STARTED -> increments event_id
    state["analysis_in_progress"] = True
    state["analysis_status"] = "evaluating"
    sig3 = extract_robot_status_signal(state)
    assert sig3["event_payload"]["event_type"] == "ANALYSIS_STARTED"
    assert sig3["event_payload"]["event_id"] != sig2["event_payload"]["event_id"]

    # Transition to ANALYSIS_COMPLETED -> CELEBRATE trigger
    state["analysis_in_progress"] = False
    state["analysis_status"] = "completed"
    sig4 = extract_robot_status_signal(state)
    assert sig4["event_payload"]["event_type"] == "ANALYSIS_COMPLETED"

    # Page change -> PAGE_CHANGED
    state["current_page"] = "Ranked Shortlist"
    sig5 = extract_robot_status_signal(state)
    assert sig5["event_payload"]["event_type"] == "PAGE_CHANGED"
    assert sig5["event_payload"]["page"] == "Ranked Shortlist"


def test_robot_component_disable_and_missing_asset_fallback(monkeypatch):
    """Verify clean kill-switch behavior and missing-component SVG fallback without raising errors."""
    fake_state: dict = {"theme_mode": "light", "reduced_motion": True, "current_page": "Overview"}
    monkeypatch.setattr("components.robot_companion.st.session_state", fake_state)
    mock_md = MagicMock()
    monkeypatch.setattr("components.robot_companion.st.markdown", mock_md)

    res_disabled = render_robot_companion(enabled=False)
    assert res_disabled["rendered"] is False
    assert res_disabled["mode"] == "disabled"
    assert res_disabled["signal"]["theme_mode"] == "light"
    assert res_disabled["signal"]["reduced_motion"] is True

    with patch("components.robot_companion._robot_component", None):
        res_fallback = render_robot_companion(enabled=True)
        assert res_fallback["rendered"] is True
        assert res_fallback["mode"] == "static_fallback"
        mock_md.assert_called_once()
        assert "<svg" in mock_md.call_args[0][0]


def test_sidebar_with_robot_companion_across_all_9_pages_and_theme_toggle():
    """Verify mounting the 3D companion in the sidebar preserves all 9 pages, theme toggle, reduced motion, and zero Groq calls."""
    ws = "robot-ui-test-ws"
    store = PersistenceStore()
    try:
        with patch("core.groq_client.Groq") as mock_groq:
            at = AppTest.from_file(str(ROOT / "app.py"), default_timeout=20)
            at.query_params["ws"] = ws
            at.run()
            assert not at.exception, at.exception

            # Load dataset & verify state survives theme toggle + reduced motion toggle + navigation
            load_btn = next(b for b in at.button if "Load Demo Dataset" in b.label)
            at = load_btn.click().run()
            assert len(at.session_state["candidates_df"]) == 60

            toggle = next(t for t in at.sidebar.toggle if t.key == "sidebar_theme_toggle")
            at = toggle.set_value(True).run()
            assert at.session_state["theme_mode"] == "light"
            assert len(at.session_state["candidates_df"]) == 60

            for page in NAV_PAGES:
                btn = next(b for b in at.sidebar.button if b.key == f"nav_btn_{page}")
                at = btn.click().run()
                assert not at.exception, f"Error navigating to {page}: {at.exception}"
                assert at.session_state["current_page"] == page

            # Verify Settings reduced_motion checkbox integrates cleanly
            rm_cb = next(c for c in at.checkbox if c.key == "settings_reduced_motion")
            at = rm_cb.set_value(True).run()
            assert at.session_state["reduced_motion"] is True
            mock_groq.assert_not_called()
    finally:
        store.clear_saved_analysis(ws, keep_dataset_and_jd=False)
