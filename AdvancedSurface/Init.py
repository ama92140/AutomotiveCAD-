# SPDX-License-Identifier: LGPL-2.1-or-later
# FreeCAD init script of the AdvancedSurface module

import FreeCAD

if not hasattr(FreeCAD, "__unit_test__"):
    FreeCAD.__unit_test__ = []


def _expose_automotive_core(mod_name="AdvancedSurface"):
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


_expose_automotive_core("AdvancedSurface")

# Exposition des commandes stables à CommandAPI (étape 4) — no-op sans socle.
try:
    import advanced_surface_api  # noqa: F401
except ImportError:
    pass
except Exception as _exc:
    FreeCAD.Console.PrintWarning(
        f"[AdvancedSurface] exposition CommandAPI ignorée : {_exc}\n"
    )
