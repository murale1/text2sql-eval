"""Extracting, validating and safely executing model-written SQL."""
from __future__ import annotations

import re
import threading

import duckdb


class GuardError(ValueError):
    """The SQL was rejected before execution (not a single read-only SELECT)."""


class QueryError(RuntimeError):
    """The database rejected the SQL, or it ran too long / returned too much."""


_FENCE = re.compile(r"```(?:sql)?\s*(.*?)```", re.S | re.I)
_STRING_LITERAL = re.compile(r"'(?:[^']|'')*'")
_LINE_COMMENT = re.compile(r"--[^\n]*")
_BLOCK_COMMENT = re.compile(r"/\*.*?\*/", re.S)
_FORBIDDEN = re.compile(
    r"\b(insert|update|delete|drop|alter|create|attach|detach|copy|pragma|install|load|"
    r"export|truncate|vacuum|checkpoint|call)\b",
    re.I,
)
_STARTS_OK = re.compile(r"^\s*(\(\s*)*(select|with|from)\b", re.I)


def extract_sql(text: str) -> str | None:
    """Pull the SQL out of a model reply: the first fenced block, else the whole reply if it is a query."""
    if not text:
        return None
    m = _FENCE.search(text)
    sql = (m.group(1) if m else text).strip().rstrip(";").strip()
    if not sql:
        return None
    if not m and not _STARTS_OK.match(sql):
        return None
    return sql


def validate_sql(sql: str) -> None:
    """Defence in depth: the connection is also opened read-only, so this is a second layer."""
    body = _STRING_LITERAL.sub("''", sql)
    body = _BLOCK_COMMENT.sub(" ", _LINE_COMMENT.sub(" ", body)).strip().rstrip(";").strip()
    if not body:
        raise GuardError("empty query")
    if ";" in body:
        raise GuardError("multiple statements are not allowed")
    if not _STARTS_OK.match(body):
        raise GuardError("only SELECT queries are allowed")
    m = _FORBIDDEN.search(body)
    if m:
        raise GuardError(f"forbidden keyword: {m.group(1).upper()}")


def connect_readonly(db_path: str) -> duckdb.DuckDBPyConnection:
    return duckdb.connect(str(db_path), read_only=True)


def run_query(con, sql: str, timeout_s: float = 15.0, max_rows: int = 5000):
    """Validate and execute `sql`. Returns (column_names, rows). Raises GuardError or QueryError."""
    validate_sql(sql)
    cur = con.cursor()
    timer = threading.Timer(timeout_s, cur.interrupt)
    timer.start()
    try:
        cur.execute(sql)
        columns = [d[0] for d in cur.description]
        rows = cur.fetchmany(max_rows + 1)
    except Exception as exc:  # duckdb raises several Error subclasses, plus InterruptException
        raise QueryError(" ".join(str(exc).split())[:400]) from exc
    finally:
        timer.cancel()
        cur.close()
    if len(rows) > max_rows:
        raise QueryError(f"result has more than {max_rows} rows")
    return columns, rows


def format_table(columns: list[str], rows: list[tuple], max_rows: int = 20) -> str:
    shown = rows[:max_rows]
    cells = [[str(c) for c in columns]] + [["NULL" if v is None else str(v) for v in r] for r in shown]
    widths = [max(len(row[i]) for row in cells) for i in range(len(columns))]
    fmt = lambda row: " | ".join(v.ljust(w) for v, w in zip(row, widths))
    lines = [fmt(cells[0]), "-+-".join("-" * w for w in widths)] + [fmt(r) for r in cells[1:]]
    if len(rows) > max_rows:
        lines.append(f"... {len(rows) - max_rows} more rows")
    return "\n".join(lines)
