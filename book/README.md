# The AFTS3 Book

Hands-on Jupyter notebooks that walk you through the ideas and code of Robert Carver's
*Advanced Futures Trading Strategies*, using the `afts3` Python package. You do not need
to be a programmer or a quant: each notebook explains the idea first, then lets you build
it yourself.

## Getting started

From the repository root:

```bash
uv sync
uv run jupyter lab
```

Then open any notebook in the `book/` folder.

## Notebook naming

Notebooks are flat in `book/` and named `PP_N_slug`, for example
`01_4_variable_volatility`. `PP` is the part, `N` the notebook within it, and the slug says
what it is about. Solutions live in `book/solutions/` as `PP_N_slug_solution`.

## How exercises and checks work

In the "Build it yourself" section an exercise cell sets an answer variable to `None`
with a `# TODO` comment. Replace `None` with your answer, then run the check cell below it:

- `✅ name correct` - you got it.
- `⏳ name not attempted yet` - you have not filled it in yet (the notebook still runs).
- an `AssertionError` - not quite; the message shows what you got and what was expected.

Stuck? Peek at the matching notebook in `book/solutions/`.

## Running everything

```bash
uv run pytest --nbmake book book/solutions
```

## Notebooks and `.py` files (jupytext)

Every `.ipynb` is paired with a `.py` file in the `py:percent` format (see
`jupytext.toml`). The `.py` file is easy to diff and review; the `.ipynb` is what you open
in Jupyter. Edit either one and run `uv run jupytext --sync book/<name>.py` to update the
other. Notebooks are committed **without outputs**, so run them yourself to see the results.

## Index

| # | Notebook | AFTS chapters | Original file(s) |
|---|----------|---------------|------------------|
| **Part 0** | **Before you start** | | |
| 00.1 | [How to use this book](00_1_how_to_use_this_book.ipynb) | — | — |
| 00.2 | [Futures 101](00_2_futures_101.ipynb) | — | original CSVs (full set on branch `main`; 30-row excerpts in `tests/fixtures/csv/`) |
| 00.3 | [A tour of the AFTS3 data](00_3_data_tour.ipynb) | — | original CSVs (full set on branch `main`; 30-row excerpts in `tests/fixtures/csv/`) |
| 00.4 | [Honest expectations](00_4_honest_expectations.ipynb) | — | — |

_Rows are added here as notebooks are written._
