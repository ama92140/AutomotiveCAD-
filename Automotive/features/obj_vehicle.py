# -*- coding: utf-8 -*-
"""Objet racine AutomotiveVehicle enrichi pour les lots UX/concept/ergonomie.

Ce fichier remplace la version minimale d'origine par une version plus proche
 de l'état actuel du projet :
- architecture de base véhicule,
- paramètres de roues AV/AR,
- ergonomie / homologation,
- fiche concept,
- coefficient de compromis,
- gabarit filaire simple avec assiette.
"""

from __future__ import annotations

import FreeCAD

try:
    import Part
except Exception:
    Part = None


_BODY_STYLES = [
    'Berline', 'SUV', 'Break', 'Cabriolet', 'Coupé', 'Utilitaire', 'Camion', 'Moto'
]
_POWERTRAIN = ['ICE', 'BEV', 'HEV', 'PHEV', 'FCEV']
_SEGMENTS = ['A', 'B', 'C', 'D', 'E', 'SUV', 'MPV', 'LCV', 'Sport']
_DRIVING = ['Basse', 'Standard', 'Haute']
_POPULATION = ['F05', 'H50', 'H95', 'Mixte']
_MANNEQUIN_PROFILES = ['F05', 'H50', 'H95']


def _has_prop(obj, name):
    return name in getattr(obj, 'PropertiesList', [])


def _add_prop(obj, prop_type, name, group, doc, default=None, enum_values=None):
    if _has_prop(obj, name):
        if enum_values is not None:
            try:
                setattr(obj, name, enum_values)
            except Exception:
                pass
        if default is not None:
            try:
                current = getattr(obj, name)
                if current in (None, '', 0):
                    setattr(obj, name, default)
            except Exception:
                try:
                    setattr(obj, name, default)
                except Exception:
                    pass
        return
    obj.addProperty(prop_type, name, group, doc)
    if enum_values is not None:
        try:
            setattr(obj, name, enum_values)
        except Exception:
            pass
    if default is not None:
        try:
            setattr(obj, name, default)
        except Exception:
            pass


