"""Teaching rule: decide a target from prices visible up to the current step.

Inputs are finite closing prices already checked by the data layer.
None means that the observation window is not yet complete; it is not an
instruction to sell. A target is a desired holding, not an additional order.
"""


def decide_targets(closes, window=3, units=200) -> list[int | None]:
    if type(window) is not int or window < 1:
        raise ValueError("window must be a positive integer")
    if type(units) is not int or units < 0:
        raise ValueError("units must be a non-negative integer")

    targets = []
    for index, close in enumerate(closes):
        if index + 1 < window:
            targets.append(None)
            continue
        visible_window = closes[index - window + 1 : index + 1]
        mean = sum(visible_window) / window
        targets.append(units if close > mean else 0)
    return targets
