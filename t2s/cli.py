"""Command line interface:  python -m t2s <command>"""
from __future__ import annotations

import argparse
import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path

from .data import build_database
from .evaluate import (EvalAborted, check_gold, format_summary, load_questions, load_records,
                       run_eval, write_report)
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
    prior: list[dict] = []
    meta: dict = {}
    if args.resume:
        outdir = Path(args.resume)
        meta_path = outdir / "run.json"
        if not meta_path.exists():
            sys.exit(f"No run.json in {outdir}. Only runs started by this version can be resumed.")
        meta = json.loads(meta_path.read_text())
        wanted = set(meta["question_ids"])
        questions = [q for q in questions if q.id in wanted]
        variants = meta["variants"]
        # API failures are not answers: drop them so they are retried.
        prior = [r for r in load_records(outdir / "details.jsonl") if r["status"] != "generation_error"]
    else:
        if args.difficulty:
            questions = [q for q in questions if q.difficulty == args.difficulty]
        if args.ids:
            questions = [q for q in questions if q.id in set(args.ids)]
        if args.limit:
            questions = questions[: args.limit]
        variants = args.variants

    gold = {q.question: q.gold_sql for q in questions}
    llm = make_llm(args.provider, args.model, gold_by_question=gold)
    if args.resume and llm.name != meta["model"]:
        sys.exit(f"That run used {meta['model']}, but this command uses {llm.name}. "
                 "Pass the same --provider and --model to resume it.")
    if not args.resume:
        stamp = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")
        safe_model = llm.name.replace(":", "_").replace("/", "_")
        outdir = Path(args.out) / f"{stamp}_{safe_model}"
        outdir.mkdir(parents=True, exist_ok=True)
        meta = {"model": llm.name, "n_questions": len(questions), "variants": variants,
                "timestamp": stamp, "question_ids": [q.id for q in questions]}
        (outdir / "run.json").write_text(json.dumps(meta, indent=2))

    done = {(r["variant"], r["id"]) for r in prior}
    total = len(variants) * len(questions)
    if prior:
        print(f"Resuming {outdir}: {len(done)}/{total} already scored, {total - len(done)} to go.",
              file=sys.stderr)

    con = connect_readonly(args.db)
    pctx = PromptContext.from_connection(con)
    details = outdir / "details.jsonl"
    with details.open("w") as f:  # keep the prior answers, then append each new one as it lands
        for r in prior:
            f.write(json.dumps(r) + "\n")
        f.flush()

        def save(rec: dict) -> None:
            f.write(json.dumps(rec) + "\n")
            f.flush()

        aborted = None
        try:
            new = run_eval(llm, con, questions, variants, pctx, sleep_s=args.sleep, done=done, on_record=save)
        except EvalAborted as exc:
            new, aborted = exc.records, exc

    order = {q.id: i for i, q in enumerate(questions)}
    records = sorted(prior + new, key=lambda r: (variants.index(r["variant"]), order[r["id"]]))
    summary = write_report(records, outdir, meta)
    print("\n" + format_summary(summary, meta))
    print(f"\nFull report: {outdir}/summary.md")
    if aborted:
        scored = sum(r["status"] != "generation_error" for r in records)
        model_flag = f" --model {args.model}" if args.model else ""
        sys.exit(f"\nStopped early after {scored}/{total} answers: {aborted}\n"
                 f"The numbers above are partial. Continue later with:\n"
                 f"  python -m t2s eval --provider {args.provider}{model_flag} --sleep {args.sleep:g} "
                 f"--resume {outdir}")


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
    s.add_argument("--resume", metavar="RUN_DIR",
                   help="continue a stopped run (keeps its questions and variants, retries API failures)")
    s.set_defaults(func=cmd_eval)

    s = sub.add_parser("check-gold", help="validate the gold question set")
    s.add_argument("--questions", default=DEFAULT_QUESTIONS)
    s.set_defaults(func=cmd_check_gold)
    return p


def main(argv: list[str] | None = None) -> None:
    _load_env()
    args = build_parser().parse_args(argv)
    args.func(args)
