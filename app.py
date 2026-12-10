from pathlib import Path
import pandas as pd
import plotly.express as px
import streamlit as st
import matplotlib.pyplot as plt

st.set_page_config(
    page_title="Florida Flights — Traveler & Travel Manager View",
    page_icon="🛫",
    layout="wide",
)

DATA_PATH = Path(__file__).parent / "data" / "flights_clean.csv"


@st.cache_data
def load_flights(csv_path: Path) -> pd.DataFrame:
    if not csv_path.exists():
        return pd.DataFrame()
    df = pd.read_csv(csv_path, low_memory=False)
    if "FlightDate" in df.columns:
        df["FlightDate"] = pd.to_datetime(df["FlightDate"], errors="coerce")
    return df


df = load_flights(DATA_PATH)

# --- Header & Team Credit ---
st.title("Florida Flights: Departure & Delay Guide")
st.markdown(
    "NFO450 Fall 2026 Team: Riley Mitchell, Tahir Ali, Michael Frasketi, Jasleen Sandhu"
)
st.info(
    "Built for travelers and travel managers comparing flight reliability across Florida "
    "Adjust the controls below to update both charts and the summary table on this page."
)

if df.empty:
    st.error(
        "Could not find `data/flights_clean.csv`. Make sure the file is saved in a "
        "`data` subfolder inside your repository folder, then run `streamlit run app.py`."
    )
    st.stop()

# --- Top Interactive Filter Strip (3 Widgets) ---
with st.container(border=True):
    f1, f2, f3 = st.columns([1.2, 1.5, 2.3])

    with f1:
        if "Origin" in df.columns:
            airport_options = ["All Florida Airports"] + sorted(
                df["Origin"].dropna().unique().tolist()
            )
            selected_airport = st.selectbox("Origin Airport", airport_options)
        else:
            selected_airport = "All Florida Airports"

    with f2:
        if "Reporting_Airline" in df.columns:
            all_airlines = sorted(df["Reporting_Airline"].dropna().unique().tolist())
            selected_airlines = st.multiselect(
                "Airlines",
                options=all_airlines,
                default=all_airlines,
            )
        else:
            selected_airlines = []

    with f3:
        if "FlightDate" in df.columns and df["FlightDate"].notna().any():
            min_dt = df["FlightDate"].min().to_pydatetime()
            max_dt = df["FlightDate"].max().to_pydatetime()
            if min_dt < max_dt:
                start_dt, end_dt = st.slider(
                    "Flight Date Range",
                    min_value=min_dt,
                    max_value=max_dt,
                    value=(min_dt, max_dt),
                    format="MMM DD, YYYY",
                )
            else:
                start_dt = end_dt = min_dt
        else:
            start_dt = end_dt = None

# Apply filters
view = df.copy()
if selected_airport != "All Florida Airports" and "Origin" in view.columns:
    view = view[view["Origin"] == selected_airport]
if "Reporting_Airline" in view.columns and selected_airlines:
    view = view[view["Reporting_Airline"].isin(selected_airlines)]
if start_dt is not None and end_dt is not None and "FlightDate" in view.columns:
    view = view[
        (view["FlightDate"] >= pd.Timestamp(start_dt))
        & (view["FlightDate"] <= pd.Timestamp(end_dt))
    ]

if view.empty:
    st.warning("No flights match the current filter selection. Broaden your filters above.")
    st.stop()

# Pick available delay column safely
delay_col = next(
    (col for col in ["ArrDelay", "ArrDelayMinutes", "DepDelay"] if col in view.columns),
    None,
)

# --- Two Side-by-Side Charts (Different Visual Styles) ---
left_chart, right_chart = st.columns([1.15, 1.15])

with left_chart:
    st.subheader("On-Time Performance by Airline")
    if delay_col and "Reporting_Airline" in view.columns:
        airline_stats = (
            view.groupby("Reporting_Airline", as_index=False)
            .agg(
                flights=("Reporting_Airline", "count"),
                on_time_pct=(delay_col, lambda s: (s <= 15).mean() * 100),
                avg_delay_min=(delay_col, "mean"),
            )
            .sort_values("on_time_pct", ascending=True)
        )
        fig_bar = px.bar(
            airline_stats,
            x="on_time_pct",
            y="Reporting_Airline",
            orientation="h",
            labels={"on_time_pct": "On-Time Arrival (<=15 min) %", "Reporting_Airline": "Airline"},
            hover_data={"flights": True, "avg_delay_min": ":.1f", "on_time_pct": ":.1f"},
        )
        fig_bar.update_layout(xaxis_range=[0, 100], margin=dict(t=20, b=20))
        st.plotly_chart(fig_bar, width="stretch")
    else:
        st.caption("Airline or delay columns not found in dataset.")

