import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import etl  # noqa: E402
import mcp_server  # noqa: E402


def setup_module(module):
    etl.run()


def test_kpi_summary_matches_dashboard_numbers():
    kpi = mcp_server.kpi_summary()
    assert kpi["planned"] > kpi["sold"] > 0
    assert 0 < kpi["unsold_pct"] < 100


def test_friday_is_worst_weekday():
    rows = mcp_server.unsold_by_weekday()
    assert len(rows) == 5
    worst = max(rows, key=lambda r: r["unsold_pct"])
    assert worst["weekday"] == "Friday"


def test_top_dishes_limit_and_filter():
    assert len(mcp_server.top_unsold_dishes(limit=3)) == 3
    friday = mcp_server.top_unsold_dishes(limit=2, weekday="friday")
    assert len(friday) == 2
    assert friday[0]["cost_of_unsold_eur"] >= friday[1]["cost_of_unsold_eur"]


def test_unknown_canteen_returns_empty_values():
    kpi = mcp_server.kpi_summary(canteen="Kantine Nord")
    assert kpi["planned"] is None
