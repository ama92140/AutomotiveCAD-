# -*- coding: utf-8 -*-
"""Isolated user-extension registry of FormingWorkbench2 (AF_API style).

Clean-room equivalent of the AutoForm AF_API plugin entry points. This module
is pure Python and must import without FreeCAD. It owns its own ``REGISTRY``
instance, independent from the one of ``FormingWorkbench`` (v1).

A user plugin is a plain Python module exposing any of:

    fc_friction_data_size(ctx) -> int
    fc_init_friction(ctx) -> None
    fc_friction(ctx) -> float            # multiplicative friction modifier
    fc_init_heat_transfer(ctx) -> None
    fc_heat_transfer(ctx) -> float       # temperature correction [deg C]
    fc_one_element_init_post(ctx) -> None
    fc_one_element_finish_post(ctx, result) -> None
    fc_pre_increment(ctx) -> None        # before each solver increment
    fc_post_increment(ctx) -> None       # after each solver increment

Mapping with AutoForm AF_API:
    af_FrictionDataSize        -> fc_friction_data_size
    af_InitFriction            -> fc_init_friction
    af_Friction                -> fc_friction
    af_HeatTransfer*           -> fc_heat_transfer*
    af_OneElementInitPost      -> fc_one_element_init_post
    (no AF_API equivalent)     -> fc_pre_increment / fc_post_increment

Contract: hooks OBSERVE the context and RETURN a modifier (or None). They
must not mutate solver state; the solver collects the returned values and
decides how to apply them.
"""
from __future__ import annotations

import importlib.util
import os
import sys
from typing import Any, Dict, List

CALLBACK_NAMES = [
    "fc_friction_data_size",
    "fc_init_friction",
    "fc_friction",
    "fc_init_heat_transfer",
    "fc_heat_transfer",
    "fc_one_element_init_post",
    "fc_one_element_finish_post",
    "fc_pre_increment",
    "fc_post_increment",
]


class PluginRegistry:
    """Collects hook callables and dispatches calls to them."""

    def __init__(self, with_defaults: bool = False):
        self._with_defaults = with_defaults
        self.callbacks: Dict[str, List] = {name: [] for name in CALLBACK_NAMES}
        self.modules: List[Any] = []
        self.load_errors: List[tuple] = []
        if with_defaults:
            self.register_module(sys.modules[__name__])

    def clear(self):
        """Drop all plugins; re-install the default no-ops if enabled."""
        for name in CALLBACK_NAMES:
            self.callbacks[name] = []
        self.modules = []
        self.load_errors = []
        if self._with_defaults:
            self.register_module(sys.modules[__name__])

    def register_module(self, module):
        for name in CALLBACK_NAMES:
            fn = getattr(module, name, None)
            if callable(fn):
                self.callbacks[name].append(fn)
        self.modules.append(module)

    def load_directory(self, directory: str) -> int:
        """Load every public ``*.py`` file of ``directory``; return the count."""
        if not directory or not os.path.isdir(directory):
            return 0
        count = 0
        for filename in sorted(os.listdir(directory)):
            if not filename.endswith(".py") or filename.startswith("_"):
                continue
            path = os.path.join(directory, filename)
            mod_name = "forming2_plugin_" + filename[:-3]
            spec = importlib.util.spec_from_file_location(mod_name, path)
            if spec is None or spec.loader is None:
                continue
            module = importlib.util.module_from_spec(spec)
            sys.modules[spec.name] = module
            try:
                spec.loader.exec_module(module)
                self.register_module(module)
                count += 1
            except Exception as exc:
                sys.modules.pop(spec.name, None)
                self.load_errors.append((filename, repr(exc)))
        return count

    def call(self, name: str, *args, **kwargs) -> list:
        """Call every callback registered under ``name``; return results.

        On a registry created with defaults, the default callback result sits
        at index 0 of the returned list. Consumers must reduce each hook with
        its own neutral element (product -> 1.0, sum -> 0.0).
        """
        return [fn(*args, **kwargs) for fn in self.callbacks.get(name, [])]


# Default implementations: no-ops (friction is a neutral multiplier).
def fc_friction_data_size(ctx):
    return 1


def fc_init_friction(ctx):
    return None


def fc_friction(ctx):
    return 1.0


def fc_init_heat_transfer(ctx):
    return None


def fc_heat_transfer(ctx):
    return 0.0


def fc_one_element_init_post(ctx):
    return None


def fc_one_element_finish_post(ctx, result):
    return None


def fc_pre_increment(ctx):
    return None


def fc_post_increment(ctx):
    return None


# Created last so the default callbacks above exist when it self-registers.
REGISTRY = PluginRegistry(with_defaults=True)
