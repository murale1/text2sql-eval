"""Question -> SQL generation, including the optional self-correction loop."""
from __future__ import annotations

from dataclasses import dataclass

from .llm import LLM
from .prompts import PromptContext, Variant, build_system, correction_message, user_message
from .sqlutil import GuardError, QueryError, extract_sql, run_query


@dataclass
class Generation:
    sql: str | None
    attempts: int
    input_tokens: int
    output_tokens: int
    latency_s: float
    last_error: str | None = None
    truncated: bool = False  # the final reply hit the output-token cap


def generate(llm: LLM, con, question: str, variant: Variant, pctx: PromptContext) -> Generation:
    """Ask the model for SQL. With retries enabled, execute the query and feed any error back.

    Only the database's error message is fed back - never the expected answer.
    """
    system = build_system(variant, pctx)
    messages = [{"role": "user", "content": user_message(question)}]
    tokens_in = tokens_out = 0
    latency = 0.0
    sql: str | None = None
    error: str | None = None
    attempts = 0

    for attempts in range(1, variant.max_retries + 2):
        resp = llm.complete(system, messages)
        tokens_in += resp.input_tokens
        tokens_out += resp.output_tokens
        latency += resp.latency_s
        # A reply cut off at the token cap is not trusted, even if it starts like a query.
        sql = None if resp.truncated else extract_sql(resp.text)

        if variant.max_retries == 0:
            break
        if resp.truncated:
            error = "Your reply was cut off before it finished. Reply with only the SQL, keeping it short."
        elif sql is None:
            error = "No SQL query was found in your reply."
        else:
            try:
                run_query(con, sql)
                error = None
                break
            except (GuardError, QueryError) as exc:
                error = str(exc)
        if attempts == variant.max_retries + 1:
            break
        messages += [
            {"role": "assistant", "content": resp.text},
            {"role": "user", "content": correction_message(error)},
        ]

    return Generation(sql, attempts, tokens_in, tokens_out, latency, error, truncated=resp.truncated)
