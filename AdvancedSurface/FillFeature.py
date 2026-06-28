# SPDX-License-Identifier: LGPL-2.1-or-later
# -*- coding: utf-8 -*-

"""
AdvancedSurface — Fill Surface
Équivalent CATIA Surfaces > Fill / NX N-Sided Patch.

Backend : Surface::Filling (C++) wrappant BRepFill_Filling (OCCT).

Contraintes C++ critiques :
  1. BoundaryEdges DOIVENT être dans un ordre CONSÉCUTIF (BRepFill_Filling
     ajoute chaque edge à un test-wire ; une rupture de chaîne lève une
     exception Standard_Failure).
  2. BoundaryFaces[i] = nom du sous-shape Face dans le même objet que
     BoundaryEdges[i]. Format : "FaceN" ou "" (pas de préfixe objet).
  3. BoundaryOrder[i] : 0 = G0 (C0), 1 = G1, 2 = G2.
     G1/G2 nécessite une face de référence (BoundaryFaces[i] non vide).

Propriétés Surface::Filling (C++) utilisées :
  BoundaryEdges   — PropertyLinkSubList : edges de contour dans l'ordre
  BoundaryFaces   — PropertyStringList  : face de tangence par edge ("" = G0)
  BoundaryOrder   — PropertyIntegerList : continuité par edge (0/1/2)

  (UnboundEdges, Points, InitialFace, paramètres algo — gérés par le panneau
   avancé uniquement, non exposés dans le panneau simplifié initial.)
"""

import FreeCAD as App

from advanced_surface_core.results import ensure_result_properties


# ---------------------------------------------------------------------------
# Helpers géométriques
# ---------------------------------------------------------------------------

def _get_edge_endpoints(obj, edge_name):
    """Retourne (start_pt, end_pt) comme App.Vector pour l'edge donnée.

    Lève ValueError si l'edge est fermée ou dégénérée.
    """
    edge = obj.Shape.getElement(edge_name)
    verts = edge.Vertexes
    if len(verts) < 2:
        raise ValueError(
            f"Edge '{edge_name}' est fermée ou dégénérée — "
            "les endpoints ne peuvent pas être extraits."
        )
    return (App.Vector(*verts[0].Point),
            App.Vector(*verts[-1].Point))


