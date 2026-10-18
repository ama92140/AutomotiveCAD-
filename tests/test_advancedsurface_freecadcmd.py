from __future__ import annotations

import os
import sys
import uuid
from pathlib import Path

import pytest

try:
    import FreeCAD as App
    import Part
except Exception as exc:  # pragma: no cover - exercised only in FreeCADCmd
    pytest.skip(f'FreeCAD unavailable: {exc}', allow_module_level=True)

try:
    import FreeCADGui as Gui
except Exception:  # pragma: no cover - FreeCADCmd may still run without GUI bindings
    Gui = None

REPO_ROOT = Path(__file__).resolve().parents[1]
ADVANCED_SURFACE_DIR = REPO_ROOT / 'AdvancedSurface'
for path in (str(REPO_ROOT), str(ADVANCED_SURFACE_DIR)):
    if path not in sys.path:
        sys.path.insert(0, path)

import AdvancedSurfaceCommands as commands
from AdvancedSurfaceFeatures import make_loft_object
from BlendSurfaceFeature import make_blend_surface_object
from FillFeature import make_fill_object
from OffsetSurfaceFeature import make_offset_surface_object
from SweepFeature import make_sweep_object
from TaskPanelLoft import TaskPanelLoft
from ThroughCurvesFeature import make_through_curves_object
from advanced_surface_core.validation import collect_validation_metrics

pytestmark = pytest.mark.freecad

# Sous FreeCADCmd, FreeCADGui s'importe mais est un stub sans addCommand ni
# Control : la capacité GUI se détecte sur l'API, pas sur l'import. La
# variable d'environnement du runner reste un override explicite.
_GUI_CAPABLE = Gui is not None and hasattr(Gui, 'addCommand')
_SKIP_GUI = (
    not _GUI_CAPABLE
    or os.environ.get('ADVANCEDSURFACE_FREECADGUI_AVAILABLE') == '0'
)


def _fresh_doc() -> object:
    name = f'AdvancedSurface_{uuid.uuid4().hex[:8]}'
    return App.newDocument(name)


def _close_doc(doc) -> None:
    try:
        App.closeDocument(doc.Name)
    except Exception:
        pass


@pytest.fixture
def doc():
    doc = _fresh_doc()
    try:
        yield doc
    finally:
        _close_doc(doc)


def _feature(doc, name, shape):
    obj = doc.addObject('Part::Feature', name)
    obj.Shape = shape
    return obj


def _wire(points):
    polygon = Part.makePolygon(points + [points[0]])
    return Part.Wire(polygon.Edges) if hasattr(polygon, 'Edges') else polygon


def _edge(p1, p2):
    return Part.makeLine(p1, p2)


def _make_reference_geometry(doc):
    lower = _feature(doc, 'LowerSection', _wire([
        App.Vector(0, 0, 0),
        App.Vector(10, 0, 0),
        App.Vector(10, 10, 0),
        App.Vector(0, 10, 0),
    ]))
    upper = _feature(doc, 'UpperSection', _wire([
        App.Vector(1, 1, 10),
        App.Vector(9, 1, 10),
        App.Vector(9, 9, 10),
        App.Vector(1, 9, 10),
    ]))
    profile = _feature(doc, 'SweepProfile', _wire([
        App.Vector(0, 0, 0),
        App.Vector(2, 0, 0),
        App.Vector(2, 2, 0),
        App.Vector(0, 2, 0),
    ]))
    spine = _feature(doc, 'SweepSpine', _edge(App.Vector(0, 0, 0), App.Vector(0, 0, 12)))
    fill_e1 = _feature(doc, 'FillEdge1', _edge(App.Vector(0, 0, 0), App.Vector(10, 0, 0)))
    fill_e2 = _feature(doc, 'FillEdge2', _edge(App.Vector(10, 0, 0), App.Vector(10, 10, 0)))
    fill_e3 = _feature(doc, 'FillEdge3', _edge(App.Vector(10, 10, 0), App.Vector(0, 10, 0)))
    fill_e4 = _feature(doc, 'FillEdge4', _edge(App.Vector(0, 10, 0), App.Vector(0, 0, 0)))
    face_src = _feature(doc, 'OffsetFace', Part.Face(_wire([
        App.Vector(0, 0, 0),
        App.Vector(20, 0, 0),
        App.Vector(20, 20, 0),
        App.Vector(0, 20, 0),
    ])))
    blend_c1 = _feature(doc, 'BlendCurve1', _edge(App.Vector(0, 0, 0), App.Vector(0, 10, 0)))
    blend_c2 = _feature(doc, 'BlendCurve2', _edge(App.Vector(12, 0, 0), App.Vector(12, 10, 0)))
    tc_1 = _feature(doc, 'TC1', _edge(App.Vector(0, 0, 0), App.Vector(0, 8, 0)))
    tc_2 = _feature(doc, 'TC2', _edge(App.Vector(6, 0, 6), App.Vector(6, 8, 6)))
    doc.recompute()
    return {
        'lower': lower,
        'upper': upper,
        'profile': profile,
        'spine': spine,
        'fill_edges': [fill_e1, fill_e2, fill_e3, fill_e4],
        'face_src': face_src,
        'blend_curves': [blend_c1, blend_c2],
        'tc_sections': [tc_1, tc_2],
    }


