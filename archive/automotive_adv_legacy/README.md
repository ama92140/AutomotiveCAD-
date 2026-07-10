# Archive — doublons AdvancedSurface côté Automotive

Fichiers déplacés depuis `Automotive/` à l'étape 4 (2026-07-10).

Ils dataient de la migration des outils de surfaçage avancé vers le
workbench `AdvancedSurface/` (voir `AdvancedSurface/MigratedFromAutomotive.md`)
et n'étaient plus référencés nulle part : ni par `AutomotiveCommands.py`,
ni par `InitGui.py`, ni par les `__init__.py` des packages, ni par les tests
(vérifié par recherche exhaustive avant déplacement).

Les versions vivantes sont dans `AdvancedSurface/` (SweepFeature.py, etc.).
Ne pas réutiliser ces copies : elles n'ont pas reçu les correctifs
FreeCAD 1.1 (subnames vides, ViewProviders headless) des étapes 1 à 3.
