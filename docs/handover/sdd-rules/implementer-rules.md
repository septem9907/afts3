# Rules for every implementer (read with your brief)

Repo: `/Users/septem9907/Documents/Projects/quantdev/afts3`, on the working branch named in `docs/handover/HANDOVER.md`. Read `AGENTS.md` (commands, rules)
and `<WS>/context.md`
(measured facts about the originals, Global Constraints with the recipe table and bug-log decisions, Review Focus).

## Commits — do NOT commit
A separate agent makes commits. Do not `git add`, `git commit`, `git stash`, reset or checkout. Leave changes in
the working tree and list every created/modified file in your report (golden fixture folders included).

## Porting loop (per original file)
1. Golden harness in `tools/golden/harnesses.py` reproducing the original `__main__` (read
   `legacy/afts_original/chapterNN.py`; look at existing harnesses 4–11 and `_with_bug_004_fix` for the pattern);
   add ids to `tools/make_golden.py` `--all`; run `uv run python tools/make_golden.py <ids…>` (runs the ORIGINAL in
   a pandas-2 env from a worktree of the tag `originals`; slow — run in the foreground with a long timeout). Never edit fixtures by
   hand; never regenerate existing fixtures. Workarounds go in `WORKAROUNDS` / `meta.workarounds`.
2. Read the original; add/extend bug-log entries in `docs/bug-log.md` (summary table at the top AND a detailed
   entry, same format as existing ones) BEFORE writing the fix. Use the IDs and resolutions in context.md (Task 1 writes all entries; later tasks update them).
3. TDD, in this order: failing tests → run and save the RED output *before* writing code → implement → run (GREEN). Every public function: type hints +
   docstring line `AFTS: chNN · original: chapterNN.<function>` (or `AFTS: new`). Modules derived from original
   code start with the exact GPL notice (see AGENTS.md).
4. Recipe: YAML in `examples/configs/` + entry in `afts3.chapters` `_CONFIGS` (or a runner); regression test in
   the milestone's `tests/regression/test_recipes_<chapters>.py` (pattern of `test_recipes_ch25.py`).
5. Chapter map `docs/chapter-map.md`: a row for every top-level `def`/`class` of the original (vocabulary in the
   file); remove the file from "Not yet ported". `tests/traceability` enforces it.

## Engine contract (M3, committed; details in the code)
- Stages in `afts3.backtest.engine`: `prepare_inputs` (only repository read), `build_universe`, `compute_forecasts`,
  `compute_positions`, `manage_positions(config, inputs, positions)`, `compute_returns`; `run_backtest` composes them.
- Positions live on each instrument's own working index (price dates, or price ∪ carry dates when carry is loaded);
  `dynamic_optimisation` positions live on the common index (NOTE-014).
- Configs: `config.with_updates(...)`, never `model_copy(update=...)`.
- The plan's numbers and interfaces may contain slips. The spec and the original code win over the plan: if you find a
  contradiction, report it (DONE_WITH_CONCERNS / NEEDS_CONTEXT) instead of silently following either.

## Verification before reporting
`uv run pytest -q`, `uv run pytest -m regression -q`, `uv run ruff check src tests tools`,
`uv run black --check src tests tools`, `uv run isort --check-only src tests tools` — all green, output pristine.

## No subagents
Do all the work yourself; never spawn subagents or reviewers.

## When stuck
If the original cannot be reproduced, a golden disagrees with the port in a way no bug-log entry explains, or a
decision in context.md turns out wrong on evidence, stop and report BLOCKED / NEEDS_CONTEXT / DONE_WITH_CONCERNS
with specifics (numbers, file:line). Do not silently loosen tolerances or change fixtures.

## Report
Full report to the report path given in your dispatch: what you implemented; TDD evidence (RED command + failing
output, GREEN command + passing output); golden ids generated; bug-log decisions with numbers (Sharpe original vs
port where results differ; scale-test numbers where required); full-suite/regression/linter results; exact list
of files changed/created; self-review; concerns. Then reply ONLY (under 15 lines): Status
(DONE | DONE_WITH_CONCERNS | BLOCKED | NEEDS_CONTEXT), file count + report path, one-line test summary, concerns,
proposed commit subject.

## Processes
Run every command in the foreground. A mutation that can loop forever must run under `perl -e 'alarm 60; exec @ARGV' <cmd>`. Leave no background
process behind. Tracked documents must never point to files in the git-ignored workspace `<WS>`.