def ensure_vehicle_schema(obj):
    _add_prop(obj, 'App::PropertyString', 'VehicleName', 'Identification', 'Nom du projet véhicule', 'New Vehicle')
    _add_prop(obj, 'App::PropertyString', 'Manufacturer', 'Identification', 'Constructeur', '')
    _add_prop(obj, 'App::PropertyString', 'Program', 'Identification', 'Programme / Plateforme', '')
    _add_prop(obj, 'App::PropertyString', 'ModelYear', 'Identification', 'Année modèle', '2026')
    _add_prop(obj, 'App::PropertyEnumeration', 'BodyStyle', 'Identification', 'Type de carrosserie', enum_values=_BODY_STYLES)
    try:
        if str(getattr(obj, 'BodyStyle')) not in _BODY_STYLES:
            obj.BodyStyle = 'Berline'
    except Exception:
        pass

    _add_prop(obj, 'App::PropertyLength', 'Wheelbase', 'Geometry', 'Empattement (mm)', '2700 mm')
    _add_prop(obj, 'App::PropertyLength', 'TrackFront', 'Geometry', 'Voie avant (mm)', '1540 mm')
    _add_prop(obj, 'App::PropertyLength', 'TrackRear', 'Geometry', 'Voie arrière (mm)', '1520 mm')
    _add_prop(obj, 'App::PropertyLength', 'OverallLength', 'Geometry', 'Longueur hors tout (mm)', '4482 mm')
    _add_prop(obj, 'App::PropertyLength', 'OverallWidth', 'Geometry', 'Largeur hors tout (mm)', '1850 mm')
    _add_prop(obj, 'App::PropertyLength', 'OverallHeight', 'Geometry', 'Hauteur hors tout (mm)', '1390 mm')
    _add_prop(obj, 'App::PropertyLength', 'FrontOverhang', 'Geometry', 'Porte-à-faux avant (mm)', '900 mm')
    _add_prop(obj, 'App::PropertyLength', 'RearOverhang', 'Geometry', 'Porte-à-faux arrière (mm)', '882 mm')
    _add_prop(obj, 'App::PropertyFloat', 'Assiette', 'Geometry', 'Assiette (degrés)', 0.20)

    _add_prop(obj, 'App::PropertyLength', 'L0', 'Archi', 'Longueur hors tout (mm)', '4482 mm')
    _add_prop(obj, 'App::PropertyLength', 'Ed', 'Archi', 'Empattement (mm)', '2700 mm')
    _add_prop(obj, 'App::PropertyLength', 'PV', 'Archi', 'Porte-à-faux avant (mm)', '900 mm')
    _add_prop(obj, 'App::PropertyLength', 'PR', 'Archi', 'Porte-à-faux arrière (mm)', '882 mm')
    _add_prop(obj, 'App::PropertyLength', 'HT', 'Archi', 'Hauteur hors tout (mm)', '1390 mm')
    _add_prop(obj, 'App::PropertyLength', 'SolAVideZ', 'Archi', 'Altitude du plan sol à vide', '0 mm')
    _add_prop(obj, 'App::PropertyString', 'ArchiCoherenceStatus', 'Archi', 'Statut de cohérence Archi', 'non vérifié')

    _add_prop(obj, 'App::PropertyInteger', 'FrontTireWidth', 'Wheels', 'Largeur pneu avant (mm)', 225)
    _add_prop(obj, 'App::PropertyInteger', 'FrontAspectRatio', 'Wheels', 'Série pneu avant (%)', 45)
    _add_prop(obj, 'App::PropertyFloat', 'FrontRimDiameter', 'Wheels', 'Diamètre jante avant (pouces)', 17.0)
    _add_prop(obj, 'App::PropertyInteger', 'RearTireWidth', 'Wheels', 'Largeur pneu arrière (mm)', 225)
    _add_prop(obj, 'App::PropertyInteger', 'RearAspectRatio', 'Wheels', 'Série pneu arrière (%)', 45)
    _add_prop(obj, 'App::PropertyFloat', 'RearRimDiameter', 'Wheels', 'Diamètre jante arrière (pouces)', 17.0)

    _add_prop(obj, 'App::PropertyLength', 'HxX', 'Ergonomics', 'Coordonnée X du point Hx', '1000 mm')
    _add_prop(obj, 'App::PropertyLength', 'HxY', 'Ergonomics', 'Coordonnée Y du point Hx', '400 mm')
    _add_prop(obj, 'App::PropertyLength', 'HxZ', 'Ergonomics', 'Coordonnée Z du point Hx', '280 mm')
    _add_prop(obj, 'App::PropertyLength', 'VisionHigh', 'Ergonomics', 'Hauteur de vision haute', '1180 mm')
    _add_prop(obj, 'App::PropertyLength', 'VisionLow', 'Ergonomics', 'Hauteur de vision basse', '720 mm')
    _add_prop(obj, 'App::PropertyLength', 'RPointX', 'Ergonomics', 'Coordonnée X du point R', '980 mm')
    _add_prop(obj, 'App::PropertyLength', 'RPointY', 'Ergonomics', 'Coordonnée Y du point R', '350 mm')
    _add_prop(obj, 'App::PropertyLength', 'RPointZ', 'Ergonomics', 'Coordonnée Z du point R', '300 mm')
    _add_prop(obj, 'App::PropertyLength', 'AA10', 'Ergonomics', "Cote d'accessibilité AA10", '650 mm')
    _add_prop(obj, 'App::PropertyLength', 'AA22', 'Ergonomics', "Cote d'accessibilité AA22", '650 mm')
    _add_prop(obj, 'App::PropertyLength', 'AA20', 'Ergonomics', "Cote d'accessibilité AA20", '650 mm')
    _add_prop(obj, 'App::PropertyLength', 'CompressionPlaneZ', 'Ergonomics', 'Altitude du plan d\'enfoncement', '120 mm')
    _add_prop(obj, 'App::PropertyEnumeration', 'ActiveMannequinProfile', 'Ergonomics', 'Profil mannequin actif', enum_values=_MANNEQUIN_PROFILES)
    try:
        current_profile = str(getattr(obj, 'ActiveMannequinProfile'))
        if current_profile not in _MANNEQUIN_PROFILES:
            pop = str(getattr(obj, 'TargetPopulation', 'H50'))
            obj.ActiveMannequinProfile = pop if pop in _MANNEQUIN_PROFILES else 'H50'
    except Exception:
        pass
    _add_prop(obj, 'App::PropertyBool', 'AutoLoadErgoAssets', 'Ergonomics', 'Chargement automatique des actifs ergo_data', True)
    _add_prop(obj, 'App::PropertyString', 'MannequinStepPath', 'Ergonomics', 'Chemin override du fichier STEP mannequin de référence', '')
    _add_prop(obj, 'App::PropertyString', 'MannequinAssetSource', 'Ergonomics', 'Résumé des actifs ergo_data résolus', 'ergo_data non synchronisé')
    _add_prop(obj, 'App::PropertyString', 'AllocatedVolumesStatus', 'Ergonomics', 'État des volumes alloués', "non utilisés pour l'instant")
    _add_prop(obj, 'App::PropertyString', 'ErgonomicsSource', 'Ergonomics', 'Source automatique des données ergonomiques', 'Profil interne C/Berline/Standard/H50 - compromis 0.50')
    _add_prop(obj, 'App::PropertyString', 'MannequinStatus', 'Ergonomics', 'Statut courant du mannequin', 'non placé')
    _add_prop(obj, 'App::PropertyBool', 'AutoErgonomics', 'Ergonomics', 'Recalcul ergonomique automatique', True)

    _add_prop(obj, 'App::PropertyString', 'ConceptName', 'Concept', 'Nom de la fiche concept', 'Concept V1')
    _add_prop(obj, 'App::PropertyEnumeration', 'VehicleSegment', 'Concept', 'Segment véhicule', enum_values=_SEGMENTS)
    try:
        if str(getattr(obj, 'VehicleSegment')) not in _SEGMENTS:
            obj.VehicleSegment = 'C'
    except Exception:
        pass
    _add_prop(obj, 'App::PropertyEnumeration', 'DrivingPosition', 'Concept', 'Position de conduite', enum_values=_DRIVING)
    try:
        if str(getattr(obj, 'DrivingPosition')) not in _DRIVING:
            obj.DrivingPosition = 'Standard'
    except Exception:
        pass
    _add_prop(obj, 'App::PropertyEnumeration', 'TargetPopulation', 'Concept', 'Population cible', enum_values=_POPULATION)
    try:
        if str(getattr(obj, 'TargetPopulation')) not in _POPULATION:
            obj.TargetPopulation = 'H50'
    except Exception:
        pass
    _add_prop(obj, 'App::PropertyString', 'TargetMarket', 'Concept', 'Marché / réglementation cible', 'Europe')
    _add_prop(obj, 'App::PropertyFloat', 'CompromiseCoefficient', 'Concept', 'Coefficient de compromis [0..1]', 0.50)
    _add_prop(obj, 'App::PropertyString', 'ConceptNotes', 'Concept', 'Résumé libre de la fiche concept', '')

    _add_prop(obj, 'App::PropertyFloat', 'CurbWeight', 'Mass', 'Masse à vide (kg)', 1400.0)
    _add_prop(obj, 'App::PropertyFloat', 'GrossWeight', 'Mass', 'PTAC (kg)', 1900.0)
    _add_prop(obj, 'App::PropertyVector', 'CenterOfGravity', 'Mass', 'Centre de gravité (x,y,z en mm)', FreeCAD.Vector(0,0,0))
    _add_prop(obj, 'App::PropertyFloat', 'FrontAxleLoad', 'Mass', 'Charge essieu avant (%)', 58.0)

    _add_prop(obj, 'App::PropertyEnumeration', 'PowertrainType', 'Powertrain', 'Type de groupe motopropulseur', enum_values=_POWERTRAIN)
    try:
        if str(getattr(obj, 'PowertrainType')) not in _POWERTRAIN:
            obj.PowertrainType = 'BEV'
    except Exception:
        pass
    _add_prop(obj, 'App::PropertyFloat', 'MaxPower', 'Powertrain', 'Puissance max (kW)', 160.0)
    _add_prop(obj, 'App::PropertyFloat', 'MaxTorque', 'Powertrain', 'Couple max (Nm)', 320.0)

    _add_prop(obj, 'App::PropertyString', 'AutomotiveType', 'Automotive', 'Type interne (ne pas modifier)', 'Vehicle')
    _add_prop(obj, 'App::PropertyInteger', 'ProtocolVersion', 'Automotive', 'Version protocole de sauvegarde', 9)
    return obj


