"""Deterministic synthetic data for a B2B industrial-distribution warehouse.

Everything here is invented: names, prices and orders come from a seeded random
generator, so the project can be shared publicly and results are reproducible.
"""
from __future__ import annotations

import csv
import datetime as dt
import random
import tempfile
from pathlib import Path

import duckdb

from .schema import DDL, TABLE_ORDER

REGION_CITIES = {
    "North": ["Delhi", "Jaipur", "Chandigarh"],
    "South": ["Chennai", "Bengaluru", "Hyderabad"],
    "East": ["Kolkata", "Bhubaneswar", "Patna"],
    "West": ["Mumbai", "Pune", "Ahmedabad"],
}
SEGMENTS = ["Contractor", "Manufacturer", "Government", "Retail"]
CHANNELS = ["Web", "Phone", "EDI", "Branch"]
STATUSES = ["Delivered", "Shipped", "Processing", "Cancelled", "Returned"]
STATUS_WEIGHTS = [70, 8, 5, 9, 8]
WAREHOUSES = ["Chennai", "Mumbai", "Delhi"]
COUNTRIES = ["India", "China", "Germany", "USA", "Japan", "Italy"]

CATEGORIES = {
    "Fasteners": ["Hex Bolt", "Machine Screw", "Anchor Nut", "Washer Set", "Rivet Pack"],
    "Bearings": ["Ball Bearing", "Roller Bearing", "Thrust Bearing", "Pillow Block", "Needle Bearing"],
    "Hydraulics": ["Hydraulic Hose", "Gear Pump", "Check Valve", "Pressure Gauge", "Cylinder Seal"],
    "Electrical": ["Contactor", "Relay", "Cable Gland", "Circuit Breaker", "Terminal Block"],
    "Safety": ["Safety Gloves", "Hard Hat", "Respirator", "Ear Defender", "Safety Harness"],
    "Tools": ["Torque Wrench", "Drill Bit Set", "Angle Grinder", "Vernier Caliper", "Socket Set"],
}
SPECS = ["M6", "M8", "M10", "M12", "1/4in", "1/2in", "3/4in", "Heavy Duty", "Standard", "Industrial"]

_ADJ = ["Apex", "Bharat", "Coastal", "Deccan", "Eastern", "Falcon", "Granite", "Horizon",
        "Indus", "Jupiter", "Kaveri", "Lotus"]
_NOUN = ["Fabrication", "Engineering", "Infra", "Industries", "Constructions", "Metalworks",
         "Machinery", "Projects", "Systems", "Contracting", "Mining", "Logistics"]
_SUFFIX = ["Ltd", "Pvt Ltd", "Works", "& Co"]

_REP_FIRST = ["Aarav", "Divya", "Karthik", "Meera", "Nikhil", "Priya", "Rahul", "Sneha", "Vikram", "Anjali"]
_REP_LAST = ["Iyer", "Nair", "Reddy", "Sharma", "Patel", "Das"]

START = dt.date(2024, 1, 1)
END = dt.date(2025, 12, 31)


def _write_csv(path: Path, header: list[str], rows: list[tuple]) -> None:
    with path.open("w", newline="") as f:
        w = csv.writer(f)
        w.writerow(header)
        for r in rows:
            w.writerow(["" if v is None else v for v in r])


