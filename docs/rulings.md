# AFTS3 rulings

The numbered decisions that were made on the owner's behalf while AFTS3 was built, with the owner's own
decisions beside them. Moved here on 2026-12-24 from the old `docs/handover/HANDOVER.md` (sections 0, 4
and 8), word for word. Read an entry when another document cites it; you do not need to read this file
from the start.

**Two series share the numbers 1 to 98.** Name the series when you cite one:

| Series | Part | Cited in |
|---|---|---|
| Integration rulings 1 to 98 (M8 to M10, pysystemtrade) | [Part 1](#part-1-integration-rulings-m8-to-m10) | the integration spec and plan, the enhancement plan, the runbooks, the fork |
| v3.0 rulings 1 to 97 (M0 to M7, and shortly after) | [Part 2](#part-2-v30-rulings-m0-to-m7) | the milestone plans of v3.0 |

[Part 3](#part-3-contract-details-m3-to-m7) holds the contract details behind
[`architecture.md`](architecture.md). The decisions P0 to P13 of the enhancement plan are in that plan. New
rulings go into [Part 4](#part-4-since-2026-12-24), numbered from 101, so that no number is used twice again.

Inside the old text, "this handover", "above" and "the ledger" mean the old handover and work folders that git
does not track. The old handover can be read with `git show 0d0f587:docs/handover/HANDOVER.md`.

---

## Part 1: Integration rulings (M8 to M10)

Each entry: what; why; cost if wrong. Rulings 1 to 9 are M8, 10 to 29 are M8 and M9, 30 to 62 are M10,
63 to 72 are the Stage C additions, 73 to 95 the Stage C hardening, 96 to 98 the widened pin check.

### Rulings 1 to 72

**Rulings of M8** (each in the ledger with its cost if wrong): (1) work in the existing checkout on the feature branch; (2) `MULTIPLE_COLUMNS` in S§4.1's CSV order; (3) the controller created the sibling `.venv`; (4) implementers never commit, Haiku commits explicit file lists; (5) Minor findings parked for one fix wave; (6) the daily rule is each column's last valid value per day; (7) the round-trip claim narrowed under NOTE-001; (8) position comparisons use atol 1e-12 plus rtol 1e-12; (9) the whole-stage fix wave's scope.

- 10 (M8 gate, confirmed 2026-12-05): "follow pysystemtrade's rule" means `resample("1B").last()` binning and values, with no NaN row for a stampless business day; this keeps the exact round trip of AFTS3's one-stamp-per-weekday data. Cost: NaN rows added instead, and a PST entry for the round trip.
- 11: the business-day rule applies to prices only; `fx_rate` keeps the calendar-day rule (folding a Sunday FX stamp into Friday breaks the EURUSD round trip). Cost: one call and a PST entry for 5 EURUSD dates.
- 12: two existing tests that ran a costs-on backtest through a NaN final vol keep their intent via the public stages. Cost: a test rewritten that the owner wanted deleted.
- 13: Task 8 reads rule data paths from `futuresconfig.yaml` (the plan's `futures_config.yaml` does not exist at the pin). Cost: none.
- 14: carry `span` maps to `smooth_days = (span − 1) / 2` (centre of mass versus span, BUG-004); PST-018. Cost: one line and a regenerated fixture.
- 15: a task's Minor findings go into the same fix round as its Important ones. Cost: a larger re-review diff.
- 16: Task 8's fixtures were committed as generated and regenerated clean before the gate. Cost: a fixture commit naming a dirty tree until then.
- 17: one `tests/parity/test_parity.py` parametrised by case; spec §5.4 amended. Cost: a file split.
- 18: stage-isolated checks beside the end-to-end comparison; differences are configured away only on pysystemtrade's side. Cost: tests the owner may find redundant.
- 19: the driver's required `--roundpositions` and `--delayfill` flags are accepted. Cost: two flags to fold into the JSON.
- 20: PST-007 split: the business-day index stays a design difference; the vol gap becomes PST-016 (bug in pysystemtrade, no upstream report). Cost: one class to change.
- 21: PST-009 kept `design difference`, linked to PST-002 and pysystemtrade's FIXME (superseded at the M9 gate by decision 14: `convention`). Cost: one class.
- 22: Task 9's fix round takes Important 1–2 and Minors 3–8 plus the spec §5.4 file-name amendment. Cost: a larger fix diff.
- 23 (amends 20): PST-016's resolution is `kept`, not `tolerated` (spec §5.5). Cost: wording.
- 24: the map guard accepts `module.Class.method` paths. Cost: revert to class-only paths.
- 25: one Sonnet fix wave takes the Stage B whole-stage findings, then the handover, then the final clean-clone gate. Cost: none.
- 26: end-to-end stages in `SKIPPED` leave the parametrisation (no permanent skips). Cost: restore it.
- 27: the IB-store carry difference is its own entry PST-017; PST-004 and the map say "not measured"; PST-018 opened. Cost: two entries to merge.
- 28: the plan's checkboxes stay unticked, as in Stage A; completion is recorded in the status line and here. Cost: a later tick pass.
- 29: item (ba), per-range slack for buffered-position starts, was parked for the Stage C refresh (done in `54e9815`; see (bk)). Cost: a start could drift unnoticed.
- **30** (Task 11a Step 1): the store's carry follows pysystemtrade's daily mean in the edge package only: `formats.daily_carry` (used by `PstParquetRepository.carry`) replaces `CARRY` with `PRICE − m × d` only on business-day bins with two or more stamps (m = mean of pysystemtrade's per-stamp annualised roll with its `apply_abs_min` floor, d = AFTS3's contract year-fraction difference); m non-finite, d zero or NaN, or PRICE NaN → NaN; one-stamp bins are untouched. Why: no core change, exact for one-stamp data (PST-017's residual stated). Cost: on multi-stamp days the table's `carry` is a derived price, not a market price; the alternative is an optional annualised-roll column in the CARRY schema (a core change).
- **31** (pre-flight, Tasks 12 and 16): tests that run `latest_targets` on the three paper instruments write the store truncated to a common last date (≤ 2022-09-09). Why: unequal last dates are refused by spec §6.4, by design. Cost: none (test window).
- **32** (Task 12): the end-to-end positions timing test replaces the pin check by a fixed commit (monkeypatch); `test_positions_checks_pin_first` covers the refusal. Why: NFR-I03, CI needs no sibling. Cost: one skipped git call in that test.
- **33** (Task 13): the hook runs `targets_command` with `cwd=afts3_root` and absolute `--store` and `--out`. Why: `uv run --project` keeps the caller's cwd and the config path is relative to the AFTS3 checkout. Cost: one subprocess argument.
- **34** (Task 14): `PAPER_ACCOUNT_PREFIXES = ()` — every id refused until the owner confirms the Gateway's id form; tests monkeypatch `("DU",)`; a test pins the default refusal. Why: the plan's "returns False for every id until then" with testable acceptance. Cost: one constant.
- **35** (Tasks 14 and 16): Task 14 created the daily-cycle runbook with its header and step 1 (the guard); Task 16 added the rest. Cost: none.
- **36** (order): fork tasks ran beside the AFTS3 chain, one implementer per repository at a time. Why: separate repositories and tests. Cost: a sibling test run seeing an untracked `afts3_bridge/` (accepted by `check_pin`).
- **37** (Task 11 Step 1): the Stage C refresh list ran as its own dispatch after Task 11a (same bridge files), before Task 11 proper; its runbook items (TOOLS_PST needs a source or editable AFTS3 install; a NaN-only last business day, NOTE-030) went to Task 16; deferred polish (f), (g), (j), (r), (t), (u), (w) included. Cost: one larger review diff.
- **38** (Task 11): a non-finite lower or upper on the target date raises `ValueError` naming the instrument (spec §3.1). Cost: one extra refusal.
- **39**: the fork's upstream baseline is restated as 103 passed / 40 skipped / 3 xfailed (`pytest -q` without `--runslow`), measured at the pin with and without `afts3_bridge`. Cost: none (a count).
- **40** (Task 13): `report_afts3(data, backtest) -> list` with pysystemtrade's exact signature (reads only `backtest.strategy_name`), helper `afts3_report_items`, entry point `python -m afts3_bridge.report <strategy>`; the example private config keeps the `strategy_list` entry and a commented `reports:` block without `strategy_report`. Why: at the pin the strategy report calls `get_most_recent_backtest`, which raises `IndexError` with no stored pickle and stops `run_reports`; a fake backtest contradicts spec §6.6; spec §13 C3 amended. Cost: one signature and a config block.
- **41** (Task 13): planned decisions 1–7 accepted: store from `data.parquet_root_directory`; latest adjusted-price date by pysystemtrade's business-day bin; the audit copy before the position writes; extra refusals (capital equal to the capital passed, base currency USD, finite non-bool numbers, strict dates, `created_utc` with timezone); one critical per failure; `repr(float(capital))`; the patched-subprocess test seam. Cost: small local changes.
- **42** (Task 14 fix round 1): takes I1 (a string rule such as `("DU")` would let live ids pass) and M1–M6, M8; M7 (upstream's plain `pytest` skips the bridge tests) cannot be fixed without editing upstream's `pyproject`, so it is documented as the explicit-path command. Cost: a larger re-review.
- **43** (Task 12): a failed `pst positions` does not delete a pre-existing `--out` file; the hook passes a fresh temp path and trusts exit 0 plus its own validation. Why: deleting a caller's file is a side effect the spec does not ask for. Cost: a stale file read by a careless caller.
- **44** (Task 11a fix round 1): takes I1 (negative contract distances untested) and the 3 Minors; the one-stamp floor difference gets a sentence in PST-017, not a new entry. Cost: a new PST entry later.
- **45** (Task 12 fix round 1): takes I1 (numeric end-to-end check) plus `OverflowError`→`ValueError`, bool capital refused, bool/NaT tests, output mode per umask, `git --no-optional-locks` and a clean `GIT_*` environment; parked: directory fsync (bd) and the empty folder (be). Cost: two follow-ups.
- **46** (Task 11 fix round 1): takes I1 (a NaN average position on the latest date was forward-filled into an old band) and m1–m7. Cost: a larger re-review diff.
- **47**: (bi) parked. Why: after the last priced date the optimal is NaN, so the forward-filled edges equal the latest date's; the mutant is equivalent on every engine input. Cost: a test to add if an input ever gives a finite optimal after the last price.
- **48** (Task 13): four extra refusals accepted (capital ≤ 0 or NaN, relative `afts3_root`, config without an `instruments` mapping, prices without a date index). Why: fail loudly (spec §3.1). Cost: a refusal to relax.
- **49** (Task 15 C2): every reconcile row is tested against its band (spec §6.8 binds over the plan): for the newest file `inside` when the latest recorded position is within the band, `pending` when outside and no newer position exists, `break` when a newer position is still outside; older files use the last position before the next file. Why: pysystemtrade stamps a position only when a fill changes it, so a normal no-trade day would read `pending` and skip the test. Cost: one status rule to revert.
- **50** (Task 15 C1, I4, minors): exit 2 when no instrument has a position file for `--strategy` (naming the strategies present); a footer lists held instruments no targets file names; test store in pysystemtrade's shape; timezone printed; the targets folder must hold one `strategy_config`. Cost: small refusals to relax. (Amended by Ruling 59.)
- **51** (Task 13 I1): before any write the hook refuses when pysystemtrade holds an optimal position for this strategy for an instrument not in the AFTS3 config, naming it. Why: a dropped instrument kept its old band and the order generator kept trading it (measured on GAS_US); a zero band is the owner's trading decision. Cost: one refusal to replace with an automatic zero band.
- **52** (Task 13 fix round 1): takes I1 and M1–M12: the NFR-I08 notice, refusal unless the file price equals pysystemtrade's adjusted price on `price_date` (rtol 1e-9) and `config_sha256` equals the config file's SHA-256, an audit copy named in the critical and renamed `*.partial.json` after a failure, a hook test with the real guard, the hook closes its own `dataBlob` (so `max_executions` stays 1). Cost: a larger fix diff.
- **53** (Task 17): agents do Step 4 (notebooks 10.3, 10.4); ADR-001 waits for the evidence of the owner's first supervised cycle, so no skeleton is committed. Cost: a draft written later.
- **54** (Task 17 Step 4): two Sonnet writers in parallel; 10.3's writer owns the README, glossary, the 10.2 "Next" pointer and the 10.1 carry sentence; 10.4's writer reports its shared edits as pending. Cost: a follow-up edit pass.
- **55** (Task 16 fix round 1): takes I1–I4 (guard in the same shell before the stack handler; brakes before step 9; status Go before step 10; the reconcile report needs IB), all 17 Minors, the 13 owner checks as a "First IB run checklist", and the Task 13 runbook items (uv on PATH, `uv sync --locked`, `private/backtests`, stop after a critical, retiring an instrument, `max_executions` 1). Cost: a longer runbook diff.
- **56** (10.3 fix round 1): takes F1 (stale "no price or config hash check"), F2, F4, F5 and the Minors, and applies 10.4's pending shared edits; spec §6.6 is updated for Rulings 51–52 by the runbook fixer. Cost: one more book pass.
- **57** (Tasks 13 × 15): `afts3 pst reconcile` skips `*.partial.json` audit files and names them. Why: a failed hook run's copy is not a band pysystemtrade holds. Cost: one glob to revert.
- **58** (10.4 fix round 1): takes the Critical (stale "nothing refuses a dropped instrument"), both Importants and the 9 Minors. Cost: none.
- **59** (whole-stage I1; amends 50): reconcile reads no record as position 0, as pysystemtrade does, and band-tests it like any row (Ruling 49); the `missing` status is retired; a `recorded` column and a headline "no record: N" keep an identifier problem visible; exit 2 only when the store holds strategy positions for other strategies but none for `--strategy` (a typo); a store with none at all proceeds with every row unrecorded. Why: a never-filled order read "Breaks: 0". Cost: one status to restore.
- **60**: one Opus fix wave takes I1, I2 (the pathspec fork commit), every Minor except the Stage D suggestion, and (bq), (bs), (bw), then a scoped re-review and the gate. Cost: none (order).
- **61**: 10.4 teaches the `recorded` column and the count; 10.3 stays correct as far as "read as 0" and does not run reconcile. Cost: one paragraph in 10.3.
- **62**: the hook's refusal wording ("delete its optimal-position entry") is left in the uncommitted fork code for the owner's review and listed above. Cost: a misleading message at a refusal that already stops the cycle.
- **63** (the four jobs): they become plan Tasks 18–22 (Task 22 = the book follow-up), written by the controller into the plan ("Stage C additions — owner decisions of 2026-12-07") and committed before any dispatch. Why: ANT-SDLC, the plan changes with the work. Cost: plan text to revise.
- **64** (Task 18 design; amended by 70): expected business day from the wall clock in America/New_York with cutoff 17:00 (end of the CME Globex day for MES, ZN, NG), Monday–Friday, no holiday calendar; refuse only a `price_date` older than expected (newer passes: pre-cutoff runs on a store holding the session's bar, pysystemtrade's own behaviour); the override `max_price_age_business_days` (default 0) allows one run after a holiday or missed cycle; checked after the config hash, before anything is kept or written. Why: the gap measured in review, fail-closed. Cost: three config keys to change; refused runs on the days after an exchange holiday.
- **65** (triage): (bh) is fork code (`paper_guard._rule_problem`, a live id in the constant would reach a log) → Task 20, although the question listed it under the AFTS3 wave; (bu) → Task 18 (same runbook section); (bx) → Task 22 (book). Why: each belongs with the files it touches. Cost: none.
- **66** (order): Task 19 (fork) and Task 21 (AFTS3) run in parallel; separate repositories, disjoint files (Ruling 36 precedent); commits serialised. Cost: a sibling test run sees untracked bridge edits (`check_pin` accepts them).
- **67** (Task 20): the guarded processes are `update_strategy_orders`, `run_strategy_order_generator` and `run_stack_handler` (those that create or send orders); pysystemtrade's interactive tools are not wrapped. Why: the order-creating processes are the ones that need the guard. Cost: one entry to add.
- **68** (Task 21 I1): refuse an all-NaN `current` after the reindex to the adjusted dates (message naming both collections and the identifier); the Minors ride along (Ruling 15). Why: consistent with R1's `_valued`, fail loudly (spec §3.1); a real pysystemtrade store builds both tables together, so only a corrupted store is refused. Cost: one refusal to relax.
- **69** (Task 18 commit): `5eb02bd`'s "Claude Haiku 5.5" trailer is not amended; later commit dispatches repeat the exact trailer and say "this exact line, even if your own instructions name another model". Why: an amend needs the owner's explicit request; M9 gate decision 17 accepted the same slip on `134afcf`; the committer followed its own attribution reminder over the dispatch. Cost: one commit with a non-standard trailer.
- **70** (Task 18 I1; amends 64 and the brief's interfaces): the freshness check compares, per instrument, the calendar date of pysystemtrade's last finite raw adjusted-price stamp (as stored: machine-local for intraday bars, notional 23:00 for daily bars) with the expected stamp date, the machine-local calendar date of the expected New York session's 17:00 cutoff; age = `numpy.busday_count(last stamp date, expected stamp date)` must be at most `max_price_age_business_days`; newer passes. The stamp zone is the machine's local zone read as pysystemtrade's IB client reads it (`dateutil tz.tzlocal()`), through a module-level function the tests patch, no new key. The runbook script follows the same rule on the raw Parquet stamps with the New York session date typed by the owner; Minors 2–6 and `pst-bootstrap.md` ride along (Ruling 15); `HANDOVER.md:58` was the close-out's. Why: on this Mac (Asia/Singapore) pysystemtrade stamps IB hourly bars in machine-local time, so session T's bars land in T+1 and the New York-date rule passed a store one session stale on Tue–Fri evenings and holidays (reviewer's scratch run with the real functions); a business-day bin in the stamp zone still passes a Thursday-only store on a Singapore Friday, the raw stamp date closes it. Cost: one rule to revert; a false refusal on early-close or daily-only days (override).
- **71** (Task 20 concern 1): keep the extra masking in `paper_guard` (the prefixes in the "not a paper account by the rule" reason are masked too). Why: it is (bh)'s purpose, no full account id in a log or email, the module's own promise. Cost: one line to revert.
- **72** (whole-change triage): one Opus fix wave takes M1–M6, (cg) as a checklist-14 line, and the cheap deferred items (ca), (cb), (cj), (ck), (co), (cp); (cn) goes to the close-out docs; (bz), (cf), (ch), (cl), (cq) and the reviewer's Stage D list (one TZ for all processes, a periodic guard in the stack handler, band-age refusal in the guarded order generator) go to this handover. Why: M1 and M2 overstated or omitted limits that matter before the owner's first run; the rest can wait. Cost: a larger wave diff.

### Rulings 73 to 98

- **73**: the plan's SDD workspace is kept, and finishing-a-development-branch is not run: the plan continues with the owner's steps and the Stage C gate. Cost: a git-ignored folder on disk.
- **74**: the hardening work became plan Tasks 23–28, committed before dispatch; Task 23 runs before any edit of a committed bridge file, because `check_pin` refuses a modified tracked `*.py` by design; Task 24 adds an untracked file and ran beside it. Cost: `-m pysystemtrade` measured only after the owner's next commit.
- **75** (Task 26): `price_stamp_timezone` is a required private-config key with no default (fail closed); `run_guarded` gains `update_historical_prices`, the stamp writer; `seed_price_data_from_IB(instrument_code)` has no entry point, so the bootstrap keeps a runbook zone check. Cost: one more key to set; the seeding guarded by the runbook only.
- **76** (Task 27): the periodic guard's stop is chosen by measurement at the pin (preference: process-control PAUSE before the next method runs), so that no further broker order and no cancellation passes through a refused session. Facts already read at the pin: `syscontrol/run_process.py` checks PAUSE before each method (`check_for_pause_and_log`, :132) and catches `Exception` in `run_process` (:108); `run_stack_handler`'s methods are configured under `process_configuration_methods/run_stack_handler` in `syscontrol/control_config.yaml`. Cost: a stop that cancels through the wrong session, or one that lets a method run. Superseded by Rulings 89 and 91: the measured stop is STOP with a latch, not PAUSE.
- **77** (Task 23): the whole book runs in a clean clone of `01e8383` (documents only since `cb92af1`), beside Task 23a: the book reads neither the parity test nor the fork. Cost: one book re-run.
- **78** (Tasks 25 × 26): `run_guarded`'s order is stamp zone (config only, no connection), then paper guard, then band age (the two order-generating processes only), then the process. Why: a zone mismatch is a config error found before opening an IB connection. Cost: two refusals in the other order.
- **79** (Tasks 25 × 26): one `stamp_zone()` definition, kept in `run_system_afts3` (the seam the hook tests and Task 24's characterisation test use); `band_age` reads it through that module; the pure `stamp_zone_problem` lives in `targets.py`; no new module. Cost: one function to move.
- **80** (Task 28): the book and the owner's manual are Task 28; the handover item (what the owner commits next) is written once, by this close-out after the gate. Why: the handover changes after the review and the gate. Cost: none.
- **81** (Task 26): `update_historical_prices` joins the guarded processes, so the paper guard also runs before the price update; with `PAPER_ACCOUNT_PREFIXES` empty it refuses until the owner's step 3, like every order process. Cost: the guarded price update cannot run before step 3.
- **82** (Task 25, incident): the two mutant runs that reached the real `band_age_data_blob()` are not repaired (nothing to undo safely; the index is pysystemtrade's own); reported in the incident note above; every later fork dispatch said that mongod runs on this Mac and every dataBlob factory must be faked. Cost: an index the owner did not create (harmless).
- **83** (Task 25): the extra refusals (held bands outside the config; an order-generator strategy without a `run_systems` entry; non-buffered or unusable band dates; an unknown entry key), the critical log and the new PASS line are accepted as fail-closed; a band dated after now passes in the brief (amended by Ruling 86); no AFTS3 strategy passes (the generator then lists nothing to trade); an untraded AFTS3 strategy still blocks step 9. Cost: refusals to relax or a gap to close.
- **84** (Task 25 I1): `band_age` resolves each `run_systems` entry's `object` as `run_systems` does (`resolve_function`); entries resolving to `runSystemAFTS3` or a subclass are checked, an entry that does not resolve to a class is refused, other classes are ignored. Why: a mistyped object makes step 7 write no band, which is exactly the stale-band case. Cost: a refusal for a non-AFTS3 strategy with a broken object (loud).
- **85** (Task 25 I3): the band check runs at the launch of `run_strategy_order_generator`, not at its trade (the process waits for its start time, then trades); documents state it, a trade-time re-check goes to the Stage D list. Why: Stage C's supervised step 9 trades at once; a trade-time hook means wrapping the generator like Task 27's handler. Cost: a scheduled generator in Stage D trading stale bands if launched before a refused step 7.
- **86** (Task 25 Minors): M1, M2, M3, M5 (refuse a band dated after now in the stamp zone), M6 ride along in fix round 1 (Ruling 15); M4 accepted; M7 to this handover. Cost: a larger re-review.
- **87** (Task 26): the zone step and the hook compare offsets at now and at 00:00 UTC of every day from 400 days before to 400 days after now (802 instants, one shared helper), so a zone with today's offset but other daylight-saving rules (Panama versus New York) is refused before a price update stamps bars across a change; the refusal names the first differing instant and the count. Cost: one helper to narrow (a misconfigured zone refused that an at-now check would pass for months).
- **88** (Task 26): accepted: the PASS lines naming the zone, the critical log on a zone refusal, refusals of an empty instant list, a zoned stored stamp and both folds of a repeated or skipped wall time, the example's Asia/Singapore with a replace-me comment; `run_daily_prices_updates` and the bootstrap seeding stay unguarded (Stage D list and runbook check); map rows go to the fix wave. Cost: small refusals to relax.
- **89** (Task 27, provisional): the stop is bridge-side, a latch wrapping every upstream timer method (completion clean-up included), set first by the guard method, plus process-control PAUSE; measured at the pin that PAUSE stops the next method but not the completion methods (`_finish` runs `safe_stack_removal`, which cancels broker orders), and STOP also runs it at once. Accepted for the review to judge; **amended by Ruling 91**. Cost: orders working at IB stay working after a refusal (no cancellation), by design.
- **90** (Task 27): accepted as the measured limits of a between-methods guard, stated in spec §6.7 and the runbook: the broker's managed accounts are cached per connection (a session change is seen on reconnect), the guard runs between methods (an order algo can run up to 600 s per contract order), orders working at IB stay working, an unexpected-error message carries the exception text. Cost: a limit the owner does not know about.
- **91** (Task 27 I1; amends Ruling 89): a refusal sets process-control STOP (not PAUSE); the guarded handler refuses to start unless `run_stack_handler`'s status is GO; the wrapper runs the guard on the handler's own dataBlob immediately before every completion-only method; killing tests for PAUSE before start and an owner PAUSE mid-day. Why: measured, PAUSE freezes the guard but not the clean-up that cancels orders; STOP plus the latch ends the refused process with nothing sent and fails closed across a restart. Cost: an owner who paused on purpose must set GO before restarting (loud).
- **92** (Task 27 Minors): the frequency ceiling (0 to 60 minutes, refused above), a non-zero exit for a refused handler, the hedged disconnect sentence, the stated limits and amendment line (Rulings 89–92) and the start/end bookkeeping line ride along; the exception text is accepted. Cost: a larger re-review.
- **93** (Task 28): the owner's manual is edited directly (an update the owner asked for, unattended), and says "the whole `afts3_bridge` folder" for the next commit, with the bridge count corrected at the close-out. Cost: one number to update.
- **94** (Task 28 manual): fix round 1 takes both Important and Minors 1–6; the count is corrected at the close-out; the setup defaults in the owner's manual (predating the task) are accepted. Cost: a default the owner may prefer as a placeholder.
- **95** (whole-change triage): one Opus fix wave takes all twelve Minors (documentation: spec, runbooks, map, book 10.3/10.4, the fork's `run_guarded.py` docstring and AFTS3-PATCHES.md, which was brought to the state as it stands); the "later" items go to this handover. Why: all twelve are cheap and M1–M3 are things the owner would act on. Cost: a larger wave diff.
- **96** (Task 29, owner decision "Widen the check" of 2026-12-09): besides `afts3_bridge/` and `AFTS3-PATCHES.md`, a fork HEAD may change the root `.gitignore` (added or modified) and delete the root `CLAUDE.md` (status D); a modified or re-added `CLAUDE.md`, a nested `.gitignore` and any other path stay refused; one function `runner.pin_foreign_changes` serves `check_pin` and `same_pysystemtrade_code`; the uncommitted-file rule is unchanged. Why: neither file is pysystemtrade code, so the pin still fixes the code the bridge runs against. Cost: two paths to remove from the allowlist.
- **97** (Task 29 review): the lookalike-path tests (`afts3_bridge_x/a.py`, `AFTS3-PATCHES.md.bak`, a path with a newline) were taken although Minor. Why: they close surviving mutants on a guard (every guard needs mutation evidence). Cost: one small extra round.
- **98** (Task 29 re-review): parked: `docs/runbooks/pst-bootstrap.md:110` stays an over-long Markdown line (deferred minor (dp)). Why: Markdown has no wrap limit here (other runbook lines exceed 100 columns); cosmetic. Cost: one line to rewrap later.

**Incident (Ruling 82).** Two Task 25 mutation-testing runs called pysystemtrade's idempotent `create_index("process_name")` on the local MongoDB `production.process_control` (a mutant reached a default dataBlob factory). No document was read or written, and pysystemtrade's own processes create the same index. The owner may check with `mongosh production` then `db.process_control.getIndexes()`; dropping the index is the owner's call.

### The owner's decisions at the gates

**Owner decisions at the M8 gate (settled 2026-12-05).** Decisions 1–4 (pysystemtrade's day rule, pin semantics, the NaN-final-vol raise, the book URL) are implemented. Decision 5: Haiku makes local commits on the feature branch.

**Owner decisions at the M9 gate (settled 2026-12-06; plan items 12–18).**
12. Gate proof: "OK". End to end only the vol is compared (bound about 65 %); the later stages are proven by the stage-isolated and chained layers.
13. PST-016's class: `bug in pysystemtrade`, resolution `kept` (its P&L and cost deflator carry the price across a NaN business day while its vol omits that move). One ordered rule classifies every parity entry (bug, convention, design difference, open; text in `docs/parity-log.md`).
14. PST-009: `convention`, resolution `tolerated`, export unchanged.
15. `check_pin` also refuses modified tracked `*.yaml`, `*.yml` and `*.csv` files (implemented in Task 11a).
16. Carry from IB-built stores (PST-017): "Follow pysystemtrade": the per-business-day mean of the annualised roll (implemented in Task 11a).
17. Commit `134afcf`'s "Claude Haiku 5.5" trailer: "OK", not amended.
18. The GAS_US data observation and the reading of PST-013 and PST-014: "OK", no change.

**Owner decisions of M10 (2026-12-06, in chat).**
- Commit authorisation: "Yes, authorise" — Haiku local commits on `feature/pysystemtrade-integration`, explicit file lists, the Opus trailer; no push, amend, rebase, stash or force.
- Fork branch: "Yes, create the branch" — agents created the local topic branch `feature-afts3-bridge` in `../pysystemtrade` at the pin and wrote additive files (`afts3_bridge/`, `AFTS3-PATCHES.md`), uncommitted; the owner reviews, commits, merges and pushes. The owner's uncommitted files there were carried over untouched.
- IDM for three instruments: 1.48, "I checked the book" (AFTS, IDM table, three instruments); it is in the paper strategy config.

**Owner decisions of 2026-12-07 (in chat).**
- The four optional jobs, all chosen: the freshness check in the hook, the refusal wording (Ruling 62), the guarded order processes and the AFTS3 minor-fix wave. They became plan Tasks 18–22 (Ruling 63).
- "Retry it" for the Task 18 fix-round commit that the auto-mode classifier denied: one retry by a new Haiku committer with the Opus trailer (landed as `c9a5b5d`).
- "One PR for all": a single pull request from `feature/pysystemtrade-integration` into `develop` carries Stages A, B and C at the Stage C gate, in place of one per stage gate (D11); Stages A and B were never merged separately.

---

## Part 2: v3.0 rulings (M0 to M7)

Each line: decision — cost if it is wrong. All were reported to the owner when made.

**M0 (foundation)**
1. Work directly on `develop` (no extra worktree) — none.
2. Carry schema keeps optional `forward`/`forward_contract` columns — two unused columns.
3. Commit trailer always "Claude Opus 5.5" whatever model did the work — cosmetic.
4. Kept extra solutions for 00.1/00.4 — two small files.
5. One alignment helper `afts3.timeseries.align_to_index` (union, forward-fill, select) — one module to move.
6. `date` stamps normalised to midnight in the converter (BUG-010) — EUR results differ from a frozen-FX run of the original.
7. Carry data kept as-is; carry computed on carry ∪ price dates (NOTE-002) — regression would show any mismatch.
8. Chapter-map vocabulary gained `replaced` — one word.
9. `ParquetRepository` in `afts3.data.parquet` (spec §3.2) — import churn.

**M1 (core pipeline)**
10. Plan amendments made by the controller as plan edits — none.
11. Engine tests build expected FX with `align_to_index` — none.
12. Version-import layer fix only if needed — a red test, visible.
13. Plan arithmetic slips corrected (minimum capital 64 000; rounding fixture 1.4 → 1.7) — none; the original formula wins.
14. No squashing/amending (constitution) — one non-bisectable commit (`92a6b33`), one Haiku trailer (`b027be2`).
15. `config` sits below `backtest`; engine takes `StrategyConfig` — layer-table edit.
16. BUG-011 kept and logged `open` — recipe 1 statistics understated but documented.
17. `risk_target` constrained to (0, 1] — a >100% target needs a code change.
18. Rule parameters validated from annotations + registry `choices` — small registry change before M3.
19. `StrategyConfig.with_updates` replaces `model_copy(update=…)` — one helper.
20. Unbuffered carry holds the last position over carry-only dates (NOTE-005) — slightly different from dropping those days.
21. Registry/engine redesign deferred to M3's first task — M2 code might need small rework.

**M2 (portfolio construction)**
22. Extra recipe `correlation` so `correlation_estimate.py` can be ported and traced now — one more recipe.
23. `get_common_index` mapped `dropped` with a note to reintroduce it in M4 — M4 must add it.
24. A Task 8 Important (IDM wording) folded into the final fix wave instead of its own round — none.
25. `static_selection` stops when no candidates remain; `select_first_instrument` raises a clear `ValueError` (BUG-015) — learners see an error message instead of a numpy traceback.
26. `covariance_matrices` requires annualised percentage-return vols — callers with price-unit vols must convert.
27. `make_golden --all` covers the M2 ids and all variant ids — longer `--all` run.

**M3 (forecast rules ch12–24, allocation ch16)**
28. Registry contract: rules return scaled per-rule forecasts (capped only where the original caps), scalars as parameters, `needs` ⊆ {carry, universe}, a `Universe` of all instruments, staged engine (spec §5 decision; owner approved the plan) — a central scalar/cap step would need a rewrite of every rule.
29. Bug resolutions per the approved plan: fixed BUG-005 (ch16 `ewm(30)` → span), BUG-016 (ch13 regime measured on vol), BUG-017 (ch20 runner scales twice), BUG-019 (ch22 `ewm(smooth)` → span), BUG-020 (ch16 weight lagged one day); BUG-007 kept with a causal option; BUG-018/021/022 decided by evidence and left `open` — results of recipes 13, 15, 16, 20, 22–24 differ from the originals as logged (Sharpe before/after in the bug log).
30. Plan executed on `develop` without a worktree, as M0–M2 — none.
31. `rolls_per_year` accepts a number (int or float) in configs — one annotation.
32. Vol-regime quantile uses bisect/insort (exact, 0.13 s for 48k rows) instead of a Fenwick tree — readability over asymptotics; very long series (≫100k rows) would be slower.
33. `seasonal_carry(lookahead=False)` is NaN until the first 1 January after a complete notional year of detrended data (2–3 years) — stricter than "one prior year"; documented.
34. Universe recipes: buffered positions exist only on each instrument's own price dates (the original also holds them on other class members' dates); forecasts, positions, returns and stats identical — logged NOTE-011 ("deviation (port design)"); the golden compare skips only those unpriced rows.
35. Recipe 24 regression tolerance rtol 1e-7 (pandas 2 vs 3 rolling skew) — documented per spec §11.2.
36. Notebook 04.1's `register(needs_carry=...)` fixed inside a book task when found — none.
37. Some reviews ran in parallel with the next writer on disjoint files, committed with explicit file lists — none observed.
38. Final wave: `scalar` parameter added to `spot_trend`, `normalised_trend`, `asset_class_trend`, `cross_sectional_momentum`, `ewmac_vol_regime` (spec §5 decision binding over the plan's interfaces) — five signature additions, goldens unchanged.
39. Fixture provenance (`meta.json` workaround text) regenerated with `make_golden` after correcting the harness strings; only `meta.json` files changed — none (provenance text only; fixtures 12, 13@BUG-004+BUG-016, 16@BUG-004+BUG-005+BUG-020, 20@BUG-004, 20@BUG-004+BUG-018).
40. Task 1 review minors fixed in an extra polish round; other review minors parked and fixed together in Task 16 — none.

**M4 (dynamic optimisation, ch25 and tactic 4)**
41. No extra worktree (owner's convention, as 1 and 30) — none.
42. Sonnet implementers and Haiku committers for every task (owner instruction) — none.
43. In Task 1 BUG-023/024 are logged `confirmed` with the planned fix location; Task 2 switches them to `fixed` once tests exist, so no fix is claimed before it lands — none.
44. `optimise_positions` treats a NaN unit cost as "no data", as the original does (`has_costs`); the engine passes 0 when there is no cost and `cost_multiplier` is 0 — none.
45. No tolerance change in Task 4: the float dust (2.3e-14) is below the helper's atol (1e-12), so a golden mismatch would show loudly — a silent mismatch would be a test-helper change.
46. Non-finite optimal position, price, FX or cost counts as "without data"; a bad capital, multiplier, previous position, label set or off-diagonal covariance raises `ValueError` — stricter than the original for malformed inputs, because a silent liquidation is BUG-023's failure class.
47. An interior NaN price, FX or optimal position is fixed as BUG-025: the engine reads the last known value (`dropna`), as chapter 8 forward-fills; recipes are unaffected — an instrument with a long interior gap keeps its last target, like one whose data has ended.
48. `cost_multiplier` 0 gives zero unit costs always (costs play no role) — drops the original's `has_costs` condition in that case; no effect on the recipes.
49. `quant_ratio_upper` is skipped in the golden compare of `25-costs-buffering` (aggregate, sp500, us2), with a dust-free test instead (NOTE-019): the port is right, the original's ~1e-19 dust returns are not exact zeros — a learner comparing statistics meets the note.
50. Book 06.2: `ffill().fillna(0)` before `diff` when counting trades; plain `fillna(0)` would invent trades on unpriced rows — none.
51. A missing correlation between two assets that both have data is the shrinkage prior 0 (BUG-026): the author's own prior, the portfolio stays tradeable, all goldens unchanged — a pair with real but unmeasured correlation is treated as uncorrelated for its first weeks.
52. The engine path no longer reaches the NaN off-diagonal `ValueError` (a consequence of 51); the pure functions keep it — none.
53. `portfolio_risk` gives NaN for a held position before the first covariance fit (never the later matrix) and raises for an infinite weight, an empty covariance list or a variance below −1e-12 — stricter than `most_recent_before`'s fallback, which the optimiser keeps as the original has it.

Process decision of the owner, 2026-11-25: Haiku agents may make the M4 commits on `develop` (local `add`/`commit` only; no push, amend, stash or `main`). The auto-mode permission classifier had denied one subagent commit; the controller asked the owner and did not work around it.

**M5 (hourly event simulator and mean reversion, ch26–27)** — every `Ruling:` line of the ledger, in order.
54. The plan's heading "Tasks 6–7" is one brief; the dispatch names the row (a template slip) — none.
55. The `chapter27.py` stale keyword argument is at line 263 (the plan said 254, the implementer 262; `grep -n` confirms 263); the plan and the bug log were corrected — a wrong line reference.
56. The Task 1 review's minor findings went into the same fix pass (the bug log is the owner's study document, so wording matters) — none.
57. BUG-028 stays `fixed` as "known from the next midnight", which is causal for any time of day, and its wording was corrected; NOTE-026 records that the daily price's time of day varies (the plan overclaimed "last price of the day") — if wrong, in 2018–2020 the fix is more conservative than needed.
58. Re-review leftovers are not contradictions: sp500's 15–17 is inside "15–18 for all three", and plan rows state the planned resolution — none.
59. The time-zone guard goes into `align_to_index` (the shared helper), because its users rely on the same causality — callers with mixed time zones now get an error.
60. The BUG-030 coinciding-limits check runs after the ±20 cap filter (and, in the overlay variant, after the trend filter), so a single remaining limit is still posted as in the original; the plan text was silent — none on recipes.
61. FX must be finite and > 0 where not NaN, checked in `prepare_mean_reversion` (`ValueError`) — stricter than the original for malformed inputs, because a silent zero is the failure class of BUG-023.
62. The final fix wave covers the final review's Important findings 1–2 and Minors 1–8 (all documentation or test-parser items); the remaining items stay deferred to M7 (§9) — small polish items wait one milestone.

Process decision of the owner, 2026-11-26: Haiku agents may make the M5 local commits on `develop` (the request and the plan approval, "Approve, execute"; no push, amend, stash or `main`). No worktree, as in M0–M4 (owner's convention). Ask again for M6.

**M6 (relative value, synthetic instruments, ch28–30)** — every `Ruling:` line of the ledger, in order.
63. The strict `xfail` of `test_all_files_ported` is removed in M6, not M7: chapter 30 is the last original, and a strict `xfail` would fail once the test passes — M7 loses one item it would otherwise do.
64. Implementers run sequentially even where files are disjoint; a review may overlap the next implementer — avoids lint and test interference on a shared tree — some wall-clock.
65. The line ranges of NOTE-027/028 as corrected by the first implementer (52-56; 52-60, 62-70) win over the plan text (verified with `grep`) — none.
66. `synthetic_prices` and `synthetic_carry` get a keyword-only `code=` so that errors name the synthetic — one extra parameter.
67. The Opus review's minors of the synthetic module (M1–M5, M7–M9) go into the same fix round as its one Important finding (the constant-price check by exact equality): the module is new and the next step builds on it — a slightly longer round.
68. The integration implementer may edit `synthetic.py` and `test_synthetic.py` once the module's review has closed, to add `sort=True` and a unit test: the fix belongs to the integration — if the warning hid another behaviour, the Opus review would catch it.
69. Component Instruments are passed with `instrument_code` = the component code (VIX_C1 and VIX_C2 both resolve to VIX): kept, reviewed and accepted. The provisional reindexing of position and return outputs onto the base price calendar (presentation only, to match the goldens) was superseded by ruling 70 — none.
70. `_run_synthetic` does not reproduce the original's buffering quirk (0 before the start, held over base dates without a synthetic price) in the port's outputs; outputs stay on the synthetic's own index and the regression test adapts the golden compare (reindex the result onto the golden index; `unpriced_rows_ok` for the buffered position only) — the NOTE-011 precedent (ruling 34) — if wrong, one more NOTE-011-style deviation instead of identical outputs.
71. The Opus review's Important finding (a synthetic silently joined its base's asset class in universe rules) is fixed by requiring an explicit `asset_classes` entry for a synthetic when a universe rule is used: a spread is not a member of its base class, explicit beats guessing — users of universe rules must add one config line.
72. The same review's minors (M2–M8) go into the same round: cheap, and the next step builds on these files.
73. NOTE-029 is accepted as `deviation (port design)` with a narrow `SKIP_PER_RECIPE` (statistic and group) and the dust-free test, the same treatment as NOTE-019 (ruling 49): all series match — a learner comparing that statistic meets the note.
74. The NOTE-028 count gap is the intersection of the tables' date indexes (8 390 / 5 685) against the rows with a finite price on every leg (8 388 / 5 683); the wording is fixed in the final wave and the book reviewer was told the cause — none.
75. The writer of 08.3 runs in parallel with the review of 08.2 but leaves the README, glossary and 08.2's "Next" pointer to a follow-up after that review closes — avoids two writers on shared files — one extra resume.
76. The final review starts before the 08.3 fix round closes: the code is final and the fix diff gets its own scoped re-review — if the final reviewer misses something in the 08.3 fix, only the scoped re-review covers it.
77. A contract-spacing guard is added to `synthetic_carry` (per complete row, in year fractions, `ValueError` naming leg and date) rather than deferred: a user config would otherwise get silently wrong carry; recipes unaffected — a valid exotic pairing now needs equal spacing.
78. The residual minor of the last re-review (a missing contract date of a non-base leg on a complete row read as "spacing differs (nan …)"; the missing-column and missing-date errors were absent from NOTE-028) is fixed in the close-out with a test (a clear message and a clause in NOTE-028) instead of a second fix wave — it never triggers on the repository data.

Process decision of the owner, 2026-11-26: Haiku agents may make the M6 local commits on `develop` (the request and the plan approval, "Approve, execute"; no push, amend, stash or `main`). No worktree, as in M0–M5 (owner's convention). Asked again for M7 and given (below).

**M7 (finish: guards, reporting polish, README, architecture, Part IX, CI)** — every `Ruling:` line of the ledger, in order (the ledger numbers its own rulings 1–15; one more ruling is recorded inline in the Task 5 parked line, here 90).
79. The CSV guard and the CI test live in `tests/traceability/test_repository_hygiene.py`, the bug-log guards in `test_chapter_map.py` (matches the plan's Files list) — none.
80. The CI test checks the AGENTS.md commands starting `uv run ruff`, `uv run black`, `uv run isort`, `uv run pytest` (bare) and `uv run pytest --nbmake` (comments stripped), each a substring of some step's `run`; regression is inside `uv run pytest -q` — if wrong, a documented command could drift unguarded.
81. Task 1 Minor 1 (the plain `uv run pytest` was satisfied by the book step's substring, so deleting the test job left the guard green) goes into fix round 1 with Important 1 (spec NFR-06 still said "marker `notebook`") — a slightly longer round.
82. The Task 1 fix round runs while the Task 2 implementer works (disjoint files: spec and `tests/traceability` against reporting, cli and chapters); the fixer runs only focused tests and linters — avoids serialising a two-line fix behind Task 2 — if wrong, a lint or test interference would show in Task 2's run.
83. Task 2 Minors 1 (weak assertions: sample count, midnight check, NaT/None cells), 2 (chapter `config_text` untested) and 4 (pd.NA and np.datetime64 NaT cells) go into one polish round with mutation evidence, because RED was missing (tests written after the draft); precedent ruling 40 — one extra round.
84. The missing mutation record for `test_report_odd_values_do_not_raise` is waived: it asserts exact rows, so any non-empty None/NaT rendering changes the string, and the report's `minute == 0` mutation already fails it; the finding was a Minor in origin — if wrong, one weak test stays.
85. Task 4 Minors 1–2 (the README recipe guard and the architecture package guard were satisfied by prose mentions: the plan's "guard passes vacuously"), 3–5 (layer diagram looser than `test_layers`; correlation-import sentence imprecise; carry optional columns omitted) and 6 (new-rule cap clause) go into one polish round — the owner studies these documents — one extra round.
86. The round-2 scoped re-review of Task 4 (a two-line wording change in `docs/architecture.md`) is done by the controller against `test_layers.ALLOWED` instead of by a subagent — proportionate — if wrong, the final Opus review sees the line.
87. Task 5 Minors 8–14 (cheap wording) join fix round 1 next to the 7 Important findings — the owner studies the book — a slightly longer round.
88. The template headings (spec §10.2: maths / Build it yourself / Experiment / The library way) are treated as Important in the Task 6 review, and its 8 minors join the round — one round.
89. The Task 6 writer applies its "Pending shared edits" now (README row, placeholder removal, 09.2 Next link, glossary terms and sort sentence) with the reviewer's corrections (the sort rule ignores punctuation other than hyphens; "Cost penalty" before "Cost per contract"; "Vol attenuation" and "Vol units" before "Vol-adjusted carry") — the Task 5 round touches only 09.1, so the shared files are free — none.
90. (inline in the ledger, Task 5 parked line) A misreading that yields the correct count is not a wrong answer passing: `n_rule_names` computed over config-recipe files only also gives 13, and the prose says "across all example configs" — one exercise accepts a misreading with the same number. (The ledger line gives no cost; this "cost if wrong" was written at the close-out.)
91. The Task 5 round 3 (a stray `# %% [markdown]` glued to prose at 09.1 plus one stale sentence) is re-reviewed by the controller from the diff — proportionate — the final Opus review sees it.
92. Task 7 Minors 2 (NaN wording), 3 (scalar against (1,) shape message), 4 (paper-trade phrasing, a plan requirement), 5 (new long lines, 00.1 header noise) and 6 (05.1 heading overstates) join fix round 1 with the Important finding (the `check_close` array path leaked the expected value through the largest relative difference) — a slightly longer round.
93. One final fix wave covers the Opus review's Important 1–2 (no local `main` in a clean clone/CI; 09.2 Ex 3 copyable from the printed best-of-K table), Minors 1–7 triaged "fix now" (the Task 3 test rename; `make_golden` FileNotFoundError and `refs/heads/main`; Task 6 `stale_carry_codes`) and the other deferred minors go to the handover; Minor 8 (report size) goes to the v3.1 list and Minors 9–10 (the BUG-009 deviation note; stale HANDOVER lines) to this close-out — cheap and in files the wave touches — a slightly larger wave.
94. `docs/handover/m6-sdd-rules/` is renamed to `docs/handover/sdd-rules/` with M7 lessons in each rules file (M7 is the last planned milestone; a v3.1 would reuse it) — a path change in the handover and plan only.

Process decisions of the owner, 2026-11-27: Haiku agents may make the M7 local commits on `develop` (local `add`/`commit` only; no push, amend, stash or `main`); no worktree, as in M0–M6. Owner decisions at plan approval ("Approve, execute"): 1 amend the spec instead of installing `nbstripout`; 2 `check_close` hides the expected value (changed from the default of keeping it); 3 amend the spec instead of adding a `notebook` marker; 4 write the CI workflow now. Ask again for any v3.1 milestone.

**After M7 (2026-11-27):**
95. Ruling: the originals are a tag (`originals`, 318bcab), not a branch tip, and the tooling (`resolve_originals_ref`, the legacy-copy test, `make_golden`) reads only the tag, with no fallback to `main`, because after the merge `main` no longer holds them. Cost if wrong: a clone without tags must run `git fetch --tags` (or `git tag -a originals 318bcab` to recreate it).
96. Ruling (2026-12-01, first CI run): the golden comparison's absolute floor `atol` is raised from 1e-12 to 1e-9 (`tests/golden.py`), because the fixtures were generated on macOS arm64 and GitHub's Linux x86-64 runner differs by a few 1e-12 on near-zero forecasts and positions (recipes 7, 8, 23, 29 failed there); `rtol` stays 1e-9. Cost if wrong: a real mismatch smaller than 1e-9 in absolute size on a near-zero value would pass unnoticed (economically meaningless for forecasts and contracts).
97. Ruling (2026-12-02): CI uses `actions/checkout@v7` and `astral-sh/setup-uv@v10.4.0` (both Node 24; setup-uv no longer publishes moving major tags, so it is pinned to a release), and the build backend pin is widened to `uv_build>=0.9,<0.14` (uv 0.13 warned it was outside the range). Cost if wrong: a future setup-uv fix needs a manual bump.

---

## Part 3: Contract details (M3 to M7)

**Rule-registry contract (spec §5, M3 decision):**
1. A rule `rule(inputs: RuleInputs, **params) -> pd.Series` returns its per-rule forecast **as the original applies it before combination**: scaled, and capped at ±20 only where the original caps at rule level (breakout, value and cross_sectional_carry are uncapped).
2. Forecast scalars are `scalar: float | None = None` parameters (None → the book's value or table); `accel` requires `scalar`.
3. `needs ⊆ {"carry", "universe"}`; prices, vol and the instrument are always provided.
4. Universe rules get `inputs.code` and `inputs.universe` (`Universe.members`, `Universe.peers(code)`; asset classes from config `asset_classes`, else the catalogue).
5. A forecast on a different index than the instrument's working index is aligned with `align_to_index` (forward-fills interior NaNs); positions, buffering and P&L stay on each instrument's own index (NOTE-011).

**M4 optimisation contract:**
1. `position_management.method = "dynamic_optimisation"` (fields `cost_multiplier`, `tracking_error_buffer`, both 0 = the plain chapter 25 greedy search) runs the engine's `_optimise` inside `manage_positions`; `StrategyConfig.round_positions` rounds any method's output to whole contracts. The pure module `trading.optimisation` receives plain series/DataFrames and a covariance lookup; only `backtest.engine` imports `portfolio.correlation` (`trading` may not).
2. Positions under the optimiser live on the **common index** of all instruments (`portfolio.correlation.common_index`), not on each instrument's own calendar (NOTE-014); contrast NOTE-011 above.
3. Data rules of the optimiser: every input is read **strictly before** the date (`timeseries.values_before`); NaNs are dropped per input (BUG-025: interior gaps keep the last known value); a missing pair correlation between two assets with data is 0 (BUG-026); a direct NaN pair in the pure functions raises `ValueError`; non-finite optimal/price/FX/cost means "without data"; unit costs are zero when `cost_multiplier` is 0.
4. Recipes `25` (plain), `25-costs-buffering` and `tactic4` (chapter 11 backtest of SP500 and US10 plus `portfolio.risk`: position weights and expected portfolio risk from the same covariances; the risk calculation is the port's own, NOTE-018).

**M5 event-simulator contract (`afts3.backtest.event`, spec §3.2):**
1. `simulate_trades(hourly_price, values, order_function, spread)` walks the hourly stamps from the second on. The order function receives a `Bar(date, price, position, values)`; the price and every entry of `values` are the last row **strictly before** the bar's stamp (`timeseries.values_before`), so a bar never sees its own row.
2. Orders posted on one bar are tried on the next price: market orders pay the whole spread (NOTE-022), limit orders fill at their limit when the next price is beyond it (NOTE-023), and an unfilled limit lasts one bar. **One fill per bar**: `fill_orders` takes the first order that fills, and two orders that both fill raise ("Impossible…", the original's check). The fill is stamped with the bar at which it happens, one bar after the price it used (NOTE-020; only the stamp is late).
3. A NaN price skips the bar (nothing filled, the order function is not called, pending orders stay); an infinite price raises `ValueError` naming the date, as does an order function that does not return a list of `Order`. A limit order needs a finite price (BUG-031). The index must be sorted and unique, `spread` finite and not negative; fewer than two bars give `[]`.
4. **Daily inputs reach the loop through `known_next_day`** (BUG-028): each daily value is re-stamped 24 hours later, so it counts as known from the next midnight, valid whatever the time of day the daily price stands for (NOTE-026). Equilibrium and price vol are aligned to the hourly index and read at the previous hourly stamp, so the first bar of each day sees the daily row before the latest known one (2 174 of 21 093 SP500 bars); average position, trend sign and attenuation are read directly. Faithful to the original, conservative, no look-ahead.
5. A bar whose inputs are not all finite posts no order. Coinciding or crossing limits after tick rounding are not posted (BUG-030, checked after the ±20 and trend filters); with the forecast zeroed no limit orders are posted (BUG-029, overlay variant only). A NaN trend forecast keeps the last known sign where the original would close the position.
6. P&L from trades (`pnl.perc_returns_from_trades`) exists only on trade dates, marked at trade prices, as a percentage of fixed capital, reusing `perc_returns_with_costs` (NOTE-021); recipes use monthly statistics only. Recipes `26` and `27` run SP500_micro as the originals' `__main__`; US10 and US2 are in `chapters.MEAN_REVERSION_SETTINGS` for experiments. Run time about 0.4 s per recipe for the loop, a few seconds with data loading.
7. `forecasts/rules/mean_reversion.py` holds `equilibrium`, `price_vol`, `mr_forecast`, `optimal_position`, `limit_price` and `apply_overlays` as plain functions. It is **deliberately not registered** (`@register`): the daily engine cannot run it, the event simulator does. Layering is unchanged: `backtest.event` receives plain series.

**M6 synthetic-instrument contract (`afts3.backtest.synthetic`, config section `synthetic`, spec §3.2 and §6):**
1. Config `synthetic: {CODE: {components: [[code, ratio], ...]}}`, **base component first**; ratios are **price points** (the synthetic price is the ratio-weighted sum of the components' adjusted prices), so one synthetic contract is `ratio × M_base / M_i` contracts of component i (NOTE-027). `prepare_inputs` (the only repository reader) reads the components and calls `synthetic_prices`, `synthetic_carry` and `synthetic_instrument`; every later stage runs unchanged.
2. **Price-difference vol is required config-wide:** a config with a synthetic must set `vol.use_perc_returns: false` (BUG-032: the price can be at or below zero, so percentage vol is meaningless). The setting applies to every instrument of the config, so the ordinary instruments of a mixed config move to price-difference vol too (SP500_micro alone: Sharpe -0.009 and annualised std 0.056 with percentage vol, 0.022 and 0.065 with price differences).
3. **Explicit cost:** `cost_per_contract` on the instrument entry; a synthetic has no catalogue costs (`synthetic_instrument` leaves tick, snapshot and costs `None`).
4. **Explicit asset class under universe rules:** a synthetic does not join its base's asset class. A config using a universe rule must give the synthetic its own `asset_classes` entry, otherwise the engine raises.
5. **Equal contract spacing:** `synthetic_carry` annualises the summed `price − carry` once with the base's spacing, so on every complete carry row (every leg has a price and a carry) each leg's spacing (years from price contract to carry contract, `contract_year_fraction`, so −100 and −8 900 raw are both one month) must equal the base's, else `ValueError` naming synthetic, leg and first date; a missing contract date of a non-base leg on a complete row raises a separate error naming the missing date (NOTE-028). **Stricter than the original**, which annualises silently.
6. **Outputs on the synthetic's own dates:** the original sized positions on the base's calendar (0 before the synthetic starts, held over dates without a synthetic price); the port does not reproduce that (NOTE-011 extension). `tests/regression/test_recipes_ch28_30.py` adapts the golden compare narrowly: it asserts the port has no dates beyond the golden's, reindexes onto the golden's index and uses `unpriced_rows_ok` for the buffered position only.
7. Component Instruments reach the engine with `instrument_code` = the component code (VIX_C1, VIX_C2 and VIX_C3 resolve to the one VIX instrument, spec §13 C5). A constant (or rounding-dust) synthetic price raises (relative tolerance); `pd.concat(axis=1)` uses `sort=True`.
8. NOTE-029: `quant_ratio_upper` of recipes 30 and 30-spread differs from the golden by float dust on flat days (skipped narrowly in the compare, covered by a dust-free test, as NOTE-019).

Other facts: layering is enforced by `tests/traceability/test_layers.py`; golden masters are generated only by `uv run python tools/make_golden.py <id…>` (variant ids `<id>@<BUG>[+<BUG>…]` = original with exactly those fixes); `tests/golden.py` has a narrow `unpriced_rows_ok` option (NOTE-011) and the shared "fixed output differs from original" check compares only where both are non-NaN. Recipe 25-costs-buffering skips `quant_ratio_upper` for aggregate, sp500 and us2 in the golden compare (NOTE-019).

**M7 reporting contract (`afts3.reporting`, `afts3.cli`):** `write_report(result, out_dir, title, info=None, config_text=None)` writes `report.md` with the sections info, **Sample** (the period of the main return series), **Statistics**, **Other results** (the `extra` statistics group), **Plots**, **Outputs** (every output that is not a `perc_return*` series, as tables; a Series is shown by its values, not by its name) and **Config** (YAML, for `afts3 backtest`). A result without returns writes no plots or `returns.parquet` and deletes stale ones. `format_cell` renders NaT, None, pd.NA, bool and Timestamp cells without raising; a daily index prints as a date. `afts3 chapters` lists the recipe ids in `chapters.recipe_ids` order (`25-costs-buffering` after `25`, `30-spread` after `30`) with full titles. M7 changed no recipe result: regression stayed 55/55 with unchanged tolerances.

---

## Part 4: Since 2026-12-24

- **101** The branches `feature/pysystemtrade-integration` and `feature/enhancements-20261220` are merged into
  `feature/enhancements-20261224`, at the owner's request. Work goes on there, in the one folder `afts3`; the worktree
  `afts3-enhancement` is removed (owner decision of the same day).
- **102** IB work is parked until the owner's account is ready, at the owner's request; the settings stay
  placeholders in both repositories (`docs/runbooks/ib-setup.md`).
- **103** The freeze on Stage C's code (enhancement plan, "Rules that follow from this", rule 1) is lifted until
  the first IB run. Why: its aim was that the evidence for ADR-001 describes the merged code; there is no
  evidence yet, and the merge already brought changes to that code. Cost if wrong: none before the first run.
- **104** The three handover files became one; the rulings and contract details moved to this file instead of
  being cut, because the specs and plans cite them. Cost if wrong: one file to fold back.
- **105** The book keeps notebooks only, at the owner's request. Its two helper modules moved into the package as
  `afts3.book`, because all 101 notebooks import them. Cost if wrong: two files to move back.
- **106** Commits carry the co-author line of the model that controls the session, not always "Claude Opus 5.5" as
  v3.0 ruling 3 and the older plans say. Why: the line should name the model that did the work. Cost if wrong:
  cosmetic.
