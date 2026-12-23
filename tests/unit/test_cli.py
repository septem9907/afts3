import logging
import re

import numpy as np
import pandas as pd
import pytest

from afts3 import __version__
from afts3.cli import MAX_TITLE_WIDTH, main
from afts3.integrations.pysystemtrade.runner import PstError
from afts3.risk.sizing import weight_per_contract


def test_version_flag(capsys):
    assert main(["--version"]) == 0
    assert __version__ in capsys.readouterr().out


def test_data_convert_fails_on_incomplete_source(tmp_path, capsys):
    from tests.conftest import REPO_ROOT

    src = REPO_ROOT / "tests" / "fixtures" / "csv"
    assert main(["data", "convert", "--source", str(src), "--dest", str(tmp_path)]) == 2
    assert "missing source files" in capsys.readouterr().err


def test_data_convert_subcommand_full_source(tmp_path):
    from afts3.data.convert import _plan

    src = tmp_path / "src"
    src.mkdir()
    from tests.conftest import REPO_ROOT

    fixtures = REPO_ROOT / "tests" / "fixtures" / "csv"
    for name, _, _ in _plan():
        # the 7-file fixture set is only partial; reuse a fixture of the same kind
        kind = (
            "sp500_hourly.csv"
            if name.endswith("_hourly.csv")
            else (
                "us10_carry.csv"
                if name.endswith("_carry.csv")
                else (
                    "us5.csv"
                    if name.startswith(("sp500", "eurostx", "us", "gas", "vix"))
                    and name != "us10_carry.csv"
                    else name
                )
            )
        )
        (src / name).write_bytes((fixtures / kind).read_bytes())
    out = tmp_path / "out"
    assert main(["data", "convert", "--source", str(src), "--dest", str(out)]) == 0
    assert (out / "instruments" / "catalogue.parquet").exists()


def test_chapters_id_column_fits_longest_id(capsys):
    assert main(["chapters"]) == 0
    lines = capsys.readouterr().out.splitlines()
    header, rows = lines[0], lines[1:]
    col = header.index("title")
    assert all(r[col - 2 : col] == "  " and r[col] != " " for r in rows)
    assert any(r.split()[0] == "4-handcrafting" for r in rows)


def test_chapters_long_titles_do_not_overflow(capsys, monkeypatch):
    import dataclasses

    from afts3.chapters import RECIPES

    long_title = "A recipe title that is much longer than the title column, even at 48"
    monkeypatch.setitem(
        RECIPES, "4", dataclasses.replace(RECIPES["4"], title=long_title)
    )
    assert main(["chapters"]) == 0
    lines = capsys.readouterr().out.splitlines()
    header, rows = lines[0], lines[1:]
    files_col = header.index("original files")
    assert long_title not in "\n".join(lines)
    assert any(long_title[: MAX_TITLE_WIDTH - 3] + "..." in r for r in rows)
    # real titles are printed in full, even the longest one
    assert any("Correlation and covariance estimation" in r for r in rows)
    # every row keeps the AFTS-chapter and original-files columns aligned
    assert all(
        r[files_col - 2 : files_col] == "  " and r[files_col] != " " for r in rows
    )


def test_chapters_table_prints_dash_for_no_chapter(capsys):
    assert main(["chapters"]) == 0
    rows = capsys.readouterr().out.splitlines()
    row = next(r for r in rows if r.split()[0] == "tactic4")
    assert "None" not in row and row.split()[-2] == "-"


def test_chapter_report_prints_dash_for_no_chapter(tmp_path, monkeypatch):
    seen = {}

    def fake_report(result, out, title, info, config_text=None):
        seen.update(info)
        return out / "report.md"

    monkeypatch.setattr("afts3.reporting.report.write_report", fake_report)
    monkeypatch.setattr("afts3.chapters.run_recipe", lambda rid: object())
    assert main(["chapter", "tactic4", "--out", str(tmp_path)]) == 0
    assert seen["AFTS chapter"] == "-"


def test_chapters_titles_not_truncated(capsys):
    from afts3.chapters import RECIPES

    assert main(["chapters"]) == 0
    out = capsys.readouterr().out
    assert "..." not in out
    for recipe in RECIPES.values():
        assert len(recipe.title) <= MAX_TITLE_WIDTH
        assert recipe.title in out


