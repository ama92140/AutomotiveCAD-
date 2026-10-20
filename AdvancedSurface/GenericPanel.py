# SPDX-License-Identifier: LGPL-2.1-or-later
# -*- coding: utf-8 -*-

"""
AdvancedSurface — Panneau de tâche générique (interface déclarative, §11.2)

Un seul panneau pour toutes les features du catalogue : les éditeurs sont déduits des propriétés de l'objet
(``PropertySchema.describe``). Chaque modification est appliquée à l'objet et recalculée (aperçu en direct) ;
les diagnostics typés du dernier calcul (erreurs, avertissements, informations) s'affichent dans le panneau.
OK n'est accepté que si le calcul réussit ; Annuler abandonne la transaction et supprime l'objet créé.
"""

import FreeCAD as App

try:                                              # FreeCAD 1.x fournit « PySide » ; Qt6 / Qt5 en repli
    from PySide import QtWidgets, QtCore
except ImportError:                               # pragma: no cover - dépend de l'environnement
    try:
        from PySide6 import QtWidgets, QtCore
    except ImportError:
        from PySide2 import QtWidgets, QtCore

from advanced_surface_core.persist import load_diagnostics
from advanced_surface_core.transactions import abort_panel_transaction, commit_panel_transaction
import PropertySchema as PS

_COLORS = {"error": "#b00020", "warning": "#856404", "info": "#2e6b2e"}


def apply_view_style(obj):
    """Rend le résultat visible et lisible dans la vue 3D : objet affiché, points gros et colorés (un sommet à l'origine,
    à 2 px, se confond avec les axes), traits épaissis. Sans effet hors interface graphique."""
    view = getattr(obj, "ViewObject", None)
    if view is None:
        return
    try:
        view.Visibility = True
        shape = obj.Shape
        if shape.isNull():
            return
        if shape.Vertexes and not shape.Edges:
            view.PointSize = 8.0
            view.PointColor = (1.0, 0.45, 0.0)
        elif shape.Edges and not shape.Faces:
            view.LineWidth = max(float(getattr(view, "LineWidth", 2.0)), 2.0)
    except Exception:
        pass


def _gui():
    import FreeCADGui
    return FreeCADGui


# ---------------------------------------------------------------------------
# éditeurs
# ---------------------------------------------------------------------------

class _Editor(QtWidgets.QWidget):
    """Éditeur d'un champ : ``read()`` lève ValueError si le contenu est invalide."""

    changed = QtCore.Signal()

    def read(self):
        raise NotImplementedError

    def write(self, value):
        raise NotImplementedError


class _FloatEditor(_Editor):
    def __init__(self):
        super().__init__()
        lay = QtWidgets.QHBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        self.box = QtWidgets.QDoubleSpinBox()
        self.box.setRange(-1e9, 1e9)
        self.box.setDecimals(4)
        self.box.setKeyboardTracking(False)
        lay.addWidget(self.box)
        self.box.valueChanged.connect(lambda _v: self.changed.emit())

    def read(self):
        return float(self.box.value())

    def write(self, value):
        self.box.blockSignals(True)
        self.box.setValue(float(value))
        self.box.blockSignals(False)


class _IntEditor(_Editor):
    def __init__(self):
        super().__init__()
        lay = QtWidgets.QHBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        self.box = QtWidgets.QSpinBox()
        self.box.setRange(-10 ** 9, 10 ** 9)
        self.box.setKeyboardTracking(False)
        lay.addWidget(self.box)
        self.box.valueChanged.connect(lambda _v: self.changed.emit())

    def read(self):
        return int(self.box.value())

    def write(self, value):
        self.box.blockSignals(True)
        self.box.setValue(int(value))
        self.box.blockSignals(False)


class _BoolEditor(_Editor):
    def __init__(self):
        super().__init__()
        lay = QtWidgets.QHBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        self.box = QtWidgets.QCheckBox()
        lay.addWidget(self.box)
        self.box.toggled.connect(lambda _v: self.changed.emit())

    def read(self):
        return bool(self.box.isChecked())

    def write(self, value):
        self.box.blockSignals(True)
        self.box.setChecked(bool(value))
        self.box.blockSignals(False)


class _EnumEditor(_Editor):
    def __init__(self, choices):
        super().__init__()
        lay = QtWidgets.QHBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        self.box = QtWidgets.QComboBox()
        self.box.addItems([str(c) for c in choices])
        lay.addWidget(self.box)
        self.box.currentIndexChanged.connect(lambda _i: self.changed.emit())

    def read(self):
        return str(self.box.currentText())

    def write(self, value):
        self.box.blockSignals(True)
        index = self.box.findText(str(value))
        if index >= 0:
            self.box.setCurrentIndex(index)
        self.box.blockSignals(False)


