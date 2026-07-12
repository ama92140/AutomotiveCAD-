# Readiness release candidate — étape 31

Cette étape ne publie pas `v1.0.0`. Elle produit un verdict vérifiable avant la
revue de release candidate, alors que la version courante reste `0.1.0`.

Le contrat `release/readiness.json` exige au minimum 518 tests réussis, au plus
2 tests ignorés, tous les smoke markers des étapes industrielles, un bundle
vérifié, une copie installée validée et un arbre Git propre.

`scripts/release_candidate.py` vérifie ces preuves et génère un rapport JSON
avec un SBOM de forme CycloneDX 1.5 contenant tailles et SHA-256 de chaque
fichier runtime. `READY_FOR_RC` autorise uniquement la revue humaine ; il ne
change aucune version et ne publie aucun artefact.

```powershell
python "$repo\scripts\release_candidate.py" bundle.zip evidence.json `
  --output readiness-report.json
```

Validation locale :

```powershell
python "$repo\scripts\release_candidate_smoke.py"
```

Résultat attendu : `RELEASE_CANDIDATE_SMOKE_OK`.
