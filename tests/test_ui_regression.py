"""Comprehensive UI regression tests for all 9 redesigned TalentMatch AI pages."""

from pathlib import Path
from unittest.mock import patch
import pandas as pd
from streamlit.testing.v1 import AppTest

from core.ai_engine import CandidateEvaluationRecord, compute_evaluation_cache_key, compute_prompt_content_hash
from core.data_validator import extract_ai_safe_candidate_payload
from core.persistence import PersistenceStore, export_session_json, import_session_json
from core.scoring_engine import build_ranked_results_dataframe
from core.session_state import NAV_PAGES, compute_analysis_config_signature, persist_current_state

ROOT = Path(__file__).resolve().parents[1]


def _click_nav(at: AppTest, page_name: str) -> AppTest:
    btn = next(b for b in at.sidebar.button if b.key == f"nav_btn_{page_name}")
    return btn.click().run()


def _seed_evaluations(at: AppTest, count: int = 4) -> None:
    df = at.session_state["candidates_df"]
    at.session_state["job_title"] = "Python Developer"
    at.session_state["job_description"] = "Need Python, SQL, REST API, and Docker."
    at.session_state["min_experience"] = 2.0
    at.session_state["degree_requirement"] = "Any"
    at.session_state["approved_must_have"] = ["Python", "SQL"]
    at.session_state["approved_nice_to_have"] = ["Docker"]
    at.session_state["analysis_status"] = "partial"
    at.session_state["analysis_status_message"] = "Partial test state"

    evals = {}
    for idx in range(count):
        row = df.iloc[idx]
        cid = str(row["candidate_id"])
        key = compute_evaluation_cache_key(
            candidate_payload=extract_ai_safe_candidate_payload(row),
            job_title="Python Developer",
            must_have_skills=["Python", "SQL"],
            nice_to_have_skills=["Docker"],
            min_experience=2.0,
            model_name=str(at.session_state["groq_model"]),
            prompt_version=str(at.session_state["prompt_version"]),
        )
        evals[cid] = CandidateEvaluationRecord(
            candidate_id=cid,
            must_have_score=44 - idx,
            nice_to_have_score=10,
            experience_score=16,
            projects_score=8,
            certifications_score=4,
            matched_skills=["Python", "SQL"],
            missing_skills=["Docker"],
            strengths=["Python backend"],
            qualification_gaps=["Docker missing"],
            justification=["Matches Python and SQL.", "Verify Docker."],
            prompt_version=str(at.session_state["prompt_version"]),
            model_used=str(at.session_state["groq_model"]),
            cache_key=key,
        )
    at.session_state["evaluations"] = evals
    at.session_state["failed_evaluations"] = {"CAN-005": "Simulated error"}
    at.session_state["results_df"] = build_ranked_results_dataframe(df.head(count), evals)
    at.session_state["analysis_signature"] = compute_analysis_config_signature(at.session_state)


def test_ui_all_9_pages_empty_and_populated_navigation():
    """Verify all 9 pages render with zero exceptions in both empty and populated states, and sidebar nav works."""
    ws = "ui-reg-test-empty"
    store = PersistenceStore()
    try:
        at = AppTest.from_file(str(ROOT / "app.py"), default_timeout=20)
        at.query_params["ws"] = ws
        at.run()
        assert not at.exception, at.exception

        # Empty-state navigation across all 9 pages
        for page in NAV_PAGES:
            at = _click_nav(at, page)
            assert not at.exception, f"Empty-state error on {page}: {at.exception}"
            assert at.session_state["current_page"] == page

        # Load demo dataset via Overview quick-action button
        at = _click_nav(at, "Overview")
        load_btn = next(b for b in at.button if "Load Demo Dataset" in b.label)
        at = load_btn.click().run()
        assert not at.exception
        assert len(at.session_state["candidates_df"]) == 60

        # Seed evaluations and verify populated state across all 9 pages
        _seed_evaluations(at, count=4)
        for page in NAV_PAGES:
            at = _click_nav(at, page)
            assert not at.exception, f"Populated-state error on {page}: {at.exception}"

        # Verify partial evaluation warning appears on Ranked Shortlist
        at = _click_nav(at, "Ranked Shortlist")
        assert any("Partial Evaluation Results" in w.value for w in at.warning)

        # Verify Candidate Comparison renders matrix + cards
        at = _click_nav(at, "Candidate Comparison")
        assert len(at.dataframe) >= 1
    finally:
        store.clear_saved_analysis(ws, keep_dataset_and_jd=False)


