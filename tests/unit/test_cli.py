from afts3 import __version__
from afts3.cli import main


def test_version_flag(capsys):
    assert main(["--version"]) == 0
    assert __version__ in capsys.readouterr().out


def test_data_convert_subcommand(tmp_path):
    from tests.conftest import REPO_ROOT

    src = REPO_ROOT / "tests" / "fixtures" / "csv"
    assert main(["data", "convert", "--source", str(src), "--dest", str(tmp_path)]) == 0
    assert (tmp_path / "instruments" / "catalogue.parquet").exists()
