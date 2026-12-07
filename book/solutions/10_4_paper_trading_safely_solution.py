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
# # 10.4 Paper trading safely: solutions
#
# Worked answers to the exercises in `10_4_paper_trading_safely`. Try them yourself first! The code cells before each exercise are the notebook's own, repeated so that the solutions run on their own.
# %%
import contextlib
import hashlib
import io
import json
import math
import tempfile
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from IPython.display import display

import afts3
from afts3.backtest.targets import latest_targets
from afts3.cli import main as afts3_main
from afts3.config.models import load_config
from afts3.constants import BUSINESS_DAYS_IN_YEAR
from afts3.data.parquet import ParquetRepository
from afts3.forecasts.rules.trend import ewmac
from afts3.forecasts.scaling import EWMAC_SCALARS, cap
from afts3.integrations.pysystemtrade import PINNED_COMMIT
from afts3.integrations.pysystemtrade.formats import STRATEGY_POSITIONS
from afts3.integrations.pysystemtrade.reconcile import reconcile, store_strategies, strategy_positions
from afts3.integrations.pysystemtrade.repository import PstParquetRepository
from afts3.integrations.pysystemtrade.store import write_store
from afts3.integrations.pysystemtrade.targets_file import read_targets, write_targets
from afts3.risk.volatility import blended_vol

REPO_ROOT = Path(afts3.__file__).resolve().parents[2]
CONFIG_PATH = REPO_ROOT / "examples" / "configs" / "pst_paper_trend_carry.yaml"
CONFIG = load_config(CONFIG_PATH)
CODES = list(CONFIG.instruments)
TMP = tempfile.TemporaryDirectory()  # deleted in the last cell
WORK = Path(TMP.name)
repo = ParquetRepository()
NY = ZoneInfo("America/New_York")  # the zone we declare for the planted time stamps
UTC_ZONE = ZoneInfo("UTC")


def afts3_run(*args: object) -> tuple[int, str, str]:
    """Run `afts3 <args>` in this process; return (exit code, what it printed, what it printed as errors)."""
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = afts3_main([str(a) for a in args])
    return code, out.getvalue(), err.getvalue()


def tidy(text: str) -> str:
    """Hide the temporary folder's name in a printed message."""
    return text.strip().replace(str(WORK), "<tmp>")

# %%
def illustration_paper_guard(configured, managed, prefixes) -> str | None:
    """Why trading must not go ahead, or None. An illustration of the bridge's rule order, on made-up ids."""
    if not (isinstance(prefixes, tuple) and all(isinstance(p, str) and p for p in prefixes)):
        return "the rule is malformed: it must be a tuple of non-empty strings"
    if not configured:
        return "no account is configured"
    if len(managed) == 0:
        return "the session reports no accounts"
    if configured not in managed:
        return "the configured account is not among the session's accounts"
    if len(prefixes) == 0:
        return "the rule is unconfirmed: every account is refused"
    not_paper = [a for a in managed if not any(a.startswith(p) for p in prefixes)]
    if not_paper:
        return f"{len(not_paper)} account(s) of the session are not paper by the rule"
    return None


cases = {
    "paper session, rule confirmed": ("sim-1001", ["sim-1001"], ("sim-",)),
    "the same session, rule still empty": ("sim-1001", ["sim-1001"], ()),
    "a live account in the session": ("live-9001", ["live-9001"], ("sim-",)),
    "paper account configured, live one also managed": ("sim-1001", ["sim-1001", "live-9001"], ("sim-",)),
    "rule written as a string, not a tuple": ("sim-1001", ["sim-1001"], "sim-"),
}
guard_table = pd.DataFrame(
    {name: {"refused because": illustration_paper_guard(*args) or "(passes)"} for name, args in cases.items()}
).T
display(guard_table)

# %%
def careless(account: str, rule) -> bool:
    """A deliberately careless rule check: does the id start with any element of `rule`?"""
    return any(account.startswith(p) for p in rule)


for account in ("sunny-1", "live-9001", "imitation-7"):
    print(f"{account:12s} rule as the string 'sim-': {careless(account, 'sim-')!s:5s}  rule as the tuple ('sim-',): {careless(account, ('sim-',))}")

# %% [markdown]
# ### Exercise 1: what the first idea misses
#
# A newcomer's first version of the guard is the check below: "the configured account starts with a paper prefix". Eight planted Gateway sessions follow, with the made-up rule `("sim-",)`.
#
# 1. Set `fooled` to the sorted list of session numbers that this first version **accepts and the guard of this section refuses**.
# 2. Set `n_accepted` to how many of the eight sessions the guard accepts.

