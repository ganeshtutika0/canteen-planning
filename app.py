"""Streamlit dashboard: how well does the canteen meal plan match what people actually eat?"""
import sqlite3

import pandas as pd
import streamlit as st

import etl

WEEKDAYS = {1: "Mon", 2: "Tue", 3: "Wed", 4: "Thu", 5: "Fri"}

st.set_page_config(page_title="Canteen planning", layout="wide")

if not etl.DB_FILE.exists():
    etl.run()


@st.cache_data
def load_kpi_table():
    with sqlite3.connect(etl.DB_FILE) as con:
        df = pd.read_sql_query("SELECT * FROM v_meal_kpi", con, parse_dates=["day"])
        quality = pd.read_sql_query("SELECT * FROM data_quality", con)
    df["weekday"] = df["weekday_no"].map(WEEKDAYS)
    return df, quality


df_all, quality = load_kpi_table()

st.title("Canteen planning: planned vs. sold portions")
st.caption("Source: ERP meal plan and till sales, cleaned by etl.py. Example data.")

with st.sidebar:
    st.header("Filter")
    canteens = st.multiselect("Canteen", sorted(df_all["canteen"].unique()),
                              default=sorted(df_all["canteen"].unique()))
    shifts = st.multiselect("Shift", ["Früh", "Spät", "Nacht"], default=["Früh", "Spät", "Nacht"])
    first, last = df_all["day"].min().date(), df_all["day"].max().date()
    period = st.date_input("Period", (first, last), min_value=first, max_value=last)

df = df_all[df_all["canteen"].isin(canteens) & df_all["shift"].isin(shifts)]
if len(period) == 2:
    df = df[(df["day"].dt.date >= period[0]) & (df["day"].dt.date <= period[1])]
if df.empty:
    st.warning("No data for this selection.")
    st.stop()

planned, sold = df["planned"].sum(), df["sold"].sum()
waste_rate = 1 - sold / planned
sold_out_share = df["sold_out"].mean()

tab_overview, tab_dishes, tab_quality, tab_defs = st.tabs(
    ["Overview", "Dishes", "Data quality", "KPI definitions"])

with tab_overview:
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Planned portions", f"{planned:,}")
    c2.metric("Unsold portions", f"{planned - sold:,}", f"{waste_rate:.1%} of plan", delta_color="off")
    c3.metric("Cost of unsold portions", f"{df['waste_cost'].sum():,.0f} EUR")
    c4.metric("Dishes sold out", f"{sold_out_share:.1%}")

    by_day = df.groupby(["weekday_no", "weekday"]).agg(planned=("planned", "sum"),
                                                       sold=("sold", "sum")).reset_index()
    by_day["unsold %"] = (1 - by_day["sold"] / by_day["planned"]) * 100

    left, right = st.columns(2)
    with left:
        st.subheader("Unsold portions by weekday (%)")
        st.bar_chart(by_day, x="weekday", y="unsold %", sort=False)
        worst = by_day.loc[by_day["unsold %"].idxmax()]
        st.caption(f"Highest on {worst['weekday']}: {worst['unsold %']:.1f}% of planned portions "
                   f"were not sold.")
    with right:
        st.subheader("Cost of unsold portions per week (EUR)")
        week_start = df["day"] - pd.to_timedelta(df["day"].dt.weekday, unit="D")
        st.line_chart(df.groupby(week_start)["waste_cost"].sum())

    st.subheader("By shift")
    by_shift = df.groupby("shift").agg(planned=("planned", "sum"), sold=("sold", "sum"),
                                       waste_cost=("waste_cost", "sum"),
                                       sold_out=("sold_out", "mean"))
    by_shift["unsold %"] = (1 - by_shift["sold"] / by_shift["planned"]) * 100
    by_shift["sold out %"] = by_shift.pop("sold_out") * 100
    st.dataframe(by_shift.round(1), width="stretch")

with tab_dishes:
    by_dish = df.groupby(["dish", "category"]).agg(
        planned=("planned", "sum"), sold=("sold", "sum"),
        waste_cost=("waste_cost", "sum"), sold_out=("sold_out", "mean")).reset_index()
    by_dish["unsold %"] = (1 - by_dish["sold"] / by_dish["planned"]) * 100
    by_dish["sold out %"] = by_dish.pop("sold_out") * 100
    by_dish = by_dish.sort_values("waste_cost", ascending=False)
    st.subheader("Cost of unsold portions by dish (EUR)")
    st.bar_chart(by_dish, x="dish", y="waste_cost", sort="-waste_cost")
    st.dataframe(by_dish.round(1), width="stretch", hide_index=True)
    st.download_button("Download table (CSV)", by_dish.round(1).to_csv(index=False).encode("utf-8"),
                       file_name="dish_kpis.csv", mime="text/csv")

with tab_quality:
    st.write("What the ETL step found and fixed when it loaded the two source files:")
    labels = {
        "plan_rows_in": "Rows in ERP meal plan",
        "sales_rows_in": "Rows in till export",
        "plan_duplicates_removed": "Duplicate plan rows removed (re-exports)",
        "dish_spellings_merged": "Dishes that had several spellings (merged)",
        "missing_cost_filled": "Missing cost per portion (filled with the dish's typical cost)",
        "sales_rows_invalid": "Sales rows removed (empty or negative quantity)",
        "sales_unknown_canteen": "Sales rows removed (canteen not in the meal plan)",
        "plan_without_sales": "Plan rows without a sales record",
        "sold_above_plan_capped": "Rows where sold was above planned (capped)",
        "rows_loaded": "Rows loaded into the database",
    }
    table = quality.assign(check=quality["check_name"].map(labels))[["check", "value"]]
    st.dataframe(table, width="stretch", hide_index=True)

with tab_defs:
    st.markdown("""
**Unsold portions** = planned portions − sold portions

**Unsold %** = unsold portions / planned portions

**Cost of unsold portions** = unsold portions × cost per portion (ingredients only)

**Dishes sold out** = share of dish-shifts where the till showed the dish as sold out before the shift ended

All KPIs are calculated per dish, canteen, shift and day in the SQL view `v_meal_kpi` and then
summed, so the totals are always weighted by portions.
""")
