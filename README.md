# AFTS3

AFTS3 is a refactor of Robert Carver's *Advanced Futures Trading Strategies* example code
into an installable Python package (`afts3`) and a Jupyter "book" that walks through the
chapters with runnable notebooks. It targets Python 3.12+ and pandas 3.

## Quick start

```
uv sync
uv run pytest -q
uv run afts3 --version
```

## Command line

```
uv run afts3 chapters                     # list the recipes: 1-11, correlation,
                                          # 4-handcrafting, 4-selection
uv run afts3 chapter 10 --out outputs/c10 # run a recipe and write report.md + charts
uv run afts3 backtest examples/configs/ch11_trend_and_carry.yaml
```

`afts3 backtest` runs a YAML strategy config. `examples/configs/` holds one per chapter
(`ch04_portfolio_buy_and_hold.yaml` to `ch11_trend_and_carry.yaml`); copy one to start your
own. Invalid configs (an unknown rule, `fast_span: 12`, `risk_target: 20` instead of `0.2`)
are rejected with an `error:` message and exit code 2.

In Python, load a config with `afts3.config.models.load_config` and change it with
`config.with_updates(...)`, which merges nested sections and re-validates (pydantic's
`model_copy(update=...)` does not validate):

```python
gross = config.with_updates(costs_enabled=False)
unbuffered = config.with_updates(position_management={"method": "none"})
```

## Tests and golden masters

```
uv run pytest -q                            # unit, traceability, regression, integration
uv run pytest -m regression -q              # all 14 recipes and variants vs the originals
uv run pytest --nbmake book book/solutions  # execute the book
```

The regression tests compare each recipe with golden-master fixtures in
`tests/fixtures/golden/<id>/`, produced by running the original scripts from branch `main`
under pandas 2: `uv run python tools/make_golden.py 10 11` (or `--all`). A variant id such
as `10@BUG-004` runs the original with only that bug fixed (the M2 recipes
`correlation`, `4-handcrafting` and `4-selection` come from `afts3.portfolio`); the bug log
([docs/bug-log.md](docs/bug-log.md)) records every deviation from the original.

## Adding a forecast rule

Rules live in `src/afts3/forecasts/rules/` and register themselves with a decorator. The
function takes a `RuleInputs` plus keyword parameters (with type hints) and returns a
capped forecast; its docstring needs an `AFTS:` line (`AFTS: new` or the original
function):

```python
import pandas as pd

from afts3.forecasts.registry import RuleInputs, register
from afts3.forecasts.scaling import cap

@register("breakout", choices={"horizon": [10, 20, 40]})
def breakout_forecast(inputs: RuleInputs, horizon: int = 20) -> pd.Series:
    """Scaled and capped breakout forecast.

    AFTS: new
    """
    ...
    return cap(scaled)
```

Pass `needs_carry=True` if the rule reads `inputs.carry`. Configs then refer to it as
`{rule: breakout, horizon: 20}`; parameter names, types and `choices` are checked when the
config is loaded. Import the module in `src/afts3/forecasts/rules/__init__.py` so it is
registered.

## Documentation

- Intent: [docs/intent/intent-afts3.md](docs/intent/intent-afts3.md)
- Spec: [docs/spec/spec-afts3.md](docs/spec/spec-afts3.md)
- Roadmap: [docs/plan/plan-afts3.md](docs/plan/plan-afts3.md)
- Bug log: [docs/bug-log.md](docs/bug-log.md); chapter map (original function to new
  location): [docs/chapter-map.md](docs/chapter-map.md)
- Book: `book/` (notebooks; execute with `uv run pytest --nbmake book book/solutions`)

## Licence and data provenance

The code is licensed under GPL-3.0 (see [LICENSE](LICENSE)). The CSV price and carry data
came from the code site of the AFTS book; the licence of that data is not stated. Until the
data's licence is confirmed, keep this repository private (spec section 13, C1).
