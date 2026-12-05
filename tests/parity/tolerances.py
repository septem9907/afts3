"""Tolerances, skips and NaN rules of the parity tests, each citing a parity-log entry.

``tests/parity/test_parity.py`` compares AFTS3 with pysystemtrade per ``(case,
check)``: a check is an end-to-end stage (``vol``, ``position``, ...) or a
stage-isolated check ``<stage>.from_<inputs>``. A pair of values passes when
``|afts3 - pysystemtrade| <= atol + rtol * |pysystemtrade|``, with ``DEFAULT`` unless
``TOLERANCES`` names a wider bound (for the instruments it lists, or all of the
case's). Every bound is the measured largest difference over those instruments,
rounded up to two significant digits (the comment gives the measurement), and
``test_tolerance_is_not_wider_than_needed`` requires the worst date to use more than
half of it. ``SKIPPED`` checks are not compared;
``NAN_EQUALS_ZERO`` lets an exact 0 on one side stand for a NaN on the other. Each
value names a ``PST-`` entry of ``docs/parity-log.md`` that is tolerated or kept
(guarded by ``test_every_tolerance_cites_a_parity_entry`` and
``test_every_skip_cites_a_parity_entry``).
"""

from dataclasses import dataclass


@dataclass(frozen=True)
class Tolerance:
    """A wider bound for one check, and the parity-log entry that explains it.

    ``instruments`` limits the bound to the instruments whose difference the entry
    explains; the case's other instruments keep ``DEFAULT``. Empty: all of them.

    AFTS: new
    """

    rtol: float
    atol: float
    pst_id: str
    instruments: tuple[str, ...] = ()


DEFAULT = (1e-9, 1e-9)
"""(rtol, atol) of a check without a ``TOLERANCES`` entry, as in ``tests/golden.py``."""

P1, P2 = "p1-ewmac", "p2-ch11"

TOLERANCES: dict[tuple[str, str], Tolerance] = {
    # end to end: relative difference of the vol, largest 0.6495 (SP500_micro,
    # 2021-11-26) in both cases; GAS_US 0.5914 (2001-01-09)
    (P1, "vol"): Tolerance(0.65, 0.0, "PST-005"),
    (P2, "vol"): Tolerance(0.65, 0.0, "PST-005"),
    # AFTS3's estimator on pysystemtrade's price differences: the long-run mean;
    # largest 0.1180 (SP500_micro, 2006-11-23), 0.1487 (GAS_US, 2013-09-20)
    (P1, "vol.from_pst_price"): Tolerance(0.12, 0.0, "PST-006"),
    (P2, "vol.from_pst_price"): Tolerance(0.15, 0.0, "PST-006"),
    # raw carry before the scalar, absolute; largest on GAS_US: 3.978 (1990-11-27),
    # 3.631 (1994-10-27), 1.934 (1994-10-28), 1.543 (1990-12-19)
    (P2, "forecast_raw_carry5.from_pst_vol"): Tolerance(0.0, 4.0, "PST-013"),
    (P2, "forecast_raw_carry20.from_pst_vol"): Tolerance(0.0, 3.7, "PST-013"),
    (P2, "forecast_raw_carry60.from_pst_vol"): Tolerance(0.0, 2.0, "PST-013"),
    (P2, "forecast_raw_carry120.from_pst_vol"): Tolerance(0.0, 1.6, "PST-013"),
    # relative: 0.2002 on SP500_micro's last 15 days (2022-09-13)
    (P1, "position.from_pst_combined_vol"): Tolerance(0.21, 0.0, "PST-009"),
    # relative: pysystemtrade's SP500_micro position is twice AFTS3's until
    # 1990-07-27 (0.5000); the last 15 days (PST-009, 0.2002) lie within. GAS_US is
    # equal (8.5e-14) and keeps the default.
    (P2, "position.from_pst_combined_vol"): Tolerance(
        0.51, 0.0, "PST-014", instruments=("SP500_micro",)
    ),
    # contracts: 338 (SP500_micro, 1984-02-02); GAS_US is equal
    (P2, "buffered_position.from_pst_position_vol"): Tolerance(
        0.0, 340.0, "PST-014", instruments=("SP500_micro",)
    ),
    # percent of capital per day: 0.007841 (SP500_micro, 1989-10-13)
    (P1, "pnl_costs.from_pst_buffered_vol"): Tolerance(0.0, 0.0079, "PST-010"),
    (P1, "pnl.from_pst_buffered_vol"): Tolerance(0.0, 0.0079, "PST-010"),
    # percent of capital per day: 0.008870 (GAS_US, 1990-07-30)
    (P2, "pnl_costs.from_pst_buffered_vol"): Tolerance(0.0, 0.0089, "PST-010"),
    (P2, "pnl.from_pst_buffered_vol"): Tolerance(0.0, 0.0089, "PST-010"),
    # percent of capital per day: 7.620e-05 (SP500_micro, 2020-10-12)
    (P1, "pnl_costs.from_pst_buffered_pst_deflator"): Tolerance(0.0, 7.7e-5, "PST-011"),
}

# Every stage after the vol differs end to end on nearly every date because the vol
# does (PST-005, with PST-006 and PST-007); the stage-isolated checks compare their
# formulas instead.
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

NAN_EQUALS_ZERO: dict[tuple[str, str], str] = {
    # no rule has a forecast on an instrument's first two days: 0 against NaN
    (P1, "combined_forecast.from_pst_forecasts"): "PST-008",
    (P2, "combined_forecast.from_pst_forecasts"): "PST-008",
    # pysystemtrade books 0 (costs: NaN before its first trade) where AFTS3 has NaN
    (P1, "pnl_gross.from_pst_buffered"): "PST-012",
    (P2, "pnl_gross.from_pst_buffered"): "PST-012",
    (P2, "pnl_costs.from_pst_buffered_vol"): "PST-012",
    (P2, "pnl_costs.from_pst_buffered_pst_deflator"): "PST-012",
    (P1, "pnl.from_pst_buffered_vol"): "PST-012",
    (P2, "pnl.from_pst_buffered_vol"): "PST-012",
}
