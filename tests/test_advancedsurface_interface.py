# -*- coding: utf-8 -*-
"""Interface déclarative : catalogue, schéma de propriétés, panneau générique (Qt hors écran)."""
from __future__ import annotations

import importlib
import os
import sys
import types
import uuid
from pathlib import Path

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

App = pytest.importorskip("FreeCAD")
Part = pytest.importorskip("Part")
pytest.importorskip("PySide6")

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(Path(__file__).resolve().parent))
from _as_paths import prefer_repo_modules  # noqa: E402

prefer_repo_modules(REPO_ROOT)

from PySide6 import QtWidgets  # noqa: E402

import FeatureCatalog as FC  # noqa: E402
import GenericPanel as GP  # noqa: E402
import PropertySchema as PS  # noqa: E402

pytestmark = pytest.mark.freecad
V = App.Vector
_APP = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])


@pytest.fixture
def doc():
    doc = App.newDocument("ASUi_%s" % uuid.uuid4().hex[:8])
    yield doc
    try:
        App.closeDocument(doc.Name)
    except Exception:
        pass


class _FakeGui:
    """Remplace FreeCADGui : sélection simulée et suivi de la fermeture du dialogue."""

    def __init__(self, selection=()):
        self.closed = 0
        self.observers, self.cleared = [], 0
        self.Selection = types.SimpleNamespace(getSelectionEx=lambda: list(selection), addObserver=self.observers.append,
                                               removeObserver=self.observers.remove, clearSelection=self._clear)
        self.Control = types.SimpleNamespace(closeDialog=self._close)

    def _close(self):
        self.closed += 1

    def _clear(self):
        self.cleared += 1

    def SendMsgToActiveView(self, *_a):
        return None


@pytest.fixture
def gui(monkeypatch):
    fake = _FakeGui()
    monkeypatch.setattr(GP, "_gui", lambda: fake)
    return fake


def _feat(doc, name, shape):
    o = doc.addObject("Part::Feature", name)
    o.Shape = shape
    return o


def _sel(obj, *subs):
    return types.SimpleNamespace(Object=obj, SubElementNames=list(subs))


# ------------------------------------------------------------------------- catalogue
def test_catalog_names_are_unique_and_grouped():
    names = FC.command_names()
    assert len(names) == len(set(names)) == len(FC.CATALOG) >= 40
    assert all(e.group in FC.GROUPS for e in FC.CATALOG)
    assert [g for g, items in FC.by_group().items() if not items] == []
    assert all(n.startswith("AdvancedSurface_") for n in names)


def test_every_catalog_entry_builds_an_editable_object(doc):
    for entry in FC.CATALOG:
        factory = getattr(importlib.import_module(entry.module), entry.factory)
        obj = factory(doc, "O_" + entry.command.split("_", 1)[1])
        assert obj is not None, entry.command
        fields = PS.describe(obj)
        assert fields, entry.command
        assert not [f for f in fields if f.name in PS.RESULT_PROPERTIES]
        assert all(f.kind in PS._KINDS.values() for f in fields)


# ------------------------------------------------------------------------- schéma
def test_schema_kinds_and_choices(doc):
    from WireframeFeatures import make_plane_object
    from HybridOps import make_join_object
    plane = make_plane_object(doc)
    by_name = {f.name: f for f in PS.describe(plane)}
    assert by_name["SubType"].kind == "enum" and "Par trois points" in by_name["SubType"].choices
    assert by_name["Point1"].kind == "vector" and by_name["Line1"].kind == "link"
    assert by_name["EqA"].kind == "float" and by_name["Points"].kind == "vectorlist"
    join = {f.name: f for f in PS.describe(make_join_object(doc))}
    assert join["Elements"].kind == "linklist" and join["CheckConnexity"].kind == "bool" and join["Tolerance"].kind == "float"


def test_subtype_hides_unneeded_links(doc):
    from WireframeCurves import make_point_object
    p = make_point_object(doc)
    fields = PS.describe(p)
    shown = lambda: {f.name for f in PS.visible_fields("Point", p, fields) if f.kind in PS.SELECTION_KINDS}   # noqa: E731
    assert shown() == {"RefPoint", "RefAxes"}                 # coordinates: only the optional reference block
    p.SubType = "Sur plan"
    assert shown() == {"RefPlane", "RefPoint", "ProjSurface"}
    p.SubType = "Sur surface"
    assert shown() == {"RefSurface", "RefPoint"}
    p.SubType = "Centre du cercle / de la sphère / de l'ellipse"
    assert shown() == {"Line1"}
    assert {f.name for f in PS.visible_fields("", p, fields)} == {f.name for f in fields}


def test_value_round_trips(doc):
    from WireframeCurves import make_polyline_object, make_spine_object
    from HybridOps import make_join_object
    poly = make_polyline_object(doc)
    spec = {f.name: f for f in PS.describe(poly)}
    assert PS.set_value(poly, spec["Vertices"], [(0, 0, 0), (1, 2, 3)]) is True
    assert PS.get_value(poly, spec["Vertices"]) == [(0, 0, 0), (1, 2, 3)]
    assert PS.set_value(poly, spec["Vertices"], [(0, 0, 0), (1, 2, 3)]) is False          # unchanged
    assert PS.set_value(poly, spec["Radii"], [0.0, 2.0]) is True and list(poly.Radii) == [0.0, 2.0]
    a, b = _feat(doc, "A", Part.makeLine(V(0, 0, 0), V(1, 0, 0))), _feat(doc, "B", Part.makeLine(V(0, 1, 0), V(1, 1, 0)))
    join = make_join_object(doc)
    js = {f.name: f for f in PS.describe(join)}
    PS.set_value(join, js["Elements"], [(a, "Edge1"), (b, "")])
    assert PS.get_value(join, js["Elements"]) == [(a, "Edge1"), (b, "")]
    spine = make_spine_object(doc)
    ss = {f.name: f for f in PS.describe(spine)}
    PS.set_value(spine, ss["Curves"], [a, b])
    assert PS.get_value(spine, ss["Curves"]) == [a, b]


def test_autofill_assigns_in_declaration_order(doc):
    from HybridOps import make_trim_object, make_join_object
    a, b, c = (_feat(doc, n, Part.makeLine(V(0, 0, 0), V(1, 0, 0))) for n in "ABC")
    trim = make_trim_object(doc)
    fields = PS.describe(trim)
    got = PS.autofill(fields, [(a, ["Edge1"]), (b, ["Edge1"])])
    assert got["Line1"] == (a, "Edge1") and got["Line2"] == (b, "Edge1") and len(got) == 2
    join = make_join_object(doc)
    got = PS.autofill(PS.describe(join), [(a, []), (b, ["Edge1"]), (c, [])])
    assert got["Elements"] == [(a, ""), (b, "Edge1"), (c, "")]
    assert PS.autofill(PS.describe(trim), [(a, ["Edge1"])], already=("Line1",)) == {"Line2": (a, "Edge1")}   # a filled field is skipped
    assert PS.autofill(PS.describe(trim), []) == {}


def test_text_parsers():
    assert PS.parse_vectors("1 2 3\n4, 5, 6\n\n") == [(1.0, 2.0, 3.0), (4.0, 5.0, 6.0)]
    with pytest.raises(ValueError, match="ligne 2"):
        PS.parse_vectors("1 2 3\n4 5")
    with pytest.raises(ValueError, match="nombre invalide"):
        PS.parse_vectors("1 2 x")
    assert PS.parse_floats("1, 2;3") == [1.0, 2.0, 3.0]
    with pytest.raises(ValueError):
        PS.parse_floats("a")


# ------------------------------------------------------------------------- panneau
def _panel(doc, command, selection=None):
    entry = FC.BY_COMMAND[command]
    obj = getattr(importlib.import_module(entry.module), entry.factory)(doc)
    return obj, GP.FeaturePanel(obj, entry, transaction=None, selection=selection)


def test_every_panel_builds(doc, gui):
    for entry in FC.CATALOG:
        obj = getattr(importlib.import_module(entry.module), entry.factory)(doc, "P_" + entry.command.split("_", 1)[1])
        panel = GP.FeaturePanel(obj, entry)
        assert set(panel.editors) == {f.name for f in panel.fields}
        assert panel.form.windowTitle() == PS.dialog_title(entry.kind, entry.label)


def test_editing_a_value_recomputes_live(doc, gui):
    obj, panel = _panel(doc, "AdvancedSurface_WfPoint")
    panel.editors["Point1"].write((1.0, 2.0, 3.0))
    panel.editors["Point1"].changed.emit()
    assert obj.OperationSuccess and (obj.Shape.Point - V(1, 2, 3)).Length < 1e-9
    assert "Calcul réussi" in panel.status.text()
    panel.live.setChecked(False)
    panel.editors["Point1"].write((9.0, 9.0, 9.0))
    panel.editors["Point1"].changed.emit()
    assert (obj.Shape.Point - V(1, 2, 3)).Length < 1e-9              # live preview off: the object is written, not recomputed
    assert tuple(obj.Point1) == (9.0, 9.0, 9.0)


def test_subtype_change_updates_visible_rows(doc, gui):
    obj, panel = _panel(doc, "AdvancedSurface_WfPoint")
    assert panel._rows["Line1"][1].isHidden() and panel._rows["RefPlane"][1].isHidden()
    panel.editors["SubType"].write("Sur plan")
    panel.editors["SubType"].changed.emit()
    assert not panel._rows["RefPlane"][1].isHidden() and panel._rows["Line1"][1].isHidden()


def test_accept_fails_with_diagnostics_then_succeeds(doc, gui):
    a = _feat(doc, "A", Part.makeLine(V(0, 0, 0), V(10, 0, 0)))
    b = _feat(doc, "B", Part.makeLine(V(10, 0, 0), V(20, 0, 0)))
    obj, panel = _panel(doc, "AdvancedSurface_Join")
    assert panel.accept() is False and gui.closed == 0
    assert "Elements" in panel.status.text() or "aucun" in panel.status.text().lower()
    panel.editors["Elements"].write([(a, ""), (b, "")])
    assert panel.accept() is True and gui.closed == 1
    assert obj.OperationSuccess and abs(obj.Shape.Length - 20.0) < 1e-9


def test_accept_rejects_invalid_text_input(doc, gui):
    obj, panel = _panel(doc, "AdvancedSurface_WfPolyline")
    panel.editors["Vertices"].edit.setPlainText("1 2")
    assert panel.accept() is False
    assert "ligne 1" in panel.status.text()


def test_selection_prefills_and_picking_uses_the_selection(doc, monkeypatch):
    a = _feat(doc, "A", Part.makeLine(V(0, 0, 0), V(10, 0, 0)))
    b = _feat(doc, "B", Part.makeLine(V(4, -5, 0), V(4, 5, 0)))
    obj, panel = _panel(doc, "AdvancedSurface_Split", selection=[(a, ["Edge1"]), (b, ["Edge1"])])
    assert panel.editors["Line1"].read() == (a, "Edge1") and panel.editors["Line2"].read() == (b, "Edge1")
    fake = _FakeGui([_sel(a, "Edge1")])
    monkeypatch.setattr(GP, "_gui", lambda: fake)
    panel.editors["Line2"].write(None)
    panel.editors["Line2"].pick_btn.click()
    assert panel.editors["Line2"].read() == (a, "Edge1")
    panel.editors["Line2"].clear_btn.click()
    assert panel.editors["Line2"].read() is None


def test_list_editor_adds_and_clears(doc, monkeypatch):
    a, b = (_feat(doc, n, Part.makeLine(V(0, 0, 0), V(1, 0, 0))) for n in "AB")
    obj, panel = _panel(doc, "AdvancedSurface_Join")
    ed = panel.editors["Elements"]
    monkeypatch.setattr(GP, "_gui", lambda: _FakeGui([_sel(a), _sel(b, "Edge1")]))
    ed.pick_btn.click()
    assert ed.read() == [(a, ""), (b, "Edge1")]
    ed.pick_btn.click()
    assert len(ed.read()) == 4
    ed.clear_btn.click()
    assert ed.read() == []


def test_reject_removes_the_object(doc, gui):
    obj, panel = _panel(doc, "AdvancedSurface_WfPoint")
    name = obj.Name
    assert panel.reject() is True and doc.getObject(name) is None and gui.closed == 1


# ------------------------------------------------------------------------- icônes
def test_icon_mapping_covers_the_catalog_and_names_are_plausible():
    assert set(FC.ICONS) == {e.command for e in FC.CATALOG}
    named = [n for n in FC.ICONS.values() if n]
    assert len(named) >= 36 and all(n.startswith(("I_", "IF_", "IP_", "U_")) for n in named)
    assert all(FC.icon_name(e) == FC.ICONS[e.command] for e in FC.CATALOG)


