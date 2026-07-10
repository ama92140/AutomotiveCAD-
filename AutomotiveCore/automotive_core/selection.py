# -*- coding: utf-8 -*-
"""Helpers de sélection et de liens FreeCAD (compat FreeCAD 1.1).

PIÈGE CENTRAL (vérifié sur FreeCAD 1.1.1) : dans une PropertyLinkSubList,
une entrée « objet entier » doit s'écrire (obj, ('',)) — une entrée
(obj, []) est SILENCIEUSEMENT IGNORÉE à l'assignation. Ces helpers
normalisent à l'écriture et filtrent les subnames vides à la lecture.

Aucun import FreeCADGui au niveau module : la lecture de la sélection GUI
est paresseuse et retourne simplement [] en headless.
"""

from __future__ import annotations

from typing import List, Optional, Sequence, Tuple

from automotive_core import errors

#: forme normalisée « objet entier » pour PropertyLinkSubList (FreeCAD 1.1)
WHOLE_OBJECT_SUB = ("",)


def normalize_subnames(subs) -> Tuple[str, ...]:
    """Nettoie une liste de subnames : retire None et chaînes vides.

    Accepte None, str unique ou séquence. Retourne un tuple (peut être vide).
    """
    if subs is None:
        return ()
    if isinstance(subs, str):
        subs = (subs,)
    return tuple(s for s in subs if s)


def link_entry(obj, subs=None) -> Tuple[object, Tuple[str, ...]]:
    """Construit une entrée de PropertyLinkSubList sûre sous FreeCAD 1.1.

    - subs vide / None / "" → (obj, ('',))   [objet entier, forme qui persiste]
    - subs fournis          → (obj, (subs non vides…))
    """
    if obj is None:
        raise errors.SelectionError("link_entry : objet None")
    cleaned = normalize_subnames(subs)
    return (obj, cleaned if cleaned else WHOLE_OBJECT_SUB)


def link_entries(items) -> List[Tuple[object, Tuple[str, ...]]]:
    """Normalise une liste hétérogène vers des entrées LinkSubList sûres.

    Chaque item peut être : obj seul, (obj, "Sub"), (obj, ""), (obj, [subs…]).
    """
    out = []
    for item in items or []:
        if isinstance(item, (tuple, list)) and len(item) >= 1:
            obj = item[0]
            subs = item[1] if len(item) > 1 else None
        else:
            obj, subs = item, None
        out.append(link_entry(obj, subs))
    return out


def read_links(prop_value) -> List[Tuple[object, List[str]]]:
    """Lit la valeur d'une PropertyLinkSubList en filtrant les subnames vides.

    Retourne [(obj, [subs non vides]), …] — une liste de subs vide signifie
    « objet entier ». Ne lève jamais : les entrées invalides sont ignorées.
    """
    out = []
    for entry in prop_value or []:
        if isinstance(entry, (tuple, list)) and len(entry) >= 1:
            obj = entry[0]
            subs = entry[1] if len(entry) > 1 else ()
        else:
            obj, subs = entry, ()
        if obj is None:
            continue
        out.append((obj, list(normalize_subnames(subs))))
    return out


def current_selection() -> List[Tuple[object, str]]:
    """Sélection GUI courante sous forme [(obj, subname ou ""), …].

    Retourne [] sans erreur en headless ou hors sélection.

    AUCUN import FreeCADGui, même paresseux : si l'interface tourne,
    FreeCADGui est déjà dans sys.modules — on le récupère sans l'importer,
    ce qui garantit qu'automotive_core ne charge jamais la GUI lui-même.
    """
    import sys as _sys

    gui = _sys.modules.get("FreeCADGui")
    if gui is None:
        return []
    try:
        gui_selection = getattr(gui, "Selection", None)
        get_selection_ex = getattr(gui_selection, "getSelectionEx", None)
        if get_selection_ex is None:
            return []
        selection = get_selection_ex()
    except Exception:
        return []
    out = []
    for sel in selection or []:
        obj = getattr(sel, "Object", None)
        if obj is None:
            continue
        subs = list(getattr(sel, "SubElementNames", []) or [])
        if subs:
            out.extend((obj, sub or "") for sub in subs)
        else:
            out.append((obj, ""))
    return out


def selection_link_entries() -> List[Tuple[object, Tuple[str, ...]]]:
    """Sélection GUI courante prête à assigner à une PropertyLinkSubList."""
    return link_entries(current_selection())


def resolve_targets(doc, targets) -> List[Tuple[object, str]]:
    """Résout des cibles nommées [(nom_objet, sub), …] ou ["nom", …] vers
    [(obj, sub), …]. Lève SelectionError si un objet est introuvable —
    utilisé par CommandAPI (agents IA, tests headless)."""
    if doc is None:
        raise errors.SelectionError("resolve_targets : aucun document")
    out = []
    for target in targets or []:
        if isinstance(target, (tuple, list)):
            name = target[0]
            sub = (target[1] if len(target) > 1 else "") or ""
        else:
            name, sub = str(target), ""
        obj = doc.getObject(name)
        if obj is None:
            raise errors.SelectionError(
                "Objet '%s' introuvable dans le document '%s'" % (name, doc.Name)
            )
        out.append((obj, sub))
    return out
