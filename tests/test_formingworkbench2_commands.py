import pytest

from FormingWorkbench2.core import config
from FormingWorkbench2.gui import commands


def test_config_path_distinct_from_v1():
    assert config.PATH == (
        "User parameter:BaseApp/Preferences/Mod/FormingWorkbench2")


def test_command_names_prefixed():
    assert len(commands.COMMAND_NAMES) == 6
    assert all(n.startswith("F2_") for n in commands.COMMAND_NAMES)
    assert len(set(commands.COMMAND_NAMES)) == 6


def test_resources_headless():
    for c in commands._COMMANDS:
        res = c().GetResources()
        assert res["MenuText"] and res["Pixmap"].endswith(".svg")


def test_workbench_registration():
    pytest.importorskip("FreeCADGui")
    import FreeCADGui as Gui
    commands.register()
    assert "F2_RunSolver" in Gui.listCommands()


@pytest.mark.parametrize("mode, reason", [("Explicit", "END_TIME"),
                                          ("Implicit", "CONVERGED")])
def test_run_solver_stub(tmp_path, mode, reason):
    import types
    from test_formingworkbench2_model import _stub_project
    project = _stub_project(mode)
    project.Result = types.SimpleNamespace()
    project.Name = "P"
    out, path = commands.run_solver(project, str(tmp_path / "r.h5"))
    assert project.Result.StopReason == out.stop_reason
    assert project.Result.Summary
    assert hasattr(project.Result, "ThinningPercent")
    print(out.stop_reason)
