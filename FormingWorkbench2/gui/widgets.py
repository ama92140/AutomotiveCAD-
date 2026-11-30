"""Pure (Qt-free) helpers for the history panel."""

COLUMNS = ["Phase", "Index", "Sous-index", "Residu", "dt", "Decision",
           "Temps"]


def history_rows(history):
    """Format a ``SolverHistory`` into rows of strings (one per event)."""
    rows = []
    for e in history.rows():
        rows.append([
            str(e["phase"]),
            str(e["index"]),
            str(e["sub_index"]),
            "%.3e" % e["residual"],
            "%.6g" % e["dt"],
            str(e["decision"]),
            "%.6g" % e["time"],
        ])
    return rows
