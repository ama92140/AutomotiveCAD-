# SPDX-License-Identifier: LGPL-2.1-or-later
# -*- coding: utf-8 -*-

"""
Automotive Ergonomy — fabriques d'objets FreeCAD (sans interface graphique)

Chaque fonction crée ou modifie des objets d'un document et renvoie ce qu'elle a fait ; les commandes (ErgonomyCommands) ne font
qu'interroger l'utilisateur puis appeler ces fonctions, ce qui les rend testables sans fenêtre.
"""

import FreeCAD as App
import Part

if App.GuiUp:                                           # sans PartGui, les objets Part créés en Python n'ont pas de représentation 3D (grisés, jamais affichés)
    try:
        import PartGui  # noqa: F401
    except ImportError:
        pass

from ergonomy_core import geometry as G
from ergonomy_core import paths as P

PDC_PROPERTY_GROUP = "Poste de conduite"
#: positions provisoires, en mm autour du point H (à remplacer par les valeurs du véhicule étudié)
DEFAULT_HEEL_OFFSET = (300.0, 0.0, -250.0)
DEFAULT_WHEEL_OFFSET = (400.0, 0.0, 300.0)


def _vec(p):
    return p if isinstance(p, App.Vector) else App.Vector(float(p[0]), float(p[1]), float(p[2]))


def _tuple(v):
    return (v.x, v.y, v.z)


# ---------------------------------------------------------------------------
# Poste de conduite
# ---------------------------------------------------------------------------

class PdcProxy:
    """Objet « Poste de conduite » : les trois points de référence et leurs repères visibles."""

    Type = "AutoErgoPDC"

    def __init__(self, obj):
        obj.Proxy = self
        for name, doc in (("HPoint", "Point H (repère ISO 4130, mm)"), ("HeelPoint", "Point talon (mm) — valeur provisoire à remplacer"),
                          ("WheelCenter", "Centre du volant (mm) — valeur provisoire à remplacer")):
            obj.addProperty("App::PropertyVector", name, PDC_PROPERTY_GROUP, doc)

    def execute(self, obj):
        h, heel, wheel = obj.HPoint, obj.HeelPoint, obj.WheelCenter
        shapes = [Part.Vertex(p) for p in (h, heel, wheel)]
        for a, b in ((h, heel), (h, wheel)):
            if (a - b).Length > 1e-9:
                shapes.append(Part.makeLine(a, b))
        obj.Shape = Part.Compound(shapes)

    def onChanged(self, obj, prop):
        pass

    def __getstate__(self):
        return None

    def __setstate__(self, state):
        return None


def find_pdc(doc):
    """Premier poste de conduite du document (None s'il n'y en a pas)."""
    for obj in doc.Objects:
        proxy = getattr(obj, "Proxy", None)
        if getattr(proxy, "Type", "") == PdcProxy.Type or (hasattr(obj, "HPoint") and hasattr(obj, "WheelCenter") and hasattr(obj, "HeelPoint")):
            return obj
    return None


def create_pdc(doc, h_point=(0.0, 0.0, 0.0), heel_point=None, wheel_center=None):
    h = _vec(h_point)
    heel = _vec(heel_point) if heel_point is not None else h + App.Vector(*DEFAULT_HEEL_OFFSET)
    wheel = _vec(wheel_center) if wheel_center is not None else h + App.Vector(*DEFAULT_WHEEL_OFFSET)
    obj = doc.addObject("Part::FeaturePython", "PosteDeConduite")
    obj.Label = "Poste de conduite"
    PdcProxy(obj)
    obj.HPoint, obj.HeelPoint, obj.WheelCenter = h, heel, wheel
    doc.recompute()
    return obj


def h_point_of(doc):
    """Point H du poste de conduite du document, ou l'origine à défaut."""
    pdc = find_pdc(doc)
    return App.Vector(pdc.HPoint) if pdc is not None else App.Vector(0.0, 0.0, 0.0)


def pdc_report(pdc):
    """(grandeurs, texte français) du poste de conduite."""
    m = G.pdc_metrics(_tuple(pdc.HPoint), _tuple(pdc.HeelPoint), _tuple(pdc.WheelCenter))
    text = ("Poste de conduite « %s » :\n"
            "  distance H – talon : %.1f mm (talon %.1f mm sous le point H, pente %.1f°)\n"
            "  distance H – volant : %.1f mm (volant %.1f mm en avant et %.1f mm au-dessus du point H, pente %.1f°)\n"
            "  angle talon – H – volant : %.1f°"
            % (pdc.Label, m["h_to_heel"], m["heel_below_h"], m["heel_slope"], m["h_to_wheel"], m["wheel_ahead_of_h"], m["wheel_above_h"],
               m["wheel_slope"], m["heel_h_wheel_angle"]))
    return m, text


