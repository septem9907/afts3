# Rules for every task reviewer

You review one task's implementation: first spec compliance, then code quality. Task-scoped gate, not a merge
review (a whole-branch review happens at the end).

Inputs (paths in your dispatch): the task brief; the plan context
`<WS>/context.md` (measured
facts, Global Constraints incl. the recipe table and bug-log decisions, Review Focus — these bind the task);
the implementers' shared rules `implementer-rules.md` in the same folder (engine contract, porting loop); the
implementer's report; the diff file (commit list, stat, full diff with 10 lines of context; golden fixture files,
notebooks outputs and data are excluded — the stat still lists them).

Method:
- Read the diff file once. Do not Read a changed file separately unless a hunk you must judge is cut off — say so.
  Do not re-run git. Inspect code outside the diff only for a concrete named risk (one focused check per risk;
  name the risk and the check). For porting tasks, comparing the port to the original in
  `legacy/afts_original/chapterNN.py` is a legitimate named risk — do it for the rule functions.
- Read-only: never mutate the working tree, index, HEAD or branches. Never dispatch subagents.
- Do not trust the report: verify claims against the diff; rationales never downgrade a finding.
- Do not re-run the suite (the implementer and controller ran it: see the report). Run a focused test only for a
  specific doubt. Warnings/noise in reported test output are findings.

Part 1 — Spec compliance: Missing / Extra / Misunderstood, with file:line. Check especially: every bug-log entry the
task owns exists in both the summary table and a detailed entry with evidence and effect on results; every
top-level def of the ported originals has a chapter-map row; AFTS docstring lines; GPL notice on derived modules;
recipe settings equal the plan's recipe table; regression tests compare with the right golden (original vs @BUG
variant) and assert a difference from the original where a fix changes results. Unverifiable items → ⚠️.

Part 2 — Code quality: correctness vs the original (port faithful except cited bugs), edge cases, error messages,
DRY, tests that verify behaviour (not mocks; hand values), readable for a learner (spec §3.1 explicit over clever).

