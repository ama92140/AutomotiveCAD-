"""FreeCAD GUI init: registers the Forming 2 workbench."""
import FreeCADGui as Gui

import FormingWorkbench2


class FormingWorkbench2Workbench(Gui.Workbench):
    MenuText = "Forming 2"
    ToolTip = "Simulation d'emboutissage (Forming 2)"
    Icon = (FormingWorkbench2.get_module_path()
            + "/Resources/icons/forming2.svg")

    def Initialize(self):
        from FormingWorkbench2.gui import commands
        commands.register()
        self.appendToolbar("Forming 2", commands.COMMAND_NAMES)
        self.appendMenu("Forming 2", commands.COMMAND_NAMES)

    def GetClassName(self):
        return "Gui::PythonWorkbench"


Gui.addWorkbench(FormingWorkbench2Workbench())
