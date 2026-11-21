"""Import-layer rules (spec section 3.3)."""

from tests.conftest import REPO_ROOT
from tests.traceability._ast_utils import afts3_imports, afts3_imports_in_source

SRC = REPO_ROOT / "src"

_ALL = {
    "constants", "instruments", "data", "analytics", "risk", "forecasts",
    "portfolio", "trading", "backtest",
}  # fmt: skip
ALLOWED: dict[str, set[str]] = {
    "constants": set(),
    "instruments": {"constants"},
    "data": {"constants", "instruments"},
    "analytics": {"constants"},
    "risk": {"constants", "analytics"},
    "forecasts": {"constants", "instruments", "analytics", "risk"},
    "portfolio": {"constants", "instruments", "analytics", "risk", "forecasts"},
    "trading": {"constants", "analytics", "risk", "forecasts", "instruments"},
    "reporting": {"constants", "analytics"},
    "backtest": _ALL - {"backtest"},
    "config": {"constants", "instruments", "forecasts", "trading", "backtest"},
    "chapters": _ALL | {"config", "reporting"},
}
ANY = "cli"


def layer_of(module: str) -> str:
    parts = module.split(".")
    return parts[1] if len(parts) > 1 else "__root__"


def violations_for(pairs) -> list[str]:
    out = []
    for mod, target in pairs:
        layer, target_layer = layer_of(mod), layer_of(target)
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
