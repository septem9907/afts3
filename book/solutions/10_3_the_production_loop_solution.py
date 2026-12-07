# ---
# jupyter:
#   jupytext:
#     text_representation:
#       extension: .py
#       format_name: percent
#       format_version: '1.3'
#       jupytext_version: 1.19.6
#   kernelspec:
#     display_name: Python 3
#     language: python
#     name: python3
# ---

# %%
import sys

sys.path.insert(0, "..")

# %%
import _checks
import _helpers

_helpers.setup_plotting()

# %% [markdown]
# # 10.3 The production loop: solutions
#
# Worked answers to the exercises in `10_3_the_production_loop`. Try them yourself first!

# %%
import contextlib
import copy
import hashlib
import json
import math
import os
import tempfile
from pathlib import Path
from unittest import mock

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from IPython.display import display

import afts3
from afts3 import cli
from afts3.backtest.engine import (
    build_universe,
    compute_forecasts,
    compute_positions,
    prepare_inputs,
)
from afts3.backtest.targets import InstrumentTarget, TargetPositions, latest_targets
from afts3.config.models import load_config
from afts3.data.parquet import ParquetRepository
from afts3.integrations.pysystemtrade import PINNED_COMMIT, runner
from afts3.integrations.pysystemtrade.repository import PstParquetRepository
from afts3.integrations.pysystemtrade.runner import PstError
from afts3.integrations.pysystemtrade.store import write_store
from afts3.integrations.pysystemtrade.targets_file import (
    TARGETS_SCHEMA,
    afts3_commit,
    read_targets,
    validate_targets,
    write_targets,
)
from afts3.trading.buffering import buffer_band

REPO_ROOT = Path(afts3.__file__).resolve().parents[2]
CONFIG_PATH = "examples/configs/pst_paper_trend_carry.yaml"  # relative to the AFTS3 checkout, as in production
config = load_config(REPO_ROOT / CONFIG_PATH)
CODES = list(config.instruments)
local = ParquetRepository()

WORK = tempfile.TemporaryDirectory(prefix="afts3_book_10_3_")  # everything below lives here and is deleted at exit
ROOT = Path(WORK.name)

print("strategy:", config.name)
print("instruments:", CODES)
print("config capital (a placeholder in production):", config.capital)
print("risk target:", config.risk_target, "| IDM:", config.idm, "| buffer fraction:", config.position_management.buffer_fraction)

# %%
last_dates = {code: local.daily_prices(code)["adjusted"].dropna().index[-1] for code in CODES}
display(pd.Series({c: d.date() for c, d in last_dates.items()}, name="last adjusted price in AFTS3's data"))
COMMON_END = min(last_dates.values())
print("common last date, used to cut the fixture:", COMMON_END.date(), COMMON_END.day_name())

full_store = ROOT / "store_full"
write_store(local, CODES, full_store, currencies=["EUR"])
try:
    latest_targets(config, PstParquetRepository(full_store, local=local))
except ValueError as exc:
    print("latest_targets on the uncut store refuses:")
    print("  ", exc)

# %%
class CutRepository:
    """AFTS3's local data cut at ``end``, so all instruments end on the same day."""

    def __init__(self, source, end):
        self._source, self._end = source, end

    def daily_prices(self, code):
        return self._source.daily_prices(code).loc[: self._end]

    def carry(self, code):
        return self._source.carry(code).loc[: self._end]

    def fx_rate(self, currency):
        return self._source.fx_rate(currency).loc[: self._end]

    def __getattr__(self, name):
        return getattr(self._source, name)


STORE = ROOT / "store"
written = write_store(CutRepository(local, COMMON_END), CODES, STORE, currencies=["EUR"])
repo = PstParquetRepository(STORE, local=local)
print("files written:")
for path in written:
    print("  ", path.relative_to(ROOT))

# %%
def commit_or_note() -> str:
    """The commit name the command writes: the checkout's HEAD, or a note outside a git checkout."""
    try:
        return afts3_commit()
    except PstError:
        return "not a git checkout"


