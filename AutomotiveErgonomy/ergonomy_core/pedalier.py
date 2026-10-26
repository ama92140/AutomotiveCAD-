# SPDX-License-Identifier: LGPL-2.1-or-later
# -*- coding: utf-8 -*-

"""
Automotive Ergonomy — pédalier dans le document FreeCAD : import des exports CATIA de l'ensemble pédalier et pose du mannequin 2D sur la pédale

Un groupe « Pédalier » porte le point H du véhicule et les données (JSON) ; une forme par pédale (accélérateur, débrayage, frein, repose-pied) montre, dans son
plan Y, le point talon, l'axe d'articulation et les contacts de début et de fin de course. Repère du véhicule : x vers l'arrière, z vers le haut, mm.
"""

import json

import FreeCAD as App
import Part

from ergonomy_core import builders as B
from ergonomy_core import catia_export as X
from ergonomy_core import pedal as PD

GROUP = "Pedalier"
LABELS = {"accelerateur": "Accélérateur", "debrayage": "Débrayage", "frein": "Frein", "repose_pied": "Repose-pied"}


def find_group(doc):
    obj = doc.getObject(GROUP)
    return obj if obj is not None and hasattr(obj, "Donnees") else None


def _group(doc):
    group = find_group(doc)
    if group is None:
        group = doc.addObject("App::DocumentObjectGroup", GROUP)
        group.Label = "Pédalier"
        group.addProperty("App::PropertyVector", "HPoint", "Pédalier", "Point H du véhicule (X_HX, Y_HX, Z_HX de l'ergonomie transversale)")
        group.addProperty("App::PropertyVector", "H95Point", "Pédalier", "Point H du percentile H95 (X_H95, Y_HX, Z_H95), s'il est donné")
        group.addProperty("App::PropertyString", "Donnees", "Pédalier", "Données des exports CATIA (JSON)").Donnees = "{}"
    return group


def _stored(group):
    try:
        return json.loads(group.Donnees or "{}")
    except ValueError:
        return {}


def _pedal_shape(role, d, y):
    """Forme d'une pédale dans son plan Y : sommets (talon, articulation, contacts) et segments articulation - contact."""
    def vec(p):
        return App.Vector(p[0], y, p[1])
    if role == "accelerateur":
        points = [d.get("talon"), d.get("articulation")]
        pairs = []
        for c in d.get("contacts", {}).values():
            points += [c.get("debut"), c.get("fin")]
            pairs += [(d.get("articulation"), c.get("debut")), (d.get("articulation"), c.get("fin"))]
    elif role == "debrayage":
        points = [d.get("talon_debut"), d.get("talon_fin"), d.get("articulation"), d.get("milieu_patin_debut"), d.get("milieu_patin_fin")]
        pairs = [(d.get("articulation"), d.get("milieu_patin_debut")), (d.get("articulation"), d.get("milieu_patin_fin"))]
    elif role == "frein":
        points = [d.get("talon_debut"), d.get("talon_fin"), d.get("articulation"), d.get("contact_debut"), d.get("contact_fin"), d.get("milieu_debut"), d.get("milieu_fin")]
        pairs = [(d.get("articulation"), d.get("contact_debut")), (d.get("articulation"), d.get("contact_fin"))]
    else:
        points, pairs = [d.get("talon"), d.get("h95")], []

    def ok(p):
        return p is not None and None not in p
    shapes = [Part.Vertex(vec(p)) for p in points if ok(p)]
    shapes += [Part.makeLine(vec(a), vec(b)) for a, b in pairs if ok(a) and ok(b)]
    return Part.makeCompound(shapes) if shapes else None


def _extract(role, data):
    return {"accelerateur": PD.accelerator, "debrayage": PD.clutch, "frein": PD.brake, "repose_pied": PD.footrest}[role](data)


