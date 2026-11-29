# PAM-STAMP 2022.0 — Outillage de rétro-analyse

Cadre : analyse d'interopérabilité et d'apprentissage (mécanismes et rôles uniquement), installation en lecture seule, aucun code propriétaire copié. Chiffrement/licence : hors périmètre.

## Outils réutilisés de l'effort AutoForm

| Outil | Version / chemin | Usage |
|---|---|---|
| Ghidra | 12.1.4 — `C:/Tools/ghidra1214/ghidra_12.1.4_PUBLIC` | import + auto-analyse headless |
| JDK | 25 — `C:/Tools/jdk25/jdk-25.0.5.1+2` | requis par Ghidra 12.1 (JDK 21+) |
| dumpbin (MSVC) | localisé automatiquement par le script | exports et dépendances PE |
| MCP `rea` | enregistré pour Claude Code | pilote le même moteur Ghidra |

## Scripts (`tools/re/`)

- `extract_pe_metadata.ps1` : triage PE d'un répertoire (taille, exports, dépendances, RTTI MSVC par balayage d'octets) vers un CSV. Paramètre `-BinDir` ; le script n'est pas récursif, il est donc lancé par sous-répertoire (GUI, IOlib, MatWizard, Optimizer, Solver\bin, Solver\bin\lib*, etc.). Les DLL tierces dont le nom commence par `mkl|Qt|boost|hoops|xerces|tbb|msvcp|vcruntime|concrt|vcomp|libiomp` sont exclues du CSV (MKL, `mkl_*`, n'apparaît que dans `Solver\python38\DLLs`, non profilé) ; elles sont recensées à part dans la carte des modules.
- `ghidra_headless_import.ps1` : import headless + export de la liste des fonctions (`-Project`, `-ProjectDir`, `-OutDir`).
- `ghidra_scripts/` : `ExportFunctions.java`, `DecompileFunction.java`, `FunctionXrefs.java`, `SearchStrings.java` (requêtes sur le projet).

## Paramètres propres à PAM-STAMP

- Projet Ghidra : `pamstamp-re`, dans `C:\Users\ama92\AppData\Local\pamstamp-re\ghidra-projects` (hors dépôt, ne pas committer).
- Gros binaires : `GHIDRA_HEADLESS_MAXMEM=20G`.
- Note : le cœur solveur `libcsm_core_dp.dll` (≈ 140 Mo, 24 167 exports) est en cours d'analyse dans le projet `pamstamp-re` pour la tâche 3. La tâche 1 (carte des modules) n'utilise que les métadonnées PE (dumpbin) et ne touche pas à ce projet.
- Validation de la chaîne headless sur une petite DLL PAM-STAMP : non rejouée dans la tâche 1 pour ne pas concurrencer le job Ghidra en cours ; statut non résolu jusqu'à la fin de ce job.

## Conventions

- Source : `[{dll}:export/{nom}]`, `[{dll}:rtti/{Classe}]`, `[{dll}:string/{texte}]`.
- Statut : établi (observé), présumé (inféré des noms/imports), non résolu.
