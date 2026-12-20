"""W13 reference signal for chronological, complete daily closing prices."""


def channel_signal(history: list[float], window: int = 5) -> str:
    """Use the last close and the preceding window to return buy, sell or hold.

    history includes today's close. The caller supplies prices in trading-day
    order. This function neither places orders nor checks account positions.
    """
    if type(window) is not int or window < 1:
        raise ValueError("window must be a positive integer")
    if len(history) <= window:
        return "hold"

    today = history[-1]
    previous = history[-(window + 1):-1]
    if today > max(previous):
        return "buy"
    if today < min(previous):
        return "sell"
    return "hold"
