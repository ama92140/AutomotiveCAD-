import os
import types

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


def _stub_project(mode="Explicit", steps=True):
    ns = types.SimpleNamespace
    step_list = [ns(Operation="Draw", Depth=40.0, BlankHolderForce=100.0,
                    Friction=0.12, DrawbeadForce=5.0, Enabled=True)]
    return ns(
        Name="P",
        Material=ns(MaterialName="DC04", FLD0=0.3, Thickness=1.0),
        Sheet=ns(Length=500.0, Width=400.0),
        Blank=ns(Diameter=300.0, Thickness=1.0),
        Tools=[],
        ProcessSteps=step_list if steps else [],
        Drawbeads=[],
        Settings=ns(Mode=mode),
        Result=ns(MajorStrain=0.0, MinorStrain=0.0, ThinningPercent=0.0,
                  FLD0=0.0, SafetyMargin=0.0, DrawRatio=0.0,
                  StopReason="", Summary=""),
    )


@pytest.mark.parametrize("mode, reason", [("Explicit", "END_TIME"),
                                          ("Implicit", "CONVERGED")])
def test_run_solver_stub(tmp_path, mode, reason):
    project = _stub_project(mode)
    target = str(tmp_path / "r.h5")
    out, path = commands.run_solver(project, target)
    assert out.stop_reason == reason
    assert project.Result.StopReason == reason
    assert project.Result.Summary == "%s: %s" % (mode, reason)
    assert path == target and os.path.exists(path)


def test_run_solver_no_steps(tmp_path):
    project = _stub_project("Explicit", steps=False)
    out, path = commands.run_solver(project, str(tmp_path / "r.h5"))
    assert os.path.exists(path)
    assert project.Result.StopReason == out.stop_reason


def test_new_project_active_without_document():
    assert commands.NewProject().IsActive() is True


def test_run_solver_loads_user_plugins(tmp_path, monkeypatch):
    from FormingWorkbench2.solver import plugins
    pdir = tmp_path / "plug"
    pdir.mkdir()
    (pdir / "my_plugin.py").write_text(
        "def fc_friction(ctx):\n    return 0.5\n", encoding="utf-8")
    monkeypatch.setattr(config, "plugin_directory", lambda: str(pdir))
    try:
        commands.run_solver(_stub_project(), str(tmp_path / "r.out"))
        assert len(plugins.REGISTRY.callbacks["fc_friction"]) >= 2
        # idempotent across repeated runs
        commands.run_solver(_stub_project(), str(tmp_path / "r.out"))
        assert len(plugins.REGISTRY.callbacks["fc_friction"]) == 2
    finally:
        plugins.REGISTRY.clear()


def test_run_solver_default_extension_matches_format(monkeypatch):
    from FormingWorkbench2.deckio import results
    out, path = commands.run_solver(_stub_project())
    try:
        with open(path, "rb") as fh:
            is_h5 = fh.read(8) == b"\x89HDF\r\n\x1a\n"
        assert path.endswith(".h5") == is_h5
        assert path.endswith(".h5" if results._import_h5py() else ".json")
    finally:
        os.remove(path)
