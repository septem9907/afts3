# AFTS3

AFTS3 is a refactor of Robert Carver's *Advanced Futures Trading Strategies* example code
into an installable Python package (`afts3`) and a Jupyter "book" that walks through the
chapters with runnable notebooks. It targets Python 3.12+ and pandas 3. Every chapter
script of the original (chapters 1 to 30 and the helper scripts) runs as a *recipe* that
is tested against the original's output; the bug log records each deliberate difference.

## Quick start

```
uv sync
uv run pytest -q
uv run afts3 --version
uv run afts3 chapter 11 --out outputs/c11   # run chapter 11, write a report
```

Run everything from a checkout of this repository (see Limitations).

## Command line

```
uv run afts3 chapters                     # list the recipes (the live list)
uv run afts3 chapter 10 --out outputs/c10 # run a recipe and write report.md + charts
uv run afts3 backtest examples/configs/ch11_trend_and_carry.yaml --out outputs/mine
uv run afts3 data convert --source <csv folder> --dest <parquet folder>
```

`afts3 backtest` runs a YAML strategy config; copy one from `examples/configs/` to start
your own. Invalid configs (an unknown rule, `fast_span: 12`, `risk_target: 20` instead of
`0.2`) are rejected with an `error:` message and exit code 2.

### Recipes

`afts3 chapters` prints the live list; this table was generated from it. A recipe either
runs from a YAML config in `examples/configs/` or is a Python runner in
`src/afts3/chapters.py` (some runners read configs themselves). Ids with a suffix are
variants (`25-costs-buffering`) or tools of a chapter (`4-handcrafting`); `correlation`
and `tactic4` are standalone originals.

| Id | Title | AFTS chapter | Config or runner |
|---|---|---|---|
| `1` | Buy and hold one contract | 1 | runner |
| `2` | Fixed risk position sizing | 2 | runner |
| `3` | Variable risk position sizing | 3 | runner |
| `4` | Portfolio buy and hold | 4 | config: `ch04_portfolio_buy_and_hold.yaml` |
| `4-handcrafting` | Handcrafted portfolio weights | 4 | runner |
| `4-selection` | Static instrument selection | 4 | runner |
| `5` | Long-only trend filter | 5 | config: `ch05_trend_filter_long_only.yaml` |
| `6` | Long-short trend filter | 6 | config: `ch06_trend_filter_long_short.yaml` |
| `7` | Trend forecast | 7 | config: `ch07_trend_forecast.yaml` |
| `8` | Fast trend with buffering | 8 | config: `ch08_fast_trend_buffering.yaml` |
| `9` | Multiple trend rules | 9 | config: `ch09_multiple_trend.yaml` |
| `10` | Carry | 10 | config: `ch10_carry.yaml` |
| `11` | Trend and carry | 11 | config: `ch11_trend_and_carry.yaml` |
| `12` | Adjusted trend | 12 | config: `ch12_adjusted_trend.yaml` |
| `13` | Volatility regime | 13 | config: `ch13_vol_regime.yaml` |
| `14` | Spot trend | 14 | config: `ch14_spot_trend.yaml` |
| `15` | Seasonally adjusted carry | 15 | runner |
| `16` | Dynamic strategy allocation | 16 | runner, reads `ch16_trend_leg.yaml`, `ch16_carry_leg.yaml` |
| `17` | Normalised trend | 17 | config: `ch17_normalised_trend.yaml` |
| `18` | Asset class trend | 18 | config: `ch18_asset_class_trend.yaml` |
| `19` | Cross-sectional momentum | 19 | config: `ch19_cross_sectional_momentum.yaml` |
| `20` | Cross-sectional carry | 20 | config: `ch20_cross_sectional_carry.yaml` |
| `21` | Breakout | 21 | config: `ch21_breakout.yaml` |
| `22` | Value | 22 | config: `ch22_value.yaml` |
| `23` | Acceleration | 23 | config: `ch23_acceleration.yaml` |
| `24` | Skew | 24 | config: `ch24_skew.yaml` |
| `25` | Dynamic optimisation | 25 | runner, reads `ch25_dynamic_optimisation.yaml` |
| `25-costs-buffering` | Dynamic optimisation with costs and buffering | 25 | runner, reads `ch25_costs_and_buffering.yaml` |
| `26` | Fast mean reversion | 26 | runner |
| `27` | Fast mean reversion with overlays | 27 | runner |
| `28` | Relative value: bond spread | 28 | runner, reads `ch28_relative_value_bonds.yaml` |
| `29` | Relative value: bond triplet | 29 | runner, reads `ch29_triplet_bonds.yaml` |
| `30` | Calendar spread triplet: VIX | 30 | runner, reads `ch30_calendar_vix.yaml` |
| `30-spread` | Calendar spread: VIX | 30 | runner, reads `ch30_calendar_vix_spread.yaml` |
| `correlation` | Correlation and covariance estimation | 25 | runner |
| `tactic4` | Portfolio risk from covariances | - | runner, reads `tactic4.yaml` |

## Configs and `with_updates`

A strategy is a `StrategyConfig` (pydantic), loaded from YAML with
`afts3.config.models.load_config`. Change one with `config.with_updates(...)`, which merges
nested sections and re-validates (`model_copy(update=...)` does not validate):

```python
gross = config.with_updates(costs_enabled=False)
unbuffered = config.with_updates(position_management={"method": "none"})
```

Position management is `none`, `buffering` or `dynamic_optimisation`; a config may also
declare `synthetic` instruments (chapters 28 to 30). See `docs/architecture.md`.

## Reports

`afts3 chapter <id> --out DIR` and `afts3 backtest <config> --out DIR` write to `DIR`
(default `outputs/...`):

