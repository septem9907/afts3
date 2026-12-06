# Runbook: pysystemtrade daily cycle on the paper account

Purpose: run one daily cycle of the P3 slice (spec `docs/spec/spec-pysystemtrade-integration.md`
§6.8): pysystemtrade updates prices and capital, the `run_systems` hook asks AFTS3 for target
positions, pysystemtrade turns them into orders on the IB paper account.

The cycle is run by hand after the US close; the owner starts every step that connects to IB
(plan `docs/plan/plan-pysystemtrade-integration.md`, owner decision 6). Scheduling is Stage D.

Commands run in the pysystemtrade checkout (`../pysystemtrade`, branch `feature-afts3-bridge`)
with its own environment (`.venv/bin/python`). Account ids appear only on the terminal: never
copy them into a file, an issue or a commit.

## Step 1: paper-account guard (owner)

Checks that the IB Gateway session belongs to a paper account before anything writes optimal
positions or starts an order process (FR-I12, spec §6.7). The `run_systems` hook runs the same
guard again as its first step.

Needs: IB Gateway running and logged in to the paper account, MongoDB running (pysystemtrade
takes the IB client id from it), `broker_account` set in pysystemtrade's private config.

```bash
cd ../pysystemtrade
.venv/bin/python -m afts3_bridge.check_paper_account
echo "exit status: $?"
```

Add `--show` to also print the account ids the Gateway session manages.

**Pass:** the last line is `PASS: the Gateway session is on paper accounts only` and the exit
status is 0. Go on to step 2. Exit status 0 means only that the guard ran and passed: `--help`
and a mistyped option print the usage and exit 1, like a refusal.

**Fail:** a line `FAIL: ...` gives the reason and the exit status is 1. pysystemtrade also logs
the refusal as critical, which can send an email. Account ids in the reason are masked
(`DU*******`). The reasons:

| Reason contains | Meaning |
|---|---|
| `broker_account is not set` | The private config has no `broker_account`. |
| `reports no accounts` | The Gateway session lists no account. |
| `is not among the session's accounts` | The configured `broker_account` is not an account of this session (check with `--show`). |
| `not a paper account` | The session manages an account that is not a paper account: it may be logged in to a live account. |
| `rule is unconfirmed` | The paper-account rule has not been confirmed yet, so every account is refused: see "Confirming the paper-account rule" below. |
| `rule is malformed` | `PAPER_ACCOUNT_PREFIXES` is not a tuple of non-empty strings (for example `("DU")`, a string, instead of `("DU",)`), so every account is refused: correct the constant. |
| `could not read the accounts` / `could not set up` | The Gateway or MongoDB is not reachable, or the connection failed (the reason names the error). |
| `could not check the accounts` | The session's account list could not be checked (the reason names the error). |

**On failure: stop the cycle.** Run no further step. Fix the cause (log the Gateway in to the
paper account, correct `broker_account`, start the Gateway or MongoDB) and run step 1 again.
Never edit or bypass the guard to make it pass: only the owner's one-time confirmation of the
rule, below, changes it. On `not a paper account`, log the Gateway out before anything else.

### Confirming the paper-account rule (owner, once: plan Task 14 Step 1)

Until this is done the guard refuses every account (`rule is unconfirmed`), so no cycle can run.

1. Log the Gateway in to the **paper** account and run
   `.venv/bin/python -m afts3_bridge.check_paper_account --show`. It lists the managed ids and
   exits 1.
2. The expected form is `DU…` for an individual paper account (spec §6.7), to be confirmed here.
   An id of another form, such as `U…` (a live individual account), means the Gateway is not on
   the paper account: log out and stop. Never take the rule from such an id.
3. Set `PAPER_ACCOUNT_PREFIXES` in `afts3_bridge/paper_guard.py` to the confirmed form, as a
   tuple with a trailing comma: `("DU",)`. Without the comma, `("DU")` is a string, which the
   guard refuses as malformed. This constant is the only change: the tests read the rule as
   shipped and check that it is well formed and refuses a live-like id.
4. Run the bridge tests by their explicit path (upstream's plain `pytest` does not collect them):
   `.venv/bin/python -m pytest afts3_bridge/tests -q`. Then run step 1 again: it should pass.
5. Record the observed id form (never the id itself) in the plan and ADR-001.

The other steps (prices, capital, systems, orders, the stack handler, reconciliation) are
added by plan Task 16.
