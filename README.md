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

## Documentation

- Intent: [docs/intent/intent-afts3.md](docs/intent/intent-afts3.md)
- Spec: [docs/spec/spec-afts3.md](docs/spec/spec-afts3.md)
- Roadmap: [docs/plan/plan-afts3.md](docs/plan/plan-afts3.md)
- Book: `book/` (notebooks; execute with `uv run pytest --nbmake book book/solutions`)

## Licence and data provenance

The code is licensed under GPL-3.0 (see [LICENSE](LICENSE)). The CSV price and carry data
came from the code site of the AFTS book; the licence of that data is not stated. Until the
data's licence is confirmed, keep this repository private (spec section 13, C1).
