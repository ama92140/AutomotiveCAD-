# SPDX-License-Identifier: LGPL-2.1-or-later
# -*- coding: utf-8 -*-

"""
AdvancedSurface — Through Curves
Équivalent NX "Through Curves" / CATIA "Multi-sections Surface (curves only)".

Algorithme OCCT : GeomFill_NSections (via Surface::Sections C++)

Architecture :
  L'objet document créé est un Surface::Sections (C++).
  Ce module fournit la factory + les helpers de sélection + la normalisation d'orientation.

Contrainte OCCT :
  Chaque section doit être UNE SEULE edge (pas un wire multi-edges).
  Si l'utilisateur sélectionne un wire → on extrait ses edges dans l'ordre.
  Toutes les sections doivent avoir la même direction paramétrique (start → end).
  Une section inversée produit une surface tordue ou invalide.

Propriétés de Surface::Sections (C++) :
  NSections  — PropertyLinkSubList : liste de (obj, "EdgeN") en ordre de section
"""

import FreeCAD as App

from advanced_surface_core.results import ensure_result_properties


def _sections_object_type():
    """Retourne le nom de type de l'objet sections selon la version FreeCAD."""
    return "Surface::Sections"


def make_through_curves_object(doc, name="ThroughCurves"):
    """Crée un objet Surface::Sections vide et retourne-le."""
    if doc is None:
        return None

    try:
        obj = doc.addObject(_sections_object_type(), name)
    except Exception as exc:
        App.Console.PrintError(
            f"[AdvancedSurface] Impossible de créer Surface::Sections : {exc}\n"
            "Vérifier que le module Surface est compilé et chargé.\n"
        )
        return None

    obj.NSections = []
    ensure_result_properties(obj)
    doc.recompute()
    return obj


# ---------------------------------------------------------------------------
# Helpers géométriques — résolution d'edges
# ---------------------------------------------------------------------------

def edge_name_in_shape(obj_shape, edge):
    """Trouve le nom OCCT ('EdgeN') d'une edge dans le shape d'un objet.

    Retourne le nom (ex: 'Edge3') ou None si non trouvé.
    """
    for i, e in enumerate(obj_shape.Edges, start=1):
        if edge.isSame(e):
            return f"Edge{i}"
    return None


def edges_from_selection_entry(sel_obj, sub_names):
    """Extrait les (obj, edge_name) depuis une entrée de sélection Gui.

    Retourne une liste de (sel_obj, edge_name_str).
    Si sub_names vide → prend toutes les edges de l'objet entier.
    Si sub_names contient un wire → OrderedEdges du wire.
    Si sub_names contient des edges directement → les retourne.
    """
    if not hasattr(sel_obj, "Shape"):
        return []

    shape = sel_obj.Shape
    result = []

    # Filtre les subnames vides : (obj, ('',)) = « objet entier » sous
    # FreeCAD 1.1 → doit suivre la branche d'expansion de toutes les edges.
    sub_names = [sn for sn in (sub_names or []) if sn]

    if not sub_names:
        for i in range(len(shape.Edges)):
            result.append((sel_obj, f"Edge{i + 1}"))
        return result

    for sn in sub_names:
        sub = shape.getElement(sn)
        if sub.ShapeType == "Edge":
            result.append((sel_obj, sn))
        elif sub.ShapeType == "Wire":
            for edge in sub.OrderedEdges:
                ename = edge_name_in_shape(shape, edge)
                if ename:
                    result.append((sel_obj, ename))
        else:
            App.Console.PrintWarning(
                f"[AdvancedSurface] Through Curves : sous-shape '{sn}' "
                f"({sub.ShapeType}) ignoré. Sélectionner des edges ou wires.\n"
            )

    return result


# ---------------------------------------------------------------------------
# Normalisation d'orientation des sections
# ---------------------------------------------------------------------------

def get_edge_endpoints(obj_ref, edge_name):
    """Retourne (start_point, end_point) comme App.Vector pour l'edge donnée.

    L'ordre start/end correspond à la direction paramétrique naturelle de l'edge
    (paramètre croissant = Vertex[0] → Vertex[-1]).

    Lève une exception si l'edge n'a pas exactement 2 sommets distincts
    (ex : edge circulaire fermée → non applicable).
    """
    shape = obj_ref.Shape
    edge = shape.getElement(edge_name)
    verts = edge.Vertexes
    if len(verts) < 2:
        raise ValueError(
            f"Edge '{edge_name}' est fermée ou dégénérée — "
            "l'orientation ne peut pas être déterminée par les sommets."
        )
    p0 = App.Vector(*verts[0].Point)
    p1 = App.Vector(*verts[-1].Point)
    return p0, p1


