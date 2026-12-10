"""Creates two example export files that look like what a canteen team could get:

  data/erp_meal_plan.csv   - weekly meal plan from the ERP (German format, semicolon)
  data/pos_sales.csv       - sales from the till system (ISO dates, comma)

The numbers are example data, generated with a fixed seed so the results are repeatable.
Run:  python make_sample_data.py
"""
import csv
import random
from datetime import date, timedelta

rng = random.Random(2026)

# dish: (category, cost per portion in EUR, popularity)
DISHES = {
    "Currywurst mit Pommes": ("Fleisch", 2.10, 1.30),
    "Wiener Schnitzel mit Kartoffelsalat": ("Fleisch", 3.20, 1.10),
    "Hähnchen-Geschnetzeltes mit Reis": ("Fleisch", 2.60, 0.90),
    "Spaghetti Bolognese": ("Pasta", 1.70, 1.20),
    "Käsespätzle": ("Vegetarisch", 1.60, 1.00),
    "Pizza Margherita": ("Vegetarisch", 1.40, 0.95),
    "Gemüsecurry mit Reis": ("Vegan", 1.50, 0.70),
    "Linseneintopf": ("Vegan", 1.10, 0.50),
    "Lachsfilet mit Dillsoße": ("Fisch", 3.80, 0.65),
}
CANTEENS = {"Kantine Ost": 1.2, "Kantine West": 1.0}
SHIFTS = {"Früh": 420, "Spät": 380, "Nacht": 150}          # people eating per canteen
WEEKDAY = {0: 1.05, 1: 1.08, 2: 1.00, 3: 0.95, 4: 0.72}    # Friday is quiet
PLANNER_BIAS = 1.12                                          # planners tend to plan a bit high

# spelling variants that really show up when several people type dish names
VARIANTS = {
    "Currywurst mit Pommes": ["Currywurst m. Pommes", "currywurst mit pommes"],
    "Wiener Schnitzel mit Kartoffelsalat": ["Wiener Schnitzel m. Kartoffelsalat"],
    "Spaghetti Bolognese": ["Spaghetti Bolognese ", "Spaghetti bolognese"],
    "Käsespätzle": ["Kaesespaetzle", "Käsespätzle "],
    "Hähnchen-Geschnetzeltes mit Reis": ["Hähnchengeschnetzeltes mit Reis"],
}


def de_number(x, digits=2):
    return f"{x:.{digits}f}".replace(".", ",")


days = []
d = date(2026, 9, 7)
while d <= date(2026, 11, 27):
    if d.weekday() < 5 and d != date(2026, 10, 3):           # no weekends, Tag der Deutschen Einheit
        days.append(d)
    d += timedelta(days=1)

plan_rows, pos_rows = [], []
names = list(DISHES)
for day in days:
    for canteen, size in CANTEENS.items():
        for shift, people in SHIFTS.items():
            menu = rng.sample(names, 4)
            weights = {m: DISHES[m][2] for m in menu}
            total_w = sum(weights.values())
            for dish in menu:
                share = weights[dish] / total_w
                base = people * size * 0.85 * share * 1.0
                planned = round(base * PLANNER_BIAS * rng.uniform(0.92, 1.08))
                demand = base * WEEKDAY[day.weekday()] * rng.uniform(0.85, 1.15)
                sold = min(round(demand), planned)
                sold_out = 1 if round(demand) >= planned else 0
                cost = DISHES[dish][1]

                plan_name = dish
                if dish in VARIANTS and rng.random() < 0.25:
                    plan_name = rng.choice(VARIANTS[dish])
                cost_text = "" if rng.random() < 0.03 else de_number(cost)
                plan_rows.append([day.strftime("%d.%m.%Y"), canteen, shift, plan_name,
                                  DISHES[dish][0], planned, cost_text])

                pos_name = dish
                if dish in VARIANTS and rng.random() < 0.15:
                    pos_name = rng.choice(VARIANTS[dish])
                pos_rows.append([day.isoformat(), canteen, shift, pos_name, sold, sold_out])

# the ERP export sometimes contains rows twice (re-export of a corrected week)
for row in rng.sample(plan_rows, 14):
    plan_rows.append(row[:])
rng.shuffle(plan_rows)

# a few things that should never be in a till export
pos_rows.append(["2026-09-15", "Kantine Ost", "Früh", "Currywurst mit Pommes", -5, 0])
pos_rows.append(["2026-09-16", "Kantine West", "Spät", "Käsespätzle", "", 0])
pos_rows.append(["2026-10-12", "Kantine Süd", "Früh", "Linseneintopf", 80, 0])     # canteen not in the plan

with open("data/erp_meal_plan.csv", "w", newline="", encoding="utf-8") as f:
    w = csv.writer(f, delimiter=";")
    w.writerow(["Datum", "Kantine", "Schicht", "Gericht", "Kategorie", "Geplante_Portionen", "Kosten_pro_Portion"])
    w.writerows(plan_rows)

with open("data/pos_sales.csv", "w", newline="", encoding="utf-8") as f:
    w = csv.writer(f)
    w.writerow(["date", "canteen", "shift", "dish", "portions_sold", "sold_out"])
    w.writerows(pos_rows)

print(len(plan_rows), "plan rows,", len(pos_rows), "sales rows")
