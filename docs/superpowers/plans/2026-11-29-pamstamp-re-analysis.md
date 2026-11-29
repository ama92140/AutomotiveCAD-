# Analyse RE de PAM-STAMP 2022.0 — Plan d'implémentation

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax.

**Goal:** Comprendre PAM-STAMP 2022.0 (format `.pc`, pipeline solveur, un cœur de calcul) par RE statique, findings sourcés, pour apprendre et comparer à AutoForm au bénéfice du workbench FreeCAD.

**Architecture:** Ghidra 12.1.4 headless sur projet sauvegardé `pamstamp-re`, requêtes via `-process -noanalysis` et les scripts réutilisés (SearchStrings/DecompileFunction/FunctionXrefs). Livrables = docs sourcés sous `wiki/pamstamp/`.

**Spec:** [docs/superpowers/specs/2026-11-29-pamstamp-re-analysis-design.md](../specs/2026-11-29-pamstamp-re-analysis-design.md)

## Global Constraints

- Traçabilité `[SOURCE_ID]` = `[{binaire}:{fonction}@{adresse}]` / `[{échantillon}@{offset}]`.
- Discipline fait/inférence : `établi` / `présumé` / `non résolu`.
- Français (docs) avec accents ; scripts/commentaires en anglais.
- Chiffrement/DRM/licence : hors périmètre ; documentés seulement comme réserve.
- Pas de copie verbatim de code propriétaire. Read-only sur l'install et les échantillons.
- Commits sur `feature/pamstamp-re` ; pas de push main sans validation.
- Ghidra : projet `pamstamp-re` @ `C:\Users\ama92\AppData\Local\pamstamp-re\ghidra-projects` ; tas `GHIDRA_HEADLESS_MAXMEM=20G` pour les gros binaires.

## Review Focus

- Un deck `.pc` d'exemple contenant des données sensibles → n'utiliser que les `Solver\users\examples\*.pc` livrés. (T2)
- Claim sur le cœur solveur sans adresse-preuve → chaque fiche lie une adresse ; sinon « non résolu ». (T3)
- Format résultat supposé HDF5/ERF sans preuve → marquer hypothèse tant que non croisé au code `IOlib`. (T2)
- Analyse Ghidra d'un binaire 140 Mo qui échoue en mémoire → tas 20 Go ; si échec, réduire la cible (module plus petit) et le noter. (T3)

---

### Task 1: Outillage + carte des modules PAM-STAMP

**Files:** Create `wiki/pamstamp/00_toolchain.md`, `wiki/pamstamp/10_module_map.md`
(scripts RE déjà copiés dans `tools/re/`).

- [ ] Critère : chaîne headless validée sur une petite DLL PAM-STAMP ; carte expliquant les couches (Binary-64Bit/Solver/GUI/IOlib/…), ≥3 DLL nommées par couche clé, chaque rôle sourcé (export/RTTI/string).
- [ ] `extract_pe_metadata.ps1` sur les répertoires PAM-STAMP → CSV ; rédiger la carte.
- [ ] Noter l'outillage (Ghidra/JDK/heap) dans `00_toolchain.md`. Commit.

### Task 2: Format d'entrée `.pc` (+ résultat si atteignable)

**Files:** Create `wiki/pamstamp/40_pc_format.md`

- [ ] Critère : structure du deck `.pc` ASCII à partir des échantillons (sections/mots-clés, ≥3), croisée au parseur si utile ; une note sur le format résultat (ERF/HDF5) établie ou marquée hypothèse via `IOlib`.
- [ ] Hexdump/lecture des `Solver\users\examples\*.pc` ; repérer la grammaire des blocs. Décompiler le lecteur si nécessaire.
- [ ] Rédiger `40_pc_format.md` sourcé. Commit.

### Task 3: Solveur (cœur `libcsm_core_dp` + pilotage `pamcsm`)

**Files:** Create `wiki/pamstamp/30_solver_pipeline.md`

- [ ] Critère : structure de contrôle d'≥1 fonction cœur du solveur (boucle principale / pas de temps explicite ou implicite), ≥5 claims sourcés, zones non comprises marquées « non résolu ».
- [ ] Sur le projet `pamstamp-re` (cœur déjà importé), repérer la boucle via strings/exports/xrefs ; décompiler ciblé. Comparer brièvement à AutoForm.
- [ ] Rédiger `30_solver_pipeline.md`. Commit.

### Task 4: Synthèse

**Files:** Create `wiki/pamstamp/README.md`

- [ ] Index 00→40, convention `[SOURCE_ID]`, cadre légal, 3–5 pistes FreeCAD + **comparaison AutoForm vs PAM-STAMP**. Commit.