def _configure_all_features(doc):
    refs = _make_reference_geometry(doc)
    loft = make_loft_object(doc)
    sweep = make_sweep_object(doc)
    fill = make_fill_object(doc)
    through_curves = make_through_curves_object(doc)
    offset = make_offset_surface_object(doc)
    blend = make_blend_surface_object(doc)

    # Lien "objet entier" : FreeCAD 1.1 exige ('',) — (obj, []) est
    # silencieusement ignoré à l'assignation d'une PropertyLinkSubList.
    loft.Sections = [(refs['lower'], ['']), (refs['upper'], [''])]
    loft.Solid = False

    sweep.Guide1 = (refs['spine'], ['Edge1'])
    if hasattr(sweep, 'Profile'):
        sweep.Profile = (refs['profile'], [])
    if hasattr(sweep, 'Profile1'):
        sweep.Profile1 = (refs['profile'], [])

    fill.BoundaryEdges = [(edge, ['Edge1']) for edge in refs['fill_edges']]
    if hasattr(fill, 'BoundaryFaces'):
        fill.BoundaryFaces = []
    if hasattr(fill, 'BoundaryOrder'):
        # Ordres de continuité par bord : 0=C0, 1=G1, 2=G2. Les ordres >= 1
        # exigent une face support dans BoundaryFaces ; sans support, un
        # ordre non nul rend le recompute de Surface::Filling Invalid
        # (et 3 n'est pas un ordre valide).
        fill.BoundaryOrder = [0, 0, 0, 0]

    through_curves.NSections = [(obj, 'Edge1') for obj in refs['tc_sections']]

    offset.SourceSurface = (refs['face_src'], ['Face1'])
    offset.Distance = 2.5
    if hasattr(offset, 'BothSides'):
        offset.BothSides = False

    blend.Curve1 = (refs['blend_curves'][0], ['Edge1'])
    blend.Curve2 = (refs['blend_curves'][1], ['Edge1'])
    if hasattr(blend, 'Continuity1'):
        blend.Continuity1 = 'G0'
    if hasattr(blend, 'Continuity2'):
        blend.Continuity2 = 'G0'
    if hasattr(blend, 'Tension'):
        blend.Tension = 0.5
    if hasattr(blend, 'NSamples'):
        blend.NSamples = 12

    doc.recompute()
    return {
        'loft': loft,
        'sweep': sweep,
        'fill': fill,
        'through_curves': through_curves,
        'offset': offset,
        'blend': blend,
    }


def _assert_valid_shape(obj):
    assert hasattr(obj, 'Shape')
    assert obj.Shape is not None
    assert not obj.Shape.isNull()
    assert obj.Shape.isValid()
    metrics = collect_validation_metrics(obj.Shape)
    assert metrics['is_valid'] is True


