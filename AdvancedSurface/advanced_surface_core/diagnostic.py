# -*- coding: utf-8 -*-
"""Typed diagnostics and errors (CATIA CATGmoInputError / CATGmoInternalError equivalent).

Codes reuse the CATIA naming scheme so behaviour can be compared with CATIA:
``GSMMODELINPUT_ERR_nnnn`` (invalid user input), ``GSMMODELINTERNAL_ERR_nnnn``
(internal failure), ``TopOp*`` (kernel operators).
"""
from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from enum import Enum
from typing import Any, Iterable

__all__ = [
    "Severity", "Diagnostic", "DiagnosticCollector",
    "AsError", "AsInputError", "AsInternalError", "KNOWN_CODES", "describe_code",
]


class Severity(str, Enum):
    INFO = "info"
    WARNING = "warning"
    ERROR = "error"


#: code -> French message template (CATIA codes observed in the binaries).
KNOWN_CODES: dict[str, str] = {
    "GSMMODELINPUT_ERR_2300": "Near : aucun élément de référence exploitable.",
    "GSMMODELINPUT_ERR_8100": "Surface Simplification : le corps d'entrée est invalide ou infini.",
    "GSMMODELINTERNAL_ERR_900": "Erreur interne : l'opérateur n'a pas pu être créé.",
    "GSMMODELINTERNAL_ERR_2800": "Erreur interne : l'opérateur n'a produit aucun résultat.",
    "TopOpIntTopRibSewing_ERR_6146": "Couture : erreur grave pendant la propagation des faces à supprimer.",
    "TopOpIntHybOpInvalidRunManagement_ERR_7551": "Opérateur hybride exécuté plusieurs fois.",
    "TopOpInAllTopo_ERR_7505": "Offset variable : données internes invalides.",
    "TopOpIntRibbonInternalError": "Erreur interne de ruban (filet).",
    "TopOpIntRibbonRelimitation": "Échec de relimitation du ruban.",
    "AS_INPUT_MISSING": "Entrée obligatoire manquante.",
    "AS_INPUT_INVALID": "Entrée invalide.",
    "AS_ELEMENT_LOST": "Élément référencé introuvable après mise à jour.",
    "AS_ELEMENT_AMBIGUOUS": "Référence ambiguë : plusieurs éléments candidats.",
    "AS_RESULT_INVALID": "Le résultat n'est pas un B-Rep valide.",
    "AS_SUPPORT_UNREADABLE": "Support illisible : la tangence est ignorée (continuité dégradée en G0).",
    "AS_CONTOUR_OPEN": "Contour ouvert ou non connexe : le remplissage peut échouer.",
    "AS_TANGENCY_FACE_REVERSED": "Arête retournée : la normale de la face de tangence peut être inversée.",
    "AS_CONTINUITY_DOWNGRADED": "Continuité demandée indisponible : dégradée.",
    "AS_SECTIONS_INSUFFICIENT": "Moins de 2 sections valides ont pu être construites.",
    "AS_CONIC_KIND": "Type de conique obtenu (information).",
    "AS_NO_INTERSECTION": "Aucune intersection entre les éléments.",
    "AS_PROJECTION_EMPTY": "La projection ne produit aucune géométrie.",
    "AS_UNSUPPORTED_SUPPORT": "Support non géré par cette version (voir message).",
    "AS_JOIN_DISCONNECTED": "Join : le résultat n'est pas connexe.",
    "AS_INNER_OFF_SURFACE": "Fill : la surface s'écarte d'une contrainte intérieure.",
    "AS_INNER_DEVIATION": "Fill : écart aux contraintes intérieures (information).",
    "AS_JOIN_NOT_TANGENT": "Join : rupture de tangence au-delà du seuil.",
    "AS_CANONICAL_DETECTED": "Surface libre reconnue comme analytique (information).",
    "AS_GUIDE_MISSES_SECTION": "Un guide ne rencontre pas une section (dans la tolérance).",
    "AS_GUIDE_ORDER_INCONSISTENT": "Les guides coupent les sections dans des ordres incohérents.",
    "AS_LOFT_COUPLED": "Loft guidé : sens de courbes inversé pour le couplage (information).",
    "AS_LOFT_GUIDES": "Loft guidé construit (information).",
    "AS_RIBBON_NO_SOLUTION": "Aucune bille de ce rayon ne touche les deux supports du côté choisi.",
    "AS_RIBBON_DEGENERATE": "Ruban de filet dégénéré (spine trop courte ou section nulle).",
    "AS_RIBBON_BUILT": "Filet ruban construit (information).",
    "AS_UNFOLD_FAILED": "Aplatissement impossible (maillage dégénéré ou contour introuvable).",
    "AS_UNFOLD_REPORT": "Rapport de distorsion du dépliage (information).",
    "AS_UNFOLD_DISTORTION": "Dépliage : distorsion notable.",
    "AS_DEVELOP_NOT_DEVELOPABLE": "La surface n'est pas développable dans la tolérance.",
    "AS_SIMPLIFY_DONE": "Simplification effectuée (information).",
    "AS_SIMPLIFY_DEVIATION": "Simplification : écart interne au-delà du seuil.",
    "AS_COMB_REPORT": "Peigne de courbure (information).",
    "AS_CONNECT_REPORT": "Contrôle de raccord : continuité exigée atteinte (information).",
    "AS_CONTINUITY_NOT_MET": "Contrôle de raccord : la continuité exigée n'est pas atteinte.",
    "AS_NO_COMMON_EDGE": "Les deux faces n'ont pas de bord commun.",
    "AS_DRAFT_REPORT": "Analyse de dépouille : aucune zone sous le minimum (information).",
    "AS_DRAFT_UNDER": "Analyse de dépouille : zones sous la dépouille minimale.",
    "AS_DISTANCE_REPORT": "Analyse de distance (information).",
    "AS_CURVATURE_REPORT": "Analyse de courbure surfacique (information).",
    "AS_COUPLING_INCONSISTENT": "Points de couplage incohérents (ordre ou position).",
    "AS_JUNCTION_BUILT": "Junction construite (information).",
    "AS_BUMP_FULL_DOMAIN": "Bosse appliquée sur le domaine paramétrique complet d'une face découpée.",
    "AS_SEAT_BUILT": "Seat Diabolo construit (information).",
    "AS_NO_REFLECT_LINE": "Aucune ligne de reflet pour cet angle sur la face.",
    "AS_REFLECT_BUILT": "Ligne de reflet construite (information).",
    "AS_SPLINE_BUILT": "Courbe par points construite (information).",
    "AS_SPLINE_WF_IGNORED": "Type Wilson-Fowler : les contraintes par point sont ignorées.",
    "AS_EXTRACT_DONE": "Extraction effectuée (information).",
    "AS_EXTRACT_MIXED_TYPES": "Extraction multiple : les éléments doivent être du même type.",
    "AS_EXTRACT_FACE_CURVATURE": "Continuité en courbure : seulement pour des courbes.",
    "AS_TRANSFORM_DONE": "Transformation effectuée (information).",
    "AS_LAW_BUILT": "Loi construite (information).",
    "AS_LAW_AMBIGUOUS": "La courbe de définition coupe plusieurs fois le plan normal à la droite.",
    "AS_SPLIT_ROLES_SWAPPED": "Découpe : rôles de la courbe et de la surface inversés (avertissement).",
    "AS_PARALLEL_PROJECTED": "Parallèle : courbe projetée sur le support avant le décalage (information).",
    "AS_POLES_REPORT": "Pôles et nœuds affichés (information).",
    "AS_MATCH_REPORT": "Raccord d'arête : écarts obtenus (information).",
    "AS_MESH_REPORT": "Maillage de courbes : écart aux courbes (information).",
    "AS_SECTIONS_REPORT": "Surface par courbes : écarts aux faces de contrainte (information).",
    "AS_TOLERANCE_EXCEEDED": "Tolérance dépassée (avertissement).",
    "AS_HIGHLIGHT_REPORT": "Lignes de brillance calculées (information).",
    "AS_SURFACE_DEFECT": "Défaut de surface détecté par le diagnostic (avertissement ou information).",
    "AS_DIAGNOSTIC_REPORT": "Diagnostic de surfaces terminé : défauts classés (information).",
    "AS_DEFORM_REPORT": "Déformation appliquée aux pôles : écart d'approximation (information).",
    "AS_FIT_REPORT": "Surface ajustée par moindres carrés : écarts (information).",
    "AS_DEVIATION_REPORT": "Écarts de points à des surfaces calculés (information).",
    "AS_FAIRING_REPORT": "Lissage calculé : énergie, déplacement et écart (information).",
    "AS_NURBS_REPORT": "Structure NURBS modifiée : pôles avant et après, écart (information).",
    "AS_ZEBRA_REPORT": "Analyse zébra / environnement préparée (information).",
    "AS_PATCH_REPORT": "Ouvertures bouchées (information).",
    "AS_OFFSET_VARIABLE_BUILT": "Décalage variable construit (information).",
    "AS_CONTOUR_BUILT": "Contour construit (information).",
    "AS_CONTOUR_OFF_SURFACE": "Une courbe du contour ne repose pas sur la surface.",
    "AS_OPTION_NOT_APPLIED": "Une option de la boîte de dialogue n'est pas appliquée par ce calcul.",
    "AS_LINE_SUPPORT_IGNORED": "Le support n'est pas pris en compte pour ce type de droite.",
    "AS_REPEAT_BUILT": "Répétition construite (information).",
    "AS_REPEAT_TRUNCATED": "L'espacement dépasse la longueur disponible : instances tronquées.",
    "AS_ISO_BUILT": "Courbe isoparamétrique construite (information).",
    "AS_ISO_POINT_PROJECTED": "Le point n'est pas sur le support : il a été projeté.",
    "AS_OFFSET3D_BUILT": "Décalage de courbe 3D construit (information).",
    "AS_OFFSET3D_FOLD": "Le décalage dépasse le rayon de courbure de la courbe.",
    "AS_HEALING_DONE": "Réparation effectuée (information).",
}


