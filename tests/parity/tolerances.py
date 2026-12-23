"""Tolerances, skips and NaN rules of the parity tests, each citing a parity-log entry.

``tests/parity/test_parity.py`` compares AFTS3 with pysystemtrade per ``(case,
check)``: a check is an end-to-end stage (``vol``, ``position``, ...), a stage-isolated
check ``<stage>.from_<inputs>`` or a chained engine check
``<stage>.chain_from_pst_price_vol``. A pair of values passes when ``|afts3 -
pysystemtrade| <= atol + rtol * |pysystemtrade|``, with ``DEFAULT`` unless a
``Tolerance`` of ``TOLERANCES`` covers that instrument and date. A tolerance names one
instrument and, where its entry is bound to dates, a date range; every other
instrument and date of the check keeps ``DEFAULT``. Each bound is the measured largest
difference on its instrument and range, rounded up to two significant digits (whole
contracts: plus half a contract); the comment gives the measurement, and
``test_tolerance_is_not_wider_than_needed`` requires each tolerance's own worst date to
use more than half of it. ``SKIPPED`` checks are not compared. ``NAN_EQUALS_ZERO`` lets
an exact 0 on one side stand for a NaN on the other, on exactly the pinned number of
dates per instrument. Each value names a ``PST-`` entry of ``docs/parity-log.md`` that
is tolerated or kept (guarded by ``test_every_tolerance_cites_a_parity_entry`` and
``test_every_skip_cites_a_parity_entry``).

The end-to-end layer is a smoke check: AFTS3's vol is bounded only to about 65 %
relative of pysystemtrade's (PST-005 alone moves it by up to 38 % for SP500_micro and
95 % for GAS_US), and AFTS3's percentage-return vol path is checked by the golden
masters (``pytest -m regression``), not here. The stages after the vol are skipped end
to end; the chained engine check (``compute_forecasts`` to ``manage_positions`` on
pysystemtrade's price, vol and roll rule) checks the chain from the combined forecast
to the buffered position; ``pnl`` is checked stage-isolated only, on pysystemtrade's
buffered position and deflator.
"""

from dataclasses import dataclass, field


@dataclass(frozen=True)
class Tolerance:
    """A wider bound for one instrument of one check, and the entry that explains it.

    ``start`` and ``end`` (ISO dates, inclusive) limit it to a date range; None is
    open-ended.

    AFTS: new
    """

    rtol: float
    atol: float
    pst_id: str
    instrument: str
    start: str | None = None
    end: str | None = None


@dataclass(frozen=True)
class NanRule:
    """Dates per instrument where a NaN stands against an exact 0, and the entry.

    An instrument not in ``counts`` must have none.

    AFTS: new
    """

    pst_id: str
    counts: dict[str, int] = field(default_factory=dict)


DEFAULT = (1e-9, 1e-9)
"""(rtol, atol) of a date no ``Tolerance`` covers, as in ``tests/golden.py``."""

P1, P2 = "p1-ewmac", "p2-ch11"
SP, GAS = "SP500_micro", "GAS_US"
# PST-014: SP500_micro's business days before GAS_US's first position (1990-07-30);
# a buffered position carries the difference until the buffer has caught up
WEIGHT_1 = ("1982-09-16", "1990-07-27")
WEIGHT_1_BUFFERED = ("1982-09-16", "1990-08-10")
# PST-009: SP500_micro's business days after its multiple prices end (2022-09-09)
LAST_15 = ("2022-09-12", "2022-09-30")