def run_positions_command(store: Path, capital: float, out: Path) -> int:
    """`afts3 pst positions` through afts3.cli.main, with the pin check (which needs the sibling) stubbed."""
    argv = ["pst", "positions", CONFIG_PATH, "--store", str(store), "--capital", str(capital), "--out", str(out)]
    patches = [mock.patch.object(runner, "check_pin", lambda root: PINNED_COMMIT)]
    if commit_or_note() == "not a git checkout":  # an installed copy: the command cannot name a commit
        patches.append(mock.patch("afts3.integrations.pysystemtrade.targets_file.afts3_commit", lambda: "not a git checkout"))
    with contextlib.ExitStack() as stack:
        stack.enter_context(contextlib.chdir(REPO_ROOT))
        for patch in patches:
            stack.enter_context(patch)
        return cli.main(argv)


TARGETS_FILE = ROOT / "targets.json"
status = run_positions_command(STORE, 1_000_000, TARGETS_FILE)
print("exit status:", status)
print(TARGETS_FILE.read_text())
doc = read_targets(TARGETS_FILE)

# %%
inputs = prepare_inputs(config, repo)
fraction = config.position_management.buffer_fraction
rows = {}
for code in CODES:
    entry = doc["instruments"][code]
    average = float(inputs[code].average_position.loc[pd.Timestamp(entry["price_date"])])
    half = abs(average) * fraction
    rows[code] = {
        "optimal": entry["optimal"],
        "average position": average,
        "half-width": half,
        "lower, unrounded": entry["optimal"] - half,
        "upper, unrounded": entry["optimal"] + half,
        "lower (file)": entry["lower"],
        "upper (file)": entry["upper"],
    }
band_table = pd.DataFrame(rows).T
display(band_table)
by_hand_lower = (band_table["lower, unrounded"]).round()
by_hand_upper = (band_table["upper, unrounded"]).round()
print("rounded edges equal the file's:", bool((by_hand_lower == band_table["lower (file)"]).all() and (by_hand_upper == band_table["upper (file)"]).all()))
smallest = band_table["average position"].abs().idxmin()
print("smallest average position:", smallest, "| half-width:", round(band_table.loc[smallest, "half-width"], 3), "| band:", band_table.loc[smallest, "lower (file)"], "to", band_table.loc[smallest, "upper (file)"])
print("round(optimal) inside the band for every instrument:", bool(((band_table["optimal"].round() >= band_table["lower (file)"]) & (band_table["optimal"].round() <= band_table["upper (file)"])).all()))

# %% [markdown]
# **What is measured.** The rounded edges computed from the three ingredients equal the file's, so the file's band is the formula of the maths section and nothing else. The unrounded edges are the optimal position plus and minus the half-width; each integer edge lies within half a contract of its unrounded edge, so after rounding a band can be narrower or wider than twice the half-width. The optimal position itself usually sits inside the band, but need not: it is the *rounded* optimal position that is always between the integer edges.
#
# Now the instrument with the smallest average position (the printed line). Its half-width is a fraction of a contract, and its band is as narrow as the table shows. That is the minimum-capital point of 01.5, in the file.
#
# ### Exercise 1: the band at another capital
#
# The file above was sized on the config's placeholder capital. The paper account holds a different amount, and the hook passes **that** amount. Using the table above, the sizing formula of the maths section and the buffer fraction, work out by hand the band for two cases, each at its own capital:
#
# 1. `US10` at a capital of `1_800_000`: set `us10_band` to `[lower, upper]`.
# 2. `GAS_US` at a capital of `4_000_000`: set `gas_band` to `[lower, upper]`.
#
# The edges are the integers the file would hold. Do not call `latest_targets` to get them: do it from the printed numbers. The check below does call it.

# %%
def band_at(code, capital):
    """Scale the printed optimal position and half-width to the new capital, then round the edges."""
    k = capital / doc["capital"]
    optimal, half = band_table.loc[code, "optimal"] * k, band_table.loc[code, "half-width"] * k
    return [float(np.round(optimal - half)), float(np.round(optimal + half))]