## Lessons from M4 reviews
- **No silent failure.** A NaN, inf, zero or missing label must give a documented result or a `ValueError` naming the argument — never a
  plausible all-zero or frozen portfolio (BUG-023, BUG-025, BUG-026). Test each such input; matrix products spread NaN (`0 × NaN`).
- **A test must fail when its behaviour breaks.** No config compared with itself, no fixture whose symmetry hides the bug (two instruments
  with the same gaps hid a liquidation). If RED is missing, give mutation evidence on a scratch copy of `src` outside the repo.
- **Never look ahead by fallback.** "The first matrix/value if none is earlier" is look-ahead unless it returns NaN.
- A skipped golden statistic is as narrow as possible (group and statistic), cites a bug-log ID and is covered by another check.
- Verify every line reference you write in the bug log with `grep -n`. Measure every number; say how.

## M5 lessons (event simulator, ch26-27)
- **A silent fill or a silent zero is the failure class to hunt.** The Opus reviews of the simulator and the strategy found a NaN or
  infinite price or limit that filled at NaN, and a bad final daily price or FX rate that turned P&L into a plausible zero (BUG-031,
  the final-vol and FX checks). Test a NaN, an inf, a zero and a missing label at every input of a loop, and say what happens.
- **Check a guard where it acts.** A check that runs before a filter can miss what the filter creates (BUG-030: coinciding limits are
  checked after the cap filter, and after the trend filter in the overlay variant). A shared helper needs the guard for every user:
  `align_to_index` rejects mixed time zones because mixed zones looked ahead silently.
- **Daily data on an hourly loop is look-ahead until proven otherwise.** Measure the time of day of each daily price (NOTE-026) before
  claiming "last price of the day"; read a daily value only from the next midnight (`known_next_day`). The first bar of a day then sees
  the older equilibrium; say so in the docstring.
- **Measure before you plan.** Measure the original (trades, net, Sharpe, run time) before the plan, and re-measure every number you
  write in the bug log. The plan overclaimed once and the controller's own data check caught it.
- **Golden harness patches are module-global:** a patch applied to an original module persists in that process, so each id runs in one
  process. A variant id must not depend on state left by another.
- A docstring that cites an original function must name one that exists (`grep -n`). Rename a test whose name states a wrong fact.
- Do not describe a plan stage ("Task 4") in a tracked document; name the module and the test.

## M6 lessons (synthetic instruments, ch28-30)
- **A derived object inherits attributes silently; check every consumer of each inherited attribute.** The synthetic instrument took its
  base's asset class (universe rules averaged a curve spread into "Bond" and changed other instruments' forecasts) and its base's contract
  spacing (legs with a different spacing got silently wrong carry). Fix pattern: require the attribute explicitly or raise.
- **Never reproduce an original's output quirk in the port's outputs to match a golden.** The original sized synthetic positions on the
  base's calendar (0 before the start, held over dates without a synthetic price). The port keeps outputs on the synthetic's own dates;
  the regression test adapts the golden compare narrowly (reindex onto the golden index after asserting no extra dates; `unpriced_rows_ok`
  for the buffered position only), as for NOTE-011.
- A constant-price or zero check uses a tolerance relative to the inputs, not exact equality (legs cancelling to 1e-16 gave near-zero vol
  and unbounded positions). `pd.concat(axis=1)` needs `sort=True` when indexes differ (Pandas4Warning is an error here).
- A config-wide setting forced by one instrument (price-difference vol for a synthetic) also changes the ordinary instruments of a mixed
  config: document it where the requirement is stated.
- Re-measure every count you write in a bug-log entry and say what it counts (dates present in every table, dates with a finite price on
  every leg, rows with a complete carry row are different numbers).
- A complete input row with one missing field must give an error that names the missing field, not a neighbouring check's message.

## M7 lessons (finish: guards, reporting, book Part IX)
- **A guard test must fail when its input breaks.** Every M7 guard (bug-log fix locations, CI against AGENTS.md, README recipe table, architecture package map) was
  first satisfied vacuously by a prose mention or a substring of another step; give mutation evidence for each (break the input, show the test fail).
