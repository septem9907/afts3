"""Derived from example code for "Advanced Futures Trading Strategies" by Robert Carver (c) 2022, GPL-3.0. Modified by septem9907 for AFTS3.

Fast mean-reversion strategy on the hourly event simulator (chapter 26).

Daily inputs (equilibrium, price vol, average position) count as known from the
next midnight (BUG-028): a daily row holds a price from later that day
(NOTE-026). A bar with a non-finite input, or a non-positive price vol or
average position, posts no order (BUG-031).

The overlays of chapter 27 add the sign of the capped EWMAC(16, 64) forecast and
the volatility attenuation, both known from the next midnight too (BUG-028).
"""  # noqa: E501

import math
from dataclasses import dataclass
from numbers import Real

import numpy as np
import pandas as pd

from afts3.backtest.event.fills import round_to_tick
from afts3.backtest.event.orders import ListOfOrders, Order, OrderType
from afts3.backtest.event.pnl import perc_returns_from_trades, trades_frame
from afts3.backtest.event.simulator import Bar, simulate_trades
from afts3.constants import FORECAST_CAP
from afts3.forecasts.registry import RuleInputs
from afts3.forecasts.rules.mean_reversion import (
    apply_overlays,
    equilibrium,
    limit_price,
    mr_forecast,
    mr_forecast_series,
    optimal_position,
    price_vol,
)
from afts3.forecasts.rules.regime import vol_attenuation
from afts3.forecasts.rules.trend import ewmac_forecast
from afts3.risk.sizing import average_position
from afts3.risk.volatility import VolEstimate, blended_vol
from afts3.timeseries import align_to_index, known_next_day


def _number(name: str, value: object) -> float:
    if isinstance(value, bool) or not isinstance(value, Real):
        raise ValueError(f"{name} must be a number, got {value!r}")
    return float(value)


@dataclass(frozen=True)
class MeanReversionSettings:
    """Instrument and portfolio settings of the fast mean-reversion strategy.

    ``multiplier``, ``tick_size``, ``weight``, ``capital``, ``risk_target`` and
    ``idm`` must be finite and positive, ``commission`` and ``spread`` finite and
    not negative, otherwise ``ValueError`` naming the field.

    AFTS: ch26 · original: chapter26 (``__main__`` settings)
    """

    multiplier: float
    commission: float
    spread: float
    tick_size: float
    weight: float = 0.5
    capital: float = 100_000
    risk_target: float = 0.2
    idm: float = 1.4

    def __post_init__(self) -> None:
        positive = (
            "multiplier",
            "tick_size",
            "weight",
            "capital",
            "risk_target",
            "idm",
        )
        for name in positive + ("commission", "spread"):
            value = _number(name, getattr(self, name))
            if name in positive and not (math.isfinite(value) and value > 0):
                raise ValueError(f"{name} must be finite and positive, got {value!r}")
            if name not in positive and not (math.isfinite(value) and value >= 0):
                raise ValueError(
                    f"{name} must be finite and not negative, got {value!r}"
                )
            object.__setattr__(self, name, value)


@dataclass(frozen=True, eq=False)
class MeanReversionInputs:
    """Everything one run needs: prices, FX, vol, average position, settings.

    ``adjusted``, ``current``, ``fx`` and ``average_position`` are daily;
    ``hourly_price`` is hourly.

    AFTS: new
    """

    hourly_price: pd.Series
    adjusted: pd.Series
    current: pd.Series
    fx: pd.Series
    average_position: pd.Series
    vol: VolEstimate
    settings: MeanReversionSettings


