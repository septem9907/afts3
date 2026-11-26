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