- `report.md`: the recipe info, Sample (period of the main return series), Statistics,
  Other results, Plots, Outputs (every other result as a table) and Config (the YAML).
- `equity.png`, `drawdown.png` and `returns.parquet` when the result has returns. A recipe
  without returns (for example `15`, `correlation`, `4-handcrafting`) writes tables only,
  and a re-run deletes charts left by an earlier run.

## Adding a forecast rule

Rules live in `src/afts3/forecasts/rules/` and register themselves with a decorator. The
function takes a `RuleInputs` plus keyword parameters (with type hints) and returns the
rule's forecast as the original applies it before combination: scaled, and capped at
+-20 only where the original caps at rule level (that is the rule for ported rules; a new
rule may cap at +-20 itself, as the example does). A forecast scalar is a
`scalar: float | None = None` parameter. `needs=("carry",)` (or `"universe"`) asks for
extra data; prices, volatility and the instrument are always provided. Its docstring needs
an `AFTS:` line (`AFTS: new` or the original function). A small runnable example (the
scalar here is illustrative, not calibrated):

```python
import pandas as pd

from afts3.forecasts.registry import RuleInputs, register
from afts3.forecasts.scaling import cap


@register("slow_drift", choices={"span": [16, 32, 64]})
def slow_drift(
    inputs: RuleInputs, span: int = 32, scalar: float | None = None
) -> pd.Series:
    """Smoothed daily price change in units of daily volatility, scaled and capped.

    AFTS: new
    """
    drift = inputs.adjusted_price.diff().ewm(span=span, min_periods=span).mean()
    risk_adjusted = drift / inputs.vol.daily_price_terms()
    return cap(risk_adjusted * (40.0 if scalar is None else scalar))
```

Configs then refer to it as `{rule: slow_drift, span: 32}`; parameter names, types and
`choices` are checked when the config is loaded. To ship a rule, put it in a module under
`src/afts3/forecasts/rules/` and import that module in `forecasts/rules/__init__.py` so it
registers. `tests/traceability/test_docs.py` runs this example.

## Tests and golden masters

```
uv run pytest -q                            # unit, traceability, regression, integration
uv run pytest -m regression -q              # every recipe and variant vs the originals
uv run pytest --nbmake book book/solutions  # execute the book and its solutions
```

The regression tests compare each recipe with golden-master fixtures in
`tests/fixtures/golden/<id>/`, produced by running the original scripts from the tag `originals`
under pandas 2: `uv run python tools/make_golden.py 10 11` (or `--all`). Never edit a
fixture by hand. A variant id such as `10@BUG-004` runs the original with only that bug
fixed. The traceability tests keep the chapter map, docstrings, layering and these docs in
step with the code.

## Continuous integration

`.github/workflows/ci.yml` runs the three linters (`ruff`, `black`, `isort`),
`uv run pytest -q` (on Python 3.12 and 3.13) on every push (to any branch or tag), and on pull
requests to `develop`. The book job (`uv run pytest --nbmake book book/solutions`) runs on
pull requests and on pushes to `develop`. A newer commit cancels the older run of the same
branch and event. It needs a GitHub remote to run; the same commands run locally.

## The book

`book/` holds the notebooks and `book/solutions/` their solutions. Start
with [book/README.md](book/README.md) and run `uv run jupyter lab`.

## Documentation

- Architecture: [docs/architecture.md](docs/architecture.md)
- Intent: [docs/intent/intent-afts3.md](docs/intent/intent-afts3.md)
- Spec: [docs/spec/spec-afts3.md](docs/spec/spec-afts3.md)
- Plans, one folder per intent: [docs/plan/README.md](docs/plan/README.md)
- Bug log: [docs/bug-log.md](docs/bug-log.md); chapter map (original function to new
  location): [docs/chapter-map.md](docs/chapter-map.md)
- Parity log (differences between AFTS3 and pysystemtrade): [docs/parity-log.md](docs/parity-log.md);
  pysystemtrade map (AFTS3 concept to module, class or config key):
  [docs/pysystemtrade-map.md](docs/pysystemtrade-map.md)
- Current state, next steps and working method: [docs/handover/HANDOVER.md](docs/handover/HANDOVER.md);
  numbered decisions: [docs/rulings.md](docs/rulings.md)
- Setting up Interactive Brokers for paper trading: [docs/runbooks/ib-setup.md](docs/runbooks/ib-setup.md)
- Agent guide: [AGENTS.md](AGENTS.md)

## Limitations

- **Runs from the source checkout.** The recipes read configs from `examples/configs/`
  (`CONFIG_DIR` in `afts3.chapters`) and the Parquet data from `data/`, both resolved
  relative to the checkout; set `AFTS3_DATA` to use another data folder. An installed
  wheel does not carry them.
- **Not financial advice.** This is educational code; a backtest is not a
  prediction and a strategy can lose money. Nothing here recommends a trade.
- The original examples are a teaching sample (a handful of instruments, one data
  vintage), not a research platform.

## Licence and data provenance

The code is licensed under GPL-3.0 (see [LICENSE](LICENSE)). The original scripts and the CSV
data come from Robert Carver's public [AFTS-CODE repository](https://gitfront.io/r/user-4000052/iTvUZwEUN2Ta/AFTS-CODE/), the example code of
*Advanced Futures Trading Strategies* (2022). That repository publishes the code and the CSVs
together under a single GPL-3.0 `LICENSE` and states no separate terms for the data. AFTS3
redistributes the data on the same basis: the CSVs as received in the git tag `originals`,
converted to Parquet in `data/`. The market prices themselves were not produced by this
project; if you reuse the data elsewhere, check its terms for your use. Nothing here is
financial advice.
