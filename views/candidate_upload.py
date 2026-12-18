"""Page 2 — Candidate Management: privacy-guarded CSV ingestion, filtering, and profile inspection."""

from __future__ import annotations

import pandas as pd
import streamlit as st

from components.cards import (
    render_empty_state,
    render_kpi_card,
    render_page_header,
    render_skill_tags,
    render_status_pill,
)
from core.analytics import compute_skill_frequencies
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
        subtitle="Upload anonymized CSV datasets, enforce privacy and schema rules, filter the talent pool, and inspect candidate qualifications.",
        badge="Data Ingestion & Privacy Guardrails",
    )

    demo_path = get_demo_dataset_path()
    demo_bytes = demo_path.read_bytes() if demo_path.exists() else b""

    col_up, col_actions = st.columns([2.1, 1.3])

    with col_up:
        st.markdown("#### Upload Anonymized CSV")
        st.caption(
            "Accepted: `.csv` (UTF-8) • Required columns: `candidate_id`, `degree`, `experience_years`, `skills`, `projects`, `certifications`"
        )
        uploaded_file = st.file_uploader(
            "Upload Anonymized Candidate CSV",
            type=["csv"],
            label_visibility="collapsed",
            help=(
                "Files containing personal attributes (name, age, gender, email, phone, photo, etc.) are strictly rejected."
            ),
        )
        if uploaded_file is not None:
            raw_bytes = uploaded_file.getvalue()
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
        st.markdown("#### Dataset Actions")
        if st.button("◈ Load Demo Dataset (60 Profiles)", width="stretch", type="primary"):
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
                "⬇ Download Sample CSV",
                data=demo_bytes,
                file_name="talentmatch_sample_candidates.csv",
                mime="text/csv",
                width="stretch",
            )

        if st.button(
            "✕ Clear Uploaded Dataset",
            width="stretch",
            disabled=st.session_state.get("candidates_df") is None,
        ):
            clear_active_dataset(st.session_state)
            st.session_state.pop("_last_upload_validation", None)
            st.session_state.pop("_last_uploaded_token", None)
            st.rerun()

    # Validation & Privacy Report
    latest_val = st.session_state.get("_last_upload_validation") or st.session_state.get("validation_result")
    if latest_val is not None:
        with st.expander("⛨ Dataset Validation & Privacy Report", expanded=not latest_val.is_valid):
            if latest_val.is_valid:
                render_status_pill(
                    f"Validated: {latest_val.summary.get('row_count', 0)} anonymized profiles",
                    tone="success",
                )
                for w in latest_val.warnings:
                    st.warning(w)
                st.info(
                    "Strict AI Allowlist Enforced: Only `"
                    + "`, `".join(AI_ALLOWED_COLUMNS)
                    + "` are sent to Groq (`candidate_id` and `degree` are excluded from AI prompts)."
                )
            else:
                if latest_val.privacy_violations:
                    st.error("PRIVACY VIOLATION DETECTED — Upload Rejected")
                for err in latest_val.errors:
                    st.error(err)

    with st.expander("ℹ Mandatory CSV Schema & Prohibited Personal Columns", expanded=False):
        st.markdown(
            f"""
            **Mandatory Columns:** `{", ".join(REQUIRED_COLUMNS)}`
            - `candidate_id`: Unique anonymous identifier (e.g., `CAN-001`)
            - `degree`: Highest academic degree
            - `experience_years`: Non-negative numeric years of professional experience
            - `skills`: Semicolon-separated technical skills
            - `projects`: Concise project summary
            - `certifications`: Relevant certifications or `none`

            **Prohibited Personal Columns:** Any column referencing `name`, `first_name`, `last_name`, `age`, `date_of_birth`, `gender`, `sex`, `photo`, `race`, `ethnicity`, `religion`, `marital_status`, `disability`, `phone`, `email`, or `address` is rejected immediately.
            """
        )

    df: pd.DataFrame | None = st.session_state.get("candidates_df")
    if df is None or df.empty:
        render_empty_state(
            "No Active Candidate Dataset",
            "Upload a valid anonymized CSV file or load the built-in 60-profile synthetic dataset to explore candidates.",
            icon="⊞",
            next_step="Click 'Load Demo Dataset (60 Profiles)' or upload a CSV above.",
        )
        return

    # Pandas Summary KPIs
    unique_skills_cnt = int(
        df["skills"].astype(str).str.split(";").explode().str.strip().replace("", pd.NA).dropna().nunique()
    )
    s1, s2, s3, s4, s5 = st.columns(5)
    with s1:
        render_kpi_card("Candidate Profiles", len(df), st.session_state.get("dataset_source_name", "CSV"), "#6366F1", icon="⊞")
    with s2:
        render_kpi_card("Avg Experience", f"{df['experience_years'].mean():.1f} yrs", f"Range: {df['experience_years'].min():.1f}–{df['experience_years'].max():.1f}", "#06B6D4", icon="◎")
    with s3:
        render_kpi_card("Unique Skills", unique_skills_cnt, "Semicolon-parsed via Pandas", "#8B5CF6", icon="⚡")
    with s4:
        render_kpi_card("Degree Categories", int(df["degree"].nunique()), "Academic diversity", "#10B981", icon="◈")
    with s5:
        render_kpi_card("Validation Status", "Verified", "0 privacy violations", "#10B981", icon="⛨")

    st.markdown("### Explore, Filter & Sort Candidates")
    all_degrees = sorted(df["degree"].unique().tolist())
    all_skills_freq = compute_skill_frequencies(df, top_n=100)
    all_skills = sorted(all_skills_freq["skill"].tolist()) if not all_skills_freq.empty else []

    f1, f2, f3, f4 = st.columns([1.1, 1.4, 1.4, 1.4])
    with f1:
        search_id = st.text_input("Search Candidate ID", placeholder="e.g., CAN-001", key="cm_search_id")
    with f2:
        selected_degrees = st.multiselect("Filter by Degree", options=all_degrees, default=[], key="cm_deg_filter")
    with f3:
        selected_skills = st.multiselect("Filter by Skills", options=all_skills, default=[], key="cm_skill_filter")
    with f4:
        min_v = float(df["experience_years"].min())
        max_v = float(df["experience_years"].max())
        if max_v > min_v:
            exp_range = st.slider(
                "Experience Range (yrs)",
                min_value=0.0,
                max_value=max(max_v, 1.0),
                value=(min_v, max_v),
                step=0.5,
                key="cm_exp_slider",
            )
        else:
            exp_range = (min_v, max_v)
            st.caption(f"Experience: {min_v:.1f} years")

    sort_col1, sort_col2, sort_col3 = st.columns([1.4, 1.2, 1.0])
    with sort_col1:
        sort_by = st.selectbox("Sort By", options=["candidate_id", "experience_years", "degree"], key="cm_sort_by")
    with sort_col2:
        sort_order = st.radio("Order", options=["Ascending", "Descending"], horizontal=True, key="cm_sort_order")
    with sort_col3:
        st.markdown("<div style='height: 24px;'></div>", unsafe_allow_html=True)
        if st.button("↺ Clear Filters", width="stretch", key="cm_clear_filters"):
            for k in ("cm_search_id", "cm_deg_filter", "cm_skill_filter", "cm_exp_slider"):
                st.session_state.pop(k, None)
            st.rerun()

    filtered_df = filter_candidates_view(
        df,
        search_id=search_id,
        degrees=selected_degrees if selected_degrees else None,
        min_exp=exp_range[0],
        max_exp=exp_range[1],
    )
    if selected_skills and not filtered_df.empty:
        req_lower = {s.lower() for s in selected_skills}
        filtered_df = filtered_df[
            filtered_df["skills"].apply(
                lambda txt: req_lower.issubset({p.strip().lower() for p in str(txt).split(";") if p.strip()})
            )
        ]

    if not filtered_df.empty:
        filtered_df = filtered_df.sort_values(
            by=sort_by,
            ascending=(sort_order == "Ascending"),
        ).reset_index(drop=True)

    c_info, c_dl = st.columns([3, 1.1])
    with c_info:
        st.caption(f"Showing **{len(filtered_df)}** of **{len(df)}** anonymized candidate profiles.")
    with c_dl:
        st.download_button(
            "⬇ Download Filtered CSV",
            data=filtered_df.to_csv(index=False).encode("utf-8") if not filtered_df.empty else b"",
            file_name="talentmatch_filtered_candidates.csv",
            mime="text/csv",
            disabled=filtered_df.empty,
            width="stretch",
        )

    st.dataframe(filtered_df, width="stretch", hide_index=True)

    # Anonymous Candidate Detail View (no photos or personal attributes)
    if not filtered_df.empty:
        st.markdown("---")
        st.markdown("### Anonymous Candidate Profile Inspector")
        sel_cid = st.selectbox(
            "Select Candidate ID to Inspect",
            options=filtered_df["candidate_id"].tolist(),
            key="cm_detail_cid",
        )
        row = filtered_df.loc[filtered_df["candidate_id"] == sel_cid].iloc[0]
        d1, d2 = st.columns([1.1, 1.4])
        with d1:
            st.markdown(f"#### {row['candidate_id']}")
            st.markdown(f"- **Degree:** {row['degree']}")
            st.markdown(f"- **Experience:** {float(row['experience_years']):.1f} years")
            st.markdown(f"- **Certifications:** {row['certifications']}")
        with d2:
            st.markdown("**Documented Skills**")
            skill_list = [s.strip() for s in str(row["skills"]).split(";") if s.strip()]
            render_skill_tags(skill_list, variant="must")
            st.markdown("**Documented Projects**")
            st.write(row["projects"])