# ---------------------------------------------------------------------------
# Mannequins
# ---------------------------------------------------------------------------

def _group(doc, rank):
    name = "MannequinsRG%s" % rank
    group = doc.getObject(name)
    if group is None:
        group = doc.addObject("App::DocumentObjectGroup", name)
        group.Label = "Mannequins RG%s" % rank
    return group


def _tag(obj, rank, profile, kind):
    for name, value in (("ErgoRank", str(rank)), ("ErgoProfile", profile), ("ErgoKind", kind)):
        obj.addProperty("App::PropertyString", name, "Ergonomie", "Mannequin : %s" % name)
        setattr(obj, name, value)


def _read(path):
    shape = Part.Shape()
    shape.read(path)
    if shape.isNull():
        raise ValueError("fichier illisible ou vide : %s" % path)
    return shape


def import_mannequin(doc, rank, profile, entry, h_point=None):
    """Importe un corps de mannequin (entrée de ``paths.body_files``) ; son origine locale est son point H, posé sur ``h_point``."""
    shape = _read(entry["path"])
    obj = doc.addObject("Part::Feature", "MannequinRG%s_%s" % (rank, profile))
    obj.Label = "Mannequin RG%s %s (%s)" % (rank, profile, entry["kind"])
    obj.Shape = shape
    _tag(obj, rank, profile, entry["kind"])
    obj.Placement = App.Placement(_vec(h_point) if h_point is not None else h_point_of(doc), App.Rotation())
    _group(doc, rank).addObject(obj)
    doc.recompute()
    return obj


def import_references(doc, rank, profile, h_point=None):
    """Importe l'œil et le sommet de la tête du rang ``rank`` ; renvoie la liste des objets créés."""
    labels = {"oeil": "œil", "sommet_tete": "sommet de la tête"}
    out = []
    origin = _vec(h_point) if h_point is not None else h_point_of(doc)
    for key, path in P.reference_files(rank, profile).items():
        obj = doc.addObject("Part::Feature", "RG%s_%s_%s" % (rank, key, profile))
        obj.Label = "RG%s %s %s" % (rank, labels[key], profile)
        obj.Shape = _read(path)
        _tag(obj, rank, profile, key)
        obj.Placement = App.Placement(origin, App.Rotation())
        _group(doc, rank).addObject(obj)
        out.append(obj)
    doc.recompute()
    return out


def mannequin_objects(objects, rank=None):
    """Objets de ``objects`` marqués comme mannequins (du rang ``rank`` si donné)."""
    return [o for o in objects if hasattr(o, "ErgoRank") and (rank is None or str(o.ErgoRank) == str(rank))]


def place_mannequins(objects, h_point, rank=None):
    """Pose les mannequins de ``objects`` sur ``h_point`` (translation seule, repère ISO 4130) ; renvoie leur nombre."""
    chosen = mannequin_objects(objects, rank)
    for obj in chosen:
        obj.Placement = App.Placement(_vec(h_point), App.Rotation())
    return len(chosen)


def reference_point_of(obj):
    """Position (Vector) du premier sommet d'un objet de repère, avec son placement."""
    v = obj.Shape.Vertexes[0].Point if obj.Shape.Vertexes else obj.Shape.BoundBox.Center
    return obj.Placement.multVec(v)


# ---------------------------------------------------------------------------
# Accessibilité
# ---------------------------------------------------------------------------

def make_reach_sphere(doc, center, radius, label="Zone d'atteinte"):
    if radius <= 0.0:
        raise ValueError("le rayon d'atteinte doit être positif")
    obj = doc.addObject("Part::Feature", "ZoneAtteinte")
    obj.Label = label
    obj.Shape = Part.makeSphere(float(radius), _vec(center)).Faces[0]
    try:
        obj.ViewObject.Transparency = 70
    except Exception:
        pass
    doc.recompute()
    return obj