def test_workbench_loads_and_registers_commands_once(monkeypatch):
    recorded = []
    # raising=False : le FreeCADGui headless de FreeCADCmd n'a pas addCommand.
    monkeypatch.setattr(commands.Gui, 'addCommand',
                        lambda name, command: recorded.append(name), raising=False)
    commands._REGISTERED = False
    commands.register_commands()
    commands.register_commands()
    assert recorded == [
        'AdvancedSurface_Loft',
        'AdvancedSurface_Sweep',
        'AdvancedSurface_Fill',
        'AdvancedSurface_ThroughCurves',
        'AdvancedSurface_Offset',
        'AdvancedSurface_Blend',
        'AdvancedSurface_ConstructionPoint',
        'AdvancedSurface_ConstructionLine',
    ] + list(commands.FEATURE_COMMAND_NAMES)       # catalogue déclaratif : enregistré une seule fois, après les historiques


def test_can_create_feature_objects_and_properties(doc):
    objects = _configure_all_features(doc)
    assert objects['loft'].Sections
    assert hasattr(objects['sweep'], 'Guide1')
    assert hasattr(objects['fill'], 'BoundaryEdges')
    assert hasattr(objects['through_curves'], 'NSections')
    assert hasattr(objects['offset'], 'SourceSurface')
    assert hasattr(objects['blend'], 'Curve1')


def test_properties_persist_after_save_and_reopen(doc, tmp_path):
    objects = _configure_all_features(doc)
    path = tmp_path / 'advancedsurface.FCStd'
    doc.saveAs(str(path))
    reopened = App.openDocument(str(path))
    try:
        assert reopened.getObject(objects['loft'].Name).Sections
        assert reopened.getObject(objects['offset'].Name).Distance == pytest.approx(2.5)
        assert reopened.getObject(objects['through_curves'].Name).NSections
    finally:
        _close_doc(reopened)


def test_simple_geometry_recompute_and_brep_validation(doc):
    objects = _configure_all_features(doc)
    for obj in objects.values():
        _assert_valid_shape(obj)


def test_recompute_does_not_duplicate_objects(doc):
    _configure_all_features(doc)
    before = [obj.Name for obj in doc.Objects]
    doc.recompute()
    after = [obj.Name for obj in doc.Objects]
    assert after == before
    assert len(after) == len(set(after))


@pytest.mark.skipif(_SKIP_GUI, reason='FreeCADGui sans API de commandes dans ce runtime (mode console)')
def test_cancel_task_panel_leaves_no_residual_object(doc, monkeypatch):
    captured = {}
    monkeypatch.setattr(commands.Gui.Control, 'showDialog', lambda panel: captured.setdefault('panel', panel))
    commands.CmdAdvancedLoft().Activated()
    panel = captured['panel']
    obj_name = panel.obj.Name
    monkeypatch.setattr(commands.Gui.Control, 'closeDialog', lambda: None)
    panel.reject()
    assert doc.getObject(obj_name) is None


@pytest.mark.skipif(_SKIP_GUI, reason='FreeCADGui sans API de commandes dans ce runtime (mode console)')
def test_command_transaction_supports_undo_redo(doc, monkeypatch):
    refs = _make_reference_geometry(doc)
    captured = {}
    monkeypatch.setattr(commands.Gui.Control, 'showDialog', lambda panel: captured.setdefault('panel', panel))
    monkeypatch.setattr(commands.Gui, 'SendMsgToActiveView', lambda *args, **kwargs: None, raising=False)
    if getattr(commands.Gui, 'ActiveDocument', None) is not None:
        monkeypatch.setattr(commands.Gui.ActiveDocument, 'resetEdit', lambda *args, **kwargs: None, raising=False)
    commands.CmdAdvancedLoft().Activated()
    panel = captured['panel']
    panel.sections = [(refs['lower'], []), (refs['upper'], [])]
    assert panel.accept() is True
    name = panel.obj.Name
    assert doc.getObject(name) is not None
    if not hasattr(doc, 'undo') or not hasattr(doc, 'redo'):
        pytest.skip('Undo/Redo unavailable in this FreeCAD build')
    doc.undo()
    assert doc.getObject(name) is None
    doc.redo()
    assert doc.getObject(name) is not None