with right_chart:
    st.subheader("Average Delay by Day of Week")
    if delay_col:
        day_order = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
        if "DayOfWeek" in view.columns:
            day_map = {
                1: "Mon", 2: "Tue", 3: "Wed", 4: "Thu",
                5: "Fri", 6: "Sat", 7: "Sun",
            }
            dow_df = view.copy()
            dow_df["DayLabel"] = dow_df["DayOfWeek"].map(day_map).fillna(dow_df["DayOfWeek"].astype(str))
        elif "FlightDate" in view.columns:
            dow_df = view.copy()
            dow_df["DayLabel"] = dow_df["FlightDate"].dt.day_name().str[:3]
        else:
            dow_df = pd.DataFrame()

        if not dow_df.empty:
            dow_stats = (
                dow_df.groupby("DayLabel", as_index=False)
                .agg(
                    avg_delay=(delay_col, "mean"),
                    flight_count=(delay_col, "count"),
                )
            )
            present_days = [d for d in day_order if d in dow_stats["DayLabel"].values]
            if present_days:
                dow_stats["DayLabel"] = pd.Categorical(
                    dow_stats["DayLabel"], categories=present_days, ordered=True
                )
                dow_stats = dow_stats.sort_values("DayLabel")

            fig_line = px.line(
                dow_stats,
                x="DayLabel",
                y="avg_delay",
                markers=True,
                labels={"DayLabel": "Day of Week", "avg_delay": f"Mean {delay_col} (min)"},
                hover_data={"flight_count": True, "avg_delay": ":.1f"},
            )
            fig_line.update_layout(margin=dict(t=20, b=20))
            st.plotly_chart(fig_line, width="stretch")
    else:
        st.caption("Delay column not found in dataset.")

# --- Summary Table ---
st.subheader("Filtered Route & Airline Summary")

group_cols = [c for c in ["Origin", "Dest", "Reporting_Airline"] if c in view.columns]
if group_cols and delay_col:
    summary_tbl = (
        view.groupby(group_cols, as_index=False)
        .agg(
            Flights=(delay_col, "count"),
            On_Time_Pct=(delay_col, lambda s: round((s <= 15).mean() * 100, 1)),
            Mean_Delay_Min=(delay_col, lambda s: round(s.mean(), 1)),
            Median_Delay_Min=(delay_col, lambda s: round(s.median(), 1)),
        )
        .sort_values("Flights", ascending=False)
    )
    st.dataframe(
        summary_tbl,
        width="stretch",
        hide_index=True,
        column_config={
            "On_Time_Pct": st.column_config.ProgressColumn(
                "On-Time %",
                min_value=0,
                max_value=100,
                format="%.1f%%",
            ),
        },
    )
else:
    st.dataframe(view.head(200), width="stretch", hide_index=True)
# --- Additional Charts (Paste at line 210) ---
st.divider()
st.subheader("Visual Breakdown")

if view.empty or not delay_col or delay_col not in view.columns:
    st.info("No data available to render charts for the current selection.")
else:
    col_left, col_right = st.columns(2)

    # Chart 1: On-Time Arrival Rate (<= 15 min) by Origin Airport
    with col_left:
        if "Origin" in view.columns:
            ontime_by_origin = (
                view.groupby("Origin", observed=False)[delay_col]
                .apply(lambda s: (s <= 15).mean() * 100)
                .dropna()
                .sort_values(ascending=False)
            )
            if not ontime_by_origin.empty:
                fig, ax = plt.subplots(figsize=(6, 4))
                ontime_by_origin.plot(kind="bar", ax=ax, color="#2b8cbe", edgecolor="black")
                ax.set_title("On-Time Rate (≤ 15 min) by Origin")
                ax.set_ylabel("On-Time Flights (%)")
                ax.set_xlabel("Origin Airport")
                ax.set_ylim(0, 100)
                ax.tick_params(axis="x", rotation=0)
                for container in ax.containers:
                    ax.bar_label(container, fmt="%.1f%%", padding=3, fontsize=8)
                plt.tight_layout()
                st.pyplot(fig)
                plt.close(fig)
            else:
                st.caption("No origin data available for this chart.")
        else:
            st.caption("'Origin' column not found in view.")

    # Chart 2: Mean Delay Minutes by Airline
    with col_right:
        if "Reporting_Airline" in view.columns:
            airline_mean_delay = (
                view.groupby("Reporting_Airline", observed=False)[delay_col]
                .mean()
                .dropna()
                .sort_values(ascending=True)
            )
            if not airline_mean_delay.empty:
                fig, ax = plt.subplots(figsize=(6, 4))
                airline_mean_delay.plot(kind="barh", ax=ax, color="#4a90e2", edgecolor="black")
                ax.set_title("Mean Delay by Airline")
                ax.set_xlabel("Mean Delay (min)")
                ax.set_ylabel("Airline")
                for container in ax.containers:
                    ax.bar_label(container, fmt="%.1f", padding=3, fontsize=8)
                plt.tight_layout()
                st.pyplot(fig)
                plt.close(fig)
            else:
                st.caption("No airline delay data available for this chart.")
        else:
            st.caption("'Reporting_Airline' column not found in view.")