def _num_prop(obj, name, default=0.0):
    try:
        value = getattr(obj, name)
        return float(value.Value) if hasattr(value, "Value") else float(value)
    except Exception:
        return float(default)


def vehicle_snapshot(obj):
    mapping = {
        'wheelbase_mm': 'Wheelbase',
        'track_front_mm': 'TrackFront',
        'track_rear_mm': 'TrackRear',
        'overall_length_mm': 'OverallLength',
        'overall_width_mm': 'OverallWidth',
        'overall_height_mm': 'OverallHeight',
        'front_overhang_mm': 'FrontOverhang',
        'rear_overhang_mm': 'RearOverhang',
        'assiette_deg': 'Assiette',
        'front_tire_width_mm': 'FrontTireWidth',
        'front_aspect_ratio': 'FrontAspectRatio',
        'front_rim_diameter_in': 'FrontRimDiameter',
        'rear_tire_width_mm': 'RearTireWidth',
        'rear_aspect_ratio': 'RearAspectRatio',
        'rear_rim_diameter_in': 'RearRimDiameter',
        'hx_x_mm': 'HxX',
        'hx_y_mm': 'HxY',
        'hx_z_mm': 'HxZ',
        'vision_high_mm': 'VisionHigh',
        'vision_low_mm': 'VisionLow',
        'r_point_x_mm': 'RPointX',
        'r_point_y_mm': 'RPointY',
        'r_point_z_mm': 'RPointZ',
        'compression_plane_z_mm': 'CompressionPlaneZ',
        'aa10_mm': 'AA10',
        'aa22_mm': 'AA22',
        'aa20_mm': 'AA20',
        'compromise': 'CompromiseCoefficient',
        'active_mannequin_profile': 'ActiveMannequinProfile',
        'auto_load_ergo_assets': 'AutoLoadErgoAssets',
    }
    out = {}
    for key, prop in mapping.items():
        try:
            value = getattr(obj, prop)
            value = float(value.Value) if hasattr(value, 'Value') else float(value)
        except Exception:
            try:
                value = str(getattr(obj, prop))
            except Exception:
                value = None
        out[key] = value
    return out


