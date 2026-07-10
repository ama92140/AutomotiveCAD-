# -*- coding: utf-8 -*-
"""Durcissement AdvancedSurface (étape 3) : sélections « objet entier »
(compat PropertyLinkSub(List) FreeCAD 1.1), undo/redo, save/reload,
robustesse headless et classification des erreurs.
"""

from __future__ import annotations

import sys
import uuid
from pathlib import Path

import pytest

App = pytest.importorskip("FreeCAD")
Part = pytest.importorskip("Part")

REPO_ROOT = Path(__file__).resolve().parents[1]
for extra in (str(REPO_ROOT), str(REPO_ROOT / "AdvancedSurface")):
    if extra not in sys.path:
        sys.path.insert(0, extra)

from AdvancedSurfaceFeatures import make_loft_object
from BlendSurfaceFeature import make_blend_surface_object
from FillFeature import make_fill_object
from OffsetSurfaceFeature import make_offset_surface_object
from SweepFeature import _wire_from_linksub, make_sweep_object
from ThroughCurvesFeature import edges_from_selection_entry, make_through_curves_object

pytestmark = pytest.mark.freecad


@pytest.fixture
def doc():
    doc = App.newDocument("ASHard_%s" % uuid.uuid4().hex[:8])
    doc.UndoMode = 1
    yield doc
    try:
        App.closeDocument(doc.Name)
    except Exception:
        pass


def _feature(doc, name, shape):
    obj = doc.addObject("Part::Feature", name)
    obj.Shape = shape
    return obj


def _circle_wire(radius, z):
    return Part.Wire([Part.makeCircle(radius, App.Vector(0, 0, z), App.Vector(0, 0, 1))])


# ---------------------------------------------------------------------------
# Sélections « objet entier » (le stockage FreeCAD 1.1 est (obj, ['']))
# ---------------------------------------------------------------------------

def test_sweep_whole_object_selection(doc):
    """Sweep avec spine et profil liés en OBJET ENTIER (obj, '') :
    reproduit la sélection d'un objet dans l'arbre via le picker du panel."""
    spine = _feature(doc, "Spine", Part.makeLine(App.Vector(0, 0, 0), App.Vector(0, 0, 60)))
    profile = _feature(doc, "Profil", _circle_wire(8, 0))

    sweep = make_sweep_object(doc)
    sweep.Guide1 = (spine, "")     # stocké (obj, ['']) par FreeCAD 1.1
    sweep.Profile = (profile, "")
    doc.recompute()

    assert not sweep.Shape.isNull()
    assert sweep.Shape.isValid()
    # Cylindre r=8, h=60 : aire latérale ≈ 3016 mm².
    assert sweep.Shape.Area == pytest.approx(2 * 3.141592653589793 * 8 * 60, rel=0.02)


def test_wire_from_linksub_filters_empty_subnames(doc):
    """Le résolveur commun de Sweep/Blend ne fait plus getElement('')."""
    profile = _feature(doc, "Cercle", _circle_wire(5, 0))
    wire = _wire_from_linksub((profile, [""]))
    assert wire.ShapeType == "Wire"
    assert not wire.isNull()


def test_loft_whole_object_selection(doc):
    """Loft avec sections en objet entier via la forme normalisée du socle."""
    from automotive_core.selection import link_entries

    c1 = _feature(doc, "C1", _circle_wire(10, 0))
    c2 = _feature(doc, "C2", _circle_wire(7, 40))

    loft = make_loft_object(doc)
    loft.Sections = link_entries([c1, c2])  # → [(obj, ('',)), …]
    doc.recompute()

    assert not loft.Shape.isNull()
    assert loft.Shape.isValid()


def test_blend_whole_object_selection(doc):
    """Blend avec courbes limites liées en objet entier."""
    l1 = _feature(doc, "L1", Part.makeLine(App.Vector(0, 0, 0), App.Vector(0, 30, 0)))
    l2 = _feature(doc, "L2", Part.makeLine(App.Vector(20, 0, 0), App.Vector(20, 30, 0)))

    blend = make_blend_surface_object(doc)
    blend.Curve1 = (l1, "")
    blend.Curve2 = (l2, "")
    blend.Continuity1 = "G0"
    blend.Continuity2 = "G0"
    doc.recompute()

    assert not blend.Shape.isNull()
    assert blend.Shape.isValid()
    # Ordre de grandeur du ruban 20 × 30 : la surface B-spline échantillonnée
    # n'est pas exactement plane (mesuré ≈ 543 mm²) — on vérifie la validité
    # et la plausibilité, pas l'aire exacte.
    assert 400.0 < blend.Shape.Area < 700.0


def test_through_curves_whole_object_expands_edges(doc):
    """(obj, ('',)) suit la branche « toutes les edges de l'objet »."""
    c1 = _feature(doc, "TCC1", _circle_wire(10, 0))
    pairs_empty = edges_from_selection_entry(c1, [""])
    pairs_none = edges_from_selection_entry(c1, [])
    assert pairs_empty == pairs_none
    assert len(pairs_empty) >= 1


