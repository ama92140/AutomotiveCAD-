# -*- coding: utf-8 -*-
"""Validation métier traçable des comparaisons de sections (étape 20).

Ce module ne contient aucune limite réglementaire implicite. Chaque seuil est
fourni par un jeu de règles versionné avec une source déclarée.
"""
from __future__ import annotations

import html
import json
import os
import uuid
from datetime import datetime, timezone

import FreeCAD as App

ZONES = (
    "Bavolet", "PiedA_P1", "PiedB_P1", "Vitre", "Devers", "ZoneHaute",
    "PiedA_P2", "PiedB_P2", "Piedc", "PorteAvant", "PorteArriere",
)
ZONE_LABELS = {
    "Bavolet": "Bavolet", "PiedA_P1": "Pied A partie 1",
    "PiedB_P1": "Pied B partie 1", "Vitre": "Vitre", "Devers": "Dévers",
    "ZoneHaute": "Zone haute", "PiedA_P2": "Pied A partie 2",
    "PiedB_P2": "Pied B partie 2", "Piedc": "Pied C",
    "PorteAvant": "Porte avant", "PorteArriere": "Porte arrière",
}
ALLOWED_METRICS = {
    "metrics_internal.length", "metrics_internal.bbox_x", "metrics_internal.bbox_y",
    "metrics_internal.bbox_z", "metrics_internal.bbox_diag",
    "metrics_internal.area_xy_approx", "metrics_internal.area_yz_approx",
    "metrics_internal.area_xz_approx",
    "metrics_competitor.length", "metrics_competitor.bbox_x",
    "metrics_competitor.bbox_y", "metrics_competitor.bbox_z",
    "metrics_competitor.bbox_diag", "metrics_competitor.area_xy_approx",
    "metrics_competitor.area_yz_approx", "metrics_competitor.area_xz_approx",
    "deltas.length", "deltas.bbox_x",
    "deltas.bbox_y", "deltas.bbox_z", "deltas.bbox_diag",
    "deltas.area_xy_approx", "deltas.area_yz_approx", "deltas.area_xz_approx",
    "distances.mean", "distances.rms", "distances.max",
}
DISCLAIMER = (
    "Validation interne fondée uniquement sur le jeu de règles cité ; "
    "aucune conformité réglementaire ou normative n'est déduite automatiquement."
)


def _utc_now():
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def _add(obj, ptype, name, group, description):
    if name not in obj.PropertiesList:
        obj.addProperty(ptype, name, group, description)


def validate_rule_document(data):
    if not isinstance(data, dict) or data.get("schema") != "automotive-section-rules-v1":
        raise ValueError("Schéma de règles attendu : automotive-section-rules-v1")
    unknown_root = set(data) - {"schema", "zones", "metadata"}
    if unknown_root:
        raise ValueError("Clés racine inconnues : %s" % ", ".join(sorted(unknown_root)))
    zones = data.get("zones")
    if not isinstance(zones, dict) or not zones:
        raise ValueError("Le jeu de règles doit contenir au moins une zone")
    for zone, definition in zones.items():
        if zone not in ZONES:
            raise ValueError("Zone inconnue : %s" % zone)
        if not isinstance(definition, dict):
            raise ValueError("Zone %s : définition invalide" % zone)
        unknown_zone = set(definition) - {"metrics", "label", "description"}
        if unknown_zone:
            raise ValueError("Zone %s : clés inconnues %s" %
                             (zone, ", ".join(sorted(unknown_zone))))
        metrics = definition.get("metrics")
        if not isinstance(metrics, dict) or not metrics:
            raise ValueError("Zone %s : métriques absentes" % zone)
        for metric, limits in metrics.items():
            if metric not in ALLOWED_METRICS:
                raise ValueError("Métrique interdite ou inconnue : %s" % metric)
            if not isinstance(limits, dict) or not ({"min", "max"} & set(limits)):
                raise ValueError("Métrique %s : min et/ou max requis" % metric)
            unknown = set(limits) - {"min", "max", "warning_margin", "unit", "note"}
            if unknown:
                raise ValueError("Clés de limite inconnues : %s" % ", ".join(sorted(unknown)))
            low = limits.get("min"); high = limits.get("max")
            if low is not None: low = float(low)
            if high is not None: high = float(high)
            if low is not None and high is not None and low > high:
                raise ValueError("Métrique %s : min supérieur à max" % metric)
            margin = float(limits.get("warning_margin", 0.0))
            if margin < 0:
                raise ValueError("warning_margin doit être positif")
    return data