us10_band = band_at("US10", 1_800_000)
gas_band = band_at("GAS_US", 4_000_000)
print(us10_band, gas_band)

# %%
# hidden reference by another route: the library, at those capitals
_check_cases = {"US10": 1_800_000, "GAS_US": 4_000_000}
_reference = {}
for _code, _capital in _check_cases.items():
    _t = latest_targets(config.with_updates(capital=_capital), repo).targets[_code]
    _reference[_code] = [_t.lower, _t.upper]
_checks.check_close(us10_band, _reference["US10"], "us10_band")
_checks.check_close(gas_band, _reference["GAS_US"], "gas_band")

# %%
def latest_adjusted(store: Path, code: str) -> tuple:
    """(date, price) of the last finite adjusted price in a store, a weekend stamp counted for the Friday."""
    prices = pd.read_parquet(store / "futures_adjusted_prices" / f"{code}.parquet")["price"].astype(float)
    prices = prices[np.isfinite(prices.to_numpy())]
    last = prices.index[-1]
    return last - pd.Timedelta(days=max(last.weekday() - 4, 0)), float(prices.iloc[-1])


def hook_problems(doc: dict, strategy_instruments: list, latest: dict, capital: float, config_sha256: str) -> list:
    """Problems the hook would refuse the file for (an illustration of the checks of step 5)."""
    problems = []
    in_file = set(doc["instruments"])
    missing = sorted(set(strategy_instruments) - in_file)
    extra = sorted(in_file - set(strategy_instruments))
    if missing:
        problems.append(f"instruments missing from the file: {', '.join(missing)}")
    if extra:
        problems.append(f"instruments not in the strategy config: {', '.join(extra)}")
    for code in sorted(set(strategy_instruments) & in_file):
        entry = doc["instruments"][code]
        store_date, store_price = latest[code][0].date().isoformat(), latest[code][1]
        if entry["price_date"] != store_date:
            problems.append(f"{code}: price_date {entry['price_date']} is not the latest adjusted-price date {store_date}")
        if not math.isclose(entry["price"], store_price, rel_tol=1e-9, abs_tol=0.0):
            problems.append(f"{code}: price {entry['price']} is not the adjusted price {store_price} on that day")
    if doc["capital"] != float(capital):
        problems.append("the file's capital is not the strategy capital")
    if doc["config_sha256"] != config_sha256:
        problems.append("config_sha256 is not the SHA-256 of the AFTS3 config")
    return problems


CONFIG_BYTES = (REPO_ROOT / CONFIG_PATH).read_bytes()
CONFIG_SHA256 = hashlib.sha256(CONFIG_BYTES).hexdigest()
store_latest = {code: latest_adjusted(STORE, code) for code in CODES}
refusals = lambda d, capital=1_000_000, sha=CONFIG_SHA256: hook_problems(d, CODES, store_latest, capital, sha)
print("a fresh file against the store it was made from:", refusals(doc) or "no problem")
dropped = copy.deepcopy(doc)
dropped["instruments"].pop(CODES[-1])
print("a file that lacks an instrument:", refusals(dropped))
print("the right file with a different capital passed:", refusals(doc, capital=900_000))
repriced = copy.deepcopy(doc)
repriced["instruments"][CODES[0]]["price"] += 0.25
print("the same date, a price one tick away:", refusals(repriced))
print("a file made from another config:", refusals(doc, sha=hashlib.sha256(CONFIG_BYTES + b" ").hexdigest()))

