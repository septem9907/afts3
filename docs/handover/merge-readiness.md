# Merge readiness: `feature/pysystemtrade-integration` into `develop`

Date: 2026-12-09. Written by Claude Code (Opus 5.5) for the owner, septem9907, and the next agent.
Plan: [`docs/plan/plan-pysystemtrade-integration.md`](../plan/plan-pysystemtrade-integration.md).
Full record: [`HANDOVER.md`](HANDOVER.md) §0.

**All agent work on Stages A, B and C is done and reviewed. The commits up to `3cd270d` are pushed;
those of 2026-12-20 are local until you push them. The merge waits on the Stage C gate, which needs
Interactive Brokers (IB).** The plan merges the branch into `develop` by pull
request at a stage gate (decision D11). By the owner's decision of 2026-12-07, one pull request
carries Stages A, B and C. Stage C's gate needs the owner's bootstrap from IB and a first
supervised paper cycle, and IB is not ready yet. Nothing else blocks the merge.

**Update 2026-12-20.** Two additions joined Stage C at the owner's request (plan Task 30 and a test
of the targets file across both repositories); they come from
`docs/plan/afts3-enhancement/plan-20261220.md` on the branch `feature/enhancements-20261220`:

- **The position check.** The guarded entry point now refuses to create orders while a recorded
  position file is damaged or the strategy and contract positions disagree (spec §6.7, runbook step
  9). It does not see a fill missing from both records; only the Gateway's positions show that one
  (PST-020).
- **The fork holds it uncommitted, so step 0 below comes first.** Until you commit it,
  `afts3 pst check` and the hook refuse, by design.
- The owner's manual (the Claude Doc) does not describe the check yet: follow the runbook's step 9.
- One test file changed as well (`10d0111`): two tests compared NaN and failed on Python 3.13, which
  `uv sync` picks in a clean clone on this Mac.
- Work on speed and tooling continues in a second working copy, `../afts3-enhancement`. This checkout
  stays on `feature/pysystemtrade-integration`, because the production hook runs from it.