def apply_vehicle_parameters(obj, params=None):
    """Applique un dictionnaire de paramètres métier à l'objet véhicule."""
    if obj is None or not params:
        return obj

    try:
        ensure_vehicle_schema(obj)
    except Exception:
        pass

    name = params.get("label") or params.get("name")
    if name:
        try:
            obj.Label = name
        except Exception:
            pass
        try:
            obj.VehicleName = name
        except Exception:
            pass

    body_style = params.get("body_style")
    if body_style:
        try:
            obj.BodyStyle = body_style
        except Exception:
            pass

    mapping = {
        "wheelbase_mm": ("Wheelbase", " mm"),
        "track_front_mm": ("TrackFront", " mm"),
        "track_rear_mm": ("TrackRear", " mm"),
        "overall_length_mm": ("OverallLength", " mm"),
        "overall_width_mm": ("OverallWidth", " mm"),
        "overall_height_mm": ("OverallHeight", " mm"),
        "front_overhang_mm": ("FrontOverhang", " mm"),
        "rear_overhang_mm": ("RearOverhang", " mm"),
        "assiette_deg": ("Assiette", None),
        "front_tire_width_mm": ("FrontTireWidth", None),
        "front_aspect_ratio": ("FrontAspectRatio", None),
        "front_rim_diameter_in": ("FrontRimDiameter", None),
        "rear_tire_width_mm": ("RearTireWidth", None),
        "rear_aspect_ratio": ("RearAspectRatio", None),
        "rear_rim_diameter_in": ("RearRimDiameter", None),
        "hx_x_mm": ("HxX", " mm"),
        "hx_y_mm": ("HxY", " mm"),
        "hx_z_mm": ("HxZ", " mm"),
        "vision_high_mm": ("VisionHigh", " mm"),
        "vision_low_mm": ("VisionLow", " mm"),
        "r_point_x_mm": ("RPointX", " mm"),
        "r_point_y_mm": ("RPointY", " mm"),
        "r_point_z_mm": ("RPointZ", " mm"),
        "compression_plane_z_mm": ("CompressionPlaneZ", " mm"),
        "aa10_mm": ("AA10", " mm"),
        "aa22_mm": ("AA22", " mm"),
        "aa20_mm": ("AA20", " mm"),
        "compromise": ("CompromiseCoefficient", None),
    }

    for key, (prop_name, suffix) in mapping.items():
        if key not in params:
            continue
        value = params[key]
        try:
            if suffix:
                setattr(obj, prop_name, f"{value}{suffix}")
            else:
                setattr(obj, prop_name, value)
        except Exception:
            pass

    return obj


