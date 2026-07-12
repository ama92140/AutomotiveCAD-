# Qualification complète RC — étape 32

La qualification collecte des preuves réelles, sans transformer une case cochée
en homologation automatique. Le seuil est désormais de 559 tests réussis et au
plus 2 ignorés.

1. copier `release/manual-attestation.template.json` hors du dépôt ;
2. effectuer réellement les cinq contrôles GUI puis renseigner le relecteur,
   l'horodatage UTC, les notes et passer chaque valeur vérifiée à `true` ;
3. committer toutes les modifications afin que `git status --short` soit vide ;
4. lancer :

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File `
  "$repo\scripts\qualify_release_candidate.ps1" `
  -FreeCADBin "$fc" -RepoRoot "$repo" `
  -Attestation "C:\temp\manual-attestation.json"
```

Le dossier temporaire produit les logs, `evidence.json`, le bundle RC, le SBOM
inclus dans `readiness-report.json` et le verdict. Le succès termine par
`RC_QUALIFICATION_OK`. Aucun tag, aucune signature cryptographique et aucune
publication distante ne sont réalisés à cette étape.

## Bootstrap GUI FreeCAD 1.1

`Automotive/package.xml` déclare un seul module pour le dossier `./`.
`Automotive/InitGui.py` enregistre ensuite les deux ateliers `Automotive` et
`Architecture Latérale`. Cette structure évite le double chargement d'`Init.py`
et la disparition des ateliers après redémarrage.
