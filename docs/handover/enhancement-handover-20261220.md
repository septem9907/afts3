# Handover: enhancement plan, after Phase 1 and the early part of Phase 2

Date: 2026-12-20. Written by Claude Code (Opus 5.5) for the next agent. Owner: septem9907.
Plan: [`plan-20261220.md`](../plan/afts3-enhancement/plan-20261220.md). Every state below was checked on
2026-12-20 at 15:30 (Singapore time). Updated the same evening, after the position check was
committed in the fork and part of Phase 2 was built. Check the state again with the commands in section 2.

## 1. The situation in one minute

- **Phase 1 of the plan (Tasks 1 to 8) is built, reviewed and pushed.** CI passed on the enhancement
  branch. No pull request is open.
- **Tasks 9, 10, 11 and step 1 of Task 13 (Phase 2) were built early**, the same day, at the owner's
  request, then reviewed and pushed on this branch. The plan's section "Phase 2" has the table.
- **No agent task is open right now.** The next steps are the owner's (section 4). The rest of Phase 2
  and Phases 3 and 4 each wait for an event that has not happened (section 5). If the owner only says
  "continue", do not start a phase: check section 2, say what waits for whom, and offer what section 4
  allows.
- **The position check is committed in the pysystemtrade fork, but not pushed:** `d267ebb7` (the check)
  and `21c9f303` (its record in `AFTS3-PATCHES.md`). The owner reviewed it, and an agent committed it on
  2026-12-20 at the owner's request. Until the owner pushes, the commits exist only on this Mac. Never
  reset, rebase, restore, stash or clean the fork.

> **Trap: this branch holds old copies of the Stage C documents.** On
> `feature/enhancements-20261220`, the files `merge-readiness.md`, `HANDOVER.md` §0, the daily-cycle
> runbook, the integration spec and plan, the parity log, the pysystemtrade map, the glossary and notebooks
> 10.3 and 10.4 do not know about the position check. **Read them in `../afts3`**, where the integration branch
> is checked out. The two versions meet when `develop` is merged into this branch (Phase 2).

## 2. Where things stand

All three folders are in `/Users/septem9907/Documents/Projects/quantdev/`.

| Folder | Branch | State | Purpose |
|---|---|---|---|
| `afts3` | `feature/pysystemtrade-integration` at `e37473f` | Clean, pushed. 10 commits since `3cd270d` | Stages A to C. **Production runs from this folder:** pysystemtrade's hook starts AFTS3 here. Keep this branch checked out and the tree clean |
| `afts3-enhancement` | `feature/enhancements-20261220` at the commit that updates this document, right after `e61ad35` | Clean, pushed | This plan, Phases 1 and 2 |
| `pysystemtrade` | `feature-afts3-bridge` at `21c9f303` | Clean. Pushed up to `59543267`; **`d267ebb7` and `21c9f303` are local** until the owner pushes | The fork. Committed by the owner or at the owner's request; pushed by the owner only |

Other facts:

