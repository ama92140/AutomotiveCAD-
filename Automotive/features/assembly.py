# -*- coding: utf-8 -*-
"""Assemblages industriels headless : structure, variantes, BOM et masse.

Les assemblages/sous-assemblages sont des ``App::Part`` et leurs occurrences
des ``App::Link`` légers. Les contraintes restent déclaratives : aucune
résolution géométrique implicite n'est effectuée.
"""

from __future__ import annotations

import json
import uuid

import FreeCAD as App

ASSEMBLY_TYPE = "Assembly"
INSTANCE_TYPE = "AssemblyInstance"
CONSTRAINT_TYPE = "AssemblyConstraint"
CONSTRAINT_KINDS = ("Fixed", "Coincident", "Distance", "Angle")


def _add(obj, ptype, name, group, description):
    if name not in obj.PropertiesList:
        obj.addProperty(ptype, name, group, description)


def is_assembly(obj):
    return str(getattr(obj, "AutomotiveType", "")) == ASSEMBLY_TYPE


def is_instance(obj):
    return str(getattr(obj, "AutomotiveType", "")) == INSTANCE_TYPE


def make_assembly(doc, name="Assembly", label=None, part_number="", revision="A"):
    obj = doc.addObject("App::Part", name)
    _add(obj, "App::PropertyString", "AutomotiveType", "Assembly", "Type interne")
    _add(obj, "App::PropertyString", "AssemblyUUID", "Assembly", "Identifiant stable")
    _add(obj, "App::PropertyString", "PartNumber", "Identification", "Référence article")
    _add(obj, "App::PropertyString", "Revision", "Identification", "Indice")
    _add(obj, "App::PropertyStringList", "Configurations", "Configuration", "Configurations disponibles")
    _add(obj, "App::PropertyString", "ActiveConfiguration", "Configuration", "Configuration active")
    _add(obj, "App::PropertyString", "VariantRules", "Configuration", "Règles JSON de suppression")
    obj.AutomotiveType = ASSEMBLY_TYPE
    obj.AssemblyUUID = uuid.uuid4().hex
    obj.PartNumber = part_number or name
    obj.Revision = revision
    obj.Configurations = ["Default"]
    obj.ActiveConfiguration = "Default"
    obj.VariantRules = "{}"
    obj.Label = label or name
    return obj


def make_instance(doc, source, parent=None, name="Instance", quantity=1,
                  mass_kg=0.0, x=0.0, y=0.0, z=0.0):
    if source is None:
        raise ValueError("Source d'instance manquante")
    obj = doc.addObject("App::Link", name)
    obj.LinkedObject = source
    _add(obj, "App::PropertyString", "AutomotiveType", "Assembly", "Type interne")
    _add(obj, "App::PropertyString", "InstanceUUID", "Assembly", "Identifiant stable")
    _add(obj, "App::PropertyInteger", "Quantity", "BOM", "Quantité de nomenclature")
    _add(obj, "App::PropertyFloat", "MassOverrideKg", "Mass", "Masse occurrence (kg, 0=source)")
    _add(obj, "App::PropertyBool", "Suppressed", "Configuration", "Occurrence supprimée")
    obj.AutomotiveType = INSTANCE_TYPE
    obj.InstanceUUID = uuid.uuid4().hex
    obj.Quantity = max(1, int(quantity))
    obj.MassOverrideKg = max(0.0, float(mass_kg))
    obj.Suppressed = False
    obj.Placement.Base = App.Vector(float(x), float(y), float(z))
    if parent is not None:
        if not is_assembly(parent):
            raise ValueError("Le parent doit être un assemblage")
        parent.addObject(obj)
    return obj


