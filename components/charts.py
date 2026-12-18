"""Interactive Plotly visualizations for TalentMatch AI."""

from __future__ import annotations

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go


def _apply_chart_theme(fig: go.Figure, theme_mode: str = "dark", height: int = 340) -> go.Figure:
    """Apply consistent dark/light styling to Plotly figures."""
    is_light = theme_mode == "light"
    font_color = "#0F172A" if is_light else "#F8FAFC"
    grid_color = "rgba(148, 163, 184, 0.25)" if is_light else "rgba(51, 65, 85, 0.65)"

    fig.update_layout(
        height=height,
        margin=dict(l=16, r=16, t=44, b=16),
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        font=dict(family="Inter, sans-serif", color=font_color, size=12),
        title_font=dict(size=15, color=font_color),
        legend=dict(bgcolor="rgba(0,0,0,0)", font=dict(color=font_color)),
    )
    fig.update_xaxes(gridcolor=grid_color, zerolinecolor=grid_color)
    fig.update_yaxes(gridcolor=grid_color, zerolinecolor=grid_color)
    return fig


def chart_score_histogram(results_df: pd.DataFrame, theme_mode: str = "dark") -> go.Figure:
    """Histogram of candidate match scores."""
    fig = px.histogram(
        results_df,
        x="match_score",
        nbins=10,
        range_x=[0, 100],
        title="Candidate Match Score Distribution",
        labels={"match_score": "Match Score (0-100)", "count": "Candidates"},
        color_discrete_sequence=["#6366F1"],
    )
    fig.update_traces(marker_line_width=1, marker_line_color="#1E293B")
    return _apply_chart_theme(fig, theme_mode)


def chart_top_candidates_bar(results_df: pd.DataFrame, theme_mode: str = "dark", top_n: int = 10) -> go.Figure:
    """Horizontal bar chart of top candidate scores."""
    top = results_df.head(top_n).sort_values("match_score", ascending=True)
    fig = px.bar(
        top,
        x="match_score",
        y="candidate_id",
        orientation="h",
        text="match_score",
        title=f"Top {min(top_n, len(top))} Candidate Match Scores",
        labels={"match_score": "Match Score", "candidate_id": "Candidate ID"},
        color="match_score",
        color_continuous_scale=["#8B5CF6", "#6366F1", "#10B981"],
        range_x=[0, 105],
    )
    fig.update_traces(texttemplate="%{text:.1f}", textposition="outside")
    fig.update_coloraxes(showscale=False)
    return _apply_chart_theme(fig, theme_mode, height=max(320, 32 * len(top) + 90))


def chart_skills_frequency(
    freq_df: pd.DataFrame,
    theme_mode: str = "dark",
    title: str = "Top Technical Skills Across Candidates",
    color: str = "#8B5CF6",
) -> go.Figure:
    """Horizontal bar chart for skill frequencies."""
    ordered = freq_df.sort_values("count", ascending=True)
    fig = px.bar(
        ordered,
        x="count",
        y="skill",
        orientation="h",
        text="count",
        title=title,
        labels={"count": "Candidate Count", "skill": "Skill"},
        color_discrete_sequence=[color],
    )
    fig.update_traces(textposition="outside")
    return _apply_chart_theme(fig, theme_mode, height=max(320, 26 * len(ordered) + 90))


def chart_degree_donut(deg_df: pd.DataFrame, theme_mode: str = "dark") -> go.Figure:
    """Donut chart of candidate degree distribution."""
    fig = px.pie(
        deg_df,
        names="degree",
        values="count",
        hole=0.52,
        title="Degree Distribution",
        color_discrete_sequence=["#6366F1", "#8B5CF6", "#10B981", "#F59E0B", "#3B82F6", "#EC4899"],
    )
    fig.update_traces(textposition="inside", textinfo="percent")
    return _apply_chart_theme(fig, theme_mode)


def chart_experience_distribution(exp_df: pd.DataFrame, theme_mode: str = "dark") -> go.Figure:
    """Bar chart of candidate experience bands."""
    fig = px.bar(
        exp_df,
        x="experience_band",
        y="count",
        text="count",
        title="Experience Distribution",
        labels={"experience_band": "Experience Band", "count": "Candidates"},
        color_discrete_sequence=["#10B981"],
    )
    fig.update_traces(textposition="outside")
    return _apply_chart_theme(fig, theme_mode)


def chart_evaluation_funnel(funnel_df: pd.DataFrame, theme_mode: str = "dark") -> go.Figure:
    """Recruitment pipeline funnel chart."""
    fig = go.Figure(
        go.Funnel(
            y=funnel_df["stage"],
            x=funnel_df["count"],
            textinfo="value+percent initial",
            marker=dict(color=["#6366F1", "#8B5CF6", "#3B82F6", "#10B981"]),
        )
    )
    fig.update_layout(title="Candidate Evaluation Funnel")
    return _apply_chart_theme(fig, theme_mode)