def test_ui_theme_toggle_preserves_data_and_calls_no_groq():
    """Theme switching preserves dataset/results and triggers zero Groq API calls."""
    ws = "ui-reg-test-theme"
    store = PersistenceStore()
    try:
        with patch("core.groq_client.Groq") as mock_groq:
            at = AppTest.from_file(str(ROOT / "app.py"), default_timeout=20)
            at.query_params["ws"] = ws
            at.run()
            load_btn = next(b for b in at.button if "Load Demo Dataset" in b.label)
            at = load_btn.click().run()
            _seed_evaluations(at, count=3)

            # Switch theme to light in sidebar
            theme_toggle = next(t for t in at.sidebar.toggle if t.key == "sidebar_theme_toggle")
            at = theme_toggle.set_value(True).run()
            assert not at.exception
            assert at.session_state["theme_mode"] == "light"
            assert len(at.session_state["candidates_df"]) == 60
            assert len(at.session_state["results_df"]) == 3

            # Switch back to dark and toggle reduced motion in Settings
            at = _click_nav(at, "Settings")
            motion_cb = next(c for c in at.checkbox if c.key == "settings_reduced_motion")
            at = motion_cb.set_value(True).run()
            assert at.session_state["reduced_motion"] is True
            assert mock_groq.call_count == 0
    finally:
        store.clear_saved_analysis(ws, keep_dataset_and_jd=False)


def test_ui_destructive_actions_require_confirmation_and_candidate_filters_work():
    """Destructive clears require confirmation; Candidate Management filters/clear work cleanly."""
    ws = "ui-reg-test-controls"
    store = PersistenceStore()
    try:
        at = AppTest.from_file(str(ROOT / "app.py"), default_timeout=20)
        at.query_params["ws"] = ws
        at.run()
        load_btn = next(b for b in at.button if "Load Demo Dataset" in b.label)
        at = load_btn.click().run()
        _seed_evaluations(at, count=3)

        # Candidate Management search & clear filter
        at = _click_nav(at, "Candidate Management")
        search_box = next(t for t in at.text_input if t.key == "cm_search_id")
        at = search_box.set_value("CAN-059").run()
        assert len(at.dataframe[0].value) == 1
        clr_btn = next(b for b in at.button if b.key == "cm_clear_filters")
        at = clr_btn.click().run()
        assert len(at.dataframe[0].value) == 60

        # Settings destructive clear requires explicit confirmation
        at = _click_nav(at, "Settings")
        clear_btn = next(b for b in at.button if "Clear Saved Analysis" in b.label)
        at = clear_btn.click().run()
        assert len(at.session_state["evaluations"]) == 3  # Still intact until confirmed!
        confirm_btn = next(b for b in at.button if b.key == "settings_yes_clear")
        at = confirm_btn.click().run()
        assert len(at.session_state["evaluations"]) == 0
    finally:
        store.clear_saved_analysis(ws, keep_dataset_and_jd=False)


def test_ui_refresh_persistence_and_workspace_isolation():
    """Browser refresh restores compatible workspace without cross-workspace leakage."""
    ws_a = "ui-reg-ws-a"
    ws_b = "ui-reg-ws-b"
    store = PersistenceStore()
    try:
        at1 = AppTest.from_file(str(ROOT / "app.py"), default_timeout=20)
        at1.query_params["ws"] = ws_a
        at1.run()
        load_btn = next(b for b in at1.button if "Load Demo Dataset" in b.label)
        at1 = load_btn.click().run()
        _seed_evaluations(at1, count=2)
        persist_current_state(at1.session_state, store=store)
        p_hash = compute_prompt_content_hash(str(at1.session_state["prompt_version"]))
        for rec in at1.session_state["evaluations"].values():
            store.save_single_evaluation(ws_a, rec, at1.session_state["analysis_signature"], p_hash)

        # Refresh ws_a
        at_refresh = AppTest.from_file(str(ROOT / "app.py"), default_timeout=20)
        at_refresh.query_params["ws"] = ws_a
        at_refresh.run()
        assert len(at_refresh.session_state["candidates_df"]) == 60
        assert len(at_refresh.session_state["evaluations"]) == 2

        # Separate ws_b sees nothing from ws_a
        at_other = AppTest.from_file(str(ROOT / "app.py"), default_timeout=20)
        at_other.query_params["ws"] = ws_b
        at_other.run()
        assert at_other.session_state["candidates_df"] is None
        assert at_other.session_state["evaluations"] == {}
    finally:
        store.clear_saved_analysis(ws_a, keep_dataset_and_jd=False)
        store.clear_saved_analysis(ws_b, keep_dataset_and_jd=False)


