# -*- coding: utf-8 -*-
"""Automotive module bootstrap (non-GUI).

NB : exécuté par FreeCAD via exec() (une fois par entrée <workbench> du
package.xml) — tout doit être idempotent et autonome.
"""

import FreeCAD as App


def _expose_automotive_core(mod_name="Automotive"):
    """Rend le socle commun `automotive_core` importable.

    Dans le dépôt, AutomotiveCore/ est à côté du dossier du workbench ;
    installé par junction, le chemin Mod/ ne le contient pas — realpath
    résout la junction vers le dépôt. Silencieux si absent (installation
    du workbench seul) : les consommateurs ont un repli legacy.
    """
    import os
    import sys

    for entry in list(sys.path):
        try:
            if os.path.basename(os.path.normpath(entry)) != mod_name:
                continue
            real = os.path.realpath(entry)
            candidate = os.path.join(os.path.dirname(real), "AutomotiveCore")
            if os.path.isdir(os.path.join(candidate, "automotive_core")):
                if candidate not in sys.path:
                    sys.path.insert(0, candidate)
                return
        except Exception:
            continue


_expose_automotive_core("Automotive")

try:
    import Automotive
    Automotive.registerTypes()
    App.Console.PrintMessage("[Automotive] Init.py loaded\n")
except Exception as exc:
    App.Console.PrintError(f"[Automotive] Init.py failed: {exc}\n")

# Exposition des commandes stables à CommandAPI (étape 4) — no-op sans socle.
try:
    import automotive_api  # noqa: F401
except ImportError:
    pass
except Exception as exc:
    App.Console.PrintWarning(f"[Automotive] exposition CommandAPI ignorée : {exc}\n")
