# Runbook: pysystemtrade daily cycle on the paper account

> **Parked since 2026-12-24:** the IB account is not ready. When it is, start with
> [`ib-setup.md`](ib-setup.md), then run
> [`pst-bootstrap.md`](pst-bootstrap.md) once, then this page.

Purpose: run one daily cycle of the P3 slice (spec `docs/spec/spec-pysystemtrade-integration.md`
§6.8): pysystemtrade updates prices and capital, the `run_systems` hook asks AFTS3 for target
positions, pysystemtrade turns them into orders on the IB paper account.

The cycle is run by hand after the US close; the owner starts every step that connects to IB
(plan `docs/plan/pysystemtrade-integration/plan-pysystemtrade-integration.md`, owner decision 6). Scheduling is Stage D.

Commands run in the pysystemtrade checkout (`../pysystemtrade`, branch `feature-afts3-bridge`)
with its own environment (`.venv/bin/python`). Account ids appear only on the terminal: never
copy them into a file, an issue or a commit.

## Step 1: paper-account guard (owner)

Checks that the IB Gateway session belongs to a paper account before anything writes optimal
positions or starts an order process (FR-I12, spec §6.7). The `run_systems` hook runs the same
guard again as its first step, and step 3 (the price update) and steps 9 and 10 (the order
processes) start through `afts3_bridge.run_guarded`, which checks the stamp zone and runs the guard
again in the process itself. The stack handler (step 10) also repeats the guard while it runs.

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
   `.venv/bin/python -m pytest afts3_bridge/tests -q`.
5. Once the bridge branch is committed (bootstrap step 0), **commit this edit on the bridge branch
   too (owner)**, with the paths named after `--`:

   ```bash
   git add afts3_bridge AFTS3-PATCHES.md && git commit -m "afts3_bridge: confirm the paper-account rule" -- afts3_bridge AFTS3-PATCHES.md
   git show --stat HEAD                    # only afts3_bridge/… (and AFTS3-PATCHES.md)
   ```

   Left uncommitted, the edit makes `afts3 pst check` and the hook fail: AFTS3's pin check refuses
   a checkout with a modified tracked `*.py` file and names it. The pin check also refuses any
   commit since the pin that changes a file other than `afts3_bridge/`, `AFTS3-PATCHES.md`, the root
   `.gitignore` or a deleted root `CLAUDE.md`, which a plain `git commit` (it takes everything
   already staged) or `git commit -a` (every modified tracked file) could make: bootstrap step 0
   explains the pathspec form, which stays the advice. Then run `uv run afts3 pst check` in the
   AFTS3 checkout (`pinned: yes`) and step 1 again: it should pass.
6. Record the observed id form (never the id itself) in the plan and ADR-001.

## Before the first cycle

- The bootstrap ([pst-bootstrap.md](pst-bootstrap.md)) is done and its exit check passed.
- The hook is configured: the entries of `afts3_bridge/examples/private_control_config.yaml.example`
  (`run_systems` → `runSystemAFTS3`, `run_strategy_order_generator` →
  `orderGeneratorForBufferedPositions`) are in `private_control_config.yaml`, with `afts3_root` the
  absolute path of the AFTS3 checkout, and those of `private_config.yaml.example` are in
  `private_config.yaml` (strategy weight, `strategy_list` entry, `price_stamp_timezone`). The same
  `PYSYS_PRIVATE_CONFIG_DIR` (if you use it) is exported in every shell below.
- `price_stamp_timezone` in `private_config.yaml` names this Mac's zone, and every shell below runs
  in it: see "The stamp zone" below.
- The IB paper account holds **no positions** pysystemtrade does not know about. The stack
  handler compares its records with the broker's contract positions and, on a difference, logs
  `Break for …: locking instrument` (critical) and refuses to trade that instrument
  (`sysexecution/stack_handler/checks.py:29-52`). Close any leftover paper positions in the
  Gateway or TWS first.
