# Performance

A repeatable benchmark of the daily engine: `tools/bench.py`. It times the public
stages of `afts3.backtest.engine` on a deterministic synthetic repository, so a change
to the optimiser, the covariance matrices or the rules can be measured before and after.

## How to run it

```
uv run python tools/bench.py                      # list the cases
uv run python tools/bench.py engine-100 dynopt-10 # one line per case, seconds
```

An unknown case name prints the list of cases and exits with status 2.

Every stage is timed once with `time.perf_counter`. To repeat, run the command again
(or call `bench.run_case(name)` in a loop) and take the median: the baseline below is
the median of three runs per stage. Check that the machine is quiet first (`uptime`,
`ps`). **Timings are never asserted in CI**: shared runners vary too much. The unit tests
only check the structure of the result and that the benchmark's stages give the same
positions and returns as `run_backtest`.

## What is timed

| Key | Engine stage |
|---|---|
| `inputs` | `prepare_inputs` (vol, average position, carry) |
| `forecasts` | `build_universe` plus `compute_forecasts` |
| `positions` | `compute_positions` |
| `manage` | `manage_positions` (buffering, or the greedy optimiser) |
| `returns` | `compute_returns` |
| `total` | the sum of the five stages above (not the time of `run_backtest`, see below) |
| `covariance` | dynamic-optimisation cases only, see below |

- `build_universe` belongs to `forecasts`: it only collects each instrument's rule
  inputs for the asset-class rules (nothing happens without such a rule), so its cost is
  a cost of those rules.
- `covariance` is `covariance_matrices` timed on the same inputs after the run, as a
  separate call. **It is already included in `manage`** (the engine computes it inside
  the optimiser), and `total` does not add it again. The optimiser's own share is
  therefore `manage - covariance`.
- Building the synthetic repository and the config is not timed.
- `total` is **not the time of a backtest**. `run_backtest` also builds the result
  frames, aggregates the returns and computes the statistics, which `total` leaves out:
  about 20% more on the engine cases (median of 7, load about 5: `engine-10` 0.083 s
  against 0.068, `engine-40` 0.321 / 0.271, `engine-100` 0.802 / 0.677, `class-rules-40`
  1.392 / 1.340). Compare `total` with `total`, never with a stopwatch on `run_backtest`.

## The data and the cases

`synthetic_repository(n, years=25, seed=1)`: `n` random-walk futures (`SYN000`, ...),
business days ending 2025-12-31 (about 6,500 rows for 25 years), own volatility (8% to
30%), start price (50 to 500), cost per contract, quarterly carry contracts, and
USD, EUR or GBP in turn. A contract is worth about 2,000 to 20,000 in the instrument's
own currency at the start: small contracts make the greedy search buy many of them, which
sets the `dynopt` time (at the baseline, `dynopt-10` took 14 s instead of 58 s with
contracts of 10,000 to 100,000). Four asset classes (`Class00` to `Class03`) share the
instruments in turn (instrument `i` is in class `i % 4`), so they hold 10 members at 40
instruments and 25 at 100. The same arguments give the same frames on one numpy version
and platform (the last digit of `np.exp` can differ elsewhere); a history row notes a
changed machine or numpy. No data file is read.

| Case | Instruments | Rules | Position management | Capital |
|---|---|---|---|---|
| `engine-N` (10, 40, 100) | N | 7: ewmac spans 2, 4, 8, 16, 32, 64 and carry (span 60) | buffering 10% | $10M |
| `class-rules-N` (40, 100) | N, in 4 asset classes | 6: asset_class_trend 16, 32, 64; cross_sectional_momentum 32, 64; cross_sectional_carry 90 | buffering 10% | $10M |
| `dynopt-N` (10, 40) | N | 3: ewmac 16, 32, 64 | dynamic optimisation, cost multiplier 50, buffer 0.01 | $1M |

The class rules need each instrument's normalised price once per run. At the baseline they
computed it again for every peer and rule: 2,080 times for `class-rules-40` and 12,700 for
`class-rules-100`, so the work grew faster than the number of instruments. Since `f87a1e0`
it is computed 40 and 100 times.

## Baseline

Date 2026-12-20. Commit `9655666` (plus the uncommitted `tools/bench.py`). Machine: Apple
M1, 8 cores, 16 GB, macOS 27.3, Python 3.12.11, pandas 3.1.1, numpy 2.5.5. Command: for
each case, `bench.run_case(name)` three times, median of each column. The machine was
**not quiet**: other agents were running work, and the load average was 4 to 7 (8 cores)
during the runs, so the figures are probably a little high. The two `class-rules` rows
were measured again later, with a load average of 2 and the four-class layout. Seconds.

