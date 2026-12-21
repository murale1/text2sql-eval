"""Web interface for text2sql-eval.   Run:  python -m streamlit run app.py

Ask      type a question, see the SQL the model wrote, the result and a chart
Results  compare models and prompt variants, and look through what they got wrong
"""
from __future__ import annotations

import json
import os
from pathlib import Path

import altair as alt
import pandas as pd
import streamlit as st

from t2s.cli import DEFAULT_DB, DEFAULT_QUESTIONS, ROOT, _load_env
from t2s.data import build_database
from t2s.evaluate import _redact, judge, load_questions, load_records, summarize
from t2s.generate import generate
from t2s.llm import make_llm
from t2s.prompts import VARIANTS, PromptContext
from t2s.sqlutil import GuardError, QueryError, connect_readonly, run_query

_load_env()
DB_PATH = os.getenv("T2S_DB", DEFAULT_DB)
RESULTS_DIR = Path(os.getenv("T2S_RESULTS", str(ROOT / "results")))

GROQ_MODELS = ["qwen/qwen3.8-27b", "openai/gpt-oss-20b", "openai/gpt-oss-120b"]
EXAMPLES = [
    "What was the total net revenue in 2025?",
    "Which 5 suppliers generated the most net revenue?",
    "How many products are in each category?",
]
STATUS_TEXT = {
    "correct": "Correct",
    "wrong_result": "Ran, but returned the wrong data",
    "execution_error": "The database rejected the query",
    "guard_rejected": "Blocked: not a read-only query",
    "truncated": "The reply was cut off",
    "no_sql": "The reply contained no query",
}
# One fixed color per model, so a model keeps its color whatever is on screen.
MODEL_COLORS = {
    "gpt-oss-20b": "#257de0",
    "qwen3.8-27b": "#f47230",
    "gpt-oss-120b": "#00b894",
}
OTHER_COLOR = "#666666"
LABEL_COLOR = "#767676"  # readable on both light and dark backgrounds


# ----------------------------------------------------------------------------- helpers
def short_name(model: str) -> str:
    return model.split(":", 1)[-1].split("/")[-1]


def available_models() -> dict[str, tuple[str, str]]:
    """Display name -> (provider, model), only for providers that have a key."""
    out: dict[str, tuple[str, str]] = {}
    if os.getenv("GROQ_API_KEY"):
        out.update({f"{short_name(m)} (Groq, free tier)": ("groq", m) for m in GROQ_MODELS})
    if os.getenv("ANTHROPIC_API_KEY"):
        m = os.getenv("ANTHROPIC_MODEL", "claude-haiku-5-5")
        out[f"{m} (Anthropic, paid)"] = ("anthropic", m)
    return out


def to_frame(columns: list[str], rows: list[tuple]) -> pd.DataFrame:
    seen: dict[str, int] = {}
    names = []
    for c in columns:  # SQL can return the same column name twice; a DataFrame view cannot
        seen[c] = seen.get(c, 0) + 1
        names.append(c if seen[c] == 1 else f"{c} ({seen[c]})")
    return pd.DataFrame(rows, columns=names)


def result_chart(df: pd.DataFrame) -> alt.Chart | None:
    """A bar chart when the result is one label plus one number per row; otherwise no chart."""
    if df.shape[1] != 2 or not 2 <= len(df) <= 25:
        return None
    label, value = df.columns
    if pd.api.types.is_numeric_dtype(df[label]) or not pd.api.types.is_numeric_dtype(df[value]):
        return None
    if df[label].isna().any() or df[label].duplicated().any():
        return None
    data = pd.DataFrame({"label": df[label].astype(str), "value": df[value]})
    return alt.Chart(data).mark_bar(color="#257de0", size=16, cornerRadiusEnd=4).encode(
        y=alt.Y("label:N", sort=None, title=None, axis=alt.Axis(labelLimit=260)),
        x=alt.X("value:Q", title=value.replace("_", " "), axis=alt.Axis(format="~s", tickCount=5)),
        tooltip=[alt.Tooltip("label:N", title=label.replace("_", " ")),
                 alt.Tooltip("value:Q", title=value.replace("_", " "), format=",.2f")],
    ).properties(height=alt.Step(28))


def load_runs() -> dict[str, dict]:
    """The newest run with at least one real answer, per model."""
    runs: dict[str, dict] = {}
    for meta_path in sorted(RESULTS_DIR.glob("*/run.json")):
        meta = json.loads(meta_path.read_text(encoding="utf-8"))
        answered = [r for r in load_records(meta_path.parent / "details.jsonl")
                    if r["status"] != "generation_error"]
        if answered:
            runs[short_name(meta["model"])] = {"meta": meta, "records": answered,
                                               "summary": summarize(answered)}
    return runs