def chart_matched_vs_missing(
    matched_df: pd.DataFrame,
    missing_df: pd.DataFrame,
    theme_mode: str = "dark",
) -> go.Figure:
    """Grouped bar chart comparing matched vs missing counts across approved job skills."""
    m1 = matched_df.rename(columns={"count": "Matched"}) if not matched_df.empty else pd.DataFrame(columns=["skill", "Matched"])
    m2 = missing_df.rename(columns={"count": "Missing"}) if not missing_df.empty else pd.DataFrame(columns=["skill", "Missing"])
    merged = pd.merge(m1, m2, on="skill", how="outer").fillna(0)
    merged["total"] = merged["Matched"] + merged["Missing"]
    merged = merged.sort_values("total", ascending=False).head(12)

    fig = go.Figure()
    fig.add_trace(go.Bar(name="Matched", x=merged["skill"], y=merged["Matched"], marker_color="#10B981"))
    fig.add_trace(go.Bar(name="Missing", x=merged["skill"], y=merged["Missing"], marker_color="#EF4444"))
    fig.update_layout(
        barmode="group",
        title="Matched vs. Missing Approved Skills",
        xaxis_title="Skill",
        yaxis_title="Candidate Count",
    )
    return _apply_chart_theme(fig, theme_mode)


def chart_component_averages(comp_df: pd.DataFrame, theme_mode: str = "dark") -> go.Figure:
    """Bar chart comparing average earned points vs maximum rubric points."""
    fig = go.Figure()
    fig.add_trace(
        go.Bar(
            name="Average Score",
            x=comp_df["criterion"],
            y=comp_df["average_score"],
            marker_color="#6366F1",
            text=comp_df["average_score"],
            textposition="outside",
        )
    )
    fig.add_trace(
        go.Bar(
            name="Max Rubric Points",
            x=comp_df["criterion"],
            y=comp_df["max_points"],
            marker_color="rgba(148, 163, 184, 0.35)",
        )
    )
    fig.update_layout(
        barmode="group",
        title="Average Score by Rubric Criterion",
        yaxis_title="Points",
    )
    return _apply_chart_theme(fig, theme_mode)


def chart_two_category_pie(
    labels: list[str],
    values: list[int],
    colors: list[str],
    title: str,
    theme_mode: str = "dark",
) -> go.Figure:
    """Simple 2-category donut chart for eligibility or evaluation status."""
    fig = go.Figure(
        go.Pie(
            labels=labels,
            values=values,
            hole=0.55,
            marker=dict(colors=colors),
            textinfo="label+value+percent",
        )
    )
    fig.update_layout(title=title)
    return _apply_chart_theme(fig, theme_mode, height=320)


def chart_candidate_comparison_bars(cand_a: dict, cand_b: dict, theme_mode: str = "dark") -> go.Figure:
    """Comparative horizontal bar chart for two candidates across scoring components."""
    categories = [
        "Must-Have Skills (50)",
        "Nice-to-Have Skills (15)",
        "Experience (20)",
        "Projects (10)",
        "Certifications (5)",
        "Overall Match (100)",
    ]
    vals_a = [
        cand_a["must_have_score"],
        cand_a["nice_to_have_score"],
        cand_a["experience_score"],
        cand_a["projects_score"],
        cand_a["certifications_score"],
        cand_a["match_score"],
    ]
    vals_b = [
        cand_b["must_have_score"],
        cand_b["nice_to_have_score"],
        cand_b["experience_score"],
        cand_b["projects_score"],
        cand_b["certifications_score"],
        cand_b["match_score"],
    ]

    fig = go.Figure()
    fig.add_trace(
        go.Bar(
            name=cand_a["candidate_id"],
            y=categories,
            x=vals_a,
            orientation="h",
            marker_color="#6366F1",
            text=[f"{v:.1f}" if i == 5 else str(int(v)) for i, v in enumerate(vals_a)],
            textposition="outside",
        )
    )
    fig.add_trace(
        go.Bar(
            name=cand_b["candidate_id"],
            y=categories,
            x=vals_b,
            orientation="h",
            marker_color="#8B5CF6",
            text=[f"{v:.1f}" if i == 5 else str(int(v)) for i, v in enumerate(vals_b)],
            textposition="outside",
        )
    )
    fig.update_layout(
        barmode="group",
        title=f"Component Comparison: {cand_a['candidate_id']} vs {cand_b['candidate_id']}",
        xaxis_title="Points",
        xaxis=dict(range=[0, 112]),
    )
    return _apply_chart_theme(fig, theme_mode, height=390)
