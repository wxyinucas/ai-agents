"""Monthly date selection and its adapter to the shared accounting engine.

Choose dates from full calendar months first, then check bar availability.
The experiment's rules live here; project/backtest.py only keeps the ledger.
"""

from __future__ import annotations

from calendar import monthrange
from collections import defaultdict
import csv
from datetime import date, datetime
from importlib.metadata import version
import json
from pathlib import Path
import sys
from zoneinfo import ZoneInfo

import pandas_market_calendars as mcal


ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from project.backtest import run_backtest


def _date_label(value):
    if not isinstance(value, str):
        raise ValueError("dates must be YYYY-MM-DD strings")
    try:
        day = date.fromisoformat(value)
    except ValueError:
        raise ValueError("dates must be YYYY-MM-DD strings") from None
    if day.isoformat() != value:
        raise ValueError("dates must be YYYY-MM-DD strings")
    return day


def select_monthly_dates(session_dates, available_dates):
    """Return each month's calendar choices and whether both bars exist.

    session_dates must describe COMPLETE calendar months, not the downloaded
    bar range. Missing buy/sell bars skip the whole cycle without moving dates.
    """
    sessions = [_date_label(label) for label in session_dates]
    if sessions != sorted(set(sessions)):
        raise ValueError("session dates must be unique and strictly increasing")
    available = {_date_label(label) for label in available_dates}
    outside_calendar = available.difference(sessions)
    if outside_calendar:
        raise ValueError(f"bar date is not a calendar session: {min(outside_calendar)}")
    months = defaultdict(list)
    for day in sessions:
        months[day.strftime("%Y-%m")].append(day)

    plans = []
    for month, days in months.items():
        target = days[0].replace(day=15)
        buy_day = days[0]
        sell_day = min(days, key=lambda day: (abs((day - target).days), day))
        reasons = []
        if buy_day not in available:
            reasons.append("missing_buy_bar")
        if sell_day not in available:
            reasons.append("missing_sell_bar")
        if buy_day == sell_day:
            reasons.append("same_day_cycle_not_supported")
        plans.append({
            "month": month,
            "buy_date": buy_day.isoformat(),
            "sell_date": sell_day.isoformat(),
            "status": "skipped" if reasons else "ready",
            "reason": ",".join(reasons),
        })
    return plans


def build_monthly_signals(plans):
    """Only complete cycles generate signals; there is no fallback date."""
    signals = {}
    for plan in plans:
        if plan["status"] == "skipped":
            continue
        if plan["status"] != "ready":
            raise ValueError("unknown monthly plan status")
        buy_day = _date_label(plan["buy_date"])
        sell_day = _date_label(plan["sell_date"])
        if buy_day >= sell_day or (buy_day.year, buy_day.month) != (sell_day.year, sell_day.month):
            raise ValueError("a ready cycle must buy before selling in the same month")
        for day, action in ((buy_day.isoformat(), "buy"), (sell_day.isoformat(), "sell")):
            if day in signals:
                raise ValueError(f"multiple actions on {day}")
            signals[day] = action
    return signals


def calendar_for_months(first_date, last_date, calendar_name):
    """Freeze full-month session labels and the installed calendar version."""
    first = _date_label(first_date).replace(day=1)
    last = _date_label(last_date)
    last = last.replace(day=monthrange(last.year, last.month)[1])
    if first > last:
        raise ValueError("calendar range must be ascending")
    try:
        calendar = mcal.get_calendar(calendar_name)
    except RuntimeError as error:
        raise ValueError(f"unknown calendar: {calendar_name}") from error
    # valid_days gives session LABELS at UTC midnight, not local instants.
    # Converting them to New York time would incorrectly shift the date back.
    labels = calendar.valid_days(first.isoformat(), last.isoformat()).strftime("%Y-%m-%d").tolist()
    return {
        "name": calendar_name,
        "timezone": str(calendar.tz),
        "package": "pandas-market-calendars",
        "version": version("pandas-market-calendars"),
        "start_date": first.isoformat(),
        "end_date": last.isoformat(),
        "session_dates": labels,
    }


def run_monthly_backtest(bars, config, calendar_name="NYSE"):
    """Select monthly signals, then delegate all accounting to run_backtest."""
    if not isinstance(bars, list) or not bars:
        raise ValueError("monthly backtest requires non-empty daily bars")
    # Reuse the engine's input validation without generating any transactions.
    # In particular, do not silently sort or collapse duplicate daily labels.
    run_backtest(bars, {}, config)
    calendar = calendar_for_months(bars[0]["date"], bars[-1]["date"], calendar_name)
    plan = select_monthly_dates(calendar["session_dates"], [row["date"] for row in bars])
    signals = build_monthly_signals(plan)
    return {
        **run_backtest(bars, signals, config),
        "plan": plan,
        "signals": signals,
        "calendar": calendar,
    }


def read_w9_batch(batch_dir, calendar_name):
    """Read W9 bars.csv + metadata.json without contacting a market service.

    Actual bar timestamps are instants, unlike calendar session labels; convert
    these instants to the exchange's timezone before extracting the date.
    """
    batch_dir = Path(batch_dir)
    metadata = json.loads((batch_dir / "metadata.json").read_text(encoding="utf-8"))
    if metadata.get("source") not in ("fixture", "longbridge"):
        raise ValueError("W9 metadata must identify source as fixture or longbridge")
    request = metadata.get("request", {})
    if request.get("period", "day") != "day":
        raise ValueError("monthly Toy expects daily bars")
    try:
        timezone = ZoneInfo(str(mcal.get_calendar(calendar_name).tz))
    except RuntimeError as error:
        raise ValueError(f"unknown calendar: {calendar_name}") from error
    bars = []
    seen = set()
    with (batch_dir / "bars.csv").open(newline="", encoding="utf-8") as stream:
        reader = csv.DictReader(stream)
        if not {"time", "high", "low", "close"}.issubset(reader.fieldnames or []):
            raise ValueError("W9 CSV requires time, high, low and close")
        for row in reader:
            instant = datetime.fromisoformat(row["time"].replace("Z", "+00:00"))
            if instant.tzinfo is None or instant.utcoffset() is None:
                raise ValueError("bar time must include a timezone")
            day = instant.astimezone(timezone).date().isoformat()
            if day in seen:
                raise ValueError(f"multiple bars map to the same trading date: {day}")
            seen.add(day)
            bars.append({"date": day, **{key: row[key] for key in ("high", "low", "close")}})
    return bars, metadata
