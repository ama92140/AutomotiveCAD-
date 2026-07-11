# Release Windows vérifiée — étape 28

Cette étape automatise la construction reproductible, la vérification,
l'installation temporaire et le test headless du runtime distribué. La copie
isolée contient uniquement `Automotive`, `AutomotiveCore` et `AdvancedSurface`.
Elle ne modifie pas l'installation FreeCAD ni le profil utilisateur réels.

## Exécution

Depuis PowerShell, avec un arbre Git propre :

```powershell
$repo = "C:\Users\ama92\source\repos\freecad-automotive"
$fc = "C:\Users\ama92\Downloads\FreeCAD_1.1.1-Windows-x86_64-py311\bin"
& "$repo\scripts\validate_windows_release.ps1" -FreeCADBin $fc -RepoRoot $repo
```

Le pipeline refuse un arbre non commité, construit deux fois de manière
reproductible, vérifie le manifeste et les SHA-256, extrait sans traversée de
chemin dans `%TEMP%`, puis lance `FreeCADCmd.exe` contre cette seule copie.

Résultat attendu :

```text
WINDOWS_INSTALL_PREPARED_OK
WINDOWS_INSTALLED_COPY_SMOKE_OK
WINDOWS_RELEASE_VALIDATION_OK
```

Utiliser `-Keep` pour conserver le dossier temporaire à des fins d'audit.
Le bundle validé reste une version `0.1.0` de développement ; le passage à
`v1.0.0` reste conditionné par toutes les preuves et la revue de diffusion.