| Case | inputs | forecasts | positions | manage | returns | total | covariance |
|---|---|---|---|---|---|---|---|
| `engine-10` | 0.012 | 0.048 | 0.000 | 0.013 | 0.005 | 0.079 | |
| `engine-40` | 0.044 | 0.184 | 0.002 | 0.052 | 0.020 | 0.304 | |
| `engine-100` | 0.110 | 0.469 | 0.004 | 0.123 | 0.047 | 0.765 | |
| `class-rules-40` | 0.037 | 1.119 | 0.002 | 0.046 | 0.018 | 1.221 | |
| `class-rules-100` | 0.094 | 6.231 | 0.004 | 0.114 | 0.045 | 6.490 | |
| `dynopt-10` | 0.010 | 0.016 | 0.000 | 58.186 | 0.005 | 58.217 | 2.022 |
| `dynopt-40` | 0.042 | 0.067 | 0.002 | 250.145 | 0.024 | 250.277 | 5.129 |

Against the earlier measurement on this Mac (engine 10/40/100: 0.11/0.40/0.98 s; class
rules 40/100: 1.28/6.34 s; dynopt 10/40: 51/196 s) the figures are of the same order:

- Engine cases are 22% to 28% lower; not a speed-up: the earlier figures may have
  included the work after the stages (see above). The earlier measurement also used 7
  rules with buffering.
- `class-rules-40` and `-100` match (1.22 against 1.28 s, 6.49 against 6.34 s). With four
  classes the work grows faster than the number of instruments: about 5 times the time for
  2.5 times the instruments, as before.
- `dynopt` is 14% and 28% above the earlier figures; the number of contracts the greedy
  search buys (contract size, price level and capital) drives it, see above. The
  covariance matrices take 2.0 s and 5.1 s of it, so the greedy search is about 96% and
  98% of `manage`.

## Now

Date 2026-12-20. Commit `7b9ec8b`, against `7466afe` (the benchmark in its present form,
the engine still that of the baseline) in the same sitting, on the same machine and
versions. Median of three runs (one for `dynopt-40` at `7466afe`), load average 1.7 to
3.0, no other work running. Seconds.

| Case | `7466afe` total | `7b9ec8b` total | Stage that changed, before | after |
|---|---|---|---|---|
| `engine-10` | 0.068 | 0.066 | | |
| `engine-40` | 0.264 | 0.264 | | |
| `engine-100` | 0.659 | 0.670 | | |
| `class-rules-40` | 1.236 | 0.281 | `forecasts` 1.134 | 0.178 |
| `class-rules-100` | 6.488 | 0.697 | `forecasts` 6.237 | 0.446 |
| `dynopt-10` | 56.907 | 6.220 | `manage` 56.875 (`covariance` 2.013) | 6.189 (0.030) |
| `dynopt-40` | 235.558 | 6.918 | `manage` 235.438 (`covariance` 4.446) | 6.798 (0.203) |

What changed, with identical positions, forecasts and matrices: the greedy search updates
its sums instead of computing the tracking error again for every candidate contract; all
weekly covariance matrices are built together; each asset-class input is computed once per
run. The `dynopt` time now depends on the number of contracts bought far more than on the
number of instruments. The small differences in the engine cases are noise.

### Start-up and contract ids

Date 2026-12-20, before and after plan Task 10, each in a fresh process in one sitting
(three runs, all within 10%); not a `tools/bench.py` case.

| Cost | Before (`21b1d6c`) | After |
|---|---|---|
| `import afts3.backtest.targets` | 2.5 s | 1.3 s |
| `contracts_to_int64`, 156,600 rows with 100 ids | 108 ms | 3 ms |

`scipy.stats` was loaded for one constant, which the standard library's `NormalDist` gives
within 1e-15; scipy is still loaded where handcrafting needs it. Each distinct contract id
is now converted once.

## History

Each row names the commit it was measured at and what changed. Add rows, do not edit
old ones. Use the same command and say how many runs the figures are from.

| Date | Commit | What changed | engine-100 | class-rules-100 | dynopt-10 | dynopt-40 |
|---|---|---|---|---|---|---|
| 2026-12-20 | `9655666` | baseline (median of 3, machine busy) | 0.765 | 6.490 | 58.217 | 250.277 |
| 2026-12-20 | `7466afe` | none to the engine; measured again on a quiet machine (median of 3, `dynopt-40` once) | 0.659 | 6.488 | 56.907 | 235.558 |
| 2026-12-20 | `7b9ec8b` | greedy search, covariance matrices and asset-class inputs (median of 3, quiet) | 0.670 | 0.697 | 6.220 | 6.918 |
