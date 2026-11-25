# Rules for every M4 implementer (read with your brief)

Repo: `/Users/septem9907/Documents/Projects/quantdev/afts3`, branch `develop`. Read `AGENTS.md` (commands, rules)
and `/Users/septem9907/Documents/Projects/quantdev/afts3/.superpowers/sdd/plan-m4-optimisation/m4-context.md`
(measured facts about the originals, Global Constraints with the recipe table and bug-log decisions, Review Focus).

## Commits — do NOT commit
A separate agent makes commits. Do not `git add`, `git commit`, `git stash`, reset or checkout. Leave changes in
the working tree and list every created/modified file in your report (golden fixture folders included).

## Porting loop (per original file)
1. Golden harness in `tools/golden/harnesses.py` reproducing the original `__main__` (read
   `legacy/afts_original/chapterNN.py`; look at existing harnesses 4–11 and `_with_bug_004_fix` for the pattern);
   add ids to `tools/make_golden.py` `--all`; run `uv run python tools/make_golden.py <ids…>` (runs the ORIGINAL in
   a pandas-2 env from a worktree of `main`; slow — run in the foreground with a long timeout). Never edit fixtures by
   hand; never regenerate existing fixtures. Workarounds go in `WORKAROUNDS` / `meta.workarounds`.
2. Read the original; add/extend bug-log entries in `docs/bug-log.md` (summary table at the top AND a detailed
   entry, same format as existing ones) BEFORE writing the fix. Use the IDs and resolutions in m4-context.md (Task 1 writes all entries; later tasks update them).
3. TDD: failing tests → run (capture RED output) → implement → run (GREEN). Every public function: type hints +
   docstring line `AFTS: chNN · original: chapterNN.<function>` (or `AFTS: new`). Modules derived from original
   code start with the exact GPL notice (see AGENTS.md).
4. Recipe: YAML in `examples/configs/` + entry in `afts3.chapters` `_CONFIGS` (or a runner); regression test in
   `tests/regression/test_recipes_ch25.py` (pattern of `test_recipes_ch12_24.py`).
5. Chapter map `docs/chapter-map.md`: a row for every top-level `def`/`class` of the original (vocabulary in the
   file); remove the file from "Not yet ported". `tests/traceability` enforces it.

## Engine contract (M3, committed; details in the code)
- Stages in `afts3.backtest.engine`: `prepare_inputs` (only repository read), `build_universe`, `compute_forecasts`,
  `compute_positions`, `manage_positions(config, inputs, positions)`, `compute_returns`; `run_backtest` composes them.
- Positions live on each instrument's own working index (price dates, or price ∪ carry dates when carry is loaded);
  `dynamic_optimisation` positions live on the common index (plan Task 3).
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
decision in m4-context.md turns out wrong on evidence, stop and report BLOCKED / NEEDS_CONTEXT / DONE_WITH_CONCERNS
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
process behind. Tracked documents must never point to files in `.superpowers/` (git-ignored).
