# Rules for every M3 book-notebook writer (Tasks 10–15)

Repo `/Users/septem9907/Documents/Projects/quantdev/afts3`, branch `develop`. You write two notebooks of the AFTS3
Book plus their solutions. The book is the owner's main learning tool: writing quality matters as much as code.

## Read first
- `book/README.md` (naming, exercises/checks, jupytext pairing, index table you must extend).
- Spec template: `docs/spec/spec-afts3.md` §10.1–10.2 (sections: Where this comes from · Why this matters ·
  Learning objectives & prerequisites · Intuition first · The maths, explained · Build it yourself · The library way
  · Experiment · Pitfalls · Recap, glossary terms, further reading).
- Style models (read fully before writing): `book/04_2_combining_trend_and_carry.py` and its solution
  `book/solutions/04_2_combining_trend_and_carry_solution.py`; also skim `book/03_4_forecasts_scaling_capping.py`.
- Helpers: `book/_helpers.py` (plot styling/display only — no trading logic), `book/_checks.py`
  (`check_close`, `check_true`). `tests/unit/test_book_hygiene.py` enforces book rules — read it.
- The code you teach: the relevant modules in `src/afts3/` and recipes (`afts3.chapters.run_recipe("<id>")`),
  `docs/bug-log.md` entries named in your brief (link to them by ID), `docs/chapter-map.md`.
- The original scripts in `legacy/afts_original/` for the "Where this comes from" box.

## Audience and voice
- An inexperienced retail trader learning systematic trading. Define every term on first use (and add it to
  `book/glossary.md`). Intuition before formulas; every formula explained in plain English (each symbol, why the
  step, what it means for a trader). 30–60 minutes per notebook. Clear, plain English; no hype.
- Educational only: no recommendations, no "this strategy works" claims; mention paper trading where natural.
- Honest about results: Sharpe ratios of a 2–4 instrument backtest are noisy; say so. Show costs.
- **Every number you state in prose must be computed in the notebook** (print it, then refer to it as "the output
  above"); never type a backtest number into markdown. Exception: the book's published constants (scalars, spans).
- Bugs from the original code are teaching moments: explain what went wrong, the evidence, and its effect, citing
  the bug-log ID (e.g. "BUG-020"). Do not overstate certainty for `open` entries.

## Lessons from earlier reviews (avoid these)
- **Tautological checks**: a check must not recompute exactly the expression the prompt dictates (that only
  catches typos). Check against an independent result (the library function, the recipe output, a hand value,
  a grid search) or ask a conceptual question with a known answer.
- **Typed numbers**: not even "a difference of 0.03" or "a 40-year backtest" — refer to the table/printout above or
  compute it.
- **Unsourced rationale**: when explaining *why* the original does something (a rescale, a constant), separate what
  it does (measured in the notebook) from a plausible reading; hedge the latter ("one reading is…", "the code does
  not say why") unless the code, its comments or the bug log state it.
- A golden-master number of the original script is "the original script's output (bug log)", not a published book
  figure. Avoid tradeability/advice phrasing ("a result you could have traded") — say "without look-ahead".
- Recap glossary terms must match the glossary entry names exactly.
- **Guessable checks**: a bare True/False answer is a coin flip — pair it with a number (a sign plus a magnitude
  window, or "which of these two values is larger" checked against both computed values). Check messages must not
  reveal the answer (put hints in the prose).
- Describe data-edge behaviour precisely (e.g. "rows with NaN carry" vs "rows absent from the table" behave
  differently) — verify with a toy example before writing the sentence.
- Never ask the reader to edit package code; say "in your own copy of the function".
- Keep solution notebooks' check calls (and messages) identical to the notebook's — only the answers differ.
- Quote the original's own comments when they explain a choice; never claim "the original does not explain" without
  grepping the original file.

## Mechanics
- Write the `.py` (jupytext py:percent) first, then `uv run jupytext --sync book/<name>.py` (and the same for the
  solution) to create/update the `.ipynb`. Commit-ready notebooks have no outputs (`nbstripout`-clean; jupytext
  sync produces output-free notebooks — verify with `uv run nbstripout --verify` if available, else check that no
  `"outputs": [` entries are non-empty).
- Exercises: answer variable `= None  # TODO`, followed by a check cell (`check_close` / `check_true`) that
  passes with ⏳ when None. The solution notebook is the same notebook with answers filled in (follow the style
  model's solution: it may be shorter, but every exercise answered and checked).
- Plots via matplotlib with `_helpers` styling; no `matplotlib.use`; notebooks must run headless.
- Runtime: each notebook should execute in well under a minute (reuse one `run_recipe` result; avoid re-running
  backtests in loops unless small).
- Verify: `uv run pytest --nbmake book/<nn>_*.ipynb book/solutions/<nn>_*.ipynb` (use `*.ipynb` globs, never
  `*.py`), `uv run pytest tests/unit/test_book_hygiene.py -q`.
- Update: `book/README.md` index rows (format of existing rows), `book/glossary.md` (alphabetical, existing
  format), the previous notebook's "Next" pointer (and any "coming later" mention of your notebooks elsewhere in
  `book/` — grep for it).

## Commits — do NOT commit
A separate agent commits. Leave changes in the working tree; list every created/modified file in the report.

## No subagents. If stuck (an API does not support what the notebook needs, a number contradicts the bug log),
report DONE_WITH_CONCERNS / BLOCKED with specifics — do not change `src/` code (book tasks do not modify the
package; if you think the package needs a change, report it).

## Report
Write to the report path in your dispatch: what each notebook covers (section by section, one line each), the
exercises and their checks, numbers quoted and where they are computed, files changed, nbmake/hygiene results,
self-review (audience, accuracy vs code and bug log), concerns. Reply ONLY: Status, file count + report path,
one-line test summary, concerns, proposed commit subject.
