# AFTS3 — Handover

Date: 2026-11-27. Written by Claude Code (Opus 5.5 controller with Sonnet 5.5 implementers and reviewers and Haiku committers) at the end of milestone M7 and of v3.0, for the next agent.
Owner: septem9907. Repository: `/Users/septem9907/Documents/Projects/quantdev/afts3`.

Read this first, then the documents in §2. Everything here is also in git; this file is the map.

**Update 2026-12-07:** after v3.0 the owner started the pysystemtrade integration. §0 is its handover (Stages A–B complete; Stage C / M10 agent tasks complete, owner steps next); §1–§9 below are the v3.0 handover and still hold, except that the repository now has a GitHub remote (`origin`, `septem9907/afts3`) with CI on `develop`.

---

## 0. Current work: AFTS3 × pysystemtrade integration (Stages A–B complete; Stage C agent tasks complete; owner steps next — 2026-12-07)

**Next agent or owner, start here:** the agent-doable part of Stage C (M10) is finished and reviewed; **nothing of M10's gate is claimed**, because the gate needs the owner's bootstrap and first supervised daily cycle (plan Task 17 Steps 1–3 and 5). Do the **owner's next actions** below in order. An agent has no IB, MongoDB or Gateway step to run: it may check outputs the owner pastes, write the ADR from the evidence (Task 17 Step 3) and close the stage (Step 5). Do not push and do not open pull requests: the owner does both. Do not touch `../pysystemtrade`; its bridge files are the owner's to review and commit. Execute any later work with superpowers:subagent-driven-development (Opus controller; Opus implementers for complex or silent-error tasks, Sonnet for easier ones and for books; Haiku for commits with explicit file lists and the exact trailer; Opus whole-stage reviews).

The plan's SDD workspace is git-ignored scratch (the skill's `sdd-workspace` script prints its path) holding the controller's ledger, briefs and reports. Everything binding in it is copied into this section; do not look for it in git.

