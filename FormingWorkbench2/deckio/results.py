"""Structured results container: HDF5 when h5py exists, JSON otherwise.

``h5py`` is an optional dependency and is only imported inside functions.
"""
import json

_HISTORY_STR = ("phase", "decision")


def _import_h5py():
    try:
        import h5py
        return h5py
    except ImportError:
        return None


def _indicators(out) -> dict:
    d = out.as_dict()
    d.pop("StopReason")
    return d


def write_results(path: str, out) -> str:
    """Write ``out`` to ``path``; return ``"hdf5"`` or ``"json"``."""
    rows = out.history.rows()
    h5py = _import_h5py()
    if h5py is None:
        payload = {"indicators": _indicators(out),
                   "stop_reason": out.stop_reason, "history": rows}
        with open(path, "w", encoding="utf-8") as fh:
            json.dump(payload, fh, indent=2, sort_keys=True)
        return "json"
    with h5py.File(path, "w") as fh:
        grp = fh.create_group("indicators")
        for key, value in _indicators(out).items():
            grp.attrs[key] = float(value)
        fh.attrs["stop_reason"] = out.stop_reason
        hist = fh.create_group("history")
        hist.attrs["columns"] = json.dumps(
            list(rows[0].keys()) if rows else [])
        if rows:
            for col in rows[0]:
                values = [r[col] for r in rows]
                if col in _HISTORY_STR:
                    hist.create_dataset(
                        col, data=values, dtype=h5py.string_dtype("utf-8"))
                elif col in ("index", "sub_index"):
                    hist.create_dataset(col, data=values, dtype="i8")
                else:
                    hist.create_dataset(col, data=values, dtype="f8")
    return "hdf5"


def read_results(path: str) -> dict:
    """Read results written by :func:`write_results` (either format)."""
    with open(path, "rb") as fh:
        magic = fh.read(8)
    if magic == b"\x89HDF\r\n\x1a\n":
        h5py = _import_h5py()
        if h5py is None:
            raise RuntimeError("h5py is required to read HDF5 results")
        with h5py.File(path, "r") as fh:
            indicators = {k: float(v) for k, v in fh["indicators"].attrs.items()}
            stop = fh.attrs["stop_reason"]
            stop = stop.decode("utf-8") if isinstance(stop, bytes) else str(stop)
            hist = fh["history"]
            cols = json.loads(hist.attrs["columns"])
            data = {}
            for c in cols:
                vals = hist[c][()]
                if c in _HISTORY_STR:
                    data[c] = [v.decode("utf-8") if isinstance(v, bytes)
                               else str(v) for v in vals]
                elif c in ("index", "sub_index"):
                    data[c] = [int(v) for v in vals]
                else:
                    data[c] = [float(v) for v in vals]
            n = len(data[cols[0]]) if cols else 0
            rows = [{c: data[c][i] for c in cols} for i in range(n)]
        return {"indicators": indicators, "stop_reason": stop, "history": rows}
    with open(path, "r", encoding="utf-8") as fh:
        return json.load(fh)