def prepare_mean_reversion(
    daily: pd.DataFrame,
    hourly: pd.Series,
    fx: pd.Series,
    settings: MeanReversionSettings,
) -> MeanReversionInputs:
    """Blended vol and average position from the daily frame; FX on its index.

    ``daily`` has the columns ``adjusted`` and ``current``; ``fx`` is aligned to
    its index with ``align_to_index``.

    AFTS: ch26 · original: chapter26 (``__main__``, through chapter4's
    ``calculate_position_series_given_variable_risk_for_dict``)
    """
    if not isinstance(hourly, pd.Series):
        raise ValueError(f"hourly must be a Series of prices, got {type(hourly)}")
    for column in ("adjusted", "current"):
        if column not in daily.columns:
            raise ValueError(f"daily needs an {column!r} column")
    if not daily.index.is_unique:
        raise ValueError("daily needs an index without duplicates")
    if not fx.index.is_unique:
        raise ValueError("fx needs an index without duplicates")
    if (np.isinf(fx.to_numpy(dtype=float)) | (fx.to_numpy(dtype=float) <= 0)).any():
        raise ValueError("fx values must be finite and positive (NaN is allowed)")
    adjusted, current = daily["adjusted"], daily["current"]
    fx_daily = align_to_index(fx, adjusted.index)
    vol = blended_vol(adjusted, current)
    average = average_position(
        settings.capital,
        settings.risk_target,
        settings.idm,
        settings.weight,
        fx_daily,
        settings.multiplier,
        vol,
    )
    return MeanReversionInputs(
        hourly_price=hourly,
        adjusted=adjusted,
        current=current,
        fx=fx_daily,
        average_position=average,
        vol=vol,
        settings=settings,
    )


def _usable(*values: float) -> bool:
    """True when every value is finite (the caller checks signs)."""
    return all(math.isfinite(value) for value in values)


def _limit_orders(
    position: int,
    equilibrium_price: float,
    vol: float,
    average: float,
    tick_size: float,
    attenuation: float = 1.0,
) -> ListOfOrders:
    """Buy limit for ``position + 1`` and sell limit for ``position - 1`` contracts.

    Prices are rounded to the tick. Nothing is posted when a price is not finite
    (BUG-031). The pair may coincide: the caller filters first and then calls
    ``_without_coinciding_limits`` (BUG-030). The caller passes finite positive
    ``vol``, ``average`` and ``attenuation``.

    AFTS: ch26 · original: chapter26.calculate_orders_given_forecast_and_positions
    """
    buy = round_to_tick(
        limit_price(position + 1, equilibrium_price, vol, average, attenuation),
        tick_size,
    )
    sell = round_to_tick(
        limit_price(position - 1, equilibrium_price, vol, average, attenuation),
        tick_size,
    )
    if not _usable(buy, sell):
        return ListOfOrders([])
    return ListOfOrders(
        [Order(OrderType.LIMIT, 1, buy), Order(OrderType.LIMIT, -1, sell)]
    )


def _without_coinciding_limits(orders: ListOfOrders) -> ListOfOrders:
    """Drop a buy and a sell limit that coincide (or cross); keep everything else.

    Two limits at one level would both fill (BUG-030). A single remaining limit
    is kept, as in the original.

    AFTS: ch26 · original: chapter26.fill_list_of_orders (the check it lacked)
    """
    buys = [
        o.limit_price for o in orders if o.order_type == OrderType.LIMIT and o.is_buy
    ]
    sells = [
        o.limit_price for o in orders if o.order_type == OrderType.LIMIT and o.is_sell
    ]
    if buys and sells and max(buys) >= min(sells):
        return ListOfOrders([o for o in orders if o.order_type == OrderType.MARKET])
    return orders


def _orders_for_forecast(
    position: int,
    forecast: float,
    center: float,
    vol: float,
    average: float,
    tick_size: float,
    attenuation: float,
) -> ListOfOrders:
    """One market order to the optimal position, or the limit pair, for a forecast.

    More than one contract away from the rounded optimal position: one market
    order. Otherwise a buy limit for ``position + 1`` and a sell limit for
    ``position - 1`` contracts; a forecast below -20 drops the sell limits, above
    20 the buy limits (NOTE-025). Coinciding limits are not checked here: the
    caller does, last (BUG-030). Shared by ``mr_orders`` and
    ``mr_orders_with_overlays``; the inputs are finite and checked.

    AFTS: ch26 · original: chapter26.calculate_orders_given_forecast_and_positions;
    ch27 · original: chapter27.calculate_orders_given_forecast_and_positions_and_overlay
    """  # noqa: E501
    to_optimal = int(np.round(optimal_position(forecast, average) - position))
    if abs(to_optimal) > 1:
        return ListOfOrders([Order(OrderType.MARKET, to_optimal)])
    orders = _limit_orders(position, center, vol, average, tick_size, attenuation)
    if forecast < -FORECAST_CAP:
        orders = orders.drop_sell_limits()
    elif forecast > FORECAST_CAP:
        orders = orders.drop_buy_limits()
    return orders