# %%
def first_idea(configured, managed, prefixes) -> bool:
    """The newcomer's guard: does the configured account start with a paper prefix?"""
    return bool(configured) and any(configured.startswith(p) for p in prefixes)


RULE = ("sim-",)
SESSIONS = [
    ("sim-1001", ["sim-1001"]),
    ("sim-1002", ["sim-1002", "live-9001"]),
    ("live-9002", ["live-9002"]),
    ("sim-1003", []),
    ("sim-1004", ["sim-2000"]),
    (None, ["sim-1005"]),
    ("sim-1006", ["sim-1006", "sim-1007"]),
    ("SIM-1008", ["SIM-1008"]),
]
display(
    pd.DataFrame(
        {"configured": [s[0] for s in SESSIONS], "managed by the session": [", ".join(s[1]) or "(none)" for s in SESSIONS]}
    ).rename_axis("session")
)

# %%
fooled = [i for i, (c, m) in enumerate(SESSIONS) if first_idea(c, m, RULE) and illustration_paper_guard(c, m, RULE) is not None]
n_accepted = sum(illustration_paper_guard(c, m, RULE) is None for c, m in SESSIONS)
print("fooled:", fooled, "| accepted by the guard:", n_accepted)

# %%
# hidden reference by another route: the conditions written out as set logic, not the function above
_accepts = []
for _configured, _managed in SESSIONS:
    _ok = bool(_configured) and _configured in _managed and len(_managed) > 0 and all(a.startswith("sim-") for a in _managed)
    _accepts.append(_ok)
_first = [first_idea(c, m, RULE) for c, m in SESSIONS]
_fooled = [i for i in range(len(SESSIONS)) if _first[i] and not _accepts[i]]
_checks.check_true(
    None if fooled is None else sorted(fooled) == _fooled,
    "fooled",
    "apply every test of the guard to each session, then compare with the one test of the first idea",
)
_checks.check_close(n_accepted, sum(_accepts), "n_accepted")

# %% [markdown]
# **Answer.** The first idea looks only at the configured account. It accepts a session that also manages a live account, a session with no accounts and a session whose configured account is not one the session manages; the guard refuses all three. The other sessions are refused by both versions or accepted by both; the printout shows the numbers.

# %%
last_dates = {c: repo.daily_prices(c).index[-1].date() for c in CODES}
print("last daily price date in AFTS3's files:", last_dates)
print("the common last date used below:", min(last_dates.values()))


class UpTo:
    """AFTS3's repository with every table cut at `end` (and optionally started at `start`), for `write_store`."""

    def __init__(self, base, end, start=None):
        self.base, self.end, self.start = base, pd.Timestamp(end), None if start is None else pd.Timestamp(start)

    def _cut(self, table):
        table = table.loc[: self.end]
        return table if self.start is None else table.loc[self.start :]

    def daily_prices(self, code):
        return self._cut(self.base.daily_prices(code))

    def carry(self, code):
        return self._cut(self.base.carry(code))

    def fx_rate(self, currency):
        return self._cut(self.base.fx_rate(currency))

    def catalogue(self):
        return self.base.catalogue()


def store_up_to(end, name, start=None) -> Path:
    """Write the paper instruments' store (data up to `end`) under WORK/name and return its folder."""
    folder = WORK / name
    write_store(UpTo(repo, end, start), CODES, folder)
    return folder


DAYS = ["2022-09-07", "2022-09-08", "2022-09-09"]
CONFIG_SHA = hashlib.sha256(CONFIG_PATH.read_bytes()).hexdigest()
bands = {}
targets_dir = WORK / "targets"
for day in DAYS:
    found = latest_targets(CONFIG, PstParquetRepository(store_up_to(day, f"store_{day}")))
    created = datetime.fromisoformat(f"{day}T21:05:00+00:00")  # the evening in New York, after the US close
    write_targets(
        targets_dir / f"{created:%Y%m%d_%H%M%S}_afts3_targets.json",
        found,
        strategy_config="examples/configs/pst_paper_trend_carry.yaml",
        config_sha256=CONFIG_SHA,
        afts3_commit="example-not-a-commit",
        pysystemtrade_commit=PINNED_COMMIT,
        created_utc=created,
    )
    bands[day] = {c: (t.lower, t.upper, t.optimal) for c, t in found.targets.items()}
