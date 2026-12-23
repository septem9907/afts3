# Runbook: set up Interactive Brokers (IB)

**Status on 2026-12-24: parked.** The IB account is not ready, so every IB step belongs to the next
phase. This page is the first thing to do when it is. It covers both repositories, AFTS3 and the
pysystemtrade fork next to it (`../pysystemtrade`).

You do not need IB for anything else: the package, the backtests, the book and all tests run without it.

## What is a placeholder today

| Where | Setting | Value now | What it does until you change it |
|---|---|---|---|
| `../pysystemtrade/private/private_config.yaml` (git-ignored) | `ib_port` | `SET_PAPER_PORT_FROM_GATEWAY` | Every connection to IB fails |
| the same file | `broker_account` | `SET_PAPER_ACCOUNT_ID_FROM_GATEWAY` | No account matches |
| `../pysystemtrade/afts3_bridge/paper_guard.py` | `PAPER_ACCOUNT_PREFIXES` | `()` (empty) | The paper-account guard refuses every account, so no guarded process starts and no order is sent |

AFTS3 itself holds no IB setting. **Leave all three as they are until step 4.** They are meant to fail:
without an `ib_port`, pysystemtrade uses 4001, which is IB's *live* port.

Already done on this Mac: MongoDB, the price store folder, the time zone and the strategy entries.

## Rules

- **Paper account only.** Never log the Gateway in to a live account for this project.
- Account ids and passwords go into the Gateway and the git-ignored private config only. Never put them
  in a tracked file, a commit, an issue or a chat.
- An agent can do step 6 and check what you paste. The login, the settings and every command that
  connects to IB are yours.

## Step 1: the accounts (IB website)

1. Open an IB account and **fund it**. IB opens a paper account only after the live account has been
   funded ([IB's guide](https://www.ibkrguides.com/clientportal/aboutpapertradingaccounts.htm)).
2. Ask for **futures** trading permission. The paper account copies its permissions from the live one.
3. In Client Portal, open User menu > Settings > Account Configuration > **Paper Trading Account**.
   Create the paper account there and note its username and password.

## Step 2: market data (IB website)

The paper strategy trades three futures:

| AFTS3 name | IB symbol | Exchange |
|---|---|---|
| SP500_micro | MES | CME |
| US10 | ZN | CBOT |
| GAS_US | NG | NYMEX |

1. In Client Portal, open Settings > Trading Platform > **Market Data Subscriptions** and subscribe to live
   data for CME, CBOT and NYMEX futures. It costs a monthly fee; choose the package on that page.
2. On the Paper Trading Account page of step 1, switch on **Share real-time market data with your paper
   trading account**. IB says it can take a day.

Shared data goes to one login at a time: do not log in to the live account while the paper Gateway runs.

## Step 3: IB Gateway (this Mac)

1. Install **IB Gateway** (the stable version) from IB's website.
2. In its login window choose **IB API** and **Paper Trading**, then log in with the paper username.
3. Open Configure > Settings > API > Settings. The names can differ a little between versions:

   | Setting | Value |
   |---|---|
   | Socket port | Write it down. IB's default is 4002 for paper and 4001 for live |
   | Read-Only API | Off. It is on by default, and blocks orders |
   | Allow connections from localhost only | On |
   | Enable ActiveX and Socket Clients | On, if your version shows it |

4. Switch on the automatic restart if your version offers it. IB still asks for the password once a week,
   after Saturday night.

## Step 4: replace the two settings

Edit `../pysystemtrade/private/private_config.yaml`: `ib_port` gets the number from step 3, and
`broker_account` the paper account id that the Gateway shows. Then read them back:

```bash
cd ../pysystemtrade && .venv/bin/python -c "
from sysdata.config.production_config import get_production_config
config = get_production_config()
for key in ('ib_ipaddress', 'ib_port', 'parquet_store', 'price_stamp_timezone'):
    print(key, '=', config.get_element_or_default(key, 'NOT SET'))
account = str(config.get_element_or_default('broker_account', 'SET_'))
print('broker_account =', 'STILL A PLACEHOLDER' if account.startswith('SET_') else 'set (hidden)')
"
```

Expected: your paper port, and `broker_account = set (hidden)`. If a line says that the private configuration
is "missing or misconfigured", stop: pysystemtrade is then using its defaults, port 4001 included.

## Step 5: ask the Gateway which accounts it manages

MongoDB must run (`brew services list` shows `mongodb-community started`) and the Gateway must be logged in.

```bash
cd ../pysystemtrade && .venv/bin/python -m afts3_bridge.check_paper_account --show
```

Expected **now**: the account ids, then `FAIL: … the paper-account rule is unconfirmed`, and exit status 1.
That is right at this point: the connection works and the guard still refuses.

- Ids that start with `DU` are paper accounts. This is the expected form; IB's guide does not state it, so
  this step confirms it.
- Ids that start with `U` are **live**. Log the Gateway out and stop.
- `could not read the accounts` means there is no connection: check that the Gateway is logged in, the port,
  and MongoDB.

## Step 6: confirm the rule in the fork

Tell an agent "the paper ids start with DU" (only the letters, never the id), or do it yourself:

1. In `../pysystemtrade/afts3_bridge/paper_guard.py` set `PAPER_ACCOUNT_PREFIXES` to `("DU",)`. The comma
   matters: without it the guard refuses the rule as malformed.
2. Run the bridge tests:

   ```bash
   cd ../pysystemtrade && .venv/bin/python -m pytest afts3_bridge/tests -q
   ```

3. Commit it on the branch `feature-afts3-bridge`, then push it yourself:

   ```bash
   cd ../pysystemtrade && git add afts3_bridge AFTS3-PATCHES.md && git commit -m "afts3_bridge: confirm the paper-account rule" -- afts3_bridge AFTS3-PATCHES.md
   ```

4. From the AFTS3 checkout, check that AFTS3 still accepts the fork. It must say `pinned: yes` and
   `environment: as tested`:

   ```bash
   uv run afts3 pst check
   ```

## Step 7: the final check

```bash
cd ../pysystemtrade && .venv/bin/python -m afts3_bridge.check_paper_account
```

Expected: `PASS: the Gateway session is on paper accounts only`. **IB is now set up.** Any `FAIL` line names its
reason; the table in step 1 of [`pst-daily-cycle.md`](pst-daily-cycle.md) explains each one.

## What comes next

1. [`pst-bootstrap.md`](pst-bootstrap.md), from step 2: load one to two years of prices from IB. Its step 0 and
   step 1 are covered here. The first download also shows whether your market data is enough.
2. [`pst-daily-cycle.md`](pst-daily-cycle.md): the first supervised trading day on the paper account.
3. The rest of the list "Parked: Interactive Brokers" in [`HANDOVER.md`](../handover/HANDOVER.md).

## Where the IB facts come from

Checked on 2026-12-24: [paper accounts](https://www.ibkrguides.com/clientportal/aboutpapertradingaccounts.htm),
[paper account settings](https://www.ibkrguides.com/clientportal/papertradingaccount.htm),
[market data subscriptions](https://www.ibkrguides.com/clientportal/usersettings/marketdatasubscriptions.htm),
[API set-up, restarts and the weekly login](https://interactivebrokers.github.io/tws-api/initial_setup.html) (IB marks
this last page as old). The Gateway's default ports and the one-day delay come from search results of IB's
support pages, which could not be opened. **Nothing here has been tried with a real Gateway yet:** trust
what the Gateway shows over this page, and correct the page.
