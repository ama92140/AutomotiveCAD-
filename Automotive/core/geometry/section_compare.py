# -*- coding: utf-8 -*-
"""Comparaison de deux sections véhicule / benchmark concurrent."""
from __future__ import annotations

import html
import json
import os
from dataclasses import dataclass, asdict
from datetime import datetime
from typing import Dict, Optional, Tuple

import FreeCAD as App

from core.geometry.section_extractor import SectionPlaneSpec, make_section_feature
from core.geometry.section_metrics import (
    compute_section_metrics,
    point_cloud_distances,
    sample_shape_points,
)


@dataclass
class SectionComparisonResult:
    axis: str
    position: float
    internal_name: str
    competitor_name: str
    section_internal_name: str
    section_competitor_name: str
    metrics_internal: Dict
    metrics_competitor: Dict
    deltas: Dict
    distances: Dict
    report_path: Optional[str] = None

    def to_dict(self) -> Dict:
        return asdict(self)


def _name(obj) -> str:
    return getattr(obj, "Label", None) or getattr(obj, "Name", "Object")


def _delta_metrics(a: Dict, b: Dict) -> Dict:
    keys = [
        "length",
        "bbox_x",
        "bbox_y",
        "bbox_z",
        "bbox_diag",
        "area_xy_approx",
        "area_yz_approx",
        "area_xz_approx",
    ]
    out = {}
    for k in keys:
        va = a.get(k)
        vb = b.get(k)
        if va is None or vb is None:
            out[k] = None
        else:
            try:
                out[k] = float(va) - float(vb)
            except Exception:
                out[k] = None
    return out


def compare_section_shapes(internal_shape, competitor_shape, samples: int = 600):
    """Comparaison géométrique pure de deux sections déjà extraites."""
    samples = max(20, int(samples))
    m_a = compute_section_metrics(internal_shape, total_samples=samples).to_dict()
    m_b = compute_section_metrics(competitor_shape, total_samples=samples).to_dict()
    pts_a = sample_shape_points(internal_shape, total_samples=samples)
    pts_b = sample_shape_points(competitor_shape, total_samples=samples)
    return m_a, m_b, _delta_metrics(m_a, m_b), point_cloud_distances(pts_a, pts_b)


def _add(obj, ptype, name, group, description):
    if name not in obj.PropertiesList:
        obj.addProperty(ptype, name, group, description)


def build_section_comparison(doc, internal_obj, competitor_obj, axis="X",
                             position=0.0, plane_size=10000.0, samples=600):
    """Builder pur : sections + objet de résultat persistant, sans transaction."""
    if doc is None:
        raise ValueError("Document manquant")
    if internal_obj is None or competitor_obj is None or internal_obj is competitor_obj:
        raise ValueError("Deux objets source différents sont requis")
    samples = max(20, int(samples))
    spec = SectionPlaneSpec(axis=axis, position=float(position), size=float(plane_size))
    suffix = ("_%s%.1f" % (spec.normalized_axis(), float(position))).replace(".", "_").replace("-", "m")
    sec_a = make_section_feature("Section_Internal" + suffix, internal_obj, spec,
                                 color=(0.0, 0.25, 1.0), line_width=4.0, doc=doc)
    sec_b = make_section_feature("Section_Reference" + suffix, competitor_obj, spec,
                                 color=(1.0, 0.05, 0.02), line_width=4.0, doc=doc)
    metrics_a, metrics_b, deltas, distances = compare_section_shapes(
        sec_a.Shape, sec_b.Shape, samples=samples)
    result = SectionComparisonResult(
        axis=spec.normalized_axis(), position=float(position),
        internal_name=_name(internal_obj), competitor_name=_name(competitor_obj),
        section_internal_name=_name(sec_a), section_competitor_name=_name(sec_b),
        metrics_internal=metrics_a, metrics_competitor=metrics_b,
        deltas=deltas, distances=distances)

    comparison = doc.addObject("App::FeaturePython", "SectionComparison")
    _add(comparison, "App::PropertyString", "AutomotiveType", "Automotive", "Type interne")
    _add(comparison, "App::PropertyLink", "InternalSource", "Sources", "Objet interne")
    _add(comparison, "App::PropertyLink", "ReferenceSource", "Sources", "Objet de référence")
    _add(comparison, "App::PropertyLink", "InternalSection", "Sections", "Section interne")
    _add(comparison, "App::PropertyLink", "ReferenceSection", "Sections", "Section référence")
    _add(comparison, "App::PropertyString", "SectionAxis", "Cut", "Axe de coupe")
    _add(comparison, "App::PropertyFloat", "SectionPosition", "Cut", "Position mm")
    _add(comparison, "App::PropertyInteger", "SampleCount", "Metrics", "Échantillons")
    _add(comparison, "App::PropertyString", "ResultJSON", "Metrics", "Résultat JSON complet")
    _add(comparison, "App::PropertyString", "Status", "Metrics", "État")
    comparison.AutomotiveType = "SectionComparison"
    comparison.InternalSource = internal_obj
    comparison.ReferenceSource = competitor_obj
    comparison.InternalSection = sec_a
    comparison.ReferenceSection = sec_b
    comparison.SectionAxis = result.axis
    comparison.SectionPosition = result.position
    comparison.SampleCount = samples
    comparison.ResultJSON = json.dumps(result.to_dict(), sort_keys=True)
    comparison.Status = "VALID"
    comparison.Label = "Comparaison sections %s = %.1f mm" % (result.axis, result.position)
    return comparison, sec_a, sec_b, result