band_table = pd.DataFrame(
    {(day, edge): {c: bands[day][c][k] for c in CODES} for day in DAYS for k, edge in enumerate(("lower", "upper", "optimal"))}
)
display(band_table.round(2))
files = sorted(targets_dir.glob("*.json"))
print("targets files:", [p.name for p in files])
print("their instants (UTC) and the same instants on the New York clock:")
for p in files:
    stamp = read_targets(p)["created_utc"]
    instant = pd.Timestamp(stamp.replace("Z", "")).tz_localize("UTC")
    print("  ", stamp, "=", instant.tz_convert(NY).strftime("%Y-%m-%d %H:%M"), "in New York")

# %%
STRATEGY = "afts3_trend_carry"


def write_positions(store: Path, strategy: str, history: dict) -> Path:
    """Write pysystemtrade-shaped position files: `{strategy} {code}.parquet`, int64 `position`, unnamed naive index."""
    folder = store / STRATEGY_POSITIONS
    folder.mkdir(parents=True, exist_ok=True)
    for code, entries in history.items():
        frame = pd.DataFrame({"position": [p for _, p in entries]}, index=pd.DatetimeIndex([t for t, _ in entries]))
        frame["position"] = frame["position"].astype("int64")
        frame.index.name = None
        frame.to_parquet(folder / f"{strategy} {code}.parquet")
    return folder


def local(day: str, clock: str) -> pd.Timestamp:
    """A naive stamp in the machine's local time (here: New York), as pysystemtrade writes it."""
    return pd.Timestamp(f"{day} {clock}")


# Planted positions, set 1. Each entry is (stamp, position after the fill).
SET1 = {
    "SP500_micro": [(local("2022-09-07", "17:30"), -9), (local("2022-09-08", "17:30"), -9), (local("2022-09-09", "17:20"), -5)],
    "US10": [(local("2022-09-07", "17:30"), -10), (local("2022-09-08", "17:30"), -10)],
    "GAS_US": [(local("2022-09-08", "17:30"), -2), (local("2022-09-09", "17:25"), 0)],
}
store1 = WORK / "store_set1"
write_positions(store1, STRATEGY, SET1)
print("strategies in the store:", store_strategies(store1))
raw = strategy_positions(store1, STRATEGY, CODES)
for code, series in raw.items():
    print(f"{code}: {len(series)} recorded positions, dtype {series.dtype}, last stamp {series.index[-1]}")

# %%
docs = [read_targets(p) for p in files]
frame1 = reconcile(docs, raw, tz=NY)
frame1.insert(6, "gap", np.maximum(frame1["lower"] - frame1["position"], frame1["position"] - frame1["upper"]).clip(lower=0))
display(frame1)
print("statuses:", frame1["status"].value_counts().to_dict())

# the planted truth, written down before looking: a mismatch here would mean the plan is wrong, not the library
PLANTED1 = {
    ("2022-09-07", "SP500_micro"): "inside", ("2022-09-07", "US10"): "inside", ("2022-09-07", "GAS_US"): "inside",
    ("2022-09-08", "SP500_micro"): "inside", ("2022-09-08", "US10"): "inside", ("2022-09-08", "GAS_US"): "break",
    ("2022-09-09", "SP500_micro"): "break", ("2022-09-09", "US10"): "pending", ("2022-09-09", "GAS_US"): "inside",
}
UNRECORDED1 = {("2022-09-07", "GAS_US")}  # no GAS_US position is stamped before the second file
labelled = {(r.created_utc[:10], r.instrument): r.status for r in frame1.itertuples()}
assert labelled == PLANTED1, "the labels differ from the planted plan"
assert {(r.created_utc[:10], r.instrument) for r in frame1.itertuples() if not r.recorded} == UNRECORDED1
print("every row carries the status it was planted with; rows with no record:", sorted(UNRECORDED1))

# %%
fig, axes = plt.subplots(len(CODES), 1, figsize=(9, 7), sharex=True)
created_local = [pd.Timestamp(d["created_utc"].replace("Z", "")).tz_localize("UTC").tz_convert(NY).tz_localize(None) for d in docs]
edges = created_local + [created_local[-1] + pd.Timedelta(hours=18)]
for ax, code in zip(axes, CODES, strict=True):
    rows_of = frame1[frame1["instrument"] == code]
    for k, row in enumerate(rows_of.itertuples()):
        ax.fill_between([edges[k], edges[k + 1]], row.lower, row.upper, alpha=0.25, color="tab:blue")
        ax.plot([edges[k], edges[k + 1]], [row.optimal, row.optimal], color="tab:blue", lw=1, ls=":")
        ax.annotate(row.status, (edges[k], row.upper), textcoords="offset points", xytext=(4, 4), fontsize=8)
    ax.step([t for t, _ in SET1[code]], [p for _, p in SET1[code]], where="post", color="black", marker="o", label="recorded position")
    ax.set_ylabel(code)
