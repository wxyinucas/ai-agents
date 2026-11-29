"""Deliberate error: always choose a sell date on or before the fifteenth."""

from monthly_toy import select_monthly_dates as correct_selector


def select_monthly_dates(session_dates, available_dates):
    plans = correct_selector(session_dates, available_dates)
    available = set(available_dates)
    for plan in plans:
        earlier = [day for day in session_dates if day.startswith(plan["month"]) and int(day[-2:]) <= 15]
        if not earlier:
            continue
        plan["sell_date"] = max(earlier)
        missing = plan["buy_date"] not in available or plan["sell_date"] not in available
        same_day = plan["buy_date"] == plan["sell_date"]
        plan["status"] = "skipped" if missing or same_day else "ready"
        plan["reason"] = "missing_bar_or_same_day" if missing or same_day else ""
    return plans
