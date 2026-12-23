# Runbook: build pysystemtrade's price history from IB (bootstrap)

> **Parked since 2026-12-24:** the IB account is not ready. When it is, start with
> [`ib-setup.md`](ib-setup.md), which covers steps 0 and 1 below; then come back
> here for step 2.

Purpose: give pysystemtrade's production store about one to two years of daily prices for the
three paper instruments (SP500_micro, US10, GAS_US) using only Interactive Brokers (spec
`docs/spec/spec-pysystemtrade-integration.md` §6.3, decision D13: IB only, a fresh start; AFTS3's
2022 data is not joined to it). Run it once, before the first daily cycle
([pst-daily-cycle.md](pst-daily-cycle.md)).

The owner starts every step that connects to IB (plan owner decision 6): those steps are marked
**(owner, IB)**. Steps without IB can be checked by an agent, but nobody else runs the IB steps.

Every command was checked against pysystemtrade at the pin
(`e70f2c886ed9470f1f076f4021ae2bb7d66b7c31`, the owner's fork on `feature-afts3-bridge`).
`file:line` references are to that commit.

## Conventions

- pysystemtrade commands run in the checkout `../pysystemtrade` with its own environment, **without
  activating it**: `.venv/bin/python …`. Use `python -m <module>` as written below. Do not use the
  `sysproduction/linux/scripts/*` wrappers: they source `~/.profile` and need `$SCRIPT_PATH`, which
  this Mac does not set.
- Every command that reads private config must see the same `PYSYS_PRIVATE_CONFIG_DIR` (step 1.3),
  so export it in the shell you use, or set it in none of them.
- A folder name given to pysystemtrade (`parquet_store`, the roll-calendar folder, the private
  config folder) is read through `resolve_path_and_filename_for_package`
  (`syscore/fileutils.py:98`): a dot in any folder name is read as a path separator
  (`/Users/me/pst.data` becomes `/Users/me/pst/data`, checked at the pin). Use absolute paths with
  no dot in any folder name.
- `$PARQUET_STORE` below stands for the `parquet_store` path of step 1.3: `export PARQUET_STORE=/Users/you/pst-data/parquet`.
- **Reading the outputs.** Several scripts log a failure as `critical`, a warning or a quiet return
  and still exit with status 0 (for example `update_sampled_contracts` printing `YOU NEED TO
  ROLL`, `update_fx_prices` reporting a spike, `update_historical_prices` warnings). For every
  non-interactive IB command run it as
  `<command> 2>&1 | tee "$HOME/pst-scratch/logs/<name>.log"` (`mkdir -p` the folder), then
  `grep -E "CRITICAL|ERROR|WARNING|Traceback" <log>` and read every line.
- **Before the first IB step of a session** (steps 3, 7 and 8 only download, but they connect),
  look at the account: with the Gateway logged in, `.venv/bin/python -m
  afts3_bridge.check_paper_account --show` prints the account ids it manages even while the rule
  is unconfirmed (exit 1 then); the ids should have the paper form, `DU…`. If they do not, log
  the Gateway out and stop.
- Account ids appear only on the terminal: never copy them into a file, an issue or a commit.
- pysystemtrade logs to the terminal at DEBUG level. A `critical` line may also try to send an
  email, which fails quietly without email settings.
- Nothing here writes into the tracked files of either repository. Do not point any step at
  `data/futures/roll_calendars_csv` or any other folder inside `../pysystemtrade`: a modified
  tracked `*.csv` makes `afts3 pst check` and `afts3 pst positions` refuse the checkout.

## Order of steps, and why it differs from the spec's list

Spec §6.3 lists `update_sampled_contracts` before the seeding. At the pin it cannot run on an
empty store: it takes its instrument list and the furthest-out contract from the **multiple prices**
(`sysproduction/update_sampled_contracts.py:25-31`, `:76-81`, `:123-137`;
`sysproduction/data/prices.py:376-432`), so with no multiple prices `ALL` does nothing and a named
instrument is refused ("is not in list"). The seeding needs only IB and the Parquet store
(`sysinit/futures/seed_price_data_from_IB.py`), not the contract table. So the order here is:
config check, seed from IB, roll calendars, multiple prices, adjusted prices, then
`update_sampled_contracts`, then FX.

## Step 0: the AFTS3 side and the sibling environment (agent or owner, no IB)

In the AFTS3 checkout:

```bash
cd ../afts3          # the AFTS3 checkout
uv sync
uv run afts3 pst check
```

Expected: five lines, `root: …/pysystemtrade`, `commit: <40-hex>  pinned: yes` (the commit printed is the checkout's HEAD: the pin `e70f2c886ed9470f1f076f4021ae2bb7d66b7c31`, or, once you have committed the bridge, that bridge-branch commit descending from it),
`python: …`, `pandas: …` and `environment: as tested`. Instead of the last line it may print `warning:`
lines, one for each package whose version is not the recorded one (`tools/pst/environment-tested.txt`): that
refuses nothing, but find out why before you trade. On failure it prints `error: …` and exits 2: the checkout is off the pin
(other than the bridge branch), a tracked `*.py`, `*.yaml`, `*.yml` or `*.csv` file is modified, or
the sibling environment is missing. Fix that before going on. If the sibling is somewhere else, set
`AFTS3_PST_ROOT`.

In the pysystemtrade checkout, after the bridge package `afts3_bridge/` was added, re-install it and
check the import from outside the checkout (plan Task 13 Step 5):

```bash
cd ../pysystemtrade
uv pip install -e ".[parquet,dev]"
(cd /tmp && /path/to/pysystemtrade/.venv/bin/python -c "import afts3_bridge, sysproduction; print('ok')")
.venv/bin/python -m pytest afts3_bridge/tests -q
```

Replace `/path/to/pysystemtrade` with the absolute path. Expected: `ok`, then the bridge tests pass
(they use no IB and no MongoDB). Use the explicit test path: upstream's plain `pytest` does not
collect `afts3_bridge/tests`.

Then review the bridge files and commit them on `feature-afts3-bridge` **(owner)**, naming the
paths after `--`, and check the commit:

```bash
git add afts3_bridge AFTS3-PATCHES.md && git commit -m "…" -- afts3_bridge AFTS3-PATCHES.md
git show --stat HEAD                    # only afts3_bridge/… and AFTS3-PATCHES.md
cd ../afts3 && uv run afts3 pst check   # pinned: yes
```

Why the pathspec: a plain `git commit` records everything already staged, not only what `git add`
just added, and `git commit -a` also records every modified tracked file. The fork checkout carries
changes of its own that are not the bridge (when this was written, a staged deletion of
`CLAUDE.md` and a modified `.gitignore`). AFTS3's pin check, which `afts3 pst check`,
`afts3 pst positions` (so the hook) and the parity drivers run, accepts a HEAD whose commits since
the pin change only `afts3_bridge/`, `AFTS3-PATCHES.md`, the root `.gitignore` (added or modified)
and the root `CLAUDE.md` (deleted), so the owner's housekeeping commit does no harm; it refuses any
other changed file and names it (`HEAD changes files outside <the accepted list>: README.md`),
a modified `CLAUDE.md` and a nested `.gitignore` included. A bridge commit should still carry
nothing else, so the pathspec form stays the advice. `git commit -- <paths>` records only
those paths and leaves every other staged or modified file as it was. If `git show --stat HEAD`
lists any file the pin check does not accept, run no cycle: AFTS3 refuses the checkout until a
new commit restores that file as it is at the pin. Record the commit in the `Committed` table of `AFTS3-PATCHES.md` (in a
later commit of the same form).

## Step 1: environment (owner)

### 1.1 MongoDB, local, as a Homebrew service

pysystemtrade keeps contract metadata, process control, order stacks and spread costs in MongoDB
(`sysproduction/data/production_data_objects.py:77-98`). Defaults: host `127.0.0.1`, port `27017`,
database `production` (`sysdata/config/defaults.yaml:48-52`).

```bash
brew tap mongodb/brew
brew install mongodb-community        # once
brew services start mongodb-community
brew services list                    # mongodb-community: started
```

Check that pysystemtrade's environment can reach it:

```bash
cd ../pysystemtrade
.venv/bin/python -c "import pymongo; print(pymongo.MongoClient('127.0.0.1', 27017, serverSelectionTimeoutMS=3000).server_info()['version'])"
```

Pass: a version number. Fail: `ServerSelectionTimeoutError` after three seconds: the service is not
running; check `brew services list` and start it. Do not go on without it.

### 1.2 IB Gateway on the paper account

Log the Gateway in to the **paper** account. In the Gateway's API settings, enable socket clients
and note the socket port (the settings are named differently across Gateway versions; confirm in the
Gateway itself). IB's documentation gives `4002` for the Gateway's paper session and `4001` for
its live session; **that comes from IB's documentation, not from the pin**, whose code and docs
only ever say `4001` ("the default for the ib Gateway", `sysdata/config/defaults.yaml:41`,
`docs/IB.md:79`) without distinguishing paper from live. So the port must be set explicitly in
step 1.3 and confirmed in the Gateway. Do not rely on the port: the paper-account guard checks the
account itself.

### 1.3 Private config

The templates are in the fork: `afts3_bridge/examples/private_config.yaml.example` and
`afts3_bridge/examples/private_control_config.yaml.example` (placeholders only). Copy their entries
into `private/private_config.yaml` and `private/private_control_config.yaml` of the pysystemtrade
checkout (the folder `private/` is git-ignored: `.gitignore:10`). **Prefer this default folder to
`PYSYS_PRIVATE_CONFIG_DIR`**: a shell that lacks the variable does not find your config and
silently falls back to pysystemtrade's defaults, including port 4001 (the live default). If you
do use the variable (`sysdata/config/private_config.py:11`, absolute path, no dot in any folder
name), set it in every shell, and check the read-back below in each one before any IB step.

`private_config.yaml` needs, besides the template's entries:

| Key | Value |
|---|---|
| `ib_ipaddress` | `127.0.0.1` (pysystemtrade's default, `defaults.yaml:40`: the Gateway runs on this Mac) |
| `ib_port` | the Gateway's **paper** port (step 1.2) |
| `ib_idoffset` | leave the default (100) unless another API client uses those ids |
| `broker_account` | the paper account id, from the Gateway's login window. Never put it anywhere but this file |
| `parquet_store` | absolute path of a new folder for the store, for example `/Users/you/pst-data/parquet` (create it: `mkdir -p`). The default `/home/me/data/parquet` does not exist on this Mac |
| `base_currency` | `USD` (the template has it; the hook supports nothing else) |
| `price_stamp_timezone` | the IANA name of this Mac's time zone: `readlink /etc/localtime` prints `/var/db/timezone/zoneinfo/<name>` (on this Mac `Asia/Singapore`). Required, no default: pysystemtrade stamps IB's bars in the local zone of the process that writes them, so the hook and `afts3_bridge.run_guarded` refuse to run in any other zone (daily-cycle runbook, "The stamp zone") |

`private_control_config.yaml` needs `afts3_root` set to the absolute path of the AFTS3 checkout
(the hook runs `uv run --project <afts3_root> afts3 pst positions …` with that folder as its working
directory, so it must be absolute and a source checkout, not an installed copy).

Check what pysystemtrade will read:

```bash
cd ../pysystemtrade
.venv/bin/python -c "
from sysdata.config.production_config import get_production_config as g
c = g()
for k in ('ib_ipaddress', 'ib_port', 'parquet_store', 'base_currency', 'mongo_host', 'price_stamp_timezone'):
    print(k, c.get_element_or_default(k, '<unset>'))
print('broker_account', 'set' if c.get_element_or_default('broker_account', None) else 'NOT SET')
"
```

Expected: your paper port, your store path, `USD`, your zone's name, and `broker_account set`. The line
`Private configuration '…' is missing or misconfigured` means the file was not found or did not
parse: the values printed are then pysystemtrade's defaults (port 4001, store `/home/me/…`), which
you must not use. Fix the path or the YAML and repeat.

## Step 2: instrument, roll and spread-cost configuration (owner, no IB)

These rows are pysystemtrade's own configuration, not market data (spec §13 C11). At the pin
production reads them straight from the repository's CSV files:

- instruments: `csvFuturesInstrumentData`, file `data/futures/csvconfig/instrumentconfig.csv`;
- roll parameters: `csvRollParametersData`, file `data/futures/csvconfig/rollconfig.csv`
  (`sysproduction/data/production_data_objects.py:71-72`);
- the IB symbol, exchange and multiplier: `sysbrokers/IB/config/ib_config_futures.csv`.

Nothing is copied for those three. Check that the three rows exist and match:

```bash
cd ../pysystemtrade
grep -E "^(SP500_micro|US10|GAS_US)," data/futures/csvconfig/instrumentconfig.csv data/futures/csvconfig/rollconfig.csv data/futures/csvconfig/spreadcosts.csv sysbrokers/IB/config/ib_config_futures.csv
```

Expected, at the pin (twelve lines, four files by three instruments):

```
instrumentconfig.csv:GAS_US,Natural gas US,10000,USD,OilGas,2.47,0,0,US
instrumentconfig.csv:SP500_micro,S&P 500 micro,5,USD,Equity,0.62,0,0,US
instrumentconfig.csv:US10,US 10 year bond note,1000,USD,Bond,1.67,0,0,US
rollconfig.csv:GAS_US,FGHJKMNQUVXZ,-35,-1,FGHJKMNQUVXZ,-4
rollconfig.csv:SP500_micro,HMUZ,-5,1,HMUZ,14
rollconfig.csv:US10,HMUZ,-25,1,HMUZ,19
spreadcosts.csv:GAS_US,0.0011
spreadcosts.csv:SP500_micro,0.13
spreadcosts.csv:US10,0.008
ib_config_futures.csv:GAS_US,NG,NYMEX,NA,10000,1,TRUE
ib_config_futures.csv:SP500_micro,MES,CME,USD,5,1,FALSE
ib_config_futures.csv:US10,ZN,CBOT,NA,1000,1,FALSE
```

(`grep` prefixes each line with the file's path.) These agree with AFTS3's catalogue (`ib_symbol`
MES, ZN, NG; point sizes 5, 1000, 10000). Another value, or a missing line, means the checkout is
not the pin or someone edited a tracked file: stop and run `uv run afts3 pst check`.

Spread costs are also read from MongoDB in production (`STORED_SPREAD_DATA: mongoSpreadCostData`),
so copy the CSV into it once. This needs MongoDB, not IB:

```bash
.venv/bin/python -m sysinit.futures.repocsv_spread_costs
```

Output and prompts (`sysinit/futures/repocsv_spread_costs.py:123-126`, `:44-61`):

```
Transfer instrument config from csv to mongo DB
Transferring from <csv> to <mongo>
New instruments ['AEX', 'ALUMINIUM', …]            (every instrument in spreadcosts.csv)
Check when adding new instruments? (say no if doing in bulk)
```

Answer `n`: it copies every instrument in `spreadcosts.csv` (hundreds of rows, configuration only)
with no further prompt. Run again later and it asks per change if a value differs; the answer for
a deliberate update is `y`, then `y` for each. An instrument without a stored cost gets `0` and a
warning (`sysdata/mongodb/mongo_spread_costs.py:51-54`), so skipping this step does not stop
anything, but the cost reports would be wrong.

## Step 3: seed contract prices from IB (owner, IB)

Seeds, per instrument, the daily and hourly prices of every contract IB lists for it, active and
expired (IB serves an expired future for about two years after its expiry), and writes the merged
price series to the Parquet store (`sysinit/futures/seed_price_data_from_IB.py:14-90`). The daily
request asks IB for one year of daily bars per contract and the hourly request one month
(`sysbrokers/IB/client/ib_price_client.py:308-317`), so a contract's history is at most the year
before its expiry (or before today, for an active one). Expect it to be slow: IB limits how fast
historical data can be asked for, and pysystemtrade waits to avoid pacing violations.

Needs: Gateway logged in to the paper account on the configured port, MongoDB running, step 1 done.

**First, the shell's zone.** The seeding stamps every hourly bar in the local zone of the shell it
runs in, and it has no guarded entry point (`seed_price_data_from_IB(instrument_code)` takes the
code as an argument and the module prompts for it), so nothing checks the zone for it. Check it by
hand, in the shell you will seed from, with the bridge's own stamp-zone check, over the same days
as the guarded entry point (it reads the config only, no IB):

```bash
cd ../pysystemtrade
echo "TZ=[${TZ-unset}]"   # TZ=[unset] (the Mac's zone) or TZ=[<your price_stamp_timezone>]; TZ=[] is UTC: wrong
.venv/bin/python -c "
from afts3_bridge.run_system_afts3 import require_stamp_zone, utc_now
from afts3_bridge.targets import stamp_zone_check_instants
from sysdata.config.production_config import get_production_config
print('PASS: this shell runs in price_stamp_timezone', require_stamp_zone(get_production_config, stamp_zone_check_instants(utc_now())))
"
```

Pass: the last line is `PASS: this shell runs in price_stamp_timezone <your zone>`. Fail: a
traceback ending in `AFTS3TargetsError: Stamp-zone check refused: …` and exit status 1: set or
correct `price_stamp_timezone` (step 1.3) or this shell's `TZ` (daily-cycle runbook, "The stamp
zone"), and check again. Seed only from a shell that passed; check again in any new shell.

Run once per instrument, from `../pysystemtrade`:

```bash
.venv/bin/python -m sysinit.futures.seed_price_data_from_IB
```

```
Get initial price data from IB
Instrument code? <return to abort> SP500_micro
```

Type the code and Return. An empty answer exits without doing anything. Repeat for `US10` and
`GAS_US`.

**Pass:** the run ends without a traceback, after log lines such as `Got N lines of prices for
SP500_micro/…` for each contract and frequency and `Writing merged data for …`. Check that the
files exist:

```bash
ls "$PARQUET_STORE/futures_contract_prices" | grep -c SP500_micro     # several files; $PARQUET_STORE is your parquet_store
```

**Fail:**

- A traceback that mentions a connection or timeout: the Gateway is not logged in, the port is
  wrong, or another API client holds the client id. Fix and run again; the run overwrites what it
  wrote (`ignore_duplication=True`).
- A line `Error getting data for …` or `No price data for …` (a warning, not an error: the run goes
  on to the next contract). A few such lines for far-forward contracts are normal. If **every**
  contract of an instrument warns, IB has refused the data (for example no market-data
  subscription for that exchange on the account, not verified at the pin): stop and report it
  rather than building from a partial set.
- An instrument code the script cannot map to IB: check step 2's `ib_config_futures.csv` line.

## Step 4: roll calendars, outside both repositories (owner, no IB)

A roll calendar says on which date each instrument moves from one contract to the next. Build it
from the prices of step 3 into a folder outside both repositories, then check it by eye.

pysystemtrade's own `rollcalendars_from_db_prices_to_csv.py` cannot be run as a script: its
`__main__` writes to `/home/rob/` (`sysinit/futures/rollcalendars_from_db_prices_to_csv.py:122-127`).
Call its function with your folder instead:

```bash
cd ../pysystemtrade
ROLLDIR="$HOME/pst-roll-calendars"        # outside both repositories; no dot in any folder name
mkdir -p "$ROLLDIR"                       # the writer does not create it
.venv/bin/python -c "
from sysinit.futures.rollcalendars_from_db_prices_to_csv import build_and_write_roll_calendar
for code in ('SP500_micro', 'US10', 'GAS_US'):
    build_and_write_roll_calendar(code, output_datapath='$ROLLDIR')
"
```

For each instrument it prints:

```
Writing to /Users/you/pst-roll-calendars
Prepping roll calendar... might take a few seconds
Are you ok to write this csv to path /Users/you/pst-roll-calendars/SP500_micro.csv? [might be worth writing and hacking manually]?
```

Answer `y` (or `n` to skip that instrument: it prints `Not writing - not happy`; `yes` and `no` also
work, anything else asks again). After `y` it prints `Adding roll calendar`. An existing file of the
same name is overwritten.

**Check by eye** (nothing is verified for you here). Open each file:

```bash
cat "$ROLLDIR/SP500_micro.csv"
```

The format is `DATE_TIME,current_contract,next_contract,carry_contract`, one row per roll, for example
(invented dates, for the shape only):

```
2031-03-10 20:00:00,20310300,20310600,20310600
2031-05-12 19:00:00,20310600,20310900,20310900
```

For each instrument:

1. dates strictly increase, and the last roll is not in the future;
2. contracts are `YYYYMM00` and only in the instrument's hold cycle (`rollconfig.csv`: SP500_micro
   and US10 `HMUZ`, so months 03, 06, 09, 12; GAS_US every month);
3. each row's `next_contract` is the following row's `current_contract` (no skipped contract);
4. the roll happens well before expiry as configured (`RollOffsetDays`: SP500_micro 5 days, US10
   25 days, GAS_US 35 days before the roll-cycle date), and nowhere near a date with no prices;
5. `carry_contract` follows `CarryOffset`: the next contract for SP500_micro and US10 (offset 1),
   the earlier month for GAS_US (offset -1, for example current `20201200` carry `20201100`).

**Fail:** the function stops with an assertion or error from `check_if_date_index_monotonic` or
`check_dates_are_valid_for_prices` (non-monotonic dates, or a roll date with no price): contracts
are missing or overlap too little. Do not hand-edit to make it pass; send the traceback and the
contract list (`ls "$PARQUET_STORE/futures_contract_prices"`) to the owner of the plan. If the calendar
looks wrong but was written, delete that file and rebuild after fixing the cause; do not continue
with a calendar you cannot explain.

## Step 5: multiple prices (owner, no IB)

Builds each instrument's current, next and carry prices from the contract prices and the roll
calendar, and writes them to the store (`futures_multiple_prices`). The module's `__main__` reads
the calendars from pysystemtrade's own `roll_calendars_csv` folder and asks `Will overwrite
existing prices are you sure?!` (`sysinit/futures/multipleprices_from_db_prices_and_csv_calendars_to_db.py:190-202`),
so call the per-instrument function with your folder:

```bash
.venv/bin/python -c "
from sysinit.futures.multipleprices_from_db_prices_and_csv_calendars_to_db import (
    process_multiple_prices_single_instrument,
)
for code in ('SP500_micro', 'US10', 'GAS_US'):
    process_multiple_prices_single_instrument(code, csv_roll_data_path='$ROLLDIR')
"
```

(`ROLLDIR` as in step 4.) No prompt. It prints `Getting prices to adjust roll calendar` and the
resulting multiple-price table for each instrument, with columns `PRICE`, `CARRY`, `FORWARD` and
their contract ids. It may print `Can't add extra row as data missing`: that is the extra
bookkeeping row it adds after the last roll, skipped because the next contract has no prices
(`:170-174`). **It is not harmless:** the second such row is what makes the table run past the last
roll date (`:116-119`, `:153-174`), so if the message appears the table may stop at the last roll.
Check that each table reaches the last business day; if it does not, stop and report it.

**Pass:** each table ends at about today's date with plausible prices and with `PRICE_CONTRACT`
equal to the contract the calendar says is current. **Fail:** a traceback: report it with the
step 4 calendar. It writes to the database with `ignore_duplication=True`, so a rerun replaces.

## Step 6: adjusted prices (owner, no IB)

Stitches the multiple prices into the back-adjusted series. Again the module's `__main__` asks
`Will overwrite existing prices are you sure?!` and **also writes the adjusted prices as CSV into
pysystemtrade's own `data/futures/adjusted_prices_csv`** (`ADD_TO_CSV=True`,
`sysinit/futures/adjustedprices_from_db_multiple_to_db.py:63-68`): that would modify tracked files in
the checkout and make the pin check refuse it. Call the function, with the CSV copy off:

```bash
.venv/bin/python -c "
from sysinit.futures.adjustedprices_from_db_multiple_to_db import (
    process_adjusted_prices_single_instrument,
)
for code in ('SP500_micro', 'US10', 'GAS_US'):
    process_adjusted_prices_single_instrument(code, ADD_TO_DB=True, ADD_TO_CSV=False)
"
```

No prompt. It prints each adjusted series. **Pass:** the last adjusted price equals the last
multiple-prices `PRICE` (the adjustment is applied to older prices; the newest is unchanged).
Confirm that the checkout is still clean:

```bash
git status --short                 # in ../pysystemtrade: no modified tracked *.csv, *.py, *.yaml
```

## Step 7: sample the contracts (owner, IB)

Now that multiple prices exist, tell pysystemtrade which contracts to keep sampling. This writes the
contract table in MongoDB, asks IB for each contract's exact expiry date, and marks contracts that
are expired or out of the chain as no longer sampling
(`sysproduction/update_sampled_contracts.py:112-137`, `:222-265`). The daily price update only
fetches prices for contracts marked as sampling
(`sysproduction/update_historical_prices.py:300-321`).

```bash
.venv/bin/python -m sysproduction.update_sampled_contracts
```

```
Instrument code?(Return for ALL)
```

Press Return (or type `ALL`) to do the three instruments. (Typing one code does that instrument
and then asks `Instrument code?(Return to EXIT)` until you press Return.) There is no space before
the parenthesis in the prompt, and only a code with multiple prices is accepted, which is why this
step is after step 5.

**Pass:** lines `Contract SP500_micro/… now added to database and sampling` and `All key contracts
for SP500_micro are still active`. **Fail:** `A key contract for … has expired - *** YOU NEED TO
ROLL ***` (critical): the seeded history ends in a contract that has expired. Stop and report;
rolling is a separate procedure. `Can't find expiry for …` lines for old contracts are normal
(they are then marked as not sampling).

## Step 8: spot FX from IB (owner, IB)

```bash
.venv/bin/python -m sysproduction.update_fx_prices
```

No prompt. It downloads every pair in `sysbrokers/IB/config/ib_config_spot_FX.csv` (twelve:
AUDUSD, CADUSD, CHFUSD, EURUSD, GBPUSD, HKDUSD, JPYUSD, KRWUSD, CNHUSD, SGDUSD, MXPUSD, SEKUSD),
about a year of daily prices each, into `spotfx_prices` in the store
(`sysproduction/update_fx_prices.py:41-66`). The three paper instruments are all USD, so none is
needed for them; EUR and the others are loaded for later use (spec §6.3).

**Pass:** it ends without a traceback. **Fail:** `Spike found in prices for … : need to manually
check by running interactive_manual_check_fx_prices` (warning, and an email attempt): a price
move above the spike limit (`max_price_spike: 8.0`, `sysdata/config/defaults.yaml:60`). Run
`.venv/bin/python -m sysproduction.interactive_manual_check_fx_prices` and accept or reject the
rows it shows; it asks per row. For a first load there is nothing to compare against, so a spike
here is unexpected: report it.

## Step 9: exit check (agent or owner, no IB)

### 9.1 `afts3 pst check`

```bash
cd ../afts3
uv run afts3 pst check
```

Same five lines as step 0. Run it after step 6: it proves the checkout is still on the pin and
clean.

### 9.2 No gap over five business days in the last year

Reads the three instruments through AFTS3's `PstParquetRepository` and refuses a gap longer than
five business days in the last year (spec §6.3), counting from the last price to today as well.
Run it in the AFTS3 checkout. Save it as `check_store_gaps.py` in a scratch folder outside both
repositories (or paste it into `uv run python -`):

<!-- exit-check-script -->
```python
"""Exit check: the three paper instruments have no gap over five business days."""

import sys

import numpy as np
import pandas as pd

from afts3.integrations.pysystemtrade.repository import PstParquetRepository

CODES = ["SP500_micro", "US10", "GAS_US"]
MAX_GAP_BUSINESS_DAYS = 5

store = sys.argv[1]
as_of = (
    pd.Timestamp(sys.argv[2]) if len(sys.argv) > 2 else pd.Timestamp.today().normalize()
)
start = as_of - pd.DateOffset(years=1)
repo = PstParquetRepository(store)
problems = []
for code in CODES:
    try:
        prices = repo.daily_prices(code)["adjusted"].dropna().loc[:as_of]
    except Exception as exc:  # a missing instrument, an empty or unreadable file
        problems.append(f"{code}: cannot read prices ({type(exc).__name__}: {exc})")
        continue
    if prices.empty or prices.index[-1] < start:
        problems.append(f"{code}: no price between {start.date()} and {as_of.date()}")
        continue
    dates = list(prices.index) + [as_of]  # the last price to today counts as a gap
    gaps = [
        (a, b, int(np.busday_count(a.date(), b.date())))
        for a, b in zip(dates[:-1], dates[1:])
        if b >= start
    ]
    for a, b, days in gaps:
        if days > MAX_GAP_BUSINESS_DAYS:
            problems.append(f"{code}: {days} business days from {a.date()} to {b.date()}")
    first = prices.loc[start:].index[0].date()
    print(f"{code}: {len(prices.loc[start:])} prices, first {first}, last {prices.index[-1].date()}")
if problems:
    print("FAIL")
    print("\n".join(problems))
    sys.exit(1)
print(f"PASS: no gap over {MAX_GAP_BUSINESS_DAYS} business days since {start.date()}")
```

```bash
uv run python /path/to/check_store_gaps.py "$PARQUET_STORE"
echo "exit status: $?"
```

Expected: one line per instrument (price count, first and last date; `first` is later than a year
ago when the history is shorter than a year, which is normal here) and
`PASS: no gap over 5 business days since …`, exit status 0. `FAIL` lists each gap or unreadable
instrument and exits 1. A gap at the end (the last price to today) means the store is stale: run
the price update. A gap in the middle means a missing stretch of contract prices: report it; do
not start the daily cycle on a store with a hole in it. The optional second argument is an
as-of date (`2026-12-04`), for checking a store at a past date.

### 9.3 A dry run of the targets command

The hook runs `afts3 pst positions` on this store. Run it by hand once, with a scratch output file
outside both repositories, to see the targets before any hook exists. It reads the store and writes
one file; it connects to nothing and creates no order:

```bash
cd ../afts3
uv run afts3 pst positions examples/configs/pst_paper_trend_carry.yaml \
  --store "$PARQUET_STORE" --capital 100000 --out "$HOME/pst-scratch/targets_dry_run.json"
```

(`mkdir -p "$HOME/pst-scratch"` first.) Expected: `wrote …/targets_dry_run.json`, exit 0. The file
has the three instruments with `price_date`, `price`, `optimal`, `lower`, `upper`. `--capital` here
is a stand-in; the hook passes pysystemtrade's strategy capital.

Failures, each with no file written and exit 2 (`error: …`):

- A message naming an instrument and dates that differ: the three instruments' last prices are on
  different days. Run the price update (daily cycle step 3) and try again.
- `Instruments' last finite adjusted price dates differ …` or `Optimal position … is not finite`:
  one instrument's last business day has only NaN prices (a day where IB sent no price), or a NaN
  current price. The command refuses rather than guess; no file is written and, in the hook,
  nothing is written to pysystemtrade. Re-run the price updates and check the stamps with
  `interactive_diagnostics` → "View prices". **If every instrument has only NaN prices on the last
  business day, the AFTS3 command does not refuse:** it silently uses the previous business day.
  In the daily cycle, the hook's freshness check (daily-cycle step 7) refuses such a store after
  17:00 New York, and the daily-cycle freshness script (after step 4) is the earlier check: run it
  before trusting any targets.
- `pysystemtrade checkout …` about the pin: step 0.

The forecasts are weak for months: with one to two years of history, EWMAC with a 64-day fast span
and carry with a 120-day span need most of a year before they mean much, and AFTS3's volatility uses
the history there is (spec §6.3, §13 C1). That is accepted for Stage C, whose aim is the plumbing.

## When the bootstrap is done

The store has adjusted, multiple, contract and FX prices; MongoDB has the contract table and spread
costs. Next: the first supervised daily cycle in [pst-daily-cycle.md](pst-daily-cycle.md), starting
with the paper-account guard and its one-time rule confirmation.

Do **not** repeat steps 4 to 6 after the daily updates have started: they rebuild multiple and
adjusted prices from the contract prices and overwrite what the daily update extended.
