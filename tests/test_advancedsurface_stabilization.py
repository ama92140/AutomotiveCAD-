from __future__ import annotations

import importlib.util
import json
import sys
import types
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]
ADV_DIR = REPO_ROOT / "AdvancedSurface"


class FakeConsole:
    def __init__(self) -> None:
        self.messages: list[tuple[str, str]] = []

    def PrintMessage(self, message: str) -> None:
        self.messages.append(("message", message))

    def PrintWarning(self, message: str) -> None:
        self.messages.append(("warning", message))

    def PrintError(self, message: str) -> None:
        self.messages.append(("error", message))


class FakeVector:
    def __init__(self, x=0.0, y=0.0, z=0.0):
        if hasattr(x, "x"):
            self.x, self.y, self.z = float(x.x), float(x.y), float(x.z)
        elif isinstance(x, (tuple, list)) and len(x) == 3:
            self.x, self.y, self.z = map(float, x)
        else:
            self.x, self.y, self.z = float(x), float(y), float(z)


class FakeBoundBox:
    XMin = YMin = ZMin = 0.0
    XMax = YMax = ZMax = 1.0


class FakeShape:
    def __init__(self, shape_type="Compound", null=False, valid=True, faces=1, edges=1, wires=1, area=1.0, volume=0.0):
        self.ShapeType = shape_type
        self._null = null
        self._valid = valid
        self.Faces = [object()] * faces
        self.Edges = [object()] * edges
        self.Wires = [object()] * wires
        self.Area = area
        self.Volume = volume
        self.BoundBox = FakeBoundBox()

    def isNull(self):
        return self._null

    def isValid(self):
        return self._valid

    def makeOffsetShape(self, distance, tolerance):
        return FakeShape(shape_type="Shell", null=False, valid=True, faces=1, edges=2, wires=1, area=2.0)


class FakePart(types.SimpleNamespace):
    def __init__(self):
        super().__init__()
        self.Shape = lambda: FakeShape(null=True, valid=False, faces=0, edges=0, wires=0, area=0.0)
        self.Compound = lambda shapes: FakeShape(shape_type="Compound", null=False, valid=True, faces=len(shapes), edges=len(shapes), wires=1, area=float(len(shapes)))
        self.makeLoft = lambda wires, solid, ruled, closed: FakeShape(shape_type="Solid" if solid else "Shell", null=False, valid=True, faces=max(1, len(wires)), edges=max(1, len(wires) * 2), wires=len(wires), area=10.0, volume=5.0 if solid else 0.0)
        self.Wire = lambda edges: FakeShape(shape_type="Wire", null=False, valid=True, faces=0, edges=len(edges), wires=1, area=0.0)
        self.makeRuledSurface = lambda w1, w2: FakeShape(shape_type="Face", null=False, valid=True, faces=1, edges=4, wires=1, area=3.0)
        self.makeCircle = lambda radius, center, normal: object()


class FakeDocObject:
    def __init__(self, name: str, type_id: str):
        self.Name = name
        self.Label = name
        self.TypeId = type_id
        self.ViewObject = types.SimpleNamespace(Visibility=False, ShapeColor=None, DisplayMode=None)
        self.Shape = FakeShape(null=True, valid=False, faces=0, edges=0, wires=0, area=0.0)

    def addProperty(self, _ptype, pname, _group, _doc):
        setattr(self, pname, None)


class FakeDocument:
    def __init__(self):
        self.objects: list[FakeDocObject] = []
        self.recompute_count = 0
        self.opened: list[str] = []
        self.commit_count = 0
        self.abort_count = 0

    def addObject(self, type_id: str, name: str):
        obj = FakeDocObject(name, type_id)
        self.objects.append(obj)
        return obj

    def recompute(self):
        self.recompute_count += 1
        for obj in list(self.objects):
            if getattr(obj, "Proxy", None) and hasattr(obj.Proxy, "execute"):
                obj.Proxy.execute(obj)

    def removeObject(self, name: str):
        self.objects = [obj for obj in self.objects if obj.Name != name]

    def openTransaction(self, label: str):
        self.opened.append(label)

    def commitTransaction(self):
        self.commit_count += 1

    def abortTransaction(self):
        self.abort_count += 1


class DummySignal:
    def connect(self, callback):
        self.callback = callback


