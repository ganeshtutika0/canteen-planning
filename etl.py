"""ETL: read the ERP meal plan and the till sales, clean both, join them, load into SQLite.

Run:  python etl.py
Result: canteen.db with the tables dish, meal_day, data_quality and the view v_meal_kpi.
"""
import re
import sqlite3
from pathlib import Path

import pandas as pd

BASE = Path(__file__).parent
PLAN_FILE = BASE / "data" / "erp_meal_plan.csv"
SALES_FILE = BASE / "data" / "pos_sales.csv"
DB_FILE = BASE / "canteen.db"


# ---------- extract ----------

def read_plan(path=PLAN_FILE):
    # the ERP export uses ; as separator and German formats
    df = pd.read_csv(path, sep=";", dtype=str)
    return df.rename(columns={
        "Datum": "day", "Kantine": "canteen", "Schicht": "shift", "Gericht": "dish",
        "Kategorie": "category", "Geplante_Portionen": "planned", "Kosten_pro_Portion": "cost",
    })


def read_sales(path=SALES_FILE):
    df = pd.read_csv(path, dtype=str)
    return df.rename(columns={"date": "day", "portions_sold": "sold"})


# ---------- transform ----------

def dish_key(name):
    """Same dish, different spelling -> same key."""
    s = str(name).strip().lower()
    s = re.sub(r"\bm\.\s", "mit ", s)
    for a, b in (("ä", "ae"), ("ö", "oe"), ("ü", "ue"), ("ß", "ss")):
        s = s.replace(a, b)
    return re.sub(r"[^a-z0-9]", "", s)


def clean(plan, sales):
    log = {}
    plan, sales = plan.copy(), sales.copy()
    log["plan_rows_in"], log["sales_rows_in"] = len(plan), len(sales)

    for df in (plan, sales):
        for col in ("canteen", "shift", "dish"):
            df[col] = df[col].str.strip()
        df["key"] = df["dish"].map(dish_key)

    # plan: German date and decimal comma
    plan["day"] = pd.to_datetime(plan["day"], format="%d.%m.%Y")
    plan["planned"] = pd.to_numeric(plan["planned"], errors="coerce")
    plan["cost"] = pd.to_numeric(plan["cost"].str.replace(",", ".", regex=False), errors="coerce")

    # one name per dish: the most common spelling
    names = (pd.concat([plan[["key", "dish"]], sales[["key", "dish"]]])
             .groupby("key")["dish"].agg(lambda s: s.value_counts().idxmax()))
    log["dish_spellings_merged"] = int(
        pd.concat([plan, sales]).groupby("key")["dish"].nunique().gt(1).sum())
    plan["dish"] = plan["key"].map(names)
    sales["dish"] = sales["key"].map(names)

    # plan: duplicate rows from re-exports
    before = len(plan)
    plan = plan.drop_duplicates(subset=["day", "canteen", "shift", "key"])
    log["plan_duplicates_removed"] = before - len(plan)

    # plan: missing cost -> typical cost of that dish
    typical = plan.groupby("key")["cost"].median()
    missing = plan["cost"].isna()
    plan.loc[missing, "cost"] = plan.loc[missing, "key"].map(typical)
    log["missing_cost_filled"] = int(missing.sum())

    # sales: clean numbers, drop impossible rows
    sales["day"] = pd.to_datetime(sales["day"], format="%Y-%m-%d")
    sales["sold"] = pd.to_numeric(sales["sold"], errors="coerce")
    sales["sold_out"] = pd.to_numeric(sales["sold_out"], errors="coerce").fillna(0).astype(int)
    bad = sales["sold"].isna() | (sales["sold"] < 0)
    log["sales_rows_invalid"] = int(bad.sum())
    sales = sales[~bad]

    known = set(plan["canteen"])
    unknown = ~sales["canteen"].isin(known)
    log["sales_unknown_canteen"] = int(unknown.sum())
    sales = sales[~unknown]

    sales = sales.drop_duplicates(subset=["day", "canteen", "shift", "key"])

    # join plan and sales
    merged = plan.merge(sales[["day", "canteen", "shift", "key", "sold", "sold_out"]],
                        on=["day", "canteen", "shift", "key"], how="left")
    log["plan_without_sales"] = int(merged["sold"].isna().sum())
    merged = merged.dropna(subset=["sold", "planned"])
    # cannot sell more than was cooked: cap, and count it
    over = merged["sold"] > merged["planned"]
    log["sold_above_plan_capped"] = int(over.sum())
    merged.loc[over, "sold"] = merged.loc[over, "planned"]

    log["rows_loaded"] = len(merged)
    return merged, log


# ---------- load ----------

VIEW_SQL = """
DROP VIEW IF EXISTS v_meal_kpi;
CREATE VIEW v_meal_kpi AS
SELECT
    m.day, m.canteen, m.shift, d.dish_name AS dish, d.category,
    m.planned, m.sold, m.sold_out, m.cost_per_portion,
    m.planned - m.sold                                  AS unsold,
    (m.planned - m.sold) * m.cost_per_portion           AS waste_cost,
    1.0 * (m.planned - m.sold) / m.planned              AS waste_rate,
    CAST(strftime('%w', m.day) AS INTEGER)              AS weekday_no
FROM meal_day m
JOIN dish d ON d.dish_id = m.dish_id;
"""


def load(merged, log, db=DB_FILE):
    dishes = (merged.groupby("dish").agg(category=("category", "first"),
                                         cost=("cost", "median")).reset_index())
    dishes["dish_id"] = range(1, len(dishes) + 1)
    facts = merged.merge(dishes[["dish", "dish_id"]], on="dish")
    facts = facts.rename(columns={"cost": "cost_per_portion"})
    facts["day"] = facts["day"].dt.strftime("%Y-%m-%d")

    with sqlite3.connect(db) as con:
        con.executescript("""
            DROP VIEW IF EXISTS v_meal_kpi;
            DROP TABLE IF EXISTS meal_day; DROP TABLE IF EXISTS dish; DROP TABLE IF EXISTS data_quality;
            CREATE TABLE dish (dish_id INTEGER PRIMARY KEY, dish_name TEXT, category TEXT, cost REAL);
            CREATE TABLE meal_day (day TEXT, canteen TEXT, shift TEXT, dish_id INTEGER,
                                   planned INTEGER, sold INTEGER, sold_out INTEGER,
                                   cost_per_portion REAL,
                                   PRIMARY KEY (day, canteen, shift, dish_id));
            CREATE TABLE data_quality (check_name TEXT, value INTEGER);
        """)
        dishes.rename(columns={"dish": "dish_name"})[["dish_id", "dish_name", "category", "cost"]] \
            .to_sql("dish", con, if_exists="append", index=False)
        facts[["day", "canteen", "shift", "dish_id", "planned", "sold", "sold_out",
               "cost_per_portion"]].astype({"planned": int, "sold": int}) \
            .to_sql("meal_day", con, if_exists="append", index=False)
        pd.DataFrame(list(log.items()), columns=["check_name", "value"]) \
            .to_sql("data_quality", con, if_exists="append", index=False)
        con.executescript(VIEW_SQL)


def run():
    merged, log = clean(read_plan(), read_sales())
    load(merged, log)
    return log


if __name__ == "__main__":
    for name, value in run().items():
        print(f"{name:28} {value}")