def show_query_result(con, sql: str) -> None:
    try:
        st.dataframe(to_frame(*run_query(con, sql)), hide_index=True)
    except (GuardError, QueryError) as exc:
        st.error(str(exc))


# ----------------------------------------------------------------------------- Ask
def ask_page() -> None:
    models = available_models()
    if not models:
        st.info("To ask questions, copy `.env.example` to `.env`, add a Groq or Anthropic key, and restart "
                "the app. The Results tab works without a key.")
        return

    st.session_state.setdefault("question", EXAMPLES[0])
    st.caption("Try an example:")
    for col, example in zip(st.columns(len(EXAMPLES)), EXAMPLES):
        col.button(example, width="stretch",
                   on_click=lambda e=example: st.session_state.update(question=e))

    with st.form("ask"):
        question = st.text_input("Your question", key="question")
        left, right = st.columns(2)
        choice = left.selectbox("Model", list(models))
        names = list(VARIANTS)
        variant = right.selectbox("Prompt", names, index=names.index("selfcorrect"),
                                  format_func=lambda v: f"{v}: {VARIANTS[v].description}")
        submitted = st.form_submit_button("Ask", type="primary")
    st.caption("Each question uses 1 to 3 model requests, from the same daily limit as the evaluation runs.")

    if submitted and question.strip():
        st.session_state.pop("answer", None)
        provider, model = models[choice]
        con = connect_readonly(DB_PATH)
        try:
            with st.spinner("Writing the query..."):
                gen = generate(make_llm(provider, model), con, question.strip(), VARIANTS[variant],
                               PromptContext.from_connection(con))
            st.session_state.answer = {"question": question.strip(), "model": choice, "gen": gen}
        except Exception as exc:  # network, key or rate limit: show it, keep the app alive
            text = _redact(exc)
            if "429" in text or "rate limit" in text.lower():
                st.error("This model has reached its rate limit. Pick another model or try again later.")
            else:
                st.error("The model could not be reached. Check your key and connection.")
            with st.expander("Details"):
                st.code(text, language=None)
        finally:
            con.close()

    if "answer" in st.session_state:
        show_answer(**st.session_state.answer)


def show_answer(question: str, model: str, gen) -> None:
    st.subheader(question)
    if gen.sql is None:
        st.error("The model's reply was cut off." if gen.truncated else "The model did not return a query.")
        return
    con = connect_readonly(DB_PATH)
    try:
        gold = next((q for q in load_questions(DEFAULT_QUESTIONS) if q.question == question), None)
        if gold:
            status, _ = judge(con, gold, gen.sql, run_query(con, gold.gold_sql)[1])
            if status == "correct":
                st.success("Checked: this matches the answer key.", icon=":material/check_circle:")
            else:
                st.error(f"Checked against the answer key: {STATUS_TEXT[status].lower()}.",
                         icon=":material/cancel:")
        else:
            st.warning("This question is not in the answer key, so the result is unchecked. "
                       "Read the SQL before relying on it.", icon=":material/help:")
        try:
            df = to_frame(*run_query(con, gen.sql))
        except (GuardError, QueryError) as exc:
            st.error(f"The query failed: {exc}")
        else:
            if df.empty:
                st.info("The query ran but returned no rows.")
            else:
                chart = result_chart(df)
                if chart is not None:
                    st.altair_chart(chart, width="stretch")
                st.dataframe(df, hide_index=True)
        st.code(gen.sql, language="sql")
        tries = "1 attempt" if gen.attempts == 1 else f"{gen.attempts} attempts"
        st.caption(f"{model} · {tries} · {gen.latency_s:.1f} s · "
                   f"{gen.input_tokens + gen.output_tokens:,} tokens")
    finally:
        con.close()