Documents: `docs/intent/intent-pysystemtrade-integration.md` (rev 2, accepted) → `docs/spec/spec-pysystemtrade-integration.md` (accepted; amended at plan approval, at the Stage A gate, in Stage B and in Stage C: §6.3 order, §6.6 for the hook's checks, §13 C3 and C9) → `docs/plan/plan-pysystemtrade-integration.md` (accepted 2026-12-04; Stages A and B done; Stage C agent tasks done). Also `docs/parity-log.md` (PST-001…PST-018), `docs/pysystemtrade-map.md`, `docs/runbooks/pst-bootstrap.md` and `docs/runbooks/pst-daily-cycle.md`.

| Item | State |
|---|---|
| Branch | `feature/pysystemtrade-integration`, cut from `develop` at `0ce08b4`; M10 commits `21dfca2..fd138df` (below). **Not pushed; no pull request** (D11); the owner has not opened Stage A's, B's or C's. |
| Stage A (M8) | Tasks 1–7 (up to `1bd64c3`): package `afts3.integrations.pysystemtrade` (`PINNED_COMMIT`, `runner` with `check_pin`, `formats`, `store.write_store`, `repository.PstParquetRepository`, `export.export_csv`), driver `tools/pst/csv_to_store.py`, round trip test, notebook 10.1. |
| Stage B (M9) | Tasks 7b–10 (`e508adc..059f779`): pysystemtrade's day rule, `check_pin` for a bridge branch, NOTE-030, `pst_system_config`, parity fixtures `p1-ewmac` and `p2-ch11`, three-layer parity tests, PST-005…PST-018, 28 map rows, notebook 10.2. |
| M10 commits | `21dfca2` check_pin refuses modified config files; store carry follows pysystemtrade's daily mean (PST-017) · `ef83e59` latest target positions and buffer bands · `e516ee3` targets file schema and `afts3 pst positions` · `a1edf00` targets file review fixes · `ef37f3d` latest_targets refuses a non-finite average position · `714a6e0` carry mean tested on negative contract distances · `b49def2` daily-cycle runbook, step 1 (the paper-account guard) · `54e9815` Stage C refresh (parked Stage A–B findings) · `51d3fd5` reconcile AFTS3 targets with pysystemtrade's strategy positions · `a1f2815` reconcile tests every row against its band · `473d457` reconcile line length, strategy names with spaces · `b6bba99` paper strategy config, bootstrap and daily-cycle runbooks · `0c7467a` notebook 10.3 · `0d4a3b9` notebook 10.4 · `a094921` runbook review fixes · `2c7d96f` reconcile skips partial targets files · `4dcde39` 10.4 review fixes · `539c71c` 10.3 review fixes · `fd138df` Stage C review fixes (reconcile reads no record as position 0; pathspec fork commit; docs aligned). |
| Fork (uncommitted) | Branch `feature-afts3-bridge` in `../pysystemtrade` at the pin, created by an agent with the owner's go; files for the owner to review and commit: `afts3_bridge/{__init__,paper_guard,check_paper_account,run_system_afts3,targets,report}.py`, `afts3_bridge/examples/{private_config,private_control_config}.yaml.example`, `afts3_bridge/tests/{__init__,test_paper_guard,test_run_system_afts3}.py`, `AFTS3-PATCHES.md`. |
| Sibling state | `git status --short --untracked-files=all` at 2026-12-07: ` M .gitignore`, staged `D  CLAUDE.md`, `?? check-top.ipynb` (the owner's own, untouched) plus the bridge files above. HEAD `e70f2c8` (the pin) on `feature-afts3-bridge`; nothing committed there. |
| Gate counts | In tree at `fd138df` (2026-12-07): `uv run pytest -q` 1330 passed, 30 skipped; `-m regression` 55; `-m parity` 170; `AFTS3_PST_ROOT=… -m pysystemtrade` 29; ruff, black (162 files) and isort clean; book 101 passed (6:26; 97 plus 10.3, 10.4 and their solutions); fork `afts3_bridge/tests` 97 passed (one DeprecationWarning from PyPDF2, imported by pysystemtrade itself); upstream's own baseline at the pin 103 passed / 40 skipped / 3 xfailed. Clean clone at `539c71c` (whole-stage reviewer): 1326 passed, 30 skipped; parity 170; regression 55; linters clean; `-m pysystemtrade` 29 (the fix wave `fd138df` added 4 tests). |
| Reviews | Every M10 task reviewed (Opus for the fork, the hook, the carry, the runbooks and the stage; Sonnet or Haiku for the rest); the whole-stage review was "with fixes" (0 Critical, 2 Important, 8 Minor), one fix wave `fd138df`, scoped re-review clean. No path lets a wrong band or a non-paper session reach optimal positions without a refusal. |
| Fixtures | Regenerate only with `AFTS3_PST_ROOT=../pysystemtrade uv run python tools/make_pst_parity.py <case>`; never by hand. |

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

**The owner's next actions, in order.**
1. **Review and commit the fork** on `feature-afts3-bridge` with the pathspec form (the staged deletion of `CLAUDE.md` must stay out; a plain `git commit` would include it and AFTS3's `check_pin` would then refuse every command): `git add afts3_bridge AFTS3-PATCHES.md && git commit -m "…" -- afts3_bridge AFTS3-PATCHES.md`, then `git show --stat HEAD` (only `afts3_bridge/…` and `AFTS3-PATCHES.md`). Details: `docs/runbooks/pst-bootstrap.md`, Step 0.
2. **Re-install the sibling and check the import** (plan Task 13 Step 5): `uv pip install -e ".[parquet,dev]"` in `../pysystemtrade`, the import check from outside the checkout, then `.venv/bin/python -m pytest afts3_bridge/tests -q` (explicit path; upstream's plain `pytest` does not collect it); then `uv run afts3 pst check` in AFTS3 (`pinned: yes`).
3. **Confirm the paper-account id form** with the Gateway logged in: `.venv/bin/python -m afts3_bridge.check_paper_account --show` (ids appear on the terminal only). Then set `PAPER_ACCOUNT_PREFIXES` in `afts3_bridge/paper_guard.py` — one constant, a tuple of non-empty strings such as `("DU",)`; never derive it from a live id — and update the default-refusal test (Ruling 34).
4. **MongoDB, the Gateway on the paper port, and the private config from the templates** (`afts3_bridge/examples/*.example`): bootstrap Step 1 (the paper port 4002 is IB's documentation, not the pin; pysystemtrade falls back to 4001, IB's live port, if it cannot find its private config).
5. **The bootstrap runbook to its exit check** (`docs/runbooks/pst-bootstrap.md`, Steps 2–9; owner steps run the IB commands).
6. **The first supervised daily cycle with reconcile** (`docs/runbooks/pst-daily-cycle.md`, including its "First IB run checklist"); stop the cycle after any hook critical.
7. **Then ADR-001 (Task 17 Step 3) and the Stage C gate (Step 5):** commit `docs: close Stage C (M10)`, ask for push and the pull request; the owner merges `feature-afts3-bridge` into the fork's `develop`. Stage D (weeks of paper trading) starts from its own intent or plan.

**Open owner decisions.**
- A wall-clock freshness check in the hook: refuse targets whose `price_date` is older than the expected business day. It would close the gap measured in review (an all-instruments NaN last business day is accepted silently with the previous day's targets; the runbook's `check_fresh.py` after steps 3–4 covers it by discipline). Not in the spec; recommended before Stage D.
- A guarded entry point for the order processes before Stage D: `run_stack_handler` and the other order processes are guarded only by the runbook's paper-account check in the same shell.
- Hook refusal wording (Ruling 62): the refusal says "delete its optimal-position entry" where the runbook moves the Parquet file by hand (no delete exists at the pin); fix when reviewing the fork (a wording and test change).
- Whether to keep or drop the "when this was written" `CLAUDE.md`/`.gitignore` example in the pathspec text (harmless).

**Deferred minor findings still open** (letters from the ledger):
(bc) targets file `_float`/`_day` refuse numpy ints, float32 and `datetime.date` (the types `latest_targets` produces pass); (bd) no directory fsync after the rename of the targets file; (be) a failed rename can leave an empty `--out` folder; (bg) an exception inside `data.log.critical` escapes the guard as a crash, not a pass; (bh) the malformed-rule reason prints the rule's repr; (bi) an `.iloc[-1]` mutant on the band lookup in `latest_targets` survives (equivalent on engine inputs, Ruling 47); (bk) seven ranged parity tolerances and every range end measure 0 rows but keep `RANGE_SLACK_ROWS` 1; (bl) a lone `forward_contract` on a dropped row loses an id (docstring note); (bm) the refresh wraps only `ValueError`, and the raw column is checked; (bn) a monkeypatch of `runner.subprocess.run` is process-wide (restored); (bo) `export` reads `daily_prices` twice per instrument; (bp) `reconcile.py:170` is over 88 columns behind a pragma; (br) the hook compares neither `strategy_config` nor `pysystemtrade_commit` of the file; (bu) the runbook's freshness example date is hand-typed; (bv) a targets folder holding only partial files exits 2 with "holds no targets *.json file" without naming them; (bx) 10.3's Exercise 2 setup shows `mixed_ends`, so the answer can be derived from the code (and 10.4's Exercise 3 `breaks_utc` equals the New York count). Also: no `strategy_positions/` folder at all still exits 2 (pysystemtrade creates it at step 9's first read; an empty folder proceeds); 10.3 says only "read as 0" and does not teach the `recorded` column (Ruling 61); the retiring-an-instrument procedure is untested without IB and MongoDB.

**Rulings made on the owner's behalf** (each: what; why; cost if wrong). The plan cites 10, 13, 14, 17, 18, 20–22 and 30–62 where marked. Rulings 1–29 are M8–M9; 30–62 are M10.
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

**Rulings of M8** (each in the ledger with its cost if wrong): (1) work in the existing checkout on the feature branch; (2) `MULTIPLE_COLUMNS` in S§4.1's CSV order; (3) the controller created the sibling `.venv`; (4) implementers never commit, Haiku commits explicit file lists; (5) Minor findings parked for one fix wave; (6) the daily rule is each column's last valid value per day; (7) the round-trip claim narrowed under NOTE-001; (8) position comparisons use atol 1e-12 plus rtol 1e-12; (9) the whole-stage fix wave's scope.

**M8 lessons** (also in the sdd-rules files):
- *Look-ahead breaks prefix equality.* NOTE-001 deflates every day's cost by the final vol; list every quantity computed from the whole series before claiming equality up to a date.
- *NaN that a data decision allows travels through the engine silently.* Check what the engine does with NaN on the last row of each input.
- *Test readers on production-shaped data.* Stores from AFTS3's own calendar hid the last-row rule and the weekend and NaN-only days of an IB-built store.
- *CI must see what only the sibling test checks:* it needs its own schema asserts.
- macOS `git grep -E` has no `\b`; use `([^A-Za-z0-9_]|$)`. Markdown table cells may hold escaped pipes; split rows on unescaped `|` only.

**M9 lessons** (also in the sdd-rules files):
1. A parity test needs layers; one bound per instrument and date range, with guards for tightness and range ends.
2. Measure before dispatch (the pre-flight found EURUSD's Sunday rows and a plan path that did not exist at the pin).
3. Parse git porcelain with `-z` from unstripped output and test against real git; map rows name the function the tests call.
4. Put the exact trailer in every commit dispatch; API usage limits stop agents mid-run, so resume them with `SendMessage`.

**M10 lessons** (also in the sdd-rules files):
1. API limits (5-hour and weekly) stopped agents four times: check the trees, then resume each agent with `SendMessage`.
2. The controller sent two truncated dispatch prompts: stop the agent at once (`TaskStop`) and check that nothing changed.
3. Haiku committers repeatedly attempted session hand-off tools (always denied): every commit prompt now says "do not call session, hand-off or task tools".
4. Book writers dispatched while a code fix round ran described the old behaviour: dispatch writers after the code they describe is reviewed, or re-align in the book review.
5. A scoped re-review that did not run the linters missed an E501: re-reviews run ruff, black and isort.
6. Uncommitted fork work needs a snapshot of the reviewed files before each review so fix rounds have a diff base.
7. Cross-task contracts (the hook's `.partial.json` against reconcile's glob; reconcile's `missing` against pysystemtrade reading no record as 0) only show when one agent reads both sides; the whole-stage review found the second.
8. Reviewers who ran pysystemtrade's own reader (the order generator) end to end gave the strongest evidence.

---

## 1. Where things stand

**v3.0 is complete** (all milestones M0–M7 done); what remains is the owner's decisions (§5, §7). Counts below come from a **fresh `git clone` of `develop`** run on 2026-11-27 (`uv sync` there, then the commands in the audit table), not from the working checkout.

| Item | State |
|---|---|
| Branches | `main` = v3.0, merged from `develop` on 2026-11-27 with the owner's approval. The original Carver code and CSVs exactly as received are the annotated tag `originals` (`318bcab` = `09e79fc` + the intent); **never move or delete the tag**. `develop` continues to carry work. (At v3.0 there was no git remote; since then `origin` is the public GitHub repository `septem9907/afts3`, see §0.) |
| Milestones | **M0 foundation ✅, M1 core pipeline (ch1–11) ✅, M2 portfolio construction ✅, M3 forecast rules ch12–24 + strategy allocation ch16 ✅, M4 dynamic optimisation (ch25, costs/buffering variant) + tactic4 ✅, M5 hourly event simulator and mean reversion (ch26–27) ✅ (2026-11-26), M6 relative value / synthetic instruments (ch28–30) ✅ (2026-11-27), M7 finish (guards, reporting polish, README, `docs/architecture.md`, book Part IX, CI workflow) ✅ (2026-11-27).** |
| Original files ported | **36 of 36** (`docs/chapter-map.md` is at 100%; "Not yet ported" is empty). |
| Tests | `uv run pytest -q` in the clean clone: **793 passed** in 55 s (every collected test: unit, traceability, integration and regression; no xfail). `uv run pytest -m regression -q`: **55 passed**, 738 deselected (the golden-master tests, 29 s). Ruff, black and isort clean on `src tests tools` (124 files). |
| Book | Parts 0–IX complete: **46 notebooks, each with a solution, plus the template** — `uv run pytest --nbmake book book/solutions` collects 93 items (46 + 46 + `_template`) and all **93 passed** in 8:57 in the clean clone (about 6 minutes in the working checkout). Part IX (09.1 running AFTS3, 09.2 trusting a backtest, 09.3 paper trading and operations, with the book wrap-up) is new in M7. |
| Bug log | BUG-001…BUG-032 (32 entries: 26 fixed, 1 kept, 5 open), NOTE-001…NOTE-029 (29), MIG-001 — see `docs/bug-log.md` (summary table at the top). No BUG or NOTE was added in M7 (M7 changed no results); its entries were completed (every `fixed` entry now names a test). |
| CI | `.github/workflows/ci.yml` (lint, test and book jobs; `uv sync --locked --python 3.12`). At v3.0 it could not run (no remote); since the GitHub remote was added it runs on pushes and pull requests to `develop` (first run 2026-12-01, §6). |

### I§6 audit (success criteria of the intent, plus the CI requirement of spec §11.3)

All commands below were run in the clean clone unless noted; "tests" counts every collected pytest item.

| Criterion | Evidence (command → result; file or test) | Status |
|---|---|---|
| `uv sync && uv run pytest` green on a clean checkout; recipes reproduce the originals except logged deviations | `git clone` → `uv sync` → `uv run pytest -q`: 793 passed; `uv run pytest -m regression -q`: 55 passed (golden masters: 55 fixture folders, 36 plain ids and 19 variant ids `<id>@BUG-…`; `tests/regression/test_recipes_*.py`, tolerances and skips documented per recipe, each skip citing a bug or note ID) | ✅ |
| Bug log lists every bug; every *fixed* entry links to a test | `tests/traceability/test_chapter_map.py`: `test_bug_log_summary_and_entries_match` (summary table = entries) and `test_fixed_bug_entries_name_existing_tests` (every `fixed` entry's Fix location names a test function that exists; 26 entries are `fixed`). The guard checks function names only: a parametrise id or a skipped test is not checked (§9). | ✅ |
| Chapter map covers every original function (test); every chapter has a runnable recipe | `test_ported_sections_cover_all_symbols`, `test_ported_files_have_recipes`, `test_all_files_ported` (36 of 36) in `tests/traceability/test_chapter_map.py` | ✅ |
| No CSV; all data from Parquet via one interface | `tests/traceability/test_repository_hygiene.py::test_no_csv_outside_fixtures`; `git ls-files` lists 8 `.csv` files, 0 outside `tests/fixtures/csv/` (the copy of the originals in the tag `originals` has the full CSVs). Data go through the `Repository` protocol and `ParquetRepository` (`tests/traceability/test_layers.py::test_only_chapters_and_cli_import_parquet`) | ✅ |
| Warning-free on pandas 3 | `pyproject.toml` `filterwarnings = error::FutureWarning:afts3, error::DeprecationWarning:afts3`: a warning from `afts3` fails a test; the whole suite passes with it. | ✅ |
| Any chapter's strategy runs from a config in one command | `uv run afts3 chapter <id>` runs every one of the 36 recipe ids (measured at the start of M7, about 1.9 s each, exit 0); 28 YAML configs run with `uv run afts3 backtest <config.yaml>`. Recipes without their own config are runners: 1–3 (single-contract demos before configs exist), 15 (the original runs no backtest), 16 (two configs and the allocation), 26–27 (spec FR-13), `correlation`, `4-handcrafting`, `4-selection`. Documented in 09.1 and in the README recipe table (`test_readme_lists_every_recipe`) | ✅ |
| Every notebook executes in CI; exercises with checks; separate solutions | `uv run pytest --nbmake book book/solutions`: 93 passed (46 notebooks, 46 solutions, the template). Exercises use `book/_checks.py` (`check_close` hides the expected value); the hygiene test scans every notebook. CI job `book` runs this command; **CI itself has not run (no remote)** | ✅ locally; ⏳ CI |
| CI workflow exists and runs lint, test and book (spec §11.3) | `.github/workflows/ci.yml` has three jobs running `uv run ruff check`, `black --check`, `isort --check-only` (lint), `uv run pytest -q` (test: unit, traceability, integration and regression) and `uv run pytest --nbmake book book/solutions` (book). `tests/traceability/test_repository_hygiene.py::test_ci_runs_the_documented_commands` checks every AGENTS.md command against a step's own `run` line (`test_ci_check_detects_a_missing_test_job` shows it fails when the test job is deleted). Unit + regression finished in 55 s (NFR-06 asks for under 3 minutes) | ✅ file and commands; ⏳ first run needs a remote |
| Learning outcome: the learner can explain and implement sizing, trend + carry, costs and buffering, dynamic optimisation | The owner's judgement. 09.3 ends with a wrap-up that maps each of the four outcomes to the notebooks that teach it, with one computed cell per outcome (`book/09_3_paper_trading_and_operations.py`) | owner to judge |

## 2. Read in this order

1. `/Users/septem9907/Documents/Projects/quantdev/CONSTITUTION.md` and `AGENTS.md` (workspace rules) — then `afts3/AGENTS.md` (project rules; `afts3/CLAUDE.md` imports it).
2. `README.md` (what AFTS3 is, install, recipes table, rule example — guarded by tests) and `docs/architecture.md` (layers, package map, daily pipeline, contracts, data, tests, where to add things).
3. `docs/intent/intent-afts3.md` — the owner's goals and decisions (rev 2, accepted).
4. `docs/spec/spec-afts3.md` — requirements and design. §5 records the **M3 rule-registry contract** (see §4 below); §3.2 and §6 describe `backtest/synthetic.py` and the `synthetic` config section.
5. `docs/plan/plan-afts3.md` — roadmap of milestones M0–M7 and the per-file porting loop.
6. `docs/plan/plan-m0-foundation.md` … `plan-m7-finish.md` — the executed plans (templates for v3.1). `plan-m3-forecasts.md` has the recipe table and the **scale test**; `plan-m4-optimisation.md` the optimiser design; `plan-m5-fast.md` the ch26–27 facts and simulator design; `plan-m6-relative-value.md` the ch28–30 facts and the synthetic-instrument design; `plan-m7-finish.md` the I§6 audit as planned, the guards and the owner decisions of M7.
7. `docs/bug-log.md`, `docs/chapter-map.md` — the two traceability documents the owner studies.
8. `book/README.md` — how the book works and its index.

## 3. How the work is done (keep doing it this way)

**Process (owner's ANT-SDLC):** intent → spec → plan → build → test → review, each stage a committed artifact. For each new milestone: write `docs/plan/plan-mN-<topic>.md` with the superpowers *writing-plans* skill (Global Constraints with exact values, Review Focus, tasks with Files / Interfaces / TDD steps), get the owner's OK, then execute.


**Execution (superpowers *subagent-driven-development*), as the owner set it up for M3 to M7:**
- The controller (Opus) orchestrates and owns quality; **Sonnet** subagents implement every task (code *and* book notebooks); **Haiku** subagents make the git commits (implementers never commit — they list their files, Haiku stages exactly those and commits with the given message). In M4 the owner authorised Haiku local commits after the auto-mode classifier denied one subagent commit; in M5 the owner's request and the plan approval (2026-11-26) authorised them again, for M6 the plan approval ("Approve, execute", 2026-11-26) did, and for M7 the plan approval of 2026-11-27 did (local `add`/`commit` on `develop` only; no push, amend, stash or `main`). If a commit is denied, ask the owner; never work around it. **Each approval covered one milestone:** ask the owner again for any v3.1 milestone.
- Per task: brief (skill's `task-brief` script) + shared rules files → implementer → Haiku commit → reviewer on a diff package → fix rounds by the same implementer (resume it with `SendMessage`) → scoped re-review → next task. At the end: one Opus whole-branch review, one fix wave, docs, handover.
- Reviewer choice that worked in M4 to M7 (in M7 an Opus whole-branch review found the clean-clone/CI defect, see the M7 lessons below; in M6 Opus found both Important code findings, the synthetic's inherited asset class and its inherited contract spacing, which the Sonnet implementer and the pure-function tests had passed): **Opus** for the engine task, the simulator and strategy tasks and the whole-branch review. In M4 they found BUG-025 (liquidates and rebuys over a data gap) and BUG-026 (freezes the portfolio); in M5 the simulator review found the silent fill (a NaN or infinite price or limit, BUG-031) and the strategy review the silent-zero P&L (a bad final daily price or FX rate), all of which Sonnet reviews of the pure functions had passed. **Sonnet** for book reviewers and for the first review of pure functions; **Haiku** for small scoped re-reviews.
- **The controller's own data check beats the plan.** In M5 the plan said the daily price was "the last price of the day"; the controller's check of the data in the Task 1 review showed that its time of day varies by year and instrument (NOTE-026), so the claim was corrected and BUG-028's wording changed. Measure the originals before planning and re-measure what the plan claims.
- **Parallelism that worked in M5:** a review runs in parallel with the next writer when their files are disjoint (code review with a book task; the final fix re-review with the docs writer), and commits use explicit file lists. Bug-log edits are the one shared file: let one agent at a time own it.
- When RED evidence is missing (tests and code written in one pass), require **mutation evidence** in the fix round: break the code, show the test fails. Run mutations under a timeout (`perl -e 'alarm 60; exec @ARGV' …`) and leave no background shells: an infinite-loop mutation left an orphan pytest in M4 that had to be killed.
- Book reviewers **execute the notebooks in scratch copies** (not only read them). A reviewer and the next task's writer can run in parallel when their files are disjoint (M3 and M4 both did; commit with explicit file lists).
- Shared rules files that made dispatches short and consistent: `implementer-rules.md`, `reviewer-rules.md`, `book-rules.md`, `book-reviewer-rules.md`, each with a "Lessons" section from the M3–M7 reviews, plus `review-package.sh`. They are in `docs/handover/sdd-rules/` (renamed from `m6-sdd-rules/` at the close of M7, each file now with an "M7 lessons" section); its `README.md` says how to copy them into the new milestone's workspace (`<WS>`) and how to extract `context.md` from the plan.
- Ledger `progress.md` in the plan's git-ignored workspace folder ( created with the skill's `sdd-workspace` script). Record every decision as `Ruling: <what> — <why> — <cost if wrong>` and report all rulings to the owner. Each milestone's workspace is git-ignored and may be deleted at close; its rulings are in §8.
- Review packages exclude golden fixtures, `.ipynb` and data (they bloat them); `.py` notebook sources are included.
- If a subagent dies on an API rate limit, its partial work stays on disk: resume the same agent with `SendMessage` once the limit resets (M3 twice; M4 during the Task 7 re-review and the Opus final review; M5 twice: the Task 1 implementer died on an OAuth 401 and the Task 6 reviewer on a rate limit, and both were resumed with `SendMessage` and finished their work; M6 once: the Opus final reviewer hit the 5-hour limit mid-run and continued after the reset).
- **M6 process lessons:** (1) *Do not forbid an implementer to touch a file that a later step must change.* The implementer of the integration step was told not to edit `synthetic.py` while its review ran and blocked on a two-word fix (`sort=True`); lift the restriction as soon as the review closes and say so in the dispatch. (2) *Parallel book writers with shared files:* the second writer leaves README, glossary and "Next"-pointer edits in a "Pending shared edits" section of its report and applies them after the first writer's review closes (worked in M6). (3) The final review can start while a book fix round runs, if the reviewer is told which findings are under fix and the fix gets its own scoped re-review. (4) *Re-measure every count a bug-log entry states, in the re-review:* two NOTE counts were wrong (NOTE-029's dust counts and mechanism; NOTE-011's "384 before the start" was 296 + 88 holidays) and NOTE-028 mixed dates present in every table with dates with a finite price on every leg (8 390 against 8 388); say what a count counts. (5) Book notebooks read golden fixtures as parquet by path with a printed skip when missing (the 07.3 pattern); never `sys.path` plus `tools` imports. (6) A residual minor found by the last re-review (a missing contract date reading as a spacing mismatch) was parked into the close-out as a fix with a test rather than a second fix wave.
- **M7 process lessons:** (1) *Parallel reviews beside the next implementer on disjoint files worked* (Task 1's review beside Task 2, Task 4's beside Task 5's writer, Task 5's beside Task 6's writer with README, glossary and "Next" edits held as "Pending shared edits"); a fix round of a code task can also run beside the next implementer if the fixer runs only focused tests and linters. (2) *The book-hygiene test scans every notebook,* so a book writer and a full-suite run by another agent in the same tree interfere: run only focused tests while a book writer works, and run the full suite at the gates. (3) *A whole-branch Opus review found the clean-clone/CI defect that every task review had missed:* a fresh clone has no local `main`, so `test_legacy_copy_matches_main` and `test_worktree_removed_on_failure` failed and the CI test job would have been red. **Always run the clean-clone check (`git clone`, `uv sync`, the documented commands) before claiming I§6.** (4) *Reviewers must try naive answers to the exercises* (copy the printed table, a constant, the dictated expression, a guess): the book reviews found several exercises that those passed, and the fix rounds reworked them; `check_close` now hides the expected value, arrays included (one wrong element must not reveal itself through a largest-difference hint). (5) *Every new guard needs mutation evidence* (break the input, show the test fail): the CI guard, the README and architecture guards and the bug-log guard were first satisfied vacuously by a prose mention or a substring of another step. (6) *Haiku committers with explicit file lists* made every M7 commit; implementers never commit. (7) Count what a count counts: the test totals above are items collected, the book's 93 are notebooks plus solutions plus the template.


**Per-original porting loop** (roadmap): golden fixture from the original → read the original, log suspected bugs **before** fixing → TDD the new functions (docstring `AFTS: chN · original: <file>.<fn>`) → recipe + regression test → chapter-map rows → notebooks + solutions → commit.

**Rules that bite:**
- Commit trailer on every commit: `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>` (whatever model did the work — ruling M0-3).
- Never amend, squash, rebase, stash or force anything without the owner's explicit request (constitution).
- Fix a bug in the original only when its intent is clear; otherwise keep the behaviour and log it `open`. Every deviation cites a bug-log ID. The pre-registered **scale test** (plan-m3 Global Constraints) decides "is this a scaling bug?": mean |forecast| before any cap; a candidate fix is adopted only if it lies in [5, 20] for every instrument while the original is outside for at least one.
- **When you change a public API, run the whole book** (`uv run pytest --nbmake book book/solutions`): M3 Task 1 removed `register(needs_carry=...)` and notebook 04.1 stayed broken until a book task found it.
- GPL-3.0: every module derived from Carver's code starts with exactly `Derived from example code for "Advanced Futures Trading Strategies" by Robert Carver (c) 2022, GPL-3.0. Modified by septem9907 for AFTS3.`
- Data provenance (spec §13 C1, settled 2026-12-01): the repository is public by the owner's decision; the code and CSVs come from Carver's public [AFTS-CODE](https://gitfront.io/r/user-4000052/iTvUZwEUN2Ta/AFTS-CODE/) under one GPL-3.0 `LICENSE`, no separate data terms (README, "Licence and data provenance").

## 4. Architecture in one page

The one-page layout, layers, package map, daily pipeline, contracts and "where to add things" live in **`docs/architecture.md`** (guarded by `tests/traceability/test_docs.py::test_architecture_names_every_package`). The tree below is the quick map; the contracts that follow are the decisions of M3–M6 (the numbers and NOTE references matter), kept here as the record.

```
src/afts3/
  constants.py  timeseries.py (align_to_index, values_before, known_next_day)  instruments.py (Instrument, InstrumentCatalogue)
  data/         schemas.py, convert.py (CSV→Parquet), repository.py (Protocol), parquet.py (ParquetRepository)
  analytics/    stats.py, returns.py
  risk/         volatility.py (VolEstimate, blended_vol, fixed_vol), sizing.py (incl. weight_per_contract), turnover.py
  forecasts/    registry.py (register(needs=...), RuleInputs, Universe, RuleEntry, RULE_NEEDS)
                scaling.py (EWMAC_SCALARS, CARRY_SCALAR, FDM_TABLES, cap, get_fdm), combine.py
                rules/ trend.py, carry.py, prices.py, cross_sectional.py, regime.py, breakout.py, value.py, accel.py, skew.py
                       mean_reversion.py (pure maths of ch26–27; NOT a registered rule)
  trading/      costs.py, buffering.py, optimisation.py (pure: OptimisationInputs, tracking_error, cost_penalty, greedy_weights,
                buffer_adjustment_factor, buffered_weights, optimise_positions, optimise_position_path)
  portfolio/    correlation.py (+ common_index), handcrafting.py, selection.py, allocation.py (ch16), risk.py (position_weights, portfolio_risk)
  backtest/     pnl.py, engine.py (staged: prepare_inputs → build_universe → compute_forecasts → compute_positions
                → manage_positions → compute_returns; run_backtest composes them → BacktestResult)
                synthetic.py (ch28–30: synthetic_prices, synthetic_carry, synthetic_instrument; pure, see the M6 contract below)
                event/ (hourly simulator, ch26–27): orders.py (OrderType, Order, ListOfOrders, Trade), fills.py (round_to_tick, fill_*),
                       simulator.py (Bar, simulate_trades), mean_reversion.py (settings, prepare_mean_reversion, mr_orders,
                       mr_orders_with_overlays, run_mean_reversion), pnl.py (trades_frame, perc_returns_from_trades)
  config/       models.py (StrategyConfig incl. asset_classes, round_positions and synthetic (SyntheticSpec, ComponentSpec), PositionManagement, load_config, with_updates)
  chapters.py   (RECIPES 1–30 + named, run_recipe, ChapterResult; 26 and 27 are runners, MEAN_REVERSION_SETTINGS; 28, 29, 30 and 30-spread are configs run by `_run_synthetic`, which also names the synthetic prices and carry as outputs)   
  reporting/    report.py (write_report: info, Sample, Statistics, Other results, Plots, Outputs, Config; format_cell, stats_table, returns_frame), plots.py (plot_equity, plot_drawdown)
  cli.py        (afts3 chapters | chapter <id> | backtest <config>)
examples/configs/ ch04…ch30 YAML recipes (26 and 27 have none: Python runners, spec §9.5) (ch16 = two leg configs; ch25_dynamic_optimisation, ch25_costs_and_buffering, tactic4; ch28_relative_value_bonds, ch29_triplet_bonds, ch30_calendar_vix, ch30_calendar_vix_spread)
tools/           make_golden.py (resolve_originals_ref: only refs/tags/originals; no fallback to main) + golden/{harnesses,run_harness,fixture_io}.py
tests/           unit/ integration/ regression/ (test_recipes_ch01_11.py, _portfolio.py, _ch12_24.py, _ch25.py, _ch26_27.py, _ch28_30.py) traceability/ fixtures/
legacy/afts_original/   read-only copy of the 36 original scripts
book/            notebooks (jupytext .py + .ipynb pairs), solutions/, _helpers.py, _checks.py, glossary.md
```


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

## 5. What to do next

**v3.0 is complete.** Nothing is left from the plan; the next moves are the owner's:
1. **Merge `develop` into `main`: decided 2026-11-27** (merged locally; the originals are tagged `originals`; there is no remote).
2. ~~Decide the data licence~~ **Settled 2026-12-01:** the owner made the repository public; provenance is recorded in the README and spec §13 C1.
3. **Decide the remote and CI.** `.github/workflows/ci.yml` is written and its commands are green locally and in a clean clone, but it has never run on GitHub: after the first push, check the three jobs and the action versions (§9).
4. **A v3.1**, if wanted, starts from `docs/intent/intent-afts3.md` §2.3 (what the intent left out of v3.0) and the deferred list in §9 (for example: an option to omit intermediate series from reports, the stronger tests, the M2 leftovers), plus the open decisions of §7 that the owner settles. Write `docs/plan/plan-v3-1-….md` first with the *writing-plans* skill, get the owner's approval and the Haiku local-commit authorisation again (§3), and copy `docs/handover/sdd-rules/` into the plan's git-ignored workspace.
- The M6 and M7 lessons carry over (§3, §6): a derived object inherits attributes silently, never reproduce an original's output quirk in the port's outputs, Opus reviewers for silent-error tasks, mutation evidence for every guard, a clean-clone check before any claim, naive answers tried on every exercise, and the book says plainly when a strategy loses.

## 6. Gotchas learned the hard way

- **CI (Linux) vs macOS:** golden fixtures were generated on macOS arm64; Linux x86-64 differs in the last digits near zero, so `tests/golden.py` uses `atol=1e-9` (ruling 96). The first CI run (2026-12-01) also failed two tests because the `originals` tag was pushed after the branch: push the tag first (`git push origin originals`).

- `pytest --nbmake` on specific notebooks: use `*.ipynb` globs. A `*.py` glob makes pytest import the jupytext sources and hang on `plt.show()`.
- pytest turns `FutureWarning`/`DeprecationWarning`/pandas 4 warnings from `afts3` into errors.
- Never align with exact `reindex(index).ffill()` — use `align_to_index` (BUG-010).
- Carry data is on its own calendar (NOTE-002): carry computations run on carry ∪ price dates, as the original.
- Change configs with `StrategyConfig.with_updates(...)`, never `model_copy(update=...)`.
- Contract columns are nullable `Int64`; cast to `float64` before arithmetic.
- Originals that do not run on modern libraries need harness-side workarounds recorded in `meta.workarounds`; originals that read module globals defined only in `__main__` (ch13, ch20, ch22) get them set on the module by the harness.
- pandas 2 vs 3 can differ in the last digits for rolling statistics (recipe 24's `rolling().skew()` needs rtol 1e-7, documented).
- Greedy optimiser run time grows with the number of contracts (steps) and with the number of instruments; test with few instruments and a short sample, and measure before widening.
- **M5:** the time of day a daily price represents varies (NOTE-026): SP500 is the 17:00 price in 2014–16, 22:00 in 2018, 04:00 in 2019 and 07:00 in 2020, and the 21:00 (last) price of the day in 2021–22; US10 is 23:00 in 2018–19 and 21:00 in 2021–22 (table in NOTE-026). Never write "the daily price is the last price of the day".
- **M5:** the first bar of a day sees an older equilibrium than later bars (equilibrium and price vol are read at the previous hourly stamp, 2 174 of 21 093 SP500 bars). Not a bug, but a test that compares the first bar with later bars of the same day will be surprised.
- **M5:** golden-harness patches are module-global: a patch applied to an original module stays for the whole process, so each id runs in its own process and must not depend on another's state. Variant ids (`27@BUG-028+BUG-029`) set their fixes in the harness only.
- **M7:** `book/_checks.check_close` no longer prints the expected value (owner decision of 2026-11-27); a failure says it is off and, for scalars, whether it is too high or too low (so a scalar can still be found by bisection: by design). Arrays give no largest-difference hint. The hygiene test pins this.
- **M5:** hourly data is sparse before 2018-03 (a few prices a day) and ends 2022-11-03; daily SP500 and US10 end 2022-09-30 (NOTE-024), so the equilibrium freezes for the last month. Shares and counts that include dates after the daily file ends are diluted: compare only dates with a daily price.
- **M5:** the simulator's loss exceeds 100% of capital because returns are on fixed capital (NOTE-021); every version of the strategy loses on this data, with and without the fixes. Do not look for a version that wins.
- `quant_ratio_*` statistics are sensitive to float dust: the original's ~1e-19 returns are not exact zeros (NOTE-019). Round to whole contracts or skip such a statistic in a golden compare, with a dust-free test.
- Optimised positions are on the common index; compare them with unrounded or rounded positions only after `reindex` to one index, and compare Sharpe ratios and risk on a **common sample** (NOTE-017: the unrounded run starts in 1982, the optimised in 2000).
- `covariance_from_correlation` is elementwise (BUG-026); never write `np.diag(s) @ m @ np.diag(s)` with NaN in `m`, one NaN spreads to the whole matrix.
- **M7:** `tools/make_golden.py` and the legacy-copy test resolve the originals through `resolve_originals_ref`, which now reads only the tag `refs/tags/originals` (no fallback to `main`; a branch called `originals` never qualifies). A repository without the tag raises a `GoldenError` telling the user to run `git fetch --tags` or recreate it with `git tag -a originals 318bcab`.
- **M7:** the full test suite and a book writer must not run in the same tree at the same time (the hygiene test scans every notebook).
- **M7:** BUG-009 is proven by the golden regression `test_recipe_matches_original[3]`, not by a unit test (accepted deviation from plan Task 1 Step 3); the bug-log guard checks function names only.

- Book exercises: try the naive answer (copy the printed table, a constant, a guess); a check must not recompute the expression the prompt dictates, must not be a guessable True/False, and must not reveal the answer in its message; every number in prose must be computed in the notebook; separate "what the code does (measured)" from "a plausible reason" unless the original's own comments say why (grep the original first).
- **M6:** a synthetic price can be at or below zero (VIX12 on 3 168 of 4 069 days, VIX123 on 2 579 of 3 785), so percentage returns and percentage vol are meaningless for it (BUG-032); it is a price difference, `use_perc_returns: false`, for the whole config.
- **M6:** every leg of a synthetic needs both contract columns and equal contract spacing (bonds, SP500 and EUROSTX +3 months; VIX −1 month, raw −100 or −8 900 across a year end; GAS_US varies row to row). Compare spacings in year fractions, never raw YYYYMMDD differences.
- **M6:** carried-forward carry is common in a synthetic: only 6 770 of the 8 388 synthetic dates of recipe 28 and 3 439 of the 5 683 of recipe 29 have a complete carry row of their own (longest gaps 101 and 121 calendar days; VIX12 3 961 of 4 069, gap 11). NOTE-028: "present in every table" (8 390 / 5 685 / 4 169) is not "a finite price on every leg" (8 388 / 5 683 / 4 069).
- **M6:** floating-point dust: legs that cancel give differences of 1e-14 instead of 0, so an exact `== 0` or constant-price check needs a relative tolerance, and `quant_ratio_*` statistics differ from the original by the number of dust days (NOTE-029). `pd.concat(axis=1)` needs `sort=True` when the indexes differ (the Pandas4Warning is an error here).
- **M6:** the realised vol of every Part VIII recipe runs 1.2–1.6× the 0.10 target, in the original too (VIX12 with BUG-032 fixed: 0.158); measured, not explained. Recipe 28 loses money (Sharpe -0.17 with BUG-004 fixed); the other recipes' Sharpe ratios are small and noisy.
- Plans written by the controller contained slips (M1 arithmetic; M3 interfaces omitting `scalar`). Implementers and reviewers were right to check the plan against the spec.
- The source data has quality problems worth teaching, not hiding: NOTE-003/006 (ETHANOL), NOTE-007, NOTE-012 (synthetic spot and NaN carry rows), different start dates within an asset class (relative prices sum to a constant, not zero, in levels), an instrument that ends before another starts (BUG-026).

## 7. Open decisions for the owner

1. ~~Data licence / whether the repo may ever be public (spec §13 C1).~~ **Settled 2026-12-01:** public by the owner's decision; the upstream publishes code and CSVs under one GPL-3.0 `LICENSE` with no separate data terms.
2. VIX modelled as one instrument `VIX` with series `VIX_C1..C3` (spec §13 C5) — confirmed implicitly by usage, never explicitly.
3. BUG-011 (`open`): recipe 1 divides day-t P&L by day-t notional — needs the book text to decide.
4. BUG-006 (`open`): intended smoothing for `ewm(5)` in ch15 and ch26. **Decided in M5 on evidence, kept `com=5` in both**: with the scalar 9.3 the mean uncapped |forecast| is 11.0 / 10.0 / 10.2 (sp500 / us10 / us2) for `com=5` against 6.6 / 6.0 / 6.2 for `span=5`, so 9.3 and the average absolute forecast of 10 fit `com=5` (the scale test cannot separate them: both lie in [5, 20]). Still `open`: the book text would settle it.
5. From M3, all `open` with evidence in the bug log — the book text would settle them:
   - BUG-018: ch20 relative carry scales already-scaled, capped carry forecasts by 50 (the obvious fix failed the pre-registered scale test at 4.16 < 5 for the equities, so the original is kept).
   - BUG-021: ch17–19 normalised-price trend is divided by the instrument's price-point vol (forecast size depends on price level). Intended normaliser not evidenced.
   - BUG-022: ch23 has two acceleration rules with span 16 (8 was probably meant for the first).
6. BUG-007 is `kept` as a teaching example: `seasonal_carry` defaults to `lookahead=True`; `lookahead=False` is the causal option. Confirm the default.
7. **New in M4:**
   - NOTE-015 (`kept`): the optimiser's cost penalty uses costs deflated by the final vol, so in the cost variant look-ahead reaches trading decisions. Keep it, or offer a causal option as BUG-007 does?
   - NOTE-018 (`deviation (port design)`): the risk calculation of tactic 4 is the port's own, because the original stops before any. Replace it if the book's method is available.
   - `StrategyConfig.round_positions` defaults to `False`: should recipes that teach small capital (and the engine default) round to whole contracts?
8. **New in M5:**
   - NOTE-022 (`kept`, conservative): market orders pay the whole bid-ask spread, not half of it (sp500 recipe 26: 0.14 of capital in total). NOTE-023 (`kept`, conservative): a limit order already beyond the market when posted fills at its limit, worse than the market price (803 of sp500's fills as written; 0.26 of capital; Sharpe -1.03 to -0.82 at the market price). In the unfiltered chapter 27 run (BUG-029) these marketable fills are most of the loss. Keep both as the original has them, or offer a realistic fill option (half spread, fill at the market price) as BUG-007 offers a causal option?
   - NOTE-024 (`kept`): daily SP500 and US10 end 2022-09-30, hourly data 2022-11-03, so the equilibrium freezes for the last month (65 trades for sp500 as written). Truncate the hourly data at the end of the daily data, or keep the extra month?
   - ~~`book/_checks.check_close` prints the expected value on failure~~ — **settled in M7**: it no longer does (owner decision, 2026-11-27).
   - Every version of the ch26/27 strategy loses money on this data, with and without the fixes (BUG-028 makes it slightly worse; BUG-029's fix removes most of the loss). The book says so; confirm that no "winning" version should be searched for.
9. **New in M6:**
   - The contract-spacing guard is **stricter than the original**: `synthetic_carry` raises when a leg's contract spacing differs from the base's, where the original annualises with the base's spacing silently (no recipe is affected: 0 differing rows). Keep the guard, or offer a per-leg annualisation so that a bond and a VIX leg can be paired?
   - Price-difference vol is **forced config-wide** for a config with a synthetic (BUG-032), which also moves ordinary instruments of a mixed config to price-difference vol. Keep, or allow a per-instrument vol method?
   - The realised vol of every Part VIII recipe runs 1.2–1.6× the 0.10 target in the original too (VIX12 with BUG-032 fixed: 0.158); unexplained (measured only). Worth an investigation, or accept?
   - NOTE-029 (`deviation (port design)`): `quant_ratio_upper` of recipes 30 and 30-spread differs from the golden by float dust on flat days (3.4908 against 3.4648 for VIX123) and is skipped narrowly in the golden compare. Keep the skip, or round the synthetic price so that flat days are exact zeros?
   - Recipe 28 (US10/US5 spread) loses money on this data (Sharpe -0.17 with BUG-004 fixed, -0.22 as written); the book says so. Confirm that no "winning" ratio should be searched for (the originals hard-code their ratios without saying how they were chosen).
10. When/if to merge `develop` into `main`. **Decided 2026-11-27: merged locally; the originals are tagged `originals`.**
11. CI provider: GitHub Actions is written (`.github/workflows/ci.yml`, spec §11.3) but has not run; it needs a remote (item 1 and §5). **Open until the first run.**
12. **Settled in M7 (2026-11-27, at plan approval):** (a) `nbstripout`: the spec is amended, it is not a dependency (was an open carry-over since M0); (b) `check_close` hides the expected value (the M5 question under item 8); (c) the `notebook` pytest marker: the spec is amended, the book runs with `uv run pytest --nbmake book book/solutions`; (d) the CI workflow is written now. No new open decision came out of the M7 ledger: an option to omit intermediate series from reports (final review minor 8) is a deferred item for v3.1 (§9), not a decision.


## 8. Decisions made on the owner's behalf (rulings)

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

## 9. Deferred minor findings worth knowing

Reviewed and judged safe to defer. M7 fixed the older items it touched (the report cell formatting for bool/Timestamp values, `make_golden` needing a local `main`, the glossary sort rule, the M5 triage items about the BUG-028 overlay test and the misnamed bad-index test); what is left, by origin:

**From M7 (the ledger's "minor (deferred)" and "parked" lines, and the final review)**
- *Guards:* the fixed-bug guard checks function names only (parametrise ids can rot and skipped tests count); BUG-009 is proven by the golden regression `test_recipe_matches_original[3]` rather than a unit test (**final review minor 9: an accepted deviation from plan Task 1 Step 3**) and lists the same test under Fix location and Test; the CI action versions are unverifiable until a remote exists; `tests/unit/test_docs.py` reaches into `registry._RULES` (full-dict restore kept; safer than `_unregister`); "only `backtest.engine`, `chapters`, `cli` and notebooks touch a repository" is enforced by `test_layers` only for `data.parquet` imports (same claim in AGENTS.md and spec §3.3).
- *Reporting:* **final review minor 8: report size — an option to omit intermediate series (v3.1)**; no test for a daily index with one non-midnight stamp (per-value format is acceptable); `test_series_header_is_value` has an unused `tmp_path`; a `config_text` containing a triple backtick would break the fence (contrived); `plot_drawdown` fails on an object-dtype series with pd.NA, and a non-NaT `np.datetime64` prints its raw ISO string.
- *Bug log:* the BUG-028 entry's US2 Sharpe now comes from the package run while its neighbours come from the replica (stated in the note).
- *Book:* 09.3 Exercise 1: the S&P value (-6) is visible in the plain-diff row (the gas 0 is derivable); the 09.1 `n_rule_names` exercise accepts a misreading that gives the same count (parked, ruling 90); jupytext header lines (`format_version`, `jupytext_version`) are inconsistent across the `.py` files (a pre-existing mix; could be pinned in `jupytext.toml`); the scalar `check_close` says "too high"/"too low", which allows bisection (by design of the owner's decision); 05.9 Ex 2's answer was also visible in a printed table before the M7 exercise rework (not re-checked).

**Older items M7 did not handle**
- *Code (when touched):* `regime_multiplier`'s NaN branch is unreachable through `vol_attenuation` (documented); timing tests use absolute wall-clock bounds (generous); `seasonally_adjusted_carry(lookahead=False)` returns sorted order for unsorted input; `_run_chapter15` repeats the `seasonal_carry` smoothing inline; cross-sectional rules recompute peer transforms per instrument (O(N²), fine for N ≤ 4); `optimise_position_path` is a pure Python loop over dates (revisit for a wide universe); the simulator is a Python loop (about 0.4 s for 21 000 bars), fine for ch26–27; a comment on the redundant `trend == 0` / MARKET clause in `mr_orders_with_overlays`; a reason for (or replacement of) the `abs().max() < 1.0` bound in `tests/regression/test_recipes_ch26_27.py`.
- *Tests that could be stronger:* a unit test with a late-starting class member (goldens 18/19 cover it); value's "scalar applied once" oracle reuses the rule's building blocks; `/ per_contract` in the optimiser is covered by one test.
- *Book polish (pre-M7 list; M7 closed most):* closed in M7: 05.1 uses `get_fdm(5, "trend")` with a computed in-sample comparison (its reason stays hedged), 05.9 Ex 2's answer is masked in the instrument table, the 05.2 check message is clarified, Part VI prose and code were reflowed to 100 columns, and the paper-trading sentence is unified. Left: 06.1 names data facts typed in prose ("from 1982", "2000-01-01"); 12 metadata-table rows at the top of notebooks stay over 100 columns (they cannot be wrapped); 09.2 and 09.3 have long single-line paragraphs (per the Task 8 review, not measured by me).
- *CLI:* the broad catch in `src/afts3/cli.py` (lines 100 and 127: `FileNotFoundError`, `KeyError`, `ValueError`, `ValidationError`) is still there; M7 kept it deliberately because unknown instruments raise `KeyError` from the catalogue (Task 2 brief).
- *From M2:* `cluster_in_two` and other public functions raise generic errors on <3 assets or empty input; `correlation_at_date` runs per fit date (fine at the current sizes); `diversification_multiplier` returns NaN/≤0 for malformed matrices (guard if an IDM is ever estimated); harness monkeypatches are not restored (safe: one subprocess per id); packaging: `CONFIG_DIR` and the data root resolve from the source checkout (a wheel would not find them).