def _needs_reversal(prev_start, prev_end, curr_start, curr_end):
    """Retourne True si curr doit être inversée pour aligner sa direction sur prev.

    Stratégie : compare la somme des distances dans les deux cas d'appariement
    des extrémités (même sens vs sens opposé).
    """
    dist_same = (curr_start - prev_start).Length + (curr_end - prev_end).Length
    dist_rev  = (curr_end   - prev_start).Length + (curr_start - prev_end).Length
    return dist_rev < dist_same


def compute_section_orientations(sections):
    """Vérifie la cohérence d'orientation entre sections consécutives.

    Paramètres
    ----------
    sections : list of (DocumentObject, str)
        Liste ordonnée de (obj_ref, edge_name).

    Retourne
    --------
    list of bool
        Un booléen par section.
        False = orientation correcte (ou section de référence).
        True  = section inversée par rapport à la précédente.

    En cas d'erreur géométrique sur une section (edge fermée, etc.),
    la section est marquée False avec un avertissement console.
    """
    if not sections:
        return []

    flags = [False]  # La première section est la référence

    try:
        prev_start, prev_end = get_edge_endpoints(sections[0][0], sections[0][1])
    except Exception as exc:
        App.Console.PrintWarning(
            f"[AdvancedSurface] Through Curves : impossible de lire la section 0 : {exc}\n"
        )
        return [False] * len(sections)

    for i, (obj_ref, ename) in enumerate(sections[1:], start=1):
        try:
            curr_start, curr_end = get_edge_endpoints(obj_ref, ename)
        except Exception as exc:
            App.Console.PrintWarning(
                f"[AdvancedSurface] Through Curves : section {i} ignorée pour orientation : {exc}\n"
            )
            flags.append(False)
            continue

        flip = _needs_reversal(prev_start, prev_end, curr_start, curr_end)
        flags.append(flip)

        # Avance le "prev" dans la direction effective (après correction éventuelle)
        if flip:
            prev_start, prev_end = curr_end, curr_start
        else:
            prev_start, prev_end = curr_start, curr_end

    return flags


def make_reversed_edge_object(doc, obj_ref, edge_name, base_name="TC_Rev"):
    """Crée dans le document un objet Part::Feature contenant l'edge retournée.

    Retourne le nouvel objet.
    L'objet est marqué invisible (objet helper).

    Paramètres
    ----------
    doc        : FreeCAD document
    obj_ref    : DocumentObject source
    edge_name  : str — nom de l'edge dans obj_ref.Shape (ex: 'Edge3')
    base_name  : str — préfixe du nom de l'objet créé
    """
    import Part

    shape = obj_ref.Shape
    edge  = shape.getElement(edge_name)
    rev_edge = edge.reversed()

    new_obj = doc.addObject("Part::Feature", base_name)
    new_obj.Shape = Part.Wire([rev_edge])
    new_obj.Visibility = False
    new_obj.Label = f"[Rev] {obj_ref.Label} {edge_name}"

    App.Console.PrintMessage(
        f"[AdvancedSurface] Through Curves : edge retournée créée → '{new_obj.Name}'\n"
    )
    return new_obj


def apply_orientation_fixes(doc, sections, flags):
    """Crée les objets retournés nécessaires et retourne la liste de sections corrigée.

    Paramètres
    ----------
    doc      : FreeCAD document
    sections : list of (obj_ref, edge_name)
    flags    : list of bool — résultat de compute_section_orientations()

    Retourne
    --------
    list of (obj_ref, edge_name)
        Nouvelle liste où les sections inversées pointent vers des helper objects.
    fixed_count : int
        Nombre de sections corrigées.
    """
    corrected = []
    fixed_count = 0
    created_names = []

    for (obj_ref, ename), flip in zip(sections, flags):
        if flip:
            rev_obj = make_reversed_edge_object(doc, obj_ref, ename)
            created_names.append(rev_obj.Name)
            # L'objet retourné est un Wire mono-edge → Edge1
            corrected.append((rev_obj, "Edge1"))
            fixed_count += 1
        else:
            corrected.append((obj_ref, ename))

    return corrected, fixed_count, created_names
