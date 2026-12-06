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

## Before the first cycle

- The bootstrap ([pst-bootstrap.md](pst-bootstrap.md)) is done and its exit check passed.
- The hook is configured: the entries of `afts3_bridge/examples/private_control_config.yaml.example`
  (`run_systems` → `runSystemAFTS3`, `run_strategy_order_generator` →
  `orderGeneratorForBufferedPositions`) are in `private_control_config.yaml`, with `afts3_root` the
  absolute path of the AFTS3 checkout, and those of `private_config.yaml.example` are in
  `private_config.yaml` (strategy weight, `strategy_list` entry). The same
  `PYSYS_PRIVATE_CONFIG_DIR` (if you use it) is exported in every shell below.
- The IB paper account holds **no positions** pysystemtrade does not know about. The stack
  handler compares its records with the broker's contract positions and, on a difference, logs
  `Break for …: locking instrument` (critical) and refuses to trade that instrument
  (`sysexecution/stack_handler/checks.py:29-52`). Close any leftover paper positions in the
  Gateway or TWS first.
- The cycle is run by hand after the US close. pysystemtrade's daily price bar for a future is
  the exchange session; run step 3 only after the session of the day you want has ended (check
  the hours with `interactive_diagnostics`, "View instrument configuration" → "View trading hours
  for all instruments"), otherwise the last bar is partial.
- Commands run in `../pysystemtrade` with `.venv/bin/python -m …` (not the
  `sysproduction/linux/scripts` wrappers, which need `~/.profile` and `$SCRIPT_PATH`). Every
  command below was checked at the pin (`e70f2c8`); prompts are quoted from the code.

## Step 2: the AFTS3 checkout and `uv` (owner, no IB)

The hook runs `uv run --project <afts3_root> afts3 pst positions …` with the AFTS3 checkout as its
working directory. Check, in the shell that will run step 7:

```bash
command -v uv                          # must print a path: uv is on this shell's PATH
cd ../afts3 && git status --short      # must print nothing
uv sync                                # so the hook does not need the network
uv run afts3 pst check                 # pinned: yes
```

- `uv` missing from the PATH of the process running step 7 makes the hook fail (critical, nothing
  written).
- The AFTS3 checkout must be a source checkout (the commit lookup and `tools/pst/` resolve from
  it), not an installed copy.
- The targets file records `afts3_commit`, with `-dirty` added when the AFTS3 tree has any
  uncommitted or **untracked** file. Run cycles from a clean tree, so the audit trail names a real
  commit. `git status` printing a file means: commit it, move it, or accept `-dirty` knowingly
  (and say so in the evidence).

## Step 3: update the prices (owner, IB)

```bash
.venv/bin/python -m sysproduction.update_historical_prices
```

No prompt. For every contract marked as sampling it downloads recent hourly and daily bars from IB,
merges them into the store, and writes the merged contract prices
(`sysproduction/update_historical_prices.py:35-44`, `:236-330`). Needs the Gateway on the paper
account and MongoDB.

**Check:** lines `Added N rows at frequency … for …` per contract and no traceback. Then look at
the newest row of each instrument (step 4 does the multiple and adjusted prices).

**On failure:**

- `Spike found in prices for <contract>: need to manually check by running
  interactive_manual_check_historical_prices` (warning, email attempt): a price moved by more than
  `max_price_spike` (8 standard deviations, `defaults.yaml:60`). That contract is not updated.
  Run `.venv/bin/python -m sysproduction.interactive_manual_check_historical_prices`, look at the rows
  it shows, accept the real ones. Do not go on to step 4 for that instrument until it is clean.
- `No contracts marked for sampling for <instrument>`: the bootstrap's `update_sampled_contracts`
  was not run (or the instrument's contracts have all expired). Run
  `.venv/bin/python -m sysproduction.update_sampled_contracts` (press Return for ALL).
- `Something went wrong with getting prices for …` or `No broker prices found`: IB returned
  nothing (Gateway not logged in, market-data permission, a holiday). Fix, rerun; the run is
  idempotent.

## Step 4: update multiple and adjusted prices (owner, no IB)

```bash
.venv/bin/python -m sysproduction.update_multiple_adjusted_prices
```

```
Instrument code?(Return for ALL)
```

Press Return for the three instruments (a code does one and then asks again until Return). It
extends the multiple prices from the merged contract prices and the adjusted prices from those
(`sysproduction/update_multiple_adjusted_prices.py:27-120`). The prompt has no space before the
parenthesis.

**Check:** no `critical` line. This script **logs failures and exits normally**: a `critical`
line `Something went wrong with adjusted prices for <code>! […]` does not stop it or change the exit
status, so read the output. Then check the newest prices:

```bash
.venv/bin/python -m sysproduction.interactive_diagnostics
```

Menu: `3` (View prices) → `32` (Adjusted prices) → the instrument code; it prints the recent rows.
Each of the three must have a row for the day you want. (Return at the top level exits.)

**On failure:** `Can't update adjusted prices for <code> as roll has occurred but not registered
properly` (critical): the multiple prices show a roll that has not been handled. Stop the cycle for
that instrument and ask: rolling (`interactive_update_roll_status`) is a separate procedure, not
covered here. Any other exception: stop, keep the output.

A store whose last business day has only NaN prices for an instrument makes the next steps
refuse: step 7 writes nothing (`latest_targets` refuses a NaN row, spec §6.4) and a costs-on
AFTS3 backtest on that store raises (NOTE-030). Re-run step 3 and step 4, check the stamps with the
menu above, and do not go on until the last row of every instrument has a price.

## Step 5: update total capital (owner, IB)

```bash
.venv/bin/python -m sysproduction.update_total_capital
```

No prompt. Reads the paper account's value and margin from IB and stores them
(`sysproduction/update_total_capital.py:10-98`).

**Check:** `Broker account value is …` then `New capital is …`. The first run ever logs
`No total capital - setting up with current broker account value` as **critical**: expected once,
and it may try to send an email. The value is the paper account's: IB paper accounts usually start
large, and this value sizes the positions, so read it before step 7.

**On failure:** `Error … whilst updating total capital` (critical) means the new value was refused,
usually as a spike against the stored one (a deposit, or a withdrawal not recorded). Use
`.venv/bin/python -m sysproduction.interactive_update_capital_manual` to correct it; do not go on
with a wrong capital.

## Step 6: update strategy capital (owner, no IB)

```bash
.venv/bin/python -m sysproduction.update_strategy_capital
```

No prompt. Allocates the total to strategies with `strategy_capital_allocation` from private config
(`afts3_trend_carry: 100.0` in the template, so all of it) and writes it
(`sysproduction/update_strategy_capital.py:16-60`).

**Check:** `Updated capital for afts3_trend_carry to …` (equal to the capital of step 5, since the
weight is the only one). **On failure:** it logs `Error […] whilst allocating strategy capital`
(critical) and exits normally, so read the output: no total capital (run step 5) or a missing
`strategy_capital_allocation` entry. The hook refuses a missing or non-positive capital in step 7.

## Step 7: the systems run, through the hook (owner, IB for the guard)

The paper-account guard runs again as the hook's first step. Then the hook asks AFTS3 for the
targets and writes the buffered optimal positions.

```bash
.venv/bin/python -m sysproduction.update_system_backtests
```

```
Which strategy?
0: afts3_trend_carry
1: ALL


Your choice? <RETURN for ALL>
```

Type the number printed next to `afts3_trend_carry` (here `0`) and Return. (Return alone runs every
strategy configured for `run_systems`; with the template that is the same strategy. A number not in
the list prints `Not a valid option` and asks again.) Needs `uv` on this process's PATH
(step 2).

What the hook does, in this order (`afts3_bridge/run_system_afts3.py`): the paper-account guard;
the strategy capital and base currency (USD only); `uv run --project <afts3_root> afts3 pst
positions …` writing a temporary targets file; checks of that file against pysystemtrade's data
(the strategy's three instruments exactly, finite numbers, `lower ≤ upper`, the capital passed, each
`price_date` equal to pysystemtrade's latest adjusted-price date); a **copy of the file kept** in the
strategy's backtest folder; and only then one `bufferedOptimalPositions` per instrument.

**Check:**

- the log line `AFTS3 buffered positions written for afts3_trend_carry: 3 instruments from
  …/private/backtests/afts3_trend_carry/<time>_afts3_targets.json`;
- print the AFTS3 report (the newest targets file and the band per instrument):

  ```bash
  .venv/bin/python -m afts3_bridge.report afts3_trend_carry
  ```

  It lists `afts3_commit` (no `-dirty`), `pysystemtrade_commit` (`e70f2c88…`), the capital, and per
  instrument `price_date`, `price`, `optimal`, `lower`, `upper`. The three `price_date`s equal the
  day you updated. Read the numbers: a position far from what the capital and risk target imply
  (NG is a 10 000 MMBtu contract) is a reason to stop before step 9, not after.

**On failure:** the hook logs a **critical** line `AFTS3 hook for strategy afts3_trend_carry failed
(<Error>: <message>); optimal positions written before the failure: none` and raises. With
`none`, nothing was written: fix and rerun. If it names instruments, a write failed partway:
those instruments have new bands and the others the old ones; do not run step 9 until a rerun
completes (a rerun rewrites all three). Causes:

| Message contains | Do |
|---|---|
| `FAIL`/`PaperAccountError` (the guard) | Return to step 1. |
| `[Errno 2] … 'uv'` or `No such file` | `uv` is not on the PATH of this process (step 2). |
| `timed out` | AFTS3 took longer than `timeout_seconds` (default 120): run the command by hand to see why; set `timeout_seconds` in the control config entry if justified. |
| `afts3 pst positions … exited` with the AFTS3 stderr | Read it: usually the store (NaN last row, instruments ending on different days, `pysystemtrade checkout …` the pin). Fix the cause in the store (steps 3-4) or the checkout. |
| a `price_date` that differs from pysystemtrade's | The file is stale or the store changed under it: rerun steps 3-4 and 7. |
| `is not an absolute path` | `afts3_root` in the control config. |
| `Capital data is missing` / `not a positive number` | Steps 5-6. |
| an import error or `NOT FOUND: Module afts3_bridge…` | The bridge is not installed in the sibling environment (bootstrap step 0). |

pysystemtrade's own `strategy_report` cannot report this strategy (it raises `IndexError` for a
strategy without a stored backtest, `sysproduction/data/backtest.py:72-77`, uncaught in
`sysproduction/reporting/strategies_report.py:51`): do not pick it in `interactive_diagnostics`
(Reports → 65), and if you run `run_reports` use the `reports:` block (without `strategy_report`)
that the example private config carries commented out.

## Step 8: look at the optimal positions (owner, no IB)

```bash
.venv/bin/python -m sysproduction.interactive_diagnostics
```

Menu `5` (View positions & orders) → `50` (Optimal position history, instruments for strategy) →
the strategy: it prints the lower and upper positions written in step 7. They must match the report
of step 7. Then `Return` out of the menu.

## Step 9: create the instrument orders (owner)

First run the guard again (step 1 commands), because the Gateway session may have changed since:
**Pass** is required, otherwise stop.

```bash
.venv/bin/python -m sysproduction.update_strategy_orders
```

Same prompt as step 7 (`Which strategy?`, `0: afts3_trend_carry`, `1: ALL`, `Your choice? <RETURN
for ALL>`): type `0`. The order generator `orderGeneratorForBufferedPositions` compares each
instrument's actual position with its band and places **instrument-level orders on the stack**
(MongoDB) to trade into the band, subject to the trade limits, position limits and overrides
(`sysexecution/strategies/classic_buffered_positions.py:38-140`). **Nothing goes to IB yet**: the
stack handler (step 10) turns them into contract orders and sends them.

**Check before step 10:**

```bash
.venv/bin/python -m sysproduction.interactive_order_stack
```

Menu `0` (View) → `1` (View instrument order stack): the orders match the difference between the
bands and the current positions. On the first cycle every position is 0, so you expect one order
per instrument whose band does not contain 0, of about the band's size. **An order you cannot
explain is a stop**: leave the menu, do not start step 10, and either delete the stack from the same
tool (menu `4`, "Delete and clean") or set a brake first (below). (Return exits each menu level.)

Brakes, in `.venv/bin/python -m sysproduction.interactive_controls`:

- `2` "Trade control (override)" → `22` "Update / add / remove override for instrument in database":
  the instrument code, then `Your value?` `-1` for "No trading" (`-2` reduce only, `0` close,
  `1` no override; `sysobjects/production/override.py:12-17`), then `y` to
  `Are you sure? (y/other)`;
- `1` "Position limits" and `0` "Trade limits": set a small limit for the first cycles;
- `4` "Process control" → `41` to STOP or PAUSE the stack handler (step 11).

**On failure:** a `critical` or traceback from the generator: stop, keep the output. The generator
reads the stack and the positions each time it runs, but this runbook has not checked what a second
run does to orders already on the stack: after a failure, look at the instrument order stack
(menu `0` → `1` above) before running it again, and run it once per cycle.

## Step 10: the stack handler, in market hours (owner, IB; orders are sent here)

Do this only with the paper-account guard just passed (step 9), the stack checked, and you watching.
The first cycles are supervised by the owner for their whole duration.

```bash
.venv/bin/python -m sysproduction.run_stack_handler
```

No prompt. The process waits for its start time and runs between its start and stop times in the
Mac's local time: by default `00:01` to `19:45` (`syscontrol/control_config.yaml:3,15`, process
`run_stack_handler`). If US market hours extend past that in your time zone, the handler stops itself
(`Passed finish time of process`) while orders are working: set `process_configuration_stop_time`
for `run_stack_handler` in the private control config and confirm it with `interactive_controls`
→ `4` → `45` (View process configuration). It does not exit by itself earlier: it loops over, every
half second, `check_external_position_break`, `spawn_children_from_new_instrument_orders` (contract
orders from the instrument orders), `create_broker_orders_from_contract_orders` (**this sends
orders to IB**), `process_fills_stack`, `handle_completed_orders`, `generate_force_roll_orders`
and `refresh_additional_sampling_all_instruments`
(`sysproduction/run_stack_handler.py:14-28`).

**Watch:**

- the log: `Break for …: locking instrument` (critical) means pysystemtrade's contract positions and the
  broker's differ; that instrument is locked and not traded. Investigate before anything else
  (`interactive_diagnostics` → `5` → `52`, and the Gateway's positions);
- the orders and fills in the Gateway/TWS (paper) against the order stack: `interactive_order_stack`
  → `0` → `2` (contract order stack), `3` (broker order stack), `4` (IB orders and fills);
- after the fills the strategy position (`interactive_diagnostics` → `5` → `51`) is inside the band.

**On failure:**

- `Can't start process … since already running`/`because already running`: a former run died without
  closing. In `interactive_controls`: `4` → `43` (Mark process as close) for `run_stack_handler`
  (or `44` for all dead processes), only after confirming no stack handler is running.
- an order stuck or rejected at IB: leave it to the handler's end-of-day clean-up (below) or
  cancel it in the Gateway, then reconcile (step 12). Never edit the database by hand.
- anything you do not understand: STOP it (step 11).

## Step 11: stopping the stack handler (owner)

Stop it from process control, not with Control-C:

- `.venv/bin/python -m sysproduction.interactive_controls` → `4` → `41` (Change status of process
  control) → choose `run_stack_handler` → `3` ("Stop (and don't run if not started)").
- Or `4` (Pause) to keep the process alive but run no methods, which holds orders as they are.

On STOP the handler finishes its loop and runs `safe_stack_removal` on exit: it cancels unfilled
broker orders, processes fills and completions and clears the stack
(`sysexecution/stack_handler/stack_handler.py:23-52`). Wait for `Process control run_stack_handler
marked close`, or for the process to exit. Control-C instead leaves the process marked running and
orders on the stack (see the `already running` fix above). Unfilled orders at the end of the day
are cancelled by that clean-up: they are not carried over.

## Step 12: reconcile (agent or owner, no IB)

Two reports, one for each side.

**AFTS3: targets against pysystemtrade's recorded positions** (in the AFTS3 checkout; command
as in plan Task 15):

```bash
cd ../afts3
uv run afts3 pst reconcile \
  --store "$PARQUET_STORE" \
  --targets ../pysystemtrade/private/backtests/afts3_trend_carry \
  --strategy afts3_trend_carry \
  --out "$HOME/pst-scratch/reconcile_$(date +%Y%m%d).md"
```

`--targets` is the folder where the hook keeps its targets files (`backtest_store_directory`
`private.backtests`, resolved to `private/backtests` in the pysystemtrade checkout, plus the
strategy name; `sysproduction/data/backtest.py:267-274`, checked at the pin). It reads every
`*.json` there and refuses an invalid one by name. Add `--timezone <IANA zone>` if the Mac's
zone is not the one pysystemtrade's time stamps use (default: this machine's). Exit 0 and
`wrote …` means the report was produced, **even when it shows breaks**; exit 2 and `error: …` means
no report. It also exits 2 when no instrument has a recorded position for `--strategy` (nothing
has been traded yet, or the strategy name is wrong).