class _VectorEditor(_Editor):
    def __init__(self):
        super().__init__()
        lay = QtWidgets.QHBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        self.boxes = []
        for axis in "XYZ":
            box = QtWidgets.QDoubleSpinBox()
            box.setRange(-1e9, 1e9)
            box.setDecimals(4)
            box.setKeyboardTracking(False)
            box.setPrefix(axis + " ")
            box.valueChanged.connect(lambda _v: self.changed.emit())
            lay.addWidget(box)
            self.boxes.append(box)

    def read(self):
        return tuple(float(b.value()) for b in self.boxes)

    def write(self, value):
        for b, v in zip(self.boxes, value):
            b.blockSignals(True)
            b.setValue(float(v))
            b.blockSignals(False)


class _TextListEditor(_Editor):
    """Liste de vecteurs (une ligne « x y z » par point) ou de nombres."""

    def __init__(self, parser, formatter, placeholder):
        super().__init__()
        self._parse, self._format = parser, formatter
        lay = QtWidgets.QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        self.edit = QtWidgets.QPlainTextEdit()
        self.edit.setPlaceholderText(placeholder)
        self.edit.setFixedHeight(70)
        lay.addWidget(self.edit)
        self.edit.textChanged.connect(self.changed.emit)

    def read(self):
        return self._parse(self.edit.toPlainText())

    def write(self, value):
        self.edit.blockSignals(True)
        self.edit.setPlainText("\n".join(self._format(v) for v in value))
        self.edit.blockSignals(False)


class _LinkEditor(_Editor):
    """Lien simple (objet, sous-élément) ou liste : boutons Sélect. / Ajouter, Effacer."""

    def __init__(self, many):
        super().__init__()
        self.many = many
        self.items = []
        lay = QtWidgets.QHBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        self.edit = QtWidgets.QLineEdit()
        self.edit.setReadOnly(True)
        self.edit.setPlaceholderText("Aucune sélection")
        self.pick_btn = QtWidgets.QPushButton("Ajouter" if many else "Sélect.")
        self.clear_btn = QtWidgets.QPushButton("Effacer")
        lay.addWidget(self.edit, 1)
        lay.addWidget(self.pick_btn)
        lay.addWidget(self.clear_btn)
        self.pick_btn.clicked.connect(self._pick)
        self.clear_btn.clicked.connect(self._clear)

    def _selection(self):
        out = []
        for s in _gui().Selection.getSelectionEx():
            subs = list(getattr(s, "SubElementNames", []) or [])
            out.append((s.Object, subs))
        return out

    def _pick(self):
        picked = PS.autofill([PS.FieldSpec("x", "linklist", "")], self._selection())
        entries = picked.get("x", [])
        if not entries:
            App.Console.PrintWarning("[AdvancedSurface] Aucune sélection.\n")
            return
        self.write(self.items + entries if self.many else entries[0])
        self.changed.emit()

    def _clear(self):
        self.write([])
        self.changed.emit()

    def read(self):
        if self.many:
            return list(self.items)
        return self.items[0] if self.items else None

    def write(self, value):
        if self.many:
            self.items = list(value or [])
        else:
            self.items = [value] if value else []
        self.edit.setText(", ".join(
            "%s%s" % (o.Label, "›" + s if s else "") for o, s in self.items))


def make_editor(spec):
    """Éditeur adapté au type du champ."""
    kind = spec.kind
    if kind == "float":
        return _FloatEditor()
    if kind == "int":
        return _IntEditor()
    if kind == "bool":
        return _BoolEditor()
    if kind == "enum":
        return _EnumEditor(spec.choices)
    if kind == "vector":
        return _VectorEditor()
    if kind == "vectorlist":
        return _TextListEditor(PS.parse_vectors, lambda v: "%.6g %.6g %.6g" % tuple(v), "x y z (un point par ligne)")
    if kind == "floatlist":
        return _TextListEditor(PS.parse_floats, lambda v: "%.10g" % v, "un nombre par ligne")
    if kind in ("link", "linklist"):
        editor = _LinkEditor(kind == "linklist")
        if spec.name in PS.DEFAULT_PLACEHOLDERS:
            editor.edit.setPlaceholderText(PS.DEFAULT_PLACEHOLDERS[spec.name])
        return editor
    if kind == "objlist":
        return _ObjectListEditor()
    raise ValueError("type de champ non géré : %s" % kind)


class _ObjectListEditor(_LinkEditor):
    """Liste d'objets entiers (sélection sans sous-éléments)."""

    def __init__(self):
        super().__init__(many=True)

    def _pick(self):
        picked = PS.autofill([PS.FieldSpec("x", "objlist", "")], self._selection())
        objs = picked.get("x", [])
        if not objs:
            App.Console.PrintWarning("[AdvancedSurface] Aucune sélection.\n")
            return
        self.write(self.items + [(o, "") for o in objs if all(o is not p for p, _ in self.items)])
        self.changed.emit()

    def read(self):
        return [o for o, _s in self.items]

    def write(self, value):
        self.items = [(o if not isinstance(o, tuple) else o[0], "") for o in (value or [])]
        self.edit.setText(", ".join(o.Label for o, _s in self.items))


# ---------------------------------------------------------------------------
# panneau
# ---------------------------------------------------------------------------

