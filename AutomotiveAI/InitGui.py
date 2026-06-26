# InitGui.py

import FreeCAD as App
import FreeCADGui as Gui


class AutomotiveAIWorkbench(Gui.Workbench):
    MenuText = "AutomotiveAI"
    ToolTip = "Workbench IA automobile connecté à la plateforme multi-agent."
    Icon = ""

    def Initialize(self):
        App.Console.PrintMessage("[AutomotiveAI] Initialisation du Workbench...\n")

        from commands.cmd_generate_vehicle import CmdGenerateVehicleAI

        Gui.addCommand("AutomotiveAI_GenerateVehicle", CmdGenerateVehicleAI())

        commands = [
            "AutomotiveAI_GenerateVehicle"
        ]

        self.appendToolbar("AutomotiveAI", commands)
        self.appendMenu("AutomotiveAI", commands)

        App.Console.PrintMessage("[AutomotiveAI] Workbench initialisé.\n")

    def Activated(self):
        App.Console.PrintMessage("[AutomotiveAI] Workbench activé.\n")

    def Deactivated(self):
        App.Console.PrintMessage("[AutomotiveAI] Workbench désactivé.\n")

    def ContextMenu(self, recipient):
        self.appendContextMenu("AutomotiveAI", [
            "AutomotiveAI_GenerateVehicle"
        ])

    def GetClassName(self):
        return "Gui::PythonWorkbench"


Gui.addWorkbench(AutomotiveAIWorkbench())