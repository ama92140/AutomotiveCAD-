# Checklist de validation FreeCAD GUI — stabilisation étape 1

Installation attendue (faite le 2026-07-10) : junctions
`%APPDATA%\FreeCAD\v1-1\Mod\Automotive` et `...\Mod\AdvancedSurface`
vers ce dépôt. Les anciennes copies `AutomotiveAI*` / `ColumnAIWorkbench*`
du dossier programme FreeCAD ont été déplacées dans
`<FreeCAD>\Mod_disabled\` (réversible : les redéplacer dans `Mod\`).

## 1. Démarrage

- [ ] Lancer `FreeCAD.exe` : aucune ligne rouge dans la Report View.
- [ ] La Report View contient `[Automotive] Init.py loaded`
      (peut apparaître **deux fois** : FreeCAD exécute Init.py une fois par
      entrée `<workbench>` de package.xml — inoffensif, registerTypes est
      idempotent).
- [ ] Aucun message `[AutomotiveAI]` (anciennes copies désactivées).

## 2. Workbenches

- [ ] Le sélecteur affiche : **Automotive**, **Architecture Latérale**,
      **AdvancedSurface** (icônes visibles).
- [ ] Activer chacun des trois : toolbars et menus créés, pas d'erreur.
- [ ] ColumnAI n'apparaît PAS.

## 3. Automotive

- [ ] `Automotive_NewVehicle` : création du véhicule, objet dans l'arbre.
- [ ] Un point et une ligne de construction se créent (panels OK/Annuler).
- [ ] Ctrl+Z annule chaque création en une fois ; Ctrl+Y la restaure.

## 4. AdvancedSurface

- [ ] Créer 2 esquisses/wires fermés à 2 hauteurs, puis
      `AdvancedSurface_Loft` : sélectionner les DEUX OBJETS ENTIERS dans
      l'arbre (pas les arêtes) → le loft doit se construire
      (bug corrigé : liens « objet entier » perdus sous FreeCAD 1.1).
- [ ] Annuler le panel Loft → aucun objet résiduel dans l'arbre.
- [ ] OK sur le panel → Ctrl+Z retire le loft entier, Ctrl+Y le restaure.
- [ ] `AdvancedSurface_Fill` sur 4 arêtes fermées : surface créée
      (laisser les ordres de continuité à C0 sans faces support).
- [ ] Sauver en .FCStd, rouvrir : loft et propriétés intacts.

## 5. Tests automatisés (référence)

```powershell
$fc = "C:\Users\ama92\Downloads\FreeCAD_1.1.1-Windows-x86_64-py311\bin"
& "$fc\FreeCADCmd.exe" C:\Users\ama92\source\repos\freecad-automotive\run_freecad_tests.py
# Attendu : 16 passed, 2 skipped (tests panel/undo, GUI uniquement), exit 0.
```

Les 2 tests skippés en headless (`test_cancel_task_panel_leaves_no_residual_object`,
`test_command_transaction_supports_undo_redo`) correspondent aux points
4.2 et 4.3 de cette checklist : ils DOIVENT être vérifiés à la main en GUI
tant qu'ils ne tournent pas dans un runner GUI automatisé.
