# text2sql-eval

A natural-language-to-SQL assistant over a DuckDB warehouse, plus an evaluation harness that
**measures** how well it works. Ask "Which suppliers generated the most net revenue?" and get a
validated, read-only query and its result. Then run one command to score the whole system on 60
questions and see which prompt techniques actually move accuracy.

The point of the project is the measurement. Anyone can wire an LLM to a database; this repo shows how
good the answers are, where they fail, and what fixes them.

## What is in the box

| Piece | What it does |
|---|---|
| `t2s/data.py` | Builds a deterministic, fully synthetic B2B distribution warehouse (8 tables, ~6k orders, ~16k line items) |
| `t2s/prompts.py` | Four cumulative prompt variants: `baseline` → `context` → `fewshot` → `selfcorrect` |
| `t2s/generate.py` | Question → SQL, with an optional loop that feeds database errors back to the model |
| `t2s/sqlutil.py` | SQL extraction, a read-only guard, timeouts and row limits. The connection is also opened read-only |
| `t2s/evaluate.py` | Execution-accuracy scoring, failure categories, reports |
| `eval/questions.jsonl` | 60 gold questions (18 easy, 22 medium, 20 hard) with gold SQL |
| `app.py` | Web interface: ask questions, compare models, look through mistakes |
| `t2s/llm.py` | Providers: Anthropic (Claude), Groq (free tier), and an `oracle` that proves the harness itself is correct |

## Architecture

```
question ──► prompt builder ──► LLM ──► extract SQL ──► guard ──► DuckDB (read-only)
               │  variant:                                            │
               │  baseline  = DDL only                                ▼
               │  context   = + notes, allowed values,            result rows
               │              business definitions                    │
               │  fewshot   = + 5 worked examples                     ▼
               │  selfcorrect = + DB errors fed back (≤2)     compare with gold result
               ▼                                                      │
         (same LLM and prompt rules)                         correct / wrong_result /
                                                             execution_error / guard_rejected
```

## Quick start

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env            # add ANTHROPIC_API_KEY and/or GROQ_API_KEY

python -m t2s init-db           # build the synthetic warehouse (under a second)
python -m t2s check-gold        # validate the 60 gold queries
python -m pytest -q             # 46 tests, no API key needed

python -m t2s ask "Which 5 suppliers generated the most net revenue?" --provider anthropic
python -m t2s eval --provider oracle                     # sanity check: must score 100%
python -m t2s eval --provider anthropic --limit 10       # cheap smoke test
python -m t2s eval --provider anthropic                  # full run: 4 variants x 60 questions
python -m t2s eval --provider groq --sleep 2             # free tier, rate-limited
```

### Web interface

```bash
python -m streamlit run app.py
```

It opens at http://localhost:8501 with two tabs:

- **Ask**: type a question and see the SQL, the result and a chart. If the question is one of the 60 in the
  answer key, the result is checked against it; otherwise it is marked as unchecked.
- **Results**: accuracy per model and prompt, and each wrong answer next to the correct query. No API key needed.

### Evaluation output

Each eval writes `results/<timestamp>_<model>/` with `summary.md`, `summary.json` and `details.jsonl`
(every question, the predicted SQL and why it failed).

### Long runs and rate limits

A full run is at least 240 model calls (4 variants x 60 questions), plus retries for `selfcorrect`. Free tiers
often cap requests per day (Groq's `openai/gpt-oss-120b` allows 100), so a run may stop partway. Nothing is
lost: every answer is appended to `details.jsonl` as soon as it is scored, and a partial report is written
when the run stops. Pick it up later, even on another day, with:

```bash
python -m t2s eval --provider groq --sleep 2 --resume results/<run_dir>
```

`--resume` keeps the original questions and variants, skips everything already answered, retries calls that
failed with an API error, and refuses to continue with a different model.

## How scoring works

A query is **correct** if it returns the same rows as the gold query. Numbers are compared after rounding to
2 decimals, column names are ignored, and row order only matters when the question asks for an ordering or a
top-N. This is *execution accuracy*, the standard metric for text-to-SQL, because two different SQL strings can
be equally right.

Failures are categorised so you can see what kind of mistakes the model makes:

- `wrong_result`: ran fine but returned different data (usually a misunderstood business rule)
- `execution_error`: the database rejected it (wrong column, bad function)
- `guard_rejected`: not a single read-only SELECT
- `no_sql`: the reply contained no query
- `truncated`: the reply hit the output-token cap before the query was complete. Models that reason
  before answering (Claude Haiku 5.5, gpt-oss) spend output tokens on that, so the cap defaults to 4096;
  raise it with `T2S_MAX_TOKENS` if this shows up. A cut-off query is never executed
- `generation_error`: the API call itself failed

## Why the questions are interesting

The gold set is not just "COUNT(*) from a table". The warehouse has business rules that a model has to
know to get the right number, and they are spelled out only in the `context` variants:

- *Net revenue* is `quantity × unit_price × (1 − discount)` over **Delivered and Shipped orders only**.
  Forgetting the status filter or the discount silently gives a plausible but wrong number.
- *Gross margin* needs a join to product cost. *Average order value* divides by orders, not line items.
- "Customer region" and "sales rep region" are different columns.
- Some customers never ordered and some products never sold, which tests `LEFT JOIN` and `NOT EXISTS`.
- Hard questions need CTEs, window functions (top-N per group, running totals) and year-over-year comparisons.

## Results

> A full 60-question run has not been done yet, so the table is still blank. A 10-question smoke test on
> `groq:openai/gpt-oss-120b` (easy questions only) is in `results/`: every variant scored 10/10, which says
> the pipeline works but doesn't separate the variants. Full results will be added here.

| Variant | Execution accuracy | Easy | Medium | Hard | Avg attempts | Avg latency (s) |
|---|---|---|---|---|---|---|
| baseline | – | – | – | – | – | – |
| context | – | – | – | – | – | – |
| fewshot | – | – | – | – | – | – |
| selfcorrect | – | – | – | – | – | – |

Things worth writing about once you have numbers: which variant gives the biggest jump, whether
self-correction fixes `execution_error` but not `wrong_result`, and which hard questions every variant still misses.

## Design decisions

- **Synthetic data only.** Reproducible with a seed, safe to publish, and no employer data involved.
- **Gold SQL is validated.** `check-gold` fails if a gold query errors, returns nothing, or has a tie at a
  top-N cut-off (which would make the "right" answer ambiguous).
- **No leakage.** The few-shot examples are different from every evaluation question, and a test enforces it.
  Self-correction only ever sees the database error message, never the expected answer.
- **Defence in depth.** A regex guard rejects anything but one SELECT, and the DuckDB connection is read-only.
- **The harness is tested.** An `oracle` provider that returns the gold SQL must score exactly 100% on every
  variant, and a deliberately wrong provider must score 0% with the right failure category.
- **Comparable runs.** Same prompts and model id every time, with tokens and latency recorded per run. Groq runs
  use temperature 0; current Claude models don't take sampling parameters, so expect small run-to-run variation there.

## Limitations

- 60 questions on one schema is a small benchmark. Differences of a few points between variants are noise.
- Questions are single-turn and unambiguous. Real users ask vague questions; handling ambiguity is a next step.
- Results depend on the model version. Record the model name (the report does) when you quote a number.

## Ideas to extend it

- Schema linking for larger databases (retrieve only the relevant tables before prompting).
- Ask a clarifying question when the request is ambiguous, and measure it.
- Compare several models on the same table, or add a cost-per-correct-answer column.
- LLM-as-judge for questions with more than one valid answer.

## License

MIT. See [LICENSE](LICENSE).