class FeaturePanel:
    """Panneau de tâche d'une feature du catalogue."""

    def __init__(self, obj, entry, transaction=None, selection=None):
        self.obj, self.entry, self._transaction = obj, entry, transaction
        self.fields = PS.row_order(entry.kind, PS.describe(obj))
        self.editors = {}
        self._rows = {}
        self.form = QtWidgets.QWidget()
        self.form.setWindowTitle(PS.dialog_title(entry.kind, entry.label))
        root = QtWidgets.QVBoxLayout(self.form)
        hint = QtWidgets.QLabel(entry.tooltip)
        hint.setWordWrap(True)
        hint.setStyleSheet("color:#555;")
        root.addWidget(hint)
        self._grid = QtWidgets.QFormLayout()
        root.addLayout(self._grid)
        self._ref_header = None
        for spec in self.fields:
            if spec.name in PS.REFERENCE_FIELDS and self._ref_header is None:
                self._ref_header = QtWidgets.QLabel("<b>Référence</b>")
                self._grid.addRow(self._ref_header)                     # intitulé de section, comme CATIA
            editor = make_editor(spec)
            editor.setToolTip(spec.tooltip)
            label = QtWidgets.QLabel(PS.subtype_label(entry.kind, spec.label) if spec.name == "SubType" else spec.label)
            label.setWordWrap(True)
            label.setToolTip(spec.tooltip)
            self._grid.addRow(label, editor)
            self.editors[spec.name] = editor
            self._rows[spec.name] = (label, editor)
            editor.write(PS.get_value(obj, spec))
        self.live = QtWidgets.QCheckBox("Aperçu en direct")
        self.live.setChecked(True)
        root.addWidget(self.live)
        self.status = QtWidgets.QLabel("")
        self.status.setWordWrap(True)
        self.status.setTextFormat(QtCore.Qt.RichText)
        root.addWidget(self.status)
        if selection:
            self.fill_from_selection(selection)
        self._refresh_visibility()
        for editor in self.editors.values():
            editor.changed.connect(self._on_changed)

    # -- état --------------------------------------------------------------------------------------------------
    def fill_from_selection(self, selection):
        visible = PS.visible_fields(self.entry.kind, self.obj, self.fields)          # jamais dans un champ masqué
        for name, value in PS.autofill(visible, selection).items():
            self.editors[name].write(value)

    def _refresh_visibility(self):
        visible = {f.name for f in PS.visible_fields(self.entry.kind, self.obj, self.fields)}
        for name, (label, editor) in self._rows.items():
            label.setVisible(name in visible)
            editor.setVisible(name in visible)
        if self._ref_header is not None:
            self._ref_header.setVisible(any(n in visible for n in PS.REFERENCE_FIELDS))

    def _on_changed(self):
        self._write_all()
        self._refresh_visibility()
        if self.live.isChecked():
            self.recompute()

    def _write_all(self):
        """Copie les éditeurs vers l'objet ; renvoie le message d'erreur de saisie éventuel."""
        for spec in self.fields:
            try:
                PS.set_value(self.obj, spec, self.editors[spec.name].read())
            except ValueError as exc:
                return "%s : %s" % (spec.name, exc)
            except Exception as exc:                                  # valeur refusée par la propriété
                return "%s : %s" % (spec.name, exc)
        return None

    # -- calcul ------------------------------------------------------------------------------------------------
    def recompute(self):
        doc = self.obj.Document
        doc.recompute()
        apply_view_style(self.obj)
        self.show_status()
        return bool(getattr(self.obj, "OperationSuccess", False))

    def show_status(self, extra=None):
        lines = []
        if extra:
            lines.append('<span style="color:%s">⚠ %s</span>' % (_COLORS["error"], extra))
        try:
            items = load_diagnostics(self.obj).items
        except Exception:
            items = []
        for d in items:
            colour = _COLORS.get(d.severity.value, "#333")
            lines.append('<span style="color:%s">%s</span>' % (colour, d.message_fr or d.code))
        if not items and not extra:
            lines.append('<span style="color:%s">✔ Calcul réussi</span>' % _COLORS["info"] if getattr(self.obj, "OperationSuccess", False)
                         else "Statut : —")
        self.status.setText("<br>".join(lines))

    # -- boutons -----------------------------------------------------------------------------------------------
    def getStandardButtons(self):
        return QtWidgets.QDialogButtonBox.Ok | QtWidgets.QDialogButtonBox.Cancel

    def accept(self):
        message = self._write_all()
        if message:
            self.show_status(message)
            return False
        if not self.recompute():
            return False                                              # reste ouvert : les diagnostics expliquent
        commit_panel_transaction(self._transaction)
        _gui().Control.closeDialog()
        try:
            _gui().SendMsgToActiveView("ViewFit")
        except Exception:
            pass
        return True

    def reject(self):
        abort_panel_transaction(self._transaction)
        doc = self.obj.Document if hasattr(self.obj, "Document") else None
        try:
            if doc is not None and doc.getObject(self.obj.Name) is not None:
                doc.removeObject(self.obj.Name)
                doc.recompute()
        except Exception:
            pass
        _gui().Control.closeDialog()
        return True
