"""MCP server for the canteen database.

An AI assistant (for example Claude Desktop) can connect to this server and call the tools below
to answer questions about the meal plan, instead of guessing.

Run:  python mcp_server.py        (starts the server, the assistant launches it itself)
"""
import sqlite3

from mcp.server.fastmcp import FastMCP

import etl

mcp = FastMCP("canteen-planning")

WEEKDAYS = {1: "Monday", 2: "Tuesday", 3: "Wednesday", 4: "Thursday", 5: "Friday"}


def query(sql, params=()):
    """Run a read-only query against the canteen database and return a list of dicts."""
    if not etl.DB_FILE.exists():
        etl.run()
    with sqlite3.connect(f"file:{etl.DB_FILE}?mode=ro", uri=True) as con:
        con.row_factory = sqlite3.Row
        return [dict(row) for row in con.execute(sql, params)]


@mcp.tool()
def kpi_summary(canteen: str = "") -> dict:
    """Overall KPIs: planned and sold portions, unsold %, cost of unsold portions, sell-out rate.

    canteen: optional, for example "Kantine Ost". Leave empty for all canteens.
    """
    row = query(
        """SELECT SUM(planned) AS planned, SUM(sold) AS sold,
                  ROUND(100.0 * (SUM(planned) - SUM(sold)) / SUM(planned), 1) AS unsold_pct,
                  ROUND(SUM(waste_cost), 0) AS cost_of_unsold_eur,
                  ROUND(100.0 * AVG(sold_out), 1) AS sold_out_pct
           FROM v_meal_kpi WHERE (? = '' OR canteen = ?)""",
        (canteen, canteen),
    )[0]
    return row


@mcp.tool()
def unsold_by_weekday(canteen: str = "") -> list:
    """Unsold portions in % and cost of unsold portions for each weekday.

    canteen: optional, for example "Kantine West". Leave empty for all canteens.
    """
    rows = query(
        """SELECT weekday_no, SUM(planned) AS planned, SUM(sold) AS sold,
                  ROUND(100.0 * (SUM(planned) - SUM(sold)) / SUM(planned), 1) AS unsold_pct,
                  ROUND(SUM(waste_cost), 0) AS cost_of_unsold_eur
           FROM v_meal_kpi WHERE (? = '' OR canteen = ?)
           GROUP BY weekday_no ORDER BY weekday_no""",
        (canteen, canteen),
    )
    for row in rows:
        row["weekday"] = WEEKDAYS[row.pop("weekday_no")]
    return rows


@mcp.tool()
def top_unsold_dishes(limit: int = 5, weekday: str = "") -> list:
    """Dishes with the highest cost of unsold portions.

    limit: how many dishes to return (1 to 20).
    weekday: optional, "Monday" to "Friday". Leave empty for all weekdays.
    """
    limit = max(1, min(int(limit), 20))
    numbers = {name.lower(): number for number, name in WEEKDAYS.items()}
    number = numbers.get(weekday.strip().lower(), 0)
    return query(
        """SELECT dish, SUM(planned) AS planned, SUM(sold) AS sold,
                  ROUND(100.0 * (SUM(planned) - SUM(sold)) / SUM(planned), 1) AS unsold_pct,
                  ROUND(SUM(waste_cost), 0) AS cost_of_unsold_eur
           FROM v_meal_kpi WHERE (? = 0 OR weekday_no = ?)
           GROUP BY dish ORDER BY SUM(waste_cost) DESC LIMIT ?""",
        (number, number, limit),
    )


@mcp.tool()
def data_quality_report() -> list:
    """What the ETL step found and fixed when it loaded the ERP and till files."""
    return query("SELECT check_name, value FROM data_quality")


if __name__ == "__main__":
    mcp.run()