def mr_orders(bar: Bar, tick_size: float) -> ListOfOrders:
    """Orders of the fast mean-reversion strategy at one bar.

    The forecast is ``(equilibrium - price) / price_vol * 9.3``; the optimal
    position is the capped forecast times the average position over 10. More
    than one contract away: one market order to the rounded optimal position.
    Otherwise a buy limit for ``position + 1`` and a sell limit for
    ``position - 1`` contracts, rounded to the tick. A forecast below -20 drops
    the sell limits, above 20 the buy limits (NOTE-025: only the current forecast
    is capped); then a buy and a sell limit that coincide are not posted
    (BUG-030), while a single remaining limit is. No order when an
    input is not finite or ``price_vol`` or ``average_position`` is not positive
    (BUG-031).

    AFTS: ch26 · original: chapter26.required_orders_for_mr_system,
    chapter26.calculate_orders_given_forecast_and_positions
    """
    seen = bar.values  # noqa: PD011 (a mapping, not a pandas ``.values``)
    center, vol, average = (
        seen["equilibrium"],
        seen["price_vol"],
        seen["average_position"],
    )
    if not _usable(bar.price, center, vol, average) or vol <= 0 or average <= 0:
        return ListOfOrders([])
    forecast = float(mr_forecast(bar.price, center, vol))
    if not math.isfinite(forecast):
        return ListOfOrders([])
    orders = _orders_for_forecast(
        bar.position, forecast, center, vol, average, tick_size, 1.0
    )
    return _without_coinciding_limits(orders)


def mr_orders_with_overlays(bar: Bar, tick_size: float) -> ListOfOrders:
    """Orders of the mean-reversion strategy with the trend and vol overlays.

    Reads ``trend_sign`` and ``attenuation`` besides the inputs of ``mr_orders``.
    In this order:

    1. A non-finite input, a non-positive price vol, average position or
       attenuation, or a NaN trend sign: no order, the position is held.
    2. A position that is not of the trend's sign (including any position when
       the sign is 0): one market order closing it.
    3. A flat position with a trend sign of 0: no order.
    4. Otherwise the forecast is zeroed when its sign differs from the trend's,
       multiplied by the attenuation (``apply_overlays``) and sized as in
       ``mr_orders``, with the limit prices widened by the attenuation. Orders
       that would leave a position opposite to the trend are dropped (BUG-029; a
       resulting position of 0 is allowed); then coinciding limits are not
       posted (BUG-030), so a single remaining limit still is.

    AFTS: ch27 · original: chapter27.required_orders_for_mr_system_with_overlays,
    chapter27.calculate_orders_given_forecast_and_positions_and_overlay
    """  # noqa: E501
    seen = bar.values  # noqa: PD011 (a mapping, not a pandas ``.values``)
    center, vol, average = (
        seen["equilibrium"],
        seen["price_vol"],
        seen["average_position"],
    )
    trend, attenuation = seen["trend_sign"], seen["attenuation"]
    if (
        not _usable(bar.price, center, vol, average, trend, attenuation)
        or vol <= 0
        or average <= 0
        or attenuation <= 0
    ):
        return ListOfOrders([])
    position = bar.position
    if position != 0 and np.sign(position) != trend:
        return ListOfOrders([Order(OrderType.MARKET, -position)])
    # Redundant, kept for clarity: with a flat position and a trend sign of 0 the
    # forecast is zeroed (``apply_overlays``), the optimal position is 0, no
    # market order is needed, and the filter below would drop both limits (a
    # resulting position of +-1 never has the sign 0). The result is [] either way.
    if trend == 0:
        return ListOfOrders([])
    forecast = float(mr_forecast(bar.price, center, vol))
    if not math.isfinite(forecast):
        return ListOfOrders([])
    forecast = apply_overlays(forecast, trend, attenuation)
    orders = _orders_for_forecast(
        position, forecast, center, vol, average, tick_size, attenuation
    )
    # The MARKET clause cannot change the result: a market order goes to the
    # rounded optimal position, whose sign is the trend's or 0 (the forecast is
    # zeroed when its sign differs), so it would pass the two tests below anyway.
    allowed = ListOfOrders(
        [
            order
            for order in orders
            if order.order_type == OrderType.MARKET
            or position + order.qty == 0
            or np.sign(position + order.qty) == trend
        ]
    )
    return _without_coinciding_limits(allowed)


