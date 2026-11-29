"""Read saved course outputs into the shared plotting contract, without trading."""

import csv
from datetime import datetime
import hashlib
import json
from pathlib import Path
from zoneinfo import ZoneInfo


def _read_csv(path):
    with path.open(newline="", encoding="utf-8") as stream:
        return list(csv.DictReader(stream))


def load_plot_data(batch_dir, run_dir):
    """Load actual bars, ledger and decision records; leave their values intact."""
    batch_dir, run_dir = Path(batch_dir), Path(run_dir)
    metadata = json.loads((batch_dir / "metadata.json").read_text(encoding="utf-8"))
    summary = json.loads((run_dir / "summary.json").read_text(encoding="utf-8"))
    bars_path = batch_dir / "bars.csv"
    actual_hash = hashlib.sha256(bars_path.read_bytes()).hexdigest()
    expected_hash = summary.get("input_sha256") or summary.get("metadata", {}).get("sha256", {}).get("bars.csv")
    if expected_hash is not None and expected_hash != actual_hash:
        raise ValueError("run input SHA256 differs from the chosen batch")
    calendar_name = summary.get("calendar")
    timezone_name = metadata.get("window", {}).get("timezone")
    if timezone_name is None:
        if calendar_name is None:
            raise ValueError("batch timezone or run calendar is required")
        import pandas_market_calendars as mcal
        timezone_name = str(mcal.get_calendar(calendar_name).tz)
    market_timezone = ZoneInfo(timezone_name)
    bars = []
    for row in _read_csv(bars_path):
        if not {"time", "open", "high", "low", "close"}.issubset(row):
            raise ValueError("bar CSV requires time and open/high/low/close")
        instant = datetime.fromisoformat(row["time"].replace("Z", "+00:00"))
        if instant.tzinfo is None or instant.utcoffset() is None:
            raise ValueError("bar timestamps must include a timezone")
        bars.append({"date": instant.astimezone(market_timezone).date().isoformat(), **row})
    daily = _read_csv(run_dir / "daily.csv")
    trades = _read_csv(run_dir / "trades.csv")
    decision_path = run_dir / "decisions.csv"
    if decision_path.exists():
        decisions = _read_csv(decision_path)
    elif summary.get("strategy") == "sma-cross":
        raise ValueError("SMA plotting requires saved decisions.csv; do not recalculate a decision history")
    else:
        # A monthly run already records its actual signal and execution in daily.
        # No missing explanation or indicator is synthesized here.
        decisions = [dict(row) for row in daily]
    symbol = metadata.get("request", {}).get("symbol", "合成样例")
    parameters = summary.get("parameters", {})
    suffix = f"SMA {parameters['short_window']}/{parameters['long_window']}" if {"short_window", "long_window"}.issubset(parameters) else summary.get("strategy", "回测记录")
    files = {"bars.csv": bars_path, "daily.csv": run_dir / "daily.csv", "trades.csv": run_dir / "trades.csv", "summary.json": run_dir / "summary.json"}
    if decision_path.exists():
        files["decisions.csv"] = decision_path
    meta = {
        **summary, "symbol": symbol, "title": f"{symbol} · {suffix}", "timezone": timezone_name,
        "batch_id": metadata.get("batch_id", batch_dir.name),
        "parameters": parameters,
        "sources": {name: {"path": str(path.resolve()), "sha256": hashlib.sha256(path.read_bytes()).hexdigest()} for name, path in files.items()},
    }
    return {"meta": meta, "bars": bars, "daily": daily, "trades": trades, "decisions": decisions}
