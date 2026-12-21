"""Execution-accuracy evaluation.

A generated query is correct when it returns the same rows as the gold query:
  * numbers are compared after rounding to 2 decimals, dates as ISO strings;
  * column names/aliases are ignored (columns are compared by position);
  * row order only matters when the question asks for an ordering (`ordered`).
"""
from __future__ import annotations

import json
import re
import sys
import time
from collections import Counter
from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal
from pathlib import Path

from .generate import generate
from .llm import LLM
from .prompts import VARIANTS, PromptContext
from .sqlutil import GuardError, QueryError, run_query

DIFFICULTIES = ["easy", "medium", "hard"]


@dataclass
class Question:
    id: str
    difficulty: str
    question: str
    gold_sql: str
    ordered: bool


def load_questions(path: str | Path) -> list[Question]:
    out = []
    with Path(path).open() as f:
        for line in f:
            if line.strip():
                out.append(Question(**json.loads(line)))
    return out


# --------------------------------------------------------------------------- comparison
def normalize_value(v):
    if v is None:
        return None
    if isinstance(v, bool):
        return v
    if isinstance(v, (int, float, Decimal)):
        return round(float(v), 2)
    if isinstance(v, (date, datetime)):
        return v.isoformat()
    return str(v).strip()


def normalize_rows(rows) -> list[tuple]:
    return [tuple(normalize_value(v) for v in row) for row in rows]


def results_match(gold_rows, pred_rows, ordered: bool) -> bool:
    g, p = normalize_rows(gold_rows), normalize_rows(pred_rows)
    if ordered:
        return g == p
    return Counter(g) == Counter(p)


# --------------------------------------------------------------------------- scoring one question
def judge(con, q: Question, sql: str | None, gold_rows) -> tuple[str, str | None]:
    """Return (status, error). Status is one of: correct, wrong_result, execution_error,
    guard_rejected, no_sql."""
    if sql is None:
        return "no_sql", "model reply contained no SQL"
    try:
        _, pred_rows = run_query(con, sql)
    except GuardError as exc:
        return "guard_rejected", str(exc)
    except QueryError as exc:
        return "execution_error", str(exc)
    if results_match(gold_rows, pred_rows, q.ordered):
        return "correct", None
    return "wrong_result", None


class EvalAborted(RuntimeError):
    """The run stopped early (usually an API limit). `records` holds everything scored so far."""

    def __init__(self, message: str, records: list[dict]):
        super().__init__(message)
        self.records = records


def load_records(path: str | Path) -> list[dict]:
    path = Path(path)
    if not path.exists():
        return []
    with path.open() as f:
        return [json.loads(line) for line in f if line.strip()]


def _redact(exc: Exception) -> str:
    """Short API error text without the account's organization id: result files get published."""
    return re.sub(r"\borg[_-][A-Za-z0-9]+", "org_REDACTED", str(exc))[:300]


