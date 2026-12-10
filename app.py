from pathlib import Path
import pandas as pd
import plotly.express as px
import streamlit as st

st.set_page_config(page_title="Florida Flight Reliability", layout="wide")

# 1. Header: title, team members, and brief explanation
st.title("Florida Flight Reliability Explorer")
st.caption("Team: Jasleen Sandhu & Group Five (INFO 450)")
st.write(
    "Explore flight punctuality, delay trends, and carrier performance across Florida "
    "using the cleaned dataset. Filter by airport, airline, and date range to inspect "
    "interactive charts and a live summary table."
)

# 2. Load cleaned data (expects data/flights_clean.csv in your repo folder)
DATA_PATH = Path(__file__).parent / "data" / "flights_clean.csv"


@st.cache_data
def load_data(path: Path) -> pd.DataFrame:
    df = pd.read_csv(path)
    # Adjust column names below to match your exact Phase 3 cleaned columns
    for col in ["flight_date", "FL_DATE", "date"]:
        if col in df.columns:
            df["_date"] = pd.to_datetime(df[col], errors="coerce")
            break
    return df


if not DATA_PATH.exists():
    st.error(
        "Could not find `data/flights_clean.csv`. Save your cleaned Phase 3 file there "
        "before running `streamlit run app.py`."
    )
    st.stop()

df = load_data(DATA_PATH)

# Detect likely column names safely so you can easily adapt if needed
airport_col = next((c for c in ["origin", "ORIGIN", "airport", "AIRPORT"] if c in df.columns), None)
airline_col = next((c for c in ["carrier", "CARRIER", "airline", "AIRLINE", "op_carrier"] if c in df.columns), None)
arr_delay_col = next((c for c in ["arr_delay", "ARR_DELAY", "arrival_delay"] if c in df.columns), None)

# 3. Interactive widgets (airport selectbox, airline multiselect, date-range slider)
c1, c2, c3 = st.columns(3)

filtered = df.copy()

if airport_col:
    airports = ["All"] + sorted(filtered[airport_col].dropna().astype(str).unique().tolist())
    selected_airport = c1.selectbox("Airport", airports)
    if selected_airport != "All":
        filtered = filtered[filtered[airport_col].astype(str) == selected_airport]

if airline_col:
    airlines = sorted(filtered[airline_col].dropna().astype(str).unique().tolist())
    selected_airlines = c2.multiselect("Airlines", airlines, default=airlines[:5])
    if selected_airlines:
        filtered = filtered[filtered[airline_col].astype(str).isin(selected_airlines)]

if "_date" in filtered.columns and filtered["_date"].notna().any():
    min_d = filtered["_date"].min().date()
    max_d = filtered["_date"].max().date()
    start_d, end_d = c3.slider("Date range", min_value=min_d, max_value=max_d, value=(min_d, max_d))
    filtered = filtered[(filtered["_date"].dt.date >= start_d) & (filtered["_date"].dt.date <= end_d)]

if filtered.empty:
    st.warning("No flights match the selected filters.")
    st.stop()

# 4. Two interactive charts + one summary table
chart_left, chart_right = st.columns(2)

if arr_delay_col:
    with chart_left:
        if airline_col:
            avg_by_airline = (
                filtered.groupby(airline_col, as_index=False)[arr_delay_col]
                .mean(numeric_only=True)
                .sort_values(arr_delay_col, ascending=False)
            )
            fig1 = px.bar(
                avg_by_airline,
                x=airline_col,
                y=arr_delay_col,
                title="Average Arrival Delay by Airline (mins)",
            )
        else:
            fig1 = px.histogram(filtered, x=arr_delay_col, title="Arrival Delay Distribution (mins)")
        st.plotly_chart(fig1, width="stretch")

with chart_right:
    if "_date" in filtered.columns and arr_delay_col:
        daily = (
            filtered.groupby(filtered["_date"].dt.to_period("M").astype(str), as_index=False)[arr_delay_col]
            .mean(numeric_only=True)
        )
        fig2 = px.line(daily, x="_date", y=arr_delay_col, markers=True, title="Monthly Average Arrival Delay")
        st.plotly_chart(fig2, width="stretch")
    elif airline_col:
        counts = filtered[airline_col].value_counts().reset_index()
        counts.columns = [airline_col, "flights"]
        fig2 = px.bar(counts, x=airline_col, y="flights", title="Flight Count by Airline")
        st.plotly_chart(fig2, width="stretch")

st.subheader("Summary Table")
if airline_col and arr_delay_col:
    summary = (
        filtered.groupby(airline_col, as_index=False)
        .agg(
            flights=(arr_delay_col, "count"),
            avg_delay=(arr_delay_col, "mean"),
            median_delay=(arr_delay_col, "median"),
        )
        .round(2)
    )
    st.dataframe(summary, width="stretch")
else:
    st.dataframe(filtered.head(25), width="stretch")
