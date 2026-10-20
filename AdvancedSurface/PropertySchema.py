# SPDX-License-Identifier: LGPL-2.1-or-later
# -*- coding: utf-8 -*-

"""
AdvancedSurface — Schéma des propriétés d'une feature (interface déclarative, §11.2)

Déduit d'un objet FreeCAD la liste de ses champs éditables (groupe « AdvancedSurface », hors propriétés de
résultat), leur type d'éditeur, leurs choix et leur info-bulle ; convertit valeurs FreeCAD <-> valeurs simples ;
remplit les champs de sélection depuis la sélection courante ; filtre les liens inutiles selon le sous-type.
Aucun import Qt/FreeCADGui : testable en console.
"""

from dataclasses import dataclass, field

GROUP = "AdvancedSurface"

#: propriétés techniques ajoutées par le cadre de build (jamais éditées à la main)
RESULT_PROPERTIES = frozenset({
    "OperationSuccess", "OperationWarnings", "OperationErrors", "OperationMetricsJson", "ValidationStatusJson",
    "AsAlgoLevel", "AsDiagnosticsJson", "AsJournalJson",
})

_KINDS = {
    "App::PropertyLinkSub": "link",
    "App::PropertyLinkSubList": "linklist",
    "App::PropertyLinkList": "objlist",
    "App::PropertyFloat": "float",
    "App::PropertyFloatConstraint": "float",
    "App::PropertyDistance": "float",
    "App::PropertyInteger": "int",
    "App::PropertyBool": "bool",
    "App::PropertyEnumeration": "enum",
    "App::PropertyVector": "vector",
    "App::PropertyVectorList": "vectorlist",
    "App::PropertyFloatList": "floatlist",
}

SELECTION_KINDS = ("link", "linklist", "objlist")

#: liens nécessaires par sous-type du Point (les autres champs de sélection sont masqués)
POINT_LINKS = {
    "Coordonnées": (), "Entre deux points": (), "Sur plan": ("RefPlane",), "Sur courbe": ("Line1",),
    "Centre": ("Line1",), "Tangent": ("Line1",), "Extrémité": ("Line1",),
}


#: Champs affichés par sous-type pour les features à plusieurs modes de création (comme la boîte « Définition de point » de
#: CATIA : on choisit le type en haut, seuls les champs de ce type s'affichent). ``SubType`` est toujours affiché en tête ;
#: ``COMMON`` s'ajoute à tous les sous-types. Un sous-type absent de la table affiche tous les champs.
SUBTYPE_FIELDS = {
    "Point": {
        "Coordonnées": ("Point1", "RefPoint", "RefAxes"),
        "Sur courbe": ("Line1", "UseRatio", "Distance", "Ratio", "FromEnd"),
        "Sur plan": ("RefPlane", "Point1"),
        "Entre deux points": ("Point1", "Point2", "Ratio"),
        "Centre": ("Line1",),
        "Tangent": ("Line1", "Direction", "Solution"),
        "Extrémité": ("Line1", "FromEnd"),
    },
    "Plane": {
        "3 points": ("Point1", "Point2", "Point3"),
        "Point et normale": ("Point1", "Normal"),
        "Équation": ("Equation",),
        "2 droites": ("Line1", "Line2"),
        "Point et droite": ("Point1", "Line1"),
        "Décalage": ("RefPlane", "Distance"),
        "Angle": ("RefPlane", "Line1", "Angle"),
        "Moyen": ("Points",),
    },
    "Line": {
        "Point-Point": ("Point1", "Point2", "UseExtents"),
        "Point-Direction": ("Point1", "Direction"),
        "Angle": ("Line1", "Point1", "Angle"),
        "Bissectrice": ("Line1", "Line2", "Solution"),
        "Normale à un plan": ("RefPlane", "Point1"),
    },
    "Circle": {
        "Centre-Rayon": ("Center", "Normal", "Radius"),
        "Centre-Point": ("Center", "Point1", "Normal"),
        "3 points": ("Point1", "Point2", "Point3"),
        "2 points-Rayon": ("Point1", "Point2", "Radius", "Normal", "Side"),
        "Centre-Axe": ("Point1", "Line1"),
        "Bitangent-Rayon": ("Line1", "Line2", "Radius", "Solution"),
        "Tritangent": ("Line1", "Line2", "Line3", "Solution"),
    },
}

#: champs communs à tous les sous-types d'une feature
COMMON = {
    "Plane": ("Size",),
    "Line": ("Length1", "Length2"),
    "Circle": ("StartAngle", "EndAngle"),
}

