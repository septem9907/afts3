# AFTS3 v3.0 — Build Roadmap

> **For agentic workers:** this file is the index. Execute one milestone plan at a time
> (`plan-m0-foundation.md`, `plan-m1-core.md`, …) with superpowers:subagent-driven-development or
> superpowers:executing-plans. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** deliver AFTS3 v3.0 as specified — the `afts3` package, Parquet data, recipes for every original
chapter, golden-master regression tests, bug log, chapter map and the AFTS3 Book.

**Spec:** [`docs/spec/spec-afts3.md`](../spec/spec-afts3.md) (accepted 2026-11-22), from
[`docs/intent/intent-afts3.md`](../intent/intent-afts3.md) rev 2.

Date: 2026-11-22. Status: **accepted; M0, M1, M2 (2026-11-22), M3 (2026-11-23), M4 (2026-11-25), M5 (2026-11-26), M6 and M7 (2026-11-27) complete. v3.0 is complete; `develop` was merged into `main` on 2026-11-27 with the owner's approval (see `docs/handover/HANDOVER.md`).** Work after v3.0 has its own intent, spec and plan (section "After v3.0" below).

## After v3.0

| Work | Documents | Status (2026-12-20) |
|---|---|---|
| AFTS3 × pysystemtrade integration, milestones M8–M10 (Stages A–C), branch `feature/pysystemtrade-integration` | `docs/intent/intent-pysystemtrade-integration.md`, `docs/spec/spec-pysystemtrade-integration.md`, `plan-pysystemtrade-integration.md` | Stages A and B complete; Stage C's agent work complete, its gate waiting on the owner's IB steps; not yet merged into `develop`. What remains: `docs/handover/merge-readiness.md`. |
| Enhancement: reliability, performance, scalability, maintainability, branch `feature/enhancements-20261220` | [`afts3-enhancement/plan-20261220.md`](afts3-enhancement/plan-20261220.md), `docs/performance.md` | Phase 1 built and reviewed (2026-12-20); Tasks 9, 10, 11 and step 1 of Task 13 of Phase 2 built early the same day. The rest of Phase 2 waits for the Stage C gate, Phase 3 for the first IB runs, Phase 4 for its own intent. |

## Why several plans

The spec covers eight milestones (spec §14). Each milestone ends in working, tested software and
executable notebooks, and later milestones depend on interfaces fixed by earlier ones. Writing detailed
tasks for M2–M7 now would freeze decisions before M0–M1 have tested them, so:

- **M0 and M1 are planned in detail now** (`plan-m0-foundation.md`, `plan-m1-core.md`).
- **M2–M7 get their own detailed plan** at the start of each milestone, written against the code as it
  then exists; their scope and acceptance criteria are fixed below.

## Milestones

| M | Plan file | Scope (spec refs) | Acceptance |
|---|---|---|---|
| M0 | `plan-m0-foundation.md` | Scaffold, tooling, `AGENTS.md`; legacy copy; golden-master tooling + fixtures for recipes 1–11; CSV → Parquet + catalogue; repository; bug-log/chapter-map skeletons and traceability tests; book infrastructure; notebooks 00.1–00.4 (§3.2, §4, §8, §9, §10.1, §11.2, §12) | `uv sync && uv run pytest` green; no CSV in `develop` outside `tests/fixtures/csv/`; `uv run pytest --nbmake book book/solutions` runs Part 0 |
| M1 | `plan-m1-core.md` | analytics, risk, sizing, costs, P&L, buffering, EWMAC/trend filter/carry, scaling & combination, config, engine, chapter runners, CLI, reporting; recipes 1–11; notebooks Parts I, III, IV (04.1–04.2) (FR-01…FR-09, FR-16, FR-17) | regression tests for recipes 1–11 pass; `afts3 chapter 11` writes a report; bug log + chapter map complete for chapter1–11 originals |
| M2 | `plan-m2-portfolio.md` (written 2026-11-23) | correlation, handcrafting, static selection; recipes `correlation`, `4-handcrafting`, `4-selection`; Part II (FR-10) | as M1 for these originals |
| M3 | `plan-m3-forecasts.md` (executed 2026-11-23) | **first task: decide the rule-registry contract (raw forecasts + `needs`, universe inputs) and stage the engine (spec §5 status note)**; rules ch12–24, strategy allocation ch16; recipes 12–24; Part V and 04.3 (FR-06, FR-12) | as M1 |
| M4 | `plan-m4-optimisation.md` (executed 2026-11-25) | dynamic optimisation (ch25 + costs/buffering variant), tactic4; Part VI (FR-11, FR-15) | as M1 |
| M5 | `plan-m5-fast.md` (executed 2026-11-26) | event simulator, mean reversion ch26–27; Part VII (FR-13) | as M1 |
| M6 | `plan-m6-relative-value.md` (executed 2026-11-27) | synthetic instruments ch28–30; Part VIII (FR-14) | as M1 |
| M7 | `plan-m7-finish.md` (executed 2026-11-27) | reporting polish, README, `docs/architecture.md`, Part IX, glossary, index; CI workflow; the deferred minor items of `docs/handover/HANDOVER.md` §9. (The chapter map is already 100% (36 of 36 originals ported) and the strict-xfail `test_all_files_ported` was removed in M6, when chapter 30 emptied "Not yet ported".) | all I§6 success criteria |

Every milestone, for each original file it ports, follows the same loop (spec §8, §9):

1. Add/confirm the golden-master harness for its recipes and generate fixtures (`uv run python tools/make_golden.py <recipe>…`).
2. Read the original source in `legacy/afts_original/`; open bug-log entries for suspected defects, with evidence.
3. TDD the new functions (docstring `AFTS:` line on each public function).
4. Add the recipe; regression test against the fixture (deviations cite bug IDs).
5. Fill the chapter-map rows; move the file out of "Not yet ported".
6. Write the milestone's notebooks + solutions; `uv run pytest --nbmake book book/solutions` passes.
7. Commit on `develop` per task; milestone ends with a whole-branch review.

## Deviation from the spec (please confirm)

Spec §14 puts *all* golden-master fixtures in M0. This roadmap generates fixtures for recipes 1–11 in M0
and the rest at the start of the milestone that ports them (step 1 above), which is what spec §8 step 1
describes and avoids writing 25 harnesses before the tooling has been proven. The tooling itself is built
and tested in M0.

## Findings since the spec (added to the bug log in M0)

- `chapter1.py` `calculate_stats`: `quant_ratio_lower` is computed with `calculate_quant_ratio_upper`
  (copy-paste error) → both ratios are the upper one.
- `chapter1.py` `demeaned_remove_zeros` sets zeros to NaN **in the caller's Series** (in-place mutation);
  at natural frequency this alters the returns series passed to `calculate_stats`.
- `chapter1.py` `sum_at_frequency` uses the `"1M"` / `"Y"` resample aliases, which pandas 3 no longer
  accepts (migration, `MIG-001`).
- Three different FDM tables exist: trend-only (ch9/ch12), carry-only (ch10), combined (ch11, interpolated).
  The config exposes them as `fdm_table: trend | carry | combined`.
- Cost per contract for `us10` is 5 in ch5–12 and 9.5 in ch25 recipes; recipes carry explicit overrides
  where they differ from the catalogue default.
