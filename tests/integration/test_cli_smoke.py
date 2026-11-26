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


def _write(tmp_path, text):
    path = tmp_path / "c.yaml"
    path.write_text(text)
    return path


_BASE = "name: t\ncapital: 1000000\nrisk_target: 0.2\n"


@pytest.mark.integration
def test_invalid_yaml(tmp_path, capsys):
    cfg = _write(tmp_path, "name: [unclosed\n")
    assert main(["backtest", str(cfg), "--out", str(tmp_path / "o")]) == 2
    assert "invalid YAML" in capsys.readouterr().err


@pytest.mark.integration
def test_validation_error_unknown_rule(tmp_path, capsys):
    cfg = _write(
        tmp_path,
        _BASE + "instruments:\n  US10: {weight: 1.0}\nrules:\n  - {rule: nope}\n",
    )
    assert main(["backtest", str(cfg), "--out", str(tmp_path / "o")]) == 2
    assert "error" in capsys.readouterr().err


@pytest.mark.integration
def test_unknown_instrument_code(tmp_path, capsys):
    cfg = _write(
        tmp_path,
        _BASE
        + "instruments:\n  NOPE: {weight: 1.0}\n"
        + "rules:\n  - {rule: ewmac, fast_span: 16}\n",
    )
    assert main(["backtest", str(cfg), "--out", str(tmp_path / "o")]) == 2
    assert "error" in capsys.readouterr().err


@pytest.mark.integration
def test_bad_fast_span_names_allowed_spans(tmp_path, capsys):
    cfg = _write(
        tmp_path,
        _BASE
        + "instruments:\n  US10: {weight: 1.0}\n"
        + "rules:\n  - {rule: ewmac, fast_span: 12}\n",
    )
    assert main(["backtest", str(cfg), "--out", str(tmp_path / "o")]) == 2
    err = capsys.readouterr().err
    assert "fast_span" in err and "[2, 4, 8, 16, 32, 64]" in err


@pytest.mark.integration
def test_risk_target_as_percent_rejected(tmp_path, capsys):
    cfg = _write(
        tmp_path,
        "name: t\ncapital: 1000000\nrisk_target: 20\n"
        + "instruments:\n  US10: {weight: 1.0}\n"
        + "rules:\n  - {rule: ewmac, fast_span: 16}\n",
    )
    assert main(["backtest", str(cfg), "--out", str(tmp_path / "o")]) == 2
    assert "risk_target is a fraction" in capsys.readouterr().err


@pytest.mark.integration
def test_report_without_returns(tmp_path):
    assert main(["chapter", "4-handcrafting", "--out", str(tmp_path)]) == 0
    text = (tmp_path / "report.md").read_text()
    assert "US10" in text and not (tmp_path / "equity.png").exists()
    assert not (tmp_path / "returns.parquet").exists()


@pytest.mark.integration
def test_chapters_lists_portfolio_recipes(capsys):
    assert main(["chapters"]) == 0
    out = capsys.readouterr().out
    assert all(i in out for i in ["correlation", "4-handcrafting", "4-selection"])


@pytest.mark.integration
def test_backtest_report_embeds_config(tmp_path):
    cfg = "examples/configs/ch11_trend_and_carry.yaml"
    assert main(["backtest", cfg, "--out", str(tmp_path)]) == 0
    text = (tmp_path / "report.md").read_text()
    config = text.split("## Config")[1]
    assert "```yaml" in config and "afts_chapter" in config
    assert "## Sample" in text and "2022-" in text
