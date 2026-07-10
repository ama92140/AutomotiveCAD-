# ADR-004 — `AutomotiveCommands.py` = registre uniquement

- **Statut** : Accepté
- **Date** : 2026-04-09
- **Portée** : séparation entre câblage des commandes et leur implémentation

## Contexte

Le fichier racine `AutomotiveCommands.py` fait aujourd'hui **deux
choses** :

1. **Registre / câblage** : listes `general_commands()`,
   `domain_commands()`, `register_commands()`, `activate_domain()`,
   `toggle_ai_assistant()`, chargement du dock multi-domaines.
2. **Implémentation de commandes** : classes `_NewVehicleCommand`,
   `_SuspensionXZCommand`, `_ToggleDockCommand`, `_TextDomainCommand`
   (logique `Activated()`, fallback de création, gestion d'erreur).

Cette dualité rend le fichier long, mélange les responsabilités et
contredit la convention « une commande = un fichier dans `commands/` »
appliquée à `cmd_new_vehicle.py` et `cmd_suspension_xz.py`.

## Décision

`AutomotiveCommands.py` devient **un registre et rien d'autre**. Il
contient uniquement :

- les listes des commandes (`general_commands`, `domain_commands`,
  `general_toolbar_commands`),
- l'enregistrement auprès de `FreeCADGui.addCommand` dans
  `register_commands()`,
- les helpers de cycle de vie du dock domaine
  (`ensure_domain_dock`, `toggle_ai_assistant`, `activate_domain`,
  `get_active_domain`),
- le chargement du module du dock IA.

Toutes les classes `_*Command` sont déplacées dans `commands/cmd_*.py`
à raison d'un fichier par commande :

- `commands/cmd_new_vehicle.py` — déjà en place.
- `commands/cmd_suspension_xz.py` — déjà en place.
- `commands/cmd_toggle_ai_dock.py` — à créer (ex-`_ToggleDockCommand`).
- `commands/cmd_domain.py` — à créer (ex-`_TextDomainCommand`, fabrique
  de commandes domaine).

## Règle de migration

Cette migration est **progressive**, pas big-bang :

- Chaque commande est déplacée **la prochaine fois qu'on la touche**
  pour une autre raison.
- Le commit qui déplace une commande ne fait que ça (pas de
  refactorisation du contenu de la commande dans le même commit).
- Tant qu'une commande n'a pas été déplacée, son implémentation reste
  dans `AutomotiveCommands.py` sans régression.

## Conséquences

- Aucun changement d'API utilisateur (les noms de commandes
  `Automotive_NewVehicle`, `Automotive_Domain_Ergonomie`, etc. sont
  préservés).
- `AutomotiveCommands.py` décroît à chaque migration.
- La lecture d'une commande se fait en un seul fichier `commands/cmd_*.py`.
- Les imports entre `AutomotiveCommands.py` et `commands/` restent des
  imports absolus (ADR-001).

## Références

- `AutomotiveCommands.py`
- `commands/cmd_new_vehicle.py`, `commands/cmd_suspension_xz.py`
- ADR-001