class DummyWidget:
    def __init__(self, *args, **kwargs):
        self.clicked = DummySignal()
        self.currentIndexChanged = DummySignal()
        self.currentRowChanged = DummySignal()
        self.idClicked = DummySignal()
        self._text = ""
        self._items = []
        self._current = -1
        self._value = 0
        self._checked = False

    def setWindowTitle(self, *_args):
        pass

    def setWordWrap(self, *_args):
        pass

    def setStyleSheet(self, *_args):
        pass

    def addWidget(self, *_args):
        pass

    def addLayout(self, *_args):
        pass

    def addRow(self, *_args):
        pass

    def setAlternatingRowColors(self, *_args):
        pass

    def setToolTip(self, *_args):
        pass

    def setEnabled(self, *_args):
        pass

    def setReadOnly(self, *_args):
        pass

    def setPlaceholderText(self, *_args):
        pass

    def setFixedWidth(self, *_args):
        pass

    def setRange(self, *_args):
        pass

    def setSuffix(self, *_args):
        pass

    def setDecimals(self, *_args):
        pass

    def setSingleStep(self, *_args):
        pass

    def setContentsMargins(self, *_args):
        pass

    def addItems(self, items):
        self._items.extend(items)
        if self._current < 0 and self._items:
            self._current = 0

    def addItem(self, item):
        self._items.append(item)

    def clear(self):
        self._items = []
        self._current = -1

    def count(self):
        return len(self._items)

    def currentRow(self):
        return self._current

    def setCurrentRow(self, row):
        self._current = row

    def takeItem(self, row):
        return self._items.pop(row)

    def insertItem(self, row, item):
        self._items.insert(row, item)

    def item(self, row):
        return self._items[row]

    def setText(self, text):
        self._text = text

    def text(self):
        return self._text

    def setChecked(self, value):
        self._checked = bool(value)

    def isChecked(self):
        return self._checked

    def setValue(self, value):
        self._value = value

    def value(self):
        return self._value

    def currentText(self):
        if 0 <= self._current < len(self._items):
            return str(self._items[self._current])
        return ""

    def setCurrentIndex(self, index):
        self._current = index

    def findText(self, text):
        try:
            return self._items.index(text)
        except ValueError:
            return -1


class DummyListItem:
    def __init__(self, text=""):
        self.text_value = text

    def setForeground(self, *_args):
        pass

    def setText(self, value):
        self.text_value = value


def make_qt_modules():
    widgets = types.SimpleNamespace(
        QWidget=DummyWidget,
        QVBoxLayout=DummyWidget,
        QHBoxLayout=DummyWidget,
        QFormLayout=DummyWidget,
        QGroupBox=DummyWidget,
        QLabel=DummyWidget,
        QListWidget=DummyWidget,
        QListWidgetItem=DummyListItem,
        QPushButton=DummyWidget,
        QCheckBox=DummyWidget,
        QComboBox=DummyWidget,
        QSpinBox=DummyWidget,
        QDoubleSpinBox=DummyWidget,
        QStackedWidget=DummyWidget,
        QDialogButtonBox=types.SimpleNamespace(Ok=1, Cancel=2),
        QButtonGroup=DummyWidget,
        QRadioButton=DummyWidget,
        QLineEdit=DummyWidget,
    )
    qtgui = types.SimpleNamespace(QColor=lambda *_args, **_kwargs: None)
    qtcore = types.SimpleNamespace()
    return widgets, qtgui, qtcore


@pytest.fixture(autouse=True)
def _restore_repo_modules():
    """load_module() stores modules built against a fake FreeCAD in sys.modules; without cleanup the
    next real-FreeCAD test (e.g. a document reopened by name) would run that fake-bound copy."""
    before = dict(sys.modules)
    yield
    root = str(REPO_ROOT.resolve()).lower()
    for name, mod in list(sys.modules.items()):
        if before.get(name) is mod:
            continue
        origin = (getattr(mod, "__file__", None) or "").lower()
        if origin.startswith(root):
            if name in before:
                sys.modules[name] = before[name]
            else:
                del sys.modules[name]


def load_module(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, str(path))
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


def setup_env(monkeypatch):
    console = FakeConsole()
    doc = FakeDocument()
    app = types.SimpleNamespace(Console=console, ActiveDocument=doc, GuiUp=True, Vector=FakeVector, getResourceDir=lambda: str(REPO_ROOT))
    gui = types.SimpleNamespace(
        _commands={},
        Workbench=type("Workbench", (), {"appendToolbar": lambda *a, **k: None, "appendMenu": lambda *a, **k: None, "appendContextMenu": lambda *a, **k: None}),
        ActiveDocument=types.SimpleNamespace(setEdit=lambda *a, **k: None, resetEdit=lambda *a, **k: None),
        Control=types.SimpleNamespace(showDialog=lambda *a, **k: None, closeDialog=lambda *a, **k: None),
        Selection=types.SimpleNamespace(getSelectionEx=lambda: [], clearSelection=lambda: None, addSelection=lambda *a, **k: None),
        addCommand=lambda name, obj: gui._commands.setdefault(name, obj),
        addWorkbench=lambda obj: None,
        SendMsgToActiveView=lambda *a, **k: None,
        updateLocale=lambda: None,
    )
    part = FakePart()
    qtwidgets, qtgui, qtcore = make_qt_modules()
    monkeypatch.setitem(sys.modules, "FreeCAD", app)
    monkeypatch.setitem(sys.modules, "FreeCADGui", gui)
    monkeypatch.setitem(sys.modules, "Part", part)
    monkeypatch.setitem(sys.modules, "PySide2", types.SimpleNamespace(QtWidgets=qtwidgets, QtGui=qtgui, QtCore=qtcore))
    monkeypatch.setitem(sys.modules, "PySide", types.SimpleNamespace(QtGui=qtwidgets, QtCore=qtcore))
    if str(ADV_DIR) not in sys.path:
        sys.path.insert(0, str(ADV_DIR))
    return app, gui, console, doc


