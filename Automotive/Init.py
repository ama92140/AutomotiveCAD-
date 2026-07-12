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


def _ensure_gui_bootstrap(mod_name="Automotive"):
    """Charge InitGui en secours sous FreeCAD GUI 1.1.

    Certaines installations découvrent package.xml et exécutent Init.py sans
    exécuter InitGui.py. Le chargement est limité au mode GUI et InitGui rend
    lui-même l'enregistrement idempotent.
    """
    if not bool(getattr(App, "GuiUp", False)):
        return
    import importlib.util
    import os
    import sys

    candidates = []
    try:
        candidates.append(os.path.dirname(os.path.abspath(__file__)))
    except Exception:
        pass
    for entry in list(sys.path):
        try:
            if os.path.basename(os.path.normpath(entry)) == mod_name:
                candidates.append(entry)
        except Exception:
            continue
    try:
        candidates.append(os.path.join(App.getUserAppDataDir(), "Mod", mod_name))
    except Exception:
        pass
    for folder in candidates:
        path = os.path.join(folder, "InitGui.py")
        if not os.path.isfile(path):
            continue
        try:
            module_name = "AutomotiveInitGuiBootstrap"
            if module_name in sys.modules:
                return
            spec = importlib.util.spec_from_file_location(module_name, path)
            module = importlib.util.module_from_spec(spec)
            sys.modules[module_name] = module
            spec.loader.exec_module(module)
            App.Console.PrintMessage("[Automotive] InitGui.py bootstrap loaded\n")
            return
        except Exception as exc:
            sys.modules.pop("AutomotiveInitGuiBootstrap", None)
            App.Console.PrintError("[Automotive] InitGui bootstrap failed: %s\n" % exc)
            return


_ensure_gui_bootstrap("Automotive")