def make_constraint(doc, first, second=None, kind="Fixed", parent=None,
                    offset_mm=0.0, angle_deg=0.0, name="AssemblyConstraint"):
    if first is None:
        raise ValueError("Première occurrence manquante")
    if kind not in CONSTRAINT_KINDS:
        raise ValueError("Type de contrainte inconnu : %s" % kind)
    if kind != "Fixed" and second is None:
        raise ValueError("La contrainte %s exige deux occurrences" % kind)
    obj = doc.addObject("App::FeaturePython", name)
    _add(obj, "App::PropertyString", "AutomotiveType", "Assembly", "Type interne")
    _add(obj, "App::PropertyString", "ConstraintUUID", "Assembly", "Identifiant stable")
    _add(obj, "App::PropertyLink", "First", "Constraint", "Première occurrence")
    _add(obj, "App::PropertyLink", "Second", "Constraint", "Seconde occurrence")
    _add(obj, "App::PropertyEnumeration", "ConstraintKind", "Constraint", "Type déclaratif")
    _add(obj, "App::PropertyLength", "Offset", "Constraint", "Décalage")
    _add(obj, "App::PropertyAngle", "Angle", "Constraint", "Angle")
    _add(obj, "App::PropertyBool", "Enabled", "Constraint", "Contrainte active")
    _add(obj, "App::PropertyString", "Status", "Constraint", "État")
    obj.AutomotiveType = CONSTRAINT_TYPE
    obj.ConstraintUUID = uuid.uuid4().hex
    obj.First = first
    obj.Second = second
    obj.ConstraintKind = list(CONSTRAINT_KINDS)
    obj.ConstraintKind = kind
    obj.Offset = float(offset_mm)
    obj.Angle = float(angle_deg)
    obj.Enabled = True
    obj.Status = "Declarative"
    if parent is not None:
        parent.addObject(obj)
    return obj


def set_configurations(assembly, configurations, rules=None):
    names = []
    for value in configurations:
        value = str(value).strip()
        if value and value not in names:
            names.append(value)
    if not names:
        raise ValueError("Au moins une configuration est requise")
    assembly.Configurations = names
    assembly.VariantRules = json.dumps(rules or {}, sort_keys=True)
    if assembly.ActiveConfiguration not in names:
        assembly.ActiveConfiguration = names[0]
    return apply_configuration(assembly, assembly.ActiveConfiguration)


def apply_configuration(assembly, configuration):
    names = list(getattr(assembly, "Configurations", []))
    if configuration not in names:
        raise ValueError("Configuration inconnue : %s" % configuration)
    try:
        rules = json.loads(str(getattr(assembly, "VariantRules", "{}")) or "{}")
    except (TypeError, ValueError) as exc:
        raise ValueError("VariantRules n'est pas un JSON valide") from exc
    suppressed = set(rules.get(configuration, {}).get("suppressed", []))
    assembly.ActiveConfiguration = configuration
    changed = []
    for obj in getattr(assembly, "Group", []):
        if is_instance(obj):
            value = obj.Name in suppressed
            if bool(obj.Suppressed) != value:
                obj.Suppressed = value
                changed.append(obj)
    return changed


def _children(assembly):
    return [obj for obj in getattr(assembly, "Group", [])
            if is_instance(obj) or is_assembly(obj)]


def _source(obj):
    return getattr(obj, "LinkedObject", None) if is_instance(obj) else obj


def _part_number(obj):
    source = _source(obj)
    return str(getattr(source, "PartNumber", "") or getattr(source, "Name", "UNKNOWN"))


def build_bom(root):
    """Nomenclature aplatie/récursive, configurations et quantités incluses."""
    rows = {}

    def visit(container, multiplier, stack):
        source_container = _source(container)
        if source_container is None or not is_assembly(source_container):
            return
        key = getattr(source_container, "AssemblyUUID", source_container.Name)
        if key in stack:
            raise ValueError("Cycle d'assemblage détecté")
        stack = stack | {key}
        for child in _children(source_container):
            if is_instance(child) and bool(getattr(child, "Suppressed", False)):
                continue
            quantity = int(getattr(child, "Quantity", 1)) if is_instance(child) else 1
            total = multiplier * max(1, quantity)
            source = _source(child)
            pn = _part_number(child)
            row = rows.setdefault(pn, {
                "part_number": pn,
                "label": str(getattr(source, "Label", getattr(source, "Name", pn))),
                "revision": str(getattr(source, "Revision", "")),
                "quantity": 0,
            })
            row["quantity"] += total
            if source is not None and is_assembly(source):
                visit(source, total, stack)

    visit(root, 1, set())
    return [rows[key] for key in sorted(rows)]


