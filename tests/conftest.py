from __future__ import annotations

import importlib.util
import sys
import types
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]

# Socle commun (étape 2) : AutomotiveCore/ contient le package automotive_core.
_CORE_LIB = REPO_ROOT / "AutomotiveCore"
if _CORE_LIB.is_dir() and str(_CORE_LIB) not in sys.path:
    sys.path.insert(0, str(_CORE_LIB))


class FakeConsole:
    def __init__(self) -> None:
        self.messages: list[tuple[str, str]] = []

    def PrintMessage(self, message: str) -> None:
        self.messages.append(("message", message))

    def PrintWarning(self, message: str) -> None:
        self.messages.append(("warning", message))

    def PrintError(self, message: str) -> None:
        self.messages.append(("error", message))

    def PrintLog(self, message: str) -> None:
        self.messages.append(("log", message))


class FakeWorkbench:
    def appendMenu(self, *args, **kwargs) -> None:
        return None

    def appendToolbar(self, *args, **kwargs) -> None:
        return None

    def appendContextMenu(self, *args, **kwargs) -> None:
        return None


class FakeGuiModule(types.SimpleNamespace):
    def __init__(self) -> None:
        super().__init__()
        self._commands: dict[str, object] = {}
        self._workbenches: list[object] = []
        self.Workbench = FakeWorkbench
        self.ActiveDocument = types.SimpleNamespace(setEdit=lambda *a, **k: None)
        self.Control = types.SimpleNamespace(showDialog=lambda *a, **k: None)
        self.Selection = types.SimpleNamespace(
            clearSelection=lambda: None,
            addSelection=lambda *a, **k: None,
        )

    def addCommand(self, name: str, obj: object) -> None:
        self._commands[name] = obj

    def addWorkbench(self, obj: object) -> None:
        self._workbenches.append(obj)

    def updateLocale(self) -> None:
        return None

    def getMainWindow(self):
        return types.SimpleNamespace(findChildren=lambda *a, **k: [])

    def SendMsgToActiveView(self, *args, **kwargs) -> None:
        return None


class FakeAppModule(types.SimpleNamespace):
    def __init__(self, console: FakeConsole) -> None:
        super().__init__()
        self.Console = console
        self.ActiveDocument = None
        self.GuiUp = True

    def getResourceDir(self) -> str:
        return str(REPO_ROOT)


imported_workbench_modules: set[str] = set()


@pytest.fixture()
def freecad_testbed(monkeypatch):
    console = FakeConsole()
    app = FakeAppModule(console)
    gui = FakeGuiModule()

    monkeypatch.setitem(sys.modules, "FreeCAD", app)
    monkeypatch.setitem(sys.modules, "FreeCADGui", gui)
    yield app, gui, console


_WORKBENCH_MODULE_PREFIXES = (
    "Automotive",
    "AdvancedSurface",
    "ArchLaterale",
    "ColumnAI",
    "optimizer",
    "fem_analysis",
    "commands",
    "features",
    "viewproviders",
    "ui",
    "ai",
    "core",
    "TaskPanel",
    # Modules feature AdvancedSurface au nom propre (sans préfixe commun) :
    "SweepFeature",
    "BlendSurfaceFeature",
    "FillFeature",
    "OffsetSurfaceFeature",
    "ThroughCurvesFeature",
)


def _is_workbench_module(name: str) -> bool:
    return name.startswith(_WORKBENCH_MODULE_PREFIXES)


def _purge_workbench_modules() -> None:
    for name in list(sys.modules):
        if _is_workbench_module(name):
            sys.modules.pop(name, None)


@pytest.fixture()
def fresh_import_state():
    # Purge AVANT le test : des modules workbench peuvent déjà être dans
    # sys.modules, liés au VRAI FreeCADGui — soit importés au démarrage de
    # FreeCADCmd (workbenches installés dans Mod/), soit importés pendant la
    # COLLECTE pytest (imports au niveau module de
    # tests/test_advancedsurface_freecadcmd.py). Sans cette purge, les tests
    # à fakes réutilisent ces modules empoisonnés et n'enregistrent rien
    # dans le FakeGui.
    _purge_workbench_modules()
    loaded_before = set(sys.modules)
    yield
    for name in list(imported_workbench_modules):
        sys.modules.pop(name, None)
    for name in list(sys.modules):
        if name not in loaded_before and _is_workbench_module(name):
            sys.modules.pop(name, None)
    imported_workbench_modules.clear()


@pytest.fixture()
def fc_doc():
    """Document FreeCAD neuf (undo activé), fermé en fin de test."""
    App = pytest.importorskip("FreeCAD")
    doc = App.newDocument("CoreTest")
    doc.UndoMode = 1
    yield doc
    App.closeDocument(doc.Name)


@pytest.fixture()
def core_errors():
    """ErrorManager du socle remis à zéro avant/après le test."""
    errors = pytest.importorskip("automotive_core.errors")
    errors.get_error_manager().reset()
    yield errors
    errors.get_error_manager().reset()


def load_module_from_path(path: Path, module_name: str):
    spec = importlib.util.spec_from_file_location(module_name, str(path))
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    sys.modules[module_name] = module
    imported_workbench_modules.add(module_name)
    spec.loader.exec_module(module)
    return module


def exec_module_source_without___file__(path: Path, module_name: str):
    module = types.ModuleType(module_name)
    module.__dict__["__name__"] = module_name
    module.__dict__["__package__"] = ""
    code = compile(path.read_text(encoding="utf-8"), str(path), "exec")
    sys.modules[module_name] = module
    imported_workbench_modules.add(module_name)
    exec(code, module.__dict__)
    return module
