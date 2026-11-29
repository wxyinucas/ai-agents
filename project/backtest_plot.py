"""Render recorded backtest data as a standalone, offline Plotly report."""

import json
from pathlib import Path

from plotly.offline import get_plotlyjs

from project.plot_data import prepare_plot_data


def report_html(payload):
    """Validate and display records; never call a strategy or accounting engine."""
    data = prepare_plot_data(payload)
    serialized = json.dumps(data, ensure_ascii=False, allow_nan=False)
    # Keep embedded data inside its JSON script element, including custom labels.
    serialized = serialized.replace("<", "\\u003c").replace(">", "\\u003e").replace("&", "\\u0026")
    template = (Path(__file__).parent / "templates/backtest-report.html").read_text(encoding="utf-8")
    return template.replace("__PLOT_DATA__", serialized).replace("__PLOTLY_JS__", get_plotlyjs())


def write_report(payload, output_dir, *, overwrite=False):
    """Write only the two derived report files; preserve all input records."""
    output_dir = Path(output_dir)
    destinations = [output_dir / "report.html", output_dir / "plot-data.json"]
    if not overwrite and any(path.exists() for path in destinations):
        raise ValueError("report already exists; choose --out or use --overwrite")
    data = prepare_plot_data(payload)
    html = report_html(data)
    output_dir.mkdir(parents=True, exist_ok=True)
    destinations[0].write_text(html, encoding="utf-8")
    destinations[1].write_text(json.dumps(data, ensure_ascii=False, allow_nan=False, indent=2) + "\n", encoding="utf-8")
    return destinations[0]