def test_chapter_passes_config_text_only_for_config_recipes(tmp_path, monkeypatch):
    from afts3.chapters import RECIPES

    seen = {}

    def fake_report(result, out, title, info, config_text=None):
        seen["text"] = config_text
        return out / "report.md"

    monkeypatch.setattr("afts3.reporting.report.write_report", fake_report)
    monkeypatch.setattr("afts3.chapters.run_recipe", lambda rid: object())
    with_config = next(r for r in RECIPES.values() if r.config is not None)
    assert main(["chapter", with_config.id, "--out", str(tmp_path)]) == 0
    assert seen["text"] == with_config.config.read_text()
    runner = next(r for r in RECIPES.values() if r.config is None)
    assert main(["chapter", runner.id, "--out", str(tmp_path)]) == 0
    assert seen["text"] is None


def test_pst_without_subcommand_is_a_usage_error(capsys):
    assert main(["pst"]) == 2
    assert "required" in capsys.readouterr().err


def test_cli_pst_export(tmp_path, capsys):
    from tests.conftest import REPO_ROOT

    config = REPO_ROOT / "examples" / "configs" / "ch11_trend_and_carry.yaml"
    assert main(["pst", "export", "--config", str(config), "--to", str(tmp_path)]) == 0
    assert "wrote 6 files" in capsys.readouterr().out
    assert (tmp_path / "adjusted_prices_csv" / "SP500_micro.csv").is_file()
    assert (tmp_path / "csvconfig" / "spreadcosts.csv").is_file()


def test_cli_pst_export_by_instruments_with_fx(tmp_path, capsys):
    argv = ["pst", "export", "--instruments", "US10", "--to", str(tmp_path)]
    assert main([*argv, "--fx", "EUR"]) == 0
    assert "wrote 5 files" in capsys.readouterr().out
    assert (tmp_path / "fx_prices_csv" / "EURUSD.csv").is_file()


def test_cli_pst_export_refuses_an_unknown_fx_currency_before_writing(tmp_path, capsys):
    argv = ["pst", "export", "--instruments", "US10", "--to", str(tmp_path)]
    assert main([*argv, "--fx", "XYZ"]) == 2
    assert "error:" in capsys.readouterr().err
    assert not list(tmp_path.iterdir())  # no partial output


def test_cli_pst_export_refuses_synthetic(tmp_path, capsys):
    from tests.conftest import REPO_ROOT

    config = REPO_ROOT / "examples" / "configs" / "ch30_calendar_vix.yaml"
    assert main(["pst", "export", "--config", str(config), "--to", str(tmp_path)]) == 2
    assert "VIX123" in capsys.readouterr().err
    assert not list(tmp_path.iterdir())


def test_cli_pst_export_refuses_an_empty_instrument_list(tmp_path, capsys):
    assert main(["pst", "export", "--instruments", ",", "--to", str(tmp_path)]) == 2
    assert "error:" in capsys.readouterr().err
    assert not list(tmp_path.iterdir())


def test_cli_pst_export_needs_instruments_or_config(tmp_path, capsys):
    assert main(["pst", "export", "--to", str(tmp_path)]) == 2
    assert "--instruments" in capsys.readouterr().err


def test_cli_pst_positions_needs_store_capital_and_out(capsys):
    assert main(["pst", "positions", "c.yaml"]) == 2
    err = capsys.readouterr().err
    assert "--store" in err and "--capital" in err and "--out" in err


def test_cli_pst_positions_capital_must_be_a_number(capsys):
    argv = ["pst", "positions", "c.yaml", "--store", "s", "--out", "o"]
    assert main([*argv, "--capital", "lots"]) == 2
    assert "--capital" in capsys.readouterr().err


def test_cli_pst_reconcile_needs_store_targets_strategy_and_out(capsys):
    argv = ["pst", "reconcile", "--store", "s", "--targets", "t", "--out", "o"]
    assert main(argv) == 2  # no --strategy
    assert "--strategy" in capsys.readouterr().err


PST_COMMANDS = {
    "positions": ["positions", "c.yaml", "--store", "s", "--capital", "1"],
    "reconcile": ["reconcile", "--targets", "t", "--store", "s", "--strategy", "x"],
}


def _failing_pst(monkeypatch, tmp_path, command, exc, *options):
    """Run a pst command whose first call into the package raises ``exc``."""

    def boom(*args, **kwargs):
        raise exc

    target = {
        "positions": "afts3.integrations.pysystemtrade.runner.check_pin",
        "reconcile": "afts3.integrations.pysystemtrade.reconcile._read_targets_folder",
    }[command]
    monkeypatch.setattr(target, boom)
    monkeypatch.chdir(tmp_path)
    (tmp_path / "t").mkdir(exist_ok=True)
    (tmp_path / "t" / "a.json").write_text("{}")
    out = tmp_path / "out.file"
    argv = [*options, "pst", *PST_COMMANDS[command], "--out", str(out)]
    code = main(argv)
    assert not out.exists()
    return code