- The cycle is run by hand after the US close. pysystemtrade's daily price bar for a future is
  the exchange session; run step 3 only after the session of the day you want has ended (check
  the hours with `interactive_diagnostics`, "View instrument configuration" → "View trading hours
  for all instruments" **(owner, IB: it asks the broker)**), otherwise the last bar is partial.
- The folder for the hook's audit copies exists: `mkdir -p private/backtests` in `../pysystemtrade`
  (the default `backtest_store_directory` is `private.backtests`; the hook creates only the
  strategy's sub-folder, without parents, `sysproduction/data/backtest.py:219-221`). If you use
  `PYSYS_PRIVATE_CONFIG_DIR`, use the folder `backtest_store_directory` resolves to.
- In the private control config the hook entry keeps `max_executions: 1`. The hook closes its own
  data connection (and the IB session its guard opened) at the end of each run, so a second
  execution in one process is refused by the guard ("the Gateway session reports no accounts").
- **Reading the outputs.** Several scripts below log a failure as `critical`, a warning or a
  quiet return and still exit with status 0, so the exit status proves nothing. For every
  non-interactive command, run it as
  `<command> 2>&1 | tee "$HOME/pst-scratch/logs/<name>_$(date +%Y%m%d).log"` (`mkdir -p` the folder)
  and then `grep -E "CRITICAL|ERROR|WARNING|FAIL|Traceback|Not starting|Can't start" <log>`: read
  every line it prints. Interactive menus are read on the terminal. After a pipe, `$?` is `tee`'s
  status (0), not the command's: run `set -o pipefail` once in every shell you use (zsh, this
  Mac's shell, and bash both have it), and the `echo "exit status: $?"` lines of this runbook
  (steps 1, 4, 9 and 10) then print the command's status, piped or not. (Without it, use
  `echo "exit status: $pipestatus[1]"` in zsh, or `${PIPESTATUS[0]}` in bash, right after the
  pipe.)
- Commands run in `../pysystemtrade` with `.venv/bin/python -m …` (not the
  `sysproduction/linux/scripts` wrappers, which need `~/.profile` and `$SCRIPT_PATH`). Every
  command below was checked at the pin (`e70f2c8`); prompts are quoted from the code.

### The stamp zone (`price_stamp_timezone`)

pysystemtrade stamps IB's hourly bars in the local time zone of **the process that writes them**
(it converts IB's time to local time and strips the zone), and the hook and the band-age check read
the stamps and the band dates in their own process's zone. Two processes in different zones date
the same bar differently: with the hook west of the price update (the price update on Singapore
time and the hook in a shell or a job whose `TZ` is UTC, or after travel), a store one session stale
passes the freshness check silently. So every pysystemtrade process of the cycle runs in one zone,
the one `price_stamp_timezone` in `private_config.yaml` names.

- **Set it** (required, no default): the IANA name of this Mac's zone. `readlink /etc/localtime`
  prints `/var/db/timezone/zoneinfo/<name>` (on this Mac `Asia/Singapore`). The fork's
  `afts3_bridge/examples/private_config.yaml.example` shows the key.
- **Every shell** of the cycle: `echo "TZ=[${TZ-unset}]"` prints `TZ=[unset]` (`TZ` not set: the
  process takes the Mac's zone) or `TZ=[<that name>]`. `TZ=[]` means `TZ` is set but empty, which
  is UTC: wrong (`unset TZ`, or set the name). A scheduled job (Stage D: launchd, cron) does not get
  your login shell's settings. Without `TZ` it takes the Mac's zone, not UTC, and so follows the Mac
  when you travel: give it `TZ=<that name>` explicitly.
- **Who checks.** The guarded entry point (steps 3, 9 and 10) checks it first, from the config
  alone, before the paper-account guard opens an IB connection. The hook (step 7) checks it before
  AFTS3 runs, and again at each instrument's last adjusted-price stamp. Both compare the UTC
  offsets at the time now and at 00:00 UTC of every day from 400 days before to 400 days after it,
  so a zone with the key's offset today but other daylight-saving rules (`America/Panama` for
  `America/New_York` in December) is refused whatever the season. Step 4's
  script reads the stamps in its shell's zone: run it in the same zone. These stamp writers have
  neither check: the bootstrap's seeding, which has no entry point, so bootstrap step 3 checks the
  shell by hand; `interactive_manual_check_historical_prices`, step 3's remedy for a price spike,
  which downloads from IB and writes stamps, so run it only in the shell where step 3 has just
  passed, or with `TZ=<that name>` in front of the command; and pysystemtrade's scheduled
  `run_daily_prices_updates` (Stage D, not part of this cycle).
- **A refusal** reads `Stamp-zone check refused: <reason>. …` (a `FAIL:` line from the guarded
  entry point, a critical from the hook; nothing started, nothing written). The reasons:

| Reason contains | Do |
|---|---|
| `price_stamp_timezone is not set in the private config` | Add the key. A private config pysystemtrade cannot find counts as not set (`Private configuration '…' is missing` above it): fix the folder first (bootstrap step 1.3). |
| `price_stamp_timezone '…' is not a known time zone` | Correct the name: an IANA name, as `readlink /etc/localtime` prints it after `zoneinfo/`. |
| `could not read price_stamp_timezone from pysystemtrade's config` | The private config does not parse as a mapping: fix the YAML (bootstrap step 1.3's read-back). |
| `the process's local time zone is not price_stamp_timezone '<name>': at <time> UTC the process's local zone is UTC±hhmm (…) and <name> is UTC±hhmm (…); offsets differ at N of M instants checked` (the first instant that differs; M is 802, the time now and the 801 midnights) | This process runs in another zone: check `echo "TZ=[${TZ-unset}]"` and the Mac's zone, fix them, and start the step again (or start it with `TZ=<name>`). When `<time>` is not today, the zone agrees with the key today but has other daylight-saving rules: use the key's zone itself, not one that only has the same offset now. |
| the same, ending `(checked at the last adjusted-price stamps, read in price_stamp_timezone: …)` (step 7 only) | The process's zone agrees with the key at the time now and every midnight checked, but not at a last stamp's instant (hours around a daylight-saving change): run step 7 in the configured zone itself (`TZ=<name>`). |

**Never change `price_stamp_timezone` to make a refused process pass.** The stamps already in the
store were written in the configured zone. Change the key only when the Mac's own zone changes for
good (a move), and ask first. While travelling, start every step with `TZ=<the configured name>`
in front of the command, for example `TZ=Asia/Singapore .venv/bin/python -m afts3_bridge.run_guarded
update_historical_prices`.

Limit: the offsets are compared at the time now and at midnight UTC of each day in the window
(and, in the hook, also at the last stamps), so a zone that differs from the key only for hours
around a daylight-saving change, between those midnights, passes. It matters only when one of the
two zones has daylight saving: `Asia/Singapore` has none. pysystemtrade stores each stamp with the
offset the C library gives at that instant, while the check reads the process's zone with this
year's offsets: in a zone whose standard offset changes within the window the check can refuse the
right key (a refusal, never a pass: keep the message and ask). For `Asia/Singapore`,
`America/New_York` and `Europe/London` the two agree over the window (spec §6.6 step 5).

## Step 2: the AFTS3 checkout and `uv` (owner, no IB)

The hook runs `uv run --project <afts3_root> afts3 pst positions …` with the AFTS3 checkout as its
working directory. Check, in the shell that will run step 7:

```bash
command -v uv                          # must print a path: uv is on this shell's PATH
cd ../afts3 && git status --short      # must print nothing
uv sync --locked                       # the lock file is current; the hook then needs no network
uv run afts3 pst check                 # pinned: yes (the pin, or a bridge-branch commit descending from it)
```

- `uv` must be on the PATH of **the process that runs step 7** (`update_system_backtests`, and later
  `run_systems` if it is ever scheduled), not only of an interactive shell. Missing, the hook
  fails (critical, nothing written). `uv sync --locked` fails when `uv.lock` is out of date: fix
  that in the AFTS3 checkout (owner) before the cycle.
- The AFTS3 checkout must be a source checkout (the commit lookup and `tools/pst/` resolve from
  it), not an installed copy.
- The targets file records `afts3_commit`, with `-dirty` added when the AFTS3 tree has any
  uncommitted or **untracked** file. Run cycles from a clean tree, so the audit trail names a real
  commit. `git status` printing a file means: commit it, move it, or accept `-dirty` knowingly
  (and say so in the evidence).

## Step 3: update the prices (owner, IB)

The price update writes the price stamps, in its own process's zone, so it starts through the
bridge's guarded entry point: it checks the stamp zone (see "The stamp zone" above; from the config
alone, before any connection), then runs the paper-account guard (step 1's check), and only then
starts pysystemtrade's `update_historical_prices` in the same Python process, which reads the
private config the checks read and stamps in the zone the check saw.

```bash
.venv/bin/python -m afts3_bridge.run_guarded update_historical_prices
echo "exit status: $?"
```

Never start `sysproduction.update_historical_prices` directly: it has neither check. Until the
paper-account rule is confirmed ("Confirming the paper-account rule", step 1) the guard refuses this
step too, as it refuses step 1: no cycle runs before that.

**Pass:** the line `PASS: the local time zone matches price_stamp_timezone <your zone> and the
Gateway session is on paper accounts only; starting update_historical_prices`, then the process's
own output; once it returns, exit status 0. **Fail:** `FAIL: Stamp-zone check refused: …` (no IB
connection was opened; see "The stamp zone") or `FAIL: …` with one of step 1's reasons, exit status
1, nothing downloaded: stop the cycle, fix the cause and run step 3 again. `--help` or a mistyped
process name also exits 1 and starts nothing.

No prompt. For every contract marked as sampling it downloads recent hourly and daily bars from IB,
merges them into the store, and writes the merged contract prices
(`sysproduction/update_historical_prices.py:35-44`, `:236-330`). Needs the Gateway on the paper
account and MongoDB.

**Check:** the PASS line, then lines `Added N rows at frequency … for …` per contract and no
traceback. Then look at the newest row of each instrument (step 4 does the multiple and adjusted
prices).

**On failure:**

- `Spike found in prices for <contract>: need to manually check by running
  interactive_manual_check_historical_prices` (warning, email attempt): a price moved by more than
  `max_price_spike` (8 standard deviations, `defaults.yaml:60`). That contract is not updated.
  Run `.venv/bin/python -m sysproduction.interactive_manual_check_historical_prices`, look at the rows
  it shows, accept the real ones. Do not go on to step 4 for that instrument until it is clean.
  That tool downloads from IB and writes price stamps with neither the stamp-zone check nor the
  guard (pysystemtrade's own tool, not the entry point): run it only in the shell where step 3 has
  just passed, or with `TZ=<price_stamp_timezone>` in front of the command (see "The stamp zone").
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
Each of the three must have rows for the session you want (on this Mac its afternoon rows carry
the next date: see "Why the stamps" below). (Return at the top level exits.)

**On failure:** `Can't update adjusted prices for <code> as roll has occurred but not registered
properly` (critical): the multiple prices show a roll that has not been handled. Stop the cycle for
that instrument and ask: rolling (`interactive_update_roll_status`) is a separate procedure, not
covered here. Any other exception: stop, keep the output.

### What a NaN last day does (measured), and the freshness check

- NaN prices on the last business day for **one** instrument (or a NaN current price): the AFTS3
  command refuses, because the instruments' last priced dates then differ. The hook writes
  nothing (`latest_targets` refuses; a costs-on AFTS3 backtest on such a store also raises,
  NOTE-030).
- NaN prices on the last business day for **every** instrument: AFTS3 does not refuse.
  `latest_targets` takes the previous business day, the latest date with a finite price common to
  all, and the hook's own date check uses the last business day with a finite price too, so it
  agrees. As measured before the hook had its freshness check, the targets for **yesterday's
  prices were accepted silently** and the order generator traded on them; only the `price_date`
  column showed it. The hook's freshness check (below) now refuses them after the cutoff.

The same holds for a store that was not updated at all (steps 3 and 4 skipped, or IB sent no
bar): AFTS3 and the hook read the same store, so the hook's date and price checks agree with it.
Those checks catch a store that changed between AFTS3's read and the hook's; **they cannot see a
store that is stale everywhere.** Two checks against the calendar can: the script below, against
the New York session **you** type, and the hook's freshness check in step 7, against the clock.
Both read the stamps as stored, not the business-day dates.

**Why the stamps, not `price_date`.** pysystemtrade stamps IB's hourly bars in this machine's
local time (it converts IB's time with `tz.tzlocal()` and stores `datetime.fromtimestamp` of it,
without the zone) and each daily bar at 23:00 of its session date, and the adjusted prices keep
every stamp. On a machine 8 h or more ahead of New York (this Mac, `Asia/Singapore`: 12–13 h) a
session's afternoon bars carry the next local date: on this Mac the bars from 11:00 (12:00 in summer) to 16:00 New York of Tuesday's
session are stamped Wednesday morning. So the last
business-day bin, the `price_date` of the targets file, is the day **after** the New York session
(Monday to Thursday; a Friday session's Saturday stamps fold back into Friday). That is
pysystemtrade's own binning and is not changed here, but it means a check of `price_date` against
the session date would pass a store one session stale. The calendar date of the last stamp has no
such hole: compare it with the date the session's 17:00 New York close carries in the same zone.

**The hook's freshness check (step 7).** After the file's other checks, the hook takes the
expected session from the clock: the date in `price_date_timezone` (default `America/New_York`)
if it is Monday to Friday and `price_date_cutoff` (default `"17:00"`) has passed there, otherwise
the last Monday to Friday before it. 17:00 New York ends the CME Globex day of MES, ZN and NG,
after which that session's daily bar is complete. The **expected stamp date** is the date of that
session's cutoff in the stamp zone, this machine's local zone read as pysystemtrade's IB client
reads it (in New York the session date; in Singapore the next day, a Saturday for a Friday
session). The hook refuses, with a `critical` and nothing written, when any instrument's last
finite adjusted-price stamp is dated more than `max_price_age_business_days` (default `0`)
business days (Monday to Friday) before the expected stamp date; a later stamp passes. The
critical names each instrument's last stamp, the expected stamp date, the session, the time zone,
the cutoff and the stamp zone. The three keys sit in the strategy's `run_systems` entry of the
private control config (the fork's example shows them); the stamp zone is the process's local zone,
which must match `price_stamp_timezone` in the private config (see "The stamp zone").

- **Holidays.** There is no holiday calendar: on an exchange holiday no new bar arrives, so the
  hook refuses until the next session's bar is in the store, and there is nothing new to trade.
- **The override.** After a missed cycle, `max_price_age_business_days: 1` allows a last stamp
  one business day older **for one run**; the hook then logs a warning naming the instruments and
  their ages. While the key is above 0, every run also logs a warning naming its value
  (`max_price_age_business_days is 1, not 0`), fresh days included. Set it back to `0` right
  after that run (step 7's check).
- **Config.** The hook checks the keys before AFTS3 runs; quote the cutoff (`"17:00"`), since YAML
  reads an unquoted `17:00` as the number 1020, which the hook refuses.

Its limits, at the 17:00 New York cutoff (the critical states them, and step 4's script, the same
rule, has them too):

- **Dates only.** The check compares dates, not times: a run during the session, or after a
  session cut short, can pass. Update prices and run after the close (step 3, and "Before the
  first cycle").
- **7 h to under 8 h ahead of New York.** Such a machine refuses a fresh store (loud): its last
  hourly bar, 16:00 New York, still carries the session date there, while the 17:00 close carries
  the next. Not this Mac.
- **Daily bars only.** A store holding only daily bars is refused on a machine 7 h or more ahead
  of New York (this Mac included) even when it is up to date: a session's daily bar is stamped
  23:00 of the session date, a day before the date its close carries there. That is the loud
  direction (a refusal, never a pass); the daily cycle's price update (step 3) fetches hourly bars
  as well, so it should not arise.

The script stays as the earlier check: it stops a stale cycle before capital (steps 5 and 6) and
the systems run (step 7). So, right after steps 3 and 4 and before anything else, check that each
instrument's last adjusted-price stamp reaches the New York session you expect (the session you
updated; for a run on Tuesday evening after the close, Tuesday). The script reads the stamps from
the store's Parquet files (`<store>/futures_adjusted_prices/<CODE>.parquet`, pandas only) and
applies the hook's rule at the 17:00 New York cutoff. Run it **on the machine that updated the
store**, in a shell in `price_stamp_timezone` (see "The stamp zone"), since the stamps are in that
local time. Save the script below as `check_fresh.py` in
your scratch folder (outside both repositories) and run it in the AFTS3 checkout:

<!-- freshness-check-script -->
```python
"""Freshness check: each paper instrument's last finite adjusted-price stamp is dated
no earlier than the date the New York session given on the command line closes on
here (the session you expect, not a date read from the store), so a store stale for
every instrument fails. pysystemtrade stamps IB's hourly bars in this machine's local
time, so run it on the machine that updated the store. The 17:00 New York close
carries the next local date on a machine 7 h or more ahead of New York, a session's
afternoon bars on one 8 h or more ahead (this Mac, Singapore: 12-13 h). Limits: dates
only, so a run during the session, or after a session cut short, can pass (update
prices and run after the close); a machine 7 h to under 8 h ahead of New York refuses
a fresh store, and a store of daily bars only is refused on a machine 7 h or more
ahead, both loud."""

import sys
from pathlib import Path

import numpy as np
import pandas as pd

CODES = ["SP500_micro", "US10", "GAS_US"]

store, session = Path(sys.argv[1]), pd.Timestamp(sys.argv[2])
if session.day_of_week >= 5:
    print(f"FAIL: {session.date()} is not Monday to Friday: type the session's date")
    sys.exit(1)
close = pd.Timestamp(f"{session.date()} 17:00", tz="America/New_York")
expected = close.to_pydatetime().astimezone().date()  # astimezone(): this machine
print(f"session {session.date()}: its 17:00 New York close is on {expected} here")
problems = []
for code in CODES:
    try:
        path = store / "futures_adjusted_prices" / f"{code}.parquet"
        prices = pd.read_parquet(path)["price"].astype("float64")
        finite = prices[np.isfinite(prices)]
        if len(finite) == 0:
            raise ValueError("no finite price")
        last = finite.index.max()
        age = np.busday_count(last.date(), expected)
    except Exception as exc:  # a missing instrument, an empty or unreadable file
        problems.append(f"{code}: cannot read prices ({type(exc).__name__}: {exc})")
        continue
    print(f"{code}: last adjusted-price stamp {last}")
    if age > 0:
        problems.append(f"{code}: last stamp {last}, expected a date from {expected}")
if problems:
    print("FAIL")
    print("\n".join(problems))
    sys.exit(1)
print(f"PASS: all instruments reach session {session.date()} ({expected} here)")
```

Type the New York session date yourself, in place of `YYYY-MM-DD` (never copy a date from this
page or from the store; on this Mac it is not the date of the last stamps):

```bash
cd ../afts3
SESSION=YYYY-MM-DD      # the New York session you updated, e.g. Tuesday's date
uv run python /path/to/check_fresh.py "$PARQUET_STORE" "$SESSION"
echo "exit status: $?"
```

Left as `YYYY-MM-DD`, the script stops with `DateParseError: Unknown datetime string format,
unable to parse: YYYY-MM-DD` and exit 1: type the date. A Saturday or Sunday is refused (`not
Monday to Friday`).

It first prints the date the session's close carries here (`session 2026-12-08: its 17:00 New
York close is on 2026-12-09 here` on this Mac), then each instrument's last stamp.

**Pass:** `PASS: all instruments reach session …`, exit 0. **Fail** (exit 1, `FAIL` and a line per
instrument, `last stamp …, expected a date from …`): **stop the cycle.** Re-run steps 3 and 4 and
check again; a day on which IB sent no bar for any instrument (an exchange holiday, a Gateway
outage) is not a day to trade on.
Do not go on to step 5 on a failed check. The hook repeats the check against the clock in step 7;
this script is the earlier check, before capital and systems.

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
(critical) and exits normally, so read the output: no total capital (run step 5). Without `strategy_weights` under
`strategy_capital_allocation` the default function splits the capital equally over `strategy_list`
with a warning (`strategy_allocation.py:50-78`), so a missing entry is not an error but would
give a wrong share once a second strategy exists. The hook refuses a missing or non-positive capital in step 7.

## Step 7: the systems run, through the hook (owner, IB for the guard)

The paper-account guard runs again as the hook's first step, and the hook checks the stamp zone
itself (`update_system_backtests` is started directly, not through the guarded entry point): run
this step in a shell in `price_stamp_timezone` (see "The stamp zone"). Then the hook asks AFTS3 for
the targets and writes the buffered optimal positions.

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

What the hook does, in this order (`afts3_bridge/run_system_afts3.py`, `_run_backtest`): the
paper-account guard; the strategy capital and base currency (USD only); the timeout, the freshness
keys (`price_date_timezone`, `price_date_cutoff`, `max_price_age_business_days`), the **stamp
zone** at the time now and the days around it (`price_stamp_timezone` against this process's local
zone) and the AFTS3
config (`afts3_root` absolute; the config's instruments and its SHA-256); a refusal when
pysystemtrade holds an optimal position for this strategy for an instrument that is not in the
AFTS3 config (see "Retiring an instrument" below); `uv run --project <afts3_root> afts3 pst
positions …` writing a temporary targets file; checks of that file against pysystemtrade's data
(the strategy's three instruments exactly, finite numbers, `lower ≤ upper`, each `price_date`
equal to pysystemtrade's latest adjusted-price date and each `price` to that day's adjusted
price, the capital passed, the config's SHA-256); the stamp zone again, at each instrument's last
adjusted-price stamp read in `price_stamp_timezone`; the **freshness check**, each instrument's last
adjusted-price stamp against the expected stamp date from the clock (see "The hook's freshness
check" in step 4); each instrument's priced contract; a **copy of the file kept** in the
strategy's backtest folder; and only then one `bufferedOptimalPositions` per instrument.
`max_executions` stays 1. The date and price checks compare the file with the store AFTS3 read,
so they cannot see a store that is stale everywhere; the freshness check can, after the cutoff,
as step 4's script does before capital.

**Any `critical` line from the hook stops the cycle.** Do not go on to step 8 or later until you
have read it, understood it and fixed it (a critical may also send an email).

**Check:**

- the log line `AFTS3 buffered positions written for afts3_trend_carry: 3 instruments from
  …/private/backtests/afts3_trend_carry/<time>_afts3_targets.json`;
- `max_price_age_business_days` is 0 (or back to 0, after the one run after a missed cycle): no
  warning `max_price_age_business_days is N, not 0`, which the hook logs on every run while the
  key is above 0;
- print the AFTS3 report (the newest targets file and the band per instrument):

  ```bash
  .venv/bin/python -m afts3_bridge.report afts3_trend_carry
  ```

  It lists `afts3_commit` (no `-dirty`), `pysystemtrade_commit` (the pin `e70f2c88…`, or the bridge-branch commit you are on), the capital, and per
  instrument `price_date`, `price`, `optimal`, `lower`, `upper`. The three `price_date`s are the
  business-day bin of the last stamps: the session you updated, or on this Mac the next business
  day for a Monday to Thursday session (see "Why the stamps" in step 4). Read the numbers: a
  position far from what the capital and risk target imply (NG is a 10 000 MMBtu contract) is a
  reason to stop before step 9, not after.

**On failure:** the hook logs a **critical** line `AFTS3 hook for strategy afts3_trend_carry failed
(<Error>: <message>); optimal positions written before the failure: none; targets file: …` and
raises. With `none`, nothing was written: fix and rerun. If it names instruments, a write failed
partway: those instruments have new bands and the others the old ones; do not run step 9 until a
rerun completes (a rerun rewrites all three). A targets file the hook had already kept is
renamed `…_afts3_targets.partial.json`: the AFTS3 report ignores it, and `afts3 pst reconcile`
(step 12) skips it and names it under its table (`Skipped partial targets files (failed hook
runs): …`), because pysystemtrade never held that band. Copy it to your evidence folder with the
critical line. Causes:

| Message contains | Do |
|---|---|
| `Paper-account guard refused: …` and `PaperAccountError` (the guard logs its own critical and the hook adds none) | Return to step 1. |
| `Stamp-zone check refused: …` (before AFTS3 runs: the key is missing, empty, unknown or unreadable, or this process's zone has another offset now or on a day within 400 days) | See "The stamp zone": set or correct `price_stamp_timezone`, or start this step in the configured zone (`TZ`). Nothing was run. |
| `Stamp-zone check refused: …` ending `(checked at the last adjusted-price stamps, read in price_stamp_timezone: …)` (after AFTS3 ran) | This process's zone agrees with the key at the time now and every midnight checked (other daylight-saving rules were refused before AFTS3 ran), but not at a last stamp's instant: hours around a daylight-saving change. Run step 7 in the configured zone itself (`TZ=<name>`). Nothing was written. |
| `[Errno 2] … 'uv'` or `No such file` | `uv` is not on the PATH of this process (step 2). |
| `timed out` | AFTS3 took longer than `timeout_seconds` (default 120): run the command by hand to see why; set `timeout_seconds` in the control config entry if justified. |
| `timeout_seconds … is not a positive number of seconds` | The `timeout_seconds` of the control config entry is not a finite positive number (`inf`, `0`, text): correct it. Nothing was run. |
| `price_date_timezone … is not a known time zone`, `price_date_cutoff … is not a 24-hour time 'HH:MM'` or `max_price_age_business_days … is not a whole number of business days` | Correct that key of the control config entry: an IANA time zone name, a quoted `"HH:MM"` (unquoted, `17:00` reads as 1020), a whole number 0 or more (not `1.0`, not `"1"`). Nothing was run. |
| `stale prices, older than max_price_age_business_days N allows: <code>: last adjusted-price stamp … is … before the expected stamp date …` (the freshness check; it names the session, the cutoff, the time zone, the stamp zone and the time it read) | The store does not reach the expected session for those instruments. Re-run steps 3 and 4 and step 4's script, then step 7. On an exchange holiday (no new bar for any instrument) do not trade: run the next cycle after the next session. Every last stamp at 23:00 of the session date on this Mac means daily bars only (see "Daily bars only" in step 4): keep the critical and the last rows of the adjusted prices, and ask. After a missed cycle you may set `max_price_age_business_days: 1` for one run, then back to `0`. Never edit the store or a targets file. |
| a **warning** `max_price_age_business_days is N, not 0, so this run accepts adjusted-price stamps up to N business days older than expected` (on every run while the key is above 0; the run went on) | If this was the one run after a missed cycle, set it back to `0` now; if not, set it to `0` before the next cycle. |
| a **warning** `max_price_age_business_days 1 accepted prices older than expected: <code> 1 business day, …` (the run went on) | The override is in place: if this was the one run after a missed cycle, set it back to `0` now; if not, set it to `0` and check the store (step 4) before step 9. |
| `AFTS3 exited with code N: uv run … afts3 pst positions …; last lines of stderr` | Read the stderr: usually the store (NaN last row, instruments ending on different days, `pysystemtrade checkout …` the pin). Fix the cause in the store (steps 3-4) or the checkout. |
| `AFTS3 could not start` | `uv` or the AFTS3 folder is not reachable from this process (step 2). |
| `targets file refused: …` (a `price_date` or `price` that differs from pysystemtrade's, wrong instruments, non-finite numbers, `lower > upper`) | The file is stale or the store changed under it: rerun steps 3-4 and 7. |
| `targets file capital … is not the strategy capital …` | AFTS3 wrote a capital other than the one the hook passed on its command line, which the AFTS3 command does not do: keep the log and the AFTS3 version (`afts3_commit`) and stop; never edit a targets file. |
| `config_sha256 … is not the SHA-256 … of the AFTS3 config` | The config changed while the command ran, or `afts3_config_filename` names another file than the one AFTS3 used: rerun; if it repeats, check the control config. |
| `pysystemtrade holds optimal positions for strategy … for instruments not in the AFTS3 config` | An instrument was removed from the config without being retired: see "Retiring an instrument", or put it back. |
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

**First, set the brakes you want, then create the orders through the guarded entry point.**
Overrides and position limits act **only when the order generator runs**
(`strategy_order_handling.py:85-90, 113-196`): set them *before* this step. They do nothing to
orders that are already on the stack; the stack handler checks only instrument locks and trade
limits (`create_broker_orders_from_contract_orders.py:103,137`).

Brakes, in `.venv/bin/python -m sysproduction.interactive_controls` (Return exits each level):

- `2` "Trade control (override)" → `22` "Update / add / remove override for instrument in database":
  the instrument code, then `Your value?` `-1` for "No trading" (`-2` reduce only, `0` close,
  `1` no override; `sysobjects/production/override.py:12-17`), then `y` to
  `Are you sure? (y/other)`;
- `1` "Position limits" → `11` "Change position limit for instrument": a small limit for the first
  cycles; `0` "Trade limits" → `1` "Change/add global trade limit for instrument": a trade limit
  *is* checked by the stack handler when broker orders are created, so it also holds orders
  already on the stack;
- a manual instrument lock (`interactive_order_stack` → `3` → `33`) is **not** a brake: the
  handler clears every lock that has no position break (`checks.py:54-66`).

Then create the orders. The bridge's guarded entry point runs four checks in this Python process
and starts pysystemtrade's `update_strategy_orders` only if all pass: first the stamp zone (see
"The stamp zone"; from the config alone), then the paper-account guard (step 1's check), then the
**band-age check** (`afts3_bridge/band_age.py`), then the **position check**
(`afts3_bridge/position_integrity.py`):

```bash
.venv/bin/python -m afts3_bridge.run_guarded update_strategy_orders
echo "exit status: $?"
```

Why the band-age check: the order generator trades each instrument's last band, however old. A
step 7 that was refused, not run or run on an old store writes no band, so without the check this
step would trade the previous session's bands. For each strategy whose `run_systems` `object`
resolves, as `run_systems` resolves it, to the AFTS3 hook or a subclass (`afts3_trend_carry`),
every instrument of its AFTS3 config, and any other instrument the strategy holds a band for, must
hold a `bufferedOptimalPositions` written at or after the cutoff of the expected session and not
after the time now. That is the session of step 7's freshness check: the last Monday to Friday
whose `price_date_cutoff` in `price_date_timezone` had passed when you start this step (the
`run_systems` entry's keys, defaults 17:00 New York; no holiday calendar). The hook stamps each
band with the Mac's local time, so the cutoff and the time now are read in the Mac's local zone.
After step 7 has run after the cutoff, this step passes until the next session's cutoff: run
before the cutoff or at the weekend, it accepts the previous session's (Friday's) bands. A
`run_systems` `object` that does not resolve to a class (a mistyped name or module, which step 7
cannot run either) refuses; one that resolves to another class is not checked. The check reads
the control config (YAML) and the band store on a `dataBlob` of its own (it also opens MongoDB,
for pysystemtrade's process status, and the Parquet store), closed before the process starts.
The check runs when the process starts: `update_strategy_orders` trades at once, but the
scheduled `run_strategy_order_generator` (Stage D) waits for its start time, 20:10 Mac time by
default, and trades the bands it finds then, so start it only after step 7 has written this
session's bands, inside its start window.

Why the position check: the order generator trades the difference between the band and the position
pysystemtrade has recorded, and pysystemtrade can take a wrong record for a right one without an
error. It reads a position file it cannot open (cut short by a crash or a full disk) as a position
of **0**, so the orders would come on top of the position you hold (PST-019 in
`docs/parity-log.md`), and it loses a fill stamped before the last recorded one, as in the hour a
clock change repeats (PST-020). The check first opens every file of the `strategy_positions` and
`contract_positions` folders of the Parquet store, traded or not: each must have a name
pysystemtrade reads back, hold only the `position` column, and end in a whole number of contracts
on its latest date, which must not be after the time now (both in the Mac's local zone). A closed
instrument or a rolled contract ends in 0, which is normal. Then, for each instrument, the sum of the
strategy positions must equal the sum of the contract positions. It runs on a `dataBlob` of its own
(it also opens MongoDB, for pysystemtrade's roll states, which it does not read), closed before the
process starts, and changes no position file. It runs when the process starts, as the band-age check
does: a file damaged after the scheduled `run_strategy_order_generator` (Stage D) was started is not
seen.

**What it does not see: a fill missing from both records.** The check compares pysystemtrade's two
records with each other, not with the Gateway. A fill of a contract whose own last stamp is later
raises in the contract's record, which is updated first, and ends the stack handler (the critical
`Adding a position which is older than the last position!`, then a traceback) before the strategy's
record is tried. Neither record has the fill, they agree, and once the clock is past that stamp this
check passes. Only the Gateway's positions show it: step 10's `Break for …: locking instrument`,
after which the instrument is not traded, or step 12's reconcile report. So if the stack handler
ended on that critical, compare with the Gateway before you run this step, whatever the check says
(step 12's report). **If they differ, do not run this step: ask.** And do not start the handler again
until the Mac's clock has passed that last stamp: a start before that loses the fill for good
(PST-020; step 10, "On failure").

**Pass:** the line `PASS: the local time zone matches price_stamp_timezone <your zone>, the Gateway
session is on paper accounts only, no AFTS3 band is older than its session's cutoff, every position
file can be read and strategy and contract positions agree; starting update_strategy_orders`, then
pysystemtrade's prompt; once the process returns, exit status 0. Before the first fill the line says
`no AFTS3 band is older than its session's cutoff and there is no position file yet (first cycle)`
instead. pysystemtrade keeps a file for every position it ever recorded, so once anything has been
filled that text means the position folders are lost: give no answer at the prompt (Control-C: no
order has been created yet), and do as "On a refused position check" below says.
**Fail (stamp zone):** a line `FAIL: Stamp-zone check refused: …`, exit status 1, nothing started,
no IB connection opened: see "The stamp zone". The other checks do not run.
**Fail (guard):** a line `FAIL: ...` with one of step 1's reasons, exit status 1, nothing started
and no order created: stop the cycle, as in step 1. The band-age and position checks do not run.
**Fail (band age):** a line `FAIL: Band-age check refused: <strategy>: <one entry per instrument
with a problem> (the cutoff of session <date> at 17:00 America/New_York is <date time> in the
stamp zone machine-local (+08, UTC+0800)). …`, exit status 1, nothing started and no order created;
pysystemtrade also logs it as critical, which can send an email. For example, step 9 started on
this Mac at 07:30 on Wednesday 9 December (Tuesday 18:30 in New York) when Tuesday's step 7 was
refused, so the last bands are Monday's, written at 06:31 on Tuesday, Mac time:

```
FAIL: Band-age check refused: afts3_trend_carry: GAS_US band dated 2026-12-08 06:31:02.114000, before the cutoff; SP500_micro band dated 2026-12-08 06:31:02.114000, before the cutoff; US10 band dated 2026-12-08 06:31:02.114000, before the cutoff (the cutoff of session 2026-12-08 at 17:00 America/New_York is 2026-12-09 06:00:00 in the stamp zone machine-local (+08, UTC+0800)). The order generator trades each instrument's last band however old: …
```

**Fail (positions):** a line `FAIL: Position check refused: …`, exit status 1, nothing started and
no order created; also logged as critical. For example, when the strategy's US10 file was cut
short, and when a fill reached only the contract record:

```
FAIL: Position check refused: afts3_trend_carry US10 in strategy_positions could not be read (ArrowInvalid: …). The order generator trades from the recorded positions, and pysystemtrade reads a damaged position file as 0. Run no further step of the cycle. If run_stack_handler is running, set it to Pause, not STOP: …
FAIL: Position check refused: strategy and contract positions disagree: US10 (strategies 1, contracts 4). The order generator trades from the recorded positions, …
```

**On a refused position check, go no further with the cycle.** No order was created. This never
means the process-control status STOP: on a running stack handler, STOP makes it worse (point 1).

1. **If the stack handler is running, set it to Pause, never to STOP.** (Is it running? Look at its
   terminal, and at `interactive_controls` → `4` → `40`, which also shows a handler that died as
   running.) On STOP the handler runs its end-of-day clean-up, which records the fills that are
   waiting: it replaces a damaged position file by a readable one that holds only the new fill, and
   while the clock is behind the last row it loses the fill from both records, so that this check
   passes later on a wrong position. Set it with `interactive_controls` → `4` → `41` → `run_stack_handler` → `4` (Pause), then wait for the line
   `Paused running methods:because process status is PAUSE` in the handler's terminal: a method that
   is already running finishes first (up to ten minutes per order). Orders already at IB stay working
   and may fill; pysystemtrade records those fills when you set Go again. If the reason is a last row
   `after the time now`, do what its row in the table below says. For any other reason run this step
   again now, as the check may only have met a half-written state (the handler writes the contract's
   record just before the strategy's, and writes each file in place):
   - **it passes:** it was a half-written state. The new orders are now on the stack, and Go sends
     them in its first pass, so do "Check before step 10" below first, and only then set Go (`1`);
   - **it refuses again:** leave the handler on Pause and go on with point 2.
2. Run no further step, step 10 above all: no order is sent until the records are right. (The
   report in point 4 only reads.)
3. Keep the file. Never edit, move or delete a position file to make the check pass: without the
   file pysystemtrade reads 0, which is the error the check is there to stop, and the next recorded
   fill would replace the file and its whole history.
4. Compare with the Gateway: read the positions of the named instruments in the Gateway or TWS, and
   pysystemtrade's recorded contract positions beside them in the reconcile report of step 12
   (a file it cannot open shows there as no position).
5. Ask, with the `FAIL:` line, the name of the file and the Gateway's positions (never an account
   id). There is no override.

**A paused handler still runs the clean-up at its stop time** (`19:45` by default,
`interactive_controls` → `4` → `45`), and on a STOP. If the question is still open shortly before
then, end the paused handler with Control-C in its terminal: that skips the clean-up, so the records
stay as they are. This is the one case for Control-C on the handler (step 11). Orders working at IB stay working:
cancel in the Gateway those you do not want. The process stays marked as running, on Pause: before
its next start, `4` → `43` (Mark process as close), then Go (step 10, item 2). Ask before that start
if a fill was still waiting.

`--help`, a mistyped option or a mistyped process name also exit 1 and start nothing. Never start
`sysproduction.update_strategy_orders` directly: it has none of these checks.

The reasons of the band-age check:

| Reason contains | Do |
|---|---|
| `<code> band dated <time>, before the cutoff` | Step 7 wrote no band for this session: it was refused, not run, or run before the cutoff. Read step 7's output (its critical), fix the cause, run step 7 after the cutoff, then this step again. After a missed cycle whose step 7 was refused for stale prices, the one-run override `max_price_age_business_days: 1` (step 7) is for the prices only: it lets step 7 write this session's bands, which then pass here; set it back to `0` after that run. The band age has no override, and a band is never edited. |
| `<code> band dated <time>, after the time now <time> in the stamp zone` | The Mac's clock was set back, or its time zone moved west, since step 7 wrote the band: the band's date cannot be trusted. Check the clock and the zone (the Mac's and `TZ`), then run step 7 and this step again. **In a zone with daylight saving** (New York or London, not Singapore) the hour that the autumn clock change repeats looks the same: a band written in its first pass is dated after the time now in its second. Nothing is wrong then: wait until the clock has passed `<time>` and run this step again. |
| `<code> has no band` | No band was ever written for that instrument (a new instrument, or no step 7 has completed since it was added): run step 7, then this step. |
| `band could not be read`, `is not a bufferedOptimalPositions`, `is not a time without a zone` | The band store holds something the hook does not write: stop, keep the output and ask. |
| `<strategy>: could not check (…)` | The strategy's `run_systems` entry, its AFTS3 config, the clock or the band store could not be read; the reason names the error, as step 7's would (`is not an absolute path`, `could not read the AFTS3 config`, `is not a known time zone`, `is not a 24-hour time`, an unexpected keyword argument). Correct it, run step 7, then this step. |
| `<strategy>: object '…' does not resolve …, so the check cannot tell whether it writes AFTS3 bands` (also `its run_systems entry has no object`, `is not a mapping`) | The strategy's `run_systems` `object` is mistyped (name or module) or missing, so step 7 cannot run it and wrote no band: correct the object in the private control config (for the AFTS3 strategy, `afts3_bridge.run_system_afts3.runSystemAFTS3`), run step 7, then this step. |
| `in run_strategy_order_generator but not in run_systems` | The order generator trades a strategy that no `run_systems` entry writes bands for: add its entry, or take the strategy out of `run_strategy_order_generator`. |
| `could not read the strategies` / `could not set up pysystemtrade's data for the band-age check` | The control config or MongoDB could not be read (the reason names the error): fix it and run this step again. |

The reasons of the position check (`<key>` is the file's name without `.parquet`: the strategy and
the instrument in `strategy_positions`, the instrument and the contract in `contract_positions`).
First do "On a refused position check" above, whatever the reason; the table adds what is special to
each:

| Reason contains | Meaning, and what else to do |
|---|---|
| `<key> in <folder> could not be read` | The file is damaged, or cannot be opened (the reason names the error). |
| `<key> in <folder> has no rows` / `has the columns …` / `has a last row not dated after all the others` / `ends in …, not a whole number of contracts` | The file opens but holds something pysystemtrade does not write, and would read as a wrong position. |
| `<key> in <folder> has a last row dated <time>, after the time now <time> in the stamp zone` | Until the Mac's local time has passed `<time>`, pysystemtrade cannot record a fill: each one is lost, from both records when it is the same contract. The position itself may be right. **Minutes or hours ahead** (the hour a clock change repeats, or a clock set back): wait until the local time has passed `<time>`. Until then do not start step 10, and leave a running handler on Pause, not on Go and never on STOP. Then, if a handler is on Pause, set Go for two minutes, so that it records the fills that waited (a `Break for …` in its first pass is expected then), and set Pause again. Compare with the Gateway's positions. If they agree, run this step again; if they differ, ask. If the handler's stop time comes before `<time>`, end it with Control-C first (above). **Further ahead**: the Mac's clock or zone is wrong now, or was when the row was written: check both (and `TZ`), keep the file and ask. |
| `<key> in <folder> has a last row dated in a time zone (<zone>)` | pysystemtrade never writes such a date: another tool wrote the file. No fill can be recorded after it, at any time, so nothing may be filled. Keep the file and ask. |
| `<key> in <folder> is not a name pysystemtrade reads back as this file` | The file was renamed or copied into the folder (a name with a dot in it, or a contract without its day digits), so pysystemtrade does not see its position. |
| `strategy and contract positions disagree: <code> (strategies N, contracts M)` | A fill was recorded on one side only, a file is missing, or a roll traded leg by leg has only one of its legs filled. **A roll still under way:** the handler was running, the contract order stack (`interactive_order_stack` → `0` → `2`) still shows the second leg unfilled, and the recorded contract positions agree with the Gateway's. Then nothing is lost: set Go, let that leg fill, set Pause and run this step again. **A roll left half done:** after the handler's end-of-day clean-up pysystemtrade does not create the second leg again, as there is no position left in the old contract (`roll_orders.py:34-40, 94-98`), so the refusal stays until the position has been corrected by hand. Do not start step 10 to finish it: ask. |
| `could not check the positions` / `the check failed` / `could not set up pysystemtrade's data for the position check` | The store could not be read at all (the reason names the error): when the cause is plain (a folder without read permission, no `parquet_store` in the private config), correct it and run this step again; otherwise ask. |

After the PASS line comes the same prompt as step 7 (`Which strategy?`, `0: afts3_trend_carry`,
`1: ALL`, `Your choice? <RETURN for ALL>`): type `0`. The order generator
`orderGeneratorForBufferedPositions` compares each instrument's actual position with its band and
places **instrument-level orders on the stack** (MongoDB) to trade into the band, subject to the
overrides and position limits above
(`sysexecution/strategies/classic_buffered_positions.py:37-196`). **Nothing goes to IB yet**: the
stack handler (step 10) turns them into contract orders and sends them. The generator trades to
the nearer edge of the band, not to the optimal position: with a band wholly above 0 the order is
`round(lower)`, with one wholly below 0 it is `round(upper)`, and with 0 inside the band there
is no trade (a zero order may still appear on the stack; it is harmless).

A second run in the same cycle nets against the unfilled orders already on the stack and adds only
the residual; a zero residual is refused with `Ignoring new order as either zero size or it
replicates an existing order on the stack` (`sysexecution/order_stacks/instrument_order_stack.py:71-152`;
`strategy_order_handling.py:212-226`). Still, look at the stack before rerunning.

**Check before step 10:**

```bash
.venv/bin/python -m sysproduction.interactive_order_stack
```

Menu `0` (View) → `1` (View instrument order stack): each order equals the edge described above
minus the current position. On the first cycle every position is 0. **An order you cannot explain is a
stop.** The brakes above do not remove it. Do one of these before anything else:

- delete it: `interactive_order_stack` → `4` "Delete and clean" → `41` "Delete specific order ID",
  or `40` "Delete entire stack" (both say CAREFUL; they delete from the stack in MongoDB and send
  nothing to IB). Never `42`, the end-of-day process (below);
- set a trade limit as above (checked at step 10);
- do not start step 10 at all, and leave the stack as it is until the cause is found.

Use only menu `0` (View) of `interactive_order_stack` and, under menu `4` (Delete and clean), only
`40` and `41`. These menus run without the guard: `12` ("Create (and try to execute...) IB broker
orders") and `16` ("Cash FX trade") send orders to IB, `15` ("Manual trade") creates orders for
execution, and `42` ("End of day process (cancel orders, mark all orders as complete, delete
orders)") cancels the unfilled broker orders through the tool's own connection after a `Y` to
`Are you sure?`. Never use them: an order you want cancelled at IB, cancel in the Gateway or TWS.

**On failure:** a `critical` or traceback from the generator: stop, keep the output.

## Step 10: the stack handler, in market hours (owner, IB; orders are sent here)

This is the step that sends orders to IB. pysystemtrade's stack handler has no paper-account
guard of its own (`sysproduction/run_stack_handler.py:6-28`): it connects with whatever `ib_port`
and `broker_account` its process reads from private config. If pysystemtrade does not find the
private config it prints `Private configuration '…' is missing or misconfigured` and silently
falls back to `ib_port: 4001` (`sysdata/config/private_config.py:24-29`, `defaults.yaml:41`),
which is IB's live default. So the handler is started through the bridge's guarded entry point,
which checks the stamp zone (from the config alone; a missing private config refuses there, before
any connection) and runs the paper-account guard in the same Python process and starts the handler
only on a pass: the handler then reads its private config from where the guard read it (the same
`PYSYS_PRIVATE_CONFIG_DIR` and folder). The handler it starts is the bridge's
(`afts3_bridge.guarded_stack_handler`): pysystemtrade's stack handler with the guard repeated on the
handler's own IB connection, first, then every N minutes while the process is not paused, and right
before its end-of-day clean-up (spec §6.7). In **the shell you will start the handler from**,
immediately before it:

1. confirm which config this shell loads (the read-back of bootstrap step 1.3: it must print your
   paper port, your store, `broker_account set`, and not the line `Private configuration …
   missing`). Do it again whenever the handler is restarted, however short the time since step 9;
2. check the process status and set it to Go. The bridge's handler starts only on Go: on PAUSE,
   STOP or NO-RUN it refuses to start (below). Step 11's STOP persists after the process ends, and
   a guard refusal leaves STOP too: if the last day ended on a guard refusal (step 10, "A guard
   refusal while it runs"), follow step 11's "After a guard refusal" before setting Go. In
   `interactive_controls`: `4` → `40` (View process controls and status): if `run_stack_handler` is
   not on Go, `4` → `41` (Change status of process control) → `run_stack_handler` → `1` (Go). If you
   set it to Pause yourself because step 9's position check refused, finish "On a refused position
   check" first: Go sends the orders on the stack and records the waiting fills;
3. check the window. The process runs only between its start and stop times in the Mac's local
   time, by default `00:01` and `19:45` (`syscontrol/control_config.yaml:3,15`). Started before
   `00:01` it waits; started **after `19:45` it returns at once** (`syscontrol/run_process.py:98-101,
   170-181, 279-298`). If US market hours extend past `19:45` where you are, set
   `process_configuration_stop_time` for `run_stack_handler` in the private control config first
   (it merges with the defaults) and confirm it with `interactive_controls` → `4` → `45` (View
   process configuration).
4. check the guard's entry in the private control config: `process_configuration_methods:
   run_stack_handler: afts3_paper_guard:` with `frequency: 5` (N, in minutes, 0 to 60) and
   `max_executions: -1`, as in the bridge's `afts3_bridge/examples/private_control_config.yaml.example`
   (it merges with pysystemtrade's own methods). Without it, or with a frequency above 60, the
   handler refuses to start (below).

Then start it, with the stack checked and you watching. The first cycles are supervised for their
whole duration.

```bash
.venv/bin/python -m afts3_bridge.run_guarded run_stack_handler
echo "exit status: $?"
```

The checks' verdict comes before anything the handler prints. `FAIL: Stamp-zone check refused: …`
(see "The stamp zone") or `FAIL: ...` with one of step 1's reasons, and exit status 1: nothing
started and nothing was sent; stop the cycle, as in step 1. `PASS: the local time zone matches
price_stamp_timezone <your zone> and the Gateway session is on paper accounts only; starting
run_stack_handler`: the handler starts in this process. Never start `sysproduction.run_stack_handler` directly: it has no guard of
its own.

After the PASS line there is no prompt. **If the prompt comes back within seconds, it did not
start: that is a failure, not "waiting".** The exit status after a PASS is 1 when the bridge's
handler refused to start or ended on a guard refusal (a traceback ending in
`GuardedStackHandlerError: …`; a refusal to start is logged as critical with it, a refusal while
running was logged when it happened), and 0 when the handler returned otherwise:
after a normal day, but also when pysystemtrade did not start it, so 0 does not mean it ran. Look
at the lines it printed:

- `GuardedStackHandlerError: run_stack_handler's process-control status is PAUSE, not GO: …` (or
  `STOP`, `NO-RUN`; exit status 1): item 2. On STOP after a guard refusal, step 11's "After a
  guard refusal" first;
- `GuardedStackHandlerError: Paper-account guard not scheduled to repeat: …` (exit status 1): item
  4, the guard's entry is missing or would not repeat (the message names the values it read);
- `Passed finish time of process` (outside the window, item 3), `because already running` (see
  below; both exit status 0).

Fix the cause and start again; nothing was sent. A started handler stays in the foreground and
prints a line every minute or so; it runs the loop described next.

It loops, every half second, over `afts3_paper_guard` (first in the first pass, then every N
minutes: the paper-account guard on the handler's own connection), then pysystemtrade's methods in
their order:
`check_external_position_break`, `spawn_children_from_new_instrument_orders` (contract orders from
the instrument orders), `generate_force_roll_orders`, `create_broker_orders_from_contract_orders`
(**this sends orders to IB**), `process_fills_stack`, `handle_completed_orders` and
`refresh_additional_sampling_all_instruments` (`sysproduction/run_stack_handler.py:14-28`);
`safe_stack_removal` runs once, when the process ends (step 11), right after a guard run of its
own, and only if that passes. Under PAUSE no method runs, the guard included. The guard runs
between methods,
not inside one: `create_broker_orders_from_contract_orders` with an order algo managing its orders
(up to ten minutes each) finishes first, so a session change is seen up to N minutes plus the
longest method later.

**Watch:**

- the log: `Break for …: locking instrument` (critical) means pysystemtrade's contract positions and the
  broker's differ; that instrument is locked and not traded. Investigate before anything else
  (`interactive_diagnostics` → `5` → `52`, and the Gateway's positions);
- the orders and fills in the Gateway/TWS (paper) against the order stack: `interactive_order_stack`
  → `0` → `2` (contract order stack), `3` (broker order stack), `4` (IB orders and fills); the view
  menu only (step 9: never `12`, `15`, `16` or `42`, and cancel in the Gateway);
- after the fills the strategy position (`interactive_diagnostics` → `5` → `51`) is inside the band;
- the Gateway: the handler runs the guard every N minutes on its own connection while it is not
  paused. A Gateway restart or re-login closes that connection; the guard is expected to refuse at
  its next run (`reports no accounts`), but no run has shown yet whether it sees the closed
  connection before another method fails on it (checklist item 16); an account change that kept
  the connection open would not be seen. After any Gateway restart or re-login, also run step 1's
  check (another shell is fine, same `PYSYS_PRIVATE_CONFIG_DIR`). On `FAIL`, stop the handler (step
  11); on `not a paper account`, log the Gateway out first, as in step 1.

**A guard refusal while it runs.** The handler logs two criticals (each can send an email):
`Paper-account guard refused: <reason>` (one of step 1's reasons; after a Gateway restart, `the
Gateway session reports no accounts`) or nothing before the second when the guard could not run,
then `run_stack_handler stopped sending: <reason>. No stack-handler method runs again in this
process, so no broker order and no cancellation goes through this session (orders already working
at IB stay working); process control set to STOP. Resume by hand only: AFTS3 runbook
pst-daily-cycle, step 11`. The handler then ends at once, before its next method, without its
clean-up (`safe_stack_removal not run: …`, a warning): `Process control run_stack_handler marked
close`, then a traceback ending in `GuardedStackHandlerError: run_stack_handler ended after the
paper-account guard refused: …`, and exit status 1. `interactive_controls` → `4` → `40` shows
`run_stack_handler` on `STOP`, so it does not start again until you set Go. A refusal right before
the end-of-day clean-up (at the stop time or on your STOP) looks the same. If the critical says
`process control could not be set to STOP (…)` instead, the handler still sends nothing but keeps
running until its stop time: each method it is asked to run logs `<method> not run:
run_stack_handler stopped sending (…)` once, and process control still records each method's start
and end and shows the status Go, though nothing ran; stop it as in step 11. Either way: step 11,
"After a guard refusal".

**On failure:**

- `because already running` / `Can't start process … since already running`: a former run died
  without closing. In `interactive_controls`: `4` → `43` (Mark process as close) for
  `run_stack_handler` (or `44` for all dead processes), only after confirming no stack handler is
  running.
- an order stuck or rejected at IB: leave it to the handler's end-of-day clean-up (below) or
  cancel it in the Gateway, then reconcile (step 12). Never edit the database by hand.
- `Adding a position which is older than the last position!` (critical): a fill was stamped before
  the last one recorded, because the clock repeated an hour or was set back, and pysystemtrade did
  not record it (PST-020). Never set STOP now: its clean-up would lose the waiting fills too.
  - **The handler ended with a traceback:** neither record has the fill. Do not start it again until
    the Mac's clock has passed the last recorded stamp (a clock change: until the repeated hour is
    over; a clock set back: make sure it is right now, then wait). A start before that loses the fill
    for good. Its process is still marked as running (`already running`, above), and orders at IB stay
    working.
  - **The handler goes on**, with a second critical `Error Adding a position … when updating position
    for <strategy> <code> with N`: only the strategy's record lacks the fill. Set Pause (step 11)
    until the clock has passed that stamp; if the handler's stop time comes first, do as step 9 says
    for a paused handler.

  While the clock is behind that stamp, step 9's position check refuses and names it (`a last row
  dated <time>, after the time now`).

  Either way compare the positions with the Gateway's (step 12's report) before you go on. If they
  differ, do not run step 9 and do not start or resume the handler: ask. If they agree, step 9's
  position check still has to pass: it sees a fill that only the strategy's record lacks.
- anything you do not understand: STOP it (step 11), unless the recorded positions are in doubt (a
  refused position check, the critical above): then Pause, as the clean-up on STOP writes them.

## Step 11: stopping the stack handler (owner)

Stop it from process control, not with Control-C:

- `.venv/bin/python -m sysproduction.interactive_controls` → `4` → `41` (Change status of process
  control) → choose `run_stack_handler` → `3` ("Stop (and don't run if not started)").
- Or `4` (Pause) to keep the process alive but run no methods, which holds orders as they are
  until the process ends. **Use Pause, not STOP, while the recorded positions are in doubt** (step 9,
  "On a refused position check"): the clean-up on STOP processes fills into them. The guard does not
  run while paused either. At the stop time (or on a later STOP) pysystemtrade still runs
  `safe_stack_removal` (below), as it does not check PAUSE then; the bridge runs the guard on the
  handler's connection right before it, and the clean-up runs only if the guard passes. A paused
  handler cannot be started again: the next start is refused until the status is Go (step 10, item 2).

On STOP the handler finishes its loop and runs `safe_stack_removal` on exit, after a guard run on
its connection: it cancels unfilled broker orders, processes fills and completions and clears the
stack (`sysexecution/stack_handler/stack_handler.py:23-52`). After a guard refusal, earlier or in
that last guard run, it does not: the line `safe_stack_removal not run: …` means the unfilled
broker orders stay working at IB. Wait for `Process control run_stack_handler marked close`, or for
the process to exit. **STOP stays set after the process has ended: before
the next cycle's step 10, set it back to Go** (step 10, item 2). Control-C instead skips
`safe_stack_removal`: broker orders **stay working at IB** (cancel them in the Gateway), orders
stay on the stack, and the process stays marked running (see the `already running` fix above). The
one case where you want that: a paused handler whose stop time comes while the recorded positions are
still in doubt (step 9).
Unfilled orders at the end of a clean day are cancelled by that clean-up: they are not carried over.

### After a guard refusal (owner)

The refusal set `run_stack_handler` to STOP and ended the handler; it sends nothing more, and only
a new start through the guarded entry point, under Go, resumes. In order:

1. Read the reason in the first critical (step 1's table). On `not a paper account`, or a
   `broker_account` that is not among the session's accounts, log the Gateway out before anything
   else.
2. Check that the handler has ended: the prompt is back (exit status 1) and `interactive_controls`
   → `4` → `40` shows `run_stack_handler` on STOP and not running. If the critical said `process
   control could not be set to STOP`, the handler is still running and sending nothing: stop it
   (`4` → `41` → `run_stack_handler` → `3`) and wait for `Process control run_stack_handler marked
   close` or the prompt.
3. Look at the orders still working at IB in the Gateway or TWS: orders placed before the refusal
   were neither cancelled nor modified by the handler afterwards. Cancel there, on the account
   they were placed on, any you do not want to keep working, and note it in the evidence.
4. Compare the order stacks with the Gateway's orders and fills (`interactive_order_stack` → `0` →
   `2`, `3`, `4`, the view menu only: never `42`, which cancels through its own unguarded
   connection); never edit the database by hand. Note any difference before restarting.
5. Fix the cause (log the Gateway in to the paper account) and run step 1's check: it must print
   `PASS`.
6. Set `run_stack_handler` back to Go (step 10, item 2): this clears the STOP.
7. Start it again with step 10, all its items: its start checks come first, and its first guard
   run, on its own connection, comes before any other method.

## Step 12: reconcile

Two reports, one for each side. The first is **(agent or owner, no IB)**; the second connects to IB and is **(owner, IB)**.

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
`*.json` there and refuses an invalid one by name, except the `…_afts3_targets.partial.json`
files of failed hook runs (step 7): it skips those and names them under the table. Add
`--timezone <IANA zone>` if the Mac's zone is not the one pysystemtrade's time stamps use
(default: this machine's). Exit 0 and `wrote …` means the report was produced, **even when it
shows breaks**; exit 2 and `error: …` means no report. It also exits 2 when the store holds
strategy positions for other strategies but none for `--strategy` (a mistyped name), naming the
strategies it holds. A store with no strategy position at all (the first cycle, before any fill)
is not refused: every row is then unrecorded. (pysystemtrade creates the `strategy_positions`
folder the first time it reads it, which step 9 does; a store without that folder is refused as
the wrong store.)

Open the Markdown file. Under the title is a count line `Breaks: N | pending: P | inside: I (of T
rows) | no record: R`. Per instrument and targets file, `position` is the position pysystemtrade
recorded (for an older file, the last one before the next file), or **0 when it recorded none**
(no file for the instrument, or nothing before the next file): pysystemtrade itself reads no
record as 0 and its order generator trades from that 0. Those rows show `recorded` `False`, and
`no record` counts them. Every row is tested against its band: `inside` (the position is within
`[lower, upper]`), `break` (outside the band, for an older file, or for the newest file when a
position newer than the file exists), `pending` (newest file, outside the band, no position
newer than the file, so an order is expected). Right after step 9 or during step 10 an
instrument whose order has not filled shows `pending`; after the handler's clean-up of a finished
day everything should be `inside`. A `pending` that stays after the day's clean-up, or any
`break`, means an order was not created or filled, a limit or override held it, or the
instrument is locked: find the reason (steps 9 and 10) before the next cycle and write it in
the evidence for ADR-001. An unrecorded row that is `inside` is normal for an instrument whose
band contains 0 and that has never traded. An unrecorded row for an instrument you know has
traded means the names do not match: compare `--strategy` and the codes with
`ls "$PARQUET_STORE/strategy_positions/"` (files `<strategy> <instrument>.parquet`).

**pysystemtrade against IB (owner, IB):** this report reads IB's positions and trades, so only the owner starts it (guard first, step 1).

```bash
cd ../pysystemtrade
.venv/bin/python -m sysproduction.interactive_diagnostics
```

Menu `6` (Reports) → `64` (Reconcile report) → `1: Print or 2: email or 3: file or 4: email and
file?` Return (Print). It prints the position breaks, pysystemtrade's and IB's positions, recent
trades and the optimal positions. Any listed break is a stop for the next cycle.

## Retiring an instrument (owner)

The hook refuses to run while pysystemtrade holds an optimal-position entry for this strategy for
an instrument that is not in the AFTS3 config, because the order generator trades every instrument
with an entry, however old (`run_system_afts3.py`, `_check_no_optimal_positions_outside`). At the
pin there is **no delete for optimal positions**: `optimalPositionData`
(`sysdata/production/optimal_positions.py`) has no delete method, no menu of `interactive_controls`
or `interactive_order_stack` offers one, and the Parquet class only reads and writes. Each entry is
a file in the store, `<parquet_store>/optimal_positions/<strategy> <instrument>.parquet` (one space;
`sysdata/parquet/parquet_optimal_positions.py:14-62`, key `"%s %s"` in
`sysobjects/production/tradeable_object.py:98-99`). So retiring an instrument is: close the
position while the instrument is still in the config, then take it out of the config and move
that file out of the store in one sitting. No pysystemtrade API is invented here, and the file
move below has not been run.

The order matters. Once the instrument has left the config, step 7 refuses (the dropped-instrument
check) until its file is moved, and a refused step 7 writes no band for **any** instrument. Step 9
then refuses: the band-age check finds every band, the retired instrument's included, older than
the expected session's cutoff (without that check it would trade every instrument on those old
bands). So **between taking the instrument out of the config and moving its
file, run neither step 7 nor step 9**, and on any day step 7 refuses, stop the cycle there (as for
any hook critical).

1. **Close the position, with the instrument still in the config.** Before step 9, set the
   instrument's override to `0` ("Close"): `interactive_controls` → `2` → `22`, the code,
   `Your value?` `0`, `y`. Run the cycle as usual: step 7 (the hook still writes every band, this
   instrument's included), then step 9, and check the instrument order stack: the retired
   instrument's order must be a trade to exactly flat (step 9, "Check before step 10"). Run step 10
   with all its checks, then step 11. Confirm the position is 0 in both
   `interactive_diagnostics` → `5` → `51` and the Gateway. If it is not flat yet, repeat on the next
   cycle; change nothing else.
2. **Take it out of the config and remove the entry, in one sitting**, with no pysystemtrade
   process running (every process on STOP or closed) and before the next step 7:
   - in the AFTS3 checkout, remove the instrument from `instruments` in the AFTS3 config, make the
     remaining weights sum to 1, and ask for the IDM for the new instrument count from the book's
     table (never estimate it); the config is a tracked file: commit it, so the audit trail names a
     clean commit (step 2);
   - list the optimal-position files, check the exact name, and **move** (not delete) the file to
     your evidence folder:

     ```bash
     ls "$PARQUET_STORE/optimal_positions/"
     mkdir -p "$HOME/pst-scratch/retired"
     mv "$PARQUET_STORE/optimal_positions/afts3_trend_carry GAS_US.parquet" "$HOME/pst-scratch/retired/"
     ```

     (GAS_US stands for the retired instrument.)
   - clear the instrument's override back to `1` ("No override") so it does not hold the code if
     it returns.
3. **Check, then run step 7.** `.venv/bin/python -m sysproduction.interactive_diagnostics` → `5` →
   `50`: the instrument is gone from the strategy's optimal positions. Then the next cycle from
   step 1: step 7 runs without the refusal. Reconcile (step 12): the retired instrument no longer
   appears in new targets files, and older files still list it (history).

If the instrument is to stay in the strategy, put it back in the AFTS3 config instead.

## First IB run checklist (owner)

Things nobody could check without the Gateway, MongoDB or the paper account. Tick each on the
first run; write what you saw (never an account id) in the ADR-001 evidence.

1. **Paper port.** The Gateway's API port: IB's documentation gives 4002 for a Gateway paper
   session and 4001 for live; the pin shows only 4001 (`defaults.yaml:41`) and nothing about
   paper. Confirm the port in the Gateway's settings and the `ib_port` read-back (bootstrap 1.3).
2. **Account id form.** Run the rule confirmation (above): expected `DU…`, to be recorded.
3. **Market-data permissions** on the paper account for MES (CME), ZN (CBOT) and NG (NYMEX):
   historical bars for active and expired contracts (about two years); the time the seeding takes
   (IB's pacing); live data for the stack handler's execution.
4. **Roll calendars** for the three instruments, especially GAS_US (monthly cycle,
   `RollOffsetDays -35`, `CarryOffset -1`): check by eye (bootstrap step 4).
5. **Multiple prices reach the last business day**, and the adjusted series' last value equals the
   multiple prices' `PRICE` (bootstrap steps 5 and 6).
6. **`update_sampled_contracts`** gets expiries from IB and prints no `YOU NEED TO ROLL` on the
   seeded chain (bootstrap step 7).
7. **`update_fx_prices` for all twelve pairs.** Some may fail, and an exception stops the loop
   (`update_fx_prices.py:38-51`); the three USD instruments need none of them.
8. **The paper account's value** (often large) and the positions it implies (NG is 10 000 MMBtu):
   read both after step 7, before step 9.
9. **`broker_account` not in the session.** How `ib_async` and IB route an order when
   `broker_account` is not among the session's accounts is not established; the guard is the
   protection, so start the order processes only through `afts3_bridge.run_guarded` (steps 9 and
   10), never with `sysproduction.update_strategy_orders` or `sysproduction.run_stack_handler`
   directly.
10. **The hook's first run time** against `timeout_seconds` (120): `uv` may sync on first use.
    Run `uv run afts3 pst check` once beforehand so the first run is not the sync.
11. **The stack handler across the CME daily break**, outside trading hours and over a Gateway
    auto-restart: watch it. The handler repeats the guard every N minutes on its own connection;
    after any Gateway restart also run step 1's check (step 10, "Watch"). Note what the handler's
    other methods log when the Gateway closes their connection, before the guard's next run.
12. **`check_external_position_break`** on a paper account that holds non-futures or other
    positions: close them first or expect locks.
13. **`--timezone` for reconcile** against pysystemtrade's time stamps on this Mac: compare one
    row of the report with the time of a fill you watched.
14. **The hook's freshness check** closes the gap of a store stale everywhere (a NaN last day for
    every instrument, or no update), which nothing refused before. It assumes what the code at the
    pin shows but no run has: that after a session's close the last adjusted-price stamps are the
    session's hourly bars in this machine's local time (on this Mac, Wednesday about 05:00 for
    Tuesday's session) or its daily bar at 23:00 of the session date. On the first runs after the
    close, measure it: note each instrument's last raw adjusted-price stamps
    (`interactive_diagnostics` → `3` → `32`, the last rows as stored) against the New York session
    date, and check that step 4's script prints `PASS` for that session and step 7 passes without
    `max_price_age_business_days` raised. If the hook or the script refuses a store you updated
    after the close, keep the critical and those last rows, and ask before you change
    `price_date_cutoff` or `price_date_timezone`. After an evening price update, also look for a
    23:00 row dated the next session: a next-session daily bar would let a machine in New York
    pass a store one session stale (on this Mac it is still refused); keep those rows and ask.
15. **The stamp zone.** `price_stamp_timezone` in `private_config.yaml` equals this Mac's zone
    (`readlink /etc/localtime`), every shell of the cycle prints `TZ=[unset]` (or that name, never
    `TZ=[]`) for `echo "TZ=[${TZ-unset}]"`, and the PASS lines of steps 3, 9 and 10 name it. Note
    the zone name (never an account id) in the ADR-001 evidence. The check compares UTC offsets,
    measured at the pin with `dateutil.tz.tzlocal()` against the IANA zone of the same name
    (pysystemtrade stores each stamp as `datetime.fromtimestamp`, the C library's offset at that
    instant; for `Asia/Singapore` the two agree over the window, spec §6.6 step 5); no run has yet
    compared it with the stamps IB bars actually get: on the first run, check that step 3 passes
    and that the newest hourly stamps step 4 shows are in this zone (on this Mac, Wednesday about
    05:00 for Tuesday's session). Before any scheduled run (Stage D), give the launchd or cron job
    `TZ=<that name>` and check its first PASS line: a job in any other zone is refused.
16. **The periodic guard.** The guard's entry is in the private control config (step 10, item 4).
    Once, on the paper account with no order on the stack and the market closed (or before the
    first order), restart the Gateway while the handler runs and check, within N minutes, the two
    criticals of step 10 ("A guard refusal while it runs", `reports no accounts`), the handler
    ending with exit status 1, `run_stack_handler` on `STOP` in `interactive_controls` → `4` → `40`,
    nothing sent after it, and that step 11's "After a guard refusal" brings it back. Note the
    times (never an account id) in the ADR-001 evidence. No run has yet shown how `ib_async`
    reports the closed connection on this Gateway, or whether another method fails on it first;
    the guard refuses on an empty account list or on any error reading it.

## Evidence for ADR-001 (first supervised cycles)

Keep, per cycle, outside the repositories until ADR-001 is written (account ids stay out): the
commands run, the targets file and its AFTS3 report, the instrument-order stack before step 10,
the orders and fills seen in the Gateway, the two reconcile reports, and anything that failed
with how it was fixed. Keep the output of `uv run afts3 pst check` as well: it must end with
`environment: as tested`. If the packages have changed, record them again (the first command in
step 8 of [pst-move-pin.md](pst-move-pin.md), with `../pysystemtrade` for `../pysystemtrade-next`), so that the evidence and the recorded environment belong together.
