"""Prompt variants. Each variant adds one technique on top of the previous one,
so the evaluation can attribute accuracy gains to specific changes (an ablation).
"""
from __future__ import annotations

from dataclasses import dataclass

from .schema import context_text, ddl_text


@dataclass(frozen=True)
class Variant:
    name: str
    use_context: bool      # column notes, allowed values, date ranges, business definitions
    use_fewshot: bool      # worked examples (never taken from the evaluation set)
    max_retries: int       # execution-error feedback loops
    description: str


VARIANTS: dict[str, Variant] = {v.name: v for v in [
    Variant("baseline", False, False, 0, "Table definitions only"),
    Variant("context", True, False, 0, "+ column notes, allowed values, business definitions"),
    Variant("fewshot", True, True, 0, "+ 5 worked examples"),
    Variant("selfcorrect", True, True, 2, "+ feed database errors back to the model (max 2 retries)"),
]}

SYSTEM_RULES = """You are a careful analytics engineer. Translate the user's question into ONE DuckDB SQL query.

Rules:
- Reply with the SQL only, inside a single ```sql fenced block. No explanation.
- The query must be a single read-only SELECT (CTEs are fine). Never modify data.
- Use only tables and columns that appear in the schema below.
- Return only the columns the question asks for, in the order the question mentions them.
- Do not round numbers unless the question asks you to.
- Do not add ORDER BY or LIMIT unless the question asks for an ordering or a top-N.
- Dates are DATE values; use EXTRACT(year FROM ...) and similar DuckDB functions."""

# Worked examples. These must never duplicate a question in eval/questions.jsonl
# (a test enforces that), otherwise the evaluation would leak the answers.
FEWSHOT: list[tuple[str, str]] = [
    (
        "What was the net revenue of the Electrical category in 2024?",
        "SELECT SUM(oi.quantity * oi.unit_price * (1 - oi.discount_pct)) AS net_revenue\n"
        "FROM order_items oi\n"
        "JOIN orders o ON o.order_id = oi.order_id\n"
        "JOIN products p ON p.product_id = oi.product_id\n"
        "WHERE o.status IN ('Delivered', 'Shipped')\n"
        "  AND p.category = 'Electrical'\n"
        "  AND EXTRACT(year FROM o.order_date) = 2024",
    ),
    (
        "List the five products with the most total on-hand stock across all warehouses, highest first. "
        "Return product name and total stock.",
        "SELECT p.product_name, SUM(i.on_hand) AS total_stock\n"
        "FROM inventory i\n"
        "JOIN products p ON p.product_id = i.product_id\n"
        "GROUP BY p.product_id, p.product_name\n"
        "ORDER BY total_stock DESC\n"
        "LIMIT 5",
    ),
    (
        "How many delivered orders in 2025 were shipped more than 7 days after the order date?",
        "SELECT COUNT(*)\n"
        "FROM orders\n"
        "WHERE status = 'Delivered'\n"
        "  AND EXTRACT(year FROM order_date) = 2025\n"
        "  AND ship_date - order_date > 7",
    ),
    (
        "What was the gross margin for each sales channel in 2024?",
        "SELECT o.channel,\n"
        "       SUM(oi.quantity * oi.unit_price * (1 - oi.discount_pct) - oi.quantity * p.unit_cost) AS gross_margin\n"
        "FROM order_items oi\n"
        "JOIN orders o ON o.order_id = oi.order_id\n"
        "JOIN products p ON p.product_id = oi.product_id\n"
        "WHERE o.status IN ('Delivered', 'Shipped')\n"
        "  AND EXTRACT(year FROM o.order_date) = 2024\n"
        "GROUP BY o.channel",
    ),
    (
        "For each sales rep region, which rep handled the most orders? "
        "Return the region, the rep name and the order count.",
        "WITH counts AS (\n"
        "  SELECT r.region, r.rep_name, COUNT(*) AS order_count\n"
        "  FROM orders o\n"
        "  JOIN sales_reps r ON r.sales_rep_id = o.sales_rep_id\n"
        "  GROUP BY r.sales_rep_id, r.region, r.rep_name\n"
        "), ranked AS (\n"
        "  SELECT *, ROW_NUMBER() OVER (PARTITION BY region ORDER BY order_count DESC) AS rn FROM counts\n"
        ")\n"
        "SELECT region, rep_name, order_count FROM ranked WHERE rn = 1",
    ),
]


@dataclass
class PromptContext:
    """Schema text computed once per database and reused for every question."""
    ddl: str
    context: str

    @classmethod
    def from_connection(cls, con) -> "PromptContext":
        return cls(ddl=ddl_text(), context=context_text(con))


def build_system(variant: Variant, pctx: PromptContext) -> str:
    parts = [SYSTEM_RULES, "## Schema (DuckDB)\n" + pctx.ddl]
    if variant.use_context:
        parts.append(pctx.context)
    if variant.use_fewshot:
        shots = "\n\n".join(f"Question: {q}\n```sql\n{sql}\n```" for q, sql in FEWSHOT)
        parts.append("## Worked examples\n" + shots)
    return "\n\n".join(parts)


def user_message(question: str) -> str:
    return f"Question: {question}"


def correction_message(error: str) -> str:
    return (
        f"That query failed with this error:\n{error}\n\n"
        "Return a corrected query in a single ```sql fenced block, following the same rules."
    )
