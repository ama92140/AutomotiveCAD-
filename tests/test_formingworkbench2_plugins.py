"""Tests for the FormingWorkbench2 isolated plugin registry."""
import os
import sys
import types

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from FormingWorkbench2.solver import plugins  # noqa: E402


def test_registry_is_isolated_from_v1():
    try:
        from FormingWorkbench.solver import plugins as v1
    except Exception:
        v1 = None
    assert isinstance(plugins.REGISTRY, plugins.PluginRegistry)
    if v1 is not None:
        assert plugins.REGISTRY is not v1.REGISTRY


def test_friction_modifier_collected():
    registry = plugins.PluginRegistry()
    mod = types.ModuleType("fake_plugin")
    mod.fc_friction = lambda ctx: 0.5
    registry.register_module(mod)
    assert 0.5 in registry.call("fc_friction", {"mu": 0.1})


def test_load_directory(tmp_path):
    (tmp_path / "my_plugin.py").write_text(
        "def fc_pre_increment(ctx):\n    return 'fired'\n", encoding="utf-8")
    (tmp_path / "_private.py").write_text("x = 1\n", encoding="utf-8")
    registry = plugins.PluginRegistry()
    assert registry.load_directory(str(tmp_path)) == 1
    assert registry.call("fc_pre_increment", {}) == ["fired"]
    assert registry.load_directory(str(tmp_path / "missing")) == 0


def test_new_increment_hooks_present():
    assert "fc_pre_increment" in plugins.CALLBACK_NAMES
    assert "fc_post_increment" in plugins.CALLBACK_NAMES


def test_defaults_are_noop_and_friction_is_unity():
    assert plugins.REGISTRY.call("fc_friction", {})[0] == 1.0
    assert plugins.REGISTRY.call("fc_pre_increment", {}) == [None]