def validate_and_sort_entries(entries):
    """Valide et réordonne les entrées pour qu'elles forment une chaîne consécutive.

    Paramètre
    ---------
    entries : list of dict
        Chaque dict : {"obj": DocumentObject, "edge": str, "face": str, "order": int}

    Retourne
    --------
    sorted_entries : list of dict — dans l'ordre consécutif, edges retournées si besoin.
        Une edge retournée a sa propriété "reversed" = True.
    is_closed : bool — True si la chaîne est fermée (dernier → premier).
    warning : str|None — message si la chaîne est brisée.

    Note : si une edge doit être retournée ET a une face de tangence (G1/G2),
    la face est conservée mais un avertissement console est émis car la normale
    de la face pourrait être incorrecte côté OCCT.
    """
    TOL = 1e-4

    if not entries:
        return [], False, None
    if len(entries) == 1:
        return list(entries), False, None

    def pt_start(e):
        try:
            s, _ = _get_edge_endpoints(e["obj"], e["edge"])
            return s
        except Exception:
            return None

    def pt_end(e):
        try:
            _, d = _get_edge_endpoints(e["obj"], e["edge"])
            return d
        except Exception:
            return None

    def dist(p1, p2):
        if p1 is None or p2 is None:
            return float("inf")
        return p1.distanceToPoint(p2)

    sorted_e = [dict(entries[0], reversed=False)]
    remaining = [dict(e, reversed=False) for e in entries[1:]]

    while remaining:
        tail = pt_end(sorted_e[-1]) if not sorted_e[-1].get("reversed") else pt_start(dict(sorted_e[-1], reversed=False))
        # recalcule l'end effectif en tenant compte du sens
        last = sorted_e[-1]
        try:
            s, d = _get_edge_endpoints(last["obj"], last["edge"])
            tail = d if not last.get("reversed") else s
        except Exception:
            tail = None

        found = False
        for i, cand in enumerate(remaining):
            try:
                cs, cd = _get_edge_endpoints(cand["obj"], cand["edge"])
            except Exception:
                # Ne peut pas résoudre → ajoute tel quel
                sorted_e.append(cand)
                remaining.pop(i)
                found = True
                break

            if dist(tail, cs) < TOL:
                # Bon sens
                sorted_e.append(dict(cand, reversed=False))
                remaining.pop(i)
                found = True
                break
            elif dist(tail, cd) < TOL:
                # Sens inverse — on retourne l'edge
                entry_rev = dict(cand, reversed=True)
                if cand["face"]:
                    App.Console.PrintWarning(
                        f"[AdvancedSurface] Fill : edge '{cand['edge']}' retournée pour "
                        f"former la chaîne — la face de tangence '{cand['face']}' est "
                        "conservée mais la normale peut être inversée côté OCCT.\n"
                    )
                sorted_e.append(entry_rev)
                remaining.pop(i)
                found = True
                break

        if not found:
            sorted_e.extend(remaining)
            return sorted_e, False, (
                f"Contour ouvert ou non connexe : "
                f"{len(remaining)} edge(s) non connectée(s). "
                "BRepFill_Filling requiert un contour consécutif fermé."
            )

    # Vérification fermeture
    try:
        first_s, _ = _get_edge_endpoints(sorted_e[0]["obj"], sorted_e[0]["edge"])
        last = sorted_e[-1]
        _, last_d = _get_edge_endpoints(last["obj"], last["edge"])
        tail_pt = last_d if not last.get("reversed") else first_s
        _, true_tail = _get_edge_endpoints(last["obj"], last["edge"])
        effective_tail = first_s if last.get("reversed") else true_tail
        is_closed = dist(effective_tail, first_s) < TOL
    except Exception:
        is_closed = False

    return sorted_e, is_closed, None


def build_surface_filling_args(sorted_entries):
    """Construit les 3 listes pour Surface::Filling depuis les entrées triées.

    Retourne (boundary_edges, boundary_faces, boundary_orders).
    boundary_edges : list of (DocumentObject, "EdgeN")
    boundary_faces : list of str — "FaceN" ou ""
    boundary_orders: list of int — 0/1/2
    """
    boundary_edges = []
    boundary_faces = []
    boundary_orders = []

    for e in sorted_entries:
        boundary_edges.append((e["obj"], e["edge"]))
        boundary_faces.append(e.get("face", "") or "")
        order = e.get("order", 0)
        # G1/G2 sans face → downgrade G0
        if order > 0 and not e.get("face", ""):
            App.Console.PrintWarning(
                f"[AdvancedSurface] Fill : edge '{e['edge']}' demande G{order} "
                "mais aucune face de tangence — downgrade en G0.\n"
            )
            order = 0
        boundary_orders.append(order)

    return boundary_edges, boundary_faces, boundary_orders


# ---------------------------------------------------------------------------
# Factory
# ---------------------------------------------------------------------------

def make_fill_object(doc, name="AdvancedFill"):
    """Crée un objet Surface::Filling (C++) vide et le retourne.

    Surface::Filling est le backend standard FreeCAD pour BRepFill_Filling.
    Il supporte G0/G1/G2 par edge + face de tangence + contraintes internes.
    """
    if doc is None:
        return None

    try:
        obj = doc.addObject("Surface::Filling", name)
    except Exception as exc:
        App.Console.PrintError(
            f"[AdvancedSurface] Fill : impossible de créer Surface::Filling : {exc}\n"
            "Vérifier que le module Surface est compilé et chargé.\n"
        )
        return None

    obj.BoundaryEdges = []
    obj.BoundaryFaces = []
    obj.BoundaryOrder = []
    ensure_result_properties(obj)
    doc.recompute()
    return obj