def clearance(doc, a, b):
    """Distance minimale entre les formes de deux objets ; crée le segment correspondant. Renvoie (distance, segment ou None)."""
    if a.Shape.isNull() or b.Shape.isNull():
        raise ValueError("un des objets n'a pas de forme")
    dist, pairs, _info = a.Shape.distToShape(b.Shape)
    segment = None
    if dist > 1e-9 and pairs:
        segment = doc.addObject("Part::Feature", "Degagement")
        segment.Label = "Dégagement %.1f mm" % dist
        segment.Shape = Part.makeLine(pairs[0][0], pairs[0][1])
        doc.recompute()
    return float(dist), segment


# ---------------------------------------------------------------------------
# Mannequin 2D : objet porteur des paramètres
# ---------------------------------------------------------------------------

class Mannequin2DProxy:
    """Objet « Mannequin 2D » : un paramètre FreeCAD par paramètre du modèle (voir ergonomy_core.mannequin2d) et l'habillage du mannequin.

    L'habillage est formé des contours du percentile (fichiers STEP du modèle CATIA) placés sur les segments du squelette (objet lié « Squelette »)."""

    Type = "AutoErgoMannequin2D"

    def __init__(self, obj):
        from ergonomy_core import mannequin2d as M
        obj.Proxy = self
        for spec in M.PARAMETERS:
            obj.addProperty("App::PropertyEnumeration", spec.name, spec.group, spec.description)
            setattr(obj, spec.name, list(spec.values))
            setattr(obj, spec.name, spec.default)
        obj.addProperty("App::PropertyLink", "Squelette", "Habillage", "Squelette sur lequel les contours sont placés")
        obj.addProperty("App::PropertyBool", "Habillage", "Habillage", "Dessine les contours du corps (STEP du percentile, s'ils existent)").Habillage = True
        obj.addProperty("App::PropertyString", "Erreur", "Habillage", "Raison pour laquelle l'habillage n'a pas pu être placé").Erreur = ""
        obj.setEditorMode("Erreur", 1)

    def execute(self, obj):
        obj.Erreur = ""
        skeleton = obj.Squelette
        if skeleton is None or not obj.Habillage:
            obj.Shape = Part.Shape()
            return
        directory = P.contours_dir(str(skeleton.Profil))
        if not directory:
            obj.Shape = Part.Shape()
            return
        try:
            points = skeleton_points(skeleton)
            from ergonomy_core import contours as C
            h = skeleton.HPoint
            edges = []
            for name in C.SEGMENT_SPECS:
                edges.extend(C.placed_edges(name, points, directory, origin=(h.x, h.y, h.z), forward=forward_sign(skeleton)))
            obj.Shape = Part.makeCompound(edges)
        except Exception as exc:
            obj.Erreur = "Habillage non placé : %s" % exc
            obj.Shape = Part.Shape()

    def onChanged(self, obj, prop):
        pass

    def __getstate__(self):
        return None

    def __setstate__(self, state):
        return None


def find_mannequin2d(doc):
    for obj in doc.Objects:
        if getattr(getattr(obj, "Proxy", None), "Type", "") == Mannequin2DProxy.Type:
            return obj
    return None


def create_mannequin2d(doc, values=None):
    obj = doc.addObject("Part::FeaturePython", "Mannequin2D")
    obj.Label = "Mannequin 2D"
    Mannequin2DProxy(obj)
    attach_view_provider(obj)
    if values:
        apply_mannequin2d(obj, values)
    doc.recompute()
    return obj


def read_mannequin2d(obj):
    from ergonomy_core import mannequin2d as M
    return {spec.name: str(getattr(obj, spec.name)) for spec in M.PARAMETERS}


def apply_mannequin2d(obj, values):
    """Applique des valeurs (validées) à l'objet ; renvoie la liste des erreurs de validation (l'objet n'est pas modifié s'il y en a)."""
    from ergonomy_core import mannequin2d as M
    cleaned, errors = M.validate(values)
    if errors:
        return errors
    for name, value in cleaned.items():
        setattr(obj, name, value)
    obj.Document.recompute()
    return []


def export_mannequin2d(obj, path=None, source="interface"):
    """Écrit les valeurs courantes dans le fichier JSON de l'agent ; renvoie le chemin écrit."""
    from ergonomy_core import mannequin2d as M
    path = path or P.mannequin2d_json_path(obj.Document)
    M.write_json(path, M.parameters_document(read_mannequin2d(obj), source))
    return path


def import_mannequin2d(obj, path=None):
    """Lit le fichier JSON de l'agent et l'applique ; renvoie (chemin, erreurs)."""
    from ergonomy_core import mannequin2d as M
    path = path or P.mannequin2d_json_path(obj.Document)
    values, errors = M.read_parameters(path)
    if errors:
        return path, errors
    return path, apply_mannequin2d(obj, values)


