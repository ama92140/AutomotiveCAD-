from __future__ import annotations

from pathlib import Path
import xml.etree.ElementTree as ET

from conftest import REPO_ROOT, exec_module_source_without___file__, load_module_from_path


def _names(workbenches: list[object]) -> list[str]:
    return [type(workbench).__name__ for workbench in workbenches]


def test_automotive_manifest_declares_one_gui_module_per_subdirectory():
    root = ET.parse(REPO_ROOT / "Automotive" / "package.xml").getroot()
    workbenches = [node for node in root.iter() if node.tag.endswith("workbench")]
    assert len(workbenches) == 1
    classname = next(node for node in workbenches[0] if node.tag.endswith("classname"))
    subdirectory = next(node for node in workbenches[0] if node.tag.endswith("subdirectory"))
    assert classname.text == "AutomotiveWorkbench" and subdirectory.text == "./"


def test_automotive_initgui_registers_workbenches_and_commands(freecad_testbed, fresh_import_state):
    _app, gui, _console = freecad_testbed
    module = load_module_from_path(REPO_ROOT / "Automotive" / "InitGui.py", "test_automotive_initgui")

    assert _names(gui._workbenches) == ["AutomotiveWorkbench", "ArchLateraleWorkbench"]

    for workbench in gui._workbenches:
        workbench.Initialize()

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
        "Automotive_Domain_Ergonomie",
        "Automotive_Domain_Architecture",
        "Automotive_Domain_Design",
        "Automotive_Domain_Simulation",
        "Automotive_Domain_BIW",
        "Automotive_Domain_Ouvrants",
        "Automotive_ArchLat_Bavolet",
        "Automotive_ArchLat_PiedA_P1",
        "Automotive_ArchLat_PiedB_P1",
        "Automotive_ArchLat_Vitre",
        "Automotive_ArchLat_Devers",
        "Automotive_ArchLat_ZoneHaute",
        "Automotive_ArchLat_PiedA_P2",
        "Automotive_ArchLat_PiedB_P2",
        "Automotive_ArchLat_Piedc",
        "Automotive_ArchLat_PorteAvant",
        "Automotive_ArchLat_PorteArriere",
    }
    assert expected.issubset(gui._commands)
    assert hasattr(module, "AutomotiveWorkbench")
    assert hasattr(module, "ArchLateraleWorkbench")

    # Reproduit FreeCAD 1.1 : exec() avec globals et locals distincts.
    gui._workbenches.clear()
    source = (REPO_ROOT / "Automotive" / "InitGui.py").read_text(encoding="utf-8")
    exec(compile(source, "Automotive/InitGui.py", "exec"),
         {"__builtins__": __builtins__}, {"__name__": "automotive_split_exec"})
    assert _names(gui._workbenches) == ["AutomotiveWorkbench", "ArchLateraleWorkbench"]


def test_advancedsurface_initgui_registers_workbench_and_commands(freecad_testbed, fresh_import_state):
    _app, gui, _console = freecad_testbed
    load_module_from_path(REPO_ROOT / "AdvancedSurface" / "InitGui.py", "test_advancedsurface_initgui")

    assert _names(gui._workbenches) == ["AdvancedSurfaceWorkbench"]

    gui._workbenches[0].Initialize()

    expected = {
        "AdvancedSurface_Loft",
        "AdvancedSurface_Sweep",
        "AdvancedSurface_Fill",
        "AdvancedSurface_ThroughCurves",
        "AdvancedSurface_Offset",
        "AdvancedSurface_Blend",
        "AdvancedSurface_ConstructionPoint",
        "AdvancedSurface_ConstructionLine",
    }
    assert expected <= set(gui._commands)                     # the declarative catalogue registers many more commands

    point_cmd = gui._commands["AdvancedSurface_ConstructionPoint"]
    line_cmd = gui._commands["AdvancedSurface_ConstructionLine"]
    assert point_cmd.GetResources()["Pixmap"]
    assert line_cmd.GetResources()["Pixmap"]
    point_cmd.Activated()
    line_cmd.Activated()

    gui._workbenches.clear()
    source = (REPO_ROOT / "AdvancedSurface" / "InitGui.py").read_text(encoding="utf-8")
    exec(compile(source, "AdvancedSurface/InitGui.py", "exec"),
         {"__builtins__": __builtins__}, {"__name__": "surface_split_exec"})
    assert _names(gui._workbenches) == ["AdvancedSurfaceWorkbench"]


def test_advancedsurface_initgui_loads_without___file___when_syspath_contains_workbench(freecad_testbed, fresh_import_state):
    _app, gui, _console = freecad_testbed
    workbench_dir = REPO_ROOT / "AdvancedSurface"
    import sys
    if str(workbench_dir) not in sys.path:
        sys.path.insert(0, str(workbench_dir))

    exec_module_source_without___file__(workbench_dir / "InitGui.py", "test_advancedsurface_initgui_no_file")
    assert _names(gui._workbenches) == ["AdvancedSurfaceWorkbench"]
    gui._workbenches[0].Initialize()
    assert "AdvancedSurface_ConstructionPoint" in gui._commands


def test_columnai_initgui_registers_workbench_and_commands(freecad_testbed, fresh_import_state):
    _app, gui, _console = freecad_testbed
    load_module_from_path(REPO_ROOT / "ColumnAIWorkbench" / "InitGui.py", "test_columnai_initgui")

    assert _names(gui._workbenches) == ["ColumnAIWorkbench"]

    gui._workbenches[0].Initialize()

    assert set(gui._commands) == {"GenerateColumn", "OptimizeColumn"}


def test_columnai_init_and_initgui_bootstrap_without___file__(freecad_testbed, fresh_import_state):
    _app, gui, _console = freecad_testbed
    workbench_dir = REPO_ROOT / "ColumnAIWorkbench"
    import sys
    if str(workbench_dir) not in sys.path:
        sys.path.insert(0, str(workbench_dir))

    init_module = exec_module_source_without___file__(workbench_dir / "Init.py", "test_columnai_init_no_file")
    init_module.Initialize()

    exec_module_source_without___file__(workbench_dir / "InitGui.py", "test_columnai_initgui_no_file")
    assert _names(gui._workbenches) == ["ColumnAIWorkbench"]
    gui._workbenches[0].Initialize()
    assert set(gui._commands) == {"GenerateColumn", "OptimizeColumn"}
