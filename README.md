# Canteen planning dashboard

A small data project for a factory canteen: **how well does the meal plan from the ERP match what
people actually buy at the till?** Portions that are cooked but not sold cost money. Dishes that
sell out early annoy employees.

The project takes two raw exports, cleans them (ETL), stores them in a small database and shows the
results in a web app.

## Screenshots

![Overview](overview.png)

![Dishes](dishes.png)

## The problem

- The meal plan comes from the ERP as a German-formatted CSV (`;` separator, `07.09.2026`, `1,60`).
- The sales come from the till system as a different CSV (ISO dates, other column names).
- The same dish is spelled in several ways, some rows are exported twice, some costs are empty, and
  the till export contains invalid rows.
- Without cleaning, the two files cannot be compared and the numbers are not reliable.

## What the project does

1. `make_sample_data.py` creates the two example export files in `data/`.
2. `etl.py` reads both files, cleans them, joins plan and sales, and loads them into SQLite
   (`canteen.db`). A SQL view `v_meal_kpi` holds the KPI logic.
3. `app.py` is a Streamlit web app with filters (canteen, shift, period) and four tabs:
   Overview, Dishes, Data quality, KPI definitions.
4. `mcp_server.py` offers the same KPIs as tools for AI assistants (see below).

## Cleaning steps (in `etl.py`)

| Problem | What the ETL does |
|---|---|
| German date and decimal comma | converts to real dates and numbers |
| Dish spelled differently (`Käsespätzle`, `Kaesespaetzle`, `Currywurst m. Pommes`) | builds a key from the name and merges to the most common spelling |
| Plan rows exported twice | removes duplicates on day, canteen, shift, dish |
| Cost per portion missing | fills with the typical (median) cost of that dish and counts it |
| Negative or empty quantity in sales | removes the row and counts it |
| Sales for a canteen that is not in the plan | removes the row and counts it |

All counts are stored in the table `data_quality` and shown in the app.

## KPIs

- Unsold portions = planned − sold
- Unsold % = unsold / planned
- Cost of unsold portions = unsold × cost per portion
- Dishes sold out = share of dish-shifts that were sold out

## What the example data shows

In the example data the meal plan is almost the same on every weekday, but demand on Fridays is much
lower. About 35% of the planned Friday portions are not sold, compared with 7–10% from Monday to
Wednesday. Friday alone accounts for roughly half of the cost of unsold portions. At the same time,
about 19% of dish-shifts sell out. A weekday factor in the planning would address both.

## MCP server (tool calling for AI assistants)

`mcp_server.py` makes the canteen database available to AI assistants through the
Model Context Protocol (MCP). An assistant such as Claude Desktop can then call tools instead of
guessing numbers. The server only reads the database.

| Tool | What it returns |
|---|---|
| `kpi_summary` | planned and sold portions, unsold %, cost of unsold portions, sell-out rate (optional canteen filter) |
| `unsold_by_weekday` | unsold % and cost of unsold portions for Monday to Friday |
| `top_unsold_dishes` | dishes with the highest cost of unsold portions (optional weekday filter) |
| `data_quality_report` | what the ETL step found and fixed |

Try it without an AI app: `python demo_client.py` starts the server, lists the tools and calls each one.

To connect Claude Desktop, add this to its config file (Settings, Developer, Edit config) and
adjust the paths:

```json
{
  "mcpServers": {
    "canteen-planning": {
      "command": "C:\\path\\to\\canteen-planning\\.venv\\Scripts\\python.exe",
      "args": ["C:\\path\\to\\canteen-planning\\mcp_server.py"]
    }
  }
}
```

Then ask: "On which weekday do we waste the most food, and how much does it cost?"

## Run it

```
python -m venv .venv
.venv\Scripts\activate          (Windows)
pip install -r requirements.txt
python make_sample_data.py
python etl.py
streamlit run app.py
```

Tests: `pytest`

## Note on the data

The data is generated example data (fixed random seed). Dish names are typical German canteen
dishes. Numbers are not from a real canteen.
