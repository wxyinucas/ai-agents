"""A small daily accounting engine, with no data fetching or strategy logic.

The caller supplies normalized trading dates and explicit buy/sell signals.
Fills use the agreed synthetic (high + low) / 2 price, positions are valued
at close, and the engine never forces an end-of-run sale. This first version
supports zero fees only. Money uses Decimal; experiment defaults live outside
this module.
"""

from __future__ import annotations

from collections.abc import Mapping
from datetime import date
from decimal import Decimal, InvalidOperation


ZERO = Decimal("0")


def _number(value, name):
    if isinstance(value, bool):
        raise ValueError(f"{name} must be a finite number")
    try:
        result = Decimal(str(value))
    except (InvalidOperation, ValueError, TypeError):
        raise ValueError(f"{name} must be a finite number") from None
    if not result.is_finite():
        raise ValueError(f"{name} must be a finite number")
    return result


def _day(value):
    if not isinstance(value, str):
        raise ValueError("date must be a trading-day label in YYYY-MM-DD format")
    try:
        parsed = date.fromisoformat(value)
    except ValueError:
        raise ValueError("date must be a trading-day label in YYYY-MM-DD format") from None
    if parsed.isoformat() != value:
        raise ValueError("date must be a trading-day label in YYYY-MM-DD format")
    return value


def _settings(config):
    if not isinstance(config, Mapping):
        raise ValueError("config must be a mapping")
    required = {"initial_cash", "planned_shares", "fee_rate", "valuation_price", "liquidate_at_end"}
    missing = required.difference(config)
    if missing:
        raise ValueError("missing config fields: " + ", ".join(sorted(missing)))
    initial_cash = _number(config["initial_cash"], "initial_cash")
    if initial_cash < ZERO:
        raise ValueError("initial_cash must be non-negative")
    planned_shares = config["planned_shares"]
    if type(planned_shares) is not int or planned_shares <= 0:
        raise ValueError("planned_shares must be a positive integer")
    if _number(config["fee_rate"], "fee_rate") != ZERO:
        raise ValueError("this version supports fee_rate=0 only")
    if config["valuation_price"] != "close":
        raise ValueError("this version values positions at close only")
    if config["liquidate_at_end"] is not False:
        raise ValueError("this version requires liquidate_at_end=false")
    return initial_cash, planned_shares


def _bars(bars):
    if not isinstance(bars, list):
        raise ValueError("bars must be a list of normalized daily records")
    normalized = []
    previous_day = None
    for index, row in enumerate(bars, start=1):
        if not isinstance(row, Mapping):
            raise ValueError(f"bar {index} must be a mapping")
        missing = {"date", "high", "low", "close"}.difference(row)
        if missing:
            raise ValueError(f"bar {index} is missing: " + ", ".join(sorted(missing)))
        day = _day(row["date"])
        if previous_day is not None and day <= previous_day:
            raise ValueError("bar dates must be unique and strictly increasing")
        high = _number(row["high"], "high")
        low = _number(row["low"], "low")
        close = _number(row["close"], "close")
        if not (ZERO < low <= close <= high):
            raise ValueError(f"bar {index} must satisfy 0 < low <= close <= high")
        normalized.append((day, high, low, close))
        previous_day = day
    return normalized


def run_backtest(bars, signals, config):
    """Return trades, daily account records and a summary without changing inputs.

    bars: date/high/low/close dictionaries, ordered by market-local trading day.
    signals: {date: 'buy' | 'sell' | 'hold'}; omitted dates mean hold.
    config: explicit initial cash, share count, zero fee and valuation settings.

    Buy only when flat; buy fewer shares when cash cannot cover the plan.
    Sell the actual position. All monetary output values are Decimal.
    """
    initial_cash, planned_shares = _settings(config)
    records = _bars(bars)
    if not isinstance(signals, Mapping):
        raise ValueError("signals must be a mapping from date to action")
    dates = {row[0] for row in records}
    for day, action in signals.items():
        _day(day)
        if day not in dates:
            raise ValueError(f"signal date has no bar: {day}")
        if action not in ("buy", "sell", "hold"):
            raise ValueError(f"unknown action for {day}: {action!r}")

    cash = initial_cash
    position = 0
    trades = []
    daily = []
    for day, high, low, close in records:
        signal = signals.get(day, "hold")
        sim_price = (high + low) / 2
        cash_before = cash
        position_before = position
        requested_shares = 0
        executed_shares = 0
        status = "hold"

        if signal == "buy":
            requested_shares = planned_shares
            if position > 0:
                status = "already_holding"
            else:
                affordable = int(cash // sim_price)
                executed_shares = min(planned_shares, affordable)
                if executed_shares == 0:
                    status = "insufficient_cash"
                else:
                    cash -= executed_shares * sim_price
                    position = executed_shares
                    status = "filled" if executed_shares == planned_shares else "reduced_for_cash"
        elif signal == "sell":
            requested_shares = position
            if position == 0:
                status = "no_position"
            else:
                executed_shares = position
                cash += executed_shares * sim_price
                position = 0
                status = "filled"

        if executed_shares:
            trades.append({
                "date": day,
                "side": signal,
                "shares": executed_shares,
                "price": sim_price,
                "fee": ZERO,
                "cash_before": cash_before,
                "cash_after": cash,
                "position_before": position_before,
                "position_after": position,
            })

        market_value = position * close
        equity = cash + market_value
        daily.append({
            "date": day,
            "close": close,
            "signal": signal,
            "sim_price": sim_price,
            "requested_shares": requested_shares,
            "executed_shares": executed_shares,
            "status": status,
            "cash_before": cash_before,
            "position_before": position_before,
            "cash": cash,
            "position": position,
            "market_value": market_value,
            "equity": equity,
            "pnl": equity - initial_cash,
        })

    final_equity = daily[-1]["equity"] if daily else initial_cash
    return {
        "trades": trades,
        "daily": daily,
        "summary": {
            "initial_cash": initial_cash,
            "final_cash": cash,
            "final_position": position,
            "final_equity": final_equity,
            "pnl": final_equity - initial_cash,
            "trade_count": len(trades),
        },
    }