Open the Markdown file. It ends with a count line `Breaks: N | pending: P | missing: M | inside: I
(of T rows)`. Per instrument and targets file, the status is `inside` (the recorded position is
within `[lower, upper]`), `break` (outside the band, and a position newer than the file exists),
`pending` (outside the band with no fill newer than the targets file, so an order is expected),
or `missing` (no position recorded for that instrument). Right after step 9 or during step 10 an
instrument whose order has not filled shows `pending`; after the handler's clean-up of a finished
day everything should be `inside`. A `pending` that stays after the day's clean-up, or any
`break`, means an order was not created or filled, a limit or override held it, or the
instrument is locked: find the reason (steps 9 and 10) before the next cycle and write it in
the evidence for ADR-001.

**pysystemtrade against IB:**

```bash
cd ../pysystemtrade
.venv/bin/python -m sysproduction.interactive_diagnostics
```

Menu `6` (Reports) → `64` (Reconcile report) → `1: Print or 2: email or 3: file or 4: email and
file?` Return (Print). It prints the position breaks, pysystemtrade's and IB's positions, recent
trades and the optimal positions. Any listed break is a stop for the next cycle.

## Evidence for ADR-001 (first supervised cycles)

Keep, per cycle, outside the repositories until ADR-001 is written (account ids stay out): the
commands run, the targets file and its AFTS3 report, the instrument-order stack before step 10,
the orders and fills seen in the Gateway, the two reconcile reports, and anything that failed
with how it was fixed.