def test_module_imports_and_command_registration(monkeypatch):
    _app, gui, _console, _doc = setup_env(monkeypatch)
    commands = load_module("AdvancedSurfaceCommands_test", ADV_DIR / "AdvancedSurfaceCommands.py")
    load_module("TaskPanelConstructionPoint", ADV_DIR / "TaskPanelConstructionPoint.py")
    load_module("TaskPanelConstructionLine", ADV_DIR / "TaskPanelConstructionLine.py")
    commands.register_commands()
    commands.register_commands()
    assert set(gui._commands) == {
        "AdvancedSurface_Loft",
        "AdvancedSurface_Sweep",
        "AdvancedSurface_Fill",
        "AdvancedSurface_ThroughCurves",
        "AdvancedSurface_Offset",
        "AdvancedSurface_Blend",
        "AdvancedSurface_ConstructionPoint",
        "AdvancedSurface_ConstructionLine",
    } | set(commands.FEATURE_COMMAND_NAMES) | set(commands.GROUP_COMMAND_NAMES)


def test_creation_property_persistence_and_recompute(monkeypatch):
    _app, _gui, _console, doc = setup_env(monkeypatch)
    loft = load_module("AdvancedSurfaceFeatures", ADV_DIR / "AdvancedSurfaceFeatures.py")
    sweep = load_module("SweepFeature", ADV_DIR / "SweepFeature.py")
    fill = load_module("FillFeature", ADV_DIR / "FillFeature.py")
    through = load_module("ThroughCurvesFeature", ADV_DIR / "ThroughCurvesFeature.py")
    offset = load_module("OffsetSurfaceFeature", ADV_DIR / "OffsetSurfaceFeature.py")
    blend = load_module("BlendSurfaceFeature", ADV_DIR / "BlendSurfaceFeature.py")

    created = [
        loft.make_loft_object(doc),
        sweep.make_sweep_object(doc),
        fill.make_fill_object(doc),
        through.make_through_curves_object(doc),
        offset.make_offset_surface_object(doc),
        blend.make_blend_surface_object(doc),
    ]
    assert len(created) == 6
    created[0].Solid = True
    created[1].SweepMode = "Explicite — Standard"
    created[4].Distance = 25.0
    created[5].Tension = 0.75
    doc.recompute()
    assert doc.recompute_count >= 7
    for obj in [created[0], created[1], created[4], created[5]]:
        assert hasattr(obj, "ValidationStatusJson")
    status = json.loads(created[0].ValidationStatusJson)
    assert "non_null_shape" in status


def test_controlled_missing_input_errors_and_validation(monkeypatch):
    _app, _gui, _console, doc = setup_env(monkeypatch)
    loft = load_module("AdvancedSurfaceFeatures_missing", ADV_DIR / "AdvancedSurfaceFeatures.py")
    offset = load_module("OffsetSurfaceFeature_missing", ADV_DIR / "OffsetSurfaceFeature.py")
    obj_loft = loft.make_loft_object(doc)
    obj_offset = offset.make_offset_surface_object(doc)
    loft.LoftProxy(obj_loft).execute(obj_loft)
    offset.OffsetSurfaceProxy(obj_offset).execute(obj_offset)
    assert obj_loft.OperationSuccess is False
    assert obj_offset.OperationSuccess is False
    assert json.loads(obj_loft.ValidationStatusJson)["non_null_shape"] is False


def test_task_panel_cancel_aborts_transaction_and_cleans_object(monkeypatch):
    app, _gui, _console, doc = setup_env(monkeypatch)
    loft = load_module("AdvancedSurfaceFeatures_cancel", ADV_DIR / "AdvancedSurfaceFeatures.py")
    panel_module = load_module("TaskPanelLoft", ADV_DIR / "TaskPanelLoft.py")
    obj = loft.make_loft_object(doc)
    app.ActiveDocument = doc
    panel = panel_module.TaskPanelLoft(obj)
    assert doc.opened
    panel.reject()
    assert doc.abort_count >= 1
    assert all(existing.Name != obj.Name for existing in doc.objects)


def test_construction_commands_do_not_block_without_automotive(monkeypatch):
    _app, gui, console, _doc = setup_env(monkeypatch)
    load_module("TaskPanelConstructionPoint", ADV_DIR / "TaskPanelConstructionPoint.py")
    load_module("TaskPanelConstructionLine", ADV_DIR / "TaskPanelConstructionLine.py")
    commands = load_module("AdvancedSurfaceCommands_auto", ADV_DIR / "AdvancedSurfaceCommands.py")
    commands.register_commands()
    gui._commands["AdvancedSurface_ConstructionPoint"].Activated()
    gui._commands["AdvancedSurface_ConstructionLine"].Activated()
    assert any("dépendance Automotive absente" in message for kind, message in console.messages if kind == "warning")