Checks on 2026-12-20 at `ad50d58`: `uv run pytest -q` 1395 passed, 40 skipped; regression 55; parity
170; linters clean; whole book 101 passed; `-m pysystemtrade` 39 passed at `cd037f6`, before the fork was
edited (and with the fork's files committed in a scratch copy); the fork's bridge tests 621 passed, upstream's suite 103 passed, 40 skipped, 3 xfailed.

## Where things stand

| Item | State on 2026-12-09 |
|---|---|
| AFTS3 branch | `origin/feature/pysystemtrade-integration` at `8d470e6` (before this document's commit), 77 commits ahead of `develop`. `develop` is still at `0ce08b4`, where the branch was cut, so a merge has no conflicts. Tree clean. |
| CI | Never run on this branch. `.github/workflows/ci.yml` runs on pushes to `develop` and on pull requests into `develop` only, so its first run is the pull request. The same commands pass locally (below). |
| Fork | `origin/feature-afts3-bridge` at `59543267`, pushed by the owner. Commits on top of the pin `e70f2c8`: `f2b3bc78` (bridge), `d01e00ca` (hardening), `41edf536` (`AFTS3-PATCHES.md` record), `59543267` (owner: `.gitignore`, `CLAUDE.md` removed). `afts3 pst check` says `pinned: yes`. The fork's `develop` is still at the pin. |
| Stage A (M8) | Complete 2026-12-05: data bridge, `PstParquetRepository`, export, round trip, notebook 10.1. |
| Stage B (M9) | Complete 2026-12-05, gate settled 2026-12-06: parity harness, fixtures `p1-ewmac` and `p2-ch11`, parity log PST-001 to PST-018, notebook 10.2. |
| Stage C (M10) | Agent work complete: target positions, the targets file, the hook, the paper-account guard, reconcile, runbooks, notebooks 10.3 and 10.4 (Tasks 11a–17 Step 4); additions (Tasks 18–22); hardening (Tasks 23–28); the pin check widened for the owner's housekeeping commit (Task 29). **The gate is not claimed:** Task 17 Steps 1–3 and 5 remain. |
| Last checks | In tree at `8d470e6`: `uv run pytest -q` 1395 passed, 30 skipped; regression 55; parity 170; `-m pysystemtrade` 29 with the fork at `59543267`; ruff, black and isort clean. Whole book 101 passed at `7188df6` (later commits touch no notebook). Fork bridge tests 508 passed; upstream's own suite 103 passed, 40 skipped, 3 xfailed. Last clean-clone run: the suite at `cb92af1`, the book at `01e8383`. |
| Owner's machine | MongoDB 9.0.8 running. pysystemtrade's private config is written, but `ib_port` and `broker_account` hold placeholder text, so any IB connection fails and the guard refuses. `PAPER_ACCOUNT_PREFIXES` is still empty, so the guard refuses every account. IB Gateway is not set up. |

## What must happen before the merge

The plan's Stage C gate (Task 17), in order. The owner's manual ("AFTS3 Stage C — owner's manual",
a Claude Doc) gives every command; the runbooks in `docs/runbooks/` give every prompt and failure.

0. **Review and commit the position check in the fork (owner; added 2026-12-20).** In
   `../pysystemtrade`: `git add afts3_bridge AFTS3-PATCHES.md`, then
   `git commit -m "afts3_bridge: position check before order generation" -- afts3_bridge AFTS3-PATCHES.md`.
   Six files: `position_integrity.py` and its test are new; `run_guarded.py`, its test,
   `test_guarded_stack_handler.py` and `AFTS3-PATCHES.md` are modified. Then in AFTS3
   `uv run afts3 pst check` must say `pinned: yes` and
   `AFTS3_PST_ROOT=../pysystemtrade uv run pytest -m pysystemtrade -q` must pass (39). If the Gateway is
   ready by then, step 2's `PAPER_ACCOUNT_PREFIXES` can go into the same commit. Afterwards add
   a row to the "Committed" table of `AFTS3-PATCHES.md`, and rename its section "Pending" to
   "Committed in <commit>", status lines included; keep its text. An edited `.md` file does not break
   the pin check.
1. **IB Gateway on the paper account (owner).** Install the Gateway, log in to paper, then set
   `ib_port` and `broker_account` in `private/private_config.yaml`. Manual Step 3.2.
2. **Confirm the paper-account id form (owner, IB).** Run `check_paper_account --show`, set
   `PAPER_ACCOUNT_PREFIXES` (e.g. `("DU",)`), and commit it in the fork with the pathspec form.
   Plan Task 14 Step 1; manual Step 4.
3. **Bootstrap the price store from IB (owner, IB).** Run it to the exit check. Plan Task 17
   Step 1; manual Step 5; `docs/runbooks/pst-bootstrap.md`.
4. **First supervised daily cycle with reconcile (owner, IB).** Keep the evidence, and measure
   the "First IB run checklist" items, including how prices are stamped. Plan Task 17 Step 2;
   manual Step 6; `docs/runbooks/pst-daily-cycle.md`.
5. **ADR-001 (agent, then owner).** An agent writes `docs/adr/ADR-001-production-path.md` from
   the evidence; the owner accepts it. Plan Task 17 Step 3.
6. **Stage C gate (agent).** A clean-clone run of every documented command, the whole book and
   `-m pysystemtrade` included; the fork's bridge tests; `AFTS3-PATCHES.md` current; handover
   and plan status updated; commit `docs: close Stage C (M10)`. Plan Task 17 Step 5.
7. **One pull request into `develop` (owner).** Open it for Stages A–C, wait for CI (lint,
   test, book), review and merge. Agents do not open or merge it.
8. **Merge the bridge branch into the fork's `develop` (owner),** then push it. Afterwards
   `afts3 pst check` must still say `pinned: yes`. Manual Step 7.

## Two choices for the owner

- **Open a draft pull request now (recommended).** Push this branch first
  (`git push origin feature/pysystemtrade-integration`): the commits of 2026-12-20 are local, and CI
  would otherwise test the old head. CI has never run on this branch's commits, and a
  CI-only failure (a clean-clone or `uv sync --locked` difference) is cheaper to find now than
  at the gate. A draft runs CI and merges nothing. M7's whole-branch review found exactly
  such a defect.
- **Merge before IB is ready (not recommended unless IB is weeks away).** Possible: Stages A
  and B passed their gates, and Stage C's code is reviewed. But it departs from D11 and from
  the 2026-12-07 decision, and `develop` would carry a production path never run against IB.
  If you choose it, run step 6 without the IB evidence first, then do steps 1–5 and 8 on a
  new branch from `develop`.

## Not blocking the merge

- **Before Stage D** (HANDOVER §0, "Before Stage D"):
  - `interactive_order_stack` menus 12, 15, 16 and 42 are unguarded;
  - the scheduled order generator checks bands and positions at launch only, and lost position folders
    pass as a first cycle;
  - a fill missing from both of pysystemtrade's records passes the position check;
  - scheduled price updates and the manual price check write stamps unguarded;
  - the bootstrap seeding's zone check is in the runbook only;
  - Gateway-restart detection is still to be measured.
- **Deferred minor findings:** the letters in HANDOVER §0 and §9, all small and none on the money path.
- **Commit trailers:** `5eb02bd`, `d01e00ca` and `41edf536` carry a "Claude Haiku 5.5"
  co-author line instead of the project's Opus line. Not amended; an amend needs your request.
- **`develop` into `main`:** a separate owner-approved merge, after this one.
- **Stage D** (weeks of daily paper trading) starts from its own intent or plan.
- **Housekeeping after the gate:** the git-ignored SDD workspace
  (`.superpowers/sdd/plan-pysystemtrade-integration/`) can be deleted; its rulings are copied
  into HANDOVER §0.

## Where to look

| Need | Document |
|---|---|
| Goals and decisions D1–D13 | `docs/intent/intent-pysystemtrade-integration.md`, `docs/spec/spec-pysystemtrade-integration.md` |
| Tasks, rulings, gates | `docs/plan/plan-pysystemtrade-integration.md`, `HANDOVER.md` §0 |
| Owner's commands, step by step | The owner's manual (Claude Doc), `docs/runbooks/pst-bootstrap.md`, `docs/runbooks/pst-daily-cycle.md` |
| Differences from pysystemtrade | `docs/parity-log.md`, `docs/pysystemtrade-map.md` |
| Every change in the fork | `AFTS3-PATCHES.md` in `../pysystemtrade` |
