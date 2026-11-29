"""Validate saved backtest records for display without rerunning a strategy."""

from copy import deepcopy
from datetime import date, timedelta
from decimal import Decimal, InvalidOperation
import math


INTEGER_FIELDS = {"position", "position_before", "position_after", "shares", "requested_shares", "executed_shares", "short_window", "long_window"}
BOOLEAN_FIELDS = {"ready", "cross_up", "cross_down"}
OPTIONAL_MEANS = {"short_ma", "long_ma", "prev_short_ma", "prev_long_ma"}
NUMBER_FIELDS = {
    "open", "high", "low", "close", "price", "fee", "sim_price", "cash", "cash_before", "cash_after",
    "market_value", "equity", "pnl", "volume", "turnover", *INTEGER_FIELDS, *OPTIONAL_MEANS,
}


def _number(value, name):
    if isinstance(value, bool):
        raise ValueError(f"{name} must be a finite number")
    try:
        number = Decimal(str(value))
    except (InvalidOperation, ValueError, TypeError):
        raise ValueError(f"{name} must be a finite number") from None
    if not number.is_finite():
        raise ValueError(f"{name} must be a finite number")
    return number


def _day(value):
    try:
        parsed = date.fromisoformat(value)
    except (ValueError, TypeError):
        raise ValueError("dates must be YYYY-MM-DD labels") from None
    if parsed.isoformat() != value:
        raise ValueError("dates must be YYYY-MM-DD labels")
    return parsed


def _json_copy(value):
    if isinstance(value, Decimal):
        return str(value)
    if isinstance(value, dict):
        return {key: _json_copy(item) for key, item in value.items()}
    if isinstance(value, list):
        return [_json_copy(item) for item in value]
    if isinstance(value, float) and not math.isfinite(value):
        raise ValueError("plot data cannot contain non-finite numbers")
    return deepcopy(value)


def _rows(rows, label, required):
    if not isinstance(rows, list):
        raise ValueError(f"{label} must be a list")
    previous = None
    normalized = []
    for source in rows:
        if not isinstance(source, dict) or not required.issubset(source):
            raise ValueError(f"{label} record requires: {', '.join(sorted(required))}")
        row = _json_copy(source)
        day = _day(row["date"])
        if previous is not None and day <= previous:
            raise ValueError(f"{label} dates must be unique and strictly increasing")
        previous = day
        for field, value in list(row.items()):
            if field in OPTIONAL_MEANS and value in (None, ""):
                row[field] = None
            elif field in BOOLEAN_FIELDS:
                if type(value) is bool:
                    continue
                if value not in ("True", "False", "true", "false"):
                    raise ValueError(f"{label}.{field} must be a boolean")
                row[field] = value.lower() == "true"
            elif field in NUMBER_FIELDS:
                number = _number(value, f"{label}.{field}")
                if field in INTEGER_FIELDS:
                    if number != number.to_integral_value() or number < 0:
                        raise ValueError(f"{label}.{field} must be a non-negative integer")
                    row[field] = int(number)
        normalized.append(row)
    return normalized


def aggregate_weekly_bars(bars):
    """Aggregate full input weeks; keep each selected original price value."""
    rows = _rows(bars, "bars", {"date", "open", "high", "low", "close"})
    result = []
    week = None
    for row in rows:
        low, high, opening, close = (_number(row[key], key) for key in ("low", "high", "open", "close"))
        if not (0 < low <= opening <= high and low <= close <= high):
            raise ValueError(f"invalid OHLC bounds on {row['date']}")
        day = _day(row["date"])
        monday = day - timedelta(days=day.weekday())
        if monday != week:
            result.append({
                "date": row["date"], "start_date": row["date"], "end_date": row["date"],
                "dates": [row["date"]], "open": row["open"], "high": row["high"],
                "low": row["low"], "close": row["close"],
            })
            week = monday
        else:
            current = result[-1]
            current["end_date"] = row["date"]
            current["dates"].append(row["date"])
            current["high"] = max((current["high"], row["high"]), key=lambda value: _number(value, "high"))
            current["low"] = min((current["low"], row["low"]), key=lambda value: _number(value, "low"))
            current["close"] = row["close"]
    return result