def result_from_comparison_object(obj):
    if str(getattr(obj, "AutomotiveType", "")) != "SectionComparison":
        raise ValueError("L'objet cible n'est pas une comparaison de sections")
    try:
        data = json.loads(str(obj.ResultJSON))
        return SectionComparisonResult(**data)
    except Exception as exc:
        raise ValueError("Résultat de comparaison absent ou corrompu") from exc


def create_section_comparison(
    internal_obj,
    competitor_obj,
    axis: str = "X",
    position: float = 0.0,
    plane_size: float = 10000.0,
    samples: int = 600,
    create_report: bool = True,
) -> SectionComparisonResult:
    """
    Crée deux sections, calcule les métriques et génère optionnellement un rapport HTML.
    """
    doc = App.ActiveDocument or App.newDocument("Automotive")
    doc.openTransaction("Comparer sections Automotive")
    try:
        _comparison, _sec_a, _sec_b, result = build_section_comparison(
            doc, internal_obj, competitor_obj, axis=axis, position=position,
            plane_size=plane_size, samples=samples)
        doc.commitTransaction()
    except Exception:
        try:
            doc.abortTransaction()
        except Exception:
            pass
        raise
    doc.recompute()
    if create_report:
        result.report_path = write_html_report(result)
    return result


def _fmt(v, digits: int = 3) -> str:
    if v is None:
        return "—"
    try:
        return f"{float(v):.{digits}f}"
    except Exception:
        return str(v)


def _metric_rows(result: SectionComparisonResult) -> str:
    labels = [
        ("Longueur cumulée des arêtes", "length", "mm"),
        ("Encombrement X", "bbox_x", "mm"),
        ("Encombrement Y", "bbox_y", "mm"),
        ("Encombrement Z", "bbox_z", "mm"),
        ("Diagonale bbox", "bbox_diag", "mm"),
        ("Aire approx. XY", "area_xy_approx", "mm²"),
        ("Aire approx. YZ", "area_yz_approx", "mm²"),
        ("Aire approx. XZ", "area_xz_approx", "mm²"),
        ("Nombre d'arêtes", "edge_count", ""),
        ("Nombre de points échantillonnés", "sample_count", ""),
    ]
    rows = []
    for label, key, unit in labels:
        a = result.metrics_internal.get(key)
        b = result.metrics_competitor.get(key)
        d = result.deltas.get(key) if key in result.deltas else None
        rows.append(
            "<tr>"
            f"<td>{html.escape(label)}</td>"
            f"<td>{_fmt(a)}</td>"
            f"<td>{_fmt(b)}</td>"
            f"<td>{_fmt(d)}</td>"
            f"<td>{html.escape(unit)}</td>"
            "</tr>"
        )
    return "\n".join(rows)


