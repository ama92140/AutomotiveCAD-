# -*- coding: utf-8 -*-
"""geomkit — helpers géométriques Part purs (aucun code GUI).

Entrées/sorties : Part.Shape et valeurs de propriétés de lien.
Candidats à une future implémentation C++ : conserver ces signatures.
"""

from automotive_core.geomkit.shapes import (  # noqa: F401
    is_shape_valid,
    safe_shape_check,
    shape_from_linksub,
)

__all__ = ["is_shape_valid", "safe_shape_check", "shape_from_linksub"]
