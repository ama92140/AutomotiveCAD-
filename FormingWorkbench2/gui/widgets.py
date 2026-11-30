"""Pure (Qt-free) helpers for the history panel."""

COLUMNS = ["Phase", "Index", "Sous-index", "Residu", "dt", "Decision",
           "Temps"]


def _fmt(value, spec):
    """Format ``value`` with ``spec``; tolerate None (returns "")."""
    if value is None:
        return ""
    return spec % value


def history_rows(history):
    """Format a ``SolverHistory`` into rows of strings (one per event)."""
    rows = []
    for e in history.rows():
        rows.append([
            str(e["phase"]),
            str(e["index"]),
            str(e["sub_index"]),
            _fmt(e["residual"], "%.3e"),
            _fmt(e["dt"], "%.6g"),
            str(e["decision"]),
            _fmt(e["time"], "%.6g"),
        ])
    return rows