# --- Project Statistics & Visual Breakdown (Paste at line 210) ---
import numpy as np
import plotly.graph_objects as go

st.divider()
st.subheader("Key Flight Reliability Statistics")

# Resolve active delay and cancellation columns safely
active_delay_col = delay_col if ("delay_col" in locals() and delay_col in view.columns) else (
    "ArrDelay" if "ArrDelay" in view.columns else None
)
cancel_col = "Cancelled" if "Cancelled" in view.columns else None

if view.empty:
    st.info("No flights match the current filter selection.")
else:
    total_sched = len(view)
    cancelled_mask = (view[cancel_col] == 1) if cancel_col else pd.Series(False, index=view.index)
    cancel_rate_val = (cancelled_mask.mean() * 100) if cancel_col else np.nan

    completed_view = view[~cancelled_mask]
    if active_delay_col and not completed_view.empty:
        delay_series = pd.to_numeric(completed_view[active_delay_col], errors="coerce").dropna()
        ontime_rate_val = (delay_series <= 15).mean() * 100 if not delay_series.empty else np.nan
        median_delay_val = delay_series.median() if not delay_series.empty else np.nan
        late_1hr_val = (delay_series >= 60).mean() * 100 if not delay_series.empty else np.nan
    else:
        ontime_rate_val = np.nan
        median_delay_val = np.nan
        late_1hr_val = np.nan

    m1, m2, m3, m4, m5 = st.columns(5)
    m1.metric("Scheduled flights", f"{total_sched:,}")
    m2.metric("On-time arrival", f"{ontime_rate_val:.1f}%" if pd.notna(ontime_rate_val) else "N/A")
    m3.metric("Cancellation rate", f"{cancel_rate_val:.2f}%" if pd.notna(cancel_rate_val) else "N/A")
    m4.metric("Median arrival delay", f"{median_delay_val:.0f} min" if pd.notna(median_delay_val) else "N/A")
    m5.metric("Flights 1+ hour late", f"{late_1hr_val:.1f}%" if pd.notna(late_1hr_val) else "N/A")

st.subheader("Visual Breakdown")

if view.empty or not active_delay_col:
    st.info("Select filters with completed flight delay data to render charts.")
