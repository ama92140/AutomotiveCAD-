# Chaîne d'outils RE — AutoForm AFplus R12F

## Versions installées

| Composant | Version | Emplacement |
|---|---|---|
| Ghidra | 12.1.4 PUBLIC | `C:/Tools/ghidra1214/ghidra_12.1.4_PUBLIC` |
| JDK | 25 (25.0.5.1+2) | `C:/Tools/jdk25/jdk-25.0.5.1+2` |
| rea MCP | enregistré pour `claude_code` (`C:\Users\ama92\.claude.json`) | variables `GHIDRA_INSTALL_DIR` et `JAVA_HOME` propres au serveur |
| Skill REA | installé | — |

Ghidra 12.1 exige un JDK 21 ou supérieur, d'où le JDK 25 dédié (le JDK 17 existant ne convient pas).

## Choix de version

Ghidra 12.2 a été rejeté par rea, qui n'accepte que la branche 12.1.x. Il est conservé uniquement
comme solution de repli.

## Utilisation

- Wrapper headless : `tools/re/ghidra_headless_import.ps1` (voir `tools/re/README.md`).
- Le serveur MCP rea n'est actif qu'après redémarrage de la session Claude Code.
- Ghidra 12 n'embarque pas Jython : le script d'export est en Java (`ExportFunctions.java`).

## Validation

Import de `Persistence_ProcessDefinitionDataInterface.dll` : projet `autoform-re.gpr` créé,
148 fonctions exportées.

## Cadre légal

Interopérabilité et apprentissage uniquement ; l'installation AutoForm est en lecture seule.