TOLERANCES: dict[tuple[str, str], tuple[Tolerance, ...]] = {
    # end to end, relative: SP500_micro 0.6495 (2021-11-26, the day after
    # Thanksgiving, PST-016; against a vol without that gap it would be 0.5027);
    # GAS_US 0.5914 (2001-01-09)
    (P1, "vol"): (Tolerance(0.65, 0.0, "PST-016", SP),),
    (P2, "vol"): (
        Tolerance(0.65, 0.0, "PST-016", SP),
        Tolerance(0.60, 0.0, "PST-005", GAS),
    ),
    # AFTS3's estimator on pysystemtrade's price differences, relative: the long-run
    # mean; SP500_micro 0.1180 (2006-11-23), GAS_US 0.1487 (2013-09-20)
    (P1, "vol.from_pst_price"): (Tolerance(0.12, 0.0, "PST-006", SP),),
    (P2, "vol.from_pst_price"): (
        Tolerance(0.12, 0.0, "PST-006", SP),
        Tolerance(0.15, 0.0, "PST-006", GAS),
    ),
    # raw carry on AFTS3's whole carry table, absolute before the scalar:
    # SP500_micro 0.2699, 0.2996, 0.2505, 0.2143; GAS_US 3.978, 3.631, 1.934, 1.543.
    # The same formula on pysystemtrade's rolls (``.from_pst_vol_pst_rolls``) is exact.
    (P2, "forecast_raw_carry5.from_pst_vol"): (
        Tolerance(0.0, 0.27, "PST-013", SP),
        Tolerance(0.0, 4.0, "PST-013", GAS),
    ),
    (P2, "forecast_raw_carry20.from_pst_vol"): (
        Tolerance(0.0, 0.30, "PST-013", SP),
        Tolerance(0.0, 3.7, "PST-013", GAS),
    ),
    (P2, "forecast_raw_carry60.from_pst_vol"): (
        Tolerance(0.0, 0.26, "PST-013", SP),
        Tolerance(0.0, 2.0, "PST-013", GAS),
    ),
    (P2, "forecast_raw_carry120.from_pst_vol"): (
        Tolerance(0.0, 0.22, "PST-013", SP),
        Tolerance(0.0, 1.6, "PST-013", GAS),
    ),
    # positions, relative: 0.2002 on the last 15 days (2022-09-13); exactly 0.5 while
    # pysystemtrade's SP500_micro weight is 1.0
    (P1, "position.from_pst_combined_vol"): (
        Tolerance(0.21, 0.0, "PST-009", SP, *LAST_15),
    ),
    (P1, "position.chain_from_pst_price_vol"): (
        Tolerance(0.21, 0.0, "PST-009", SP, *LAST_15),
    ),
    (P1, "buffered_position.chain_from_pst_price_vol"): (
        Tolerance(0.21, 0.0, "PST-009", SP, *LAST_15),
    ),
    (P2, "position.from_pst_combined_vol"): (
        Tolerance(0.51, 0.0, "PST-014", SP, *WEIGHT_1),
        Tolerance(0.21, 0.0, "PST-009", SP, *LAST_15),
    ),
    (P2, "position.chain_from_pst_price_vol"): (
        Tolerance(0.51, 0.0, "PST-014", SP, *WEIGHT_1),
        Tolerance(0.21, 0.0, "PST-009", SP, *LAST_15),
    ),
    # buffered positions, whole contracts: on pysystemtrade's position, 338
    # (1984-02-02, where pysystemtrade holds 0: absolute) and 2 on the last days;
    # chained, relative 0.5143 (to 1990-08-10) and 4 contracts on the last days
    (P2, "buffered_position.from_pst_position_vol"): (
        Tolerance(0.0, 338.5, "PST-014", SP, *WEIGHT_1),
        Tolerance(0.0, 2.5, "PST-009", SP, *LAST_15),
    ),
    (P2, "buffered_position.chain_from_pst_price_vol"): (
        Tolerance(0.52, 0.0, "PST-014", SP, *WEIGHT_1_BUFFERED),
        Tolerance(0.0, 4.5, "PST-009", SP, *LAST_15),
    ),
    # costs with AFTS3's deflator, percent of capital per day: SP500_micro 0.007841
    # (p1, 1989-10-13) and 0.001615 (p2, 1984-08-03), GAS_US 0.008870 (1990-07-30)
    (P1, "pnl_costs.from_pst_buffered_vol"): (Tolerance(0.0, 0.0079, "PST-010", SP),),
    (P2, "pnl_costs.from_pst_buffered_vol"): (
        Tolerance(0.0, 0.0017, "PST-010", SP),
        Tolerance(0.0, 0.0089, "PST-010", GAS),
    ),
    # with pysystemtrade's deflator only p1's unrounded trades remain: 7.620e-05
    # percent of capital (2020-10-12); p2 is exact
    (P1, "pnl_costs.from_pst_buffered_pst_deflator"): (
        Tolerance(0.0, 7.7e-5, "PST-011", SP),
    ),
    (P1, "pnl.from_pst_buffered_pst_deflator"): (
        Tolerance(0.0, 7.7e-5, "PST-011", SP),
    ),
}

# Every stage after the vol differs end to end on nearly every date because the vol
# does (PST-005, with PST-006 and PST-016); the stage-isolated and chained checks
# compare them instead.
_AFTER_VOL = ("combined_forecast", "position", "buffered_position", "pnl")
_P1_RULES = ("ewmac16_64",)
_P2_RULES = (
    "carry5",
    "carry20",
    "carry60",
    "carry120",
    "ewmac16_64",
    "ewmac32_128",
    "ewmac64_256",
)
SKIPPED: dict[tuple[str, str], str] = {
    (case, stage): "PST-005"
    for case, rules in ((P1, _P1_RULES), (P2, _P2_RULES))
    for stage in (
        *(f"forecast_raw_{rule}" for rule in rules),
        *(f"forecast_{rule}" for rule in rules),
        *_AFTER_VOL,
    )
}

NAN_EQUALS_ZERO: dict[tuple[str, str], NanRule] = {
    # no rule has a forecast on an instrument's first two days: 0 against NaN
    (P1, "combined_forecast.from_pst_forecasts"): NanRule("PST-008", {SP: 2}),
    (P2, "combined_forecast.from_pst_forecasts"): NanRule("PST-008", {SP: 2, GAS: 2}),
    (P1, "combined_forecast.chain_from_pst_price_vol"): NanRule("PST-008", {SP: 2}),
    (P2, "combined_forecast.chain_from_pst_price_vol"): NanRule(
        "PST-008", {SP: 2, GAS: 2}
    ),
    # pysystemtrade books 0 (costs: NaN before its first trade) where AFTS3 has NaN:
    # before the first position, on days without a price, before the first cost
    (P1, "pnl_gross.from_pst_buffered"): NanRule("PST-012", {SP: 264}),
    (P2, "pnl_gross.from_pst_buffered"): NanRule("PST-012", {SP: 262, GAS: 312}),
    (P2, "pnl_costs.from_pst_buffered_vol"): NanRule("PST-012", {SP: 17}),
    (P2, "pnl_costs.from_pst_buffered_pst_deflator"): NanRule(
        "PST-012", {SP: 16, GAS: 1}
    ),
    (P1, "pnl.from_pst_buffered_pst_deflator"): NanRule("PST-012", {SP: 3}),
    (P2, "pnl.from_pst_buffered_pst_deflator"): NanRule("PST-012", {SP: 3, GAS: 3}),
}