@pytest.mark.parametrize("command", PST_COMMANDS)
def test_pst_unexpected_error_prints_its_traceback_then_the_error_line(
    tmp_path, capsys, monkeypatch, command
):
    exc = RuntimeError("the disk\nis gone")
    assert _failing_pst(monkeypatch, tmp_path, command, exc) == 2
    out, err = capsys.readouterr()
    assert out == ""
    assert "Traceback (most recent call last)" in err and "in boom" in err
    assert err.splitlines()[-1] == "error: the disk is gone"


@pytest.mark.parametrize("command", PST_COMMANDS)
def test_pst_unexpected_error_without_a_message_names_its_type(
    tmp_path, capsys, monkeypatch, command
):
    assert _failing_pst(monkeypatch, tmp_path, command, KeyError()) == 2
    err = capsys.readouterr().err
    assert "Traceback" in err and err.splitlines()[-1] == "error: KeyError"


@pytest.mark.parametrize("command", PST_COMMANDS)
def test_pst_broken_calculation_shows_its_traceback(
    tmp_path, capsys, monkeypatch, command
):
    # numpy and pandas raise ValueError and KeyError for a bug, as AFTS3 does to refuse
    for broken in (
        lambda: weight_per_contract(np.zeros(3), np.zeros(4), 1.0, 1.0),  # AFTS3's line
        lambda: pd.Series([1.0])["x"],  # inside pandas
    ):
        with pytest.raises((ValueError, KeyError)) as caught:
            broken()
        with monkeypatch.context() as patch:
            assert _failing_pst(patch, tmp_path, command, caught.value) == 2
        err = capsys.readouterr().err
        assert "Traceback" in err
        assert err.splitlines()[-1].startswith("error: ")


@pytest.mark.parametrize("command", PST_COMMANDS)
def test_pst_traceback_is_followed_by_the_last_afts3_line(
    tmp_path, capsys, monkeypatch, command
):
    # the hook keeps the last 20 lines, which can be pandas' alone
    assert _failing_pst(monkeypatch, tmp_path, command, RuntimeError("boom")) == 2
    where = capsys.readouterr().err.splitlines()[-2]
    pattern = {
        "positions": r"last AFTS3 line: cli\.py:\d+ in _run_pst_positions",
        "reconcile": r"last AFTS3 line: integrations/pysystemtrade/reconcile\.py:\d+ "
        r"in run_reconciliation",
    }[command]
    assert re.fullmatch(pattern, where)


@pytest.mark.parametrize("command", PST_COMMANDS)
@pytest.mark.parametrize(
    "kind",
    [
        PstError,
        FileNotFoundError,
        FileExistsError,
        IsADirectoryError,
        NotADirectoryError,
        PermissionError,
    ],
)
def test_pst_expected_error_prints_one_line(
    tmp_path, capsys, monkeypatch, command, kind
):
    assert _failing_pst(monkeypatch, tmp_path, command, kind("no such store")) == 2
    out, err = capsys.readouterr()
    assert out == "" and err == "error: no such store\n"


def _refused_pst(monkeypatch, tmp_path, command, *options):
    """Run a pst command with input that AFTS3 itself refuses."""
    monkeypatch.setattr(
        "afts3.integrations.pysystemtrade.runner.check_pin", lambda root: "f" * 40
    )
    monkeypatch.chdir(tmp_path)
    (tmp_path / "t").mkdir()
    argv = [*options, "pst", *PST_COMMANDS[command], "--out", "o"]
    if command == "positions":
        argv[argv.index("1")] = "nan"
    return main(argv)


@pytest.mark.parametrize("command", PST_COMMANDS)
def test_pst_refusal_prints_one_line_unless_verbose(
    tmp_path, capsys, monkeypatch, command
):
    message = {
        "positions": "error: --capital must be a positive number, got nan",
        "reconcile": "error: t holds no targets *.json file",
    }[command]
    with monkeypatch.context() as patch:
        assert _refused_pst(patch, tmp_path, command) == 2
    out, err = capsys.readouterr()
    assert out == "" and err == message + "\n"
    (tmp_path / "t").rmdir()
    assert _refused_pst(monkeypatch, tmp_path, command, "--verbose") == 2
    out, err = capsys.readouterr()
    assert out == "" and "Traceback (most recent call last)" in err
    assert err.splitlines()[-1] == message


def test_main_leaves_the_callers_logging_alone(capsys):
    logger = logging.getLogger("afts3")
    before = (logger.level, list(logger.handlers), logger.propagate)
    assert main(["--verbose"]) == 0
    assert (logger.level, list(logger.handlers), logger.propagate) == before