def parse_rules(text):
    try:
        return validate_rule_document(json.loads(str(text)))
    except json.JSONDecodeError as exc:
        raise ValueError("RulesJSON invalide") from exc


def make_section_rule_set(doc, name, label, source, version, rules):
    if not str(source).strip():
        raise ValueError("Une source de règles explicite est requise")
    data = validate_rule_document(rules)
    obj = doc.addObject("App::FeaturePython", name)
    _add(obj, "App::PropertyString", "AutomotiveType", "Automotive", "Type interne")
    _add(obj, "App::PropertyString", "RuleSetUUID", "Rules", "Identifiant stable")
    _add(obj, "App::PropertyString", "RuleSetVersion", "Rules", "Version")
    _add(obj, "App::PropertyString", "RuleSource", "Rules", "Source documentaire")
    _add(obj, "App::PropertyString", "RulesJSON", "Rules", "Règles validées")
    _add(obj, "App::PropertyString", "Disclaimer", "Rules", "Limites d'usage")
    obj.AutomotiveType = "SectionRuleSet"
    obj.RuleSetUUID = uuid.uuid4().hex
    obj.RuleSetVersion = str(version)
    obj.RuleSource = str(source)
    obj.RulesJSON = json.dumps(data, sort_keys=True, ensure_ascii=False)
    obj.Disclaimer = DISCLAIMER
    obj.Label = label or name
    return obj


def _metric(data, path):
    value = data
    for part in path.split("."):
        if not isinstance(value, dict) or part not in value:
            return None
        value = value[part]
    try:
        return float(value) if value is not None else None
    except (TypeError, ValueError):
        return None


def evaluate_section_rules(comparison_data, rule_data, zone):
    validate_rule_document(rule_data)
    if zone not in ZONES:
        raise ValueError("Zone inconnue : %s" % zone)
    definition = rule_data["zones"].get(zone)
    if definition is None:
        return {"status": "INCOMPLETE", "zone": zone, "zone_label": ZONE_LABELS[zone],
                "checks": [], "missing_data": ["Aucune règle pour cette zone"],
                "summary": {"pass": 0, "warn": 0, "fail": 0},
                "disclaimer": DISCLAIMER}
    checks, missing = [], []
    counts = {"pass": 0, "warn": 0, "fail": 0}
    for metric, limits in sorted(definition["metrics"].items()):
        value = _metric(comparison_data, metric)
        if value is None:
            missing.append(metric)
            continue
        low = float(limits["min"]) if limits.get("min") is not None else None
        high = float(limits["max"]) if limits.get("max") is not None else None
        margin = float(limits.get("warning_margin", 0.0))
        status = "PASS"
        if (low is not None and value < low) or (high is not None and value > high):
            status = "FAIL"
        elif margin > 0 and ((low is not None and value <= low + margin)
                             or (high is not None and value >= high - margin)):
            status = "WARN"
        counts[status.lower()] += 1
        checks.append({"metric": metric, "value": value, "min": low, "max": high,
                       "warning_margin": margin, "unit": limits.get("unit", ""),
                       "status": status, "note": limits.get("note", "")})
    if counts["fail"]:
        status = "FAIL"
    elif missing:
        status = "INCOMPLETE"
    elif counts["warn"]:
        status = "WARN"
    else:
        status = "PASS"
    return {"status": status, "zone": zone, "zone_label": ZONE_LABELS[zone],
            "checks": checks, "missing_data": missing, "summary": counts,
            "disclaimer": DISCLAIMER}


