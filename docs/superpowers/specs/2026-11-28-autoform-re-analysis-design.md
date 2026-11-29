# Analyse par rétro-ingénierie d'AutoForm AFplus R12F

**Date :** 2026-11-28
**Branche :** feature/as-p0-core (exécuté sur la branche feature/autoform-re, worktree)
**Statut :** design — en attente de validation humaine

## Intention et pourquoi

AutoForm AFplus est l'outil de référence en simulation d'emboutissage (forming).
L'objectif est de **comprendre comment il fonctionne en interne** — son pipeline de
simulation et ses algorithmes clés — afin d'apprendre et d'enrichir le workbench
FreeCAD automobile (axe emboutissage de CLAUDE.md). Usage **privé**, sur une
installation **licenciée** présente sur le poste.

C'est de la compréhension de mécanismes à fin d'**interopérabilité et
d'apprentissage** — le cadre que le propre disclaimer de `rea` autorise.

## Objectifs

- Produire une **carte des modules** : quelle DLL fait quoi, et comment les couches
  (Business / Presentation / Persistence / Service) s'appellent.
- Reconstituer la **structure du pipeline de forming** : du chargement d'un cas au
  résultat (étapes, boucle de résolution, gestion du contact/friction).
- Documenter des **algorithmes ciblés** (un opérateur topologique, le cœur du
  solveur) avec, pour chaque affirmation, une **preuve** (adresse/fonction) servant
  de source citée — format `[SOURCE_ID]` comme exigé par CLAUDE.md.
- Décoder la structure du **format de fichier `.af`** via la couche Persistence.

## Non-objectifs / anti-objectifs

- **Aucune** analyse ou contournement de vérifications de licence / DRM.
- **Aucune** copie verbatim de code propriétaire dans FreeCAD — toute reprise se fait
  par **ré-implémentation à partir de la compréhension**, pas par transcription.
- Ne pas décompiler les 512 DLL : l'analyse est pilotée par triage, sur des cibles.
- L'intégration dans FreeCAD elle-même est **en aval** (requêtes séparées).
- Ne pas lancer de simulation coûteuse sans estimation (règle CLAUDE.md).

## Contraintes

- Binaires **natifs x64**, **sans PDB** : noms récupérés via RTTI C++, exports,
  et chaînes. Gros binaires (solveur 28 Mo, topo-operators 26 Mo) → analyse Ghidra
  longue (heures), à lancer en headless/batch.
- Poste : Windows 11, Java 17 présent (requis Ghidra), Node/npm requis par `rea`,
  Python présent.
- Ghidra et Hopper **ne sont pas installés** aujourd'hui.

## Approches considérées

Le choix de couche (quoi analyser) a été arbitré en amont : l'utilisateur a retenu
la **RE profonde (approche C)**. Les approches A (cartographie statique + API
documentée) et B (analyse dynamique) ne sont pas écartées mais deviennent des
**appuis** de C :

- **AF_API** (headers + source C de friction / transfert thermique / post
  one-element) sert d'**ancrage vérité-terrain** : on connaît ces modèles en clair,
  on s'en sert pour calibrer la lecture du décompilé.
- **Procmon / analyse de dépendances** sert à bâtir la carte des modules et à suivre
  quelles DLL se chargent pendant un vrai run.

Choix internes à l'approche C :

| Décision | Options | Retenu | Pourquoi |
|----------|---------|--------|----------|
| Moteur natif | Ghidra / Hopper / IDA | **Ghidra** | Gratuit, scriptable en headless, Java 17 déjà là. Hopper = payant/orienté mac ; IDA = excellent mais coûteux. |
| Accès agent | `rea` MCP / piloter Ghidra à la main | **`rea` MCP** | Accès structuré + traçabilité des preuves par conclusion ; c'est l'outil choisi. |
| Dynamique | Procmon / x64dbg / rien | **Procmon d'abord** | Léger, sans risque, suffit pour la carte des chargements et les I/O fichiers. |

## Plan par phases (le « comment » décidé)

- **Phase 0 — Environnement.** Installer Ghidra ; `npx rea-agents setup` pour câbler
  le MCP ; valider la chaîne sur **une petite DLL** (ex. une `Persistence_*`).
  *(Installation = « build » : ne démarre qu'après validation de ce design.)*
- **Phase 1 — Triage & carte.** Importer les cibles ; extraire exports, classes RTTI,
  chaînes, imports ; produire une **carte des modules** et le graphe d'appels entre
  couches. Livrable : `wiki/autoform/module_map.md`.
- **Phase 2 — Décompilation ciblée.** Boucle cœur du solveur + un opérateur
  topologique ; reconstituer la structure algorithmique, chaque point sourcé.
- **Phase 3 — Format `.af`.** Via les DLL Persistence + échantillons de fichiers.
- **Phase 4 — Synthèse.** Notes sous `wiki/autoform/`, claims sourcés `[SOURCE_ID]`,
  limites explicites. Les portages FreeCAD sont des requêtes séparées.

## Cibles initiales (par priorité)

1. `AFFormingSolver.exe` (solveur — physique, pas de temps, contact)
2. `Business_AFMBaseTopoOperators.dll` (géométrie / topologie)
3. DLL `Persistence_*` (format `.af`, forte valeur d'apprentissage, faible
   sensibilité)
4. `AF_API` (déjà lisible — ancre pour 1 et 2)

## Laissé au réalisateur

- Ordre fin d'exploration à l'intérieur d'une phase, selon ce que le triage révèle.
- Choix des fonctions exactes à décompiler en Phase 2 (pilotage par les symboles).
- Format précis des fiches de preuve (gabarit `[SOURCE_ID]` à fixer en Phase 1).

## Risques

- Temps d'analyse Ghidra sur 28 Mo sans symboles (heures) → headless, par lots.
- Sans PDB, lisibilité dépend du RTTI/strings → acceptable pour du C++ nommé.
- EULA AutoForm : la RE peut être restreinte selon la licence/juridiction ;
  décision et responsabilité de l'utilisateur (usage privé, logiciel possédé).
