# Rules for every M3 implementer (read with your brief)

Repo: `/Users/septem9907/Documents/Projects/quantdev/afts3`, branch `develop`. Read `AGENTS.md` (commands, rules)
and `/Users/septem9907/Documents/Projects/quantdev/afts3/.superpowers/sdd/plan-m3-forecasts/m3-context.md`
(the plan's binding decision, Global Constraints with the recipe table and bug-log decisions, Review Focus).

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
   entry, same format as existing ones) BEFORE writing the fix. Use the IDs and resolutions in m3-context.md.
3. TDD: failing tests → run (capture RED output) → implement → run (GREEN). Every public function: type hints +
   docstring line `AFTS: chNN · original: chapterNN.<function>` (or `AFTS: new`). Modules derived from original
   code start with the exact GPL notice (see AGENTS.md).
4. Recipe: YAML in `examples/configs/` + entry in `afts3.chapters` `_CONFIGS` (or a runner); regression test in
   `tests/regression/test_recipes_ch12_24.py` (pattern of `test_recipes_ch01_11.py`).
5. Chapter map `docs/chapter-map.md`: a row for every top-level `def`/`class` of the original (vocabulary in the
   file); remove the file from "Not yet ported". `tests/traceability` enforces it.

## Engine / registry contract (Task 1, committed)
- `register(name, needs=("carry", "universe"), choices={...})`; `RuleEntry.needs: frozenset`.
- `RuleInputs(adjusted_price, current_price, vol, carry=None, instrument=None, code=None, universe=None)`;
  `Universe(members: Mapping[str, RuleInputs], asset_classes: Mapping[str, str])`, `peers(code)` (incl. code,
  members order). Universe members have `universe=None`.
- A rule returns its scaled per-rule forecast (capped where the original caps at rule level); forecast scalars are
  `scalar: float | None = None` parameters unless the brief says otherwise.
- Engine stages in `afts3.backtest.engine`: `prepare_inputs`, `build_universe`, `compute_forecasts`,
  `compute_positions`, `manage_positions`, `compute_returns`; `run_backtest` composes them. A forecast whose index
  differs from the instrument's working index (price dates, or price ∪ carry dates when carry is loaded) is aligned
  with `align_to_index` (forward-fills interior NaNs too); a forecast on the working index is used as is. If a
  golden proves the original aligns differently, adjust minimally and say so in the report (it is an engine
  contract change — flag it as a concern).
- Configs: `config.with_updates(...)`, never `model_copy(update=...)`.

## Verification before reporting
`uv run pytest -q`, `uv run pytest -m regression -q`, `uv run ruff check src tests tools`,
`uv run black --check src tests tools`, `uv run isort --check-only src tests tools` — all green, output pristine.

## No subagents
Do all the work yourself; never spawn subagents or reviewers.

## When stuck
If the original cannot be reproduced, a golden disagrees with the port in a way no bug-log entry explains, or a
decision in m3-context.md turns out wrong on evidence, stop and report BLOCKED / NEEDS_CONTEXT / DONE_WITH_CONCERNS
with specifics (numbers, file:line). Do not silently loosen tolerances or change fixtures.

## Report
Full report to the report path given in your dispatch: what you implemented; TDD evidence (RED command + failing
output, GREEN command + passing output); golden ids generated; bug-log decisions with numbers (Sharpe original vs
port where results differ; scale-test numbers where required); full-suite/regression/linter results; exact list
of files changed/created; self-review; concerns. Then reply ONLY (under 15 lines): Status
(DONE | DONE_WITH_CONCERNS | BLOCKED | NEEDS_CONTEXT), file count + report path, one-line test summary, concerns,
proposed commit subject.