else:
    completed_plot = view[~cancelled_mask].copy()
    completed_plot[active_delay_col] = pd.to_numeric(completed_plot[active_delay_col], errors="coerce")
    completed_plot = completed_plot.dropna(subset=[active_delay_col])
    completed_plot["OnTime15"] = (completed_plot[active_delay_col] <= 15).astype(float) * 100

    # Infer scheduled departure hour if DepHour isn't already a column
    if "DepHour" not in completed_plot.columns:
        if "CRSDepTime" in completed_plot.columns:
            dep_str = pd.to_numeric(completed_plot["CRSDepTime"], errors="coerce").fillna(0).astype(int).astype(str).str.zfill(4)
            completed_plot["DepHour"] = pd.to_numeric(dep_str.str[:2], errors="coerce")
        elif "FlightDate" in completed_plot.columns and pd.api.types.is_datetime64_any_dtype(completed_plot["FlightDate"]):
            completed_plot["DepHour"] = completed_plot["FlightDate"].dt.hour

    # --- Row 1: 7-Day Rolling On-Time % & On-Time % by Departure Hour ---
    r1_col1, r1_col2 = st.columns(2)

    with r1_col1:
        if "FlightDate" in completed_plot.columns and not completed_plot["FlightDate"].isna().all():
            date_df = completed_plot.dropna(subset=["FlightDate"]).copy()
            date_df["DateOnly"] = pd.to_datetime(date_df["FlightDate"], errors="coerce").dt.normalize()
            date_df = date_df.dropna(subset=["DateOnly"])

            if "Origin" in date_df.columns:
                daily = (
                    date_df.groupby(["Origin", "DateOnly"], as_index=False)["OnTime15"]
                    .mean()
                    .sort_values("DateOnly")
                )
                daily["Rolling7"] = (
                    daily.groupby("Origin")["OnTime15"]
                    .transform(lambda s: s.rolling(7, min_periods=1).mean())
                )
                fig_roll = px.line(
                    daily,
                    x="DateOnly",
                    y="Rolling7",
                    color="Origin",
                    title="On-time arrival %, 7-day rolling average",
                    labels={"DateOnly": "Date", "Rolling7": "% on time (7-day avg)", "Origin": "Airport"},
                    template="plotly_white",
                )
            else:
                daily = (
                    date_df.groupby("DateOnly", as_index=False)["OnTime15"]
                    .mean()
                    .sort_values("DateOnly")
                )
                daily["Rolling7"] = daily["OnTime15"].rolling(7, min_periods=1).mean()
                fig_roll = px.line(
                    daily,
                    x="DateOnly",
                    y="Rolling7",
                    title="On-time arrival %, 7-day rolling average",
                    labels={"DateOnly": "Date", "Rolling7": "% on time (7-day avg)"},
                    template="plotly_white",
                )

            fig_roll.update_yaxes(range=[0, 100])
            fig_roll.update_layout(height=360, margin=dict(t=50, b=40, l=40, r=20))
            st.plotly_chart(fig_roll, use_container_width=True)
        else:
            st.caption("FlightDate column unavailable for rolling trend chart.")

    with r1_col2:
        if "DepHour" in completed_plot.columns and not completed_plot["DepHour"].isna().all():
            hr_df = completed_plot.dropna(subset=["DepHour"]).copy()
            hr_df["DepHour"] = hr_df["DepHour"].astype(int)
            hr_summary = (
                hr_df.groupby("DepHour", as_index=False)["OnTime15"]
                .mean()
                .sort_values("DepHour")
            )
            fig_hr = px.bar(
                hr_summary,
                x="DepHour",
                y="OnTime15",
                color="OnTime15",
                color_continuous_scale=["#d73027", "#fdae61", "#66bd63", "#1a9850"],
                range_color=[40, 95],
                title="On-time % by scheduled departure hour",
                labels={"DepHour": "Scheduled departure hour (0-23)", "OnTime15": "% on time"},
                template="plotly_white",
            )
            fig_hr.update_yaxes(range=[0, 100])
            fig_hr.update_xaxes(dtick=1)
            fig_hr.update_layout(height=360, coloraxis_showscale=False, margin=dict(t=50, b=40, l=40, r=20))
            st.plotly_chart(fig_hr, use_container_width=True)







        
        else:
            st.caption("Departure hour column unavailable for hourly chart.")

    # --- Row 2: Delay Causes Over Time & Arrival Delay Distribution ---



    
    r2_col1, r2_col2 = st.columns(2)





  with r2_col1:
        cause_cols = {
            "CarrierDelay": "Carrier",
            "LateAircraftDelay": "Late aircraft",
            "NASDelay": "National Air System",
            "SecurityDelay": "Security",
            "WeatherDelay": "Weather",
        }
        present_causes = {k: v for k, v in cause_cols.items() if k in completed_plot.columns}

        if present_causes and "FlightDate" in completed_plot.columns:
            c_df = completed_plot.dropna(subset=["FlightDate"]).copy()
            c_df["Period"] = pd.to_datetime(c_df["FlightDate"], errors="coerce").dt.to_period("M").dt.to_timestamp()
            c_df = c_df.dropna(subset=["Period"])

            for col_name in present_causes:
                c_df[col_name] = pd.to_numeric(c_df[col_name], errors="coerce").fillna(0).clip(lower=0)

            monthly_causes = c_df.groupby("Period", as_index=False)[list(present_causes.keys())].sum()
            row_totals = monthly_causes[list(present_causes.keys())].sum(axis=1).replace(0, np.nan)
            for col_name in present_causes:
                monthly_causes[col_name] = (monthly_causes[col_name] / row_totals) * 100

            melted = monthly_causes.melt(
                id_vars="Period",
                value_vars=list(present_causes.keys()),
                var_name="RawCause",
                value_name="SharePct",
            ).dropna(subset=["SharePct"])
            melted["Cause"] = melted["RawCause"].map(present_causes)

            fig_cause = px.bar(
                melted,
                x="Period",
                y="SharePct",
                color="Cause",
                barmode="stack",
                title="What causes the delays?",
                labels={"Period": "Month", "SharePct": "% of delay-cause minutes"},
                template="plotly_white",
            )
            fig_cause.update_yaxes(range=[0, 100])
            fig_cause.update_layout(height=360, margin=dict(t=50, b=40, l=40, r=20))
            st.plotly_chart(fig_cause, use_container_width=True)
        else:
            st.caption("Delay-cause columns (e.g., CarrierDelay, WeatherDelay) not found in dataset.")