def build_section_validation(doc, comparison, rule_set, zone):
    if str(getattr(comparison, "AutomotiveType", "")) != "SectionComparison":
        raise ValueError("La première cible n'est pas une comparaison de sections")
    if str(getattr(rule_set, "AutomotiveType", "")) != "SectionRuleSet":
        raise ValueError("La seconde cible n'est pas un jeu de règles de sections")
    comparison_data = json.loads(str(comparison.ResultJSON))
    rules = parse_rules(rule_set.RulesJSON)
    result = evaluate_section_rules(comparison_data, rules, zone)
    result.update({"rule_set_uuid": rule_set.RuleSetUUID,
                   "rule_set_version": rule_set.RuleSetVersion,
                   "rule_source": rule_set.RuleSource,
                   "comparison": comparison.Name, "evaluated_utc": _utc_now()})
    obj = doc.addObject("App::FeaturePython", "SectionValidation")
    _add(obj, "App::PropertyString", "AutomotiveType", "Automotive", "Type interne")
    _add(obj, "App::PropertyLink", "Comparison", "Validation", "Comparaison évaluée")
    _add(obj, "App::PropertyLink", "RuleSet", "Validation", "Jeu de règles")
    _add(obj, "App::PropertyString", "Zone", "Validation", "Zone métier")
    _add(obj, "App::PropertyString", "ValidationStatus", "Validation", "Verdict")
    _add(obj, "App::PropertyString", "ResultJSON", "Validation", "Résultat complet")
    _add(obj, "App::PropertyString", "EvaluatedUTC", "Validation", "Horodatage UTC")
    obj.AutomotiveType = "SectionValidation"
    obj.Comparison = comparison; obj.RuleSet = rule_set; obj.Zone = zone
    obj.ValidationStatus = result["status"]
    obj.ResultJSON = json.dumps(result, sort_keys=True, ensure_ascii=False)
    obj.EvaluatedUTC = result["evaluated_utc"]
    obj.Label = "Validation %s — %s" % (ZONE_LABELS[zone], result["status"])
    return obj, result


def result_from_validation_object(obj):
    if str(getattr(obj, "AutomotiveType", "")) != "SectionValidation":
        raise ValueError("La cible n'est pas une validation de section")
    try:
        return json.loads(str(obj.ResultJSON))
    except Exception as exc:
        raise ValueError("Résultat de validation absent ou corrompu") from exc


def write_validation_json(result, folder):
    os.makedirs(folder, exist_ok=True)
    path = os.path.join(folder, "section_validation_%s_%s.json" %
                        (result["zone"], datetime.now().strftime("%Y%m%d_%H%M%S_%f")))
    with open(path, "w", encoding="utf-8") as stream:
        json.dump(result, stream, indent=2, sort_keys=True, ensure_ascii=False)
    return path


def write_validation_html(result, folder):
    os.makedirs(folder, exist_ok=True)
    path = os.path.join(folder, "section_validation_%s_%s.html" %
                        (result["zone"], datetime.now().strftime("%Y%m%d_%H%M%S_%f")))
    rows = "".join("<tr><td>%s</td><td>%.4f</td><td>%s</td><td>%s</td><td>%s</td><td>%s</td></tr>" %
                   (html.escape(c["metric"]), c["value"], c["min"], c["max"],
                    html.escape(str(c["unit"])), c["status"])
                   for c in result["checks"])
    content = """<!doctype html><html lang='fr'><meta charset='utf-8'>
<title>Validation métier de section</title><body><h1>Validation métier de section</h1>
<p>Zone : %s — Verdict : <strong>%s</strong></p><p>Source : %s — version %s</p>
<table border='1'><tr><th>Métrique</th><th>Valeur</th><th>Min</th><th>Max</th><th>Unité</th><th>Statut</th></tr>%s</table>
<p>%s</p></body></html>""" % (
        html.escape(result["zone_label"]), result["status"],
        html.escape(result["rule_source"]), html.escape(result["rule_set_version"]),
        rows, html.escape(result["disclaimer"]))
    with open(path, "w", encoding="utf-8") as stream: stream.write(content)
    return path