#: libellé du sélecteur de sous-type
SUBTYPE_LABEL = {"Point": "Type de point :", "Plane": "Type de plan :", "Line": "Type de droite :", "Circle": "Type de cercle :"}


@dataclass
class FieldSpec:
    name: str
    kind: str
    label: str
    tooltip: str = ""
    choices: list = field(default_factory=list)


#: champs de sélection facultatifs : texte affiché tant que rien n'est choisi (comme « Défaut (Origine) » de CATIA)
DEFAULT_PLACEHOLDERS = {"RefPoint": "Défaut (Origine)", "RefAxes": "Par défaut (Absolu)"}

#: type d'élément attendu par les champs de sélection sans ambiguïté (les autres acceptent arête, face ou objet entier) :
#: un clic sur un autre type d'élément est refusé avec un message (sélection depuis la vue 3D)
EXPECTED_SUB = {"Face1": "Face", "Face2": "Face", "RefPlane": "Face", "RefSurface": "Face", "TargetSurface": "Face",
                "Support1": "Face", "Support2": "Face", "RefPoint": "Vertex", "Points": "Vertex"}


def expected_sub(name):
    return EXPECTED_SUB.get(name, "")


#: champs regroupés sous l'intitulé « Référence »
REFERENCE_FIELDS = ("RefPoint", "RefAxes")

DIALOG_TITLE = {"Point": "Définition de point", "Plane": "Définition de plan", "Line": "Définition de droite",
                "Circle": "Définition de cercle"}


def dialog_title(kind, default):
    return DIALOG_TITLE.get(kind, default)


def subtype_label(kind, default):
    return SUBTYPE_LABEL.get(kind, default)


def _label(name, doc):
    """Texte du champ : la documentation de la propriété (courte) ou, à défaut, le nom."""
    text = (doc or "").strip()
    return text if text else name


def describe(obj):
    """Champs éditables de ``obj`` dans l'ordre de déclaration des propriétés."""
    fields = []
    for name in obj.PropertiesList:
        if name in RESULT_PROPERTIES:
            continue
        try:
            if obj.getGroupOfProperty(name) != GROUP:
                continue
            kind = _KINDS.get(obj.getTypeIdOfProperty(name))
        except Exception:
            continue
        if kind is None:
            continue
        doc = obj.getDocumentationOfProperty(name)
        choices = list(obj.getEnumerationsOfProperty(name)) if kind == "enum" else []
        fields.append(FieldSpec(name, kind, _label(name, doc), doc or "", choices))
    # FreeCAD ne conserve pas l'ordre de déclaration : le type d'abord, puis les éléments à sélectionner, puis les paramètres
    rank = lambda f: 0 if f.name == "SubType" else 1 if f.kind in SELECTION_KINDS else 2                # noqa: E731
    return sorted(fields, key=lambda f: (rank(f), f.name))


def row_order(entry_kind, fields):
    """Ordre des lignes du panneau. Features à modes : le type, puis les champs dans l'ordre de première apparition dans la
    table des sous-types (X, Y, Z puis le bloc Référence pour un point par coordonnées…), puis les champs communs."""
    table = SUBTYPE_FIELDS.get(entry_kind)
    if table is None:
        return list(fields)
    order = ["SubType"]
    for names in table.values():
        order.extend(n for n in names if n not in order)
    order.extend(n for n in COMMON.get(entry_kind, ()) if n not in order)
    by_name = {f.name: f for f in fields}
    ordered = [by_name[n] for n in order if n in by_name]
    return ordered + [f for f in fields if f.name not in order]


def required_links(entry_kind, obj):
    """Noms des liens utiles pour le sous-type courant, ou None quand aucun filtrage ne s'applique."""
    sub = str(getattr(obj, "SubType", ""))
    if entry_kind == "Point":
        return POINT_LINKS.get(sub)
    if entry_kind in ("Plane", "Line", "Circle"):
        try:
            from WireframeFeatures import _REQUIRED_LINKS
            return _REQUIRED_LINKS.get(entry_kind, {}).get(sub)
        except Exception:
            return None
    return None


