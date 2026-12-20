"""Command line interface:  python -m t2s <command>"""
from __future__ import annotations

import argparse
import os
import sys
from datetime import datetime, timezone
from pathlib import Path

from .data import build_database
from .evaluate import check_gold, format_summary, load_questions, run_eval, write_report
from .generate import generate
from .llm import make_llm
from .prompts import VARIANTS, PromptContext
from .sqlutil import GuardError, QueryError, connect_readonly, format_table, run_query

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_DB = os.getenv("T2S_DB", str(ROOT / "data" / "warehouse.duckdb"))
DEFAULT_QUESTIONS = str(ROOT / "eval" / "questions.jsonl")


def _load_env() -> None:
    try:
        from dotenv import load_dotenv

        load_dotenv(ROOT / ".env")
    except ImportError:
        pass


def _need_db(path: str) -> None:
    if not Path(path).exists():
        sys.exit(f"Database not found at {path}. Create it first:  python -m t2s init-db")


def cmd_init_db(args) -> None:
    counts = build_database(args.db, seed=args.seed)
    print(f"Built {args.db} (seed={args.seed})")
    for table, n in counts.items():
        print(f"  {table:<14} {n:>7,} rows")


def cmd_ask(args) -> None:
    _need_db(args.db)
    llm = make_llm(args.provider, args.model)
    con = connect_readonly(args.db)
    pctx = PromptContext.from_connection(con)
    gen = generate(llm, con, args.question, VARIANTS[args.variant], pctx)
    print(f"-- model: {llm.name} | variant: {args.variant} | attempts: {gen.attempts} | "
          f"tokens in/out: {gen.input_tokens}/{gen.output_tokens}")
    if gen.sql is None:
        sys.exit("The model did not return a SQL query.")
    print(gen.sql, "\n")
    try:
        columns, rows = run_query(con, gen.sql)
    except (GuardError, QueryError) as exc:
        sys.exit(f"Query failed: {exc}")
    print(format_table(columns, rows))


def cmd_eval(args) -> None:
    _need_db(args.db)
    questions = load_questions(args.questions)
    if args.difficulty:
        questions = [q for q in questions if q.difficulty == args.difficulty]
    if args.ids:
        questions = [q for q in questions if q.id in set(args.ids)]
    if args.limit:
        questions = questions[: args.limit]
    gold = {q.question: q.gold_sql for q in questions}
    llm = make_llm(args.provider, args.model, gold_by_question=gold)
    con = connect_readonly(args.db)
    pctx = PromptContext.from_connection(con)

    records = run_eval(llm, con, questions, args.variants, pctx, sleep_s=args.sleep)

    stamp = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")
    safe_model = llm.name.replace(":", "_").replace("/", "_")
    outdir = Path(args.out) / f"{stamp}_{safe_model}"
    meta = {"model": llm.name, "n_questions": len(questions), "variants": args.variants,
            "timestamp": stamp}
    summary = write_report(records, outdir, meta)
    print("\n" + format_summary(summary, meta))
    print(f"\nFull report: {outdir}/summary.md")


def cmd_check_gold(args) -> None:
    _need_db(args.db)
    questions = load_questions(args.questions)
    con = connect_readonly(args.db)
    problems = check_gold(con, questions)
    counts = {}
    for q in questions:
        counts[q.difficulty] = counts.get(q.difficulty, 0) + 1
    print(f"{len(questions)} questions: " + ", ".join(f"{k}={v}" for k, v in counts.items()))
    if problems:
        print("\nProblems found:")
        for p in problems:
            print(f"  - {p}")
        sys.exit(1)
    print("Gold set OK: every query runs, returns data, and top-N cut-offs have no ties.")


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="t2s", description="Text-to-SQL assistant with an evaluation harness")
    p.add_argument("--db", default=DEFAULT_DB, help="path to the DuckDB warehouse")
    sub = p.add_subparsers(dest="command", required=True)

    s = sub.add_parser("init-db", help="generate the synthetic warehouse")
    s.add_argument("--seed", type=int, default=42)
    s.set_defaults(func=cmd_init_db)

    s = sub.add_parser("ask", help="ask one question in plain English")
    s.add_argument("question")
    s.add_argument("--provider", default="anthropic", choices=["anthropic", "groq"])
    s.add_argument("--model", default=None)
    s.add_argument("--variant", default="selfcorrect", choices=list(VARIANTS))
    s.set_defaults(func=cmd_ask)

    s = sub.add_parser("eval", help="score the assistant on the gold question set")
    s.add_argument("--provider", default="anthropic", choices=["anthropic", "groq", "oracle"])
    s.add_argument("--model", default=None)
    s.add_argument("--variants", nargs="+", default=list(VARIANTS), choices=list(VARIANTS))
    s.add_argument("--questions", default=DEFAULT_QUESTIONS)
    s.add_argument("--difficulty", choices=["easy", "medium", "hard"])
    s.add_argument("--ids", nargs="+")
    s.add_argument("--limit", type=int, help="only the first N questions (cheap smoke test)")
    s.add_argument("--sleep", type=float, default=0.0, help="seconds to wait between calls (rate limits)")
    s.add_argument("--out", default=str(ROOT / "results"))
    s.set_defaults(func=cmd_eval)

    s = sub.add_parser("check-gold", help="validate the gold question set")
    s.add_argument("--questions", default=DEFAULT_QUESTIONS)
    s.set_defaults(func=cmd_check_gold)
    return p


def main(argv: list[str] | None = None) -> None:
    _load_env()
    args = build_parser().parse_args(argv)
    args.func(args)
