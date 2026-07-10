# SPDX-License-Identifier: LGPL-2.1-or-later
# FreeCAD init script of the AdvancedSurface module

import FreeCAD

if not hasattr(FreeCAD, "__unit_test__"):
    FreeCAD.__unit_test__ = []