def import_files(doc, paths):
    """Importe des exports CATIA de l'ensemble pédalier (le rôle de chacun est reconnu d'après ses paramètres) ; renvoie ``(texte, [objets créés])``.
    Un export déjà importé est remplacé ; les exports de rôle inconnu sont signalés."""
    group = _group(doc)
    store = _stored(group)
    created, notes = [], []
    for path in paths:
        data = X.load(path)
        role = PD.classify(data)
        if not role:
            notes.append("%s : rôle non reconnu (ni accélérateur, débrayage, frein, repose-pied ni ergonomie transversale)" % path)
            continue
        if role == "transversale":
            h = PD.h_point(data)
            if h["HX"] is not None:
                group.HPoint = App.Vector(*h["HX"])
                if h["H95"] is not None:
                    group.H95Point = App.Vector(h["H95"][0], h["HX"][1], h["H95"][1])
                params = PD.parameters(data)
                store["glissiere"] = {"angle": params.get("Angle_de_glissiere", 4.0), "course_H95": params.get("Course_H95"), "course_H05": params.get("Course_H05")}
                notes.append("Ergonomie transversale : point H (%.1f ; %.1f ; %.1f)" % h["HX"])
            else:
                notes.append("Ergonomie transversale : point H absent")
            continue
        d = _extract(role, data)
        store[role] = d
        y = d.get("plan_y") if role == "accelerateur" else d.get("y")
        shape = _pedal_shape(role, d, y if y is not None else 0.0)
        label = "Pédale : " + LABELS[role]
        for old in [o for o in group.Group if o.Label == label]:
            doc.removeObject(old.Name)
        if shape is not None:
            obj = doc.addObject("Part::Feature", "Pedale_" + role)
            obj.Label = label
            obj.Shape = shape
            group.addObject(obj)
            created.append(obj)
        notes.append("%s importé" % LABELS[role])
    group.Donnees = json.dumps(store)
    doc.recompute()
    return "\n".join(notes), created


def _project(doc, group, store):
    """(paramètres du projet, point Hx de référence) : le Hx et la loi de glissière du projet (``projet_doc``) l'emportent ; tant que le projet n'est pas instancié, le Hx et
    la glissière viennent de l'export du pédalier importé (valeurs génériques du modèle CATIA), à défaut des valeurs génériques de ``projet``."""
    from ergonomy_core import projet_doc as PJ
    project = PJ.get(doc)
    ref = App.Vector(*project["hx"]) if project["hx"] is not None else (App.Vector(group.HPoint) if group is not None and group.HPoint.Length > 0 else None)
    if not project["instantiated"]:
        slide = store.get("glissiere", {})
        if slide.get("angle") is not None:
            project["slide_angle"] = slide["angle"]
        if slide.get("course_H95") is not None:
            project["travel"]["H95"] = slide["course_H95"]
    return project, ref


def place_mannequin(doc, profile=None, stage="debut", table="positionnement_v1_2", heel="accelerateur"):
    """Pose le mannequin 2D sur la pédale d'accélérateur : point H du percentile (sur la droite de la glissière à partir du Hx de référence), talon de l'épure,
    point pédale = contact de ``stage`` ("debut" ou "fin" de course), avant du véhicule vers -X, semelle dirigée du talon vers la pédale.
    ``table`` : dimensions du mannequin (v1.2 de référence ; « pedalier_v2_0 » pour retrouver les angles calculés par l'épure CATIA) ;
    ``heel`` : « accelerateur » (talon de l'épure d'accélérateur, défaut) ou « repose_pied ». Renvoie le squelette. ValueError si l'accélérateur ou le point H manquent."""
    group = find_group(doc)
    store = _stored(group) if group is not None else {}
    if "accelerateur" not in store:
        raise ValueError("importez d'abord l'épure d'accélérateur du pédalier")
    mannequin = B.find_mannequin2d(doc)
    profile = profile or (str(mannequin.type_de_mannequin) if mannequin is not None else "H50")
    from ergonomy_core import projet as PR
    project, hx = _project(doc, group, store)
    if hx is None:
        raise ValueError("renseignez le point Hx du projet (Projet PDC) ou importez l'ergonomie transversale du pédalier")
    h_x, h_z = PR.slide_point((hx.x, hx.z), project, profile)
    hx = App.Vector(h_x, hx.y, h_z)
    stored = store["accelerateur"]
    accel = dict(stored, talon=tuple(stored["talon"]),
                 contacts={k: {kk: (tuple(vv) if isinstance(vv, list) else vv) for kk, vv in v.items()} for k, v in stored["contacts"].items()})
    footrest = (store.get("repose_pied") or {}).get("talon")
    if heel == "repose_pied" and footrest and None not in footrest:
        accel["talon"] = tuple(footrest)
    inputs = PD.mannequin_pedal_inputs(accel, (hx.x, hx.z), profile, stage)
    sk = B.sync_skeleton(doc)
    mannequin = B.find_mannequin2d(doc)
    if mannequin is not None and str(mannequin.type_de_mannequin) != profile:
        mannequin.type_de_mannequin = profile
    sk.Profil = profile
    sk.DimTable = table
    B.set_h_point(doc, (hx.x, hx.y, hx.z))
    sk.SensAvant = "-X"
    posture = B.catia_posture(profile)
    posture.update({"talon": inputs["talon"], "pedal": inputs["pedal"]})
    B.set_skeleton_posture(sk, posture)
    return sk