def test_icon_importer_converts_a_bmp_with_transparent_background(tmp_path):
    from PySide6 import QtGui
    import importlib.util
    spec = importlib.util.spec_from_file_location("import_catia_icons", REPO_ROOT / "AdvancedSurface" / "tools" / "import_catia_icons.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    img = QtGui.QImage(4, 4, QtGui.QImage.Format_ARGB32)
    img.fill(QtGui.QColor(0xC0, 0xC0, 0xC0))
    img.setPixel(1, 1, 0xFF112233)
    mod._make_transparent(img)
    assert img.pixel(0, 0) == 0x00000000 and img.pixel(1, 1) == 0xFF112233


def test_legacy_commands_have_icons_too():
    legacy = {"AdvancedSurface_Loft", "AdvancedSurface_Sweep", "AdvancedSurface_Fill", "AdvancedSurface_ThroughCurves",
              "AdvancedSurface_Offset", "AdvancedSurface_Blend", "AdvancedSurface_ConstructionPoint", "AdvancedSurface_ConstructionLine"}
    assert legacy <= set(FC.LEGACY_ICONS) and all(FC.icon_for_command(c) for c in legacy)
    assert {"AdvancedSurface_GrpConstruction", "AdvancedSurface_GrpMoreElements", "AdvancedSurface_GrpSpecialCurves"} <= set(FC.LEGACY_ICONS)
    assert not set(FC.LEGACY_ICONS) & set(FC.ICONS)
    assert set(FC.all_icon_names()) >= {"I_Sweep", "I_Point", "I_Line", "I_Join"}


# ------------------------------------------------------------------------- dialogue flottant
import FloatingDialog as FD  # noqa: E402


class _Params:
    def __init__(self, **values):
        self.values = dict(values)

    def GetBool(self, k, d):
        return self.values.get(k, d)

    def GetInt(self, k, d):
        return self.values.get(k, d)

    def SetInt(self, k, v):
        self.values[k] = v


@pytest.fixture
def floating(monkeypatch):
    params = _Params()
    monkeypatch.setattr(FD, "_params", lambda: params)
    monkeypatch.setattr(FD, "_OPEN", None)
    return params


def _fake_gui_with_window():
    fake = _FakeGui()
    fake.getMainWindow = lambda: None
    return fake


def test_floating_dialog_keeps_the_panel_open_while_the_computation_fails(doc, gui, floating):
    obj, panel = _panel(doc, "AdvancedSurface_Join")
    dlg = FD.FloatingDialog(panel)
    dlg._ok()                                                           # no element: accept() refuses
    assert not dlg._finished and doc.getObject(obj.Name) is not None
    a = _feat(doc, "A", Part.makeLine(V(0, 0, 0), V(10, 0, 0)))
    panel.editors["Elements"].write([(a, "")])
    dlg._ok()
    assert dlg._finished and obj.OperationSuccess


def test_floating_dialog_cancel_and_window_close_remove_the_object(doc, gui, floating):
    obj, panel = _panel(doc, "AdvancedSurface_WfPoint")
    name = obj.Name
    dlg = FD.FloatingDialog(panel)
    dlg.cancel_btn.click()
    assert dlg._finished and doc.getObject(name) is None
    obj2, panel2 = _panel(doc, "AdvancedSurface_WfPoint")
    name2 = obj2.Name
    dlg2 = FD.FloatingDialog(panel2)
    dlg2.show()
    dlg2.close()                                                        # the window's cross behaves as Cancel
    assert dlg2._finished and doc.getObject(name2) is None


def test_floating_dialog_preview_recomputes_and_geometry_is_remembered(doc, gui, floating):
    obj, panel = _panel(doc, "AdvancedSurface_WfPoint")
    panel.live.setChecked(False)
    dlg = FD.FloatingDialog(panel)
    panel.editors["Point1"].write((4.0, 5.0, 6.0))
    dlg.preview_btn.click()
    assert (obj.Shape.Point - V(4, 5, 6)).Length < 1e-9
    dlg.move(37, 41)
    dlg.resize(500, 600)
    dlg.cancel_btn.click()
    assert (floating.values["DialogWidth"], floating.values["DialogHeight"]) == (500, 600)
    assert "DialogX" in floating.values and "DialogY" in floating.values


def test_show_panel_floats_by_default_and_replaces_the_previous_dialog(doc, gui, floating):
    g = _fake_gui_with_window()
    obj1, p1 = _panel(doc, "AdvancedSurface_WfPoint")
    name1 = obj1.Name
    d1 = FD.show_panel(p1, g)
    assert d1 is not None and FD._OPEN is d1
    obj2, p2 = _panel(doc, "AdvancedSurface_WfPoint")
    d2 = FD.show_panel(p2, g)
    assert FD._OPEN is d2 and d1._finished and doc.getObject(name1) is None        # only one command at a time
    d2.cancel_btn.click()
    assert FD._OPEN is None


def test_show_panel_falls_back_to_the_task_panel_when_disabled(doc, floating):
    floating.values["FloatingDialogs"] = False
    calls = []
    g = _fake_gui_with_window()
    g.Control.showDialog = lambda p: calls.append(p)
    obj, panel = _panel(doc, "AdvancedSurface_WfPoint")
    assert FD.show_panel(panel, g) is None and calls == [panel]


# ------------------------------------------------------------------------- disposition CATIA
def test_layout_places_every_command_exactly_once():
    legacy = ["AdvancedSurface_Loft", "AdvancedSurface_Sweep", "AdvancedSurface_Fill",
              "AdvancedSurface_ConstructionPoint", "AdvancedSurface_ConstructionLine"]   # Offset, Blend, ThroughCurves: replaced
    placed = [c for _t, items in FC.LAYOUT for c in FC.layout_flat_commands(items)]
    assert sorted(placed) == sorted(legacy + FC.command_names())            # nothing missing, nothing twice


def test_layout_structure_follows_catia():
    titles = [t for t, _ in FC.LAYOUT]
    assert titles == ["Éléments de construction", "Opérations filaires", "Surfaces", "Opérations de surface", "Édition de surface", "Analyse",
                      "Formes développées", "Gabarits BiW"]
    groups = FC.layout_groups()
    ids = [g.command for g in groups]
    assert len(ids) == len(set(ids)) and not set(ids) & set(FC.command_names())
    assert all(len(g.commands) >= 2 for g in groups)                        # a drop-down with a single entry would be pointless
    labels = {g.label for g in groups}
    assert {"Éléments de construction", "Autres éléments", "Opérations filaires", "Joindre-Ajuster",
            "Découpages", "Congés", "Analyse"} <= labels                    # the flyouts of the CATIA help
    slots = sum(len(FC.layout_toolbar_items(items)) for _t, items in FC.LAYOUT)
    assert slots < 0.7 * (len(FC.CATALOG) + 8)                              # far fewer buttons than commands


def test_reflect_line_sits_with_projection_and_untrim_with_join():
    by = {g.label: g.commands for g in FC.layout_groups()}
    assert "AdvancedSurface_ReflectLine" in by["Opérations filaires"]
    assert "AdvancedSurface_Untrim" in by["Joindre-Ajuster"]
    assert by["Éléments de construction"] == tuple("AdvancedSurface_" + n for n in ("WfPoint", "WfLine", "WfPlane", "WfCircle", "Spline"))


def test_extremum_is_in_the_points_dropdown():
    by = {g.label: g.commands for g in FC.layout_groups()}
    assert by["Autres éléments"][:2] == ("AdvancedSurface_PointsPlanes", "AdvancedSurface_WfExtremum")
    assert "AdvancedSurface_WfExtremum" not in FC.layout_toolbar_items(dict(FC.LAYOUT)["Éléments de construction"])


# ------------------------------------------------------------------------- un type -> ses champs (comme CATIA)
_KIND_FACTORY = {"Point": ("WireframeCurves", "make_point_object"), "Plane": ("WireframeFeatures", "make_plane_object"),
                 "Line": ("WireframeFeatures", "make_line_object"),
                 "Projection": ("WireframeOps", "make_projection_object"), "Combine": ("WireframeOps", "make_combine_object"),
                 "ReflectLine": ("ReflectLine", "make_reflect_line_object"), "Sweep": ("SweepFeature", "make_catia_sweep_object"),
                 "Intersection": ("WireframeOps", "make_intersection_object"),
                 "Corner": ("WireframeCurves", "make_corner_object"), "Connect": ("WireframeCurves", "make_connect_object"), "Parallel": ("WireframeOps", "make_parallel_object"),
                 "Offset3D": ("CurveOps", "make_offset3d_object"), "Circle": ("WireframeFeatures", "make_circle_object")}


@pytest.mark.parametrize("kind", sorted(PS.SUBTYPE_FIELDS))
def test_every_subtype_has_a_field_list_made_of_real_properties(doc, kind):
    module, factory = _KIND_FACTORY[kind]
    obj = getattr(importlib.import_module(module), factory)(doc)
    fields = PS.describe(obj)
    names = {f.name for f in fields}
    choices = next(f.choices for f in fields if f.name == "SubType")
    keys = {k.split("/", 1)[1] if "/" in k and k.split("/", 1)[0] in ("Ligne", "Cercle", "Conique") else k for k in PS.SUBTYPE_FIELDS[kind]}
    all_choices = set(choices) | ({n for sub in __import__("SweepFeature").CATIA_SUBTYPES.values() for n in sub} if kind == "Sweep" else set())
    assert keys == all_choices                                           # every mode is described, none invented
    for sub, listed in PS.SUBTYPE_FIELDS[kind].items():
        assert set(listed) <= names, (kind, sub, set(listed) - names)
    assert set(PS.COMMON.get(kind, ())) <= names


def test_point_panel_shows_only_the_fields_of_the_chosen_type(doc, gui):
    obj, panel = _panel(doc, "AdvancedSurface_WfPoint")
    shown = lambda: {n for n, (_l, ed) in panel._rows.items() if not ed.isHidden()}           # noqa: E731
    assert shown() == {"SubType", "Point1", "RefPoint", "RefAxes"}                            # Coordonnées + bloc Référence
    panel.editors["SubType"].write("Entre deux points")
    panel.editors["SubType"].changed.emit()
    assert shown() == {"SubType", "Point1", "Point2", "Ratio", "Support", "FromEnd"}
    assert [b.text() for b in panel._action_buttons] == ["Point milieu"]
    panel.editors["SubType"].write("Sur courbe")
    panel.editors["SubType"].changed.emit()
    assert shown() == {"SubType", "Line1", "CurveMode", "Distance", "Euclidean", "RefPoint", "FromEnd"}
    assert panel._rows["SubType"][0].text() == "Type de point :"
    assert panel._rows["Distance"][0].text() == "Longueur :" and panel._rows["Line1"][0].text() == "Courbe :"
    assert [b.text() for b in panel._action_buttons] == ["Extrémité la plus proche", "Point milieu"]
    panel.editors["CurveMode"].write("Fraction de longueur de courbe")                     # the length field becomes a ratio
    panel.editors["CurveMode"].changed.emit()
    assert shown() == {"SubType", "Line1", "CurveMode", "Ratio", "RefPoint", "FromEnd"}
    panel.editors["CurveMode"].write("Distance selon direction")
    panel.editors["CurveMode"].changed.emit()
    assert shown() == {"SubType", "Line1", "CurveMode", "Direction", "Distance", "RefPoint", "FromEnd"}
    panel.editors["SubType"].write("Sur plan")
    panel.editors["SubType"].changed.emit()
    assert shown() == {"SubType", "RefPlane", "PlaneH", "PlaneV", "RefPoint", "ProjSurface"}
    assert panel._rows["PlaneH"][0].text() == "H :" and not panel._headers["Projection"].isHidden()
    panel.editors["SubType"].write("Sur surface")
    panel.editors["SubType"].changed.emit()
    assert shown() == {"SubType", "RefSurface", "Direction", "Distance", "RefPoint"}
    assert panel.editors["RefPoint"].edit.placeholderText() == "Défaut (Milieu)" and panel._headers["Projection"].isHidden()


def test_point_action_buttons_change_the_object(doc, gui):
    obj, panel = _panel(doc, "AdvancedSurface_WfPoint")
    line = _feat(doc, "L", Part.makeLine(V(0, 0, 0), V(10, 0, 0)))
    panel.editors["SubType"].write("Sur courbe")
    panel.editors["SubType"].changed.emit()
    panel.editors["Line1"].write((line, "Edge1"))
    panel.editors["Distance"].write(8.0)
    panel.editors["Distance"].changed.emit()
    assert abs(obj.Shape.Point.x - 8.0) < 1e-9
    panel.run_action("nearest_end")                                                           # 8 mm is closer to the end
    assert obj.FromEnd is True and abs(obj.Shape.Point.x - 2.0) < 1e-9 and panel.editors["FromEnd"].read() is True
    panel.run_action("midpoint")
    assert obj.CurveMode == "Fraction de longueur de courbe" and abs(obj.Shape.Point.x - 5.0) < 1e-9
    panel.editors["SubType"].write("Entre deux points")
    panel.editors["SubType"].changed.emit()
    panel.editors["Point2"].write((10.0, 0.0, 0.0))
    panel.editors["Ratio"].write(0.2)
    panel.editors["Ratio"].changed.emit()
    panel.run_action("midpoint")
    assert abs(obj.Shape.Point.x - 5.0) < 1e-9 and panel.editors["Ratio"].read() == 0.5


def test_plane_line_circle_panels_follow_their_type(doc, gui):
    obj, panel = _panel(doc, "AdvancedSurface_WfPlane")
    shown = lambda: {n for n, (_l, ed) in panel._rows.items() if not ed.isHidden()}           # noqa: E731
    assert shown() == {"SubType", "RefPlane", "Distance"}                                      # first type: Décalé
    panel.editors["SubType"].write("Par trois points")
    panel.editors["SubType"].changed.emit()
    assert shown() == {"SubType", "Point1", "Point2", "Point3"}
    obj2, p2 = _panel(doc, "AdvancedSurface_WfCircle")
    p2.editors["SubType"].write("Tritangent")
    p2.editors["SubType"].changed.emit()
    assert {n for n, (_l, ed) in p2._rows.items() if not ed.isHidden()} == {
        "SubType", "Line1", "Trim1", "Line2", "Line3", "Trim3", "Support", "AxisManual", "Normal", "LimitMode", "StartAngle",
        "EndAngle"}
    obj3, p3 = _panel(doc, "AdvancedSurface_WfLine")
    assert "Direction" not in {n for n, (_l, ed) in p3._rows.items() if not ed.isHidden()}


def test_line_panel_follows_the_catia_dialog_for_each_type(doc, gui):
    obj, panel = _panel(doc, "AdvancedSurface_WfLine")
    length = ["Length2", "StartUntil", "Length1", "EndUntil", "LengthType", "Symmetric"]
    expected = {
        "Point-Point": ["Point1", "Point2", "Support"] + length,
        "Point-Direction": ["Point1", "Direction", "Support"] + length,
        "Angle/Normale à une courbe": ["Line1", "Support", "RefPoint", "Angle"] + length + ["OnSupport"],
        "Tangente": ["Line1", "Line2", "Support", "TangentMode"] + length,
        "Normale à une surface": ["RefSurface", "RefPoint"] + length,
        "Bissectrice": ["Line1", "Line2", "BisectorPoint", "Support"] + length,
    }
    rows = [f.name for f in panel.fields]
    assert [c for c in obj.getEnumerationsOfProperty("SubType")] == list(expected)          # the six CATIA types, in order
    for sub, names in expected.items():
        panel.editors["SubType"].write(sub)
        panel.editors["SubType"].changed.emit()
        shown = {n for n, (_l, ed) in panel._rows.items() if not ed.isHidden()}
        assert shown == {"SubType"} | set(names), sub
        assert [n for n in rows if n in shown and n != "SubType"] == names, sub
    assert panel._rows["Length2"][0].text() == "Début :" and panel._rows["Length1"][0].text() == "Fin :"
    assert panel.editors["BisectorPoint"].edit.placeholderText() == "Défaut (Intersection)"
    assert panel._ref_header is None or panel._ref_header.isHidden() or "RefPoint" not in shown


def test_line_panel_buttons_and_type_defaults(doc, gui):
    obj, panel = _panel(doc, "AdvancedSurface_WfLine")
    assert panel.editors["Length1"].read() == 0.0                                           # Point-Point : no extension
    panel.editors["SubType"].write("Point-Direction")
    panel.editors["SubType"].changed.emit()
    assert panel.editors["Length1"].read() == 20.0 and obj.Length1 == 20.0                  # CATIA default for the other types
    assert [b.text() for b in panel._action_buttons] == ["Inverser la Direction"]
    panel.run_action("reverse")
    assert obj.Reverse is True
    panel.run_action("reverse")
    assert obj.Reverse is False
    panel.editors["SubType"].write("Angle/Normale à une courbe")
    panel.editors["SubType"].changed.emit()
    assert [b.text() for b in panel._action_buttons] == ["Normale à la Courbe", "Inverser la Direction"]
    panel.run_action("normal_to_curve")
    assert obj.Angle == 90.0 and panel.editors["Angle"].read() == 90.0
    panel.editors["SubType"].write("Tangente")
    panel.editors["SubType"].changed.emit()
    assert [b.text() for b in panel._action_buttons] == ["Inverser la Direction", "Solution suivante"]
    panel.run_action("next_solution")
    assert obj.Solution == 1
    panel.editors["SubType"].write("Point-Point")
    panel.editors["SubType"].changed.emit()
    assert panel.editors["Length1"].read() == 0.0 and panel._action_buttons == []


def test_plane_panel_follows_the_catia_dialog_for_each_type(doc, gui):
    obj, panel = _panel(doc, "AdvancedSurface_WfPlane")
    expected = {
        "Décalé": ["RefPlane", "Distance"],
        "Parallèle par un point": ["RefPlane", "Point1"],
        "Angle/Normal à un plan": ["AxisLine", "RefPlane", "Angle", "ProjectAxis"],
        "Par trois points": ["Point1", "Point2", "Point3"],
        "Par deux droites": ["Line1", "Line2", "ForbidNonCoplanar"],
        "Par un point et une droite": ["Point1", "Line1"],
        "Par une courbe plane": ["Line1"],
        "Normale à une courbe": ["Line1", "RefPoint"],
        "Tangent à une surface": ["RefSurface", "RefPoint"],
        "Equation": ["EqA", "EqB", "EqC", "EqD", "RefPoint", "RefAxes"],
        "Moyen": ["Points"],
    }
    assert list(obj.getEnumerationsOfProperty("SubType")) == list(expected)                  # the eleven CATIA types, in order
    rows = [f.name for f in panel.fields]
    for sub, names in expected.items():
        panel.editors["SubType"].write(sub)
        panel.editors["SubType"].changed.emit()
        shown = {n for n, (_l, ed) in panel._rows.items() if not ed.isHidden()}
        assert shown == {"SubType"} | set(names), sub
        assert [n for n in rows if n in shown and n != "SubType"] == names, sub
    panel.editors["SubType"].write("Décalé")
    panel.editors["SubType"].changed.emit()
    assert panel._rows["Distance"][0].text() == "Décalage :" and panel._rows["RefPlane"][0].text() == "Référence :"
    assert [b.text() for b in panel._action_buttons] == ["Inverser la Direction"]
    assert panel.editors["Distance"].read() == 20.0                                           # CATIA default offset
    panel.editors["SubType"].write("Equation")
    panel.editors["SubType"].changed.emit()
    assert panel.editors["EqC"].read() == 1.0 and panel.editors["EqD"].read() == 20.0
    assert panel.editors["RefAxes"].edit.placeholderText() == "Par défaut (Absolu)"
    assert panel.editors["RefPoint"].edit.placeholderText() == "Aucune sélection"
    assert [b.text() for b in panel._action_buttons] == ["Parallèle à l'écran"]
    assert panel._ref_header is None                                                          # no « Référence » section for planes


def test_plane_panel_buttons(doc, gui):
    obj, panel = _panel(doc, "AdvancedSurface_WfPlane")
    base = _feat(doc, "Base", Part.makePlane(10, 10))
    panel.editors["RefPlane"].write((base, "Face1"))
    panel.editors["Distance"].write(3.0)
    panel.editors["Distance"].changed.emit()
    assert abs(obj.Shape.BoundBox.ZMin - 3.0) < 1e-9
    panel.run_action("reverse")
    assert obj.Reverse is True and abs(obj.Shape.BoundBox.ZMin + 3.0) < 1e-9
    panel.editors["SubType"].write("Angle/Normal à un plan")
    panel.editors["SubType"].changed.emit()
    panel.run_action("normal_to_plane")
    assert obj.Angle == 90.0 and panel.editors["Angle"].read() == 90.0


def test_projection_combine_and_reflect_panels_follow_the_catia_dialogs(doc, gui):
    shown = lambda panel: {n for n, (_l, ed) in panel._rows.items() if not ed.isHidden()}       # noqa: E731
    obj, panel = _panel(doc, "AdvancedSurface_WfProjection")
    assert panel.form.windowTitle() == "Définition de la projection"
    assert panel._rows["SubType"][0].text() == "Type de projection :"
    assert shown(panel) == {"SubType", "Line1", "Line2", "NearestSolution", "Smoothing"}
    assert panel._rows["Line1"][0].text() == "Projeté :" and panel._rows["Line2"][0].text() == "Support :"
    assert panel.editors["NearestSolution"].read() is True and panel.editors["Smoothing"].read() == "Aucun"
    panel.editors["SubType"].write("Selon une direction")
    panel.editors["SubType"].changed.emit()
    assert shown(panel) == {"SubType", "Line1", "Line2", "Direction", "NearestSolution", "Smoothing"}
    panel.editors["Smoothing"].write("Tangence")                                                  # radio buttons
    panel.editors["Smoothing"].changed.emit()
    assert obj.Smoothing == "Tangence" and panel.editors["Smoothing"].buttons["Tangence"].isChecked()
    obj2, p2 = _panel(doc, "AdvancedSurface_WfCombine")
    assert p2.form.windowTitle() == "Définition de la combinaison"
    assert shown(p2) == {"SubType", "Line1", "Line2", "NearestSolution"}
    assert p2._rows["Line1"][0].text() == "Courbe1 :"
    p2.editors["SubType"].write("Selon des directions")
    p2.editors["SubType"].changed.emit()
    assert shown(p2) == {"SubType", "Line1", "Line2", "Direction", "Direction2", "NearestSolution"}
    assert p2._rows["Direction2"][0].text() == "Direction2 :"
    obj3, p3 = _panel(doc, "AdvancedSurface_ReflectLine")
    assert p3.form.windowTitle() == "Définition de la ligne de reflet" and p3._rows["SubType"][0].text() == "TYPE :"
    assert shown(p3) == {"SubType", "Face1", "Direction", "Angle", "AngleReference"}
    assert p3.editors["Angle"].read() == 90.0 and p3.editors["AngleReference"].read() == "Normal"
    p3.editors["SubType"].write("Conique")
    p3.editors["SubType"].changed.emit()
    assert shown(p3) == {"SubType", "Face1", "Origin", "Angle", "AngleReference"}
    assert p3._rows["Origin"][0].text() == "Origine :"
    assert obj3.SubType == "Conique" and "Count" not in shown(p3)                                # no family fields, as in CATIA


def test_choices_shown_as_radio_buttons_are_listed_in_the_schema(doc, gui):
    obj, panel = _panel(doc, "AdvancedSurface_WfLine")
    ed = panel.editors["LengthType"]
    assert sorted(ed.buttons) == sorted(["Longueur", "Point Début Infini", "Infinie", "Point Fin Infini"])
    ed.write("Infinie")
    ed.changed.emit()
    assert obj.LengthType == "Infinie" and ed.read() == "Infinie"
    obj2, p2 = _panel(doc, "AdvancedSurface_WfPoint")
    p2.editors["SubType"].write("Sur courbe")
    p2.editors["SubType"].changed.emit()
    assert p2.editors["CurveMode"].read() == "Distance sur la courbe"
    p2.editors["CurveMode"].write("Fraction de longueur de courbe")
    p2.editors["CurveMode"].changed.emit()
    assert obj2.CurveMode == "Fraction de longueur de courbe"


def test_intersection_parallel_and_offset3d_panels_follow_the_catia_dialogs(doc, gui):
    shown = lambda panel: {n for n, (_l, ed) in panel._rows.items() if not ed.isHidden()}       # noqa: E731
    obj, panel = _panel(doc, "AdvancedSurface_WfIntersection")
    assert panel.form.windowTitle() == "Définition de l'intersection"
    assert [f.name for f in panel.fields][:8] == ["Line1", "ExtendLinear1", "Line2", "ExtendLinear2", "CurveResult", "SolidResult",
                                                  "ExtrapolateFirst", "NonIntersecting"]
    assert panel._rows["Line1"][0].text() == "Premier élément :" and panel._rows["Line2"][0].text() == "Second élément :"
    assert set(panel._headers) == {"Intersection courbe/courbe", "Intersection Pièce/Surface", "Options d'extrapolation"}
    assert all(not h.isHidden() for h in panel._headers.values())
    assert sorted(panel.editors["CurveResult"].buttons) == ["Courbe", "Points"]
    panel.editors["CurveResult"].write("Points")
    panel.editors["CurveResult"].changed.emit()
    assert obj.CurveResult == "Points"
    obj2, p2 = _panel(doc, "AdvancedSurface_WfParallel")
    assert p2.form.windowTitle() == "Définition de la courbe parallèle"
    assert shown(p2) == {"Line1", "Support", "Distance", "Law", "RefPoint", "ParallelMode", "Corner", "Smoothing", "BothSides"}
    assert p2._rows["Distance"][0].text() == "Constante :" and p2._rows["BothSides"][0].text() == "Garder les deux côtés"
    assert set(p2._headers) == {"Paramètres", "Lissage"} and "OffsetMode" not in shown(p2)
    assert sorted(obj2.getEnumerationsOfProperty("Corner")) == ["Arrondi", "Pointu"]
    assert [b.text() for b in p2._action_buttons] == ["Inverser la direction"]
    p2.run_action("reverse")
    assert obj2.Reverse is True
    obj3, p3 = _panel(doc, "AdvancedSurface_Offset3D")
    assert p3.form.windowTitle() == "Définition de la courbe parallèle 3D"
    assert shown(p3) == {"Curve", "PullRef", "Offset", "Radius", "Tension"} and "Pull" not in shown(p3)
    assert p3._rows["Curve"][0].text() == "Courbe :" and p3._rows["PullRef"][0].text() == "Direction :"
    assert set(p3._headers) == {"Paramètres des coins 3D"}
    before = obj3.Offset
    p3.run_action("reverse_offset")
    assert obj3.Offset == -before


def test_circle_panel_follows_the_catia_dialog_for_each_type(doc, gui):
    obj, panel = _panel(doc, "AdvancedSurface_WfCircle")
    assert panel.form.windowTitle() == "Définition du cercle" and panel._rows["SubType"][0].text() == "Type de cercle :"
    tail = ["LimitMode", "StartAngle", "EndAngle"]
    expected = {
        "Centre - Rayon": ["Center", "Support", "Radius", "OnSupport", "AxisManual", "Normal"],
        "Centre - Point": ["Center", "Point1", "Support", "OnSupport", "AxisManual", "Normal"],
        "2 Points - Rayon": ["Point1", "Point2", "Support", "Radius", "OnSupport", "AxisManual", "Normal"],
        "3 Points": ["Point1", "Point2", "Point3", "OnSupport3", "Support", "AxisManual", "Normal"],
        "Center - Axe": ["Line1", "Point1", "Radius", "ProjectPoint", "AxisManual", "Normal"],
        "Bitangent - Rayon": ["Line1", "Trim1", "Line2", "Trim2", "Support", "Radius", "AxisManual", "Normal"],
        "Bitangent - Point": ["Line1", "Trim1", "Line2", "Trim2", "Point1", "Support", "AxisManual", "Normal"],
        "Tritangent": ["Line1", "Trim1", "Line2", "Line3", "Trim3", "Support", "AxisManual", "Normal"],
        "Centre - Tangente": ["CenterElement", "Line1", "Support", "Radius", "AxisManual", "Normal"],
    }
    assert list(obj.getEnumerationsOfProperty("SubType")) == list(expected)                  # the nine CATIA types, in order
    rows = [f.name for f in panel.fields]
    for sub, names in expected.items():
        panel.editors["SubType"].write(sub)
        panel.editors["SubType"].changed.emit()
        shown = {n for n, (_l, ed) in panel._rows.items() if not ed.isHidden()}
        assert shown == {"SubType"} | set(names) | set(tail), sub
        assert [n for n in rows if n in shown and n != "SubType"] == names + tail, sub
    panel.editors["SubType"].write("Centre - Rayon")
    panel.editors["SubType"].changed.emit()
    assert panel._rows["Center"][0].text() == "Centre :" and panel._rows["Normal"][0].text() == "Direction de l'axe :"
    assert panel.editors["Support"].edit.placeholderText() == "Défaut (Plan)"
    assert not panel.editors["Normal"].isEnabled() and not panel.editors["StartAngle"].isEnabled()      # greyed, as in CATIA
    panel.editors["AxisManual"].write(True)
    panel.editors["AxisManual"].changed.emit()
    assert panel.editors["Normal"].isEnabled()
    panel.editors["LimitMode"].write("Arc")
    panel.editors["LimitMode"].changed.emit()
    assert panel.editors["StartAngle"].isEnabled() and panel.editors["EndAngle"].isEnabled()
    assert set(panel._headers) == {"Relimitations du cercle"} and sorted(panel.editors["LimitMode"].buttons) == sorted(
        ["Arc", "Complet", "Entre points", "Complémentaire"])
    assert panel._rows["StartAngle"][0].text() == "Début :" and panel._rows["EndAngle"][0].text() == "Fin :"


def test_circle_next_solution_button_wraps_around(doc, gui):
    obj, panel = _panel(doc, "AdvancedSurface_WfCircle")
    panel.editors["SubType"].write("Bitangent - Rayon")
    panel.editors["SubType"].changed.emit()
    x = _feat(doc, "X", Part.makeLine(V(0, 0, 0), V(10, 0, 0)))
    y = _feat(doc, "Y", Part.makeLine(V(0, 0, 0), V(0, 10, 0)))
    panel.editors["Line1"].write((x, "Edge1"))
    panel.editors["Line2"].write((y, "Edge1"))
    panel.editors["Radius"].write(2.0)
    panel.editors["Radius"].changed.emit()
    assert obj.OperationSuccess and [b.text() for b in panel._action_buttons] == ["Solution suivante"]
    seen = []
    for _ in range(3):
        panel.run_action("next_solution")
        seen.append(obj.Solution)
        assert obj.OperationSuccess
    assert seen == [1, 2, 3]                                                                  # four solutions for two crossing lines
    panel.run_action("next_solution")                                                         # past the last solution
    assert obj.Solution == 0 and obj.OperationSuccess


def test_corner_connect_and_conic_panels_follow_the_catia_dialogs(doc, gui):
    shown = lambda panel: {n for n, (_l, ed) in panel._rows.items() if not ed.isHidden()}       # noqa: E731
    obj, panel = _panel(doc, "AdvancedSurface_WfCorner")
    assert panel.form.windowTitle() == "Définition du coin" and panel._rows["SubType"][0].text() == "Type de coin :"
    assert list(obj.getEnumerationsOfProperty("SubType")) == ["Coin sur support", "Coin en 3D"]
    base = ["OnVertex", "Line1", "Trim1", "Line2", "Trim2"]
    rows = [f.name for f in panel.fields]
    assert shown(panel) == {"SubType"} | set(base) | {"Support", "Radius"}
    assert [n for n in rows if n in shown(panel) and n != "SubType"] == base + ["Support", "Radius"]
    assert panel.editors["Support"].edit.placeholderText() == "Défaut (Plan)"
    panel.editors["SubType"].write("Coin en 3D")
    panel.editors["SubType"].changed.emit()
    assert shown(panel) == {"SubType"} | set(base) | {"DirRef", "Radius"}
    assert panel.editors["DirRef"].edit.placeholderText() == "Par défaut (Calculé)"
    assert panel._rows["DirRef"][0].text() == "Direction :" and [b.text() for b in panel._action_buttons] == ["Solution suivante"]
    obj2, p2 = _panel(doc, "AdvancedSurface_WfConnect")
    assert p2.form.windowTitle() == "Définition d'une courbe de raccord"
    assert p2._rows["SubType"][0].text() == "Type du raccordement :"
    first = ["ConnPoint1", "Line1", "Continuity", "Tension1"]
    second = ["ConnPoint2", "Line2", "Continuity2", "Tension2"]
    assert shown(p2) == {"SubType"} | set(first) | set(second) | {"TrimSupports"}
    assert set(p2._headers) == {"Première Courbe", "Seconde Courbe"}
    assert p2.editors["Continuity"].isEnabled() and p2.editors["Tension2"].isEnabled()
    assert set(p2._anchored) == {"reverse1", "reverse2"} and all(not b.isHidden() for b in p2._anchored.values())
    assert [b.text() for b in p2._action_buttons] == []                                          # the buttons sit under their curve
    p2.run_action("reverse1")
    assert obj2.ReverseDir1 is True
    p2.editors["SubType"].write("Courbe de référence")
    p2.editors["SubType"].changed.emit()
    assert "RefCurve" in shown(p2) and not p2.editors["Continuity"].isEnabled()                 # greyed for a reference curve
    assert p2.editors["Line1"].edit.placeholderText() == "Défaut (Aucun)"
    obj3, p3 = _panel(doc, "AdvancedSurface_WfConic")
    assert p3.form.windowTitle() == "Définition de la conique"
    assert "UsePassPoint" not in shown(p3) and {"Support", "Point1", "Point2", "UseParameter", "Parameter", "Point3"} <= shown(p3)
    assert set(p3._headers) == {"Impositions aux extrémités", "Impositions aux points de passage"}
    assert [f.name for f in p3.fields][:8] == ["Support", "Point1", "Point2", "Direction", "Direction2", "UseTangentPoint",
                                               "TangentPoint", "UseParameter"]
    assert p3.editors["Parameter"].isEnabled() and not p3.editors["Point3"].isEnabled()          # parameter mode by default
    assert p3.editors["Direction"].isEnabled() and not p3.editors["TangentPoint"].isEnabled()
    p3.editors["UseParameter"].write(False)
    p3.editors["UseParameter"].changed.emit()
    assert not p3.editors["Parameter"].isEnabled() and p3.editors["Point3"].isEnabled()
    p3.editors["UseTangentPoint"].write(True)
    p3.editors["UseTangentPoint"].changed.emit()
    assert p3.editors["TangentPoint"].isEnabled() and not p3.editors["Direction"].isEnabled()
    assert p3._rows["UseTangentPoint"][0].text() == "Pt Tgt Intersection"


def test_spline_panel_table_buttons_and_advanced_parameters(doc, gui):
    obj, panel = _panel(doc, "AdvancedSurface_Spline")
    shown = lambda: {n for n, (_l, ed) in panel._rows.items() if not ed.isHidden()}           # noqa: E731
    assert panel.form.windowTitle() == "Définition de la courbe"
    ed = panel.editors["Points"]
    assert [ed.table.horizontalHeaderItem(i).text() for i in range(5)] == [
        "Points", "Dir. Tangentes", "Tensions", "Dir. courbure", "Rayon courbure"]
    assert not {"TangentDirs", "Tensions", "CurvatureDirs", "CurvatureRadii"} & set(panel.editors)    # carried by the table
    assert shown() == {"Points", "UseSupport", "Support", "Closed"} and panel._active == "Points"
    assert not panel.editors["Support"].isEnabled()                                          # until « Géométrie sur support »
    verts = [_feat(doc, "V%d" % i, Part.Vertex(V(10 * i, (i % 2) * 5, 0))) for i in range(4)]
    for v in verts[:3]:
        _click(panel, v, "Vertex1")
    assert len(obj.Points) == 3 and obj.OperationSuccess and ed.table.rowCount() == 3
    ed.table.item(0, 1).setText("1 0 0")                                                     # tangent direction of the first point
    ed.table.item(0, 2).setText("2")
    assert tuple(obj.TangentDirs[0]) == (1.0, 0.0, 0.0) and obj.Tensions[0] == 2.0
    ed.table.selectRow(0)
    ed.buttons["reverse_tangent"].click()
    assert tuple(obj.TangentDirs[0]) == (-1.0, 0.0, 0.0)
    ed.buttons["delete_tangent"].click()
    assert tuple(obj.TangentDirs[0]) == (0.0, 0.0, 0.0) and obj.Tensions[0] == 1.0
    ed.table.item(1, 3).setText("0 1 0")
    ed.table.item(1, 4).setText("4")
    assert tuple(obj.CurvatureDirs[1]) == (0.0, 1.0, 0.0) and obj.CurvatureRadii[1] == 4.0
    ed.table.selectRow(1)
    ed.buttons["delete_curvature"].click()
    assert tuple(obj.CurvatureDirs[1]) == (0.0, 0.0, 0.0) and obj.CurvatureRadii[1] == 0.0
    ed.radios["before"].setChecked(True)                                                      # insert before the chosen row
    ed.table.selectRow(1)
    _click(panel, verts[3], "Vertex1")
    assert obj.Points[1][0].Name == verts[3].Name and len(obj.Points) == 4
    ed.radios["replace"].setChecked(True)
    ed.table.selectRow(0)
    _click(panel, verts[2], "Vertex1")
    assert obj.Points[0][0].Name == verts[2].Name and len(obj.Points) == 4
    ed.table.selectRow(2)
    ed.buttons["delete_point"].click()
    assert len(obj.Points) == 3 and ed.table.rowCount() == 3
    assert [b.text() for b in panel._action_buttons] == ["Voir les paramètres >>"]
    panel.run_action("toggle_params")
    assert {"WilsonFowler", "StartDirection", "EndDirection"} <= shown()
    assert [b.text() for b in panel._action_buttons] == ["<< Masquer les paramètres"]
    panel.editors["UseSupport"].write(True)
    panel.editors["UseSupport"].changed.emit()
    assert panel.editors["Support"].isEnabled()
    assert panel._rows["Closed"][0].text() == "Courbe fermée"


def test_spine_contour_and_isoparametric_panels(doc, gui):
    shown = lambda panel: {n for n, (_l, ed) in panel._rows.items() if not ed.isHidden()}       # noqa: E731
    obj, panel = _panel(doc, "AdvancedSurface_WfSpine")
    assert panel.form.windowTitle() == "Courbe de contrôle :"
    assert shown(panel) == {"Curves", "Guides", "StartComputed", "StartPoint"}
    assert panel.editors["Curves"].table.horizontalHeaderItem(1).text() == "Section/Plan"
    assert panel.editors["Guides"].table.horizontalHeaderItem(1).text() == "Guide"
    assert sorted(panel.editors["Curves"].buttons) == ["after", "delete", "replace"]
    assert not panel.editors["StartPoint"].isEnabled()
    panel.editors["StartComputed"].write(False)
    panel.editors["StartComputed"].changed.emit()
    assert panel.editors["StartPoint"].isEnabled()
    c1, c2, c3 = (_feat(doc, "C%d" % i, Part.makeCircle(2.0, V(0, 0, 10 * i))) for i in range(3))
    assert panel._active == "Curves"                                                           # armed from the start
    _click(panel, c1)
    _click(panel, c3)
    ed = panel.editors["Curves"]
    assert obj.Curves == [c1, c3] and ed.table.rowCount() == 2
    ed.table.selectRow(0)
    ed.buttons["after"].click()
    _click(panel, c2)                                                                          # inserted after the first row
    assert obj.Curves == [c1, c2, c3]
    ed.table.selectRow(1)
    ed.buttons["delete"].click()
    assert obj.Curves == [c1, c3] and [b.text() for b in panel._action_buttons] == ["Inverser la direction"]
    panel.run_action("reverse")
    assert obj.Reverse is True
    obj2, p2 = _panel(doc, "AdvancedSurface_Contour")
    assert p2.form.windowTitle() == "Définition du contour" and shown(p2) == {"Surface", "Curves", "ExtrapolDistance"}
    assert [b.text() for b in p2.editors["Curves"].buttons.values()] == ["Ajouter après", "Ajouter avant", "Remplacer", "Supprimer"]
    assert p2._rows["ExtrapolDistance"][0].text() == "Distance d'extrapolation :" and obj2.ExtrapolDistance == 0.003
    before = _feat(doc, "Before", Part.makeLine(V(0, 0, 0), V(1, 0, 0)))
    after = _feat(doc, "After", Part.makeLine(V(1, 0, 0), V(2, 0, 0)))
    ed2 = p2.editors["Curves"]
    ed2.buttons["after"].click()                                                               # arms the list (the surface comes first)
    assert p2._active == "Curves"
    _click(p2, after)
    ed2.table.selectRow(0)
    ed2.buttons["before"].click()
    _click(p2, before)
    assert obj2.Curves == [before, after]
    obj3, p3 = _panel(doc, "AdvancedSurface_Isoparametric")
    assert p3.form.windowTitle() == "Isoparamètre" and shown(p3) == {"Support", "Point", "Direction", "SwapCells"}
    assert set(p3._headers) == {"Entrées"} and p3._rows["SwapCells"][0].text() == "Cellules permutées :"


def test_helix_and_spiral_panels_follow_the_catia_dialogs(doc, gui):
    shown = lambda panel: {n for n, (_l, ed) in panel._rows.items() if not ed.isHidden()}       # noqa: E731
    obj, panel = _panel(doc, "AdvancedSurface_WfHelix")
    assert panel.form.windowTitle() == "Définition de la courbe Hélice"
    order = ["Point1", "AxisRef", "HelixType", "Pitch", "Revolutions", "Height", "Orientation", "StartAngle", "VariationMode",
             "Taper", "TaperSense", "ProfileRef"]
    assert shown(panel) == set(order)
    assert [f.name for f in panel.fields][:len(order)] == order
    assert set(panel._headers) == {"Type", "Variation du rayon"}
    assert panel._rows["Point1"][0].text() == "Point de départ :" and panel._rows["Orientation"][0].text() == "Orientation :"
    assert panel.editors["AxisRef"].edit.placeholderText() == "Défaut (axe Z)"
    on = lambda name: panel.editors[name].isEnabled()                                          # noqa: E731
    assert on("Pitch") and on("Height") and not on("Revolutions")                              # Pas & Hauteur
    panel.editors["HelixType"].write("Pas & Révolutions")
    panel.editors["HelixType"].changed.emit()
    assert on("Pitch") and on("Revolutions") and not on("Height")
    panel.editors["HelixType"].write("Révolutions & Hauteur")
    panel.editors["HelixType"].changed.emit()
    assert not on("Pitch") and on("Revolutions") and on("Height")
    assert on("Taper") and on("TaperSense") and not on("ProfileRef")                           # radio « Angle de variation »
    assert sorted(panel.editors["VariationMode"].buttons) == ["Angle de variation", "Profil"]
    panel.editors["VariationMode"].write("Profil")
    panel.editors["VariationMode"].changed.emit()
    assert not on("Taper") and not on("TaperSense") and on("ProfileRef")
    assert [b.text() for b in panel._action_buttons] == ["Inverser la direction"]
    panel.run_action("reverse")
    assert obj.Reverse is True
    assert obj.getEnumerationsOfProperty("Orientation") == ["Sens inverse des aiguilles", "Sens des aiguilles"]
    obj2, p2 = _panel(doc, "AdvancedSurface_WfSpiral")
    assert p2.form.windowTitle() == "Définition de la courbe Spirale"
    assert [f.name for f in p2.fields][:10] == ["Support", "Point1", "RefDirection", "Radius", "Orientation", "SpiralType", "EndAngle",
                                                "Turns", "EndRadius", "Pitch"]
    assert "Direction" not in shown(p2) and p2._rows["Radius"][0].text() == "Rayon début :"
    on2 = lambda name: p2.editors[name].isEnabled()                                            # noqa: E731
    assert on2("EndAngle") and on2("Turns") and on2("EndRadius") and not on2("Pitch")          # Angle & Rayon
    p2.editors["SpiralType"].write("Angle & Pas")
    p2.editors["SpiralType"].changed.emit()
    assert on2("EndAngle") and on2("Pitch") and not on2("EndRadius")
    p2.editors["SpiralType"].write("Rayon & Pas")
    p2.editors["SpiralType"].changed.emit()
    assert not on2("EndAngle") and not on2("Turns") and on2("EndRadius") and on2("Pitch")
    assert set(p2._headers) == {"Type"}


_SWEEP_COMMON = {"ControlCurve", "Relimit1", "Relimit2", "AngularCorrection", "AngularCorrectionValue", "GuideDeviation",
                 "GuideDeviationValue", "RemoveCuts", "CutRetreat", "FillTwisted", "C0AsTwisted", "ConnectionStrategy",
                 "CanonicalDetection"}


def test_sweep_panel_follows_the_catia_explicit_subtypes(doc, gui):
    shown = lambda panel: {n for n, (_l, ed) in panel._rows.items() if not ed.isHidden()}       # noqa: E731
    obj, panel = _panel(doc, "AdvancedSurface_SweepSurface")
    assert panel.form.windowTitle() == "Définition de la surface de balayage"
    assert list(obj.getEnumerationsOfProperty("SubType")) == ["Avec surface de référence", "Avec deux courbes guides",
                                                              "Avec direction d'extraction"]
    assert obj.SubType == "Avec deux courbes guides" and shown(panel) == {"ProfileType", "SubType", "Profile", "Guide1", "Guide2"} | _SWEEP_COMMON
    assert panel._rows["Guide1"][0].text() == "Courbe guide 1 :"
    panel.editors["SubType"].write("Avec surface de référence")
    panel.editors["SubType"].changed.emit()
    assert shown(panel) == {"ProfileType", "SubType", "Profile", "Guide1", "RefSurface", "DraftAngle"} | _SWEEP_COMMON
    panel.editors["SubType"].write("Avec direction d'extraction")
    panel.editors["SubType"].changed.emit()
    assert shown(panel) == {"ProfileType", "SubType", "Profile", "Guide1", "DraftDirection", "DraftAngle"} | _SWEEP_COMMON
    assert not obj.OperationSuccess                                                            # no profile or guide yet


def test_catia_sweep_computes_through_its_subtype(doc):
    from SweepFeature import make_catia_sweep_object, resolve_mode
    prof = _feat(doc, "Prof", Part.makeLine(V(0, 0, 0), V(0, 5, 0)))
    guide = _feat(doc, "Guide", Part.makeLine(V(0, 0, 0), V(10, 0, 0)))
    sw = make_catia_sweep_object(doc)
    sw.Profile, sw.Guide1, sw.SubType = (prof, ["Edge1"]), (guide, ["Edge1"]), "Avec direction d'extraction"
    doc.recompute()
    assert resolve_mode(sw) == "Explicite — Direction d'extraction"
    assert sw.OperationSuccess, [d.message_fr for d in load_diagnostics(sw).items]
    assert abs(sw.Shape.Area - 50.0) < 1e-6


def test_sweep_line_profile_type_lists_its_own_subtypes(doc, gui):
    shown = lambda panel: {n for n, (_l, ed) in panel._rows.items() if not ed.isHidden()}       # noqa: E731
    obj, panel = _panel(doc, "AdvancedSurface_SweepSurface")
    assert sorted(panel.editors["ProfileType"].buttons) == ["Cercle", "Conique", "Explicite", "Ligne"] and "ProfileType" in shown(panel)
    panel.editors["ProfileType"].write("Ligne")
    panel.editors["ProfileType"].changed.emit()
    expected = ["Deux limites", "Limite et médiane", "Avec surface de référence", "Avec courbe de référence",
                "Avec surface de tangence", "Avec direction de dépouille", "Avec deux surfaces de tangence"]
    assert list(obj.getEnumerationsOfProperty("SubType")) == expected and obj.SubType == "Deux limites"
    box = panel.editors["SubType"].box
    assert [box.itemText(i) for i in range(box.count())] == expected
    assert shown(panel) == {"ProfileType", "SubType", "Guide1", "Guide2", "Length1", "Length2"} | _SWEEP_COMMON
    panel.editors["SubType"].write("Avec direction de dépouille")
    panel.editors["SubType"].changed.emit()
    assert shown(panel) == {"ProfileType", "SubType", "Guide1", "DraftDirection", "DraftAngle", "Length1", "Length2"} | _SWEEP_COMMON
    panel.editors["ProfileType"].write("Explicite")
    panel.editors["ProfileType"].changed.emit()
    assert obj.SubType == "Avec deux courbes guides" and "Profile" in shown(panel)


def test_sweep_line_computes_and_refuses_uncomputed_subtypes(doc):
    from SweepFeature import make_catia_sweep_object, set_profile_type
    from advanced_surface_core.persist import load_diagnostics
    guide = _feat(doc, "G", Part.makeLine(V(0, 0, 0), V(10, 0, 0)))
    sw = make_catia_sweep_object(doc)
    set_profile_type(sw, "Ligne")
    sw.ProfileType = "Ligne"
    sw.Guide1, sw.Length1, sw.Length2 = (guide, ["Edge1"]), 5.0, 0.0
    sw.SubType = "Avec direction de dépouille"
    sw.DraftDirection = V(0, 1, 0)
    doc.recompute()
    assert sw.OperationSuccess, [d.message_fr for d in load_diagnostics(sw).items]
    assert abs(sw.Shape.Area - 50.0) < 1e-6
    sw.SubType = "Avec courbe de référence"
    doc.recompute()
    assert not sw.OperationSuccess and "AS_INPUT_INVALID" in [d.code for d in load_diagnostics(sw).items]


def test_sweep_circle_profile_type(doc, gui):
    from advanced_surface_core.persist import load_diagnostics
    shown = lambda panel: {n for n, (_l, ed) in panel._rows.items() if not ed.isHidden()}       # noqa: E731
    obj, panel = _panel(doc, "AdvancedSurface_SweepSurface")
    panel.editors["ProfileType"].write("Cercle")
    panel.editors["ProfileType"].changed.emit()
    assert list(obj.getEnumerationsOfProperty("SubType")) == [
        "Trois guides", "Deux guides et rayon", "Centre et deux angles", "Centre et rayon", "Deux guides et surface de tangence",
        "Une guide et surface de tangence", "Courbe limite et surface de tangence"]
    assert shown(panel) == {"ProfileType", "SubType", "Guide1", "Guide2", "Guide3"} | _SWEEP_COMMON
    panel.editors["SubType"].write("Deux guides et rayon")
    panel.editors["SubType"].changed.emit()
    assert shown(panel) == {"ProfileType", "SubType", "Guide1", "Guide2", "Radius"} | _SWEEP_COMMON
    panel.editors["SubType"].write("Courbe limite et surface de tangence")
    panel.editors["SubType"].changed.emit()
    assert shown(panel) == {"ProfileType", "SubType", "Guide1", "RefSurface", "Radius", "DraftAngle", "Angle2"} | _SWEEP_COMMON
    assert not obj.OperationSuccess and "AS_INPUT_INVALID" in [d.code for d in load_diagnostics(obj).items]


def test_sweep_conic_two_guides_computes(doc, gui):
    from SweepFeature import make_catia_sweep_object, set_profile_type
    from advanced_surface_core.persist import load_diagnostics
    g1 = _feat(doc, "G1", Part.makeLine(V(0, 0, 0), V(10, 0, 0)))
    g2 = _feat(doc, "G2", Part.makeLine(V(0, 10, 0), V(10, 10, 0)))
    s1 = _feat(doc, "S1", Part.makePlane(10, 10, V(0, 0, 0), V(0, 1, -1)))
    s2 = _feat(doc, "S2", Part.makePlane(10, 10, V(0, 10, 0), V(0, 1, 1)))
    sw = make_catia_sweep_object(doc)
    set_profile_type(sw, "Conique")
    sw.ProfileType = "Conique"
    sw.Guide1, sw.Guide2 = (g1, ["Edge1"]), (g2, ["Edge1"])
    sw.RefSurface, sw.RefSurface2, sw.DraftAngle, sw.Angle2 = (s1, ["Face1"]), (s2, ["Face1"]), 0.0, 0.0
    doc.recompute()
    assert sw.OperationSuccess, [d.message_fr for d in load_diagnostics(sw).items]
    bb = sw.Shape.BoundBox
    assert bb.YMin > -1e-6 and bb.YMax < 10 + 1e-6 and bb.ZLength > 1.0                  # an arch between the guides
    sw.SubType = "Trois courbes guides"
    doc.recompute()
    assert not sw.OperationSuccess


def test_sweep_common_options_and_median(doc, gui):
    from SweepFeature import make_catia_sweep_object, set_profile_type
    from advanced_surface_core.persist import load_diagnostics
    obj, panel = _panel(doc, "AdvancedSurface_SweepSurface")
    assert {"Éléments optionnels", "Lissage du balayage", "Gestion des zones vrillées"} <= set(panel._headers)
    on = lambda name: panel.editors[name].isEnabled()                                            # noqa: E731
    assert not on("AngularCorrectionValue") and not on("GuideDeviationValue") and on("CutRetreat")
    assert panel.editors["AngularCorrectionValue"].read() == 0.5 and panel.editors["CutRetreat"].read() == 2
    panel.editors["AngularCorrection"].write(True)
    panel.editors["AngularCorrection"].changed.emit()
    assert on("AngularCorrectionValue")
    panel.editors["RemoveCuts"].write(False)
    panel.editors["RemoveCuts"].changed.emit()
    assert not on("CutRetreat")
    g1 = _feat(doc, "G1", Part.makeLine(V(0, 0, 0), V(10, 0, 0)))
    g2 = _feat(doc, "G2", Part.makeLine(V(0, 3, 0), V(10, 3, 0)))
    sw = make_catia_sweep_object(doc)
    set_profile_type(sw, "Ligne")
    sw.ProfileType = "Ligne"
    sw.SubType = "Limite et médiane"
    sw.Guide1, sw.Guide2 = (g1, ["Edge1"]), (g2, ["Edge1"])
    doc.recompute()
    assert sw.OperationSuccess, [d.message_fr for d in load_diagnostics(sw).items]
    assert abs(sw.Shape.BoundBox.YMin) < 1e-6 and abs(sw.Shape.BoundBox.YMax - 6.0) < 1e-6   # limit at 0, mirrored limit at 6
    sw.MedianCurve = False                                                                    # Guide2 is then the second limit
    doc.recompute()
    assert abs(sw.Shape.BoundBox.YMax - 3.0) < 1e-6
    sw.ControlCurve = (g2, ["Edge1"])
    doc.recompute()
    assert sw.OperationSuccess and "AS_OPTION_NOT_APPLIED" in [d.code for d in load_diagnostics(sw).items]


def test_offset_panels(doc, gui):
    shown = lambda panel: {n for n, (_l, ed) in panel._rows.items() if not ed.isHidden()}       # noqa: E731
    obj, panel = _panel(doc, "AdvancedSurface_OffsetSurface")
    assert panel.form.windowTitle() == "Définition de la surface décalée"
    assert shown(panel) == {"SourceSurface", "Distance", "Reverse", "BothSides", "Smoothing", "Deviation"}
    assert not panel.editors["Deviation"].isEnabled()
    panel.editors["Smoothing"].write("Local")
    panel.editors["Smoothing"].changed.emit()
    assert panel.editors["Deviation"].isEnabled()
    o2, p2 = _panel(doc, "AdvancedSurface_VariableOffset")
    assert p2.form.windowTitle() == "Définition de la surface décalée variable"
    assert shown(p2) == {"SourceSurface", "Distance", "Points", "Values", "Reverse"}
    o3, p3 = _panel(doc, "AdvancedSurface_RoughOffset")
    assert p3.form.windowTitle() == "Définition de la surface décalée floue"
    assert shown(p3) == {"SourceSurface", "Distance", "Deviation"}


def test_fillet_panels_and_tangent_propagation(doc, gui):
    from RibbonFillet import make_edge_fillet_object
    from advanced_surface_core.persist import load_diagnostics
    shown = lambda panel: {n for n, (_l, ed) in panel._rows.items() if not ed.isHidden()}       # noqa: E731
    obj, panel = _panel(doc, "AdvancedSurface_EdgeFillet")
    assert panel.form.windowTitle() == "Définition du congé"
    assert shown(panel) == {"Line1", "Ends", "Radius", "EndRadius", "SelectionMode", "UseConic", "ConicRatio", "TrimRibbons",
                            "Assemble"}
    assert not panel.editors["ConicRatio"].isEnabled() and panel.editors["Assemble"].read() is True
    panel.editors["UseConic"].write(True)
    panel.editors["UseConic"].changed.emit()
    assert panel.editors["ConicRatio"].isEnabled()
    o2, p2 = _panel(doc, "AdvancedSurface_FaceFillet")
    assert p2.form.windowTitle() == "Congé face-face"
    assert shown(p2) == {"Face1", "Face2", "Ends", "Radius", "UseConic", "ConicRatio", "Assemble"}
    # a rounded slab: selecting one edge of the top face propagates along the four tangent-continuous edges only in Tangence mode
    box = _feat(doc, "Box", Part.makeBox(10, 10, 10))
    top = [i + 1 for i, e in enumerate(box.Shape.Edges) if abs(e.BoundBox.ZMin - 10) < 1e-9 and abs(e.BoundBox.ZMax - 10) < 1e-9]
    f = make_edge_fillet_object(doc)
    f.Line1, f.Radius = (box, ["Edge%d" % top[0]]), 1.0
    doc.recompute()
    assert f.OperationSuccess, [d.message_fr for d in load_diagnostics(f).items]
    vol_one = f.Shape.Volume
    f.SelectionMode = "Arêtes"
    doc.recompute()
    assert f.Shape.Volume > vol_one - 1e-9                                                    # only the chosen edge is rounded
    f.Ends = "Maximum"
    doc.recompute()
    assert f.OperationSuccess and "AS_OPTION_NOT_APPLIED" in [d.code for d in load_diagnostics(f).items]


def test_features_without_modes_still_show_everything(doc, gui):
    obj, panel = _panel(doc, "AdvancedSurface_Join")
    assert all(not ed.isHidden() for _l, ed in panel._rows.values())


def test_multi_mode_dialogs_are_titled_like_catia(doc, gui):
    _o, panel = _panel(doc, "AdvancedSurface_WfPoint")
    assert panel.form.windowTitle() == "Définition de point"


# ------------------------------------------------------------------------- bloc Référence (point d'origine, système d'axes)
def _axes(doc, name, base, axis, angle):
    ax = doc.addObject("App::Placement", name)
    ax.Placement = App.Placement(base, App.Rotation(axis, angle))
    return ax


def test_point_coordinates_relative_to_a_reference_point_and_axes(doc):
    from WireframeCurves import make_point_object
    ref = _feat(doc, "Ref", Part.Vertex(V(10, 0, 0)))
    p = make_point_object(doc)
    p.Point1 = V(1, 2, 3)
    doc.recompute()
    assert (p.Shape.Point - V(1, 2, 3)).Length < 1e-12                                          # default: absolute origin
    p.RefPoint = (ref, [""])
    doc.recompute()
    assert (p.Shape.Point - V(11, 2, 3)).Length < 1e-12                                         # offset from the reference point
    ax = _axes(doc, "Ax", V(0, 0, 0), V(0, 0, 1), 90.0)
    p.RefAxes = (ax, [""])
    doc.recompute()
    assert (p.Shape.Point - V(10 - 2, 1, 3)).Length < 1e-9                                      # (1,2,3) rotated 90 deg about Z, from (10,0,0)


def test_axes_origin_is_the_default_reference_point(doc):
    from WireframeCurves import make_point_object
    ax = _axes(doc, "Ax", V(5, 5, 5), V(0, 0, 1), 0.0)
    p = make_point_object(doc)
    p.Point1, p.RefAxes = V(1, 0, 0), (ax, [""])
    doc.recompute()
    assert (p.Shape.Point - V(6, 5, 5)).Length < 1e-12


def test_reference_vertex_selected_as_a_sub_element(doc):
    from WireframeCurves import make_point_object
    line = _feat(doc, "L", Part.makeLine(V(0, 0, 0), V(0, 0, 8)))
    p = make_point_object(doc)
    p.Point1, p.RefPoint = V(1, 1, 1), (line, ["Vertex2"])
    doc.recompute()
    assert (p.Shape.Point - V(1, 1, 9)).Length < 1e-12


def test_unreadable_reference_is_a_typed_error(doc):
    from WireframeCurves import make_point_object
    bad = doc.addObject("App::DocumentObjectGroup", "Grp")                                      # no shape, no placement-based point
    p = make_point_object(doc)
    p.RefAxes = (bad, [""])
    doc.recompute()
    from advanced_surface_core.persist import load_diagnostics
    assert not p.OperationSuccess
    assert "AS_INPUT_INVALID" in [d.code for d in load_diagnostics(p).items]


def test_reference_block_appears_only_for_coordinates_with_catia_defaults(doc, gui):
    obj, panel = _panel(doc, "AdvancedSurface_WfPoint")
    assert panel._ref_header is not None and not panel._ref_header.isHidden()
    assert panel.editors["RefPoint"].edit.placeholderText() == "Défaut (Origine)"
    assert panel.editors["RefAxes"].edit.placeholderText() == "Par défaut (Absolu)"
    panel.editors["SubType"].write("Entre deux points")
    panel.editors["SubType"].changed.emit()
    assert panel._ref_header.isHidden() and panel._rows["RefPoint"][1].isHidden()


def test_selection_prefills_the_reference_point(doc, gui):
    ref = _feat(doc, "Ref", Part.Vertex(V(3, 0, 0)))
    obj, panel = _panel(doc, "AdvancedSurface_WfPoint", selection=[(ref, [])])
    assert panel.editors["RefPoint"].read()[0] is ref


def test_fields_are_ordered_type_then_selections_then_parameters(doc):
    from HybridOps import make_join_object
    from WireframeCurves import make_point_object
    names = [f.name for f in PS.describe(make_join_object(doc))]
    assert names[0] == "Elements" and names[1:] == sorted(names[1:])                             # selections first, then parameters
    p = make_point_object(doc)
    names = [f.name for f in PS.visible_fields("Point", p, PS.describe(p))]
    assert names == ["SubType", "Point1", "RefPoint", "RefAxes"]                                  # the table's order, reference last
    p.SubType = "Sur courbe"
    assert [f.name for f in PS.visible_fields("Point", p, PS.describe(p))] == [
        "SubType", "Line1", "CurveMode", "Distance", "Euclidean", "RefPoint", "FromEnd"]


def test_panel_rows_follow_the_catia_order_for_points(doc, gui):
    obj, panel = _panel(doc, "AdvancedSurface_WfPoint")
    rows = [f.name for f in panel.fields]
    assert rows[:2] == ["SubType", "Point1"]
    for sub, expected in (("Coordonnées", ["SubType", "Point1", "RefPoint", "RefAxes"]),                  # X Y Z, then the block
                          ("Sur courbe", ["SubType", "Line1", "CurveMode", "Distance", "Euclidean", "RefPoint", "FromEnd"]),
                          ("Sur plan", ["SubType", "RefPlane", "PlaneH", "PlaneV", "RefPoint", "ProjSurface"]),
                          ("Sur surface", ["SubType", "RefSurface", "Direction", "Distance", "RefPoint"]),
                          ("Entre deux points", ["SubType", "Point1", "Point2", "Ratio", "Support", "FromEnd"])):
        obj.SubType = sub
        visible = {f.name for f in PS.visible_fields("Point", obj, panel.fields)}
        assert [n for n in rows if n in visible] == expected, sub


# ------------------------------------------------------------------------- affichage du résultat
def test_view_style_makes_points_and_curves_visible():
    class _View:
        Visibility = False
        DisplayMode = "Flat Lines"
        PointSize = 2.0
        PointColor = (0.0, 0.0, 0.0)
        LineWidth = 1.0

    class _Obj:
        def __init__(self, shape):
            self.Shape, self.ViewObject = shape, _View()

    point = _Obj(Part.Vertex(V(0, 0, 0)))
    GP.apply_view_style(point)
    # a lone vertex is only drawn in the Points display mode of the Part view (what the old construction point relied on)
    assert point.ViewObject.Visibility is True and point.ViewObject.DisplayMode == "Points" and point.ViewObject.PointSize >= 8.0
    line = _Obj(Part.makeLine(V(0, 0, 0), V(1, 0, 0)))
    GP.apply_view_style(line)
    assert line.ViewObject.Visibility is True and line.ViewObject.LineWidth >= 2.0 and line.ViewObject.DisplayMode == "Flat Lines"
    face = _Obj(Part.makePlane(1, 1))
    GP.apply_view_style(face)
    assert face.ViewObject.Visibility is True and face.ViewObject.PointSize == 2.0 and face.ViewObject.DisplayMode == "Flat Lines"
    headless = types.SimpleNamespace(ViewObject=None, Shape=Part.Vertex(V(0, 0, 0)))
    GP.apply_view_style(headless)                                                               # no GUI: nothing happens


def test_recompute_never_changes_the_visibility_the_user_chose(doc):
    from advanced_surface_services.common import style_result_view
    from WireframeCurves import make_point_object

    class _View:
        Visibility = False
        DisplayMode = "Flat Lines"
        PointSize = 2.0
        PointColor = (0.0, 0.0, 0.0)

    p = make_point_object(doc)
    view = _View()
    holder = types.SimpleNamespace(Shape=p.Shape, ViewObject=view)
    style_result_view(holder)
    assert view.Visibility is False and view.DisplayMode == "Points"                              # style yes, visibility untouched


def test_panel_recompute_applies_the_view_style(doc, gui):
    obj, panel = _panel(doc, "AdvancedSurface_WfPoint")
    calls = []
    orig = GP.apply_view_style
    GP.apply_view_style = lambda o: calls.append(o.Name)
    try:
        panel.recompute()
    finally:
        GP.apply_view_style = orig
    assert calls == [obj.Name]


def test_result_view_provider_picks_points_mode_for_vertices_only():
    import ViewProviders as VP

    class _VObj:
        Proxy = None
        DisplayMode = "Flat Lines"
        PointSize = 2.0
        PointColor = (0.0, 0.0, 0.0)
        LineWidth = 1.0
        LineColor = (0.0, 0.0, 0.0)

    class _Obj:
        def __init__(self, shape):
            self.Shape, self.ViewObject = shape, _VObj()
            self.ViewObject.Object = self

    point = _Obj(Part.Vertex(V(0, 0, 0)))
    assert VP.attach_result_view(point) is True and isinstance(point.ViewObject.Proxy, VP.ViewProviderResult)
    point.ViewObject.Proxy.updateData(point, "Shape")
    assert point.ViewObject.PointSize == 8.0
    assert point.ViewObject.Proxy.getDefaultDisplayMode() == "Points" and "Points" in point.ViewObject.Proxy.getDisplayModes(None)
    assert VP.attach_result_view(point) is False                                   # already attached: left alone
    point.Shape = Part.makeLine(V(0, 0, 0), V(1, 0, 0))                          # becomes a curve: the mode follows
    point.ViewObject.Proxy.updateData(point, "Shape")
    assert point.ViewObject.DisplayMode == "Flat Lines" and point.ViewObject.LineWidth == 2.0
    assert point.ViewObject.PointSize == 2.0                      # a curve's end points must not hide a short curve
    face = _Obj(Part.makePlane(1, 1))
    VP.attach_result_view(face)
    face.ViewObject.Proxy.updateData(face, "Shape")
    assert face.ViewObject.Proxy.getDefaultDisplayMode() == "Flat Lines" and face.ViewObject.LineWidth == 1.0   # faces untouched
    assert VP.attach_result_view(types.SimpleNamespace(ViewObject=None)) is False                              # headless


def test_each_property_is_set_even_if_one_is_refused():
    from advanced_surface_services.common import style_result_view

    class _View:
        PointSize = 2.0
        PointColor = (0.0, 0.0, 0.0)

        def __setattr__(self, name, value):
            if name == "DisplayMode":
                raise ValueError("not part of the enumeration")                   # what the headless GUI does
            object.__setattr__(self, name, value)

    holder = types.SimpleNamespace(Shape=Part.Vertex(V(0, 0, 0)), ViewObject=_View())
    style_result_view(holder)
    assert holder.ViewObject.PointSize == 8.0 and holder.ViewObject.PointColor == (1.0, 0.8, 0.0)


def test_style_keeps_curve_end_points_small_and_default_line_is_long_enough(doc):
    from advanced_surface_services.common import style_result_view
    from WireframeFeatures import make_line_object

    class _View:
        DisplayMode = "Flat Lines"
        PointSize = 8.0
        LineWidth = 1.0

    holder = types.SimpleNamespace(Shape=Part.makeLine(V(0, 0, 0), V(1, 0, 0)), ViewObject=_View())
    style_result_view(holder)
    assert holder.ViewObject.PointSize == 2.0 and holder.ViewObject.LineWidth == 2.0
    line = make_line_object(doc)
    assert line.OperationSuccess and line.Shape.Length >= 10.0 - 1e-9


# ------------------------------------------------------------------------- sélection depuis la vue 3D
def _click(panel, obj, sub="", pos=(0.0, 0.0, 0.0)):
    panel.on_pick(obj.Document.Name, obj.Name, sub, pos)


def test_first_required_field_is_armed_and_the_observer_registered(doc, gui):
    obj, panel = _panel(doc, "AdvancedSurface_Split")
    assert panel._active == "Line1" and len(gui.observers) == 1
    assert "Cliquez dans la vue 3D" in panel.status.text()


def test_clicks_fill_the_fields_in_turn_and_clear_the_view_selection(doc, gui):
    a = _feat(doc, "A", Part.makeLine(V(0, 0, 0), V(10, 0, 0)))
    b = _feat(doc, "B", Part.makeLine(V(4, -5, 0), V(4, 5, 0)))
    obj, panel = _panel(doc, "AdvancedSurface_Split")
    _click(panel, a, "Edge1")
    assert panel.editors["Line1"].read() == (a, "Edge1") and panel._active == "Line2"           # moved on to the next field
    _click(panel, b, "Edge1")
    assert panel.editors["Line2"].read() == (b, "Edge1") and panel._active is None              # nothing left to fill
    assert gui.cleared == 2 and obj.Line1[0] is a and obj.Line2[0] is b                          # applied to the feature at once


def test_list_fields_stay_armed_and_a_second_click_removes_the_element(doc, gui):
    a, b = (_feat(doc, n, Part.makeLine(V(0, 0, 0), V(1, 0, 0))) for n in "AB")
    obj, panel = _panel(doc, "AdvancedSurface_Join")
    _click(panel, a)
    _click(panel, b, "Edge1")
    assert panel.editors["Elements"].read() == [(a, ""), (b, "Edge1")] and panel._active == "Elements"
    _click(panel, a)
    assert panel.editors["Elements"].read() == [(b, "Edge1")]


def test_wrong_element_type_is_refused_with_a_message(doc, gui):
    box = _feat(doc, "Box", Part.makeBox(1, 1, 1))
    obj, panel = _panel(doc, "AdvancedSurface_ReflectLine")
    assert panel._active == "Face1"
    _click(panel, box, "Edge3")
    assert panel.editors["Face1"].read() is None and "cliquez sur une face" in panel.status.text()
    _click(panel, box, "Face2")
    assert panel.editors["Face1"].read() == (box, "Face2")


def test_vector_field_picks_a_vertex_exactly_or_the_click_position(doc, gui):
    line = _feat(doc, "L", Part.makeLine(V(0, 0, 0), V(0, 0, 8)))
    obj, panel = _panel(doc, "AdvancedSurface_WfPoint")
    assert panel._active is None                                                                 # coordinates: nothing armed by default
    panel.editors["Point1"].pick_btn.click()
    assert panel._active == "Point1"
    _click(panel, line, "Vertex2", pos=(0.1, 0.1, 7.9))
    assert panel.editors["Point1"].read() == (0.0, 0.0, 8.0) and panel._active is None           # exact vertex, then disarmed
    panel.editors["Point1"].pick_btn.click()
    _click(panel, line, "Edge1", pos=(0.0, 0.0, 3.5))
    assert panel.editors["Point1"].read() == (0.0, 0.0, 3.5)
    assert (obj.Shape.Point - V(0, 0, 3.5)).Length < 1e-12


def test_optional_reference_fields_are_not_armed_by_themselves_but_can_be_clicked(doc, gui):
    ref = _feat(doc, "Ref", Part.Vertex(V(5, 0, 0)))
    obj, panel = _panel(doc, "AdvancedSurface_WfPoint")
    panel.editors["RefPoint"].activated.emit()
    assert panel._active == "RefPoint"
    _click(panel, ref, "")
    assert panel.editors["RefPoint"].read() == (ref, "")


def test_second_click_on_the_field_disarms_it_and_hiding_it_disarms_too(doc, gui):
    obj, panel = _panel(doc, "AdvancedSurface_WfPoint")
    panel.editors["SubType"].write("Centre du cercle / de la sphère / de l'ellipse")
    panel.editors["SubType"].changed.emit()
    panel.activate_first_empty()
    assert panel._active == "Line1"                                                              # the first required field of this type
    panel.editors["Line1"].activated.emit()
    assert panel._active is None
    panel.editors["Line1"].activated.emit()
    assert panel._active == "Line1"
    panel.editors["SubType"].write("Entre deux points")
    panel.editors["SubType"].changed.emit()
    assert panel._active is None                                                                 # Line1 is no longer shown


def test_own_object_and_unarmed_clicks_are_ignored(doc, gui):
    a = _feat(doc, "A", Part.makeLine(V(0, 0, 0), V(1, 0, 0)))
    obj, panel = _panel(doc, "AdvancedSurface_Split")
    _click(panel, obj, "Edge1")                                                                  # the preview object itself
    assert panel.editors["Line1"].read() is None
    panel.deactivate()
    _click(panel, a, "Edge1")
    assert panel.editors["Line1"].read() is None


def test_observer_is_removed_when_the_panel_closes(doc, gui):
    obj, panel = _panel(doc, "AdvancedSurface_Split")
    assert len(gui.observers) == 1
    panel.reject()
    assert gui.observers == []
    a = _feat(doc, "A", Part.makeLine(V(0, 0, 0), V(10, 0, 0)))
    obj2, p2 = _panel(doc, "AdvancedSurface_Join")
    p2.editors["Elements"].write([(a, "")])
    assert len(gui.observers) == 1 and p2.accept() is True and gui.observers == []


def test_button_without_selection_arms_the_field(doc, gui):
    obj, panel = _panel(doc, "AdvancedSurface_Split")
    panel.deactivate()
    panel.editors["Line2"].pick_btn.click()                                                      # nothing selected in the view
    assert panel._active == "Line2"


def test_toolbars_follow_the_construction_curves_surfaces_organisation():
    """Barres : Éléments de construction (un seul menu : point, droite, plan, cercle, spline) ; Opérations filaires ; Surfaces (avec « Plus ») ; Opérations de surface ;
    Édition de surface ; Analyse (organisation proposée d'après CATIA et NX)."""
    toolbars = dict(FC.LAYOUT)
    assert [t for t, _items in FC.LAYOUT] == ["Éléments de construction", "Opérations filaires", "Surfaces", "Opérations de surface",
                                              "Édition de surface", "Analyse", "Formes développées", "Gabarits BiW"]
    label = lambda i: i.label if isinstance(i, FC.Group) else (FC.BY_COMMAND[i].label if i in FC.BY_COMMAND else i.split("_")[1])   # noqa: E731
    assert [label(i) for i in toolbars["Éléments de construction"]] == ["Éléments de construction", "Autres éléments", "Courbes spéciales"]
    assert [label(i) for i in toolbars["Opérations filaires"]] == ["Opérations filaires", "Extraction", "Outils de courbes"]
    assert [label(i) for i in toolbars["Surfaces"]] == ["Extrusion", "Balayage", "Multi-sections", "Fill",
                                                       "Surface de raccord", "Décalage", "Plus"]
    by = {g.label: g.commands for g in FC.layout_groups()}
    assert by["Opérations filaires"][:2] == ("AdvancedSurface_WfIntersection", "AdvancedSurface_WfProjection")
    assert [FC.BY_COMMAND[c].label for c in by["Plus"]] == ["Surface réglée", "Plan limité", "Tube", "Boucher les ouvertures", "Épaissir", "Patch", "Surface par bords"]
    assert by["Multi-sections"][-1] == "AdvancedSurface_CurveMesh"
    assert [FC.BY_COMMAND[c].label for c in by["Analyse"]][:2] == ["Analyse de connexion", "Analyse de courbure"]
    assert len(toolbars["Édition de surface"]) == 4 and label(toolbars["Édition de surface"][-1]) == "Structure NURBS"
    assert [FC.BY_COMMAND[c].label for c in by["Structure NURBS"]] == ["Reconstruire", "Ajuster à la tolérance", "Changer le degré", "Nœuds", "Lissage"]
    assert dict(FC.LAYOUT)["Gabarits BiW"] == ["AdvancedSurface_Junction", "AdvancedSurface_SeatDiabolo"]


def test_insertion_menu_lists_every_command_once_in_catia_submenus():
    legacy = ["AdvancedSurface_Loft", "AdvancedSurface_Sweep", "AdvancedSurface_Fill",
              "AdvancedSurface_ConstructionPoint", "AdvancedSurface_ConstructionLine"]   # Offset, Blend, ThroughCurves: replaced
    listed = [c for _t, commands in FC.MENU_LAYOUT for c in commands]
    assert sorted(listed) == sorted(legacy + FC.command_names())
    assert FC.MENU_TITLE == "Insertion"
    assert [t for t, _ in FC.MENU_LAYOUT] == ["Fil de fer", "Surfaces", "Opérations", "Analyse", "Surfaces optimisées",
                                              "Structure NURBS", "Formes développées", "Gabarits BiW"]


def test_labels_use_the_french_names_of_the_catia_command_headers():
    wanted = {"AdvancedSurface_WfPolyline": "Polydroite", "AdvancedSurface_WfBoundary": "Limite", "AdvancedSurface_Join": "Assemblage",
              "AdvancedSurface_Split": "Coupe", "AdvancedSurface_Trim": "Découpage assemblé", "AdvancedSurface_Untrim": "Restaurer",
              "AdvancedSurface_Extrapolate": "Extrapolation", "AdvancedSurface_Bump": "Bombage", "AdvancedSurface_SeatDiabolo": "Diabolo",
              "AdvancedSurface_Unfold": "Dépliage", "AdvancedSurface_Develop": "Développé"}
    for command, label in wanted.items():
        assert FC.BY_COMMAND[command].label == label


def test_bitangent_variable_and_chord_fillet_panels(doc, gui):
    shown = lambda panel: {n for n, (_l, ed) in panel._rows.items() if not ed.isHidden()}       # noqa: E731
    o, p = _panel(doc, "AdvancedSurface_ShapeFillet")
    assert p.form.windowTitle() == "Définition du congé de raccordement"
    assert shown(p) == {"Face1", "Face2", "RadiusMode", "Radius", "Chord", "Ends", "UseConic", "ConicRatio", "TrimSupport1",
                        "TrimSupport2", "Assemble"}
    assert p.editors["Radius"].isEnabled() and not p.editors["Chord"].isEnabled()
    p.editors["RadiusMode"].write("Corde")
    p.editors["RadiusMode"].changed.emit()
    assert p.editors["Chord"].isEnabled() and not p.editors["Radius"].isEnabled()
    o2, p2 = _panel(doc, "AdvancedSurface_VariableFillet")
    assert p2.form.windowTitle() == "Congé de rayon variable"
    assert {"Line1", "Points", "Values", "Radius", "Variation"} <= shown(p2)
    o3, p3 = _panel(doc, "AdvancedSurface_ChordFillet")
    assert p3.form.windowTitle() == "Congé à longueur de corde"
    assert "Line1" in shown(p3) and "Radius" in shown(p3)


def test_tritangent_fillet_panel(doc, gui):
    o, p = _panel(doc, "AdvancedSurface_TritangentFillet")
    assert p.form.windowTitle() == "Définition du congé tritangent"
    assert {n for n, (_l, ed) in p._rows.items() if not ed.isHidden()} == {"Face1", "Face2", "RemoveFace", "Ends", "UseConic",
                                                                          "ConicRatio", "Assemble"}


def test_reference_point_accepts_a_click_on_a_curve_and_takes_the_nearest_end(doc, gui):
    line = _feat(doc, "L", Part.makeLine(V(0, 0, 0), V(0, 0, 8)))
    obj, panel = _panel(doc, "AdvancedSurface_WfPoint")
    panel.editors["RefPoint"].activated.emit()
    _click(panel, line, "Edge1", pos=(0.0, 0.0, 7.0))
    assert panel.editors["RefPoint"].read() == (line, "Vertex2")


def test_context_menu_creates_an_element_and_puts_it_in_the_field(doc, gui, monkeypatch):
    import FloatingDialog
    shown = []
    monkeypatch.setattr(FloatingDialog, "show_panel", lambda panel, g, nested_in=None: shown.append((panel, nested_in)))
    p1 = _feat(doc, "P1", Part.Vertex(V(0, 0, 0)))
    p2 = _feat(doc, "P2", Part.Vertex(V(10, 0, 0)))
    obj, panel = _panel(doc, "AdvancedSurface_WfPoint")
    panel.editors["Line1"].activated.emit() if "Line1" in panel.editors else None
    editor = panel.editors["Line1"]
    assert ("AdvancedSurface_WfLine", "Créer la droite") in editor.create_entries
    editor.create_requested.emit("AdvancedSurface_WfLine")
    child, parent_form = shown[0]
    assert parent_form is panel.form and panel._active is None
    child.editors["Point1"].write((0.0, 0.0, 0.0))
    child.editors["Point2"].write((10.0, 0.0, 0.0))
    assert child.accept() is True
    assert editor.read()[0] is child.obj


def test_boundary_panel_follows_the_catia_dialog(doc, gui):
    o, p = _panel(doc, "AdvancedSurface_WfBoundary")
    assert p.form.windowTitle() == "Définition de la courbe frontière"
    assert {n for n, (_l, ed) in p._rows.items() if not ed.isHidden()} == {"Propagation", "Line1", "Limit1", "Limit2"}
    assert p.editors["Limit1"].isEnabled()
    p.editors["Propagation"].write("Pas de propagation")
    p.editors["Propagation"].changed.emit()
    assert not p.editors["Limit1"].isEnabled() and not p.editors["Limit2"].isEnabled()


def test_fillet_support_arrows_point_to_the_ball_side_and_flip_on_click(doc, gui):
    import FlipArrows
    floor = _feat(doc, "Floor", Part.Face(Part.makePolygon([V(0, 0, 0), V(20, 0, 0), V(20, 20, 0), V(0, 20, 0), V(0, 0, 0)])))
    wall = _feat(doc, "Wall", Part.Face(Part.makePolygon([V(0, 0, 0), V(0, 20, 0), V(0, 20, 20), V(0, 0, 20), V(0, 0, 0)])))
    obj, panel = _panel(doc, "AdvancedSurface_ShapeFillet")
    assert panel._arrows is not None and panel._arrows.fields == (("Face1", "Flip1"), ("Face2", "Flip2"))
    obj.Face1, obj.Face2 = (floor, ["Face1"]), (wall, ["Face1"])
    point, direction, length = FlipArrows.arrow_data(obj, "Face1", "Flip1")
    assert abs(abs(direction.z) - 1.0) < 1e-9 and length > 0
    obj.Flip1 = True
    flipped = FlipArrows.arrow_data(obj, "Face1", "Flip1")[1]
    assert abs(flipped.z + direction.z) < 1e-9                                           # flipped to the other side
    obj.Flip1 = False
    panel.editors["Face1"].write((floor, "Face1"))
    panel.editors["Face2"].write((wall, "Face1"))
    panel.editors["Flip2"].write(False)
    panel.toggle_flip("Flip2")
    assert panel.editors["Flip2"].read() is True and obj.Flip2 is True
    assert FlipArrows.arrow_data(obj, "Face1", "Flip1") is not None
    assert FlipArrows.arrow_data(doc.addObject("Part::FeaturePython", "Empty"), "Face1", "Flip1") is None


def test_primitive_panels_follow_the_catia_dialogs(doc, gui):
    shown = lambda panel: {n for n, (_l, ed) in panel._rows.items() if not ed.isHidden()}       # noqa: E731
    o, p = _panel(doc, "AdvancedSurface_Extrude")
    assert p.form.windowTitle() == "Définition de l'extrusion"
    assert shown(p) == {"Profile", "DirectionRef", "Limit1Type", "Limit1", "Limit2Type", "Limit2", "Symmetric"}
    assert p.editors["Limit2"].isEnabled()
    p.editors["Symmetric"].write(True)
    p.editors["Symmetric"].changed.emit()
    assert not p.editors["Limit2"].isEnabled()
    o2, p2 = _panel(doc, "AdvancedSurface_Revolve")
    assert shown(p2) == {"Profile", "Axis", "Angle1", "Angle2"}
    o3, p3 = _panel(doc, "AdvancedSurface_Sphere")
    assert p3.form.windowTitle() == "Définition de la sphère"
    assert p3.editors["ParallelStart"].isEnabled()
    p3.editors["LimitMode"].write("Sphère complète")
    p3.editors["LimitMode"].changed.emit()
    assert not p3.editors["ParallelStart"].isEnabled()
    o4, p4 = _panel(doc, "AdvancedSurface_Cylinder")
    assert shown(p4) == {"Centre", "DirectionRef", "Radius", "Limit1", "Limit2", "Symmetric"}


def test_direction_fields_offer_axes_components_and_the_compass_in_their_menu(doc, gui, monkeypatch):
    import types as _t
    o, p = _panel(doc, "AdvancedSurface_Extrude")
    editor = p.editors["DirectionRef"]
    commands = [c for c, _l in editor.create_entries]
    assert "@axis:X" in commands and "@axis:Z" in commands and "@compass" in commands and "@coords" in commands
    assert ("AdvancedSurface_WfLine", "Créer la droite") in editor.create_entries
    editor.create_requested.emit("@axis:Y")
    ref = editor.read()
    assert ref[0].Name == "AS_AxeY" and abs(ref[0].Shape.Edges[0].tangentAt(0).y - 1.0) < 1e-9
    editor.create_requested.emit("@axis:Y")                                              # the same axis object is reused
    assert editor.read()[0] is ref[0] and len([x for x in doc.Objects if x.Name == "AS_AxeY"]) == 1
    # the compass direction : the viewing direction of the active view
    view = _t.SimpleNamespace(getViewDirection=lambda: App.Vector(0, 0, -1))
    monkeypatch.setattr(gui, "ActiveDocument", _t.SimpleNamespace(ActiveView=view), raising=False)
    editor.create_requested.emit("@compass")
    assert abs(editor.read()[0].Shape.Edges[0].tangentAt(0).z + 1.0) < 1e-9
    # a vector field takes the component directly
    o2, p2 = _panel(doc, "AdvancedSurface_WfProjection")
    p2.editors["SubType"].write("Selon une direction")
    p2.editors["SubType"].changed.emit()
    vec = p2.editors["Direction"]
    vec.create_requested.emit("@axis:X")
    assert vec.read() == (1.0, 0.0, 0.0)


def test_blend_panel_follows_the_catia_dialog(doc, gui):
    o, p = _panel(doc, "AdvancedSurface_BlendSurface")
    assert p.form.windowTitle() == "Définition de la surface de raccord"
    assert {n for n, (_l, ed) in p._rows.items() if not ed.isHidden()} == {
        "Curve1", "Support1", "Curve2", "Support2", "Continuity1", "TrimSupport1", "Continuity2", "TrimSupport2", "Tension1",
        "Tension2", "AngularCorrection", "AngularCorrectionValue", "GuideDeviation", "GuideDeviationValue"}
    assert not p.editors["GuideDeviationValue"].isEnabled()
    assert p._arrows is not None and p._arrows.fields == (("Curve1", "Reverse1"), ("Curve2", "Reverse2"))
    p.run_action("reverse1")
    assert o.Reverse1 is True


def test_clicking_a_flip_arrow_object_inverts_the_side(doc, gui):
    import FlipArrows
    floor = _feat(doc, "Floor", Part.Face(Part.makePolygon([V(0, 0, 0), V(20, 0, 0), V(20, 20, 0), V(0, 20, 0), V(0, 0, 0)])))
    wall = _feat(doc, "Wall", Part.Face(Part.makePolygon([V(0, 0, 0), V(0, 20, 0), V(0, 20, 20), V(0, 0, 20), V(0, 0, 0)])))
    obj, panel = _panel(doc, "AdvancedSurface_ShapeFillet")
    panel.editors["Face1"].write((floor, "Face1"))
    panel.editors["Face2"].write((wall, "Face1"))
    panel._on_changed()
    names = list(panel._arrows.names)
    assert names == [FlipArrows.PREFIX + "0", FlipArrows.PREFIX + "1"] and all(doc.getObject(n) is not None for n in names)
    assert panel._arrows.active and obj.Flip1 is False
    panel.on_pick(doc.Name, names[0], "Face1", (0, 0, 0))                                 # a click on the first arrow
    GP.QtCore.QCoreApplication.processEvents()                                            # the flip runs after the click event
    assert obj.Flip1 is True and obj.Flip2 is False
    assert [doc.getObject(n) is not None for n in panel._arrows.names] == [True, True]    # arrows redrawn after the flip
    panel._unregister_observer()
    assert doc.getObject(names[0]) is None and doc.getObject(names[1]) is None            # removed when the panel closes


def test_match_edge_and_poles_panels(doc, gui):
    shown = lambda panel: {n for n, (_l, ed) in panel._rows.items() if not ed.isHidden()}       # noqa: E731
    o, p = _panel(doc, "AdvancedSurface_MatchEdge")
    assert p.form.windowTitle() == "Raccord d'arête"
    assert shown(p) == {"EditEdge", "TargetType", "Target", "Level", "Exact", "EndToEnd", "FlowStart", "FlowEnd", "OppositeLock"}
    o2, p2 = _panel(doc, "AdvancedSurface_Poles")
    assert p2.form.windowTitle() == "Pôles et nœuds" and shown(p2) == {"Line1", "ShowPoles", "ShowNet", "ShowKnots"}


def test_curve_mesh_panel(doc, gui):
    o, p = _panel(doc, "AdvancedSurface_CurveMesh")
    assert p.form.windowTitle() == "Surface par maillage de courbes"
    assert {n for n, (_l, ed) in p._rows.items() if not ed.isHidden()} == {
        "Primary", "Cross", "ApplyAll", "FirstPrimary", "LastPrimary", "FirstCross", "LastCross", "IntersectionTolerance"}


def test_sections_surface_panel(doc, gui):
    o, p = _panel(doc, "AdvancedSurface_SectionsSurface")
    assert p.form.windowTitle() == "Surface par courbes"
    assert {n for n, (_l, ed) in p._rows.items() if not ed.isHidden()} == {
        "Sections", "ApplyAll", "FirstContinuity", "FirstFace", "LastContinuity", "LastFace", "PreserveShape", "Alignment", "Direction",
        "Point1", "SpineCurve", "AlignPoints", "PatchType", "ClosedV", "NormalToEnds", "Construction", "BodyType", "Rebuild", "RebuildPoints", "Degree", "TolG0", "TolG1",
        "TolG2"}
    assert not p.editors["FirstFace"].isEnabled()
    p.editors["FirstContinuity"].write("G1 (Tangence)")
    p.editors["FirstContinuity"].changed.emit()
    assert p.editors["FirstFace"].isEnabled()


def test_highlight_lines_panel(doc, gui):
    o, p = _panel(doc, "AdvancedSurface_HighlightLines")
    assert p.form.windowTitle() == "Lignes de brillance"
    assert {n for n, (_l, ed) in p._rows.items() if not ed.isHidden()} == {"Elements", "Direction", "Count", "Spacing", "Offset", "Direction2", "Grid"}


def test_basic_surface_panels(doc, gui):
    shown = lambda panel: {n for n, (_l, ed) in panel._rows.items() if not ed.isHidden()}       # noqa: E731
    assert shown(_panel(doc, "AdvancedSurface_Ruled")[1]) == {"Curve1", "Curve2", "Alignment"}
    assert shown(_panel(doc, "AdvancedSurface_BoundedPlane")[1]) == {"Boundary"}
    assert shown(_panel(doc, "AdvancedSurface_Tube")[1]) == {"Path", "OuterDiameter", "InnerDiameter", "Output"}


def test_thicken_and_patch_panels(doc, gui):
    shown = lambda panel: {n for n, (_l, ed) in panel._rows.items() if not ed.isHidden()}       # noqa: E731
    assert shown(_panel(doc, "AdvancedSurface_Thicken")[1]) == {"Elements", "Offset1", "Offset2", "Reverse"}
    assert shown(_panel(doc, "AdvancedSurface_PatchOpenings")[1]) == {"Elements", "Edges", "Tolerance", "Assemble", "MakeSolid"}


def test_color_map_panels_enable_their_fields_by_mode(doc, gui):
    shown = lambda panel: {n for n, (_l, ed) in panel._rows.items() if not ed.isHidden()}       # noqa: E731
    o, p = _panel(doc, "AdvancedSurface_CurvatureAnalysis")
    assert p.form.windowTitle() == "Analyse de courbure surfacique"
    assert shown(p) == {"Elements", "Mode", "AutoRange", "BlueValue", "RedValue", "Precision"}
    assert not p.editors["BlueValue"].isEnabled() and not p.editors["RedValue"].isEnabled()
    p.editors["AutoRange"].write(False)
    p.editors["AutoRange"].changed.emit()
    assert p.editors["BlueValue"].isEnabled()
    o, z = _panel(doc, "AdvancedSurface_Zebra")
    assert z.form.windowTitle() == "Zébra et environnement"
    assert shown(z) == {"Elements", "Mode", "Angle", "StripeWidth", "DarkShare", "ImageFile", "Precision"}
    assert z.editors["Angle"].isEnabled() and not z.editors["ImageFile"].isEnabled()
    z.editors["Mode"].write("Environnement")
    z.editors["Mode"].changed.emit()
    assert z.editors["ImageFile"].isEnabled() and not z.editors["Angle"].isEnabled()
