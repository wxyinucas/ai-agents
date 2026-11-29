"""An intentionally faulty candidate for the W10 classroom experiment."""


def decide_targets(closes, window=3, units=200) -> list[int | None]:
    if type(window) is not int or window < 1:
        raise ValueError("window must be a positive integer")
    if type(units) is not int or units < 0:
        raise ValueError("units must be a non-negative integer")

    mean = sum(closes) / len(closes) if closes else 0
    targets = []
    for index, close in enumerate(closes):
        if index + 1 < window:
            targets.append(None)
            continue
        targets.append(units if close > mean else 0)
    return targets
