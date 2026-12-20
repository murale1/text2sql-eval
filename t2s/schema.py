"""Single source of truth for the warehouse schema, column notes and business rules.

The same DDL is used to create the DuckDB tables and to build the schema section
of the prompts, so the model always sees exactly what the database contains.
"""
from __future__ import annotations

TABLE_ORDER = [
    "customers",
    "suppliers",
    "sales_reps",
    "products",
    "orders",
    "order_items",
    "inventory",
    "price_history",
]

DDL: dict[str, str] = {
    "customers": """CREATE TABLE customers (
    customer_id   INTEGER PRIMARY KEY,
    customer_name VARCHAR NOT NULL,
    segment       VARCHAR NOT NULL,
    region        VARCHAR NOT NULL,
    city          VARCHAR NOT NULL,
    created_date  DATE NOT NULL,
    credit_limit  DOUBLE NOT NULL
);""",
    "suppliers": """CREATE TABLE suppliers (
    supplier_id    INTEGER PRIMARY KEY,
    supplier_name  VARCHAR NOT NULL,
    country        VARCHAR NOT NULL,
    lead_time_days INTEGER NOT NULL
);""",
    "sales_reps": """CREATE TABLE sales_reps (
    sales_rep_id INTEGER PRIMARY KEY,
    rep_name     VARCHAR NOT NULL,
    region       VARCHAR NOT NULL
);""",
    "products": """CREATE TABLE products (
    product_id   INTEGER PRIMARY KEY,
    sku          VARCHAR NOT NULL,
    product_name VARCHAR NOT NULL,
    category     VARCHAR NOT NULL,
    supplier_id  INTEGER NOT NULL REFERENCES suppliers(supplier_id),
    unit_cost    DOUBLE NOT NULL,
    list_price   DOUBLE NOT NULL,
    is_active    BOOLEAN NOT NULL
);""",
    "orders": """CREATE TABLE orders (
    order_id     INTEGER PRIMARY KEY,
    customer_id  INTEGER NOT NULL REFERENCES customers(customer_id),
    sales_rep_id INTEGER NOT NULL REFERENCES sales_reps(sales_rep_id),
    order_date   DATE NOT NULL,
    ship_date    DATE,
    status       VARCHAR NOT NULL,
    channel      VARCHAR NOT NULL
);""",
    "order_items": """CREATE TABLE order_items (
    order_item_id INTEGER PRIMARY KEY,
    order_id      INTEGER NOT NULL REFERENCES orders(order_id),
    product_id    INTEGER NOT NULL REFERENCES products(product_id),
    quantity      INTEGER NOT NULL,
    unit_price    DOUBLE NOT NULL,
    discount_pct  DOUBLE NOT NULL
);""",
    "inventory": """CREATE TABLE inventory (
    product_id    INTEGER NOT NULL REFERENCES products(product_id),
    warehouse     VARCHAR NOT NULL,
    on_hand       INTEGER NOT NULL,
    reorder_point INTEGER NOT NULL,
    PRIMARY KEY (product_id, warehouse)
);""",
    "price_history": """CREATE TABLE price_history (
    price_change_id INTEGER PRIMARY KEY,
    product_id      INTEGER NOT NULL REFERENCES products(product_id),
    effective_date  DATE NOT NULL,
    old_price       DOUBLE NOT NULL,
    new_price       DOUBLE NOT NULL
);""",
}

# (table.column, plain-English note)
COLUMN_NOTES: list[tuple[str, str]] = [
    ("customers.region", "sales region the customer belongs to"),
    ("customers.credit_limit", "approved credit limit in currency units"),
    ("products.unit_cost", "what we pay the supplier per unit"),
    ("products.list_price", "current catalogue selling price per unit"),
    ("products.is_active", "FALSE once a product is discontinued"),
    ("orders.status", "order lifecycle state"),
    ("orders.ship_date", "NULL until the order ships (always NULL for Processing and Cancelled orders)"),
    ("orders.channel", "how the order was placed"),
    ("order_items.unit_price", "negotiated price per unit actually charged (may differ from products.list_price)"),
    ("order_items.discount_pct", "line discount as a fraction: 0.10 means 10%"),
    ("inventory.on_hand", "units in stock in that warehouse"),
    ("inventory.reorder_point", "stock level at which that warehouse should reorder"),
    ("price_history.old_price", "list price before the change"),
    ("price_history.new_price", "list price after the change"),
    ("sales_reps.region", "region the rep is based in"),
]

# Business definitions the analysts agree on. A model that does not know these
# will produce plausible-looking but wrong numbers - which is exactly what the
# evaluation measures.
BUSINESS_RULES: list[str] = [
    "Recognised orders are orders whose status is 'Delivered' or 'Shipped'. Net revenue, units sold and "
    "gross margin only count recognised orders.",
    "Net revenue = SUM(order_items.quantity * order_items.unit_price * (1 - order_items.discount_pct)).",
    "Gross margin = net revenue - SUM(order_items.quantity * products.unit_cost).",
    "Order value = the net revenue of a single order. Average order value = net revenue / number of "
    "recognised orders.",
    "'Orders' with no qualifier means orders of any status.",
    "Customer region means customers.region (not the sales rep's region) unless the question says otherwise.",
    "Days to ship = orders.ship_date - orders.order_date (in days).",
    "'Below reorder point' means inventory.on_hand < inventory.reorder_point.",
    "Price change % = (new_price - old_price) / old_price * 100.",
]


def ddl_text() -> str:
    return "\n\n".join(DDL[t] for t in TABLE_ORDER)


def categorical_values(con, max_distinct: int = 12) -> dict[str, list[str]]:
    """Low-cardinality text columns and their allowed values, read from the live database."""
    cols = con.execute(
        "SELECT table_name, column_name FROM information_schema.columns "
        "WHERE table_schema = 'main' AND data_type = 'VARCHAR' "
        "ORDER BY table_name, ordinal_position"
    ).fetchall()
    out: dict[str, list[str]] = {}
    for table, column in cols:
        vals = [
            r[0]
            for r in con.execute(
                f'SELECT DISTINCT "{column}" FROM "{table}" '
                f'WHERE "{column}" IS NOT NULL ORDER BY 1 LIMIT {max_distinct + 1}'
            ).fetchall()
        ]
        if 0 < len(vals) <= max_distinct:
            out[f"{table}.{column}"] = vals
    return out


def date_ranges(con) -> dict[str, tuple[str, str]]:
    out = {}
    for col in ("orders.order_date", "customers.created_date", "price_history.effective_date"):
        table, column = col.split(".")
        lo, hi = con.execute(f"SELECT MIN({column}), MAX({column}) FROM {table}").fetchone()
        out[col] = (str(lo), str(hi))
    return out


def context_text(con) -> str:
    """Everything beyond the raw DDL: notes, allowed values, date ranges, business rules."""
    lines = ["## Column notes"]
    lines += [f"- {col}: {note}" for col, note in COLUMN_NOTES]
    lines += ["", "## Allowed values (low-cardinality text columns)"]
    for col, vals in categorical_values(con).items():
        lines.append(f"- {col}: " + " | ".join(vals))
    lines += ["", "## Date ranges"]
    for col, (lo, hi) in date_ranges(con).items():
        lines.append(f"- {col}: {lo} to {hi}")
    lines += ["", "## Business definitions"]
    lines += [f"- {rule}" for rule in BUSINESS_RULES]
    return "\n".join(lines)
