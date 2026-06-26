import FreeCADGui
import ColumnAI   # <-- ajout obligatoire

class ColumnAIWorkbench(FreeCADGui.Workbench):
    MenuText = "Column AI"
    ToolTip = "Workbench IA pour colonne de direction"
    Icon = "Resources/icons/column_ai.svg"

    def Initialize(self):
        # Enregistre les commandes définies dans ColumnAI.py
        FreeCADGui.addCommand("GenerateColumn", ColumnAI.GenerateColumnCmd())
        FreeCADGui.addCommand("OptimizeColumn", ColumnAI.OptimizeColumnCmd())
        self.appendToolbar("Column AI Tools", ["GenerateColumn", "OptimizeColumn"])

    def Activated(self):
        pass

    def Deactivated(self):
        pass

FreeCADGui.addWorkbench(ColumnAIWorkbench())


