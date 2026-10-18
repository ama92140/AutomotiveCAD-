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

Cadre GSD (apply_fill) : validation typée (AsInputError / diagnostics), ordre
consécutif du contour, affectation des propriétés, recalcul, validation du
résultat, journal des faces/arêtes créées, persistance du niveau d'algorithme.
"""

import FreeCAD as App
import Part

from advanced_surface_core.build import run_build
from advanced_surface_core.diagnostic import AsInputError, AsInternalError
from advanced_surface_core.persist import persist_outcome
from advanced_surface_core.results import ensure_result_properties, persist_result
from advanced_surface_core.tolerance import default_tolerance
from advanced_surface_core.validation import finalize_result

FILL_EXPECTED_TYPES = ("Face", "Shell", "Solid", "Compound")


def _connect_tolerance(tol=None):
    """Distance max entre fin d'une edge et début de la suivante.

    Historiquement 1e-4 mm : c'est ``resolution_length / 10`` (échelle 1).
    """
    return (tol or default_tolerance()).resolution_length * 0.1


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


def validate_and_sort_entries(entries, tol=None, diagnostics=None):
    """Valide et réordonne les entrées pour qu'elles forment une chaîne consécutive.

    Paramètre
    ---------
    entries : list of dict
        Chaque dict : {"obj": DocumentObject, "edge": str, "face": str, "order": int}
    tol : Tolerance, optionnel (défaut : tolérance CGM par défaut).
    diagnostics : DiagnosticCollector, optionnel. S'il est fourni, les avertissements
        y sont ajoutés (typés) au lieu d'être imprimés dans la console.

    Retourne
    --------
    sorted_entries : list of dict — dans l'ordre consécutif, edges retournées si besoin.
        Une edge retournée a sa propriété "reversed" = True.
    is_closed : bool — True si la chaîne est fermée (dernier → premier).
    warning : str|None — message si la chaîne est brisée.

    Note : si une edge doit être retournée ET a une face de tangence (G1/G2),
    la face est conservée mais un avertissement est émis car la normale
    de la face pourrait être incorrecte côté OCCT.
    """
    TOL = _connect_tolerance(tol)

    if not entries:
        return [], False, None
    if len(entries) == 1:
        return list(entries), False, None

    def dist(p1, p2):
        if p1 is None or p2 is None:
            return float("inf")
        return p1.distanceToPoint(p2)

    sorted_e = [dict(entries[0], reversed=False)]
    remaining = [dict(e, reversed=False) for e in entries[1:]]

    while remaining:
        # extrémité effective de la dernière edge, en tenant compte du sens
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
                    _warn(diagnostics, "AS_TANGENCY_FACE_REVERSED",
                          f"Edge '{cand['edge']}' retournée pour former la chaîne : la face de "
                          f"tangence '{cand['face']}' est conservée mais sa normale peut être "
                          "inversée côté OCCT.", cand["edge"])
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

    # Vérification fermeture : la fin effective de la dernière edge rejoint le début effectif de la première
    try:
        first = sorted_e[0]
        fs, fd = _get_edge_endpoints(first["obj"], first["edge"])
        head = fd if first.get("reversed") else fs
        last = sorted_e[-1]
        ls, ld = _get_edge_endpoints(last["obj"], last["edge"])
        tail_pt = ls if last.get("reversed") else ld
        is_closed = dist(tail_pt, head) < TOL
    except Exception:
        is_closed = False

    return sorted_e, is_closed, None


def _warn(diagnostics, code, message, element=None):
    """Avertissement typé si un collecteur est fourni, sinon console (compat)."""
    if diagnostics is not None:
        diagnostics.warning(code, message_fr=message, location="Fill",
                            data={"edge": element} if element else {})
    else:
        App.Console.PrintWarning(f"[AdvancedSurface] Fill : {message}\n")


def build_surface_filling_args(sorted_entries, diagnostics=None):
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
            _warn(diagnostics, "AS_CONTINUITY_DOWNGRADED",
                  f"Edge '{e['edge']}' demande G{order} mais aucune face de tangence : "
                  "dégradée en G0.", e["edge"])
            order = 0
        boundary_orders.append(order)

    return boundary_edges, boundary_faces, boundary_orders


# ---------------------------------------------------------------------------
# Cadre de build GSD
# ---------------------------------------------------------------------------

def _read_fill_inputs(entries, tol):
    """Valide les entrées ; lève AsInputError (jamais de résultat partiel)."""
    entries = list(entries or [])
    if len(entries) < 2:
        raise AsInputError("AS_INPUT_MISSING",
                           "Fill : au moins 2 edges requises (actuellement %d)." % len(entries),
                           location="Fill", data={"edges": len(entries)})
    for e in entries:
        if not e.get("obj") or not str(e.get("edge", "")).startswith("Edge"):
            raise AsInputError("AS_INPUT_INVALID",
                               "Fill : chaque entrée doit désigner une arête ('EdgeN').",
                               location="Fill", data={"edge": str(e.get("edge", ""))})
    return {"entries": entries, "tol": tol}


_INNER_DEVIATION_WARN = 0.01          # mm : above this the surface does not really follow an inner curve


def _check_entries(entries, what):
    for e in entries:
        if not e.get("obj") or not str(e.get("edge", "")).startswith("Edge"):
            raise AsInputError("AS_INPUT_INVALID", "Fill : contrainte %s : arête 'EdgeN' attendue." % what,
                               location="Fill", data={"edge": str(e.get("edge", ""))})


def _report_inner_deviation(shape, inner, diagnostics):
    """Largest distance from the inner constraint curves to the filled surface (samples along each curve)."""
    if not inner or shape is None or shape.isNull():
        return
    worst = 0.0
    for e in inner:
        try:
            edge = e["obj"].Shape.getElement(e["edge"])
            for u in [edge.FirstParameter + (edge.LastParameter - edge.FirstParameter) * k / 8.0 for k in range(9)]:
                worst = max(worst, shape.distToShape(Part.Vertex(edge.valueAt(u)))[0])
        except Exception:
            continue
    if worst > _INNER_DEVIATION_WARN:
        diagnostics.warning("AS_INNER_OFF_SURFACE", location="Fill", data={"deviation": worst},
                            message_fr="Fill : la surface s'écarte de %.4g mm d'une contrainte intérieure." % worst)
    else:
        diagnostics.info("AS_INNER_DEVIATION", location="Fill", data={"deviation": worst},
                         message_fr="Fill : écart maximal aux contraintes intérieures %.3g mm." % worst)


def apply_fill(obj, entries, tol=None, inner=None, points=None):
    """Applique les entrées à un ``Surface::Filling``, recalcule et valide.

    ``entries`` : liste de dicts ``{"obj", "edge", "face", "order"}`` (contour).
    ``inner``   : contraintes intérieures, mêmes dicts (courbes que la surface doit suivre, avec tangence
                  optionnelle) ; ``points`` : liste de ``(objet, "VertexN")`` que la surface doit traverser.
    Retourne ``(OperationResult, BuildOutcome)``. N'ouvre ni ne ferme de transaction
    (c'est le rôle de l'appelant : panneau ou commande API).
    """
    tol = tol or default_tolerance()

    def read_inputs(_feature):
        return _read_fill_inputs(entries, tol)

    def compute(spec, topdata):
        sorted_entries, is_closed, warning = validate_and_sort_entries(
            spec["entries"], tol, topdata.diagnostics)
        if warning:
            topdata.diagnostics.warning("AS_CONTOUR_OPEN", message_fr=warning, location="Fill")
        elif not is_closed:
            topdata.diagnostics.warning(
                "AS_CONTOUR_OPEN", location="Fill",
                message_fr="Contour non fermé : BRepFill_Filling peut échouer ou donner "
                           "un résultat incorrect.")
        edges, faces, orders = build_surface_filling_args(sorted_entries, topdata.diagnostics)
        obj.BoundaryEdges = edges
        obj.BoundaryFaces = faces
        obj.BoundaryOrder = orders
        if inner:
            _check_entries(inner, "inner")
            i_edges, i_faces, i_orders = build_surface_filling_args(inner, topdata.diagnostics)
            obj.UnboundEdges, obj.UnboundFaces, obj.UnboundOrder = i_edges, i_faces, i_orders
        else:
            obj.UnboundEdges, obj.UnboundFaces, obj.UnboundOrder = [], [], []
        if points:
            for item in points:
                if len(item) != 2 or not str(item[1]).startswith("Vertex"):
                    raise AsInputError("AS_INPUT_INVALID", "Fill : un point de passage doit être (objet, 'VertexN').",
                                       location="Fill", data={"point": str(item)})
        obj.Points = list(points or [])
        doc = getattr(obj, "Document", None) or App.ActiveDocument
        doc.recompute()
        shape = getattr(obj, "Shape", None)
        if shape is None or shape.isNull():
            raise AsInternalError("GSMMODELINTERNAL_ERR_2800",
                                  "Fill : Surface::Filling n'a produit aucune forme.",
                                  location="Fill")
        _report_inner_deviation(shape, inner, topdata.diagnostics)
        op = topdata.journal.begin_op("Fill")
        ids = topdata.journal.ids
        topdata.journal.report_creation(op, [ids.next(op, "face") for _ in shape.Faces], role="face")
        topdata.journal.report_creation(op, [ids.next(op, "edge") for _ in shape.Edges], role="edge")
        return shape

    outcome = run_build(obj, read_inputs, compute, feature_uid=str(getattr(obj, "Name", "Fill")),
                        tolerance=tol)
    shape = outcome.shape if outcome.shape is not None else getattr(obj, "Shape", None)
    warnings = [d.message_fr for d in outcome.diagnostics if d.severity.value == "warning"]
    errors = [d.message_fr for d in outcome.errors]
    for message in warnings:
        App.Console.PrintWarning(f"[AdvancedSurface] Fill : {message}\n")
    for message in errors:
        App.Console.PrintError(f"[AdvancedSurface] Fill : {message}\n")
    result = finalize_result(shape, expected_types=FILL_EXPECTED_TYPES, warnings=warnings, errors=errors)
    persist_result(obj, result)
    persist_outcome(obj, outcome)
    return result, outcome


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