def _interpretation(result: SectionComparisonResult) -> str:
    dmax = result.distances.get("max", 0.0)
    dmean = result.distances.get("mean", 0.0)
    bbox_delta = result.deltas.get("bbox_diag")

    comments = []
    comments.append(
        f"Écart moyen section interne/concurrent : {_fmt(dmean)} mm. "
        f"Écart maximum approximatif : {_fmt(dmax)} mm."
    )
    if bbox_delta is not None:
        if bbox_delta > 0:
            comments.append("La section interne présente un encombrement global supérieur à la référence concurrente.")
        elif bbox_delta < 0:
            comments.append("La section interne présente un encombrement global inférieur à la référence concurrente.")
        else:
            comments.append("Les deux sections ont un encombrement global très proche.")
    comments.append(
        "Cette première analyse est géométrique. L'étape suivante consiste à associer la section "
        "à une zone métier : pied A, pied B, bavolet, bas de caisse, pavillon, etc., puis à appliquer les règles métier."
    )
    return "<p>" + "</p><p>".join(html.escape(c) for c in comments) + "</p>"


def write_html_report(result: SectionComparisonResult, folder: Optional[str] = None) -> str:
    if folder is None:
        folder = os.path.join(App.getUserAppDataDir(), "Automotive", "Reports")
    os.makedirs(folder, exist_ok=True)

    ts = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
    filename = f"section_compare_{result.axis}_{result.position:.1f}_{ts}.html".replace("-", "m")
    path = os.path.join(folder, filename)

    html_doc = f"""<!doctype html>
<html lang="fr">
<head>
<meta charset="utf-8">
<title>Rapport comparaison sections Automotive</title>
<style>
body {{ font-family: Arial, sans-serif; margin: 32px; color: #222; }}
h1 {{ margin-bottom: 4px; }}
small {{ color: #666; }}
table {{ border-collapse: collapse; margin-top: 18px; width: 100%; }}
th, td {{ border: 1px solid #ccc; padding: 8px 10px; text-align: right; }}
th:first-child, td:first-child {{ text-align: left; }}
th {{ background: #f2f2f2; }}
.box {{ background: #f8f8f8; padding: 12px 16px; border-left: 4px solid #777; margin: 16px 0; }}
</style>
</head>
<body>
<h1>Comparaison de sections Automotive</h1>
<small>Généré le {html.escape(datetime.now().strftime('%d/%m/%Y %H:%M:%S'))}</small>
<div class="box">
<strong>Véhicule interne :</strong> {html.escape(result.internal_name)}<br>
<strong>Concurrent :</strong> {html.escape(result.competitor_name)}<br>
<strong>Plan de coupe :</strong> {html.escape(result.axis)} = {_fmt(result.position)} mm<br>
<strong>Section interne :</strong> {html.escape(result.section_internal_name)}<br>
<strong>Section concurrente :</strong> {html.escape(result.section_competitor_name)}
</div>
<h2>Distances section à section</h2>
<table>
<tr><th>Indicateur</th><th>Valeur</th><th>Unité</th></tr>
<tr><td>Écart moyen symétrique</td><td>{_fmt(result.distances.get('mean'))}</td><td>mm</td></tr>
<tr><td>RMS</td><td>{_fmt(result.distances.get('rms'))}</td><td>mm</td></tr>
<tr><td>Écart maximum approx. Hausdorff</td><td>{_fmt(result.distances.get('max'))}</td><td>mm</td></tr>
</table>
<h2>Métriques géométriques</h2>
<table>
<tr><th>Mesure</th><th>Interne</th><th>Concurrent</th><th>Delta interne - concurrent</th><th>Unité</th></tr>
{_metric_rows(result)}
</table>
<h2>Lecture métier initiale</h2>
{_interpretation(result)}
</body>
</html>
"""
    with open(path, "w", encoding="utf-8") as f:
        f.write(html_doc)
    return path


def write_json_report(result: SectionComparisonResult, folder: Optional[str] = None) -> str:
    if folder is None:
        folder = os.path.join(App.getUserAppDataDir(), "Automotive", "Reports")
    os.makedirs(folder, exist_ok=True)
    ts = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
    filename = ("section_compare_%s_%.1f_%s.json" %
                (result.axis, result.position, ts)).replace("-", "m")
    path = os.path.join(folder, filename)
    with open(path, "w", encoding="utf-8") as stream:
        json.dump(result.to_dict(), stream, indent=2, sort_keys=True, ensure_ascii=False)
    return path