def test_ui_refinement_theme_tokens_plotly_and_brand_css():
    """Verify semantic light/dark CSS tokens, enlarged Space Grotesk branding CSS, and theme-aware Plotly charts."""
    from components.charts import chart_candidate_comparison_radar, chart_score_histogram

    css_text = (ROOT / "assets" / "styles.css").read_text(encoding="utf-8")
    styles_py = (ROOT / "components" / "styles.py").read_text(encoding="utf-8")
    for token in (
        "--tm-text-heading",
        "--tm-text-body",
        "--tm-bg-input",
        "--gdg-bg-cell",
        "--gdg-text-dark",
    ):
        assert token in styles_py
    for family_token in ("Space Grotesk", "Inter", "IBM Plex Mono", ".tm-sidebar-brand", ".tm-sidebar-title"):
        assert family_token in css_text

    sample_df = pd.DataFrame({"match_score": [82.0, 91.0]})
    dark_hist = chart_score_histogram(sample_df, theme_mode="dark")
    light_hist = chart_score_histogram(sample_df, theme_mode="light")
    assert dark_hist.layout.title.font.color == "#F8FAFC"
    assert light_hist.layout.title.font.color == "#0F172A"
    assert light_hist.layout.hoverlabel.bgcolor == "#FFFFFF"

    cand_a = {
        "candidate_id": "CAN-001",
        "must_have_score": 45,
        "nice_to_have_score": 12,
        "experience_score": 18,
        "projects_score": 9,
        "certifications_score": 5,
        "nice_to_have_applicable": True,
    }
    cand_b = dict(cand_a, candidate_id="CAN-002", must_have_score=38)
    light_radar = chart_candidate_comparison_radar(cand_a, cand_b, theme_mode="light")
    assert light_radar is not None
    assert light_radar.layout.polar.angularaxis.tickfont.color == "#0F172A"


def test_ui_refinement_light_mode_and_reduced_motion_render():
    """Verify light mode styling, enlarged sidebar brand HTML, and reduced-motion override render cleanly across pages."""
    ws = "ui-refine-light"
    store = PersistenceStore()
    try:
        with patch("core.groq_client.Groq") as mock_groq:
            at = AppTest.from_file(str(ROOT / "app.py"), default_timeout=20)
            at.query_params["ws"] = ws
            at.run()
            load_btn = next(b for b in at.button if "Load Demo Dataset" in b.label)
            at = load_btn.click().run()
            _seed_evaluations(at, count=3)

            theme_toggle = next(t for t in at.sidebar.toggle if t.key == "sidebar_theme_toggle")
            at = theme_toggle.set_value(True).run()
            at.session_state["reduced_motion"] = True
            at = _click_nav(at, "Job Description")
            assert not at.exception
            assert at.session_state["theme_mode"] == "light"

            style_blocks = [m.value for m in at.markdown if "<style>" in m.value]
            assert style_blocks
            injected_css = style_blocks[0]
            assert "color-scheme: light" in injected_css
            assert "animation: none !important" in injected_css
            assert "--gdg-bg-cell: #FFFFFF" in injected_css

            brand_blocks = [m.value for m in at.sidebar.markdown if "tm-sidebar-title" in m.value]
            assert brand_blocks and "TalentMatch AI" in brand_blocks[0]
            assert mock_groq.call_count == 0
    finally:
        store.clear_saved_analysis(ws, keep_dataset_and_jd=False)