axes[0].legend(loc="upper left")
axes[0].set_title("planted positions against the bands in force (shaded: lower to upper; dotted: optimal)")
plt.tight_layout()
plt.show()

# %%
report1 = WORK / "reconcile_set1.md"
code_, out_, err_ = afts3_run(
    "pst", "reconcile", "--store", store1, "--targets", targets_dir, "--strategy", STRATEGY, "--out", report1, "--timezone", "America/New_York"
)
print("exit code:", code_, "| printed:", tidy(out_), "| errors:", err_.strip() or "(none)")
print()
print(tidy(report1.read_text()))

# %% [markdown]
# ### Exercise 2: the rows the headline hides
#
# A second day-end report, **set 2**, uses the same three targets files and different planted positions; the clean-up of the day has already run, so every `pending` row is a problem (an order was not created or not filled). It is labelled the same way.
#
# 1. Set `n_outside` to the number of rows whose position (as `reconcile` reads it) is **outside its band**, whatever the row's status says.
# 2. Set `worst_row` to the pair `(created_utc, instrument)` of the row that is outside its band by the **most contracts** (the largest gap $g$).
# 3. Set `worst_gap` to that gap.

# %%
SET2 = {
    "SP500_micro": [(local("2022-09-07", "17:30"), -9), (local("2022-09-08", "17:30"), -14)],
    "GAS_US": [(local("2022-09-08", "17:30"), 1)],
}  # US10's orders never filled: pysystemtrade has no record of it at all
store2 = WORK / "store_set2"
write_positions(store2, STRATEGY, SET2)
raw2 = strategy_positions(store2, STRATEGY, CODES, missing_ok=True)
frame2 = reconcile(docs, raw2, tz=NY)
display(frame2)
headline2 = {s: int((frame2["status"] == s).sum()) for s in ("break", "pending", "inside")}
print("headline of the report:", headline2, "| no record:", int((~frame2["recorded"]).sum()))

# %%
gap2 = np.maximum(frame2["lower"] - frame2["position"], frame2["position"] - frame2["upper"]).clip(lower=0)
n_outside = int((gap2 > 0).sum())
worst = gap2.idxmax()
worst_row = (frame2.loc[worst, "created_utc"], frame2.loc[worst, "instrument"])
worst_gap = float(gap2.max())
print("rows outside their band:", n_outside, "| headline breaks:", int((frame2["status"] == "break").sum()), "| worst:", worst_row, worst_gap)

# %%
# hidden reference by another route: gaps from the band edges and positions, then the largest
_g = np.maximum(frame2["lower"] - frame2["position"], frame2["position"] - frame2["upper"]).clip(lower=0)
_outside = int((_g > 0).sum())
_idx = _g.idxmax()
_expected_row = (frame2.loc[_idx, "created_utc"], frame2.loc[_idx, "instrument"])
assert _outside == 5 and _expected_row == ("2022-09-09T21:05:00Z", "US10") and _g.max() == 11  # the planted plan
assert not frame2.loc[_idx, "recorded"] and int((~frame2["recorded"]).sum()) == 4  # the worst row has no record
_checks.check_close(n_outside, _outside, "n_outside")
_checks.check_true(
    None if worst_row is None else tuple(worst_row) == _expected_row,
    "worst_row",
    "a row can be outside its band without being labelled a break, and a row with no record has a position too; compute every gap before choosing",
)
_checks.check_close(worst_gap, float(_g.max()), "worst_gap")

# %% [markdown]
# **Answer.** Every row has a position: the recorded one, or 0 where pysystemtrade recorded none (`recorded` False), and every row is inside or outside by the gap $g$. The headline's breaks are only part of the rows outside their band (the printout counts them). The largest gap is on US10's row for the newest file: its orders never filled, so it has no record, its position is 0 and it reads `pending`. A count of breaks never shows that row, and neither does a reading that skips the rows with no record.

# %% [markdown]
# ### Exercise 3: the same stamps, another zone
#
# pysystemtrade's stamps carry no zone. In set 1 the stamps are New York clock times, which is what we declared. Suppose someone ran `reconcile` for set 1 and declared the stamps to be in **UTC** instead (`tz=ZoneInfo("UTC")`): the files' instants are then compared with the stamps as if both were on the UTC clock.
#
# 1. Set `n_flipped` to the number of rows of set 1 whose **status** changes between the two declarations.
# 2. Set `counts_utc` to a dict `{"break": ..., "pending": ..., "inside": ...}` with the number of rows of set 1 that carry each status under the UTC declaration.