def _set_len(obj, attr, value_mm):
    try:
        setattr(obj, attr, f'{float(value_mm):.3f} mm')
    except Exception:
        pass


def _sync_archi_from_geometry(obj):
    _set_len(obj, 'L0', _num_prop(obj, 'OverallLength', 4482.0))
    _set_len(obj, 'Ed', _num_prop(obj, 'Wheelbase', 2700.0))
    _set_len(obj, 'PV', _num_prop(obj, 'FrontOverhang', 900.0))
    _set_len(obj, 'PR', _num_prop(obj, 'RearOverhang', 882.0))
    _set_len(obj, 'HT', _num_prop(obj, 'OverallHeight', 1390.0))


def _sync_geometry_from_archi(obj):
    _set_len(obj, 'OverallLength', _num_prop(obj, 'L0', 4482.0))
    _set_len(obj, 'Wheelbase', _num_prop(obj, 'Ed', 2700.0))
    _set_len(obj, 'FrontOverhang', _num_prop(obj, 'PV', 900.0))
    _set_len(obj, 'RearOverhang', _num_prop(obj, 'PR', 882.0))
    _set_len(obj, 'OverallHeight', _num_prop(obj, 'HT', 1390.0))


def _update_archi_status(obj):
    try:
        delta = _num_prop(obj, 'L0', 4482.0) - (_num_prop(obj, 'PV', 900.0) + _num_prop(obj, 'Ed', 2700.0) + _num_prop(obj, 'PR', 882.0))
        if abs(delta) <= 1.0:
            obj.ArchiCoherenceStatus = 'OK — L0 = PV + Ed + PR'
        else:
            obj.ArchiCoherenceStatus = f"Écart {delta:+.1f} mm sur L0 = PV + Ed + PR"
    except Exception:
        pass



