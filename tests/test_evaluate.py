import datetime as dt
from decimal import Decimal

from t2s.evaluate import (Question, judge, normalize_value, results_match, run_eval, summarize)
from t2s.generate import generate
from t2s.llm import OracleLLM
from t2s.prompts import VARIANTS, build_system
from t2s.sqlutil import run_query

from conftest import ScriptedLLM


def test_normalization():
    assert normalize_value(5) == normalize_value(5.0) == normalize_value(Decimal("5.001"))
    assert normalize_value(dt.date(2025, 1, 2)) == "2025-01-02"
    assert normalize_value(None) is None
    assert normalize_value(" abc ") == "abc"


def test_unordered_vs_ordered_comparison():
    gold = [("a", 1), ("b", 2)]
    shuffled = [("b", 2.0), ("a", 1.0)]
    assert results_match(gold, shuffled, ordered=False)
    assert not results_match(gold, shuffled, ordered=True)
    assert not results_match(gold, [("a", 1)], ordered=False)
    assert not results_match(gold, [("a", 1), ("b", 3)], ordered=False)


def test_judge_categories(con):
    q = Question("t1", "easy", "How many customers?", "SELECT COUNT(*) FROM customers", False)
    gold = run_query(con, q.gold_sql)[1]
    assert judge(con, q, "SELECT COUNT(*) FROM customers", gold)[0] == "correct"
    assert judge(con, q, "SELECT COUNT(*) FROM orders", gold)[0] == "wrong_result"
    assert judge(con, q, "SELECT COUNT(*) FROM nope", gold)[0] == "execution_error"
    assert judge(con, q, "DROP TABLE customers", gold)[0] == "guard_rejected"
    assert judge(con, q, None, gold)[0] == "no_sql"


def test_oracle_scores_100_percent_on_every_variant(con, questions, pctx):
    llm = OracleLLM({q.question: q.gold_sql for q in questions})
    records = run_eval(llm, con, questions, list(VARIANTS), pctx, log=None)
    summary = summarize(records)
    assert set(summary) == set(VARIANTS)
    for variant, s in summary.items():
        assert s["accuracy"] == 1.0, variant
        assert s["failures"] == {}


def test_wrong_system_scores_zero_and_is_categorised(con, questions, pctx):
    llm = ScriptedLLM(["SELECT 12345"])
    records = run_eval(llm, con, questions[:10], ["baseline"], pctx, log=None)
    s = summarize(records)["baseline"]
    assert s["correct"] == 0
    assert s["failures"] == {"wrong_result": 10}


def test_self_correction_recovers_from_an_execution_error(con, pctx):
    gold = "SELECT COUNT(*) FROM customers"
    llm = ScriptedLLM(["SELECT COUNT(*) FROM customer_table", gold])
    gen = generate(llm, con, "How many customers?", VARIANTS["selfcorrect"], pctx)
    assert gen.attempts == 2
    assert gen.sql == gold
    assert gen.last_error is None
    assert gen.input_tokens == 200  # tokens from both attempts are counted


def test_no_retries_without_selfcorrect(con, pctx):
    llm = ScriptedLLM(["SELECT COUNT(*) FROM nope", "SELECT COUNT(*) FROM customers"])
    gen = generate(llm, con, "How many customers?", VARIANTS["fewshot"], pctx)
    assert gen.attempts == 1 and llm.calls == 1


def test_self_correction_gives_up_after_max_retries(con, pctx):
    llm = ScriptedLLM(["SELECT broken FROM nowhere"])
    gen = generate(llm, con, "How many customers?", VARIANTS["selfcorrect"], pctx)
    assert gen.attempts == 3 and gen.last_error


def test_prompt_variants_are_cumulative(pctx):
    sizes = [len(build_system(VARIANTS[v], pctx)) for v in ["baseline", "context", "fewshot", "selfcorrect"]]
    assert sizes[0] < sizes[1] < sizes[2]
    assert "Business definitions" in build_system(VARIANTS["context"], pctx)
    assert "Business definitions" not in build_system(VARIANTS["baseline"], pctx)
    assert "Worked examples" not in build_system(VARIANTS["context"], pctx)


class CutOffLLM(OracleLLM):
    """Gives a reply that hit the token cap for the first `cut` calls, then the gold SQL."""

    name = "cutoff"

    def __init__(self, gold, cut):
        super().__init__(gold)
        self.cut = cut

    def complete(self, system, messages):
        from t2s.llm import LLMResponse

        if self.cut > 0:
            self.cut -= 1
            return LLMResponse("SELECT COUNT(*) FROM cust", truncated=True)  # looks like SQL, but cut off
        return super().complete(system, messages)


def test_cut_off_reply_is_scored_as_truncated_not_as_wrong_sql(con, questions, pctx):
    q = questions[0]
    llm = CutOffLLM({q.question: q.gold_sql}, cut=99)
    rec = run_eval(llm, con, [q], ["baseline"], pctx, log=None)[0]
    assert rec["status"] == "truncated" and rec["truncated"] is True
    assert rec["predicted_sql"] is None  # the partial query is never executed


def test_self_correction_retries_after_a_cut_off_reply(con, questions, pctx):
    q = questions[0]
    llm = CutOffLLM({q.question: q.gold_sql}, cut=1)
    gen = generate(llm, con, q.question, VARIANTS["selfcorrect"], pctx)
    assert gen.attempts == 2 and gen.sql == q.gold_sql and not gen.truncated


def test_max_tokens_is_read_at_call_time(monkeypatch):
    from t2s.llm import max_tokens

    monkeypatch.delenv("T2S_MAX_TOKENS", raising=False)
    assert max_tokens() == 4096
    monkeypatch.setenv("T2S_MAX_TOKENS", "8000")
    assert max_tokens() == 8000


def test_api_errors_are_not_counted_as_wrong_answers():
    from t2s.evaluate import format_summary

    def rec(i, status):
        return {"id": f"q{i}", "difficulty": "hard", "variant": "context", "status": status,
                "correct": status == "correct", "attempts": 0 if status == "generation_error" else 1,
                "latency_s": 0.1, "input_tokens": 10, "output_tokens": 5}

    records = [rec(1, "correct"), rec(2, "correct"), rec(3, "wrong_result"),
               rec(4, "generation_error"), rec(5, "generation_error")]
    s = summarize(records)["context"]
    assert (s["correct"], s["n"], s["api_errors"]) == (2, 3, 2)
    assert s["by_difficulty"]["hard"] == (2, 3)
    assert s["failures"] == {"wrong_result": 1}

    text = format_summary(summarize(records), {"n_questions": 5, "variants": ["context", "fewshot"]})
    assert "66.7% (2/3)" in text and "| 3/5 |" in text
    assert "| fewshot | 0/5 |" in text and "Partial run" in text
    assert "2 not answered" in text


def test_organization_id_is_not_saved_with_api_errors():
    from t2s.evaluate import _redact

    text = _redact(RuntimeError("429 in organization `org_01abcXYZ789` on requests per day"))
    assert "01abcXYZ789" not in text and "requests per day" in text
