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
# --- Statistics & Reference-Style Charts (Paste at line 210) ---
import plotly.graph_objects as go

st.divider()
st.subheader("Key Statistics")

if view.empty:
    st.info("No rows match the current filters.")
else:
    total_flights = len(view)
    cancelled_rate = (
        view["Cancelled"].mean() * 100
        if "Cancelled" in view.columns
        else 0.0
    )

    if delay_col and delay_col in view.columns:
        valid_delays = view[delay_col].dropna()
        ontime_pct = (valid_delays <= 15).mean() * 100 if len(valid_delays) else 0.0
        median_delay = valid_delays.median() if len(valid_delays) else 0.0
        mean_delay = valid_delays.mean() if len(valid_delays) else 0.0
        late_1hr_pct = (valid_delays >= 60).mean() * 100 if len(valid_delays) else 0.0
        p90_delay = valid_delays.quantile(0.90) if len(valid_delays) else 0.0
        iqr_delay = (
            valid_delays.quantile(0.75) - valid_delays.quantile(0.25)
            if len(valid_delays)
            else 0.0
        )
    else:
        valid_delays = pd.Series(dtype=float)
        ontime_pct = median_delay = mean_delay = late_1hr_pct = p90_delay = iqr_delay = 0.0

    k1, k2, k3, k4, k5 = st.columns(5)
    k1.metric("Scheduled flights", f"{total_flights:,}")
    k2.metric("On-time arrival", f"{ontime_pct:.1f}%")
    k3.metric("Cancellation rate", f"{cancelled_rate:.2f}%")
    k4.metric("Median arrival delay", f"{median_delay:.0f} min")
    k5.metric("Flights 1+ hr late", f"{late_1hr_pct:.1f}%")

    with st.expander("More descriptive statistics"):
        stats_df = pd.DataFrame({
            "Metric": [
                "Mean Delay (min)",
                "Median Delay (min)",
                "IQR (Q3 - Q1, min)",
                "90th Percentile Delay (min)",
                "Std. Deviation (min)",
            ],
            "Value": [
                round(mean_delay, 2),
                round(median_delay, 2),
                round(iqr_delay, 2),
                round(p90_delay, 2),
                round(valid_delays.std(), 2) if len(valid_delays) else 0.0,
            ],
        })
        st.dataframe(stats_df, hide_index=True, width="stretch")

    st.subheader("Delay & Reliability Charts")

    # Resolve departure hour column if available
    if "DepHour" in view.columns:
        hour_series = pd.to_numeric(view["DepHour"], errors="coerce")
    elif "CRSDepTime" in view.columns:
        hour_series = (
            pd.to_numeric(view["CRSDepTime"], errors="coerce") // 100
        )
    else:
        hour_series = None

    row1_left, row1_right = st.columns(2)

    # 1. On-time arrival %, 7-day rolling average by Origin
    with row1_left:
        if (
            delay_col
            and delay_col in view.columns
            and "FlightDate" in view.columns
            and "Origin" in view.columns
        ):
            rolling_df = (
                view.assign(
                    _date=pd.to_datetime(view["FlightDate"], errors="coerce").dt.normalize(),
                    _ontime=(view[delay_col] <= 15).astype(float) * 100,
                )
                .dropna(subset=["_date", "_ontime", "Origin"])
                .groupby(["Origin", "_date"], as_index=False)["_ontime"]
                .mean()
                .sort_values("_date")
            )
            rolling_df["Rolling7d"] = (
                rolling_df.groupby("Origin")["_ontime"]
                .transform(lambda s: s.rolling(7, min_periods=1).mean())
            )
            if not rolling_df.empty:
                fig_roll = px.line(
                    rolling_df,
                    x="_date",
                    y="Rolling7d",
                    color="Origin",
                    title="On-time arrival %, 7-day rolling average",
                    labels={
                        "_date": "Date",
                        "Rolling7d": "% on time (7-day avg)",
                        "Origin": "Airport",
                    },
                )
                fig_roll.update_layout(height=360, margin=dict(t=45, b=40))
                st.plotly_chart(fig_roll, width="stretch")
            else:
                st.caption("Not enough date/origin data for 7-day rolling average.")
        else:
            st.caption("Requires 'FlightDate', 'Origin', and delay column.")

    # 2. On-time % by scheduled departure hour
    with row1_right:
        if delay_col and delay_col in view.columns and hour_series is not None:
            hr_df = (
                view.assign(
                    _hour=hour_series,
                    _ontime=(view[delay_col] <= 15).astype(float) * 100,
                )
                .dropna(subset=["_hour", "_ontime"])
            )
            hr_df = hr_df[(hr_df["_hour"] >= 0) & (hr_df["_hour"] <= 23)]
            hr_summary = (
                hr_df.groupby("_hour", as_index=False)["_ontime"]
                .mean()
                .sort_values("_hour")
            )
            if not hr_summary.empty:
                fig_hr = px.bar(
                    hr_summary,
                    x="_hour",
                    y="_ontime",
                    color="_ontime",
                    color_continuous_scale="RdYlGn",
                    range_color=[40, 95],
                    title="On-time % by scheduled departure hour",
                    labels={
                        "_hour": "Scheduled departure hour (0–23)",
                        "_ontime": "% on time",
                    },
                )
                fig_hr.update_layout(
                    height=360,
                    coloraxis_showscale=False,
                    xaxis=dict(dtick=1),
                    margin=dict(t=45, b=40),
                )
                st.plotly_chart(fig_hr, width="stretch")
            else:
                st.caption("No departure hour data available.")
        else:
            st.caption("No departure hour column ('DepHour' or 'CRSDepTime') found.")

    row2_left, row2_right = st.columns(2)

    # 3. What causes the delays? (Stacked % bar over time)
    with row2_left:
        cause_cols = {
            "CarrierDelay": "Carrier",
            "LateAircraftDelay": "Late aircraft",
            "NASDelay": "National Air System",
            "SecurityDelay": "Security",
            "WeatherDelay": "Weather",
        }
        available_causes = [c for c in cause_cols if c in view.columns]
        if available_causes and "FlightDate" in view.columns:
            c_df = view[["FlightDate"] + available_causes].copy()
            c_df["_period"] = pd.to_datetime(c_df["FlightDate"], errors="coerce").dt.to_period("M").dt.to_timestamp()
            for c in available_causes:
                c_df[c] = pd.to_numeric(c_df[c], errors="coerce").fillna(0).clip(lower=0)
            monthly_causes = c_df.dropna(subset=["_period"]).groupby("_period", as_index=False)[available_causes].sum()
            row_totals = monthly_causes[available_causes].sum(axis=1).replace(0, pd.NA)
            for c in available_causes:
                monthly_causes[cause_cols[c]] = (monthly_causes[c] / row_totals) * 100

            melted = monthly_causes.melt(
                id_vars="_period",
                value_vars=[cause_cols[c] for c in available_causes],
                var_name="Cause",
                value_name="Pct",
            ).dropna(subset=["Pct"])

            if not melted.empty:
                fig_cause = px.bar(
                    melted,
                    x="_period",
                    y="Pct",
                    color="Cause",
                    title="What causes the delays?",
                    labels={"_period": "", "Pct": "% of delay-cause minutes"},
                )
                fig_cause.update_layout(
                    barmode="stack",
                    height=360,
                    yaxis=dict(range=[0, 100]),
                    margin=dict(t=45, b=40),
                )
                st.plotly_chart(fig_cause, width="stretch")
            else:
                st.caption("No delay-cause minutes recorded for this selection.")
        else:
            st.caption("Delay-cause columns ('CarrierDelay', 'WeatherDelay', etc.) not in dataset.")

    # 4. Arrival delay distribution (On time vs 15+ min late)
    with row2_right:
        if delay_col and delay_col in view.columns:
            dist_df = view[[delay_col]].dropna().copy()
            dist_df["_delay"] = pd.to_numeric(dist_df[delay_col], errors="coerce")
            dist_df = dist_df.dropna(subset=["_delay"])
            dist_df["Status"] = dist_df["_delay"].apply(
                lambda x: "15+ min late" if x > 15 else "On time"
            )
            # Clip extreme tail slightly for readability like the reference chart
            dist_df["_delay_clipped"] = dist_df["_delay"].clip(-60, 210)
            if not dist_df.empty:
                fig_dist = px.histogram(
                    dist_df,
                    x="_delay_clipped",
                    color="Status",
                    nbins=65,
                    barmode="overlay",
                    color_discrete_map={"On time": "#2c5aa0", "15+ min late": "#c0392b"},
                    title="Arrival delay distribution",
                    labels={"_delay_clipped": "Arrival delay (min)", "count": "Flights"},
                )
                fig_dist.update_layout(height=360, margin=dict(t=45, b=40))
                st.plotly_chart(fig_dist, width="stretch")
            else:
                st.caption("No delay values available for distribution.")
