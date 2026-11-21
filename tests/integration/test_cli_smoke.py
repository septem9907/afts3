import pytest

from afts3.cli import main


@pytest.mark.integration
def test_chapters_lists_ids(capsys):
    assert main(["chapters"]) == 0
    out = capsys.readouterr().out
    assert all(f" {i} " in out for i in ["1", "4", "11"]) and "chapter11.py" in out


@pytest.mark.integration
def test_chapter_writes_report(tmp_path):
    assert main(["chapter", "11", "--out", str(tmp_path)]) == 0
    names = {p.name for p in tmp_path.iterdir()}
    assert {"report.md", "equity.png", "drawdown.png", "returns.parquet"} <= names
    assert "sharpe_ratio" in (tmp_path / "report.md").read_text()


@pytest.mark.integration
def test_backtest_from_config(tmp_path):
    cfg = "examples/configs/ch09_multiple_trend.yaml"
    assert main(["backtest", cfg, "--out", str(tmp_path)]) == 0
    assert (tmp_path / "report.md").exists()


@pytest.mark.integration
def test_unknown_chapter_id(capsys):
    assert main(["chapter", "99"]) == 2
    assert "valid ids" in capsys.readouterr().err


@pytest.mark.integration
def test_missing_config(tmp_path, capsys):
    assert main(["backtest", str(tmp_path / "nope.yaml")]) == 2
    assert "error" in capsys.readouterr().err