# %%
by_utc = reconcile(docs, raw, tz=UTC_ZONE)
n_flipped = int((by_utc["status"].to_numpy() != frame1["status"].to_numpy()).sum())
counts_utc = {s: int((by_utc["status"] == s).sum()) for s in ("break", "pending", "inside")}
print("flipped:", n_flipped, "| counts under UTC:", counts_utc, "| counts under New York:", frame1["status"].value_counts().to_dict())
print(pd.DataFrame({"New York": frame1["status"], "UTC": by_utc["status"]}).assign(instrument=frame1["instrument"], created=frame1["created_utc"]))

# %%
# hidden reference by another route: re-label with the other zone and compare row by row
_utc = reconcile(docs, raw, tz=UTC_ZONE)
_flips = int((_utc["status"].to_numpy() != frame1["status"].to_numpy()).sum())
_checks.check_close(n_flipped, _flips, "n_flipped")
_checks.check_true(
    None if counts_utc is None else {k: int(v) for k, v in dict(counts_utc).items()} == {s: int((_utc["status"] == s).sum()) for s in ("break", "pending", "inside")},
    "counts_utc",
    "re-label the rows under the other declaration and count each status",
)

# %% [markdown]
# **Answer.** Under the UTC declaration the file instants are read on a different clock, so a fill of the file's own evening is no longer 'after' it, and several rows change status (the printout lists them) while the number of breaks happens to be the same. A count of breaks would have said nothing had changed.

# %%
mixed_end = store_up_to("2022-09-12", "store_mixed")  # GAS_US has no price after its last date
try:
    latest_targets(CONFIG, PstParquetRepository(mixed_end))
except ValueError as exc:
    print("latest_targets refuses:", exc)

# %%
def illustration_hook_problems(file, config_codes, pst_latest, held_by_pst, file_sha, config_sha) -> list:
    """Problems the hook's checks would report before any write. An illustration, not the bridge's code.

    `file` and `pst_latest` map a code to (date, adjusted price); `held_by_pst` lists the instruments for which
    pysystemtrade stores an optimal position of this strategy; the two sha values are SHA-256 digests of the config.
    """
    problems = []
    outside = sorted(set(held_by_pst) - set(config_codes))
    if outside:
        problems.append(f"pysystemtrade holds optimal positions for instruments not in the config: {', '.join(outside)}")
    missing = sorted(set(config_codes) - set(file))
    extra = sorted(set(file) - set(config_codes))
    if missing:
        problems.append(f"instruments missing from the file: {', '.join(missing)}")
    if extra:
        problems.append(f"instruments not in the strategy config: {', '.join(extra)}")
    for code in sorted(set(config_codes) & set(file)):
        (file_date, file_price), (pst_date, pst_price) = file[code], pst_latest[code]
        if file_date != pst_date:
            problems.append(f"{code}: price_date {file_date} is not pysystemtrade's latest {pst_date}")
        elif not math.isclose(file_price, pst_price, rel_tol=1e-9):
            problems.append(f"{code}: price {file_price} is not pysystemtrade's adjusted price {pst_price} on {file_date}")
    if file_sha != config_sha:
        problems.append("config_sha256 of the file is not the SHA-256 of the config file")
    return problems


prices_end = {c: float(repo.daily_prices(c)["adjusted"].loc["2022-09-09"]) for c in CODES}
prices_before = {c: float(repo.daily_prices(c)["adjusted"].loc["2022-09-08"]) for c in CODES}
pst_now = {c: ("2022-09-09", prices_end[c]) for c in CODES}
pst_yesterday = {c: ("2022-09-08", prices_before[c]) for c in CODES}
without_gas = [c for c in CODES if c != "GAS_US"]
sha = CONFIG_SHA
scenarios = {
    "everything agrees": (pst_now, CODES, pst_now, CODES, sha, sha),
    "file made before one instrument was updated": ({**pst_now, "US10": pst_yesterday["US10"]}, CODES, pst_now, CODES, sha, sha),
    "same date, but pysystemtrade's price was revised": (pst_now, CODES, {**pst_now, "US10": ("2022-09-09", prices_end["US10"] + 0.5)}, CODES, sha, sha),
    "file made from another version of the config": (pst_now, CODES, pst_now, CODES, "0" * 64, sha),
    "config dropped GAS_US, file still has it": (pst_now, without_gas, pst_now, CODES, sha, sha),
    "config dropped GAS_US, file made after, band still held": ({c: pst_now[c] for c in without_gas}, without_gas, pst_now, CODES, sha, sha),
    "config dropped GAS_US, band retired first": ({c: pst_now[c] for c in without_gas}, without_gas, pst_now, without_gas, sha, sha),
    "nothing updated anywhere": (pst_yesterday, CODES, pst_yesterday, CODES, sha, sha),
}
for name, args in scenarios.items():
    problems = illustration_hook_problems(*args)
    print(f"{name:55s} -> {problems if problems else 'these comparisons refuse nothing'}")