class AutomotiveVehicle:
    AUTOMOTIVE_TYPE = 'Vehicle'

    def __init__(self, obj):
        obj.Proxy = self
        self._syncing = False
        self._setupProperties(obj)

    def _setupProperties(self, obj):
        ensure_vehicle_schema(obj)
        obj.AutomotiveType = self.AUTOMOTIVE_TYPE
        obj.ProtocolVersion = 11
        _sync_archi_from_geometry(obj)
        _update_archi_status(obj)

    def execute(self, obj):
        ensure_vehicle_schema(obj)
        _sync_archi_from_geometry(obj)
        _update_archi_status(obj)
        self._buildWireframe(obj)

    def onChanged(self, obj, prop):
        # Re-init défensive : après rechargement d'un document, FreeCAD
        # appelle __setstate__ (et non __init__), donc les attributs
        # d'instance posés dans __init__ peuvent manquer.
        if not hasattr(self, '_syncing'):
            self._syncing = False
        if self._syncing:
            return
        geometry_props = {
            'Wheelbase', 'TrackFront', 'TrackRear', 'OverallLength', 'OverallWidth',
            'OverallHeight', 'FrontOverhang', 'RearOverhang', 'Assiette'
        }
        archi_props = {'L0', 'Ed', 'PV', 'PR', 'HT', 'SolAVideZ'}
        if prop not in geometry_props | archi_props:
            return
        self._syncing = True
        try:
            ensure_vehicle_schema(obj)
            if prop in archi_props:
                _sync_geometry_from_archi(obj)
            if prop in geometry_props:
                _sync_archi_from_geometry(obj)
            _update_archi_status(obj)
            self._buildWireframe(obj)
        finally:
            self._syncing = False

    def _buildWireframe(self, obj):
        """Construit le wireframe véhicule : sol à vide + cadre filaire.

        Les **roues** sont des objets `AutomotiveWheel` séparés (cf.
        ``obj_wheel.py``) et le **trièdre repère** est l'objet
        `AutomotiveAxisSystem` (cf. ``obj_axis_system.py``). Cette
        méthode ne dessine donc QUE :
            - le plan sol à vide (rectangle filaire)
            - le cadre véhicule en wireframe (12 arêtes), correctement
              posé sur les roues (z bas = rayon sous charge AR)

        Repère (existant) :
            X=0 : axe roue AR, X positif vers l'avant
            Y=0 : axe caisse,   Y positif vers la gauche conducteur
            Z=0 : sol à vide (offset par SolAVideZ)
        """
        if Part is None:
            return
        try:
            try:
                ensure_vehicle_schema(obj)
                _sync_geometry_from_archi(obj)
                _sync_archi_from_geometry(obj)
                _update_archi_status(obj)
            except Exception:
                pass

            L = _num_prop(obj, 'OverallLength', 4482.0)
            W = _num_prop(obj, 'OverallWidth', 1850.0)
            H = _num_prop(obj, 'OverallHeight', 1390.0)
            WB = _num_prop(obj, 'Wheelbase', 2700.0)
            FO = _num_prop(obj, 'FrontOverhang', 900.0)
            RO = _num_prop(obj, 'RearOverhang', max(0.0, L - WB - FO))
            assiette = _num_prop(obj, 'Assiette', 0.0)
            sol_z = _num_prop(obj, 'SolAVideZ', 0.0)
            tf = _num_prop(obj, 'TrackFront', 1540.0) / 2.0
            tr = _num_prop(obj, 'TrackRear', 1520.0) / 2.0

            # Rayon sous charge AR = altitude essieu AR = bas du cadre.
            # Formule pneumatique standard moins 12% d'écrasement (cf.
            # obj_wheel._loaded_radius_mm pour la version source).
            def _loaded_radius(width, ar, rim_in):
                sidewall = float(width) * float(ar) / 100.0
                static = float(rim_in) * 25.4 / 2.0 + sidewall
                return static - sidewall * 0.12

            r_rear = _loaded_radius(
                _num_prop(obj, 'RearTireWidth', 225.0),
                _num_prop(obj, 'RearAspectRatio', 45.0),
                _num_prop(obj, 'RearRimDiameter', 17.0),
            )

            shapes = []

            # --- Sol à vide : rectangle filaire -----------------------
            sol_margin = 500.0
            sol_extent_y = max(W, 2 * tf, 2 * tr) / 2.0 + sol_margin
            sol_pts = [
                FreeCAD.Vector(-RO - sol_margin, -sol_extent_y, sol_z),
                FreeCAD.Vector(-RO + L + sol_margin, -sol_extent_y, sol_z),
                FreeCAD.Vector(-RO + L + sol_margin, +sol_extent_y, sol_z),
                FreeCAD.Vector(-RO - sol_margin, +sol_extent_y, sol_z),
                FreeCAD.Vector(-RO - sol_margin, -sol_extent_y, sol_z),
            ]
            shapes.append(Part.makePolygon(sol_pts))

            # --- Cadre véhicule (wireframe pur, 12 arêtes) ------------
            # Bas du cadre = sol + rayon sous charge AR (le véhicule
            # repose sur ses 4 roues, pas dans le sol).
            zb = sol_z + r_rear
            zt = zb + H
            x0 = -RO
            x1 = -RO + L
            y0 = -W / 2.0
            y1 = +W / 2.0
            corners = [
                FreeCAD.Vector(x0, y0, zb), FreeCAD.Vector(x1, y0, zb),
                FreeCAD.Vector(x1, y1, zb), FreeCAD.Vector(x0, y1, zb),
                FreeCAD.Vector(x0, y0, zt), FreeCAD.Vector(x1, y0, zt),
                FreeCAD.Vector(x1, y1, zt), FreeCAD.Vector(x0, y1, zt),
            ]
            edges = [
                (0, 1), (1, 2), (2, 3), (3, 0),  # base
                (4, 5), (5, 6), (6, 7), (7, 4),  # toit
                (0, 4), (1, 5), (2, 6), (3, 7),  # verticales
            ]
            for a, b in edges:
                shapes.append(Part.makeLine(corners[a], corners[b]))

            compound = Part.makeCompound(shapes)
            if abs(assiette) > 1e-6:
                # Rotation autour de l'axe roue AR (origine), axe Y
                compound.rotate(
                    FreeCAD.Vector(0, 0, sol_z),
                    FreeCAD.Vector(0, 1, 0),
                    assiette,
                )
            obj.Shape = compound
        except Exception as exc:
            FreeCAD.Console.PrintWarning(f'[AutomotiveVehicle] _buildWireframe: {exc}\n')

    def __getstate__(self):
        return {'version': 11}

    def __setstate__(self, state):
        return None


# ViewProvider déplacé dans viewproviders/vp_vehicle.py (CLAUDE.md)
# Import de compatibilité pour makeVehicle() ci-dessous.
from viewproviders.vp_vehicle import ViewProviderAutomotiveVehicle  # noqa: F401


def makeVehicle(name='Vehicle', params=None):
    doc = FreeCAD.ActiveDocument
    if not doc:
        FreeCAD.Console.PrintError('[Automotive] Aucun document actif. Créez d\'abord un document.\n')
        return None
    doc.openTransaction('Créer véhicule')
    try:
        obj = doc.addObject('Part::FeaturePython', name)
        AutomotiveVehicle(obj)
        ensure_vehicle_schema(obj)
        apply_vehicle_parameters(obj, params=params)
        _sync_archi_from_geometry(obj)
        _update_archi_status(obj)
        if FreeCAD.GuiUp:
            ViewProviderAutomotiveVehicle(obj.ViewObject)
        doc.commitTransaction()
        doc.recompute()
        FreeCAD.Console.PrintLog(f"[Automotive] Véhicule '{name}' créé\n")
        return obj
    except Exception as exc:
        doc.abortTransaction()
        FreeCAD.Console.PrintError(f'[Automotive] makeVehicle: {exc}\n')
        return None
