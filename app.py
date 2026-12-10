from pathlib import Path
import pandas as pd
import plotly.express as px
import streamlit as st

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
    "**Team:** Riley Mitchell, Tahir Ali, Michael Frasketi, Jasleen Sandhu"
)
st.info(
    "Built for travelers and travel managers comparing flight reliability across Florida "
    "departures using the pre-cleaned `data/flights_clean.csv` dataset. Adjust the "
    "controls below to update both charts and the summary table on this page."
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
