# Runbook: move AFTS3 to a newer pysystemtrade

AFTS3 is tested against one pysystemtrade commit, the **pin** (`PINNED_COMMIT` in
`src/afts3/integrations/pysystemtrade/__init__.py`), and refuses any other. Use this page to move the pin.

**When.** Only for a reason: a fix you need, or a change at Interactive Brokers (IB). Never while a trading cycle may
run, and not between the first IB run and the end of the Stage C gate, because the evidence must describe the code
that is kept.

**On 2026-12-24 there was nothing to move:** no Python file had changed upstream since the pin.

The work happens in a second folder, `../pysystemtrade-next`, so the folder that trades stays as it is until step 9. All
commands start in the AFTS3 folder. Committing in either repository, and pushing, need the owner's clear request; only
the owner pushes the fork.

The steps were rehearsed on 2026-12-24 in scratch copies: by hand with a commit of October 2026 as the "new" version, then with
the commands of this page and the newest upstream commit, the way back included. No trading cycle was run after the switch.

## Step 1: a new branch with the bridge on it

```bash
git -C ../pysystemtrade fetch https://github.com/pst-group/pysystemtrade.git develop
```

```bash
NEW=$(git -C ../pysystemtrade rev-parse FETCH_HEAD); echo $NEW; OLD=$(uv run python -c "from afts3.integrations.pysystemtrade import PINNED_COMMIT; print(PINNED_COMMIT)"); git -C ../pysystemtrade diff --stat $OLD $NEW | tail -1
```

`$NEW` is the new pin: the upstream commit itself, without the bridge. Write it down; the later steps use it in the same
shell. Read what changed before you go on, above all in `sysbrokers/IB`, `sysexecution`, `sysproduction` and
`sysdata/parquet`.

```bash
git -C ../pysystemtrade worktree add ../pysystemtrade-next -b feature-afts3-bridge-next $NEW
```

```bash
git -C ../pysystemtrade-next cherry-pick 59543267
```

This is the owner's housekeeping commit, which makes git ignore `.venv`. If it conflicts, run `git cherry-pick --abort` there and add
`.venv/` to the root `.gitignore` in a commit of its own.

```bash
git -C ../pysystemtrade-next checkout feature-afts3-bridge -- afts3_bridge AFTS3-PATCHES.md && git -C ../pysystemtrade-next commit -m "Bring afts3_bridge over to the new upstream commit" -- afts3_bridge AFTS3-PATCHES.md
```

## Step 2: its environment

Install the tested versions first, then pysystemtrade. That way only what the new version requires changes. The bridge must already be there
(step 1): packages are found when pysystemtrade is installed, and without it Python says `No module named 'afts3_bridge'`.

```bash
(TESTED=$PWD/tools/pst/environment-tested.txt; cd ../pysystemtrade-next && uv venv --python 3.12 && uv pip install -r $TESTED && uv pip install -e ".[parquet,dev]")
```

## Step 3: does the bridge still fit?

```bash
(cd ../pysystemtrade-next && .venv/bin/python -m pytest afts3_bridge/tests -q)
```

```bash
(cd ../pysystemtrade-next && .venv/bin/python -m pytest -q)
```

The first run matters most: these tests describe the pysystemtrade behaviour that the bridge relies on. A failure means that upstream changed
such a behaviour. Fix the bridge, not the test, unless the test only describes a detail that no longer matters. **Stop here if you cannot explain a
failure.** The second run is pysystemtrade's own suite; compare it with "Expected results" in the
[handover](../handover/HANDOVER.md).

## Step 4: point AFTS3 at the new commit

In AFTS3, set `PINNED_COMMIT` to `$NEW`. Do not commit it yet. Then:

```bash
AFTS3_PST_ROOT=../pysystemtrade-next uv run afts3 pst check
```

Expected: `pinned: yes`, and one `warning:` line for each package that step 2 changed.

## Step 5: do the numbers still agree?

```bash
AFTS3_PST_ROOT=../pysystemtrade-next uv run python tools/make_pst_parity.py --compare p1-ewmac p2-ch11
```

This runs both parity cases on the new version, writes no fixture, and prints how much each file would change:

| What it says | Meaning |
|---|---|
| `equal to the tracked fixture` | Nothing changed |
| `… rows differ, by up to 1e-13` or so | Rounding: another numpy or pandas adds up in another order. In the rehearsal 224 changed files gave at most 3e-13 |
| Anything larger than about `1e-9`, other dates, empty rows, missing files | A real change in what pysystemtrade computes |
| `meta.json: driver_versions differ` | Expected when pandas or Python changed |

## Step 6: explain every real change

Give each real change an entry in [`parity-log.md`](../parity-log.md), with its cause in pysystemtrade's code, before any tolerance in
`tests/parity/tolerances.py` moves. **If you cannot explain a change, do not move the pin.** Put the old value of `PINNED_COMMIT` back and
stop.

## Step 7: write the new fixtures

The fixtures record the commit they come from, and it must be the pin itself. So commit `PINNED_COMMIT` first (the fixtures also record whether
AFTS3 had uncommitted changes), and take the new folder off the bridge branch for a moment:

```bash
git -C ../pysystemtrade-next switch --detach $NEW && AFTS3_PST_ROOT=../pysystemtrade-next uv run python tools/make_pst_parity.py p1-ewmac p2-ch11; git -C ../pysystemtrade-next switch feature-afts3-bridge-next
```

```bash
uv run pytest -m parity -q
```

## Step 8: record the environment, then run the full gate

```bash
( echo "# pysystemtrade's environment in which its bridge tests pass (see docs/runbooks/pst-move-pin.md)."; echo "# $(../pysystemtrade-next/.venv/bin/python --version), fork commit $(git -C ../pysystemtrade-next rev-parse --short=8 HEAD), recorded $(date +%F)."; uv pip freeze --exclude-editable -p ../pysystemtrade-next/.venv/bin/python ) > tools/pst/environment-tested.txt
```

`AFTS3_PST_ROOT=../pysystemtrade-next uv run afts3 pst check` must now end with `environment: as tested`. Then:

1. Look for the old commit (`grep -rn e70f2c8 docs src tests tools`, with the old pin's first letters). Correct the documents that name it as the
   current pin: the runbooks quote pysystemtrade's prompts and line numbers, so check those against the new version. Leave history as it is.
2. In the fork, correct "Upstream base (the pin)" and the topic branch in `AFTS3-PATCHES.md`, and list the new commits.
3. Run every check in "Expected results" of the handover, with `AFTS3_PST_ROOT=../pysystemtrade-next` where it names the fork, and the whole
   book. Update the numbers there.
4. Commit the fixtures, the environment file and the documents.

## Step 9: switch the folder that trades (owner)

Only when step 8 is green, and with no pysystemtrade process running.

```bash
git -C ../pysystemtrade worktree remove ../pysystemtrade-next && git -C ../pysystemtrade switch feature-afts3-bridge-next
```

```bash
(TESTED=$PWD/tools/pst/environment-tested.txt; cd ../pysystemtrade && uv pip install -r $TESTED && uv pip install -e ".[parquet,dev]")
```

```bash
uv run afts3 pst check
```

It must say `pinned: yes` and `environment: as tested`. The private config in `private/` stays, because git ignores it. Push the fork's new branch,
and watch the next cycle as closely as the first one.

**To go back:** switch the fork to `feature-afts3-bridge` and AFTS3 to the commit before the move, then repeat the last two commands.
