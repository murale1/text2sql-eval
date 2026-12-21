import json

from t2s.cli import main


def test_cli_end_to_end_with_oracle(db_path, tmp_path, capsys):
    main(["--db", str(db_path), "check-gold"])
    main(["--db", str(db_path), "eval", "--provider", "oracle", "--variants", "baseline", "selfcorrect",
          "--limit", "12", "--out", str(tmp_path)])
    out = capsys.readouterr().out
    assert "100.0%" in out
    run_dir = next(tmp_path.iterdir())
    assert (run_dir / "summary.md").exists()
    data = json.loads((run_dir / "summary.json").read_text())
    assert data["summary"]["baseline"]["accuracy"] == 1.0


def test_stopped_run_keeps_partial_results_and_resumes(db_path, tmp_path, monkeypatch, capsys):
    """A rate limit mid-run must not lose work, and --resume must finish only what is missing."""
    import pytest

    import t2s.cli as cli
    from t2s.llm import OracleLLM

    class RateLimitedOracle(OracleLLM):
        def __init__(self, gold, budget):
            super().__init__(gold)
            self.budget = budget

        def complete(self, system, messages):
            if self.budget <= 0:
                raise RuntimeError("429 rate limit")
            self.budget -= 1
            return super().complete(system, messages)

    real_make_llm = cli.make_llm
    monkeypatch.setattr(cli, "make_llm",
                        lambda provider, model=None, gold_by_question=None:
                        RateLimitedOracle(gold_by_question, budget=7))
    args = ["--db", str(db_path), "eval", "--provider", "oracle", "--variants", "baseline", "context",
            "--limit", "6", "--out", str(tmp_path)]
    with pytest.raises(SystemExit) as stop:
        main(args)
    assert "--resume" in str(stop.value)
    run_dir = next(tmp_path.iterdir())
    rows = [json.loads(line) for line in (run_dir / "details.jsonl").read_text().splitlines()]
    assert sum(r["status"] == "correct" for r in rows) == 7          # nothing answered was lost
    assert sum(r["status"] == "generation_error" for r in rows) == 5
    assert (run_dir / "summary.md").exists()                         # partial report still written

    monkeypatch.setattr(cli, "make_llm", real_make_llm)
    capsys.readouterr()
    main(["--db", str(db_path), "eval", "--provider", "oracle", "--resume", str(run_dir)])
    rows = [json.loads(line) for line in (run_dir / "details.jsonl").read_text().splitlines()]
    assert len(rows) == 12 and all(r["correct"] for r in rows)       # 2 variants x 6, no duplicates
    assert len({(r["variant"], r["id"]) for r in rows}) == 12
    data = json.loads((run_dir / "summary.json").read_text())
    assert data["summary"]["context"]["accuracy"] == 1.0


def test_resume_refuses_a_different_model(db_path, tmp_path):
    import pytest

    run_dir = tmp_path / "run"
    run_dir.mkdir()
    (run_dir / "run.json").write_text(json.dumps(
        {"model": "groq:some-model", "variants": ["baseline"], "question_ids": ["q01"],
         "n_questions": 1, "timestamp": "x"}))
    with pytest.raises(SystemExit) as stop:
        main(["--db", str(db_path), "eval", "--provider", "oracle", "--resume", str(run_dir)])
    assert "same --provider" in str(stop.value)
