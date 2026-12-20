"""Builds eval/questions.jsonl from readable definitions.

Conventions that keep scoring fair:
  * `ordered` is true only when the question itself asks for an ordering or a top-N.
    Otherwise results are compared as unordered sets of rows.
  * Questions never use relative dates ("last year"); the data is static, so every year is explicit.
  * Top-N questions are checked by `python -m t2s check-gold` for ties at the cut-off.

Run:  python eval/make_questions.py
"""
from __future__ import annotations

import json
from pathlib import Path

REV = "oi.quantity * oi.unit_price * (1 - oi.discount_pct)"
REC = "o.status IN ('Delivered', 'Shipped')"
ITEMS = "FROM order_items oi JOIN orders o ON o.order_id = oi.order_id"
CUST = "JOIN customers c ON c.customer_id = o.customer_id"
PROD = "JOIN products p ON p.product_id = oi.product_id"


def year(y: int, col: str = "o.order_date") -> str:
    return f"EXTRACT(year FROM {col}) = {y}"


# (difficulty, question, gold_sql, ordered)
Q: list[tuple[str, str, str, bool]] = [
    # ------------------------------------------------------------------ easy: one table
    ("easy", "How many customers do we have?", "SELECT COUNT(*) FROM customers", False),
    ("easy", "How many products are currently active?", "SELECT COUNT(*) FROM products WHERE is_active", False),
    ("easy", "List the names of suppliers based in Germany in alphabetical order.",
     "SELECT supplier_name FROM suppliers WHERE country = 'Germany' ORDER BY supplier_name", True),
    ("easy", "How many orders were cancelled?", "SELECT COUNT(*) FROM orders WHERE status = 'Cancelled'", False),
    ("easy", "What is the average supplier lead time in days?", "SELECT AVG(lead_time_days) FROM suppliers", False),
    ("easy", "How many orders were placed through the EDI channel?",
     "SELECT COUNT(*) FROM orders WHERE channel = 'EDI'", False),
    ("easy", "What is the highest credit limit of any customer?", "SELECT MAX(credit_limit) FROM customers", False),
    ("easy", "How many customers are in each region?",
     "SELECT region, COUNT(*) FROM customers GROUP BY region", False),
    ("easy", "How many products are in each category?",
     "SELECT category, COUNT(*) FROM products GROUP BY category", False),
    ("easy", "Which product has the highest list price? Return its name and list price.",
     "SELECT product_name, list_price FROM products ORDER BY list_price DESC LIMIT 1", True),
    ("easy", "How many sales reps work in the West region?",
     "SELECT COUNT(*) FROM sales_reps WHERE region = 'West'", False),
    ("easy", "How many order line items have a discount of more than 10%?",
     "SELECT COUNT(*) FROM order_items WHERE discount_pct > 0.10", False),
    ("easy", "How many distinct warehouses appear in the inventory table?",
     "SELECT COUNT(DISTINCT warehouse) FROM inventory", False),
    ("easy", "What are the earliest and latest order dates?",
     "SELECT MIN(order_date), MAX(order_date) FROM orders", False),
    ("easy", "How many orders were placed in 2025?",
     "SELECT COUNT(*) FROM orders WHERE EXTRACT(year FROM order_date) = 2025", False),
    ("easy", "List the distinct cities where our customers are located, in alphabetical order.",
     "SELECT DISTINCT city FROM customers ORDER BY city", True),
    ("easy", "How many price changes took effect in 2025?",
     "SELECT COUNT(*) FROM price_history WHERE EXTRACT(year FROM effective_date) = 2025", False),
    ("easy", "How many products have a list price above 200?",
     "SELECT COUNT(*) FROM products WHERE list_price > 200", False),

    # ------------------------------------------------------------------ medium: joins and aggregation
    ("medium", "What was the total net revenue in 2025?",
     f"SELECT SUM({REV}) {ITEMS} WHERE {REC} AND {year(2025)}", False),
    ("medium", "What was the net revenue in 2024 for each customer region?",
     f"SELECT c.region, SUM({REV}) {ITEMS} {CUST} WHERE {REC} AND {year(2024)} GROUP BY c.region", False),
    ("medium", "Who are the top 5 customers by net revenue across all years? "
               "Return customer name and net revenue, highest first.",
     f"SELECT c.customer_name, SUM({REV}) AS net_revenue {ITEMS} {CUST} WHERE {REC} "
     f"GROUP BY c.customer_id, c.customer_name ORDER BY net_revenue DESC LIMIT 5", True),
    ("medium", "Which product category generated the most net revenue? Return the category and its net revenue.",
     f"SELECT p.category, SUM({REV}) AS net_revenue {ITEMS} {PROD} WHERE {REC} "
     f"GROUP BY p.category ORDER BY net_revenue DESC LIMIT 1", True),
    ("medium", "Which sales rep handled the most orders? Return the rep name and the number of orders.",
     "SELECT r.rep_name, COUNT(*) AS order_count FROM orders o "
     "JOIN sales_reps r ON r.sales_rep_id = o.sales_rep_id "
     "GROUP BY r.sales_rep_id, r.rep_name ORDER BY order_count DESC LIMIT 1", True),
    ("medium", "What is the average number of days between order date and ship date for delivered orders?",
     "SELECT AVG(ship_date - order_date) FROM orders WHERE status = 'Delivered'", False),
    ("medium", "How many orders were returned in each sales channel?",
     "SELECT channel, COUNT(*) FROM orders WHERE status = 'Returned' GROUP BY channel", False),
    ("medium", "How many units were sold in each product category?",
     f"SELECT p.category, SUM(oi.quantity) {ITEMS} {PROD} WHERE {REC} GROUP BY p.category", False),
    ("medium", "Which suppliers supply more than 15 products? Return the supplier name and the product count.",
     "SELECT s.supplier_name, COUNT(*) AS product_count FROM products p "
     "JOIN suppliers s ON s.supplier_id = p.supplier_id "
     "GROUP BY s.supplier_id, s.supplier_name HAVING COUNT(*) > 15", False),
    ("medium", "List the customers who have never placed an order, in alphabetical order.",
     "SELECT c.customer_name FROM customers c LEFT JOIN orders o ON o.customer_id = c.customer_id "
     "WHERE o.order_id IS NULL ORDER BY c.customer_name", True),
    ("medium", "In each quarter of 2025, how many distinct customers placed an order? "
               "Return the quarter number and the customer count.",
     "SELECT EXTRACT(quarter FROM order_date) AS quarter, COUNT(DISTINCT customer_id) FROM orders "
     "WHERE EXTRACT(year FROM order_date) = 2025 GROUP BY 1", False),
    ("medium", "What is the average discount, as a percentage rounded to 2 decimals, for each customer "
               "segment across all order line items?",
     f"SELECT c.segment, ROUND(100 * AVG(oi.discount_pct), 2) {ITEMS} {CUST} GROUP BY c.segment", False),
    ("medium", "What was the average order value in 2024?",
     f"SELECT SUM({REV}) / COUNT(DISTINCT o.order_id) {ITEMS} WHERE {REC} AND {year(2024)}", False),
    ("medium", "How many products are below their reorder point in the Chennai warehouse?",
     "SELECT COUNT(*) FROM inventory WHERE warehouse = 'Chennai' AND on_hand < reorder_point", False),
    ("medium", "What is the total on-hand stock in each warehouse?",
     "SELECT warehouse, SUM(on_hand) FROM inventory GROUP BY warehouse", False),
    ("medium", "List the names of products that ever had a single price increase of more than 10%, "
               "in alphabetical order.",
     "SELECT DISTINCT p.product_name FROM price_history ph JOIN products p ON p.product_id = ph.product_id "
     "WHERE ph.new_price > ph.old_price * 1.10 ORDER BY p.product_name", True),
    ("medium", "How many orders have more than 3 line items?",
     "SELECT COUNT(*) FROM (SELECT order_id FROM order_items GROUP BY order_id HAVING COUNT(*) > 3)", False),
    ("medium", "What was the total gross margin in 2025?",
     f"SELECT SUM({REV} - oi.quantity * p.unit_cost) {ITEMS} {PROD} WHERE {REC} AND {year(2025)}", False),
    ("medium", "What was the net revenue for each sales channel in 2025?",
     f"SELECT o.channel, SUM({REV}) {ITEMS} WHERE {REC} AND {year(2025)} GROUP BY o.channel", False),
    ("medium", "Which supplier country has the most active products? Return the country and the product count.",
     "SELECT s.country, COUNT(*) AS product_count FROM products p "
     "JOIN suppliers s ON s.supplier_id = p.supplier_id WHERE p.is_active "
     "GROUP BY s.country ORDER BY product_count DESC LIMIT 1", True),
    ("medium", "What is the average credit limit for each customer segment?",
     "SELECT segment, AVG(credit_limit) FROM customers GROUP BY segment", False),
    ("medium", "For each warehouse, how many products are below their reorder point?",
     "SELECT warehouse, COUNT(*) FROM inventory WHERE on_hand < reorder_point GROUP BY warehouse", False),

    # ------------------------------------------------------------------ hard: CTEs, windows, multi-step logic
    ("hard", "What are the top 3 products by net revenue in each category? "
             "Return the category, product name and net revenue.",
     f"WITH rev AS (SELECT p.category, p.product_name, SUM({REV}) AS net_revenue {ITEMS} {PROD} "
     f"WHERE {REC} GROUP BY p.category, p.product_id, p.product_name), "
     "ranked AS (SELECT *, ROW_NUMBER() OVER (PARTITION BY category ORDER BY net_revenue DESC) AS rn FROM rev) "
     "SELECT category, product_name, net_revenue FROM ranked WHERE rn <= 3", False),
    ("hard", "Show the net revenue for each month of 2025. Return the month number (1-12) and the net revenue, "
             "ordered by month number.",
     f"SELECT EXTRACT(month FROM o.order_date) AS month, SUM({REV}) AS net_revenue {ITEMS} "
     f"WHERE {REC} AND {year(2025)} GROUP BY 1 ORDER BY 1", True),
    ("hard", "Which customers had higher net revenue in 2025 than in 2024? Only include customers with revenue "
             "in both years. Return the customer names in alphabetical order.",
     f"WITH r AS (SELECT o.customer_id, EXTRACT(year FROM o.order_date) AS yr, SUM({REV}) AS revenue {ITEMS} "
     f"WHERE {REC} AND EXTRACT(year FROM o.order_date) IN (2024, 2025) GROUP BY 1, 2) "
     "SELECT c.customer_name FROM r r25 "
     "JOIN r r24 ON r24.customer_id = r25.customer_id AND r24.yr = 2024 AND r25.yr = 2025 "
     "JOIN customers c ON c.customer_id = r25.customer_id "
     "WHERE r25.revenue > r24.revenue ORDER BY c.customer_name", True),
    ("hard", "What share of the 2025 net revenue came from each customer segment? "
             "Give the share as a percentage rounded to 2 decimals.",
     f"SELECT c.segment, ROUND(100.0 * SUM({REV}) / SUM(SUM({REV})) OVER (), 2) AS share_pct "
     f"{ITEMS} {CUST} WHERE {REC} AND {year(2025)} GROUP BY c.segment", False),
    ("hard", "For each customer segment, which customer had the highest net revenue in 2025? "
             "Return the segment, customer name and net revenue.",
     f"WITH rev AS (SELECT c.segment, c.customer_name, SUM({REV}) AS net_revenue {ITEMS} {CUST} "
     f"WHERE {REC} AND {year(2025)} GROUP BY c.segment, c.customer_id, c.customer_name), "
     "ranked AS (SELECT *, ROW_NUMBER() OVER (PARTITION BY segment ORDER BY net_revenue DESC) AS rn FROM rev) "
     "SELECT segment, customer_name, net_revenue FROM ranked WHERE rn = 1", False),
    ("hard", "How many products have total on-hand stock (summed across warehouses) below their total reorder "
             "point (summed across warehouses) and have appeared in at least one delivered or shipped order?",
     "SELECT COUNT(*) FROM (SELECT product_id FROM inventory GROUP BY product_id "
     "HAVING SUM(on_hand) < SUM(reorder_point)) i WHERE EXISTS ("
     "SELECT 1 FROM order_items oi JOIN orders o ON o.order_id = oi.order_id "
     f"WHERE oi.product_id = i.product_id AND {REC})", False),
    ("hard", "Show the cumulative net revenue by month for 2024. Return the month number and the cumulative "
             "net revenue, ordered by month number.",
     f"WITH m AS (SELECT EXTRACT(month FROM o.order_date) AS month, SUM({REV}) AS rev {ITEMS} "
     f"WHERE {REC} AND {year(2024)} GROUP BY 1) "
     "SELECT month, SUM(rev) OVER (ORDER BY month) AS cumulative_net_revenue FROM m ORDER BY month", True),
    ("hard", "What is the average number of days from order to shipment for delivered orders in each customer "
             "region? Order the result from fastest to slowest.",
     "SELECT c.region, AVG(o.ship_date - o.order_date) AS avg_days FROM orders o "
     "JOIN customers c ON c.customer_id = o.customer_id WHERE o.status = 'Delivered' "
     "GROUP BY c.region ORDER BY avg_days ASC", True),
    ("hard", "Which 5 suppliers generated the most net revenue? Return the supplier name and net revenue, "
             "highest first.",
     f"SELECT s.supplier_name, SUM({REV}) AS net_revenue {ITEMS} {PROD} "
     "JOIN suppliers s ON s.supplier_id = p.supplier_id "
     f"WHERE {REC} GROUP BY s.supplier_id, s.supplier_name ORDER BY net_revenue DESC LIMIT 5", True),
    ("hard", "For each customer segment, what percentage of its orders were returned? Round to 2 decimals.",
     "SELECT c.segment, ROUND(100.0 * SUM(CASE WHEN o.status = 'Returned' THEN 1 ELSE 0 END) / COUNT(*), 2) "
     "FROM orders o JOIN customers c ON c.customer_id = o.customer_id GROUP BY c.segment", False),
    ("hard", "How many customers have total net revenue above the average total net revenue per customer?",
     f"WITH cr AS (SELECT o.customer_id, SUM({REV}) AS rev {ITEMS} WHERE {REC} GROUP BY o.customer_id) "
     "SELECT COUNT(*) FROM cr WHERE rev > (SELECT AVG(rev) FROM cr)", False),
    ("hard", "For each product category, what is the average percentage price change across all recorded "
             "price changes, rounded to 2 decimals?",
     "SELECT p.category, ROUND(AVG((ph.new_price - ph.old_price) / ph.old_price * 100), 2) "
     "FROM price_history ph JOIN products p ON p.product_id = ph.product_id GROUP BY p.category", False),
    ("hard", "How many products have never appeared in any order line item?",
     "SELECT COUNT(*) FROM products p WHERE NOT EXISTS "
     "(SELECT 1 FROM order_items oi WHERE oi.product_id = p.product_id)", False),
    ("hard", "Which sales rep generated the highest gross margin in 2025? Return the rep name and the gross margin.",
     f"SELECT r.rep_name, SUM({REV} - oi.quantity * p.unit_cost) AS gross_margin {ITEMS} {PROD} "
     "JOIN sales_reps r ON r.sales_rep_id = o.sales_rep_id "
     f"WHERE {REC} AND {year(2025)} GROUP BY r.sales_rep_id, r.rep_name ORDER BY gross_margin DESC LIMIT 1", True),
    ("hard", "Which month of 2025 had the most orders? Return the month number and the order count.",
     "SELECT EXTRACT(month FROM order_date) AS month, COUNT(*) AS order_count FROM orders "
     "WHERE EXTRACT(year FROM order_date) = 2025 GROUP BY 1 ORDER BY order_count DESC LIMIT 1", True),
    ("hard", "Who are the top 3 customers in the South region by net revenue in 2025? "
             "Return the customer name and net revenue, highest first.",
     f"SELECT c.customer_name, SUM({REV}) AS net_revenue {ITEMS} {CUST} "
     f"WHERE {REC} AND {year(2025)} AND c.region = 'South' "
     "GROUP BY c.customer_id, c.customer_name ORDER BY net_revenue DESC LIMIT 3", True),
    ("hard", "What percentage of order line items had any discount? Round to 2 decimals.",
     "SELECT ROUND(100.0 * SUM(CASE WHEN discount_pct > 0 THEN 1 ELSE 0 END) / COUNT(*), 2) FROM order_items",
     False),
    ("hard", "How many customers placed orders in both 2024 and 2025?",
     "SELECT COUNT(*) FROM (SELECT customer_id FROM orders WHERE EXTRACT(year FROM order_date) IN (2024, 2025) "
     "GROUP BY customer_id HAVING COUNT(DISTINCT EXTRACT(year FROM order_date)) = 2)", False),
    ("hard", "How many products had lower net revenue in 2025 than in 2024, considering only products with "
             "revenue in both years?",
     f"WITH r AS (SELECT oi.product_id, EXTRACT(year FROM o.order_date) AS yr, SUM({REV}) AS rev {ITEMS} "
     f"WHERE {REC} AND EXTRACT(year FROM o.order_date) IN (2024, 2025) GROUP BY 1, 2) "
     "SELECT COUNT(*) FROM r r24 JOIN r r25 ON r25.product_id = r24.product_id AND r24.yr = 2024 AND r25.yr = 2025 "
     "WHERE r25.rev < r24.rev", False),
    ("hard", "Which customer segment had the highest average order value in 2025? "
             "Return the segment and the average order value.",
     f"SELECT c.segment, SUM({REV}) / COUNT(DISTINCT o.order_id) AS avg_order_value {ITEMS} {CUST} "
     f"WHERE {REC} AND {year(2025)} GROUP BY c.segment ORDER BY avg_order_value DESC LIMIT 1", True),
]


def main() -> None:
    out = Path(__file__).with_name("questions.jsonl")
    with out.open("w") as f:
        for i, (difficulty, question, sql, ordered) in enumerate(Q, start=1):
            f.write(json.dumps({
                "id": f"q{i:02d}", "difficulty": difficulty, "question": question,
                "gold_sql": sql, "ordered": ordered,
            }) + "\n")
    print(f"wrote {len(Q)} questions to {out}")


if __name__ == "__main__":
    main()