def run_eval(llm: LLM, con, questions: list[Question], variant_names: list[str],
             pctx: PromptContext, sleep_s: float = 0.0, log=sys.stderr,
             done: set[tuple[str, str]] | None = None, on_record=None) -> list[dict]:
    """Score every (variant, question) pair not already in `done`.

    `on_record(rec)` is called as soon as each result exists, so a caller can save progress.
    Raises EvalAborted (carrying the partial records) after 5 consecutive API failures.
    """
    done = done or set()
    gold_cache = {q.id: run_query(con, q.gold_sql)[1] for q in questions}
    records: list[dict] = []
    consecutive_api_failures = 0

    for vname in variant_names:
        variant = VARIANTS[vname]
        for i, q in enumerate(questions, start=1):
            if (vname, q.id) in done:
                continue
            rec = {"id": q.id, "difficulty": q.difficulty, "variant": vname, "question": q.question,
                   "gold_sql": q.gold_sql}
            try:
                gen = generate(llm, con, q.question, variant, pctx)
                consecutive_api_failures = 0
            except Exception as exc:  # API errors: record and keep going, but stop on a dead key
                consecutive_api_failures += 1
                rec.update(predicted_sql=None, status="generation_error", error=_redact(exc), truncated=False,
                           attempts=0, latency_s=0.0, input_tokens=0, output_tokens=0, correct=False)
                records.append(rec)
                if on_record:
                    on_record(rec)
                if consecutive_api_failures >= 5:
                    raise EvalAborted(
                        f"5 consecutive API failures - check your key, model or rate limit. "
                        f"Last error: {_redact(exc)}", records) from exc
                continue
            status, error = judge(con, q, gen.sql, gold_cache[q.id])
            if status == "no_sql" and gen.truncated:
                status, error = "truncated", "reply hit the output-token cap (raise T2S_MAX_TOKENS)"
            rec.update(predicted_sql=gen.sql, status=status, error=error or gen.last_error,
                       truncated=gen.truncated,
                       attempts=gen.attempts, latency_s=round(gen.latency_s, 3),
                       input_tokens=gen.input_tokens, output_tokens=gen.output_tokens,
                       correct=status == "correct")
            records.append(rec)
            if on_record:
                on_record(rec)
            if log:
                print(f"[{vname}] {i}/{len(questions)} {q.id} {q.difficulty:<6} {status}", file=log)
            if sleep_s:
                time.sleep(sleep_s)
    return records


# --------------------------------------------------------------------------- reporting
def summarize(records: list[dict]) -> dict[str, dict]:
    """Per-variant scores. Accuracy counts only questions the model actually answered:
    a `generation_error` (rate limit, network, bad key) says nothing about the model, so it is
    reported separately as `api_errors` instead of as a wrong answer."""
    out: dict[str, dict] = {}
    for vname in dict.fromkeys(r["variant"] for r in records):
        all_rs = [r for r in records if r["variant"] == vname]
        rs = [r for r in all_rs if r["status"] != "generation_error"]
        n = len(rs)
        by_diff = {}
        for d in DIFFICULTIES:
            ds = [r for r in rs if r["difficulty"] == d]
            if ds:
                by_diff[d] = (sum(r["correct"] for r in ds), len(ds))
        out[vname] = {
            "n": n,
            "api_errors": len(all_rs) - n,
            "correct": sum(r["correct"] for r in rs),
            "accuracy": sum(r["correct"] for r in rs) / n if n else 0.0,
            "by_difficulty": by_diff,
            "avg_attempts": sum(r["attempts"] for r in rs) / n if n else 0.0,
            "avg_latency_s": sum(r["latency_s"] for r in rs) / n if n else 0.0,
            "input_tokens": sum(r["input_tokens"] for r in rs),
            "output_tokens": sum(r["output_tokens"] for r in rs),
            "failures": dict(Counter(r["status"] for r in rs if not r["correct"])),
        }
    return out


def _pct(c: int, n: int) -> str:
    return f"{100 * c / n:.1f}% ({c}/{n})" if n else "-"


