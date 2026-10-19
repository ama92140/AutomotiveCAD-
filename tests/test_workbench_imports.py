from __future__ import annotations

import importlib.util
import sys
from pathlib import Path


def _load_root_conftest():
    conftest_path = Path(__file__).resolve().with_name("conftest.py")
    spec = importlib.util.spec_from_file_location("repo_root_test_conftest", conftest_path)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


_ROOT_CONFTEST = _load_root_conftest()
REPO_ROOT = _ROOT_CONFTEST.REPO_ROOT
exec_module_source_without___file__ = _ROOT_CONFTEST.exec_module_source_without___file__
load_module_from_path = _ROOT_CONFTEST.load_module_from_path


def test_automotive_init_imports_without___file__(freecad_testbed, fresh_import_state):
    _app, gui, _console = freecad_testbed
    workbench_dir = REPO_ROOT / "Automotive"
    if str(workbench_dir) not in sys.path:
        sys.path.insert(0, str(workbench_dir))

    module = exec_module_source_without___file__(workbench_dir / "Init.py", "test_automotive_init_no_file")
    assert hasattr(module, "App")
    assert [type(item).__name__ for item in gui._workbenches] == [
        "AutomotiveWorkbench", "ArchLateraleWorkbench"]


def test_advancedsurface_init_imports_with_freecad_stub(freecad_testbed, fresh_import_state):
    _app, _gui, _console = freecad_testbed
    module = load_module_from_path(REPO_ROOT / "AdvancedSurface" / "Init.py", "test_advancedsurface_init")
    assert hasattr(module, "FreeCAD")


def test_columnai_module_imports_and_exposes_commands(freecad_testbed, fresh_import_state):
    _app, _gui, _console = freecad_testbed
    workbench_dir = REPO_ROOT / "ColumnAIWorkbench"
    if str(workbench_dir) not in sys.path:
        sys.path.insert(0, str(workbench_dir))

    module = load_module_from_path(workbench_dir / "ColumnAI.py", "test_columnai_module")

    assert hasattr(module, "GenerateColumnCmd")
    assert hasattr(module, "OptimizeColumnCmd")


def test_advancedsurface_command_module_registers_expected_commands(freecad_testbed, fresh_import_state):
    _app, gui, _console = freecad_testbed
    workbench_dir = REPO_ROOT / "AdvancedSurface"
    if str(workbench_dir) not in sys.path:
        sys.path.insert(0, str(workbench_dir))

    module = load_module_from_path(
        workbench_dir / "AdvancedSurfaceCommands.py", "test_advancedsurface_commands"
    )
    module.register_commands()

    assert set(gui._commands) == (set(module.COMMAND_NAMES) | set(module.CONSTRUCTION_COMMAND_NAMES)
                                  | set(module.FEATURE_COMMAND_NAMES) | set(module.GROUP_COMMAND_NAMES))


def test_automotive_command_module_registers_expected_commands(freecad_testbed, fresh_import_state):
    _app, gui, _console = freecad_testbed
    workbench_dir = REPO_ROOT / "Automotive"
    if str(workbench_dir) not in sys.path:
        sys.path.insert(0, str(workbench_dir))

    module = load_module_from_path(workbench_dir / "AutomotiveCommands.py", "test_automotive_commands")
    module.register_commands()

    expected = {
        "Automotive_NewVehicle",
        "Automotive_SuspensionXZ",
        "Automotive_AIAssistant_Toggle",
        "Automotive_AIQuery",
        "Automotive_PlaceErgonomics",
        "Automotive_DebugPlaceH50",
        "Automotive_ConstructionPoint",
        "Automotive_ConstructionLine",
        "Automotive_CompareSections",
    }
    expected.update(module.domain_commands())

    assert expected.issubset(gui._commands)


def test_columnai_init_imports_without___file__(freecad_testbed, fresh_import_state):
    _app, _gui, _console = freecad_testbed
    workbench_dir = REPO_ROOT / "ColumnAIWorkbench"
    if str(workbench_dir) not in sys.path:
        sys.path.insert(0, str(workbench_dir))

    module = exec_module_source_without___file__(workbench_dir / "Init.py", "test_columnai_init_no_file_again")
    module.Initialize()