# %% [markdown]
# **What is measured.** The command exits with status two and **writes no file**, and the message (printed on the error stream above) names the instruments and their last dates. That is the first of two nets: AFTS3 itself refuses a store whose instruments do not end together. The second net is the hook's comparison with pysystemtrade's latest dates and prices, which also catches a store that was updated *after* the file. Both refuse; neither tries to guess.
#
# ### Exercise 2: why a stale file is refused
#
# Now a case where the store and the file disagree in different ways. `STORE_MIXED` is a pysystemtrade store in which the three instruments were updated to **different** days (a price process that did not run for some of them). A copy of the targets file, made on another occasion, is checked against it. Its prices and its config hash are set to be right, so only the dates can be at fault. Look at the **store**, not at the file, to find the latest adjusted-price date of each instrument, and apply the rule of the hook.
#
# 1. Set `refused` to the sorted list of the instrument codes the hook would refuse.
# 2. Set `days_off` to a list with, for each refused instrument in that order, the number of **weekdays** (Monday to Friday) from the earlier of the two dates up to, but not including, the later: the file's `price_date` and the store's latest date.

# %%
STORE_MIXED = ROOT / "store_mixed"
# each instrument's last day in the store, and the date in the file, are drawn (business days before the common last date), not typed: find them by running code
_rng = np.random.default_rng(16)
_store_lag, _file_lag = _rng.integers(0, 7, size=3), _rng.integers(0, 7, size=3)
for code, lag in zip(CODES, _store_lag):
    write_store(CutRepository(local, COMMON_END - pd.offsets.BDay(int(lag))), [code], STORE_MIXED, currencies=[])
stale_doc = copy.deepcopy(doc)
for code, lag in zip(CODES, _file_lag):
    stale_doc["instruments"][code]["price_date"] = (COMMON_END - pd.offsets.BDay(int(lag))).date().isoformat()
    stale_doc["instruments"][code]["price"] = latest_adjusted(STORE_MIXED, code)[1]
print("price_date in the file:", {code: entry["price_date"] for code, entry in stale_doc["instruments"].items()})

# %%
mixed_latest = {code: latest_adjusted(STORE_MIXED, code) for code in CODES}
refused = sorted(c for c in CODES if stale_doc["instruments"][c]["price_date"] != mixed_latest[c][0].date().isoformat())
days_off = []
for c in refused:
    dates = sorted([np.datetime64(stale_doc["instruments"][c]["price_date"]), np.datetime64(mixed_latest[c][0].date())])
    days_off.append(int(np.busday_count(*dates)))
print(refused, days_off)

# %%
# hidden reference by another route: the repository's own last priced day on the mixed store, and numpy's weekday count
_mixed_repo = PstParquetRepository(STORE_MIXED, local=local)
_latest = {c: _mixed_repo.daily_prices(c)["adjusted"].dropna().index[-1] for c in CODES}
_refused = sorted(c for c in CODES if stale_doc["instruments"][c]["price_date"] != _latest[c].date().isoformat())
_off = []
for _c in _refused:
    _a, _b = sorted([np.datetime64(stale_doc["instruments"][_c]["price_date"]), np.datetime64(_latest[_c].date())])
    _off.append(int(np.busday_count(_a, _b)))
_checks.check_true(
    None if refused is None else list(refused) == _refused,
    "refused",
    "compare each instrument's date with the mixed store's own latest date, one by one",
)
_checks.check_close(days_off, _off, "days_off")

# %%
good = TargetPositions(capital=doc["capital"], targets={c: InstrumentTarget(pd.Timestamp(e["price_date"]), e["price"], e["optimal"], e["lower"], e["upper"]) for c, e in doc["instruments"].items()})
bad = TargetPositions(capital=good.capital, targets={**good.targets, CODES[1]: InstrumentTarget(pd.Timestamp(doc["instruments"][CODES[1]]["price_date"]), 1.0, -12.0, -11.0, -13.0)})
atomic = ROOT / "atomic"
common = dict(strategy_config=CONFIG_PATH, config_sha256=CONFIG_SHA256, afts3_commit="example", pysystemtrade_commit=PINNED_COMMIT, created_utc=pd.Timestamp("2022-09-09 21:00", tz="UTC").to_pydatetime())
write_targets(atomic / "good.json", good, **common)
try:
    write_targets(atomic / "bad.json", bad, **common)
except ValueError as exc:
    print("write_targets refuses:", exc)