- `develop` and `main` are both at `0ce08b4`. Neither holds Stages A to C or this plan.
- CI [run 50581472988](https://github.com/septem9907/afts3/actions/runs/50581472988) at `22df6d5`: lint and
  the tests on Python 3.12 and 3.13 passed on Linux. The book job was skipped by design. The
  integration branch has never had a CI run: its workflow starts only for `develop` (pushes to it and pull
  requests into it).
- The fork's remote uses SSH, and an agent's shell has no key for it ("Permission denied"). `git status`
  in the fork shows whether the owner has pushed from this Mac.
- Interactive Brokers (IB) is not set up: `ib_port` and `broker_account` hold placeholder text, and
  `PAPER_ACCOUNT_PREFIXES` is `()`. No trading cycle has ever run.

To check the state again, run this from `afts3-enhancement`:

```bash
for d in afts3-enhancement afts3 pysystemtrade; do echo "== $d"; git -C ../$d status -sb; git -C ../$d log -1 --oneline; done; echo "== GitHub"; git ls-remote origin develop main 'feature/*'
```

Expected: all three clean; `afts3` at `e37473f`, the fork at `21c9f303`; `develop` at `0ce08b4`. "Ahead"
of GitHub means that the owner has not pushed yet. If `develop` has moved, check whether Stages A to C
were merged. Then check the pin:

```bash
cd ../afts3 && uv run afts3 pst check
```

It must say `pinned: yes` (exit 0), as it does at `21c9f303`. If it refuses because the fork has modified
files, somebody has edited the bridge since: that is the design, not a fault. **Its message says "Restore
or commit them": never restore.** Ask the owner whose edit it is.

## 3. What Phase 1 built

The plan's section "Phase 1" has the commits, every difference from the plan, and the decisions made
for the owner (P0 to P13). In short:

- **Position check** (Task 2, fork). `run_guarded` refuses to create orders while a position file is
  damaged, or while pysystemtrade's strategy and contract records disagree.
- **Targets contract test** (Task 3, integration branch). A file AFTS3 writes is checked by the fork's
  own checker.
- **CI on every push**, Python 3.12 and 3.13 (Task 4), and a **benchmark**, `tools/bench.py` (Task 5).
- **Speed** (Tasks 6 to 8), with bit-identical results: the optimiser takes 6.2 s for 10 instruments
  (before: 56.9 s) and 6.9 s for 40 (235.6 s); 100 instruments with asset-class rules take 0.70 s
  (6.49 s). Figures: [`performance.md`](../performance.md).

## 4. What happens next

### The owner's steps, in this order

1. **Push the fork:** `git push origin feature-afts3-bridge` in `../pysystemtrade`. The review and the
   commit, step 0 in `../afts3/docs/handover/merge-readiness.md`, are done.
2. **Open a draft pull request** from `feature/pysystemtrade-integration` into `develop`. It gives that
   branch its first CI run and merges nothing.
3. **The Stage C steps**, 1 to 8 in the same file: the IB Gateway, the account prefix, the price
   bootstrap, the first supervised cycle, ADR-001, the gate, the merge. ADR-001 and the gate run are agent
   tasks (table below).
4. **Decision 8** in the plan: compare the recorded positions with the Gateway's before orders are
   created? Recommended: yes, before Stage D.

**No pull request for the enhancement branch yet.** It contains the unmerged commits of Stages A to C
and would carry them into `develop` before their gate. GitHub suggests one after every push; ignore it.

### What you may do when the owner asks

| Request | How |
|---|---|
| Explain the fork's changes | Start with the docstring of `position_integrity.py`, then `git show d267ebb7 -- afts3_bridge/run_guarded.py`, then "Committed in d267ebb7" in `AFTS3-PATCHES.md`. State the limit (section 6) as clearly as the check |
| Commit a later change in the fork, such as the account prefix | Only on a clear request: the approval of 2026-12-20 covered `d267ebb7` and its record. In `../pysystemtrade`: run the check in section 6, then commit as "Committing the bridge" in `AFTS3-PATCHES.md` says, with the trailer of section 8. `git show --stat HEAD` must list only the files you meant. In `../afts3`: `pinned: yes`, and 39 passed. Then record the commit in `AFTS3-PATCHES.md` and commit that file alone (precedent: `d267ebb7`, then `21c9f303`). Leave the push to the owner |
| Open the pull request | Only the draft, from `feature/pysystemtrade-integration` into **`develop`** (GitHub may offer `main`). Never mark it ready or merge it. `gh` is not installed, so you can give the owner this link: <https://github.com/septem9907/afts3/compare/develop...feature/pysystemtrade-integration> |
| Fix a CI failure on that pull request | The fix is made in `../afts3`, the production folder: not while a cycle may run, and leave the tree clean. If it needs a frozen path (section 6), stop and ask |
| "The first cycle is done, here is the output" | **This does not start Phase 3.** In `../afts3`: (1) compare the output with "First IB run checklist" and "Evidence for ADR-001" in the daily-cycle runbook; (2) write `docs/adr/ADR-001-production-path.md`, as Task 17 Step 3 of `docs/plan/plan-pysystemtrade-integration.md` says (this plan has another Task 17); (3) once the owner accepts it, run the Stage C gate, step 6 of `merge-readiness.md` |
| Update the owner's manual | A Claude Doc, "AFTS3 Stage C — owner's manual". The repository has no link to it: ask the owner. It does not describe the position check, and should before the first cycle. The source is runbook step 9 in `../afts3` |

## 5. The remaining phases

Ask the owner before each phase: the approval for local commits covered Phase 1 only. The plan has the
full tasks. This table adds what Phase 1 taught.

| Phase | Starts when | First step | Watch out for |
|---|---|---|---|
| **2.** What is left: Task 12 (recorded environment), steps 2 and 3 of Task 13 (runbook, spec, notebooks) and Task 14 (short handover). Tasks 9, 10, 11 and step 1 of Task 13 are built | Stages A to C are merged into `develop` on GitHub | `git fetch origin && git merge origin/develop` (the local `develop` is old; "Already up to date" means that Stages A to C are not merged yet). Then run the full gate as the new baseline | A trial merge of the integration branch is clean today, and the merged tree passed the whole suite and the 39 cross-repository tests (2026-12-20, in a throwaway clone). A Stage C fix in `cli.py`, `targets.py`, `targets_file.py` or `reconcile.py` must be merged by hand with Tasks 9 and 11. Once the Stage C gate has edited its row, expect a conflict in the table "After v3.0" of `plan-afts3.md`: keep both rows. Afterwards correct the sentences in `merge-readiness.md` and `HANDOVER.md` that say CI runs only for `develop`. Task 13's notebook points (dm) and (dn) are still open; Phase 1 only added the position check there. Task 14 should absorb this document |
| **3.** Tasks 15 to 18: checks at trade time, remaining entry points, snapshots, alerts | The Stage C gate is closed, which includes the first IB runs. Not between the first cycle and the gate: a fork edit then would stop the cycles and change the code the evidence describes | Read the tasks again beside the evidence of those runs | Fork work, in one batch between two cycles. Task 15 gained Step 4 (lost position folders pass as a first cycle) and should include decision 8. Task 17 must update the refusal text in `position_integrity.py` to point at the restore steps |
| **4.** Tasks 19 and 20: more instruments | The owner accepts a new intent | Write the intent; no code before that | An instrument that starts years after the others can stop the optimiser with `negative tracking-error variance`. The old code does the same |

## 6. Rules and facts that are easy to get wrong

**Commit, push, pull request, merge: each only when the owner clearly asks.** The approval for local commits
covered Phase 1. Agents do not push the fork: its own rules leave that to the owner.

**Frozen until the Stage C gate closes,** on the integration branch: `src/afts3/integrations`,
`src/afts3/backtest/targets.py`, the `pst` commands and the daily engine.

**The position check has a limit.** It compares pysystemtrade's two records with each other, not with
the broker. A second fill in the same contract, stamped before the last one, is missing from **both**
records; they agree and the check passes (PST-020). Only the Gateway's positions show it. The plan first
claimed the opposite. Never describe the check without this limit.

**On a refused position check, a running stack handler is set to Pause, never to STOP.** STOP runs a
clean-up that writes the position files; it can lose a fill or replace the damaged file. **A paused handler
runs the same clean-up at its stop time, 19:45 by default.** The owner follows "On a refused position check"
in step 9 of `../afts3/docs/runbooks/pst-daily-cycle.md`, which covers that case. The procedure was tested
with fakes only, never with a real Gateway or MongoDB.

**Do not simplify `greedy_weights`.** The scoring in full of near-equal contracts looks redundant. The
simple form bought different contracts in 403 of 3,360 tie-heavy cases.

**MongoDB runs on this Mac and the private config points at the real price store.** Every test or probe in
the fork must use fakes and a temporary folder. Never build a default `dataBlob`.

**The fork checks its format with its own ruff**, not with black. Before any fork commit, run this from
the fork's folder:

```bash
.venv/bin/ruff format --check . && .venv/bin/ruff check afts3_bridge && .venv/bin/python -m pytest afts3_bridge/tests -q
```

**A clean clone uses Python 3.13 on this Mac,** while the working copies use 3.12. Run a clean clone before
you claim a gate.

**Golden masters and parity fixtures are never edited.** A change that moves a result stops the task and
goes to the owner.

## 7. Expected results

| Check | Where | Expected |
|---|---|---|
| `uv run pytest -q` | `afts3-enhancement` | 1594 passed, 30 skipped |
| `uv run pytest -q` | `afts3` | 1395 passed, 40 skipped |
| `uv run pytest -m regression -q` / `-m parity -q` | either | 55 / 170 passed |
| `uv run mypy` | `afts3-enhancement` | no issues in 31 source files |
| `uv run pytest --nbmake book book/solutions` | either | 101 passed, 6 to 10 minutes |
| `AFTS3_PST_ROOT=../pysystemtrade uv run pytest -m pysystemtrade -q` | `afts3` | 39 passed (2026-12-20, with the fork at `d267ebb7`) |
| `.venv/bin/python -m pytest afts3_bridge/tests -q` | `pysystemtrade` | 621 passed, 1 warning |
| `.venv/bin/python -m pytest -q` | `pysystemtrade` | 103 passed, 40 skipped, 3 xfailed |

## 8. How the work is done

The owner's method, unchanged: superpowers *subagent-driven-development*. **Opus** controls, takes complex
tasks and reviews everything; **Sonnet** takes tasks of medium difficulty; **Haiku** makes the commits from
an exact file list. Implementers never commit. The rules for each role are in
[`sdd-rules/`](sdd-rules/README.md); `HANDOVER.md` §3 has the history.

Lessons from Phase 1 that are not in those files:

1. **Test a claim with the real code, not only the fakes.** The wrong claim about the position check
   survived the plan and the first tests. A reviewer found it by driving pysystemtrade's own fill code.
2. **Review operating instructions like code.** The first runbook text told the owner to STOP a running
   handler, which can cause the loss the check exists to prevent.
3. **Ask of every guard what it would still let through.** The first version of the CI check passed on most
   of the broken workflows tried against it.
4. **Usage limits stop agents without warning.** It happened twice in Phase 1. Have agents write their
   report early, check the trees, then continue the same agent with `SendMessage`.
5. **Tell Haiku committers to use only the Bash tool**, to commit with the pathspec form, and to use the
   exact trailer `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`. Several tried session tools.
6. **Measure speed on a quiet machine, old and new in one sitting.** Other agents' runs distort it.

The ledger with every finding and review is in the git-ignored folder
`.superpowers/sdd/plan-20261220/` of this working copy (`progress.md`). It can disappear; what binds is in
the plan and here.

## 9. Open decisions and small leftovers

- **Owner decisions:** 8 (section 4); 7, more instruments, later. Decision 5 (a type checker) was accepted on 2026-12-20.
- **Small gaps, none urgent:** the list "Left for later" at the end of the plan's Phase 1 summary, and
  "Before Stage D" in `../afts3/docs/handover/HANDOVER.md` §0.

## 10. Where to look

| Need | Document |
|---|---|
| Tasks, evidence, decisions | [`plan-20261220.md`](../plan/afts3-enhancement/plan-20261220.md) |
| What blocks the Stage C merge, with commands | `../afts3/docs/handover/merge-readiness.md` (not the copy in this folder) |
| The daily cycle and refusals | `../afts3/docs/runbooks/pst-daily-cycle.md`, steps 9 to 12 |
| Every change in the fork | `../pysystemtrade/AFTS3-PATCHES.md` |
| Project rules and commands | [`AGENTS.md`](../../AGENTS.md) |
| History, older rulings, the integration's record | `../afts3/docs/handover/HANDOVER.md` |
