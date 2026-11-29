# Analyse par rétro-ingénierie de PAM-STAMP 2022.0 (ESI)

**Date :** 2026-11-29
**Branche :** feature/pamstamp-re (worktree, basée sur feature/as-p0-core)
**Statut :** design

## Intention et pourquoi

Analyser PAM-STAMP 2022.0 (solveur d'emboutissage ESI, lignée PAM explicite/implicite)
pour **apprendre** son fonctionnement et le **comparer** à AutoForm, afin d'enrichir
le workbench FreeCAD. Usage privé, logiciel installé/possédé. Même cadre que l'analyse
AutoForm : interopérabilité et apprentissage, pas de contournement.

C'est un deuxième point de comparaison : là où AutoForm est fermé (projet `.af` =
conteneur HDF5 propriétaire, chiffrement possible), PAM-STAMP expose des **decks
d'entrée `.pc` ASCII** livrés en exemples — matière d'apprentissage directe.

## Objectifs

- **Carte des modules** PAM-STAMP (couches Binary-64Bit/Solver/GUI/IOlib/…).
- **Format d'entrée `.pc`** : structure du deck ASCII, à partir des échantillons
  `Solver\users\examples\*.pc` (croisée avec le parseur si utile).
- **Format de résultat** (famille ERF/HDF5 probable) via `IOlib`, si atteignable.
- **Solveur** : pipeline de calcul — `pamcsm.exe` (pilotage) et un **cœur
  `libcsm_core_dp.dll`** (140 Mo, double précision) analysé en profondeur.

## Non-objectifs / anti-objectifs

- Aucune analyse/contournement de licence, DRM ou chiffrement (comme AutoForm).
- Pas de copie verbatim de code propriétaire — ré-implémentation à partir de la
  compréhension.
- Pas de lancement de simulation coûteuse sans estimation.

## Contraintes

- Binaires natifs x64 sans PDB (à confirmer). **Cœurs solveur très gros**
  (`libcsm_core_*` ~140 Mo, `libpels` ~204 Mo) → analyse Ghidra longue et
  gourmande en RAM ; tas porté à 20 Go (machine 31,8 Go), un cœur à la fois.
- Intel MKL embarqué (solveurs linéaires).

## Approches (rappel)

Même approche que l'analyse AutoForm, validée : **Ghidra headless direct** sur
projet sauvegardé (`-process -noanalysis` pour les requêtes), scripts de requête
réutilisés (SearchStrings/DecompileFunction/FunctionXrefs), `rea` écarté pour les
gros binaires (ré-analyse par requête, cap 330 s). Projet Ghidra : `pamstamp-re`
sous `C:\Users\ama92\AppData\Local\pamstamp-re\ghidra-projects`.

## Cibles initiales (par priorité)

1. `.pc` (deck ASCII, échantillons dispo) — forte valeur, tractable.
2. Carte des modules (dumpbin, sans Ghidra).
3. `libcsm_core_dp.dll` (cœur solveur, 140 Mo) — analyse lancée.
4. `pamcsm.exe` (pilotage), `IOlib` (format résultat).

## Rigueur et livrables

- Sous `wiki/pamstamp/`, mêmes conventions : `[SOURCE_ID]`, discipline
  `établi / présumé / non résolu`, français avec accents.
- Chiffrement / crypto : hors périmètre, documenté seulement comme réserve
  d'interopérabilité.

## Laissé au réalisateur

- Fonctions exactes à décompiler dans le cœur (pilotage par symboles/strings).
- Format de résultat selon ce que `IOlib` expose.