print("files in the folder:", sorted(p.name for p in atomic.iterdir()))
print("the file written carries the schema name:", read_targets(atomic / "good.json")["schema"] == TARGETS_SCHEMA)

# %%
def received_text() -> str:
    """The targets file as someone sent it back after editing it by hand."""
    edited = copy.deepcopy(doc)
    edited["schema"] = "afts3.targets/2"
    edited["instruments"]["US10"]["lower"], edited["instruments"]["US10"]["upper"] = (
        edited["instruments"]["US10"]["upper"],
        edited["instruments"]["US10"]["lower"],
    )
    edited["instruments"]["GAS_US"]["price"] = str(edited["instruments"]["GAS_US"]["price"])
    edited["instruments"]["SP500_micro"]["optimal"] = -edited["instruments"]["SP500_micro"]["optimal"]
    return json.dumps(edited, indent=2)


RECEIVED = ROOT / "received.json"
RECEIVED.write_text(received_text())
received = read_targets(RECEIVED)
try:
    validate_targets(received)
    print("passes")
except ValueError as exc:
    print("first complaint:", exc)

# %% [markdown]
# **Your task.** Work on a copy (`copy.deepcopy(received)`), repair what the validator names, one complaint at a time, and run it again each time.
#
# 1. Set `n_complaints` to the number of complaints you had to repair before `validate_targets` returned without raising.
# 2. The repaired file passes. One field still does not belong in it. For that instrument, set `optimal_gap` to the number of contracts by which the optimal position, **rounded to whole contracts**, lies outside the band: the rounded optimal position minus the upper edge if it is above the band, the lower edge minus the rounded optimal position if it is below. (Compare the band with the optimal position the way the table of section 4 did.)

# %%
repaired = copy.deepcopy(received)
FIXES = [
    lambda d: d.update(schema=TARGETS_SCHEMA),
    lambda d: d["instruments"]["US10"].update(lower=d["instruments"]["US10"]["upper"], upper=d["instruments"]["US10"]["lower"]),
    lambda d: d["instruments"]["GAS_US"].update(price=float(d["instruments"]["GAS_US"]["price"])),
]
n_complaints = 0
while True:
    try:
        validate_targets(repaired)
        break
    except ValueError as exc:
        print("complaint:", exc)
        FIXES[n_complaints](repaired)
        n_complaints += 1
side = {c: (round(e["optimal"]), e["lower"], e["upper"]) for c, e in repaired["instruments"].items()}
print(side)
rounded, lower, upper = side["SP500_micro"]
optimal_gap = rounded - upper if rounded > upper else lower - rounded

# %%
# hidden reference by another route: replay the planted edits against the real file
_original = read_targets(TARGETS_FILE)
_rounds = int(received["schema"] != _original["schema"])
_rounds += int(received["instruments"]["US10"]["lower"] > received["instruments"]["US10"]["upper"])
_rounds += int(not isinstance(received["instruments"]["GAS_US"]["price"], (int, float)))
_entry = received["instruments"]["SP500_micro"]
_rounded = round(_entry["optimal"])
_gap = _rounded - _entry["upper"] if _rounded > _entry["upper"] else _entry["lower"] - _rounded
_checks.check_close(n_complaints, _rounds, "n_complaints")
_checks.check_close(optimal_gap, _gap, "optimal_gap")

# %%
print("recomputed equals the file's:", hashlib.sha256(CONFIG_BYTES).hexdigest() == doc["config_sha256"])
changed = CONFIG_BYTES.replace(b"idm: 1.48", b"idm: 1.49")
print("the edited copy differs from the config in bytes:", changed != CONFIG_BYTES)
print("a one-character change in the config gives the same hash:", hashlib.sha256(changed).hexdigest() == doc["config_sha256"])
print("the two hashes share this many leading hex digits:", len(os.path.commonprefix([hashlib.sha256(changed).hexdigest(), doc["config_sha256"]])))
print("hook-side comparison, file made from the edited config:", refusals(doc, sha=hashlib.sha256(changed).hexdigest()))
