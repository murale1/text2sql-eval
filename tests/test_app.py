"""The web interface, driven headlessly. No API key or network needed."""
import json
from pathlib import Path

import pytest

pytest.importorskip("streamlit")
from streamlit.testing.v1 import AppTest  # noqa: E402

import t2s.llm  # noqa: E402
from conftest import ScriptedLLM  # noqa: E402

APP = str(Path(__file__).resolve().parent.parent / "app.py")


@pytest.fixture()
def app(db_path, tmp_path, monkeypatch):
    monkeypatch.setenv("T2S_DB", str(db_path))
    monkeypatch.setenv("T2S_RESULTS", str(tmp_path))
    monkeypatch.setenv("GROQ_API_KEY", "test-only")
    monkeypatch.setenv("ANTHROPIC_API_KEY", "")
    return AppTest.from_file(APP, default_timeout=30)


def ask(app, monkeypatch, llm, question):
    monkeypatch.setattr(t2s.llm, "make_llm", lambda *a, **k: llm)
    app.run()
    app.text_input(key="question").set_value(question)
    next(b for b in app.button if b.label == "Ask").click()
    app.run()
    assert not app.exception
    return app


def test_known_question_is_checked_against_the_answer_key(app, monkeypatch):
    ask(app, monkeypatch, ScriptedLLM(["SELECT COUNT(*) FROM customers"]), "How many customers do we have?")
    assert "matches the answer key" in app.success[0].value
    assert app.dataframe[0].value.iloc[0, 0] == 200


def test_wrong_answer_to_a_known_question_is_flagged(app, monkeypatch):
    ask(app, monkeypatch, ScriptedLLM(["SELECT 1"]), "How many customers do we have?")
    assert "wrong data" in app.error[0].value


def test_unknown_question_is_marked_unchecked(app, monkeypatch):
    ask(app, monkeypatch, ScriptedLLM(["SELECT region, COUNT(*) AS n FROM customers GROUP BY region"]),
        "Customers by region please")
    assert "unchecked" in app.warning[0].value


def test_rate_limit_shows_a_message_without_the_organization_id(app, monkeypatch):
    class Limited(ScriptedLLM):
        def complete(self, system, messages):
            raise RuntimeError("Error code: 429 in organization `org_01abcXYZ789`")

    ask(app, monkeypatch, Limited(["x"]), "How many customers do we have?")
    assert "rate limit" in app.error[0].value
    assert not any("01abcXYZ789" in c.value for c in app.code)


def test_app_works_without_keys_or_results(app, monkeypatch):
    monkeypatch.setenv("GROQ_API_KEY", "")
    app.run()
    assert not app.exception
    assert any(".env" in i.value for i in app.info) and any("No results yet" in i.value for i in app.info)


def test_results_page_ignores_api_errors_and_shows_mistakes(app, tmp_path):
    run = tmp_path / "20260101-000000_groq_demo"
    run.mkdir()
    (run / "run.json").write_text(json.dumps(
        {"model": "groq:demo", "n_questions": 3, "variants": ["baseline", "context"], "timestamp": "x"}))

    def rec(i, status, sql):
        return json.dumps({
            "id": f"q0{i}", "difficulty": "easy", "variant": "baseline", "question": f"Question {i}",
            "gold_sql": "SELECT COUNT(*) FROM customers", "predicted_sql": sql, "status": status,
            "error": None, "correct": status == "correct", "attempts": 1, "latency_s": 0.1,
            "input_tokens": 1, "output_tokens": 1})

    (run / "details.jsonl").write_text("\n".join([
        rec(1, "correct", "SELECT COUNT(*) FROM customers"), rec(2, "wrong_result", "SELECT 1"),
        rec(3, "generation_error", None)]))
    app.run()
    assert not app.exception
    table = app.dataframe[0].value
    assert list(table["Answered"]) == ["2/3", "0/3"]
    assert table["Correct"][0] == "50.0% (1/2)"
    assert any("wrong data" in m.value for m in app.markdown)