def visible_fields(entry_kind, obj, fields):
    """Champs à afficher. Features à modes de création : seul le contenu du type choisi (``SUBTYPE_FIELDS``) ;
    sinon les liens non nécessaires au sous-type sont masqués."""
    table = SUBTYPE_FIELDS.get(entry_kind)
    if table is not None:
        names = table.get(str(getattr(obj, "SubType", "")))
        if names is not None:
            order = ["SubType"] + list(names) + list(COMMON.get(entry_kind, ()))          # ordre de la table
            by_name = {f.name: f for f in fields}
            return [by_name[n] for n in order if n in by_name]
    needed = required_links(entry_kind, obj) if entry_kind else None
    if needed is None:
        return list(fields)
    return [f for f in fields if f.kind not in SELECTION_KINDS or f.name in needed]


# ---------------------------------------------------------------------------
# valeurs
# ---------------------------------------------------------------------------

def _sub_of(subs):
    if isinstance(subs, str):
        return subs
    subs = [s for s in (subs or []) if s]
    return subs[0] if subs else ""


def get_value(obj, spec):
    """Valeur simple du champ : liens -> (objet, sous-élément) ; vecteurs -> (x, y, z)."""
    raw = getattr(obj, spec.name)
    if spec.kind == "link":
        if not raw or not raw[0]:
            return None
        return (raw[0], _sub_of(raw[1] if len(raw) > 1 else ""))
    if spec.kind == "linklist":
        out = []
        for item in raw or []:
            out.append((item[0], _sub_of(item[1])))
        return out
    if spec.kind == "objlist":
        return list(raw or [])
    if spec.kind == "vector":
        return (raw.x, raw.y, raw.z)
    if spec.kind == "vectorlist":
        return [(v.x, v.y, v.z) for v in raw or []]
    if spec.kind == "floatlist":
        return [float(x) for x in raw or []]
    if spec.kind in ("float",):
        return float(raw)
    if spec.kind == "int":
        return int(raw)
    if spec.kind == "bool":
        return bool(raw)
    return str(raw)


def set_value(obj, spec, value):
    """Écrit ``value`` (forme de ``get_value``) dans la propriété ; True si la valeur a changé."""
    if get_value(obj, spec) == value:
        return False
    import FreeCAD as App
    if spec.kind == "link":
        setattr(obj, spec.name, None if value is None else (value[0], value[1]))
    elif spec.kind == "linklist":
        setattr(obj, spec.name, [(o, [s] if s else [""]) for o, s in value])
    elif spec.kind == "objlist":
        setattr(obj, spec.name, list(value))
    elif spec.kind == "vector":
        setattr(obj, spec.name, App.Vector(*value))
    elif spec.kind == "vectorlist":
        setattr(obj, spec.name, [App.Vector(*v) for v in value])
    elif spec.kind == "floatlist":
        setattr(obj, spec.name, [float(x) for x in value])
    else:
        setattr(obj, spec.name, value)
    return True


def parse_vectors(text):
    """Texte « x y z » par ligne -> liste de triplets ; ValueError avec la ligne fautive."""
    out = []
    for number, line in enumerate(text.splitlines(), 1):
        line = line.strip().replace(";", " ").replace(",", " ")
        if not line:
            continue
        parts = line.split()
        if len(parts) != 3:
            raise ValueError("ligne %d : trois nombres attendus" % number)
        try:
            out.append(tuple(float(p) for p in parts))
        except ValueError:
            raise ValueError("ligne %d : nombre invalide" % number) from None
    return out


def parse_floats(text):
    try:
        return [float(p) for p in text.replace(";", " ").replace(",", " ").split()]
    except ValueError:
        raise ValueError("nombre invalide") from None


# ---------------------------------------------------------------------------
# remplissage depuis la sélection
# ---------------------------------------------------------------------------

def autofill(fields, selection, already=()):
    """Affecte la sélection aux champs de sélection, dans l'ordre : chaque lien simple prend l'élément suivant,
    la première liste prend tout le reste. ``selection`` : liste de (objet, [sous-éléments]).
    Retourne {nom: valeur} (formes de ``get_value``)."""
    items = []
    for obj, subs in selection:
        subs = [s for s in (subs or []) if s]
        if subs:
            items.extend((obj, s) for s in subs)
        else:
            items.append((obj, ""))
    out = {}
    for f in fields:
        if f.name in already or f.kind not in SELECTION_KINDS or not items:
            continue
        if f.kind == "link":
            out[f.name] = items.pop(0)
        elif f.kind == "linklist":
            out[f.name] = list(items)
            items.clear()
        else:                                          # objlist : objets distincts
            seen, objs = set(), []
            for o, _s in items:
                if o.Name not in seen:
                    seen.add(o.Name)
                    objs.append(o)
            out[f.name] = objs
            items.clear()
    return out