# ----------------------------------------------------------------------------- Results
def accuracy_chart(runs: dict[str, dict]) -> alt.LayerChart | None:
    """Complete variants only: a half-finished one has mostly answered easy questions."""
    data = pd.DataFrame([
        {"model": m, "variant": v, "accuracy": s["accuracy"], "score": f"{s['correct']}/{s['n']}"}
        for m, run in runs.items() for v, s in run["summary"].items()
        if s["n"] == run["meta"]["n_questions"]])
    if data.empty:
        return None
    models = [m for m in [*MODEL_COLORS, *runs] if m in set(data["model"])]
    models = list(dict.fromkeys(models))
    base = alt.Chart(data).encode(
        x=alt.X("variant:N", sort=list(VARIANTS), title=None,
                axis=alt.Axis(labelAngle=0, domain=False, ticks=False)),
        xOffset=alt.XOffset("model:N", sort=models),
        y=alt.Y("accuracy:Q", title="Correct answers", scale=alt.Scale(domain=[0, 1]),
                axis=alt.Axis(format="%", tickCount=5)),
        tooltip=[alt.Tooltip("model:N", title="Model"), alt.Tooltip("variant:N", title="Prompt"),
                 alt.Tooltip("accuracy:Q", title="Accuracy", format=".1%"),
                 alt.Tooltip("score:N", title="Correct")])
    bars = base.mark_bar(size=26, cornerRadiusEnd=4).encode(color=alt.Color(
        "model:N", title=None, legend=alt.Legend(orient="top"),
        scale=alt.Scale(domain=models, range=[MODEL_COLORS.get(m, OTHER_COLOR) for m in models])))
    labels = base.mark_text(dy=-8, color=LABEL_COLOR).encode(
        text=alt.Text("accuracy:Q", format=".0%"))
    return (bars + labels).properties(height=340, width=640)


def results_page() -> None:
    runs = load_runs()
    if not runs:
        st.info("No results yet. Run `python -m t2s eval --provider groq --sleep 7` first.")
        return

    st.subheader("Accuracy by prompt")
    chart = accuracy_chart(runs)
    if chart is not None:
        st.altair_chart(chart, width="content")
    rows, partial = [], False
    for model, run in runs.items():
        total = run["meta"]["n_questions"]
        for v in run["meta"]["variants"]:
            s = run["summary"].get(v)
            n = s["n"] if s else 0
            partial |= n < total
            row = {"Model": model, "Prompt": v, "Answered": f"{n}/{total}",
                   "Correct": f"{s['accuracy']:.1%} ({s['correct']}/{n})" if s else "-"}
            for d in ("easy", "medium", "hard"):
                c, k = s["by_difficulty"].get(d, (0, 0)) if s else (0, 0)
                row[d.capitalize()] = f"{c}/{k}" if k else "-"
            rows.append(row)
    if partial:
        st.caption("The chart shows only prompts where every question was answered. Unfinished ones are in "
                   "the table; their scores will change because the hard questions come last.")
    st.dataframe(pd.DataFrame(rows), hide_index=True, height="content")

    st.subheader("Look at individual answers")
    c1, c2, c3 = st.columns(3)
    model = c1.selectbox("Model", list(runs), key="r_model")
    records = runs[model]["records"]
    variant = c2.selectbox("Prompt", list(dict.fromkeys(r["variant"] for r in records)), key="r_variant")
    show = c3.selectbox("Show", ["Mistakes only", "All answers"], key="r_show")
    picked = [r for r in records if r["variant"] == variant and (show == "All answers" or not r["correct"])]
    if not picked:
        st.success("No mistakes here.", icon=":material/check_circle:")
        return
    i = st.selectbox(f"Question ({len(picked)})", range(len(picked)), key=f"r_q_{model}_{variant}_{show}",
                     format_func=lambda i: f"{picked[i]['id']} · {picked[i]['difficulty']} · "
                                           f"{picked[i]['question']}")
    r = picked[i]
    st.markdown(f"**{STATUS_TEXT.get(r['status'], r['status'])}**" + (f": {r['error']}" if r["error"] else ""))
    con = connect_readonly(DB_PATH)
    try:
        left, right = st.columns(2)
        with left:
            st.markdown("**The model's query**")
            if r["predicted_sql"]:
                st.code(r["predicted_sql"], language="sql", wrap_lines=True)
                show_query_result(con, r["predicted_sql"])
            else:
                st.write("No query.")
        with right:
            st.markdown("**The answer key**")
            st.code(r["gold_sql"], language="sql", wrap_lines=True)
            show_query_result(con, r["gold_sql"])
    finally:
        con.close()


# ----------------------------------------------------------------------------- page
def main() -> None:
    st.set_page_config(page_title="Text to SQL", page_icon=":material/database:", layout="wide")
    st.title("Text to SQL")
    st.write("Ask a question about a made-up industrial distributor's sales data, "
             "or see how often each model gets it right.")
    if not Path(DB_PATH).exists():
        st.info("The sample database has not been built yet.")
        if st.button("Build it", type="primary"):
            build_database(DB_PATH)
            st.rerun()
        return
    ask, results = st.tabs(["Ask", "Results"])
    with ask:
        ask_page()
    with results:
        results_page()


main()