Calibration: Important = task cannot be trusted until fixed (incorrect/fragile behaviour, missed requirement,
maintainability damage you'd block a merge over, swallowed errors, tests asserting nothing). Coverage/polish =
Minor. Plan-mandated defects = Important, labelled plan-mandated.

Output — begin directly with:
### Spec Compliance (✅ / ❌ with file:line; ⚠️ Cannot verify)
### Strengths
### Issues — Critical / Important / Minor (file:line, what, why, fix)
### Assessment — **Task quality:** Approved | Needs fixes; **Reasoning:** 1-2 sentences.
No preamble, no process narration, no closing summary.

## Processes
Run every command in the foreground. A mutation that can loop forever must run under `perl -e 'alarm 60; exec @ARGV' <cmd>`. Leave no background
process behind. Tracked documents must never point to files in the git-ignored workspace `<WS>`.

## What found the real bugs in M4 (do these)
- Trace every way NaN, inf, zero, missing labels, late starts, early ends and data gaps can reach the result, and what then happens
  (error or silent zero/freeze). Try settings other than the recipes': more instruments, different calendars, carry rules.
- For each test the brief names: would it fail if that behaviour broke? Mutate a scratch copy of `src` outside the repo (PYTHONPATH) and say
  which tests caught it.
- Check look-ahead in fallbacks and in anything scaled by a final or full-sample value.

## M5 lessons (event simulator, ch26-27)
- **Use an Opus reviewer for a simulator or a strategy task.** The Opus reviews found the silent-fill path (NaN or inf price, NaN limit)
  and the silent-zero P&L path (bad final daily price, bad FX) that Sonnet reviews of the pure functions had passed.
- **Replay the golden through the loop** and say whether it reproduced exactly; then try inputs the recipes never contain (late starts, a
  data gap, a coarse tick, two limits at one price, a time-zone mismatch).
- **Where does a guard sit relative to the filter that changes its input?** Trace the order of checks (cap filter, trend filter,
  coincidence check).
- **Daily series on an hourly index:** check the stamp, the time of day the value represents, and the first bar of each day.
- A test must name only what it tests (`test_..._even_with_fewer_than_two_bars` with two bars is a finding). A bound such as
  `abs().max() < 1.0` needs a reason.
- A re-review lists leftovers; a leftover that restates a documented planned resolution is not a contradiction.
- Say how each number was measured; a count in the bug log may come from another path than yours (replica 369 vs notebook 356).

## M6 lessons (synthetic instruments, ch28-30)
- **Derived objects: list every attribute the derived object takes from its source and find every consumer of each.** Both M6 Important
  findings (asset class in universe rules; contract spacing in the summed carry) were silent errors that the pure-function tests and the
  Sonnet implementer missed and an Opus review found by asking "what else does this inherit?".
- **Reproduce with a config, not only a unit test:** `with_updates` a recipe config into an exotic pairing (a bond with a VIX leg) and run it.
- **Re-measure every count a bug-log entry states, in the re-review.** Two NOTE counts were wrong in M6 (NOTE-029's dust counts and mechanism;
  NOTE-011's "384 before the start" was 296 + 88 holidays), and NOTE-028 mixed dates present in every table with dates with a finite price
  on every leg (8 390 against 8 388). Ask what each count counts.
- Check that a golden-compare adaptation is narrow: mutate the port so it produces an extra date or a wrong buffered value and see the test fail.
- Floating-point dust: exact-equality zero checks and statistics of exact zeros (`quant_ratio_*`) are sensitive to it (NOTE-029).
- An API rate limit can stop a long Opus review; resume it with `SendMessage` after the reset.

## M7 lessons (finish: guards, reporting, book Part IX)
- **Mutation evidence for every guard.** Break the guarded input (delete the CI job, drop a recipe from the table, remove a package from the map) and see the
  test fail; a guard satisfied by a prose mention or a substring of another step passes vacuously (found in the CI, README and architecture guards).
- **A whole-branch Opus review beside the task reviews paid off:** it found the clean-clone/CI defect (no local `main`: `test_legacy_copy_matches_main` and
  `test_worktree_removed_on_failure` failed in a fresh clone; the tooling now reads the tag `originals` instead) that every task review had missed. Clone the repository into a scratch folder and run the
  documented commands there before approving a close-out.
- A review may run beside the next implementer when their files are disjoint (Task 1's review beside Task 2; Task 5's review beside Task 6's writer).
- Check each report change against a rendered report (`afts3 chapter <id> --out`), not only the unit tests; look at odd values (NaT, None, pd.NA, bool).
- Scoped re-reviews by Haiku suffice for wording; the controller may check a two-line fix from the diff and say so in the ledger.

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
- **Mutate each bound of a parity or tolerance test, per instrument.** One shared bound hid vacuous checks (zero, half or negated carry passed on one instrument); move each range start and end and expect a failure.
- **Check that parity layers can tell formulas apart:** an end-to-end layer that only compares the vol proves nothing for later stages; look for the isolated and chained layers and what they stop at.
- **Verify git-parsing code against real git** (`-z`, renames, quoted paths), not only the fake the tests use.
- **Check each map row against the function the tests call**, and each claim in a parity entry against a measurement ("not measured" is an acceptable answer; an unmeasured classification is not).
- **Re-run the whole-stage review from a clean clone**, and regenerate the fixtures from the code to prove they reproduce.

## M10 lessons (pysystemtrade integration, Stage C)
- **Run ruff, black and isort in every re-review**, scoped or not; a scoped re-review that skipped them missed an E501.
- **Run pysystemtrade's own reader end to end** (the order generator on a real Parquet store) on what the hook writes; it gave the strongest evidence of the stage. Contracts between tasks (a file name and a glob; a status and the other system's default for no record) show only when one reviewer reads both sides.
- For uncommitted fork work, review against the controller's snapshot diff; a read-only role writes nothing into the checkouts (scratch files go to the scratchpad).
- If your dispatch prompt looks truncated, report it and stop.

## Stage C additions lessons (pysystemtrade integration)
- **Measure the deployment environment against the brief's assumptions.** The Opus reviewer of Task 18 read pysystemtrade's IB client and the machine's zone and ran the real functions in a scratch run: the check passed a store one session stale. Fixtures that share the brief's assumption (stamps on the session date) cannot show it.
- **Compare every home of one rule.** The hook, the runbook script, the book illustration and the prose had drifted in their stated limits; the whole-change review found it by reading them side by side. List the homes, then compare limits, scope and examples.
- Uncommitted fork work is reviewed through the controller's snapshot diff (`fork-diff.sh SNAPDIR OUTFILE`); check that commit trailers carry the Opus line.
