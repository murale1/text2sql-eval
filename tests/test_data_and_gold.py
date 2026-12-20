from t2s.data import build_database
from t2s.evaluate import check_gold
from t2s.prompts import FEWSHOT
from t2s.sqlutil import run_query


def test_database_is_deterministic(tmp_path, con):
    other = tmp_path / "again.duckdb"
    build_database(other, seed=42)
    import duckdb

    c2 = duckdb.connect(str(other), read_only=True)
    q = "SELECT SUM(quantity * unit_price) FROM order_items"
    assert c2.execute(q).fetchone() == con.execute(q).fetchone()
    c2.close()


def test_expected_row_counts(con):
    assert con.execute("SELECT COUNT(*) FROM orders").fetchone()[0] == 6000
    assert con.execute("SELECT COUNT(*) FROM customers").fetchone()[0] == 200


def test_data_has_the_quirks_the_questions_rely_on(con):
    never_ordered = con.execute(
        "SELECT COUNT(*) FROM customers c WHERE NOT EXISTS (SELECT 1 FROM orders o WHERE o.customer_id=c.customer_id)"
    ).fetchone()[0]
    never_sold = con.execute(
        "SELECT COUNT(*) FROM products p WHERE NOT EXISTS (SELECT 1 FROM order_items i WHERE i.product_id=p.product_id)"
    ).fetchone()[0]
    assert never_ordered > 0 and never_sold > 0


def test_gold_set_is_healthy(con, questions):
    assert len(questions) >= 60
    assert check_gold(con, questions) == []


def test_few_shot_examples_run_and_do_not_leak_eval_questions(con, questions):
    eval_texts = {q.question for q in questions}
    eval_sql = {q.gold_sql for q in questions}
    for question, sql in FEWSHOT:
        assert question not in eval_texts
        assert sql not in eval_sql
        _, rows = run_query(con, sql)
        assert rows
