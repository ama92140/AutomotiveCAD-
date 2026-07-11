# -*- coding: utf-8 -*-
"""automotive_core — socle technique commun des workbenches CAO automobile.

Briques partagées, adoptées PROGRESSIVEMENT par Automotive, Architecture
Latérale et AdvancedSurface (aucune obligation de migration immédiate) :

- errors        : ErrorManager centralisé + exceptions typées ;
- transactions  : TransactionGuard (une action = une transaction = un undo) ;
- commands      : BaseCommand minimal + Result + registre headless ;
- selection     : helpers sélection / PropertyLinkSubList (compat FreeCAD 1.1) ;
- geomkit       : helpers géométriques Part purs ;
- command_api   : façade programmatique (future connexion agents IA).
- telemetry     : mesures locales opt-in, anonymisées et sans réseau.

RÈGLE ABSOLUE : aucun module de ce package n'importe FreeCADGui ni Qt
(vérifié par tests/test_automotive_core_errors.py, scan AST).
Tout est exécutable sous FreeCADCmd.

Mise à disposition au runtime FreeCAD : les Init.py des workbenches ajoutent
le dossier AutomotiveCore/ à sys.path (résolution des junctions par realpath).
"""

__version__ = "0.1.0"