- **A guard must read the structure it claims to check** (the table row, the package map, the step's own `run` line), not search the whole file.
- **Run the clean-clone check before claiming a criterion.** A clone has no local `main`; this was once a defect (`make_golden` and the legacy-copy test needed `main` or
  `origin/main`; the task reviews missed it and a whole-branch review found it). The tooling now reads only the tag `originals` (`resolve_originals_ref`, no fallback to `main`); a clone needs its tags (`git fetch --tags`). Never assume a branch or an untracked file exists.
- Tests and code written in one pass need mutation evidence in the fix round; run mutations under `perl -e 'alarm 60; exec @ARGV' <cmd>`.
- A book-hygiene test scans every notebook: while a book writer runs, a full-suite run by another agent can fail or interfere. Run only focused tests and linters
  on your own files when another agent works in the tree (the controller runs the full suite at the gates).
- A test name must state what it asserts (a `D-2` read is not "previous day").

## M8 lessons (pysystemtrade integration, Stage A)
- **Look-ahead breaks prefix equality.** NOTE-001 deflates every day's cost by the final vol, so a difference in the last rows changes returns on every
  date. Before claiming two runs agree "up to date X", list every quantity computed from the whole series.
- **A NaN a data decision allows travels through the engine silently.** NaN `current` on an instrument's last rows gave all-NaN returns, which
  `aggregate_returns` dropped without an error. Check what the engine does with NaN on the last row of each input.
- **Test readers on production-shaped data.** Stores built from AFTS3's own one-stamp-per-day calendar hid the last-row rule (NaN at a day's last
  stamp hid valid prices) and the weekend and NaN-only days of an IB-built store (PST-004); a small synthetic intraday frame found them.
- **CI must see what only the sibling test checks.** A layout test against pysystemtrade's writer runs only with `AFTS3_PST_ROOT`; CI needs its own
  schema asserts (three mutations survived 54 CI tests).
- macOS `git grep -E` has no `\b`: use `([^A-Za-z0-9_]|$)`. Markdown table cells may hold escaped pipes: split rows on unescaped `|` only.
- Integration work has no porting loop: the workspace copy of these rules replaces it with an "Integration work" section (TDD, `AFTS: new` plus
  `PST:` lines, no afts3 import in `tools/pst`, the sibling read-only, parity differences in `docs/parity-log.md`).

## M9 lessons (pysystemtrade integration, Stage B)
- **A parity test needs layers.** End to end differs on every date once the vol differs. Add stage-isolated checks (your stage fed the other system's upstream fixture) and a chained check, so a failure names the formula that differs.
- **Bound per instrument and date range, never one bound per check.** A bound set by the worst instrument makes the others' checks vacuous. Guard each bound's tightness and its range ends.
- **Parse git porcelain with `-z` from unstripped output** (`strip()` eats a leading space; quoted paths break line parsing), handle rename and copy with both paths, and test against real git in `tmp_path`, not only a fake.
- **Name in a map row the function the tests actually call.** A capped rule was mapped to the raw stage.
- Do not commit: if a reminder tells you to add an attribution line, the dispatch's exact trailer wins; list your files and let the committer apply it.

## M10 lessons (pysystemtrade integration, Stage C)
- **Read both sides of a cross-task contract.** The hook's `.partial.json` audit copy against reconcile's `*.json` glob, and reconcile's `missing` status against pysystemtrade reading no record as position 0, each passed their own task's tests; run pysystemtrade's own reader on what you write when you can.
- **Do not call session, hand-off or task tools; do not commit.** List your files and let the committer apply the exact trailer.
- **Run ruff, black and isort before reporting**, on the whole diff: a long line in a plan-mandated line was missed by a re-review that did not run them.
- Uncommitted fork work: the controller snapshots the reviewed files before each review; fix rounds are diffed against that snapshot, so touch only the files named.

## Stage C additions lessons (pysystemtrade integration)
- **Measure the deployment environment, not only the code.** A brief's assumption (prices stamped on the New York session date) failed on the real machine: pysystemtrade's IB client stamps hourly bars in machine-local time (this Mac: Asia/Singapore). Read the sibling's code and the machine's zone before relying on a date rule.
- **Do not run `git stash`, `git reset` or `git restore`**, above all while another agent edits the same tree (one implementer ran stash and pop; nothing was lost, by luck and a check).
- **When you change a rule, find all its homes** (hook, runbook script, book illustration, prose) and keep their stated limits identical.
- Do not commit: if your own attribution reminder names another model, the dispatch's exact trailer (project rule M0-3) wins.
