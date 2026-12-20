import pytest

from t2s.sqlutil import GuardError, QueryError, extract_sql, run_query, validate_sql


def test_extract_sql_from_fence():
    assert extract_sql("Sure!\n```sql\nSELECT 1;\n```\nDone") == "SELECT 1"


def test_extract_sql_plain_query_and_prose():
    assert extract_sql("SELECT 1") == "SELECT 1"
    assert extract_sql("I cannot answer that.") is None
    assert extract_sql("") is None


@pytest.mark.parametrize("sql", [
    "SELECT * FROM customers",
    "WITH a AS (SELECT 1 AS x) SELECT x FROM a",
    "select 'drop table x' as note",              # forbidden word inside a string literal is fine
    "SELECT created_date FROM customers",          # 'create' inside an identifier is fine
    "SELECT 1 -- delete everything",               # keyword inside a comment is fine
])
def test_validate_accepts_read_only_queries(sql):
    validate_sql(sql)


@pytest.mark.parametrize("sql", [
    "DROP TABLE customers",
    "DELETE FROM orders",
    "SELECT 1; DROP TABLE customers",
    "CREATE TABLE t AS SELECT 1",
    "COPY customers TO 'x.csv'",
    "ATTACH 'other.db'",
    "",
])
def test_validate_rejects_writes(sql):
    with pytest.raises(GuardError):
        validate_sql(sql)


def test_run_query_returns_columns_and_rows(con):
    cols, rows = run_query(con, "SELECT COUNT(*) AS n FROM customers")
    assert cols == ["n"] and rows == [(200,)]


def test_run_query_wraps_database_errors(con):
    with pytest.raises(QueryError):
        run_query(con, "SELECT nope FROM customers")


def test_connection_is_read_only_even_if_guard_were_bypassed(con):
    with pytest.raises(Exception):
        con.execute("DELETE FROM customers")


def test_row_limit(con):
    with pytest.raises(QueryError):
        run_query(con, "SELECT * FROM order_items", max_rows=10)
