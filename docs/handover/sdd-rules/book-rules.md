# Rules for every book-notebook writer

Repo `/Users/septem9907/Documents/Projects/quantdev/afts3`, branch `develop`. You write two notebooks of the AFTS3
Book plus their solutions. The book is the owner's main learning tool: writing quality matters as much as code.

## Read first
- `book/README.md` (naming, exercises/checks, jupytext pairing, index table you must extend).
- Spec template: `docs/spec/spec-afts3.md` §10.1–10.2 (sections: Where this comes from · Why this matters ·
  Learning objectives & prerequisites · Intuition first · The maths, explained · Build it yourself · The library way
  · Experiment · Pitfalls · Recap, glossary terms, further reading).
- Style models (read fully before writing): `book/06_3_costs_and_buffering.py` and its solution
  `book/solutions/06_3_costs_and_buffering_solution.py`; also skim `book/03_4_forecasts_scaling_capping.py`.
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

## Lessons from the M4 book reviews (avoid these too)
- **Typed numbers hide in opening paragraphs** ("Where this comes from", "Why this matters"): scan every markdown cell for digits. Data facts
  (start dates, sample lengths, run times) count; print them.
- **Explain only what you ran.** "Greedy cannot reach that combination" was false; run the algorithm before saying why it ended there.
- **Counting trades:** `diff` on a series with NaN rows misses entries or invents round trips; use `ffill().fillna(0)` first, and
  treat NaN as "not held" (`NaN != 0` is True).
- **Compare like with like:** the same sample (NOTE-017) and the same information (a lagged position against what its decision could see,
  NOTE-013). Label the column with what it compares.
- **A condition in an exercise must change the answer:** check that the unrestricted answer fails.
- A check through a function that rounds (or otherwise normalises) its input may prove only that the function rounds.
- Do not give an exercise's point away in the text before it. No advice phrasing ("the method you need").
- Search `glossary.md` before adding a term (no duplicates; alphabetical; "Next" pointers are links).
- A claim about the original ("no name", "no comment") needs a grep of the original first.
- Counts or dates in the bug log may come from another sample than yours: compute yours, and say why they differ.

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

## M5 book-review lessons (avoid these too)
- **Toy plots carry stamps.** A toy example must use stamps that show the point (a bar's own stamp, the midnight stamp of a daily row), and
  the plot must make the one-bar delay visible instead of leaving it to the prose.
- **Typed ranges are typed numbers.** "10 of 10 years", "1.36-2.27", "15-18 hours" in prose must be computed and printed in the notebook,
  with the sample named.
- **A golden comparison must assert.** Printing a recipe next to its golden proves nothing; `check_true` (or an `assert`) on the exact
  or toleranced match, and say which fixture.
- **Counts that include rows outside the sample.** A share over hourly dates after the daily file ends, or a count over days without
  data, is diluted; compare only the dates where both series exist (the "equal to the last hourly price" share: 0.849 against 0.957).
- **"Unlagged minus lagged" is not look-ahead alone:** it is look-ahead plus staleness (the lagged value is also older). Label it so
  and do not present the difference as the cost of look-ahead.
- **Hedge causal readings.** "Because" needs an experiment that changes only that factor; otherwise write "one plausible reason" and
  say what was measured. A what-if that reprices every marketable fill is not a clean split of causes.
- **Never present a fix or an overlay as making the strategy profitable;** every version loses on this data. Say losses above 100% come
  from fixed capital (NOTE-021).
- A count of "switches" or "steps" in prose must equal the list that follows it.

## M6 book lessons (avoid these too)
- Golden fixtures are read as parquet by path with a printed skip when missing (the 07.3 pattern); never `sys.path` plus `tools` imports.
- Every number in prose is computed in the notebook, including causal-sounding claims: separate what the code does (measured) from a
  plausible reason, and when you give a reason (for instance why costs are lower than the config figure), print the check that shows it.
- Hedge a comparison of two Sharpe ratios with their standard errors; never write "similar size" or "largest" without computing it.
- Say plainly that recipe 28 loses money, that the realised vol of every Part VIII recipe runs above the 0.10 target in the original too
  (unexplained), and that the config refuses percentage vol for a synthetic (show the failure with the pure functions).
- When two writers run in parallel, leave edits to shared files (README, glossary, a "Next" pointer) in a "Pending shared edits" section of
  the report; the controller or the same writer applies them after the first writer's review closes.

## Milestone additions (template: replace with the new milestone's part, APIs, recipes and bug-log entries)
- Brief: the task's brief in `<WS>` (your dispatch names the row). Bug decisions and measured facts: `<WS>/context.md`.
- Style model for this part: the previous part's last notebook and its solution; length 30-60 minutes of reading per notebook.
- Code you teach: the modules and functions this milestone adds (list them with their import paths), the recipes (`run_recipe`
  with their run times), the configs or settings objects.
- Bug log entries to cite: the IDs this milestone touches. Read each entry before writing about it; numbers in the bug log are evidence
  about the original, so compute what you state in the notebook.
- What the part must say plainly (for example: a strategy that loses money on this data, a caveat about one history).

## M7 lessons (Part IX and the exercise rework)
- **Try the naive answer to every exercise.** Reviewers found exercise answers that could be copied from a printed table just above (09.2 Ex 3 best-of-K,
  09.3 Ex 3 carry-lag table), guessed (lead_days), or that a naive solution passed (`stale_carry_codes` with a LATEST constant). Print only what the learner
  needs, and write the check so that the naive answer fails.
- **`check_close` no longer reveals the expected value** (owner decision 2026-11-27); a failure says only that the value is off (arrays: no largest-difference
  hint either, since one wrong element would then be solvable). Do not promise an expected value in the prose or the README.
- A standard error or an "exact" claim is conservative or exact only if you computed which; say "conservative" where the formula assumes more than the data do.
- A stray `# %% [markdown]` glued to prose breaks the cell split: check the `.py` source and the `.ipynb` cell list after every edit.

## M9 lessons (pysystemtrade integration, Stage B)
- A notebook that reads a parity log must follow its final entries: re-read the log and the parity tests after the last fix round and align ids, layers (end to end, stage-isolated, chained) and classes.
- Say what a check does not prove (the end-to-end layer compares only the vol; the chain stops at the buffered position) instead of calling it a full proof; do not claim what the log does not state.
- Give exercises on one shared case with the settings stated, and make the planted difference something no naive answer can read off the output above.

## M10 lessons (pysystemtrade integration, Stage C)
- **Write after the code you describe is reviewed.** Writers dispatched while a code fix round ran described the old hook (no price or config hash check; nothing refusing a dropped instrument); re-read the hook, runbook and reconcile after the last fix round, or expect the book review to re-align you.
- Say what a printed report does and does not show (reconcile reads no record as position 0 and marks it unrecorded); do not claim a check the hook does not make, and keep hook and guard code as labelled illustrations when they cannot run without IB.
- Pick exercise data so the planted difference cannot be read from the setup cell or the sweep table printed above.