# ---------------------------------------------------------------------------
# Mannequin 2D : squelette (ergonomy_core.skeleton)
# ---------------------------------------------------------------------------

class SkeletonProxy:
    """Squelette du mannequin 2D dans le plan XZ du poste de conduite (X vers l'avant, Z vers le haut), recalculé quand le point H, le point talon,
    le percentile ou les angles changent."""

    Type = "AutoErgoSkeleton2D"

    def __init__(self, obj):
        from ergonomy_core import mannequin2d as M
        obj.Proxy = self
        obj.addProperty("App::PropertyEnumeration", "Profil", "Mannequin", "Percentile dont les dimensions sont lues dans la table de conception")
        obj.Profil = list(M.TYPES)
        obj.Profil = "H50"
        obj.addProperty("App::PropertyVector", "HPoint", "Mannequin", "Point H")
        obj.addProperty("App::PropertyEnumeration", "SensAvant", "Mannequin", "Sens de l'avant du véhicule dans le repère du document : +X (repère du mannequin) ou -X (axe X du véhicule vers l'arrière) ; le mannequin est alors retourné autour du point H")
        obj.SensAvant = ["+X", "-X"]
        obj.SensAvant = "+X"
        obj.addProperty("App::PropertyEnumeration", "DimTable", "Mannequin", "Table des dimensions du mannequin : modèle de positionnement (v1.2) ou ensemble pédalier (v2.0)")
        obj.DimTable = ["positionnement_v1_2", "pedalier_v2_0"]
        obj.DimTable = "positionnement_v1_2"
        obj.addProperty("App::PropertyVector", "HeelPoint", "Mannequin", "Point talon")
        obj.addProperty("App::PropertyVector", "HandPoint", "Mannequin", "Point de la main (extrémité de la main sur le volant)")
        obj.addProperty("App::PropertyAngle", "TorsoAngle", "Mannequin", "Inclinaison du buste en arrière de la verticale").TorsoAngle = 25.0
        obj.addProperty("App::PropertyAngle", "ShoeTibiaAngle", "Mannequin", "Angle entre la semelle et le tibia").ShoeTibiaAngle = 93.944
        obj.addProperty("App::PropertyVector", "PedalPoint", "Mannequin", "Point pédale (contact du pied sur la pédale) ; sert quand « Direction de semelle par la pédale » est actif")
        obj.addProperty("App::PropertyBool", "PedalActive", "Mannequin", "Dirige la semelle du talon vers le point pédale (cinématique Libre_Direction_pedale) : l'angle semelle-tibia devient un résultat")
        obj.addProperty("App::PropertyAngle", "SoleAngle", "Mesures", "Angle de la semelle avec l'horizontale (calculé)")
        obj.setEditorMode("SoleAngle", 1)
        for name, text in (("HipAngle", "Angle de la hanche (buste - cuisse)"), ("KneeAngle", "Angle du genou (cuisse - jambe)"),
                           ("AnkleAngle", "Angle de la cheville (tibia - semelle)"), ("ElbowAngle", "Angle du coude (bras - avant-bras)")):
            obj.addProperty("App::PropertyAngle", name, "Mesures", text + " (calculé)")
            obj.setEditorMode(name, 1)
        obj.addProperty("App::PropertyString", "Erreur", "Mesures", "Raison pour laquelle le squelette n'a pas pu être calculé").Erreur = ""
        obj.setEditorMode("Erreur", 1)
        obj.addProperty("App::PropertyString", "Confort", "Mesures", "Angles articulaires hors des limites de moindre inconfort pour la conduite (vide si tous sont dans les limites)").Confort = ""
        obj.setEditorMode("Confort", 1)

    def execute(self, obj):
        from ergonomy_core import skeleton as K
        h = App.Vector(obj.HPoint)
        try:
            points = skeleton_points(obj)
        except (ValueError, KeyError) as exc:
            obj.Erreur = "Squelette impossible : %s" % (("dimension absente : %s" % exc) if isinstance(exc, KeyError) else exc)
            obj.Shape = Part.Shape()
            return
        obj.Erreur = ""
        obj.SoleAngle = points["angle_semelle_horizontale"]
        angles = K.joint_angles(points)
        obj.HipAngle, obj.KneeAngle, obj.AnkleAngle, obj.ElbowAngle = angles["hanche"], angles["genou"], angles["cheville"], angles["coude"]
        from ergonomy_core import comfort as CF
        obj.Confort = CF.out_of_limits(points, float(obj.TorsoAngle.Value if hasattr(obj.TorsoAngle, "Value") else obj.TorsoAngle))

        sign = forward_sign(obj)

        def at(name):
            x, z = points[name]
            return App.Vector(h.x + sign * x, h.y, h.z + z)
        obj.Shape = Part.makeCompound([Part.makeLine(at(a), at(b)) for a, b in K.SEGMENTS])

    def onChanged(self, obj, prop):
        pass

    def __getstate__(self):
        return None

    def __setstate__(self, state):
        return None


