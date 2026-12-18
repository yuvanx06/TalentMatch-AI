"""Candidate Management page: CSV upload, schema/privacy validation, search & filtering."""

from __future__ import annotations

import pandas as pd
import streamlit as st

from components.cards import render_empty_state, render_kpi_card, render_page_header
from core.data_processor import filter_candidates_view
from core.data_validator import AI_ALLOWED_COLUMNS, REQUIRED_COLUMNS, validate_candidates_csv
from core.session_state import (
    clear_active_dataset,
    get_demo_dataset_path,
    set_active_dataset,
)


def render_candidate_upload_page() -> None:
    """Render the Candidate Management workspace."""
    render_page_header(
        title="Candidate Management",
        subtitle="Upload anonymized candidate CSV files, inspect privacy and schema validation reports, and browse candidate profiles.",
        badge="Data Ingestion & Privacy Guardrails",
    )

    demo_path = get_demo_dataset_path()
    demo_bytes = demo_path.read_bytes() if demo_path.exists() else b""

    col_up, col_actions = st.columns([2.2, 1.3])

    with col_up:
        uploaded_file = st.file_uploader(
            "Upload Anonymized Candidate CSV",
            type=["csv"],
            help=(
                "Required columns: candidate_id, degree, experience_years, skills, projects, certifications. "
                "Files containing personal attributes (name, age, gender, email, phone, photo, etc.) are strictly rejected."
            ),
        )
        if uploaded_file is not None:
            raw_bytes = uploaded_file.getvalue()
            # Process only when button pressed or new file signature
            file_token = f"{uploaded_file.name}:{len(raw_bytes)}"
            if st.session_state.get("_last_uploaded_token") != file_token:
                val_res = validate_candidates_csv(raw_bytes)
                st.session_state["_last_upload_validation"] = val_res
                st.session_state["_last_uploaded_token"] = file_token
                if val_res.is_valid and val_res.dataframe is not None:
                    set_active_dataset(
                        st.session_state,
                        val_res.dataframe,
                        uploaded_file.name,
                        val_res,
                    )

    with col_actions:
        st.markdown("##### Dataset Actions")
        if st.button("🧪 Load Built-in Demo Dataset (60 Profiles)", width="stretch", type="primary"):
            if demo_bytes:
                val_res = validate_candidates_csv(demo_bytes)
                st.session_state["_last_upload_validation"] = val_res
                if val_res.is_valid and val_res.dataframe is not None:
                    set_active_dataset(
                        st.session_state,
                        val_res.dataframe,
                        "data/candidates.csv (Demo)",
                        val_res,
                    )
                    st.rerun()
            else:
                st.error("Built-in demo dataset file is missing.")

        if demo_bytes:
            st.download_button(
                "⬇️ Download Sample CSV",
                data=demo_bytes,
                file_name="talentmatch_sample_candidates.csv",
                mime="text/csv",
                width="stretch",
            )

        if st.button(
            "🗑️ Clear Uploaded Dataset",
            width="stretch",
            disabled=st.session_state.get("candidates_df") is None,
        ):
            clear_active_dataset(st.session_state)
            st.session_state.pop("_last_upload_validation", None)
            st.session_state.pop("_last_uploaded_token", None)
            st.rerun()

    # Show validation report from latest upload or active dataset
    latest_val = st.session_state.get("_last_upload_validation") or st.session_state.get("validation_result")
    if latest_val is not None:
        with st.expander("📋 Dataset Validation & Privacy Report", expanded=not latest_val.is_valid):
            if latest_val.is_valid:
                st.success(
                    f"Validation passed: {latest_val.summary.get('row_count', 0)} anonymized candidate records "
                    f"across {latest_val.summary.get('column_count', 6)} mandatory columns."
                )
                for w in latest_val.warnings:
                    st.warning(w)
                st.info(
                    "Strict AI Allowlist Enforced: Only `"
                    + "`, `".join(AI_ALLOWED_COLUMNS)
                    + "` are sent to Groq during scoring (`candidate_id` and `degree` are excluded from AI prompts)."
                )
            else:
                if latest_val.privacy_violations:
                    st.error("PRIVACY VIOLATION DETECTED — Upload Rejected")
                for err in latest_val.errors:
                    st.error(err)

    with st.expander("ℹ️ Mandatory CSV Schema & Privacy Rules", expanded=False):
        st.markdown(
            f"""
            **Mandatory Columns:** `{", ".join(REQUIRED_COLUMNS)}`
            - `candidate_id`: Unique anonymous identifier (e.g., `CAN-001`)
            - `degree`: Highest academic degree
            - `experience_years`: Non-negative numeric years of professional experience
            - `skills`: Semicolon-separated technical skills
            - `projects`: Concise project summary
            - `certifications`: Relevant certifications or `none`

            **Prohibited Personal Columns:** Any column referencing `name`, `first_name`, `last_name`, `age`, `date_of_birth`, `gender`, `sex`, `photo`, `race`, `ethnicity`, `religion`, `marital_status`, `disability`, `phone`, `email`, or `address` is immediately rejected.
            """
        )

    df: pd.DataFrame | None = st.session_state.get("candidates_df")
    if df is None or df.empty:
        render_empty_state(
            "No Active Candidate Dataset",
            "Upload a valid anonymized CSV file or click 'Load Built-in Demo Dataset' to preview and filter candidates.",
            icon="👥",
        )
        return

    # Summary KPIs
    s1, s2, s3, s4 = st.columns(4)
    with s1:
        render_kpi_card("Active Profiles", len(df), st.session_state.get("dataset_source_name", "CSV"), "#6366F1")
    with s2:
        render_kpi_card("Unique Degrees", int(df["degree"].nunique()), "Academic diversity", "#8B5CF6")
    with s3:
        render_kpi_card("Avg Experience", f"{df['experience_years'].mean():.1f} yrs", "Dataset mean", "#10B981")
    with s4:
        render_kpi_card("Max Experience", f"{df['experience_years'].max():.1f} yrs", f"Min: {df['experience_years'].min():.1f} yrs", "#F59E0B")

    st.markdown("### Explore & Filter Candidates")
    f1, f2, f3 = st.columns([1.4, 1.8, 1.6])
    with f1:
        search_id = st.text_input("Search by Candidate ID", placeholder="e.g., CAN-001")
    with f2:
        all_degrees = sorted(df["degree"].unique().tolist())
        selected_degrees = st.multiselect("Filter by Degree", options=all_degrees, default=[])
    with f3:
        min_v = float(df["experience_years"].min())
        max_v = float(df["experience_years"].max())
        if max_v > min_v:
            exp_range = st.slider(
                "Experience Range (years)",
                min_value=0.0,
                max_value=max(max_v, 1.0),
                value=(min_v, max_v),
                step=0.5,
            )
        else:
            exp_range = (min_v, max_v)
            st.caption(f"Experience: {min_v:.1f} years")

    filtered_df = filter_candidates_view(
        df,
        search_id=search_id,
        degrees=selected_degrees if selected_degrees else None,
        min_exp=exp_range[0],
        max_exp=exp_range[1],
    )

    st.caption(f"Showing **{len(filtered_df)}** of **{len(df)}** candidate profiles.")
    st.dataframe(filtered_df, width="stretch", hide_index=True)