@dataclass(frozen=True, eq=False)
class EventResult:
    """Result of an event-simulated strategy.

    ``trades`` has the fill date as index and ``qty`` and ``price`` columns;
    ``position`` is the cumulative quantity on the trade dates; ``perc_return``
    exists on trade dates only (NOTE-021). ``equilibrium``, ``price_vol`` and
    ``forecast`` are on the hourly index; ``trend_forecast`` and ``attenuation``
    (the overlays of chapter 27) are daily and unshifted.

    AFTS: new
    """

    trades: pd.DataFrame
    position: pd.Series
    perc_return: pd.Series
    equilibrium: pd.Series
    price_vol: pd.Series
    forecast: pd.Series
    trend_forecast: pd.Series | None = None
    attenuation: pd.Series | None = None


def run_mean_reversion(
    inputs: MeanReversionInputs, overlays: bool = False
) -> EventResult:
    """Simulate the fast mean-reversion strategy and compute its P&L.

    The simulator sees the equilibrium and price vol on the hourly index and
    the average position known from the next midnight (BUG-028). The
    equilibrium and price vol are read at the previous hourly stamp, so the
    first bar of each day sees the daily row before the latest known one (as in
    the original, conservative, no look-ahead); the average position, trend
    sign and attenuation are read directly. With
    ``overlays`` (chapter 27) it also sees the sign of the capped EWMAC(16, 64)
    forecast and the volatility attenuation (``vol_attenuation`` of the vol
    series), both from the NaN-dropped daily series and known from the next
    midnight; the result carries both series, daily and unshifted.

    AFTS: ch26 · original: chapter26.calculate_pandl_series_for_instrument;
    ch27 · original: chapter27 (``__main__``, ``build_ewmac_storage_dict``,
    ``build_vol_attenuation_dict``)
    """
    settings = inputs.settings
    index = inputs.hourly_price.index
    center = equilibrium(inputs.adjusted, index)
    vol = price_vol(inputs.vol, index)
    average = known_next_day(inputs.average_position.dropna())
    values = {"equilibrium": center, "price_vol": vol, "average_position": average}
    trend_forecast = attenuation = None
    if overlays:
        trend_forecast = ewmac_forecast(
            RuleInputs(
                adjusted_price=inputs.adjusted,
                current_price=inputs.current,
                vol=inputs.vol,
            ),
            fast_span=16,
        )
        attenuation = vol_attenuation(inputs.vol.values)
        values["trend_sign"] = known_next_day(np.sign(trend_forecast).dropna())
        values["attenuation"] = known_next_day(attenuation.dropna())
        order_function = mr_orders_with_overlays
    else:
        order_function = mr_orders
    trades = trades_frame(
        simulate_trades(
            inputs.hourly_price,
            values,
            lambda bar: order_function(bar, settings.tick_size),
            settings.spread,
        )
    )
    return EventResult(
        trades=trades,
        position=trades["qty"].cumsum(),
        perc_return=perc_returns_from_trades(
            trades,
            inputs.fx,
            settings.multiplier,
            settings.capital,
            inputs.vol,
            settings.commission,
        ),
        equilibrium=center,
        price_vol=vol,
        forecast=mr_forecast_series(inputs.hourly_price, center, vol),
        trend_forecast=trend_forecast,
        attenuation=attenuation,
    )
