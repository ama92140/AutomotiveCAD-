"""FormingWorkbench2 - clean-room sheet-metal forming workbench.

This module must not import FreeCAD/FreeCADGui at module level so that the
solver core stays importable headless.
"""
import os


def get_module_path() -> str:
    """Return the directory of this workbench module."""
    return os.path.dirname(os.path.abspath(__file__))
