import os
import sys

import FreeCAD


def _ensure_module_dir_on_syspath():
    module_dir = os.path.dirname(os.path.abspath(__file__))
    if module_dir not in sys.path:
        sys.path.insert(0, module_dir)
    return module_dir


_ensure_module_dir_on_syspath()
from optimizer import optimize_design, get_best_design


def generate_column(length, diameter, thickness):
    import Part

    doc = FreeCAD.newDocument()
    outer = Part.makeCylinder(diameter / 2, length)
    inner = Part.makeCylinder((diameter / 2) - thickness, length)
    column = outer.cut(inner)
    Part.show(column)
    return column


def display_column(strategy):
    results = optimize_design(30)
    best = get_best_design(results, strategy)
    FreeCAD.Console.PrintMessage(f"Design choisi ({strategy}): {best}\n")
    return generate_column(best["length"], best["diameter"], best["thickness"])


class GenerateColumnCmd:
    def GetResources(self):
        return {
            'Pixmap': 'Resources/icons/column_ai.svg',
            'MenuText': 'Generate Column',
            'ToolTip': 'Générer une colonne de direction',
        }

    def Activated(self):
        generate_column(500, 40, 3)

    def IsActive(self):
        return True


class OptimizeColumnCmd:
    def GetResources(self):
        return {
            'Pixmap': 'Resources/icons/column_ai.svg',
            'MenuText': 'Optimize Column',
            'ToolTip': 'Optimiser la colonne selon stratégie',
        }

    def Activated(self):
        display_column("sécurité")

    def IsActive(self):
        return True
