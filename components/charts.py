"""Interactive Plotly visualizations for TalentMatch AI hybrid enterprise theme."""

from __future__ import annotations

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go


def _apply_chart_theme(fig: go.Figure, theme_mode: str = "dark", height: int = 340) -> go.Figure:
    """Apply accessible dark/light theme styling with transparent plot backgrounds and readable hover/ticks."""
    is_light = theme_mode == "light"
    font_color = "#0F172A" if is_light else "#F8FAFC"
    muted_color = "#475569" if is_light else "#CBD5E1"
    grid_color = "rgba(148, 163, 184, 0.28)" if is_light else "rgba(38, 50, 71, 0.72)"
    hover_bg = "#FFFFFF" if is_light else "#1E293B"
    hover_border = "#CBD5E1" if is_light else "#334155"

    fig.update_layout(
        height=height,
        margin=dict(l=16, r=16, t=46, b=16),
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        font=dict(family="Plus Jakarta Sans, Inter, sans-serif", color=muted_color, size=12),
        title_font=dict(family="Manrope, Space Grotesk, sans-serif", size=15, color=font_color),
        legend=dict(bgcolor="rgba(0,0,0,0)", font=dict(family="Plus Jakarta Sans, Inter, sans-serif", color=font_color, size=12)),
        hoverlabel=dict(
            bgcolor=hover_bg,
            bordercolor=hover_border,
            font=dict(family="Plus Jakarta Sans, Inter, sans-serif", color=font_color, size=12),
        ),
    )
    fig.update_xaxes(
        gridcolor=grid_color,
        zerolinecolor=grid_color,
        tickfont=dict(color=muted_color, size=11),
        title_font=dict(color=muted_color, size=12),
    )
    fig.update_yaxes(
        gridcolor=grid_color,
        zerolinecolor=grid_color,
        tickfont=dict(color=muted_color, size=11),
        title_font=dict(color=muted_color, size=12),
    )
    return fig


def chart_score_histogram(results_df: pd.DataFrame, theme_mode: str = "dark") -> go.Figure:
    """Histogram of candidate match scores."""
    fig = px.histogram(
        results_df,
        x="match_score",
        nbins=10,
        range_x=[0, 100],
        title="Match Score Distribution",
        labels={"match_score": "Match Score (0–100)", "count": "Candidates"},
        color_discrete_sequence=["#6366F1"],
    )
    border_col = "#FFFFFF" if theme_mode == "light" else "#0F172A"
    fig.update_traces(marker_line_width=1, marker_line_color=border_col)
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
        title=f"Top {min(top_n, len(top))} Ranked Candidates",
        labels={"match_score": "Match Score", "candidate_id": "Candidate ID"},
        color="match_score",
        color_continuous_scale=["#4F46E5", "#8B5CF6", "#06B6D4"],
        range_x=[0, 106],
    )
    font_col = "#0F172A" if theme_mode == "light" else "#F8FAFC"
    fig.update_traces(texttemplate="%{text:.1f}", textposition="outside", textfont=dict(color=font_col))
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
    font_col = "#0F172A" if theme_mode == "light" else "#F8FAFC"
    fig.update_traces(textposition="outside", textfont=dict(color=font_col))
    return _apply_chart_theme(fig, theme_mode, height=max(320, 26 * len(ordered) + 90))


def chart_degree_donut(deg_df: pd.DataFrame, theme_mode: str = "dark") -> go.Figure:
    """Donut chart of candidate degree distribution."""
    fig = px.pie(
        deg_df,
        names="degree",
        values="count",
        hole=0.54,
        title="Degree Distribution",
        color_discrete_sequence=["#6366F1", "#8B5CF6", "#06B6D4", "#10B981", "#F59E0B", "#3B82F6"],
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
        color_discrete_sequence=["#06B6D4"],
    )
    font_col = "#0F172A" if theme_mode == "light" else "#F8FAFC"
    fig.update_traces(textposition="outside", textfont=dict(color=font_col))
    return _apply_chart_theme(fig, theme_mode)


def chart_evaluation_funnel(funnel_df: pd.DataFrame, theme_mode: str = "dark") -> go.Figure:
    """Recruitment pipeline funnel chart."""
    fig = go.Figure(
        go.Funnel(
            y=funnel_df["stage"],
            x=funnel_df["count"],
            textinfo="value+percent initial",
            marker=dict(color=["#6366F1", "#8B5CF6", "#06B6D4", "#10B981"]),
        )
    )
    fig.update_layout(title="Recruitment Evaluation Funnel")
    return _apply_chart_theme(fig, theme_mode)


def chart_matched_vs_missing(
    matched_df: pd.DataFrame,
    missing_df: pd.DataFrame,
    theme_mode: str = "dark",
) -> go.Figure:
    """Stacked/grouped bar chart comparing matched vs missing counts across approved job skills."""
    m1 = matched_df.rename(columns={"count": "Matched"}) if not matched_df.empty else pd.DataFrame(columns=["skill", "Matched"])
    m2 = missing_df.rename(columns={"count": "Missing"}) if not missing_df.empty else pd.DataFrame(columns=["skill", "Missing"])
    merged = pd.merge(m1, m2, on="skill", how="outer").fillna(0)
    merged["total"] = merged["Matched"] + merged["Missing"]
    merged = merged.sort_values("total", ascending=False).head(12)

    fig = go.Figure()
    fig.add_trace(go.Bar(name="Matched", x=merged["skill"], y=merged["Matched"], marker_color="#10B981"))
    fig.add_trace(go.Bar(name="Missing", x=merged["skill"], y=merged["Missing"], marker_color="#EF4444"))
    fig.update_layout(
        barmode="stack",
        title="Approved Skill Coverage (Matched vs. Missing)",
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
            marker_color="rgba(148, 163, 184, 0.3)",
        )
    )
    fig.update_layout(
        barmode="group",
        title="Average Score by Rubric Criterion",
        yaxis_title="Points",
    )
    return _apply_chart_theme(fig, theme_mode)


