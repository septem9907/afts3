"""Import-layer rules (spec section 3.3)."""

from tests.conftest import REPO_ROOT
from tests.traceability._ast_utils import afts3_imports, afts3_imports_in_source

SRC = REPO_ROOT / "src"

_ALL = {
    "constants", "instruments", "data", "analytics", "risk", "forecasts",
    "portfolio", "trading", "backtest", "timeseries",
}  # fmt: skip
ALLOWED: dict[str, set[str]] = {
    "constants": set(),
    "log": set(),
    "timeseries": {"constants"},
    "instruments": {"constants", "timeseries"},
    "data": {"constants", "instruments", "timeseries"},
    "analytics": {"constants", "timeseries"},
    "risk": {"constants", "analytics", "timeseries"},
    "forecasts": {"constants", "instruments", "analytics", "risk", "timeseries"},
    "portfolio": {
        "constants", "instruments", "analytics", "risk", "forecasts", "timeseries",
    },
    "trading": {
        "constants", "analytics", "risk", "forecasts", "instruments", "timeseries",
    },
    "reporting": {"constants", "analytics", "timeseries"},
    # engine takes a StrategyConfig (Task 6), so backtest may import config.models
    "backtest": (_ALL - {"backtest"}) | {"config", "log"},
    "config": {"constants", "instruments", "forecasts", "trading", "timeseries"},
    "chapters": _ALL | {"config", "reporting"},
    # answer checks and plot style for the notebooks; nothing in the package imports it
    "book": set(),
    # edge package: may read the core and the Parquet repository, nothing imports it
    "integrations": _ALL | {"config"},
}  # fmt: skip
PARQUET = "afts3.data.parquet"
PARQUET_USERS = {"chapters", "cli", "integrations"}
ANY = "cli"


def layer_of(module: str) -> str:
    parts = module.split(".")
    return parts[1] if len(parts) > 1 else "__root__"


def violations_for(pairs) -> list[str]:
    out = []
    for mod, target in pairs:
        layer, target_layer = layer_of(mod), layer_of(target)
        if (
            (target == PARQUET or target.startswith(PARQUET + "."))
            and mod != PARQUET
            and layer not in PARQUET_USERS
        ):
            out.append(
                f"{mod} ({layer}) imports {target}: "
                "only chapters, cli and integrations may"
            )
            continue
        if layer in (ANY, "__root__") or target_layer == "__root__":
            continue
        if target_layer == layer:
            continue
        if layer not in ALLOWED:
            out.append(f"{mod}: unknown layer {layer!r}")
        elif target_layer not in ALLOWED[layer]:
            out.append(f"{mod} ({layer}) imports {target} ({target_layer})")
    return out


def test_import_layers():
    assert violations_for(afts3_imports(SRC)) == []


def test_layer_check_detects_violation():
    src = (
        "from afts3.forecasts import rules\n"
        "import afts3.data.schemas\n"
        "from ..risk import x\n"
    )
    found = afts3_imports_in_source("afts3.analytics.foo", src)
    assert set(found) == {"afts3.forecasts", "afts3.data.schemas", "afts3.risk"}
    pairs = [("afts3.analytics.foo", t) for t in found]
    assert len(violations_for(pairs)) == 3
    assert violations_for([("afts3.cli", "afts3.backtest.engine")]) == []
    assert violations_for([("afts3.risk.vol", "afts3.analytics.x")]) == []


def test_every_existing_module_has_known_layer():
    from tests.traceability._ast_utils import iter_modules

    unknown = {
        layer_of(m)
        for m, _ in iter_modules(SRC)
        if layer_of(m) not in ALLOWED and layer_of(m) not in (ANY, "__root__")
    }
    assert unknown == set()


def test_only_chapters_cli_and_integrations_import_parquet():
    pairs = [
        ("afts3.backtest.engine", "afts3.data.parquet"),
        ("afts3.data.repository", "afts3.data.parquet"),
        ("afts3.reporting.plots", "afts3.data.parquet"),
    ]
    assert len(violations_for(pairs)) == 3
    assert violations_for([("afts3.chapters.ch04", "afts3.data.parquet")]) == []
    assert violations_for([("afts3.cli", "afts3.data.parquet")]) == []
    repository = "afts3.integrations.pysystemtrade.repository"
    assert violations_for([(repository, "afts3.data.parquet")]) == []
    src = "from afts3.data.parquet import ParquetRepository\n"
    found = afts3_imports_in_source("afts3.risk.vol", src)
    assert len(violations_for([("afts3.risk.vol", t) for t in found])) == 1


def test_integrations_layer_rules():
    pst = "afts3.integrations.pysystemtrade"
    violating = [
        ("afts3.backtest.engine", pst),
        ("afts3.data.parquet", pst + ".repository"),
        (pst + ".x", "afts3.reporting.report"),
        (pst + ".x", "afts3.chapters"),
    ]
    for pair in violating:
        assert len(violations_for([pair])) == 1, pair
    allowed = [
        (pst + ".repository", "afts3.data.parquet"),
        (pst + ".x", "afts3.config.models"),
        ("afts3.cli", pst),
    ]
    for pair in allowed:
        assert violations_for([pair]) == [], pair


def test_no_core_layer_may_import_integrations():
    offenders = [
        layer
        for layer, allowed in ALLOWED.items()
        if layer != "integrations" and "integrations" in allowed
    ]
    assert offenders == []
    assert "integrations" in ALLOWED
