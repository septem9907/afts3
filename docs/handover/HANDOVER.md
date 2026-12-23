# AFTS3 handover

Date: 2026-12-24. Owner: septem9907. This is the only handover: it replaces the old `HANDOVER.md`,
`merge-readiness.md` and `enhancement-handover-20261220.md`. Their full text is in git, for example
`git show 0d0f587:docs/handover/HANDOVER.md`. The numbered rulings are in [`docs/rulings.md`](../rulings.md).

## 1. The situation in one minute

- **AFTS3 v3.0 is complete**: all 36 original scripts are ported, and the book has 50 notebooks with solutions.
- **The pysystemtrade integration works up to the broker.** Stages A (data bridge) and B (parity) are done. All
  agent work of Stage C (paper trading) is done and reviewed, but it has never run against
  Interactive Brokers (IB).
- **IB is parked.** The owner's account is not ready. The IB settings are placeholders that refuse
  everything. When the account is ready: [`ib-setup.md`](../runbooks/ib-setup.md).
- **There is one working branch, `feature/enhancements-20261224`.** It holds both earlier branches.
- **What does not need IB** is in section 3: mostly decisions of the owner.

## 2. Where things stand

| What | State on 2026-12-24 |
|---|---|
| `feature/enhancements-20261224` | The merge `0d0f587` of `feature/pysystemtrade-integration` (`172ff9b`) and `feature/enhancements-20261220` (`a5e4bcb`), without a conflict. All work goes on here |
| The two merged branches | Superseded: nothing in them is missing from the new branch. Deleted on this Mac; the copies on GitHub can go too |
| `develop`, `main` | Both at `0ce08b4`, that is v3.0. They hold neither the integration nor the enhancements |
| [Pull request 2](https://github.com/septem9907/afts3/pull/2) | A draft from the new branch into `develop`; it replaces pull request 1. It stays a draft until decision 1 in section 6 is made |
| `../pysystemtrade` (the owner's fork) | `feature-afts3-bridge` at `21c9f303`, clean and pushed. `afts3 pst check` says `pinned: yes` |
| This Mac | MongoDB runs. pysystemtrade's private config is written, except for the two IB values |

There is one folder, `afts3`; the second one, `afts3-enhancement`, was a git worktree of it and is gone since
2026-12-24. pysystemtrade's hook starts AFTS3 from `afts3` (`afts3_root` in the private control config), on whatever
branch is checked out there. **Before daily cycles start, develop in a worktree again,** so that the tree the hook uses stays
clean and does not change under it.

## 3. What can be done now, without IB

| Work | Where it is described | Note |
|---|---|---|
| Merge into `develop` | Section 6, decision 1 | The owner decides when |
| Open questions about results | Section 6 | The owner decides, most of them with the book at hand |

**No agent task is open.** Phases 1 and 2 of the [enhancement plan](../plan/afts3-enhancement/plan-20261220.md) (Tasks 1 to 14)
are done. Tasks 15 to 18 (safety work in the fork) wait for the first IB runs, and Tasks 19 and 20 (more instruments)
wait for an intent of their own. Ask the owner before you start a phase.

A newer pysystemtrade is a job of its own: [`pst-move-pin.md`](../runbooks/pst-move-pin.md). On 2026-12-24 there was
nothing to move.

## 4. Parked: Interactive Brokers

These steps close Stage C. They run in this order, and only the owner connects to IB.

| # | Step | Who | Instructions |
|---|---|---|---|
| 1 | Accounts, market data, IB Gateway, the two settings, the paper-account rule | Owner; an agent can make the fork commit when asked | [`ib-setup.md`](../runbooks/ib-setup.md) |
| 2 | Load one to two years of prices from IB, up to the exit check | Owner | [`pst-bootstrap.md`](../runbooks/pst-bootstrap.md), from step 2 |
| 3 | First supervised daily cycle, with its evidence and the "First IB run checklist" | Owner | [`pst-daily-cycle.md`](../runbooks/pst-daily-cycle.md) |
| 4 | `docs/adr/ADR-001-production-path.md`, written from that evidence | Agent, then the owner accepts it | [Integration plan](../plan/pysystemtrade-integration/plan-pysystemtrade-integration.md), Task 17 step 3 |
| 5 | Stage C gate: every documented command in a clean clone, the whole book, `-m pysystemtrade`, the fork's tests | Agent | The same task, step 5 |
| 6 | Merge `feature-afts3-bridge` into the fork's `develop` and push it; `afts3 pst check` must still say `pinned: yes` | Owner | |

Stage D, weeks of daily paper trading, then starts from an intent of its own.

**From the first IB run until step 5 is done,** do not change `src/afts3/integrations`,
`src/afts3/backtest/targets.py`, the `pst` commands, the daily engine or the fork: the evidence must describe the code
that is kept.

### To fix before Stage D

None of these blocks steps 1 to 6. Tasks 15 to 18 of the enhancement plan cover most of them.

- The order generator checks bands and positions when it starts, not when it trades.
- If the position folders are lost, the position check passes as if it were a first cycle.
- A fill that is missing from **both** of pysystemtrade's position records passes the position check. Only the
  Gateway shows it (PST-020; decision 2 in section 6).
- `interactive_order_stack` menus 12, 15, 16 and 42 are not guarded. The runbook allows only menus 0, 4 → 40
  and 4 → 41.
- `run_daily_prices_updates` and `interactive_manual_check_historical_prices` write price stamps without the
  zone check. For the first loading of prices, only the runbook checks the zone.
- Whether a Gateway restart reaches the guard as an empty account list has never been measured (checklist
  item 16).
- pysystemtrade's critical alerts are only printed until its logging is configured, and its backups do not
  report a failure.
- The bridge's file check has three small gaps, none reachable from a file AFTS3 writes: a very large integer raises
  `OverflowError`, three text fields are only checked for being present, and AFTS3's own check
  accepts a capital of 0 or less, which the bridge refuses.

## 5. Rules that are easy to get wrong

**Permissions**

- Commit, push, pull request, merge: each only when the owner clearly asks. Never amend, squash, rebase, stash or
  force without a request.
- **The fork is different.** Never reset, rebase, restore, stash or clean it. It gets additive files in `afts3_bridge/`
  and `AFTS3-PATCHES.md` only. An agent commits there only when asked, with the pathspec form in
  `AFTS3-PATCHES.md`, and never pushes.
- If `afts3 pst check` refuses because the fork has modified files, its message says "Restore or commit them".
  Do not restore: ask whose edit it is.
- Account ids, hosts and ports never go into either repository. Live accounts are out of scope.

**Safety**

- Describe the position check with its limit: it compares pysystemtrade's two records with each other, not with
  the broker.
- When the position check refuses, a running stack handler is set to **Pause, never STOP**. STOP runs a clean-up
  that can lose a fill. A paused handler runs the same clean-up at its stop time (19:45 by default); step 9 of
  the daily-cycle runbook covers that.
- MongoDB is live on this Mac and the private config points at the real price store. Tests and probes in the fork must
  use fakes and a temporary folder, never a default `dataBlob`.

**Results**

- Golden masters and parity fixtures are never edited. A change that moves a result stops and goes to the owner.
- Do not simplify `greedy_weights`. The full scoring of near-equal contracts looks redundant, but the simple
  form bought different contracts in 403 of 3,360 tie-heavy cases.
- When you change a public API or the command line, run the whole book.

## 6. Decisions waiting for the owner

1. **When to merge into `develop`.** The decision of 2026-12-07 was one pull request for Stages A to C, after the Stage
   C gate. With IB parked, that may take long. The alternative is to merge now and do section 4 on a new
   branch; `develop` would then hold a production path that has never run against IB.
2. **Compare the recorded positions with the Gateway before orders are created?** Recommended: yes, before Stage D
   (decision 8 of the enhancement plan).
3. **More instruments** (phase 4 of the enhancement plan). Recommended: wait until Stage D has run for a while.
4. **Results that the book's text would settle.** All are kept as the original has them:

   | Entry | Question |
   |---|---|
   | BUG-006 | Smoothing of `ewm(5)` in chapters 15 and 26 |
   | BUG-011 | Recipe 1 divides the day's profit by the same day's notional |
   | BUG-018 | Chapter 20 scales carry forecasts that are already scaled |
   | BUG-021 | Chapters 17 to 19 divide a normalised price by a price-point volatility |
   | BUG-022 | Chapter 23 has two acceleration rules with span 16 |

5. **Choices of the port that you may want to change.** Each has its evidence in the [bug log](../bug-log.md):

   | Entry | Kept as | Alternative |
   |---|---|---|
   | BUG-007 | `seasonal_carry` looks ahead by default | Make the causal option the default |
   | NOTE-015 | The optimiser's cost penalty uses the final volatility | A causal option |
   | NOTE-018 | Tactic 4's risk calculation is AFTS3's own | The book's method, if you have it |
   | `round_positions` | Off by default | Round to whole contracts |
   | NOTE-022, NOTE-023 | Market orders pay the whole spread; late limit orders fill at their limit | More realistic fills |
   | NOTE-024 | Hourly data runs a month longer than daily data | Cut the extra month |
   | NOTE-028 | A synthetic instrument needs equal contract spacing | Annualise each leg by itself |
   | BUG-032 | One synthetic makes the whole config use price-difference volatility | A volatility method per instrument |
   | NOTE-029 | `quant_ratio_upper` of recipes 30 and 30-spread is skipped in the comparison | Round the synthetic price |
   | VIX | One instrument with three price series | Three instruments |

   Recipes 26, 27 and 28 lose money on this data and the book says so. The realised volatility of the chapter 28 to 30
   recipes is 1.2 to 1.6 times the target, in the original too, and nobody has explained it.

## 7. How the work is done

- **Documents come first:** intent → spec → plan → build → test → review. Plans are in one folder per intent
  ([index](../plan/README.md)).
- **Large plans** use superpowers *subagent-driven-development*. Opus controls, takes the difficult tasks and
  reviews; Sonnet takes tasks of medium difficulty; Haiku commits from an exact file list. Implementers never
  commit. The rules and the lessons for each role are in [`sdd-rules/`](sdd-rules/README.md).
- **Commit trailer:** the co-author line of the controlling model, whichever agent did the work.
- **Every new guard needs proof:** break the code or the input and show that the test fails.
- **Before you claim a gate,** run the documented commands in a clean clone. On this Mac a clean clone picks Python 3.13,
  the working copy uses 3.12.
- Do not run the full suite while someone edits notebooks in the same folder: one test reads every notebook.
- Measure the original, the data and the deployed system before you trust a plan, and test a claim with the real code,
  not only with fakes.

## 8. Expected results

| Check | Expected |
|---|---|
| `uv run pytest -q` | 1612 passed, 41 skipped |
| `uv run pytest -m regression -q` and `-m parity -q` | 55 and 170 passed |
| `uv run mypy` | no issues in 35 source files |
| `uv run pytest --nbmake book book/solutions` | 101 passed, in 6 to 10 minutes |
| `AFTS3_PST_ROOT=../pysystemtrade uv run pytest -m pysystemtrade -q` | 40 passed |
| `uv run afts3 pst check` | `pinned: yes` and `environment: as tested` |
| In `../pysystemtrade`: `.venv/bin/python -m pytest afts3_bridge/tests -q` | 621 passed |
| In `../pysystemtrade`: `.venv/bin/python -m pytest -q` | 103 passed, 40 skipped, 3 xfailed |

The fork checks its format with its own ruff, not with black. Before a commit there, run from its folder:

```bash
.venv/bin/ruff format --check . && .venv/bin/ruff check afts3_bridge && .venv/bin/python -m pytest afts3_bridge/tests -q
```

CI runs lint and the tests on every push, on Python 3.12 and 3.13. The book runs only on pull requests and on
`develop`.

## 9. Traps

**Data**

- A daily price is not always "the last price of the day": its time of day differs by year and instrument (NOTE-026).
- Daily SP500 and US10 end on 2022-09-30, hourly data on 2022-11-03 (NOTE-024). Compare only dates that have both.
- Carry data has its own calendar: compute carry on the carry and price dates together (NOTE-002).
- Contract columns are nullable `Int64`: convert to `float64` before arithmetic.
- The first bar of a day in the event simulator sees an older equilibrium than the later bars. This is not a bug.

**Numbers**

- Optimised positions are on the common index of all instruments. Reindex before you compare them with others, and compare
  Sharpe ratios on a common sample (NOTE-014, NOTE-017).
- `quant_ratio_*` statistics react to rounding dust around zero (NOTE-019, NOTE-029). Legs that cancel leave 1e-14, not 0.
- Never multiply a covariance matrix that contains NaN: one NaN spreads to every entry (BUG-026).
- The golden comparison allows `atol=1e-9`, because Linux and macOS differ in the last digits near zero.

**Tools**

- pytest turns pandas and Python deprecation warnings from `afts3` into errors. `pd.concat(axis=1)` needs `sort=True` when
  the indexes differ.
- The original code is the tag `originals`. Never move or delete it. A clone without tags needs `git fetch --tags`.
- Patches in the golden harness last for the whole process, so each recipe id runs in a process of its own.
- `check_close` in the book hides the expected value on purpose.

## 10. Small leftovers

Reviewed and safe to leave. The letters are those of the old ledger, which the plans cite.

- **Bridge (fork):** four comments still say that a launchd or cron job runs in UTC, while it takes the Mac's zone
  (`examples/private_config.yaml.example`, two test files, `AFTS3-PATCHES.md`); (bg) an exception inside `data.log.critical` ends the guard as a crash, not as a pass; (br) the hook
  compares neither `strategy_config` nor `pysystemtrade_commit`; (cl) `run_guarded.py` imports a private helper;
  (dg) the stamp check puts its detail after the advice.
- **Documents and book:** (cr) one runbook row quotes "business days" where the hook
  prints "day"; 10.3 does not explain the `recorded` column of the reconcile report; 06.1 names dates in its prose.
- **Tests:** (bk) seven parity tolerances are wider than the data needs; (bi) one mutant in `latest_targets` survives,
  equivalent on every engine input; the bug-log guard checks function names, not parameters or skips.
- **Package:** no option to leave intermediate series out of a report; functions of `portfolio` raise unclear errors for
  fewer than three assets; an installed wheel finds neither data nor configs; an error while importing inside
  the `pst` commands shows Python's own traceback.
- **History:** a few commits carry a "Claude Haiku 5.5" co-author line (`5eb02bd`, `134afcf`, and `d01e00ca` and `41edf536`
  in the fork). They are not amended.
- **The fork's `AFTS3-PATCHES.md`** names the integration plan by its old path. Correct it with the next commit there
  (step 6 of `ib-setup.md`).

## 11. Where to look

| Need | Document |
|---|---|
| Commands and project rules | [`AGENTS.md`](../../AGENTS.md) |
| Code layout and contracts | [`architecture.md`](../architecture.md) |
| Goals, requirements, plans | [`intent/`](../intent/), [`spec/`](../spec/), [`plan/`](../plan/README.md) |
| Why something was decided | [`rulings.md`](../rulings.md) |
| Bugs and differences from the original code | [`bug-log.md`](../bug-log.md), [`chapter-map.md`](../chapter-map.md) |
| Differences from pysystemtrade | [`parity-log.md`](../parity-log.md), [`pysystemtrade-map.md`](../pysystemtrade-map.md) |
| Running it with IB | [`runbooks/`](../runbooks/) |
| Speed | [`performance.md`](../performance.md) |
| Every change in the fork | `../pysystemtrade/AFTS3-PATCHES.md` |

The "owner's manual" (a Claude Doc that the repository does not link) does not describe the position check. Until it is
updated, follow the runbooks where the two differ.