def generate_tables(seed: int = 42) -> dict[str, tuple[list[str], list[tuple]]]:
    rng = random.Random(seed)
    span_days = (END - START).days

    # --- suppliers ---------------------------------------------------------------------
    sup_names = [f"{a} {n}" for a in ["Alpha", "Bolt", "Crest", "Delta", "Echo"] for n in
                 ["Components", "Industrial", "Supply", "Trading", "Works"]]
    rng.shuffle(sup_names)
    suppliers = [
        (i + 1, sup_names[i], COUNTRIES[i % len(COUNTRIES)], rng.randint(5, 60)) for i in range(25)
    ]

    # --- sales reps --------------------------------------------------------------------
    rep_names = [f"{f} {l}" for f in _REP_FIRST for l in _REP_LAST]
    rng.shuffle(rep_names)
    regions = list(REGION_CITIES)
    sales_reps = [(i + 1, rep_names[i], regions[i % 4]) for i in range(20)]

    # --- customers ---------------------------------------------------------------------
    combos = [f"{a} {n} {s}" for a in _ADJ for n in _NOUN for s in _SUFFIX]
    rng.shuffle(combos)
    customers = []
    for i in range(200):
        region = rng.choice(regions)
        created = dt.date(2018, 1, 1) + dt.timedelta(days=rng.randint(0, 365 * 5))
        customers.append((
            i + 1, combos[i], rng.choices(SEGMENTS, [35, 30, 10, 25])[0], region,
            rng.choice(REGION_CITIES[region]), created.isoformat(),
            float(rng.choice([50_000, 100_000, 250_000, 500_000, 1_000_000])),
        ))

    # --- products + price history -------------------------------------------------------
    products, price_history = [], []
    pid, change_id = 0, 0
    for category, types in CATEGORIES.items():
        for _ in range(50):
            pid += 1
            ptype, spec = rng.choice(types), rng.choice(SPECS)
            cost = round(rng.lognormvariate(3.6, 0.9), 2)
            cost = min(max(cost, 1.5), 900.0)
            price = round(cost * rng.uniform(1.15, 1.6), 2)
            if rng.random() < 0.4:  # this product had price changes
                dates = sorted(rng.sample(range(span_days), rng.randint(1, 3)))
                for d in dates:
                    change_id += 1
                    new_price = round(price * rng.uniform(0.9, 1.15), 2)
                    price_history.append((change_id, pid, (START + dt.timedelta(days=d)).isoformat(),
                                          price, new_price))
                    price = new_price
            products.append((
                pid, f"{category[:3].upper()}-{pid:04d}", f"{ptype} {spec} Mk{pid}", category,
                rng.randint(1, 25), cost, price, rng.random() < 0.9,
            ))

    # --- orders + items ----------------------------------------------------------------
    dormant = set(rng.sample(range(1, 201), 20))  # customers who never ordered
    active = [c for c in customers if c[0] not in dormant]
    weights = [rng.lognormvariate(0, 1.0) for _ in active]
    never_sold = set(rng.sample(range(1, len(products) + 1), 30))
    sellable = [p for p in products if p[0] not in never_sold]
    reps_by_region = {r: [s for s in sales_reps if s[2] == r] for r in regions}

    orders, items = [], []
    item_id = 0
    for oid in range(1, 6001):
        cust = rng.choices(active, weights)[0]
        pool = reps_by_region[cust[3]] if rng.random() < 0.8 else sales_reps
        rep = rng.choice(pool)
        odate = START + dt.timedelta(days=rng.randint(0, span_days))
        status = rng.choices(STATUSES, STATUS_WEIGHTS)[0]
        ship = None
        if status in ("Delivered", "Shipped", "Returned"):
            ship = (odate + dt.timedelta(days=rng.randint(1, 14))).isoformat()
        orders.append((oid, cust[0], rep[0], odate.isoformat(), ship, status,
                       rng.choices(CHANNELS, [30, 25, 25, 20])[0]))
        for prod in rng.sample(sellable, rng.choices(range(1, 7), [25, 25, 20, 15, 10, 5])[0]):
            item_id += 1
            qty = min(max(1, int(rng.lognormvariate(2.5, 0.9))), 500)
            price = round(prod[6] * rng.uniform(0.92, 1.04), 2)
            disc = rng.choices([0.0, 0.05, 0.10, 0.15, 0.20], [55, 15, 15, 10, 5])[0]
            items.append((item_id, oid, prod[0], qty, price, disc))

    # --- inventory ---------------------------------------------------------------------
    inventory = []
    for prod in products:
        for wh in WAREHOUSES:
            inventory.append((prod[0], wh, min(int(rng.expovariate(1 / 120)), 600), rng.randint(20, 150)))

    return {
        "customers": (["customer_id", "customer_name", "segment", "region", "city", "created_date",
                       "credit_limit"], customers),
        "suppliers": (["supplier_id", "supplier_name", "country", "lead_time_days"], suppliers),
        "sales_reps": (["sales_rep_id", "rep_name", "region"], sales_reps),
        "products": (["product_id", "sku", "product_name", "category", "supplier_id", "unit_cost",
                      "list_price", "is_active"], products),
        "orders": (["order_id", "customer_id", "sales_rep_id", "order_date", "ship_date", "status",
                    "channel"], orders),
        "order_items": (["order_item_id", "order_id", "product_id", "quantity", "unit_price",
                         "discount_pct"], items),
        "inventory": (["product_id", "warehouse", "on_hand", "reorder_point"], inventory),
        "price_history": (["price_change_id", "product_id", "effective_date", "old_price",
                           "new_price"], price_history),
    }


def build_database(path: str | Path, seed: int = 42) -> dict[str, int]:
    """Create (or overwrite) the DuckDB warehouse at `path`. Returns row counts per table."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        path.unlink()
    tables = generate_tables(seed)
    con = duckdb.connect(str(path))
    try:
        with tempfile.TemporaryDirectory() as tmp:
            for name in TABLE_ORDER:
                header, rows = tables[name]
                con.execute(DDL[name])
                csv_path = Path(tmp) / f"{name}.csv"
                _write_csv(csv_path, header, rows)
                con.execute(f"COPY {name} FROM '{csv_path.as_posix()}' (HEADER, DELIMITER ',')")
        return {name: con.execute(f"SELECT COUNT(*) FROM {name}").fetchone()[0] for name in TABLE_ORDER}
    finally:
        con.close()
