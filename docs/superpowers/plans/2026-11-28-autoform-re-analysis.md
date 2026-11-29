# Analyse RE d'AutoForm AFplus R12F — Plan d'implémentation

> Exécuté sur la branche `feature/autoform-re` (worktree).

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Comprendre le fonctionnement interne d'AutoForm AFplus R12F (pipeline de forming + algos clés) par RE statique/dynamique, en traçant chaque conclusion à une preuve, pour nourrir le workbench FreeCAD.

**Architecture:** Outillage = Ghidra (moteur natif, headless) piloté via le MCP `rea`, appuyé par Procmon (dynamique) et l'`AF_API` (ancre vérité-terrain). Travail par triage : carte des modules d'abord, puis décompilation ciblée, puis format de fichier, puis synthèse. Les livrables sont des documents sourcés sous `wiki/autoform/`, pas du code applicatif.

**Tech Stack:** Ghidra (Java 17), `rea-agents` MCP (Node/npm), Procmon (Sysinternals), Python (scripts d'extraction).

**Spec:** [docs/superpowers/specs/2026-11-28-autoform-re-analysis-design.md](../specs/2026-11-28-autoform-re-analysis-design.md)

## Global Constraints

- **Cadre légal/éthique :** interopérabilité et apprentissage sur logiciel possédé uniquement. Interdits : analyse/contournement de licence ou DRM ; copie verbatim de code propriétaire vers FreeCAD (reprise par ré-implémentation seulement).
- **Traçabilité :** toute affirmation technique porte une preuve `[SOURCE_ID]` = `{binaire}:{adresse|fonction|offset}`.
- **Langue :** docs et messages en français ; noms de fichiers/scripts et commentaires de code en anglais (CLAUDE.md).
- **Binaires :** natifs x64, sans PDB ; gros (28 Mo / 26 Mo) → Ghidra en headless, par lots.
- **Pas de simulation coûteuse** sans estimation préalable (CLAUDE.md).
- **Git :** commits sur `feature/as-p0-core` uniquement ; aucun push main sans validation humaine.

## Review Focus

- **Ghidra lancé interactivement sur 28 Mo** → gel/latence d'heures : toujours passer par `analyzeHeadless`, jamais l'UI pour l'import lourd. (couvert Tâche 1, 4)
- **`rea` setup exécuté depuis le dossier à analyser** → le README avertit de l'inverse : lancer depuis un dossier de confiance distinct. (couvert Tâche 1)
- **Finding sans adresse-preuve** (conclusion « de mémoire ») → chaque fiche doit lier une adresse ; une fiche sans preuve est rejetée. (couvert Tâche 4, 5)
- **Noms RTTI absents sur une fonction clé** → ne pas inventer de sémantique : marquer « non résolu » avec les indices (strings/xrefs). (couvert Tâche 4)
- **Fichier `.af` d'exemple contenant des données projet sensibles** → n'utiliser que des cas de `test/`/`examples`, pas de données client. (couvert Tâche 5)

---

### Task 1: Environnement RE opérationnel

**Files:**
- Create: `tools/re/README.md` (procédure outillage, en anglais)
- Create: `tools/re/ghidra_headless_import.ps1` (wrapper d'import headless)
- Create: `wiki/autoform/00_toolchain.md` (notes d'install + versions)

**Interfaces:**
- Produces: un projet Ghidra `autoform-re` contenant **une** DLL `Persistence_*` décompilée ; le MCP `rea` répond `list tools`.

- [ ] **Step 1: Définir le critère d'acceptation** — `ghidra_headless_import.ps1 <dll>` produit un `.gpr` + un export de la liste des fonctions d'une petite `Persistence_*`, et `npx rea-agents@6.10.1 mcp` démarre et liste ses outils.
- [ ] **Step 2: Vérifier qu'il n'est pas déjà satisfait** — confirmer Ghidra absent (`Get-ChildItem C:\ -Filter ghidra*`) et aucun projet `autoform-re`.
- [ ] **Step 3: Installer Ghidra** (dernière release stable) sous `C:\Tools\ghidra`, en utilisant le Java 17 déjà présent (`C:\Users\ama92\jdk-17\...`). Noter la version exacte dans `00_toolchain.md`.
- [ ] **Step 4: Câbler `rea`** — depuis `C:\Users\ama92\source\repos\rea-tool` (dossier de confiance, **hors** cible), `npx rea-agents setup`, moteur = Ghidra installé. Ne pas lancer depuis le dossier AutoForm.
- [ ] **Step 5: Écrire `ghidra_headless_import.ps1`** — paramètres `-Binary`, `-Project autoform-re`, `-OutDir` ; appelle `analyzeHeadless` avec `-import`, `-postScript` d'export des fonctions. (Copie des flags figée dans le script.)
- [ ] **Step 6: Valider la chaîne** — importer une petite `Persistence_*.dll`, vérifier le `.gpr` et l'export non vides ; via `rea`, décompiler une fonction exportée.
- [ ] **Step 7: Commit** — `git add tools/re wiki/autoform/00_toolchain.md && git commit`.

---

### Task 2: Carte des modules (triage statique)

**Files:**
- Create: `tools/re/extract_pe_metadata.ps1` (exports + imports + taille + RTTI hint par DLL)
- Create: `wiki/autoform/10_module_map.md`

**Interfaces:**
- Consumes: la chaîne de Task 1.
- Produces: `10_module_map.md` = tableau des couches (Business / Presentation / Persistence / Service) avec, par DLL retenue, rôle présumé + **preuve** (exports/strings).

- [ ] **Step 1: Critère d'acceptation** — la carte explique les 4 couches, nomme ≥3 DLL par couche pour Business/Persistence, et chaque rôle cite ≥1 export ou string comme preuve.
- [ ] **Step 2: Écrire `extract_pe_metadata.ps1`** — sur tout `bin\*.dll` (hors `mkl*`/`Qt*`) : exports, imports, taille, présence de symboles RTTI `.?AV` ; sortie CSV.
- [ ] **Step 3: Lancer l'extraction**, trier par couche (préfixe de nom) et par taille.
- [ ] **Step 4: Rédiger `10_module_map.md`** — tableau + graphe de dépendances inter-couches (qui importe qui), chaque affirmation sourcée `[{dll}:export/{nom}]`.
- [ ] **Step 5: Vérifier le critère** (relecture : 4 couches, preuves présentes).
- [ ] **Step 6: Commit.**

---

### Task 3: Trace dynamique d'un run (appui)

**Files:**
- Create: `wiki/autoform/20_runtime_trace.md`

**Interfaces:**
- Consumes: la carte de Task 2 (pour nommer les DLL observées).
- Produces: ordre de chargement des DLL + I/O fichiers lors de l'ouverture/d'un calcul d'un **cas d'exemple**, relié à la carte.

- [ ] **Step 1: Critère d'acceptation** — la trace liste les DLL chargées dans l'ordre pour un cas de `test/`, identifie les fichiers lus/écrits, et pointe la/les DLL Persistence actives à l'ouverture d'un `.af`.
- [ ] **Step 2: Capturer avec Procmon** (filtre sur `AFFormingSolver.exe` / process AutoForm) l'ouverture d'un cas d'exemple **non sensible**. Estimer d'abord le coût si un calcul est lancé (règle CLAUDE.md).
- [ ] **Step 3: Rédiger `20_runtime_trace.md`** — séquence de chargement, I/O, correspondance avec la carte.
- [ ] **Step 4: Vérifier le critère ; Commit.**

---

### Task 4: Décompilation ciblée (solveur + opérateur topo)

**Files:**
- Create: `wiki/autoform/30_solver_pipeline.md`
- Create: `wiki/autoform/31_topo_operator.md`
- Create: `tools/re/ghidra_scripts/export_rtti_and_strings.py` (post-script Ghidra)

**Interfaces:**
- Consumes: Task 1 (chaîne), Task 2 (cibles prioritaires), `AF_API` (ancre).
- Produces: deux fiches d'analyse algorithmique, chaque claim sourcé `[{binaire}:{fonction@adresse}]`.

- [ ] **Step 1: Critère d'acceptation** — chaque fiche décrit la structure de contrôle (boucle principale, sous-étapes) d'**une** fonction cœur, avec ≥5 claims chacun lié à une adresse ; toute zone non comprise est marquée « non résolu ».
- [ ] **Step 2: Importer `AFFormingSolver.exe` et `Business_AFMBaseTopoOperators.dll`** en headless (via Task 1), exécuter le post-script RTTI/strings.
- [ ] **Step 3: Repérer un point d'entrée** via strings/exports/RTTI (p.ex. messages de log d'itération pour le solveur) ; ancrer la lecture du décompilé sur les modèles connus de l'`AF_API` (friction/thermique).
- [ ] **Step 4: Rédiger `30_solver_pipeline.md`** (boucle de résolution, pas de temps, contact) et `31_topo_operator.md` (un opérateur), claims sourcés, limites explicites. **Aucune copie verbatim** — description de mécanisme.
- [ ] **Step 5: Vérifier le critère (preuves + marquages « non résolu ») ; Commit.**

---

### Task 5: Structure du format `.af`

**Files:**
- Create: `wiki/autoform/40_af_format.md`

**Interfaces:**
- Consumes: Task 2 (DLL Persistence), Task 3 (DLL active à l'ouverture).
- Produces: description partielle de la structure d'un `.af` (conteneur, sections repérées), sourcée.

- [ ] **Step 1: Critère d'acceptation** — identifier le type de conteneur (magic/entête), ≥3 sections ou champs repérés, en croisant décompilé Persistence et octets d'un `.af` d'exemple **non sensible**.
- [ ] **Step 2: Analyser** un `.af` de `test/`/`examples` (hexdump + entropie) et les fonctions de parsing de la DLL Persistence active.
- [ ] **Step 3: Rédiger `40_af_format.md`** (ce qui est établi vs hypothèse), sourcé.
- [ ] **Step 4: Vérifier ; Commit.**

---

### Task 6: Synthèse et index

**Files:**
- Create: `wiki/autoform/README.md` (index + méthode + rappel du cadre légal)
- Modify: `MEMORY.md` (pointeur une ligne vers l'analyse AutoForm)

**Interfaces:**
- Consumes: toutes les fiches précédentes.
- Produces: un index navigable ; pistes d'apprentissage pour FreeCAD (sans code).

- [ ] **Step 1: Critère d'acceptation** — `README.md` indexe les fiches 00→40, rappelle la convention `[SOURCE_ID]` et le cadre (pas de DRM, pas de copie), et liste 3–5 enseignements réutilisables côté FreeCAD (en aval).
- [ ] **Step 2: Rédiger l'index + les pistes FreeCAD.**
- [ ] **Step 3: Ajouter le pointeur dans `MEMORY.md`.**
- [ ] **Step 4: Vérifier ; Commit.**