def format_summary(summary: dict[str, dict], meta: dict | None = None) -> str:
    lines = []
    meta = meta or {}
    total = meta.get("n_questions")
    if meta:
        lines += [f"**Model:** {meta.get('model', '?')}  |  **Questions:** {total or '?'}  |  "
                  f"**Run:** {meta.get('timestamp', '')}", ""]
    header = ["Variant", "Answered", "Execution accuracy", "Easy", "Medium", "Hard", "Avg attempts",
              "Avg latency (s)", "Input tokens", "Output tokens"]
    lines.append("| " + " | ".join(header) + " |")
    lines.append("|" + "|".join("---" for _ in header) + "|")
    partial = False
    for vname in list(summary) + [v for v in meta.get("variants", []) if v not in summary]:
        s = summary.get(vname)
        if s is None:  # variant not reached yet in a stopped run
            partial = True
            lines.append("| " + " | ".join([vname, f"0/{total}" if total else "0"] + ["-"] * 8) + " |")
            continue
        if total and s["n"] < total:
            partial = True
        row = [vname, f"{s['n']}/{total}" if total else str(s["n"]), _pct(s["correct"], s["n"])]
        for d in DIFFICULTIES:
            c, n = s["by_difficulty"].get(d, (0, 0))
            row.append(_pct(c, n))
        row += [f"{s['avg_attempts']:.2f}", f"{s['avg_latency_s']:.2f}", f"{s['input_tokens']:,}",
                f"{s['output_tokens']:,}"]
        lines.append("| " + " | ".join(row) + " |")
    if partial:
        lines += ["", "**Partial run:** accuracy is over answered questions only, and later questions are "
                      "harder, so these numbers will move. Finish it with `--resume`."]
    lines += ["", "### Failure breakdown", ""]
    for vname, s in summary.items():
        parts = ", ".join(f"{k}: {v}" for k, v in sorted(s["failures"].items())) or "none"
        if s["api_errors"]:
            parts += f" (plus {s['api_errors']} not answered: API error, retried on --resume)"
        lines.append(f"- **{vname}** - {parts}")
    return "\n".join(lines)


def write_report(records: list[dict], outdir: Path, meta: dict) -> dict[str, dict]:
    outdir.mkdir(parents=True, exist_ok=True)
    summary = summarize(records)
    with (outdir / "details.jsonl").open("w") as f:
        for r in records:
            f.write(json.dumps(r) + "\n")
    (outdir / "summary.json").write_text(json.dumps({"meta": meta, "summary": summary}, indent=2))
    md = ["# Evaluation summary", "", format_summary(summary, meta), "", "## Failed questions", ""]
    for vname in summary:
        failed = [r for r in records if r["variant"] == vname and not r["correct"]]
        md.append(f"### {vname} ({len(failed)} failed)")
        md.append("")
        for r in failed:
            md.append(f"- `{r['id']}` [{r['difficulty']}] {r['question']}  \n  status: **{r['status']}**"
                      + (f" - {r['error']}" if r.get("error") else ""))
        md.append("")
    (outdir / "summary.md").write_text("\n".join(md))
    return summary


# --------------------------------------------------------------------------- gold-set sanity checks
_LIMIT = re.compile(r"\bLIMIT\s+(\d+)\s*$", re.I)


def check_gold(con, questions: list[Question]) -> list[str]:
    """Return a list of problems with the gold set (empty list = healthy)."""
    problems: list[str] = []
    seen_ids, seen_questions = set(), set()
    for q in questions:
        if q.id in seen_ids:
            problems.append(f"{q.id}: duplicate id")
        if q.question in seen_questions:
            problems.append(f"{q.id}: duplicate question text")
        seen_ids.add(q.id)
        seen_questions.add(q.question)
        if q.difficulty not in DIFFICULTIES:
            problems.append(f"{q.id}: unknown difficulty '{q.difficulty}'")
        try:
            _, rows = run_query(con, q.gold_sql)
        except (GuardError, QueryError) as exc:
            problems.append(f"{q.id}: gold SQL fails: {exc}")
            continue
        if not rows or all(all(v is None for v in r) for r in rows):
            problems.append(f"{q.id}: gold result is empty/NULL (question cannot distinguish right from wrong)")
        m = _LIMIT.search(q.gold_sql)
        if m and q.ordered:  # tie check at the top-N cut-off
            n = int(m.group(1))
            wider_sql = _LIMIT.sub(f"LIMIT {n + 1}", q.gold_sql)
            _, wide = run_query(con, wider_sql)
            if len(wide) > n:
                a, b = normalize_rows([wide[n - 1]])[0], normalize_rows([wide[n]])[0]
                if any(isinstance(x, float) and x == y for x, y in zip(a, b)):
                    problems.append(f"{q.id}: possible tie at the LIMIT {n} boundary ({a} vs {b})")
    return problems
