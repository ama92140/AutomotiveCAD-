"""FeaturePython document objects and the headless ``to_input`` bridge.

FreeCAD is imported lazily (inside ``create`` / ``ensure_project``) so this
module can be imported, and ``to_input`` run, without FreeCAD installed.
"""
from FormingWorkbench2.solver.base import (
    SolverControls, SolverInput, SolverMode)

# FormingType constants (all v2-prefixed), readable without FreeCAD.
FORMING_TYPES = {
    "Project": "Forming2Project",
    "Material": "Forming2Material",
    "Sheet": "Forming2Sheet",
    "Blank": "Forming2Blank",
    "Tool": "Forming2Tool",
    "ProcessStep": "Forming2ProcessStep",
    "Drawbead": "Forming2Drawbead",
    "SolverResult": "Forming2SolverResult",
    "SolverSettings": "Forming2SolverSettings",
}


def _add(obj, ptype, name, group, doc, value=None):
    obj.addProperty(ptype, name, group, doc)
    if value is not None:
        setattr(obj, name, value)


def _add_enum(obj, name, group, doc, values, default=None):
    obj.addProperty("App::PropertyEnumeration", name, group, doc)
    setattr(obj, name, list(values))
    setattr(obj, name, default if default is not None else values[0])


class FormingObject:
    """Base proxy: stores the FormingType tag on the document object."""

    def __init__(self, obj, type_name):
        obj.addProperty("App::PropertyString", "FormingType", "Base",
                        "Forming object type")
        obj.FormingType = type_name
        obj.Proxy = self

    def onDocumentRestored(self, obj):
        pass

    def execute(self, obj):
        pass


class FormingProject(FormingObject):
    def __init__(self, obj):
        super().__init__(obj, FORMING_TYPES["Project"])
        _add(obj, "App::PropertyString", "JobName", "Project", "Job name",
             "Job")
        for name in ("Sheet", "Blank", "Material", "Result", "Settings"):
            _add(obj, "App::PropertyLink", name, "Project", name)
        for name in ("Tools", "ProcessSteps", "Drawbeads"):
            _add(obj, "App::PropertyLinkList", name, "Project", name)


class Material(FormingObject):
    def __init__(self, obj):
        super().__init__(obj, FORMING_TYPES["Material"])
        _add(obj, "App::PropertyString", "MaterialName", "Material",
             "Name", "DC04")
        for name, val in (("EMod", 210000.0), ("Nue", 0.3), ("R0", 1.0),
                          ("R45", 1.0), ("R90", 1.0), ("Thickness", 1.0),
                          ("FLD0", 0.3), ("HardeningStress", 500.0),
                          ("HardeningStrain", 0.2)):
            _add(obj, "App::PropertyFloat", name, "Material", name, val)


class Sheet(FormingObject):
    def __init__(self, obj):
        super().__init__(obj, FORMING_TYPES["Sheet"])
        for name, val in (("Length", 500.0), ("Width", 400.0),
                          ("Thickness", 1.0), ("DieRadius", 5.0)):
            _add(obj, "App::PropertyFloat", name, "Sheet", name, val)


class Blank(FormingObject):
    def __init__(self, obj):
        super().__init__(obj, FORMING_TYPES["Blank"])
        _add(obj, "App::PropertyFloat", "Diameter", "Blank", "Diameter",
             300.0)
        _add(obj, "App::PropertyFloat", "Thickness", "Blank", "Thickness",
             1.0)


class Tool(FormingObject):
    KINDS = ["Die", "Punch", "BlankHolder", "TrimDie", "FlangeDie"]

    def __init__(self, obj):
        super().__init__(obj, FORMING_TYPES["Tool"])
        _add_enum(obj, "Kind", "Tool", "Tool kind", self.KINDS)
        _add(obj, "App::PropertyFloat", "Diameter", "Tool", "Diameter", 0.0)
        _add(obj, "App::PropertyFloat", "Depth", "Tool", "Depth", 0.0)


class ProcessStep(FormingObject):
    OPERATIONS = ["Draw", "Redraw", "Trim", "Flange", "Pierce",
                  "Calibrate", "PostSolve"]

    def __init__(self, obj):
        super().__init__(obj, FORMING_TYPES["ProcessStep"])
        _add_enum(obj, "Operation", "Step", "Operation", self.OPERATIONS)
        for name, val in (("Depth", 40.0), ("BlankHolderForce", 100.0),
                          ("Friction", 0.12), ("DrawbeadForce", 0.0)):
            _add(obj, "App::PropertyFloat", name, "Step", name, val)
        _add(obj, "App::PropertyBool", "Enabled", "Step", "Enabled", True)


class Drawbead(FormingObject):
    SHAPES = ["Round", "Rectangular", "Step"]

    def __init__(self, obj):
        super().__init__(obj, FORMING_TYPES["Drawbead"])
        _add_enum(obj, "Shape", "Drawbead", "Shape", self.SHAPES)
        _add(obj, "App::PropertyFloat", "Force", "Drawbead", "Force", 0.0)
        _add(obj, "App::PropertyFloat", "Height", "Drawbead", "Height", 0.0)


class SolverResult(FormingObject):
    # PascalCase names match SolverOutput.as_dict keys.
    def __init__(self, obj):
        super().__init__(obj, FORMING_TYPES["SolverResult"])
        for name in ("MajorStrain", "MinorStrain", "ThinningPercent",
                     "FLD0", "SafetyMargin", "DrawRatio"):
            _add(obj, "App::PropertyFloat", name, "Result", name, 0.0)
        _add(obj, "App::PropertyString", "StopReason", "Result",
             "Stop reason", "")
        _add(obj, "App::PropertyString", "Summary", "Result", "Summary", "")