def prepare_plot_data(payload):
    """Return a validated display copy and preaggregated weekly candles.

    Decimal strings remain strings. Checks compare saved records; they never
    generate a new mean, signal, fill, cash balance or explanation.
    """
    if not isinstance(payload, dict) or not {"meta", "bars", "daily", "trades", "decisions"}.issubset(payload):
        raise ValueError("plot data requires meta, bars, daily, trades and decisions")
    result = _json_copy(payload)
    meta = result["meta"]
    if not isinstance(meta, dict):
        raise ValueError("meta must be a mapping")
    initial = _number(meta.get("initial_cash", meta.get("config", {}).get("initial_cash")), "initial_cash")
    bars = _rows(result["bars"], "bars", {"date", "open", "high", "low", "close"})
    if not bars:
        raise ValueError("plot data requires at least one bar")
    daily = _rows(result["daily"], "daily", {"date", "close", "cash", "position", "market_value", "equity", "pnl"})
    decisions = _rows(result["decisions"], "decisions", {"date"})
    trades = _rows(result["trades"], "trades", {"date", "side", "shares", "price", "fee", "cash_before", "cash_after", "position_before", "position_after"})
    dates = [row["date"] for row in bars]
    if [row["date"] for row in daily] != dates or [row["date"] for row in decisions] != dates:
        raise ValueError("bars, daily and decisions must have the same ordered dates")
    by_trade = {row["date"]: row for row in trades}
    if not set(by_trade).issubset(dates):
        raise ValueError("trade date has no corresponding daily bar")
    previous_cash, previous_position = initial, 0
    for bar, ledger, decision in zip(bars, daily, decisions):
        low, high, opening, close = (_number(bar[key], key) for key in ("low", "high", "open", "close"))
        if not (0 < low <= opening <= high and low <= close <= high):
            raise ValueError(f"invalid OHLC bounds on {bar['date']}")
        cash, position = _number(ledger["cash"], "cash"), ledger["position"]
        equity, market_value, pnl = (_number(ledger[key], key) for key in ("equity", "market_value", "pnl"))
        if _number(ledger["close"], "daily.close") != close or market_value != position * close or equity != cash + market_value or pnl != equity - initial:
            raise ValueError(f"inconsistent daily account values on {bar['date']}")
        for field, expected in (("cash_before", previous_cash), ("position_before", previous_position)):
            if field in ledger and _number(ledger[field], field) != expected:
                raise ValueError(f"daily {field} does not match preceding state on {bar['date']}")
        for field in set(decision).intersection(ledger):
            actual, expected = decision[field], ledger[field]
            equal = _number(actual, field) == _number(expected, field) if field in NUMBER_FIELDS else actual == expected
            if not equal:
                raise ValueError(f"decision and daily {field} differ on {bar['date']}")
        trade = by_trade.get(bar["date"])
        if trade is None:
            if cash != previous_cash or position != previous_position or ledger.get("executed_shares", 0) != 0:
                raise ValueError(f"account changed without a recorded trade on {bar['date']}")
        else:
            if trade["side"] not in ("buy", "sell") or trade["shares"] <= 0 or _number(trade["price"], "price") <= 0 or _number(trade["fee"], "fee") < 0:
                raise ValueError(f"invalid trade on {bar['date']}")
            states = (trade["cash_before"], trade["cash_after"], trade["position_before"], trade["position_after"])
            if [_number(value, "trade state") for value in states] != [previous_cash, cash, Decimal(previous_position), Decimal(position)]:
                raise ValueError(f"trade and daily account states differ on {bar['date']}")
            direction = 1 if trade["side"] == "buy" else -1
            if position - previous_position != direction * trade["shares"]:
                raise ValueError(f"trade shares do not match position change on {bar['date']}")
            if cash != previous_cash - direction * trade["shares"] * _number(trade["price"], "price") - _number(trade["fee"], "fee"):
                raise ValueError(f"trade amount does not match cash change on {bar['date']}")
            if "executed_shares" in ledger and ledger["executed_shares"] != trade["shares"]:
                raise ValueError(f"trade and daily executed shares differ on {bar['date']}")
            if "signal" in ledger and ledger["signal"] != trade["side"]:
                raise ValueError(f"trade direction differs from the recorded signal on {bar['date']}")
            if "sim_price" in ledger and _number(ledger["sim_price"], "sim_price") != _number(trade["price"], "price"):
                raise ValueError(f"trade price differs from recorded simulation price on {bar['date']}")
        previous_cash, previous_position = cash, position
    last = daily[-1]
    for name, value in {"final_cash": last["cash"], "final_position": last["position"], "final_equity": last["equity"], "pnl": last["pnl"], "trade_count": len(trades)}.items():
        if name in meta and _number(meta[name], name) != _number(value, name):
            raise ValueError(f"summary {name} differs from saved records")
    result.update(bars=bars, daily=daily, trades=trades, decisions=decisions, weekly_bars=aggregate_weekly_bars(bars))
    return result
