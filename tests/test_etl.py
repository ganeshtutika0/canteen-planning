import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import etl  # noqa: E402


def make_inputs():
    plan = pd.DataFrame({
        "day": ["07.09.2026", "07.09.2026", "07.09.2026", "08.09.2026"],
        "canteen": ["Kantine Ost"] * 4,
        "shift": ["Früh"] * 4,
        "dish": ["Käsespätzle", "Kaesespaetzle", "Currywurst mit Pommes", "Currywurst m. Pommes"],
        "category": ["Vegetarisch", "Vegetarisch", "Fleisch", "Fleisch"],
        "planned": ["100", "100", "80", "90"],
        "cost": ["1,60", "1,60", "", "2,10"],
    })
    sales = pd.DataFrame({
        "day": ["2026-09-07", "2026-09-07", "2026-09-08", "2026-09-08"],
        "canteen": ["Kantine Ost", "Kantine Ost", "Kantine Ost", "Kantine Süd"],
        "shift": ["Früh"] * 4,
        "dish": ["Käsespätzle", "Currywurst mit Pommes", "Currywurst mit Pommes", "Linseneintopf"],
        "sold": ["90", "-3", "85", "10"],
        "sold_out": ["0", "0", "1", "0"],
    })
    return plan, sales


def test_dish_key_merges_spellings():
    assert etl.dish_key("Käsespätzle ") == etl.dish_key("Kaesespaetzle")
    assert etl.dish_key("Currywurst m. Pommes") == etl.dish_key("currywurst mit pommes")


def test_clean_counts_and_values():
    merged, log = etl.clean(*make_inputs())
    assert log["plan_duplicates_removed"] == 1
    assert log["missing_cost_filled"] == 1
    assert log["sales_rows_invalid"] == 1
    assert log["sales_unknown_canteen"] == 1
    assert log["plan_without_sales"] == 1          # Currywurst on 07.09. has no valid sale
    assert merged["dish"].nunique() == 2
    assert len(merged) == 2
    row = merged[merged["day"] == "2026-09-08"].iloc[0]
    assert row["sold"] == 85 and row["planned"] == 90


def test_load_and_view(tmp_path):
    merged, log = etl.clean(*make_inputs())
    db = tmp_path / "t.db"
    etl.load(merged, log, db)
    import sqlite3
    with sqlite3.connect(db) as con:
        rows = con.execute("SELECT planned, sold, unsold, waste_cost FROM v_meal_kpi "
                           "ORDER BY day").fetchall()
    assert rows[0][:3] == (100, 90, 10)
    assert round(rows[0][3], 2) == 16.0           # 10 unsold * 1.60 EUR
