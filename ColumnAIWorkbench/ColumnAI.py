import FreeCAD, Part
from optimizer import optimize_design, get_best_design

def generate_column(length, diameter, thickness):
    doc = FreeCAD.newDocument()
    outer = Part.makeCylinder(diameter/2, length)
    inner = Part.makeCylinder((diameter/2)-thickness, length)
    column = outer.cut(inner)
    Part.show(column)
    return column

def display_column(strategy):
    results = optimize_design(30)
    best = get_best_design(results, strategy)
    FreeCAD.Console.PrintMessage(f"Design choisi ({strategy}): {best}\n")
    return generate_column(best["length"], best["diameter"], best["thickness"])

# Commandes FreeCAD
class GenerateColumnCmd:
    def GetResources(self):
        return {'Pixmap': 'Resources/icons/column_ai.svg',
                'MenuText': 'Generate Column',
                'ToolTip': 'Générer une colonne de direction'}

    def Activated(self):
        generate_column(500, 40, 3)

    def IsActive(self):
        return True

class OptimizeColumnCmd:
    def GetResources(self):
        return {'Pixmap': 'Resources/icons/column_ai.svg',
                'MenuText': 'Optimize Column',
                'ToolTip': 'Optimiser la colonne selon stratégie'}

    def Activated(self):
        display_column("sécurité")

    def IsActive(self):
        return True