def describe_code(code: str) -> str:
    return KNOWN_CODES.get(code, code)


@dataclass
class Diagnostic:
    code: str
    severity: Severity = Severity.ERROR
    message_fr: str = ""
    location: str = ""            # e.g. "CATGSMAssemble.cpp:184" or feature name
    elements: list[str] = field(default_factory=list)   # stable element ids (as_id)
    data: dict[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        self.severity = Severity(self.severity)
        if not self.message_fr:
            self.message_fr = describe_code(self.code)

    def to_dict(self) -> dict[str, Any]:
        d = asdict(self)
        d["severity"] = self.severity.value
        return d

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> "Diagnostic":
        return cls(code=d["code"], severity=Severity(d.get("severity", "error")),
                   message_fr=d.get("message_fr", ""), location=d.get("location", ""),
                   elements=list(d.get("elements", [])), data=dict(d.get("data", {})))


class DiagnosticCollector:
    """Ordered list of diagnostics with JSON round-trip."""

    def __init__(self) -> None:
        self._items: list[Diagnostic] = []

    def add(self, diag: Diagnostic) -> Diagnostic:
        self._items.append(diag)
        return diag

    def error(self, code: str, **kw: Any) -> Diagnostic:
        return self.add(Diagnostic(code, Severity.ERROR, **kw))

    def warning(self, code: str, **kw: Any) -> Diagnostic:
        return self.add(Diagnostic(code, Severity.WARNING, **kw))

    def info(self, code: str, **kw: Any) -> Diagnostic:
        return self.add(Diagnostic(code, Severity.INFO, **kw))

    def extend(self, items: Iterable[Diagnostic]) -> None:
        self._items.extend(items)

    def __iter__(self):
        return iter(self._items)

    def __len__(self) -> int:
        return len(self._items)

    @property
    def has_errors(self) -> bool:
        return any(d.severity is Severity.ERROR for d in self._items)

    @property
    def items(self) -> list[Diagnostic]:
        return list(self._items)

    def to_json(self) -> str:
        return json.dumps([d.to_dict() for d in self._items], ensure_ascii=False, sort_keys=True)

    @classmethod
    def from_json(cls, text: str) -> "DiagnosticCollector":
        col = cls()
        try:
            data = json.loads(text) if text else []
        except ValueError:
            data = []
        col.extend(Diagnostic.from_dict(d) for d in data)
        return col


class AsError(Exception):
    """Base error carrying a Diagnostic."""

    severity = Severity.ERROR

    def __init__(self, code: str, message_fr: str = "", *, location: str = "",
                 elements: Iterable[str] = (), data: dict[str, Any] | None = None) -> None:
        self.diagnostic = Diagnostic(code, Severity.ERROR, message_fr, location,
                                     list(elements), dict(data or {}))
        super().__init__("%s: %s" % (code, self.diagnostic.message_fr))


class AsInputError(AsError):
    """Invalid user input (CATGmoInputError): maps to operator return code 200."""


class AsInternalError(AsError):
    """Internal failure (CATGmoInternalError): maps to operator return code 300."""