def test_offset_whole_object_selection(doc):
    face = _feature(doc, "FaceSrc", Part.Face(Part.Wire(Part.makePolygon([
        App.Vector(0, 0, 0), App.Vector(30, 0, 0),
        App.Vector(30, 30, 0), App.Vector(0, 30, 0), App.Vector(0, 0, 0),
    ]).Edges)))

    offset = make_offset_surface_object(doc)
    offset.SourceSurface = (face, "")  # objet entier
    offset.Distance = 4.0
    doc.recompute()

    assert not offset.Shape.isNull()
    assert offset.Shape.isValid()


# ---------------------------------------------------------------------------
# Fill 4 arêtes C0 (cas minimal dédié)
# ---------------------------------------------------------------------------

def test_fill_four_edges_c0(doc):
    pts = [App.Vector(0, 0, 0), App.Vector(20, 0, 0),
           App.Vector(20, 20, 5), App.Vector(0, 20, 0)]
    edges = []
    for i in range(4):
        edges.append(_feature(doc, "FE%d" % i,
                              Part.makeLine(pts[i], pts[(i + 1) % 4])))

    fill = make_fill_object(doc)
    fill.BoundaryEdges = [(e, ["Edge1"]) for e in edges]
    if hasattr(fill, "BoundaryOrder"):
        fill.BoundaryOrder = [0, 0, 0, 0]  # C0 : pas de face support requise
    doc.recompute()

    assert not fill.Shape.isNull()
    assert fill.Shape.isValid()
    assert len(fill.Shape.Faces) == 1


# ---------------------------------------------------------------------------
# Undo / redo et persistance
# ---------------------------------------------------------------------------

def test_undo_redo_after_creation(doc):
    from automotive_core.transactions import TransactionGuard

    spine = _feature(doc, "USpine", Part.makeLine(App.Vector(0, 0, 0), App.Vector(0, 0, 50)))
    profile = _feature(doc, "UProfil", _circle_wire(5, 0))
    n_before = len(doc.Objects)

    with TransactionGuard(doc, "Création sweep durci") as guard:
        sweep = make_sweep_object(doc)
        sweep.Guide1 = (spine, "")
        sweep.Profile = (profile, "")
    assert not guard.failed
    sweep_name = sweep.Name  # jamais de référence d'objet à travers un undo
    assert "Création sweep durci" in doc.UndoNames

    doc.undo()
    assert doc.getObject(sweep_name) is None
    assert len(doc.Objects) == n_before

    doc.redo()
    restored = doc.getObject(sweep_name)
    assert restored is not None
    doc.recompute()
    assert not restored.Shape.isNull()


def test_save_reload_whole_object_refs(doc, tmp_path):
    spine = _feature(doc, "PSpine", Part.makeLine(App.Vector(0, 0, 0), App.Vector(0, 0, 40)))
    profile = _feature(doc, "PProfil", _circle_wire(6, 0))
    sweep = make_sweep_object(doc)
    sweep.Guide1 = (spine, "")
    sweep.Profile = (profile, "")
    doc.recompute()
    area = sweep.Shape.Area
    sweep_name = sweep.Name

    path = str(tmp_path / "hardening.FCStd")
    doc.saveAs(path)
    App.closeDocument(doc.Name)

    reopened = App.openDocument(path)
    try:
        restored = reopened.getObject(sweep_name)
        assert restored is not None
        restored.touch()
        reopened.recompute()
        assert restored.Shape.Area == pytest.approx(area, rel=0.01)
    finally:
        # le fixture refermera un document déjà fermé sans erreur
        App.closeDocument(reopened.Name)


# ---------------------------------------------------------------------------
# Robustesse headless et classification d'erreurs
# ---------------------------------------------------------------------------

def test_all_factories_headless_no_crash(doc):
    """Toutes les factories créent leurs objets sans GUI (ViewObject None)."""
    for factory in (make_loft_object, make_sweep_object, make_fill_object,
                    make_through_curves_object, make_offset_surface_object,
                    make_blend_surface_object):
        obj = factory(doc)
        assert obj is not None, factory.__name__


def test_command_failure_routes_to_error_manager(core_errors):
    """_report_command_failure classe les erreurs via ErrorManager."""
    sys.modules.pop("AdvancedSurfaceCommands", None)
    import AdvancedSurfaceCommands as commands

    exc = None
    try:
        raise Part.OCCError("échec OCC simulé")
    except Part.OCCError as caught:
        exc = caught
    commands._report_command_failure("CmdTest", exc)

    events = core_errors.get_error_manager().get_events()
    assert any(
        e.level == core_errors.Level.ERROR and "OpenCascade" in e.message
        for e in events
    )


def test_geometry_errors_typed_via_geomkit(doc):
    from automotive_core import errors as core_errors_mod
    from automotive_core.geomkit import shape_from_linksub

    box = _feature(doc, "GBox", Part.makeBox(1, 1, 1))
    with pytest.raises(core_errors_mod.GeometryError):
        shape_from_linksub((box, ("Edge999",)))
    empty = doc.addObject("Part::Feature", "GVide")
    with pytest.raises(core_errors_mod.GeometryError):
        shape_from_linksub(empty)