# %%
NEW_DAY = pd.Timestamp("2022-09-12")
print("the added business day:", NEW_DAY.date(), NEW_DAY.day_name())


def add_day(folder: Path, code: str, adjusted_nan: bool, price_nan: bool) -> None:
    """Append one business day (a copy of the last row) to a store's files for `code`, with NaN where asked."""
    path_a = folder / "futures_adjusted_prices" / f"{code}.parquet"
    path_m = folder / "futures_multiple_prices" / f"{code}.parquet"
    adjusted, multiple = pd.read_parquet(path_a), pd.read_parquet(path_m)
    row_a, row_m = adjusted.iloc[-1:].copy(), multiple.iloc[-1:].copy()
    row_a.index, row_m.index = [NEW_DAY], [NEW_DAY]
    row_a.index.name = row_m.index.name = adjusted.index.name
    if adjusted_nan:
        row_a["price"] = np.nan
    if price_nan:
        row_m["PRICE"] = np.nan
    pd.concat([adjusted, row_a]).to_parquet(path_a)
    pd.concat([multiple, row_m]).to_parquet(path_m)


def outcome(folder: Path) -> str:
    try:
        found = latest_targets(CONFIG, PstParquetRepository(folder))
    except ValueError as exc:
        return f"REFUSED: {exc}"
    return "targets written for the price date(s) " + ", ".join(sorted({f"{t.price_date.date()}" for t in found.targets.values()}))


version_a = store_up_to("2022-09-09", "store_nan_a")
version_b = store_up_to("2022-09-09", "store_nan_b")
version_c = store_up_to("2022-09-09", "store_nan_c")
for code in CODES:
    add_day(version_a, code, adjusted_nan=(code == "GAS_US"), price_nan=(code == "GAS_US"))
    add_day(version_b, code, adjusted_nan=False, price_nan=(code == "GAS_US"))
    add_day(version_c, code, adjusted_nan=True, price_nan=True)
for name, folder in (("A: one instrument NaN on the new day", version_a), ("B: one current price NaN", version_b), ("C: all three NaN on the new day", version_c)):
    print(f"{name}\n   {outcome(folder)}\n")

# %%
found_c = latest_targets(CONFIG, PstParquetRepository(version_c))
print("price_date in each instrument's target:", {c: str(t.price_date.date()) for c, t in found_c.targets.items()})
print("last row of the store, by instrument:", {c: str(PstParquetRepository(version_c).daily_prices(c).index[-1].date()) for c in CODES})

# %%
code_, out_, err_ = afts3_run("pst", "reconcile", "--store", store1, "--targets", targets_dir, "--strategy", "afts3_trend_carrry", "--out", WORK / "typo.md")
print("wrong strategy name -> exit code", code_, "|", tidy(err_), "| report written:", (WORK / "typo.md").exists())

# the first cycle: the first targets file, and a store in which pysystemtrade has recorded no fill yet
first_dir, first_store = WORK / "targets_first", WORK / "store_first"
first_dir.mkdir()
(first_dir / files[0].name).write_text(files[0].read_text())
(first_store / STRATEGY_POSITIONS).mkdir(parents=True)  # pysystemtrade creates the folder when it first reads it
code_, out_, err_ = afts3_run("pst", "reconcile", "--store", first_store, "--targets", first_dir, "--strategy", STRATEGY, "--out", WORK / "first.md", "--timezone", "America/New_York")
print("no fill recorded yet -> exit code", code_, "(a report is written); its count line and rows:")
print("\n".join(line for line in (WORK / "first.md").read_text().splitlines() if line.startswith(("Breaks", "| 2022"))))

# a folder in which one file comes from another strategy config
mixed_dir = WORK / "targets_mixed"
mixed_dir.mkdir()
for p in files:
    (mixed_dir / p.name).write_text(p.read_text())