def find_skeleton(doc):
    for obj in doc.Objects:
        if getattr(getattr(obj, "Proxy", None), "Type", "") == SkeletonProxy.Type:
            return obj
    return None


def create_skeleton(doc, profile=None, hand_offset=None):
    """Crée le squelette du mannequin 2D au point H du poste de conduite et du type de mannequin du document, dans la posture du modèle CATIA
    (CATIA_POSTURE : talon et main relatifs au point H) ; le poste de conduite est créé s'il n'existe pas. ``hand_offset`` : main relative au point H (mm)."""
    pdc = find_pdc(doc) or create_pdc(doc)
    mannequin = find_mannequin2d(doc)
    obj = doc.addObject("Part::FeaturePython", "SqueletteMannequin2D")
    obj.Label = "Squelette du mannequin 2D"
    SkeletonProxy(obj)
    attach_view_provider(obj)
    obj.Profil = profile or (str(mannequin.type_de_mannequin) if mannequin is not None else "H50")
    h = App.Vector(pdc.HPoint)
    obj.HPoint = h
    posture = catia_posture(str(obj.Profil))
    obj.HeelPoint = h + App.Vector(posture["talon"][0], 0.0, posture["talon"][1])
    obj.HandPoint = h + (App.Vector(*hand_offset) if hand_offset else App.Vector(posture["hand"][0], 0.0, posture["hand"][1]))
    obj.TorsoAngle = posture["torso"]
    obj.ShoeTibiaAngle = posture["shoe_tibia"]
    doc.recompute()
    show_skeleton(obj)
    return obj


def set_h_point(doc, point):
    """Pose le point H (point Hx du véhicule, mm) : met à jour le poste de conduite et le squelette ; le talon et la main suivent (posture relative inchangée)."""
    target = App.Vector(*point)
    pdc = find_pdc(doc) or create_pdc(doc)
    pdc.HPoint = target
    sk = find_skeleton(doc)
    if sk is not None:
        delta = target - App.Vector(sk.HPoint)
        sk.HPoint = target
        sk.HeelPoint = App.Vector(sk.HeelPoint) + delta
        sk.HandPoint = App.Vector(sk.HandPoint) + delta
    doc.recompute()
    return target


def sync_skeleton(doc):
    """Crée le squelette et le mannequin 2D (habillage) s'ils n'existent pas, aligne le percentile du squelette sur celui du mannequin, relie l'habillage
    au squelette, recalcule et affiche ; renvoie le squelette."""
    sk = find_skeleton(doc) or create_skeleton(doc)
    mannequin = find_mannequin2d(doc) or create_mannequin2d(doc)
    if str(sk.Profil) != str(mannequin.type_de_mannequin):
        sk.Profil = str(mannequin.type_de_mannequin)
    if mannequin.Squelette is not sk:
        mannequin.Squelette = sk
    doc.recompute()
    show_skeleton(sk)
    show_dressing(mannequin)
    return sk


def show_skeleton(obj):
    """Rend le squelette visible (trait épais) dans la vue 3D ; sans effet hors interface."""
    try:
        view = obj.ViewObject
        if view is None:
            return
        view.Visibility = True
        try:
            view.DisplayMode = "Wireframe"
        except Exception:
            pass
        view.LineWidth = 3.0
        view.LineColor = (0.1, 0.35, 0.9)
    except Exception:
        pass


class SkeletonViewProvider:
    """Fournisseur de vue Python : sans lui, un Part::FeaturePython créé par script n'a aucun mode d'affichage et n'est jamais dessiné."""

    def __init__(self, vobj):
        vobj.Proxy = self

    def attach(self, vobj):
        self.Object = vobj.Object

    def updateData(self, obj, prop):
        return

    def onChanged(self, vobj, prop):
        return

    def __getstate__(self):
        return None

    def __setstate__(self, state):
        return None


