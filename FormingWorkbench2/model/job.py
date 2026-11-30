"""Project serialization (JSON) and deck export/import.

``to_dict``, ``save`` and ``export_deck`` are pure and work on real FreeCAD
objects as well as on ``SimpleNamespace`` stubs. FreeCAD is only imported
(via ``objects``) inside the functions that build document objects.
"""
import json

from FormingWorkbench2.deckio import deck
from FormingWorkbench2.model import objects
from FormingWorkbench2.solver.base import SolverMode

FORMAT = "FormingWorkbench2Job/1"

# (attribute name, default used when the source object lacks it)
_MATERIAL = (("MaterialName", ""), ("EMod", 210000.0), ("Nue", 0.3),
             ("R0", 1.0), ("R45", 1.0), ("R90", 1.0), ("Thickness", 1.0),
             ("FLD0", 0.3), ("HardeningStress", 500.0),
             ("HardeningStrain", 0.2))
_SHEET = (("Length", 500.0), ("Width", 400.0), ("Thickness", 1.0),
          ("DieRadius", 5.0))
_BLANK = (("Diameter", 300.0), ("Thickness", 1.0))
_STEP = (("Operation", "Draw"), ("Depth", 40.0), ("BlankHolderForce", 100.0),
         ("Friction", 0.12), ("DrawbeadForce", 0.0), ("Enabled", True))
_BEAD = (("Shape", "Round"), ("Force", 0.0), ("Height", 0.0))
_SETTINGS = (("Mode", "Explicit"), ("RestartBudget", 10),
             ("MaxIterations", 20), ("MaxEvents", 5000), ("ForceTol", 1e-3),
             ("DispTol", 1e-3), ("EnergyTol", 1e-4), ("StopTime", 1.0),
             ("StopStroke", 0.0), ("CpuLimitS", 0.0),
             ("SensorThinningMax", 0.0), ("DtSafety", 0.9))


def _pick(obj, fields):
    return {name: getattr(obj, name, default) for name, default in fields}


def _apply(obj, values, fields):
    allowed = {name for name, _ in fields}
    for name, value in values.items():
        if name in allowed:
            setattr(obj, name, value)


def to_dict(project):
    """Return a JSON-serializable description of ``project``."""
    return {
        "format": FORMAT,
        "jobName": getattr(project, "JobName", "Job"),
        "material": _pick(project.Material, _MATERIAL),
        "sheet": _pick(project.Sheet, _SHEET),
        "blank": _pick(project.Blank, _BLANK),
        "steps": [_pick(p, _STEP)
                  for p in (getattr(project, "ProcessSteps", None) or [])],
        "drawbeads": [_pick(d, _BEAD)
                      for d in (getattr(project, "Drawbeads", None) or [])],
        "settings": _pick(project.Settings, _SETTINGS),
    }


def from_dict(doc, data):
    """Rebuild the FreeCAD objects described by ``data`` in ``doc``."""
    import FreeCAD  # noqa: F401  (deferred: FreeCAD is optional)
    if data.get("format") != FORMAT:
        raise ValueError("Format de projet inconnu : %r"
                         % data.get("format"))
    project = objects.ensure_project(doc)
    project.JobName = data.get("jobName", "Job")
    _apply(project.Material, data.get("material", {}), _MATERIAL)
    _apply(project.Sheet, data.get("sheet", {}), _SHEET)
    _apply(project.Blank, data.get("blank", {}), _BLANK)
    _apply(project.Settings, data.get("settings", {}), _SETTINGS)
    # Replace (not append to) existing steps and drawbeads.
    for old in list(project.ProcessSteps) + list(project.Drawbeads):
        project.removeObject(old)
        doc.removeObject(old.Name)
    project.ProcessSteps = []
    project.Drawbeads = []
    for kind, link, key, fields in (
            ("ProcessStep", "ProcessSteps", "steps", _STEP),
            ("Drawbead", "Drawbeads", "drawbeads", _BEAD)):
        created = []
        for values in data.get(key, []):
            obj = objects.create(doc, kind)
            _apply(obj, values, fields)
            project.addObject(obj)
            created.append(obj)
        setattr(project, link, created)
    return project


def save(project, path):
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(to_dict(project), handle, indent=2)


def load(doc, path):
    with open(path, encoding="utf-8") as handle:
        return from_dict(doc, json.load(handle))


def export_deck(project, path):
    with open(path, "w", encoding="utf-8") as handle:
        handle.write(deck.write_deck(objects.to_input(project)))


def _input_to_dict(data):
    """Convert a ``SolverInput`` into the ``to_dict`` layout."""
    c = data.controls
    settings = {
        "Mode": ("Implicit" if c.mode == SolverMode.IMPLICIT
                 else "Explicit"),
        "RestartBudget": c.restart_budget,
        "MaxIterations": c.max_iterations,
        "MaxEvents": c.max_events,
        "ForceTol": c.force_tol,
        "DispTol": c.disp_tol,
        "EnergyTol": c.energy_tol,
        "StopTime": c.stop_time,
        "StopStroke": c.stop_stroke,
        "CpuLimitS": c.cpu_limit_s,
        "SensorThinningMax": c.sensor_thinning_max,
        "DtSafety": c.dt_safety,
    }
    return {
        "format": FORMAT,
        "jobName": "Job",
        "material": dict(data.material),
        "sheet": dict(data.sheet),
        "blank": dict(data.blank),
        "steps": [dict(s) for s in data.steps],
        "drawbeads": [dict(d) for d in data.drawbeads],
        "settings": settings,
    }


def import_deck(doc, path):
    with open(path, encoding="utf-8") as handle:
        data = deck.read_deck(handle.read())
    return from_dict(doc, _input_to_dict(data))