def chart_experience_vs_score_scatter(results_df: pd.DataFrame, theme_mode: str = "dark") -> go.Figure:
    """Scatter plot of experience years vs overall match score."""
    fig = px.scatter(
        results_df,
        x="experience_years",
        y="match_score",
        color="match_band",
        hover_data=["candidate_id", "must_have_score", "nice_to_have_score", "projects_score"],
        title="Experience vs. Match Score",
        labels={"experience_years": "Experience (years)", "match_score": "Match Score (0–100)", "match_band": "Match Band"},
        color_discrete_sequence=["#10B981", "#06B6D4", "#6366F1", "#F59E0B"],
    )
    border_col = "#FFFFFF" if theme_mode == "light" else "#0F172A"
    fig.update_traces(marker=dict(size=10, line=dict(width=1, color=border_col)))
    fig.update_yaxes(range=[0, 105])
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
            hole=0.56,
            marker=dict(colors=colors),
            textinfo="label+value+percent",
        )
    )
    fig.update_layout(title=title)
    return _apply_chart_theme(fig, theme_mode, height=320)


def chart_candidate_comparison_bars(cand_a: dict, cand_b: dict, theme_mode: str = "dark") -> go.Figure:
    """Comparative horizontal bar chart for two candidates across scoring components."""
    nice_max = 15 if cand_a.get("nice_to_have_applicable", True) else 0
    categories = [
        "Must-Have Skills (50)",
        f"Nice-to-Have Skills ({nice_max})",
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
            marker_color="#06B6D4",
            text=[f"{v:.1f}" if i == 5 else str(int(v)) for i, v in enumerate(vals_b)],
            textposition="outside",
        )
    )
    fig.update_layout(
        barmode="group",
        title=f"Rubric Points: {cand_a['candidate_id']} vs {cand_b['candidate_id']}",
        xaxis_title="Points",
        xaxis=dict(range=[0, 114]),
    )
    return _apply_chart_theme(fig, theme_mode, height=390)


def chart_candidate_comparison_radar(cand_a: dict, cand_b: dict, theme_mode: str = "dark") -> go.Figure | None:
    """Normalized radar chart across comparable rubric criteria with original values in tooltips."""
    criteria = [
        ("Must-Have Skills", "must_have_score", 50),
        ("Experience", "experience_score", 20),
        ("Projects", "projects_score", 10),
        ("Certifications", "certifications_score", 5),
    ]
    if cand_a.get("nice_to_have_applicable", True) and cand_b.get("nice_to_have_applicable", True):
        criteria.insert(1, ("Nice-to-Have Skills", "nice_to_have_score", 15))

    labels = [c[0] for c in criteria]
    pct_a = [round((float(cand_a[col]) / mx) * 100.0, 1) for _, col, mx in criteria]
    pct_b = [round((float(cand_b[col]) / mx) * 100.0, 1) for _, col, mx in criteria]
    hover_a = [f"{lbl}: {int(cand_a[col])} / {mx} pts ({p:.1f}%)" for (lbl, col, mx), p in zip(criteria, pct_a)]
    hover_b = [f"{lbl}: {int(cand_b[col])} / {mx} pts ({p:.1f}%)" for (lbl, col, mx), p in zip(criteria, pct_b)]

    # Close radar loop cleanly
    labels_closed = labels + [labels[0]]
    pct_a_closed = pct_a + [pct_a[0]]
    pct_b_closed = pct_b + [pct_b[0]]
    hover_a_closed = hover_a + [hover_a[0]]
    hover_b_closed = hover_b + [hover_b[0]]

    is_light = theme_mode == "light"
    grid_col = "rgba(148, 163, 184, 0.34)" if is_light else "rgba(148, 163, 184, 0.24)"
    tick_col = "#475569" if is_light else "#CBD5E1"
    ang_col = "#0F172A" if is_light else "#F8FAFC"

    fig = go.Figure()
    fig.add_trace(
        go.Scatterpolar(
            r=pct_a_closed,
            theta=labels_closed,
            fill="toself",
            name=cand_a["candidate_id"],
            line=dict(color="#6366F1", width=2.5),
            fillcolor="rgba(99, 102, 241, 0.22)",
            text=hover_a_closed,
            hoverinfo="text+name",
        )
    )
    fig.add_trace(
        go.Scatterpolar(
            r=pct_b_closed,
            theta=labels_closed,
            fill="toself",
            name=cand_b["candidate_id"],
            line=dict(color="#06B6D4", width=2.5),
            fillcolor="rgba(6, 182, 212, 0.2)",
            text=hover_b_closed,
            hoverinfo="text+name",
        )
    )
    fig.update_layout(
        title="Normalized Rubric Radar (% of Max Criterion Points)",
        polar=dict(
            bgcolor="rgba(0,0,0,0)",
            radialaxis=dict(visible=True, range=[0, 100], gridcolor=grid_col, ticksuffix="%", tickfont=dict(color=tick_col, size=10)),
            angularaxis=dict(gridcolor=grid_col, tickfont=dict(color=ang_col, size=11)),
        ),
    )
    return _apply_chart_theme(fig, theme_mode, height=390)