#: posture du modèle CATIA ERGOMAN2D (H50, Libre_Talon_cheville) : talon, main (x vers l'avant, z vers le haut, relatifs au point H), angles
CATIA_POSTURE = {"talon": (710.016449, -298.866), "hand": (330.0, 360.0), "torso": 25.0, "shoe_tibia": 93.944}

#: posture de chaque percentile dans les modèles CATIA (talon et main identiques, l'angle semelle-tibia résulte de la distance talon-pédale de 207 mm)
CATIA_POSTURES = {"H50": CATIA_POSTURE,
                  "H95": {"talon": (710.016183, -298.866199), "hand": (330.0, 360.0), "torso": 25.0, "shoe_tibia": 84.2504177,
                          "pedal": (867.16501613, -164.13222312)}}


def catia_posture(profile):
    """Posture du modèle CATIA pour un percentile (celle du H50 à défaut)."""
    return dict(CATIA_POSTURES.get(profile, CATIA_POSTURE))


def forward_sign(sk):
    """+1 si l'avant du véhicule est vers +X dans le document, -1 sinon (anciens documents : +1)."""
    return -1.0 if getattr(sk, "SensAvant", "+X") == "-X" else 1.0


def skeleton_posture(sk):
    """Posture courante du squelette (mêmes clés que CATIA_POSTURE), relative au point H."""
    h = App.Vector(sk.HPoint)
    s = forward_sign(sk)
    return {"talon": (s * (sk.HeelPoint.x - h.x), sk.HeelPoint.z - h.z), "hand": (s * (sk.HandPoint.x - h.x), sk.HandPoint.z - h.z),
            "torso": float(sk.TorsoAngle.Value if hasattr(sk.TorsoAngle, "Value") else sk.TorsoAngle),
            "shoe_tibia": float(sk.ShoeTibiaAngle.Value if hasattr(sk.ShoeTibiaAngle, "Value") else sk.ShoeTibiaAngle),
            "pedal": (s * (sk.PedalPoint.x - h.x), sk.PedalPoint.z - h.z) if getattr(sk, "PedalActive", False) else None}


def set_skeleton_posture(sk, posture):
    """Applique une posture (clés de CATIA_POSTURE, relative au point H) au squelette et le recalcule."""
    h = App.Vector(sk.HPoint)
    s = forward_sign(sk)
    sk.HeelPoint = App.Vector(h.x + s * posture["talon"][0], h.y, h.z + posture["talon"][1])
    sk.HandPoint = App.Vector(h.x + s * posture["hand"][0], h.y, h.z + posture["hand"][1])
    sk.TorsoAngle = float(posture["torso"])
    sk.ShoeTibiaAngle = float(posture["shoe_tibia"])
    pedal = posture.get("pedal")
    if pedal is not None:
        sk.PedalPoint = App.Vector(h.x + s * pedal[0], h.y, h.z + pedal[1])
    sk.PedalActive = pedal is not None
    sk.Document.recompute()
    show_skeleton(sk)


def skeleton_points(sk):
    """Points articulaires {nom: (x, z)} du squelette (repère du point H) ; ValueError / KeyError si la posture est impossible ou si une dimension manque."""
    from ergonomy_core import skeleton as K
    h = App.Vector(sk.HPoint)

    s = forward_sign(sk)

    def rel(p):
        return (s * (p.x - h.x), p.z - h.z)
    pedal = rel(sk.PedalPoint) if getattr(sk, "PedalActive", False) else None
    return K.solve(K.dimensions_for(str(sk.Profil), str(getattr(sk, "DimTable", "positionnement_v1_2"))), rel(sk.HeelPoint), rel(sk.HandPoint), float(sk.TorsoAngle), float(sk.ShoeTibiaAngle), pedal)


def attach_view_provider(obj):
    """Fournisseur de vue Python (sans lui un Part::FeaturePython n'a aucun mode d'affichage) ; sans effet hors interface graphique."""
    try:
        if obj.ViewObject is not None:
            SkeletonViewProvider(obj.ViewObject)
    except Exception:
        pass


def show_dressing(obj):
    """Affiche l'habillage (contours) en trait fin, sous le squelette."""
    try:
        view = obj.ViewObject
        if view is None:
            return
        view.Visibility = True
        try:
            view.DisplayMode = "Wireframe"
        except Exception:
            pass
        view.LineWidth = 1.5
        view.LineColor = (0.85, 0.2, 0.75)
    except Exception:
        pass
