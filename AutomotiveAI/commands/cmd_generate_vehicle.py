# commands/cmd_generate_vehicle.py

import traceback

import FreeCAD as App
import FreeCADGui as Gui

from client.automotive_api_client import AutomotiveAPIClient


class CmdGenerateVehicleAI:
    """
    Commande FreeCAD :
    - appelle l'API automotive_ai_platform ;
    - récupère le script FreeCAD généré par CADAgent ;
    - exécute ce script dans FreeCAD.
    """

    def GetResources(self):
        return {
            "MenuText": "Générer véhicule IA",
            "ToolTip": "Génère une première architecture véhicule via l'API IA automobile.",
            "Pixmap": ""
        }

    def Activated(self):
        App.Console.PrintMessage("[AutomotiveAI] Commande Générer véhicule IA lancée.\n")

        client = AutomotiveAPIClient()
        result = client.run_vehicle_workflow()

        if result is None:
            App.Console.PrintError("[AutomotiveAI] Aucun résultat reçu depuis l'API.\n")
            return

        cad_code = client.extract_cad_code(result)

        if not cad_code:
            App.Console.PrintError("[AutomotiveAI] Aucun code généré par CADAgent.\n")
            return

        self._execute_generated_code(cad_code)

    def IsActive(self):
        return True

    def _execute_generated_code(self, code):
        App.Console.PrintMessage("[AutomotiveAI] Exécution du script généré par CADAgent...\n")

        exec_globals = {
            "__name__": "__automotive_ai_generated_script__",
            "App": App,
            "Gui": Gui
        }

        try:
            exec(code, exec_globals)

            if App.ActiveDocument and Gui.ActiveDocument:
                Gui.ActiveDocument.ActiveView.fitAll()

            App.Console.PrintMessage("[AutomotiveAI] Véhicule IA généré avec succès.\n")

        except Exception:
            App.Console.PrintError("[AutomotiveAI] Erreur pendant l'exécution du script IA.\n")
            App.Console.PrintError(traceback.format_exc())