odd = json.loads(files[0].read_text())
odd["strategy_config"] = "another_config.yaml"
odd["created_utc"] = "2022-09-06T21:05:00Z"
(mixed_dir / "20220906_210500_afts3_targets.json").write_text(json.dumps(odd, indent=2))
code_, out_, err_ = afts3_run("pst", "reconcile", "--store", store1, "--targets", mixed_dir, "--strategy", STRATEGY, "--out", WORK / "mixed.md")
print("mixed configs -> exit code", code_, "|", tidy(err_))

# an instrument the config dropped: the files name two instruments, the strategy still holds the third
two_dir = WORK / "targets_two"
two_dir.mkdir()
for p in files:
    doc = json.loads(p.read_text())
    doc["instruments"] = {c: v for c, v in doc["instruments"].items() if c != "GAS_US"}
    (two_dir / p.name).write_text(json.dumps(doc, indent=2))
store3 = WORK / "store_dropped"
write_positions(store3, STRATEGY, {**SET1, "GAS_US": [(local("2022-09-08", "17:30"), -2)]})
code_, out_, err_ = afts3_run("pst", "reconcile", "--store", store3, "--targets", two_dir, "--strategy", STRATEGY, "--out", WORK / "dropped.md", "--timezone", "America/New_York")
print("an instrument no file names -> exit code", code_, "(a report is written); its last lines:")
print("\n".join((WORK / "dropped.md").read_text().splitlines()[-3:]))

# %%
END = pd.Timestamp("2022-09-09")
LONG_RUN_DAYS = BUSINESS_DAYS_IN_YEAR * 10  # the ten-year window of the blend, in business days


def history_pieces(code: str, days: int | None) -> pd.DataFrame:
    """Vol parts and the 64/256 forecast for `code`, on its last `days` rows up to END (all rows if None)."""
    daily = repo.daily_prices(code).loc[:END]
    if days is not None:
        daily = daily.iloc[-days:]
    vol = blended_vol(daily["adjusted"], daily["current"], use_perc_returns=True)
    returns = daily["adjusted"].diff() / daily["current"].shift(1)
    fast_vol = returns.ewm(span=32).std() * 16
    long_run = fast_vol.rolling(LONG_RUN_DAYS, min_periods=1).mean()
    forecast = cap(ewmac(daily["adjusted"], 64, 256) / vol.daily_price_terms() * EWMAC_SCALARS[64])
    return pd.DataFrame({"vol": vol.values, "fast": fast_vol, "long_run": long_run, "forecast_64": forecast})


YEAR, TWO_YEARS = BUSINESS_DAYS_IN_YEAR, 2 * BUSINESS_DAYS_IN_YEAR
FULL = {code: history_pieces(code, None) for code in CODES}
rows = {}
for code in CODES:
    full = FULL[code].loc[END]
    for label, days in (("one year", YEAR), ("two years", TWO_YEARS)):
        short = history_pieces(code, days).loc[END]
        rows[(code, label)] = {
            "history rows": days,
            "share of the ten-year window filled": days / LONG_RUN_DAYS,
            "fast vol, short / full": short["fast"] / full["fast"],
            "long-run vol, short / full": short["long_run"] / full["long_run"],
            "blended vol, short / full": short["vol"] / full["vol"],
            "forecast 64/256, short": short["forecast_64"],
            "forecast 64/256, full": full["forecast_64"],
        }
short_table = pd.DataFrame(rows).T
short_table.index.names = ["instrument", "history"]
short_table["history rows"] = short_table["history rows"].astype(int)
display(short_table.round(3))
print("rows in the full histories:", {c: len(FULL[c]) for c in CODES})

# %%
stores = {
    "full history": store_up_to("2022-09-09", "store_hist_full"),
    "two years": store_up_to("2022-09-09", "store_hist_two", start="2020-09-10"),
    "one year": store_up_to("2022-09-09", "store_hist_one", start="2021-09-10"),
}
position_table = pd.DataFrame(
    {label: {c: t.optimal for c, t in latest_targets(CONFIG, PstParquetRepository(folder)).targets.items()} for label, folder in stores.items()}
)
display(position_table.round(2))
print("price rows per instrument in the one-year store:", {c: len(PstParquetRepository(stores["one year"]).daily_prices(c)) for c in CODES})

# %%
years_full = len(repo.daily_prices(CODES[0])) / BUSINESS_DAYS_IN_YEAR
samples = {"one year": 1, "two years": 2, f"{years_full:.0f} years (the length of {CODES[0]}'s file)": years_full}
se = pd.DataFrame({f"assumed Sharpe ratio {sr}": {label: float(np.sqrt((1 + sr**2 / 2) / y)) for label, y in samples.items()} for sr in (0.0, 0.5)})
display(se.round(3))