def _settings_defaults():
    """Return (int_props, float_props) derived from ``SolverControls()``."""
    c = SolverControls(mode=SolverMode.EXPLICIT)
    ints = (("RestartBudget", c.restart_budget),
            ("MaxIterations", c.max_iterations),
            ("MaxEvents", c.max_events))
    floats = (("ForceTol", c.force_tol), ("DispTol", c.disp_tol),
              ("EnergyTol", c.energy_tol), ("StopTime", c.stop_time),
              ("StopStroke", c.stop_stroke), ("CpuLimitS", c.cpu_limit_s),
              ("SensorThinningMax", c.sensor_thinning_max),
              ("DtSafety", c.dt_safety))
    return ints, floats


SETTINGS_INT_DEFAULTS, SETTINGS_FLOAT_DEFAULTS = _settings_defaults()


class SolverSettings(FormingObject):
    MODES = ["Explicit", "Implicit"]

    def __init__(self, obj):
        super().__init__(obj, FORMING_TYPES["SolverSettings"])
        _add_enum(obj, "Mode", "Solver", "Solver mode", self.MODES)
        for name, val in SETTINGS_INT_DEFAULTS:
            _add(obj, "App::PropertyInteger", name, "Solver", name, val)
        for name, val in SETTINGS_FLOAT_DEFAULTS:
            _add(obj, "App::PropertyFloat", name, "Solver", name, val)


_FACTORIES = {
    "Project": ("App::DocumentObjectGroupPython", FormingProject),
    "Material": ("App::FeaturePython", Material),
    "Sheet": ("App::FeaturePython", Sheet),
    "Blank": ("App::FeaturePython", Blank),
    "Tool": ("App::FeaturePython", Tool),
    "ProcessStep": ("App::FeaturePython", ProcessStep),
    "Drawbead": ("App::FeaturePython", Drawbead),
    "SolverResult": ("App::FeaturePython", SolverResult),
    "SolverSettings": ("App::FeaturePython", SolverSettings),
}


def create(doc, kind, name=None):
    """Create a forming object of ``kind`` in ``doc``."""
    import FreeCAD  # noqa: F401  (deferred: FreeCAD is optional)
    fc_type, proxy_cls = _FACTORIES[kind]
    obj = doc.addObject(fc_type, name or kind)
    proxy_cls(obj)
    return obj


def ensure_project(doc=None):
    """Return the document's project, creating it with defaults if absent."""
    import FreeCAD as App
    doc = doc or App.ActiveDocument or App.newDocument("Forming")
    for obj in doc.Objects:
        if getattr(obj, "FormingType", None) == FORMING_TYPES["Project"]:
            return obj
    project = create(doc, "Project")
    for kind in ("Sheet", "Blank", "Material", "SolverSettings"):
        child = create(doc, kind)
        link = "Settings" if kind == "SolverSettings" else kind
        setattr(project, link, child)
        project.addObject(child)
    result = create(doc, "SolverResult")
    project.Result = result
    project.addObject(result)
    return project


def to_input(project):
    """Build a ``SolverInput`` from a project (real object or stub)."""
    m = project.Material
    s = project.Sheet
    b = project.Blank
    st = project.Settings
    steps = [{
        "Operation": p.Operation,
        "Depth": p.Depth,
        "BlankHolderForce": getattr(p, "BlankHolderForce", 0.0),
        "Friction": getattr(p, "Friction", 0.0),
        "DrawbeadForce": getattr(p, "DrawbeadForce", 0.0),
        "Enabled": getattr(p, "Enabled", True),
    } for p in (getattr(project, "ProcessSteps", None) or [])]
    drawbeads = [{"Force": d.Force}
                 for d in (getattr(project, "Drawbeads", None) or [])]
    defaults = SolverControls(mode=SolverMode.EXPLICIT)
    mode = (SolverMode.IMPLICIT
            if getattr(st, "Mode", "Explicit") == "Implicit"
            else SolverMode.EXPLICIT)

    def opt(attr, default):
        return getattr(st, attr, default)

    controls = SolverControls(
        mode=mode,
        restart_budget=opt("RestartBudget", defaults.restart_budget),
        max_iterations=opt("MaxIterations", defaults.max_iterations),
        force_tol=opt("ForceTol", defaults.force_tol),
        disp_tol=opt("DispTol", defaults.disp_tol),
        energy_tol=opt("EnergyTol", defaults.energy_tol),
        stop_time=opt("StopTime", defaults.stop_time),
        stop_stroke=opt("StopStroke", defaults.stop_stroke),
        cpu_limit_s=opt("CpuLimitS", defaults.cpu_limit_s),
        sensor_thinning_max=opt("SensorThinningMax",
                                defaults.sensor_thinning_max),
        dt_safety=opt("DtSafety", defaults.dt_safety),
        max_events=opt("MaxEvents", defaults.max_events),
    )
    return SolverInput(
        material={"MaterialName": getattr(m, "MaterialName", ""),
                  "FLD0": m.FLD0, "Thickness": m.Thickness},
        sheet={"Length": s.Length, "Width": s.Width},
        blank={"Diameter": b.Diameter, "Thickness": b.Thickness},
        tools=[], steps=steps, drawbeads=drawbeads, controls=controls)