def _object_mass_kg(obj):
    override = float(getattr(obj, "MassOverrideKg", 0.0)) if is_instance(obj) else 0.0
    if override > 0.0:
        return override
    source = _source(obj)
    for name in ("MassKg", "Mass", "CurbWeight"):
        try:
            value = getattr(source, name)
            value = float(getattr(value, "Value", value))
            if value > 0.0:
                return value
        except Exception:
            pass
    return 0.0


def mass_properties(root):
    """Masse, CdG et inertie diagonale (kg, mm) des occurrences actives."""
    points = []

    def visit(container, offset, multiplier, stack):
        source_container = _source(container)
        if source_container is None or not is_assembly(source_container):
            return
        key = getattr(source_container, "AssemblyUUID", source_container.Name)
        if key in stack:
            raise ValueError("Cycle d'assemblage détecté")
        stack = stack | {key}
        for child in _children(source_container):
            if is_instance(child) and bool(getattr(child, "Suppressed", False)):
                continue
            quantity = max(1, int(getattr(child, "Quantity", 1))) if is_instance(child) else 1
            base = getattr(getattr(child, "Placement", None), "Base", App.Vector())
            position = offset + base
            source = _source(child)
            mass = _object_mass_kg(child)
            if mass > 0.0:
                for _index in range(multiplier * quantity):
                    points.append((mass, position))
            if source is not None and is_assembly(source):
                visit(source, position, multiplier * quantity, stack)

    visit(root, App.Vector(), 1, set())
    total = sum(mass for mass, _point in points)
    if total <= 0.0:
        return {"mass_kg": 0.0, "center_of_gravity_mm": [0.0, 0.0, 0.0],
                "inertia_kg_mm2": [0.0, 0.0, 0.0], "mass_items": 0}
    cog = App.Vector(
        sum(m * p.x for m, p in points) / total,
        sum(m * p.y for m, p in points) / total,
        sum(m * p.z for m, p in points) / total,
    )
    inertia = [0.0, 0.0, 0.0]
    for mass, point in points:
        dx, dy, dz = point.x - cog.x, point.y - cog.y, point.z - cog.z
        inertia[0] += mass * (dy * dy + dz * dz)
        inertia[1] += mass * (dx * dx + dz * dz)
        inertia[2] += mass * (dx * dx + dy * dy)
    return {"mass_kg": total,
            "center_of_gravity_mm": [cog.x, cog.y, cog.z],
            "inertia_kg_mm2": inertia, "mass_items": len(points)}


def audit_assembly(root):
    issues, warnings = [], []
    seen_uuid, seen_instances = set(), set()

    def visit(container, stack):
        source = _source(container)
        if source is None or not is_assembly(source):
            issues.append("Référence d'assemblage absente")
            return
        key = getattr(source, "AssemblyUUID", source.Name)
        if key in stack:
            issues.append("Cycle d'assemblage : %s" % source.Name)
            return
        if key in seen_uuid:
            warnings.append("Sous-assemblage réutilisé : %s" % source.Name)
        seen_uuid.add(key)
        stack = stack | {key}
        for child in getattr(source, "Group", []):
            if is_instance(child):
                iid = str(getattr(child, "InstanceUUID", ""))
                if not iid or iid in seen_instances:
                    issues.append("UUID occurrence absent ou dupliqué : %s" % child.Name)
                seen_instances.add(iid)
                if getattr(child, "LinkedObject", None) is None:
                    issues.append("Occurrence orpheline : %s" % child.Name)
                elif is_assembly(child.LinkedObject):
                    visit(child, stack)
            elif is_assembly(child):
                visit(child, stack)
            elif str(getattr(child, "AutomotiveType", "")) == CONSTRAINT_TYPE:
                if child.First is None or (str(child.ConstraintKind) != "Fixed" and child.Second is None):
                    issues.append("Contrainte incomplète : %s" % child.Name)

    visit(root, set())
    return {"status": "INVALID" if issues else "HEALTHY", "issues": issues,
            "warnings": warnings, "assemblies": len(seen_uuid),
            "instances": len(seen_instances)}


def describe_assembly(root):
    return {"root": root.Name, "configuration": root.ActiveConfiguration,
            "bom": build_bom(root), "mass_properties": mass_properties(root),
            "audit": audit_assembly(root)}
