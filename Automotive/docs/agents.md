# Agents IA

Chaque agent vit dans `ai/agents/` et expose une méthode `handle(payload)`.

## Agents implémentés

| Agent | Rôle | État |
|---|---|---|
| `ergonomics_agent` | Ergonomie, mannequins H50/F05/H95 | Implémenté |
| `architecture_agent` | Architecture véhicule, cotations principales | Implémenté |

## Agents planifiés (non implémentés)

| Agent | Rôle |
|---|---|
| `design_agent` | Design extérieur, surfaces de style |
| `simulation_agent` | Préparation et lecture de simulations CAE |
| `biw_agent` | Body In White, structure soudée |
| `openings_agent` | Portes, capot, hayon |

Le protocole d'échange est défini dans `ai/protocol.py`.