def _dims(profile, table):
    from ergonomy_core import skeleton as K
    return K.dimensions_for(profile, table)


def _slide_h(ref, profile, project):
    from ergonomy_core import projet as PR
    return PR.slide_point((ref.x, ref.z), project, profile)


def search_position(doc, profile=None, stage="debut", tibia_angle=None, table="positionnement_v1_2", apply=False):
    """Cherche le point H du percentile pour la pédale d'accélérateur importée (talon et contact de ``stage`` imposés) : l'angle tibia-semelle (``tibia_angle``, sinon
    celui de l'épure CATIA pour ce percentile) fixe le genou, la cuisse rejoint la courbe de confort du conducteur ; la hauteur d'assise est un résultat.
    Renvoie un dictionnaire (repère véhicule : X vers l'arrière) : ``hx`` (X, Z), ``hauteur_assise``, ``profondeur_assise``, ``ecart_glissiere`` (distance au H déduit de la
    glissière), ``h_glissiere``, ``tibia_angle``, ``approximation`` (vrai si la courbe de confort réelle manque et que la parabole de secours a servi). Avec ``apply``, le mannequin
    est posé sur ce H."""
    from ergonomy_core import position as PS
    group = find_group(doc)
    store = _stored(group) if group is not None else {}
    if "accelerateur" not in store:
        raise ValueError("importez d'abord l'épure d'accélérateur du pédalier")
    mannequin = B.find_mannequin2d(doc)
    profile = profile or (str(mannequin.type_de_mannequin) if mannequin is not None else "H50")
    accel = store["accelerateur"]
    contacts = accel["contacts"].get(profile, {})
    if stage not in contacts:
        raise ValueError("l'épure d'accélérateur ne donne pas le contact de %s en %s de course" % (profile, stage))
    angle = tibia_angle if tibia_angle is not None else contacts.get("angle_" + stage)
    if angle is None:
        raise ValueError("angle tibia-semelle inconnu : précisez-le")
    talon_v, contact_v = accel["talon"], contacts[stage]
    pedal = (talon_v[0] - contact_v[0], contact_v[1] - talon_v[1])             # repère de la recherche : x vers l'avant, relatif au talon
    found = PS.search_h(_dims(profile, table), (0.0, 0.0), pedal, angle)
    hx_vehicle = (talon_v[0] + found["profondeur_assise"], talon_v[1] + found["hauteur_assise"])
    result = {"hx": hx_vehicle, "hauteur_assise": found["hauteur_assise"], "profondeur_assise": found["profondeur_assise"], "tibia_angle": angle,
              "approximation": not found["courbe_reelle"]}
    project, ref = _project(doc, group, store)
    if ref is not None:
        h_slide = _slide_h(ref, profile, project)
        result["h_glissiere"] = h_slide
        result["ecart_glissiere"] = ((hx_vehicle[0] - h_slide[0]) ** 2 + (hx_vehicle[1] - h_slide[1]) ** 2) ** 0.5
    if apply:
        sk = place_mannequin(doc, profile, stage, table)
        B.set_h_point(doc, (hx_vehicle[0], ref.y, hx_vehicle[1]))
        B.set_skeleton_posture(sk, B.skeleton_posture(sk))
    return result