# %% [markdown]
# ### Exercise 4: what an eighteen-month history changes
#
# Use `history_pieces` (or your own code from `blended_vol` and `ewmac`) on the three instruments, with **the last eighteen months of rows** (`EIGHTEEN_MONTHS`, defined below, rows ending on `END`) against the **full** history, on the last date `END`.
#
# 1. Set `gas_vol_ratio` to GAS_US's blended volatility (daily price terms) with the eighteen-month history divided by the same with the full history.
# 2. Set `biggest_gap_code` to the instrument whose slowest forecast (64/256, scaled, capped) differs most, in absolute forecast points, between the eighteen-month and the full history, and `biggest_gap` to that difference.

# %%
EIGHTEEN_MONTHS = 3 * BUSINESS_DAYS_IN_YEAR // 2  # rows
eighteen = {c: history_pieces(c, EIGHTEEN_MONTHS).loc[END] for c in CODES}
full_hist = {c: FULL[c].loc[END] for c in CODES}
gas_vol_ratio = eighteen["GAS_US"]["vol"] / full_hist["GAS_US"]["vol"]
gaps = {c: abs(eighteen[c]["forecast_64"] - full_hist[c]["forecast_64"]) for c in CODES}
biggest_gap_code = max(gaps, key=gaps.get)
biggest_gap = gaps[biggest_gap_code]
print("GAS_US vol ratio:", gas_vol_ratio, "| forecast gaps:", gaps)

# %%
# hidden reference by another route: the blend written out with pandas, not through blended_vol
def _reference(code, days):
    d = repo.daily_prices(code).loc[:END]
    d = d.iloc[-days:] if days else d
    fast = (d["adjusted"].diff() / d["current"].shift(1)).ewm(span=32).std() * 16
    daily_vol = (0.3 * fast.rolling(2560, min_periods=1).mean() + 0.7 * fast) / 16 * d["current"]
    raw = d["adjusted"].ewm(span=64, min_periods=2).mean() - d["adjusted"].ewm(span=256, min_periods=2).mean()
    return float(daily_vol.loc[END]), float((raw / daily_vol * 1.91).clip(-20, 20).loc[END])


_gaps = {c: abs(_reference(c, EIGHTEEN_MONTHS)[1] - _reference(c, None)[1]) for c in CODES}
_best = max(_gaps, key=_gaps.get)
_checks.check_close(gas_vol_ratio, _reference("GAS_US", EIGHTEEN_MONTHS)[0] / _reference("GAS_US", None)[0], "gas_vol_ratio")
_checks.check_true(
    None if biggest_gap_code is None else biggest_gap_code == _best,
    "biggest_gap_code",
    "the instrument whose volatility changes most is not necessarily the one whose forecast changes most: compute the forecasts",
)
_checks.check_close(biggest_gap, _gaps[_best], "biggest_gap")

# %% [markdown]
# **Answer.** With only eighteen months of rows the long-run part of the blend is an average over those months, so the blended vol differs from the full-history one even though the fast part is identical. The instrument with the largest vol change is not the one whose slowest forecast changes most: compute both before naming one.

# %%
lengths = [BUSINESS_DAYS_IN_YEAR // 4, BUSINESS_DAYS_IN_YEAR // 2, YEAR, TWO_YEARS, 4 * YEAR, 6 * YEAR, LONG_RUN_DAYS]
vol_ratio = pd.DataFrame(index=lengths, columns=CODES, dtype=float)
forecast_gap = pd.DataFrame(index=lengths, columns=CODES, dtype=float)
for code in CODES:
    full = FULL[code].loc[END]
    for n in lengths:
        short = history_pieces(code, n).loc[END]
        vol_ratio.loc[n, code] = short["vol"] / full["vol"]
        forecast_gap.loc[n, code] = abs(short["forecast_64"] - full["forecast_64"])
vol_ratio.index.name = forecast_gap.index.name = "history rows"
fig, axes = plt.subplots(1, 2, figsize=(10, 3.6))
vol_ratio.plot(ax=axes[0], marker="o")
axes[0].axhline(1.0, color="grey", lw=0.8)
axes[0].set_title("blended vol: short history / full history")
forecast_gap.plot(ax=axes[1], marker="o")
axes[1].set_title("|forecast 64/256, short - full|")
for ax in axes:
    ax.set_xscale("log")
plt.tight_layout()
plt.show()
display(pd.concat({"vol ratio": vol_ratio, "forecast gap": forecast_gap}, axis=1).round(3))

# %%
TMP.cleanup()

