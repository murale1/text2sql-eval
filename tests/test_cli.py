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
