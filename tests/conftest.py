import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from t2s.data import build_database  # noqa: E402
from t2s.evaluate import load_questions  # noqa: E402
from t2s.llm import LLM, LLMResponse  # noqa: E402
from t2s.prompts import PromptContext  # noqa: E402
from t2s.sqlutil import connect_readonly  # noqa: E402

QUESTIONS_PATH = Path(__file__).resolve().parent.parent / "eval" / "questions.jsonl"


@pytest.fixture(scope="session")
def db_path(tmp_path_factory):
    path = tmp_path_factory.mktemp("db") / "warehouse.duckdb"
    build_database(path, seed=42)
    return path


@pytest.fixture()
def con(db_path):
    c = connect_readonly(str(db_path))
    yield c
    c.close()


@pytest.fixture(scope="session")
def questions():
    return load_questions(QUESTIONS_PATH)


@pytest.fixture()
def pctx(con):
    return PromptContext.from_connection(con)


class ScriptedLLM(LLM):
    """Replies with a fixed list of SQL strings, one per call (then repeats the last one)."""

    name = "scripted"

    def __init__(self, replies):
        self.replies = list(replies)
        self.calls = 0

    def complete(self, system, messages):
        reply = self.replies[min(self.calls, len(self.replies) - 1)]
        self.calls += 1
        return LLMResponse(f"```sql\n{reply}\n```", input_tokens=100, output_tokens=20, latency_s=0.01)
