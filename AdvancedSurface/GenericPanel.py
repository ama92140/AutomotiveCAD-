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
import FlipArrows
from advanced_surface_services.common import style_result_view

_COLORS = {"error": "#b00020", "warning": "#856404", "info": "#2e6b2e"}


def apply_view_style(obj):
    """À l'ouverture et à chaque aperçu : l'objet est affiché et son style de résultat appliqué (voir
    ``style_result_view``). Sans effet hors interface graphique."""
    view = getattr(obj, "ViewObject", None)
    if view is None:
        return
    try:
        view.Visibility = True
    except Exception:
        pass
    style_result_view(obj)


def _gui():
    import FreeCADGui
    return FreeCADGui


def datum_direction(doc, label, vector, axis_key=None, length=100.0):
    """Droite repère (objet Part masqué) portant la direction ``vector`` depuis l'origine. Les axes X, Y, Z sont créés une fois
    par document et réutilisés ; les autres directions donnent chacune un objet."""
    import Part
    v = App.Vector(*[float(c) for c in vector])
    v.normalize()
    shape = Part.makeLine(App.Vector(0, 0, 0), v * length)
    name = "AS_Axe" + axis_key if axis_key else "AS_Direction"
    obj = doc.getObject(name) if axis_key else None
    if obj is None:
        obj = doc.addObject("Part::Feature", name)
        obj.Label = label
        try:
            obj.ViewObject.Visibility = False
        except Exception:
            pass
    obj.Shape = shape
    return obj


# ---------------------------------------------------------------------------
# éditeurs
# ---------------------------------------------------------------------------

class _Editor(QtWidgets.QWidget):
    """Éditeur d'un champ : ``read()`` lève ValueError si le contenu est invalide."""

    changed = QtCore.Signal()
    activated = QtCore.Signal()               # l'utilisateur veut renseigner ce champ en cliquant dans la vue 3D
    arm = QtCore.Signal()                     # idem, mais sans désarmer un champ déjà armé (boutons de mode des tableaux)
    create_requested = QtCore.Signal(str)     # entrée « Créer … » du menu contextuel : nom de la commande à ouvrir

    def set_active(self, active):
        """Surlignage du champ en attente d'une sélection dans la vue (bleu, comme CATIA)."""
        self.setStyleSheet("QLineEdit, QDoubleSpinBox {background:#cfe5ff; border:1px solid #2f6fd0;}" if active else "")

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


class _FileEditor(_Editor):
    """Nom d'un fichier, avec un bouton pour le choisir."""

    def __init__(self):
        super().__init__()
        lay = QtWidgets.QHBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        self.edit = QtWidgets.QLineEdit()
        self.button = QtWidgets.QPushButton("Parcourir…")
        lay.addWidget(self.edit)
        lay.addWidget(self.button)
        self.edit.editingFinished.connect(lambda: self.changed.emit())
        self.button.clicked.connect(self._browse)

    def _browse(self):
        path, _filter = QtWidgets.QFileDialog.getOpenFileName(self, "Choisir un fichier", self.edit.text(),
                                                              "Images (*.png *.jpg *.jpeg *.bmp);;Tous les fichiers (*)")
        if path:
            self.edit.setText(path)
            self.changed.emit()

    def read(self):
        return str(self.edit.text()).strip()

    def write(self, value):
        self.edit.blockSignals(True)
        self.edit.setText(str(value or ""))
        self.edit.blockSignals(False)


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

    def set_choices(self, choices):
        self.box.blockSignals(True)
        self.box.clear()
        self.box.addItems([str(c) for c in choices])
        self.box.blockSignals(False)

    def write(self, value):
        self.box.blockSignals(True)
        index = self.box.findText(str(value))
        if index >= 0:
            self.box.setCurrentIndex(index)
        self.box.blockSignals(False)


class _RadioEnumEditor(_Editor):
    """Liste de choix en boutons radio, sur ``columns`` colonnes (0 colonne = une seule ligne)."""

    def __init__(self, choices, columns=0):
        super().__init__()
        self.group = QtWidgets.QButtonGroup(self)
        self.buttons = {}
        grid = QtWidgets.QGridLayout(self)
        grid.setContentsMargins(0, 0, 0, 0)
        columns = columns or len(choices)
        for i, choice in enumerate(choices):
            button = QtWidgets.QRadioButton(str(choice))
            self.group.addButton(button)
            self.buttons[str(choice)] = button
            grid.addWidget(button, i // columns, i % columns)
            button.toggled.connect(lambda checked: self.changed.emit() if checked else None)
        next(iter(self.buttons.values())).setChecked(True)

    def read(self):
        for text, button in self.buttons.items():
            if button.isChecked():
                return text
        return next(iter(self.buttons))

    def write(self, value):
        button = self.buttons.get(str(value))
        if button is not None:
            self.group.blockSignals(True)
            for b in self.buttons.values():
                b.blockSignals(True)
            button.setChecked(True)
            for b in self.buttons.values():
                b.blockSignals(False)
            self.group.blockSignals(False)


class _ListTableEditor(_Editor):
    """Liste d'objets présentée en tableau (« N° », titre) avec des boutons de mode : un clic dans la vue ajoute après / avant la
    ligne choisie, la remplace, ou « Supprimer » la retire (comme les listes de CATIA)."""

    arms = True                                  # le champ attend des clics dans la vue 3D

    def __init__(self, title, buttons):
        super().__init__()
        self.items = []
        self.mode = "after"
        lay = QtWidgets.QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        self.table = QtWidgets.QTableWidget(0, 2)
        self.table.setHorizontalHeaderLabels(["N°", title])
        self.table.verticalHeader().setVisible(False)
        self.table.setSelectionBehavior(QtWidgets.QAbstractItemView.SelectRows)
        self.table.setSelectionMode(QtWidgets.QAbstractItemView.SingleSelection)
        self.table.setEditTriggers(QtWidgets.QAbstractItemView.NoEditTriggers)
        self.table.horizontalHeader().setStretchLastSection(True)
        self.table.setMinimumHeight(110)
        lay.addWidget(self.table)
        row = QtWidgets.QHBoxLayout()
        self.buttons = {}
        group = QtWidgets.QButtonGroup(self)
        for label, action in buttons:
            button = QtWidgets.QPushButton(label)
            if action != "delete":
                button.setCheckable(True)
                group.addButton(button)
                if action == "after":
                    button.setChecked(True)
            button.clicked.connect(lambda _c=False, a=action: self._on_button(a))
            self.buttons[action] = button
            row.addWidget(button)
        lay.addLayout(row)

    def set_active(self, active):
        self.table.setStyleSheet("QTableWidget {border:1px solid #2f6fd0; background:#cfe5ff;}" if active else "")

    def _on_button(self, action):
        if action == "delete":
            row = self.table.currentRow()
            if row < 0 and self.items:
                row = len(self.items) - 1
            if 0 <= row < len(self.items):
                self.items.pop(row)
                self._refresh()
                self.changed.emit()
            return
        self.mode = action
        self.arm.emit()

    def _refresh(self, select=None):
        self.table.setRowCount(len(self.items))
        for i, o in enumerate(self.items):
            self.table.setItem(i, 0, QtWidgets.QTableWidgetItem(str(i + 1)))
            self.table.setItem(i, 1, QtWidgets.QTableWidgetItem(getattr(o, "Label", str(o))))
        if select is not None and 0 <= select < len(self.items):
            self.table.selectRow(select)

    def pick(self, target):
        """Clic dans la vue sur ``target`` : ajouté, inséré ou remplaçant la ligne choisie selon le mode."""
        row = self.table.currentRow()
        if self.mode == "replace" and 0 <= row < len(self.items):
            self.items[row] = target
            at = row
        elif self.mode == "before" and 0 <= row < len(self.items):
            self.items.insert(row, target)
            at = row
        elif 0 <= row < len(self.items):
            self.items.insert(row + 1, target)
            at = row + 1
        else:
            self.items.append(target)
            at = len(self.items) - 1
        self._refresh(select=at)

    def read(self):
        return list(self.items)

    def write(self, value):
        self.items = [o if not isinstance(o, tuple) else o[0] for o in (value or [])]
        self._refresh()


class _SplineTableEditor(_Editor):
    """Tableau de points d'une spline : le point, sa direction de tangente, sa tension, sa direction et son rayon de courbure."""

    arms = True
    COLUMNS = ["Points", "Dir. Tangentes", "Tensions", "Dir. courbure", "Rayon courbure"]

    def __init__(self):
        super().__init__()
        self.rows = []
        self._loading = False
        lay = QtWidgets.QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        self.table = QtWidgets.QTableWidget(0, len(self.COLUMNS))
        self.table.setHorizontalHeaderLabels(self.COLUMNS)
        self.table.verticalHeader().setVisible(False)
        self.table.setSelectionBehavior(QtWidgets.QAbstractItemView.SelectRows)
        self.table.setSelectionMode(QtWidgets.QAbstractItemView.SingleSelection)
        self.table.horizontalHeader().setStretchLastSection(True)
        self.table.setMinimumHeight(130)
        lay.addWidget(self.table)
        modes = QtWidgets.QHBoxLayout()
        self.radios = {}
        for key, label in (("after", "Ajouter après"), ("before", "Ajouter avant"), ("replace", "Remplacer")):
            radio = QtWidgets.QRadioButton(label)
            radio.setChecked(key == "after")
            radio.toggled.connect(lambda checked: self.arm.emit() if checked else None)
            self.radios[key] = radio
            modes.addWidget(radio)
        lay.addLayout(modes)
        buttons = QtWidgets.QHBoxLayout()
        self.buttons = {}
        for key, label in (("delete_point", "Supprimer Point"), ("delete_tangent", "Supprimer Tgt"),
                           ("reverse_tangent", "Inverser Tgt"), ("delete_curvature", "Supprimer Courb.")):
            button = QtWidgets.QPushButton(label)
            button.clicked.connect(lambda _c=False, k=key: self._on_button(k))
            self.buttons[key] = button
            buttons.addWidget(button)
        lay.addLayout(buttons)
        self.table.itemChanged.connect(lambda _item: None if self._loading else self.changed.emit())

    def set_active(self, active):
        self.table.setStyleSheet("QTableWidget {border:1px solid #2f6fd0; background:#cfe5ff;}" if active else "")

    # -- données -----------------------------------------------------------------------------------------------
    @staticmethod
    def _vec_text(v):
        return "" if v is None else "%.6g %.6g %.6g" % tuple(v)

    @staticmethod
    def _parse_vec(text):
        text = text.strip().replace(";", " ").replace(",", " ")
        if not text:
            return None
        parts = text.split()
        if len(parts) != 3:
            raise ValueError("trois nombres attendus (x y z)")
        return tuple(float(p) for p in parts)

    def _refresh(self, select=None):
        self._loading = True
        self.table.setRowCount(len(self.rows))
        for i, r in enumerate(self.rows):
            obj, sub = r["point"]
            first = QtWidgets.QTableWidgetItem("%s%s" % (getattr(obj, "Label", obj), "›" + sub if sub else ""))
            first.setFlags(first.flags() & ~QtCore.Qt.ItemIsEditable)
            self.table.setItem(i, 0, first)
            self.table.setItem(i, 1, QtWidgets.QTableWidgetItem(self._vec_text(r["tangent"])))
            self.table.setItem(i, 2, QtWidgets.QTableWidgetItem("%.6g" % r["tension"]))
            self.table.setItem(i, 3, QtWidgets.QTableWidgetItem(self._vec_text(r["cdir"])))
            self.table.setItem(i, 4, QtWidgets.QTableWidgetItem("%.6g" % r["radius"] if r["radius"] else ""))
        self._loading = False
        if select is not None and 0 <= select < len(self.rows):
            self.table.selectRow(select)

    def read(self):
        out = []
        for i, r in enumerate(self.rows):
            cell = lambda c: (self.table.item(i, c).text() if self.table.item(i, c) else "")        # noqa: E731
            try:
                tension = float(cell(2).replace(",", ".")) if cell(2).strip() else 1.0
                radius = float(cell(4).replace(",", ".")) if cell(4).strip() else 0.0
                out.append({"point": r["point"], "tangent": self._parse_vec(cell(1)), "tension": tension,
                            "cdir": self._parse_vec(cell(3)), "radius": radius})
            except ValueError as exc:
                raise ValueError("point %d : %s" % (i + 1, exc)) from None
        return out

    def write(self, value):
        self.rows = [dict(r) for r in (value or [])]
        self._refresh()

    # -- actions -----------------------------------------------------------------------------------------------
    def _mode(self):
        return next(k for k, radio in self.radios.items() if radio.isChecked())

    def pick(self, target, sub=""):
        """Clic dans la vue sur un point : ajouté après / avant la ligne choisie, ou la remplaçant."""
        try:
            self.rows = self.read()
        except ValueError:
            pass
        new = PS.new_spline_row((target, sub))
        row, mode = self.table.currentRow(), self._mode()
        if mode == "replace" and 0 <= row < len(self.rows):
            self.rows[row]["point"] = new["point"]
            at = row
        elif mode == "before" and 0 <= row < len(self.rows):
            self.rows.insert(row, new)
            at = row
        elif 0 <= row < len(self.rows):
            self.rows.insert(row + 1, new)
            at = row + 1
        else:
            self.rows.append(new)
            at = len(self.rows) - 1
        self._refresh(select=at)

    def _on_button(self, key):
        try:
            self.rows = self.read()
        except ValueError:
            return
        row = self.table.currentRow()
        if not 0 <= row < len(self.rows):
            row = len(self.rows) - 1
        if row < 0:
            return
        r = self.rows[row]
        if key == "delete_point":
            self.rows.pop(row)
        elif key == "delete_tangent":
            r["tangent"], r["tension"] = None, 1.0
        elif key == "reverse_tangent" and r["tangent"] is not None:
            r["tangent"] = tuple(-c for c in r["tangent"])
        elif key == "delete_curvature":
            r["cdir"], r["radius"] = None, 0.0
        self._refresh(select=min(row, len(self.rows) - 1))
        self.changed.emit()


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
        self.pick_btn = QtWidgets.QPushButton("⌖")
        self.pick_btn.setFixedWidth(28)
        self.pick_btn.setToolTip("Pointer dans la vue 3D (clic sur un sommet ou une surface)")
        self.pick_btn.clicked.connect(self.activated.emit)
        lay.addWidget(self.pick_btn)
        self.create_entries = ()

    def enable_menu(self, entries):
        """Clic droit sur un champ de direction : composantes X, Y, Z, boussole, coordonnées."""
        self.create_entries = entries
        for widget in [self] + self.boxes:
            widget.setContextMenuPolicy(QtCore.Qt.CustomContextMenu)
            widget.customContextMenuRequested.connect(lambda pos, w=widget: _popup_menu(w, entries, self.create_requested.emit, pos))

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


def _popup_menu(widget, entries, emit, pos):
    """Menu contextuel « Créer … » / composantes ; (None, None) = séparateur."""
    menu = QtWidgets.QMenu(widget)
    for command, label in entries:
        if command is None:
            menu.addSeparator()
            continue
        action = menu.addAction(label)
        action.triggered.connect(lambda _c=False, c=command: emit(c))
    menu.exec_(widget.mapToGlobal(pos))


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
        self.edit.installEventFilter(self)                       # un clic dans le champ l'arme pour la sélection dans la vue
        self.create_entries = ()                                 # (commande, libellé) du menu contextuel, posé par le panneau
        self.edit.setContextMenuPolicy(QtCore.Qt.CustomContextMenu)
        self.edit.customContextMenuRequested.connect(self._context_menu)

    def _context_menu(self, pos):
        if not self.create_entries:
            return
        _popup_menu(self.edit, self.create_entries, self.create_requested.emit, pos)

    def eventFilter(self, source, event):
        if source is self.edit and event.type() == QtCore.QEvent.MouseButtonPress:
            self.activated.emit()
        return super().eventFilter(source, event)

    def _selection(self):
        out = []
        for s in _gui().Selection.getSelectionEx():
            subs = list(getattr(s, "SubElementNames", []) or [])
            out.append((s.Object, subs))
        return out

    def _pick(self):
        picked = PS.autofill([PS.FieldSpec("x", "linklist", "")], self._selection())
        entries = picked.get("x", [])
        if not entries:                                          # rien de sélectionné : le champ attend un clic dans la vue
            self.activated.emit()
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


def make_editor(spec, radio_columns=0, table=None):
    """Éditeur adapté au type du champ (``radio_columns`` > 0 : choix en boutons radio ; ``table`` : liste d'objets en tableau)."""
    kind = spec.kind
    if kind == "splinetable":
        return _SplineTableEditor()
    if kind == "objlist" and table:
        return _ListTableEditor(*table)
    if kind == "enum" and radio_columns:
        return _RadioEnumEditor(spec.choices, radio_columns)
    if kind == "float":
        return _FloatEditor()
    if kind == "int":
        return _IntEditor()
    if kind == "bool":
        return _BoolEditor()
    if kind == "enum":
        return _EnumEditor(spec.choices)
    if kind == "file":
        return _FileEditor()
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
            self.activated.emit()
            return
        self.write(self.items + [(o, "") for o in objs if all(o is not p for p, _ in self.items)])
        self.changed.emit()

    def read(self):
        return [o for o, _s in self.items]

    def write(self, value):
        self.items = [(o if not isinstance(o, tuple) else o[0], "") for o in (value or [])]
        self.edit.setText(", ".join(o.Label for o, _s in self.items))


class _Observer:
    """Observateur de sélection FreeCAD : transmet les clics de la vue 3D au panneau (voir ``FeaturePanel.on_pick``)."""

    def __init__(self, panel):
        self.panel = panel

    def addSelection(self, doc, obj, sub, pos):
        self.panel.on_pick(doc, obj, sub, pos)

    def removeSelection(self, *_a):
        pass

    def setSelection(self, *_a):
        pass

    def clearSelection(self, *_a):
        pass


# ---------------------------------------------------------------------------
# panneau
# ---------------------------------------------------------------------------

class FeaturePanel:
    """Panneau de tâche d'une feature du catalogue."""

    def __init__(self, obj, entry, transaction=None, selection=None):
        self.obj, self.entry, self._transaction = obj, entry, transaction
        self.fields = PS.prepare_fields(entry.kind, PS.row_order(entry.kind, PS.describe(obj)))
        self._show_advanced = False              # « Voir les paramètres >> »
        self.editors = {}
        self._rows = {}
        self._active = None                      # champ en attente d'un clic dans la vue 3D
        self.on_done = None                      # rappel (objet créé) quand le panneau est une fenêtre fille validée
        self._observer = None
        self.form = QtWidgets.QWidget()
        self.form.setWindowTitle(PS.dialog_title(entry.kind, entry.label))
        root = QtWidgets.QVBoxLayout(self.form)
        hint = QtWidgets.QLabel(entry.tooltip)
        hint.setWordWrap(True)
        hint.setStyleSheet("color:#555;")
        root.addWidget(hint)
        self._grid = QtWidgets.QFormLayout()
        root.addLayout(self._grid)
        self._anchored = {}                      # action -> bouton placé sous un champ
        self._headers = {}                       # intitulé de section -> étiquette (« Référence », « Projection »)
        self._ref_header = None
        for spec in self.fields:
            for title, names in PS.sections(entry.kind).items():
                if spec.name in names and title not in self._headers:
                    self._headers[title] = QtWidgets.QLabel("<b>%s</b>" % title)
                    self._grid.addRow(self._headers[title])             # intitulé de section, comme CATIA
            self._ref_header = self._headers.get("Référence")
            editor = make_editor(spec, PS.radio_columns(entry.kind, spec.name), PS.table_config(entry.kind, spec.name))
            editor.setToolTip(spec.tooltip)
            label = QtWidgets.QLabel(PS.subtype_label(entry.kind, spec.label) if spec.name == "SubType" else spec.label)
            label.setWordWrap(True)
            label.setToolTip(spec.tooltip)
            self._grid.addRow(label, editor)
            self.editors[spec.name] = editor
            self._rows[spec.name] = (label, editor)
            editor.write(PS.get_value(obj, spec))
            if isinstance(editor, _LinkEditor):                                # clic droit : « Créer … » (droite, projection…)
                editor.create_entries = PS.create_menu(spec.name)
                editor.create_requested.connect(lambda command, n=spec.name: self.create_for(n, command))
            elif isinstance(editor, _VectorEditor) and PS.vector_menu(spec.name):
                editor.enable_menu(PS.vector_menu(spec.name))
                editor.create_requested.connect(lambda command, n=spec.name: self.create_for(n, command))
            for action in PS.anchored_actions(entry.kind, spec.name):          # button placed under its field (« Inverser… »)
                button = QtWidgets.QPushButton(PS.action_label(entry.kind, action))
                button.clicked.connect(lambda _c=False, n=action: self.run_action(n))
                self._grid.addRow(button)
                self._anchored[action] = button
        self._action_box = QtWidgets.QWidget()                   # boutons d'action du sous-type (« Point milieu »…)
        self._action_lay = QtWidgets.QHBoxLayout(self._action_box)
        self._action_lay.setContentsMargins(0, 0, 0, 0)
        root.addWidget(self._action_box)
        self._action_buttons = []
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
        for name, editor in self.editors.items():
            editor.changed.connect(self._on_changed)
            if hasattr(editor, "pick_btn") or getattr(editor, "arms", False):
                editor.activated.connect(lambda n=name: self.activate(n))
                editor.arm.connect(lambda n=name: self._arm(n))
        self._last_sub = str(getattr(obj, "SubType", ""))
        self._arrows = None
        if entry.kind in FlipArrows.ARROW_FIELDS:                # flèches de sens des supports (congés), cliquables dans la vue
            self._arrows = FlipArrows.FlipArrows(self)
            self._arrows.refresh()
            self._register_observer()                  # les clics sur une flèche arrivent par la sélection ordinaire
        self.activate_first_empty()               # comme CATIA : le premier champ à renseigner attend déjà un clic dans la vue

    # -- état --------------------------------------------------------------------------------------------------
    def fill_from_selection(self, selection):
        visible = PS.visible_fields(self.entry.kind, self.obj, self.fields)          # jamais dans un champ masqué
        for name, value in PS.autofill(visible, selection).items():
            self.editors[name].write(value)

    # -- sélection depuis la vue 3D ---------------------------------------------------------------------------
    def _visible_names(self):
        return [f.name for f in PS.visible_fields(self.entry.kind, self.obj, self.fields)]

    def _is_empty(self, name):
        value = self.editors[name].read()
        return value is None or value == [] or value == ()

    def _selection_fields(self):
        visible = self._visible_names()
        return [f.name for f in self.fields if f.kind in PS.SELECTION_KINDS and f.name in visible]

    def activate(self, name):
        """Arme le champ ``name`` : le prochain clic sur un élément de la vue 3D le renseigne."""
        if name not in self.editors or name not in self._visible_names():
            return
        if self._active == name:                  # un second clic sur le champ le désarme
            self.deactivate()
            return
        if self._active is not None:
            self.editors[self._active].set_active(False)
        self._active = name
        self.editors[name].set_active(True)
        self._register_observer()
        self.show_status()

    def create_for(self, name, command):
        """Menu contextuel d'un champ : crée l'élément de la commande ``command`` dans une fenêtre fille et, à son OK, le place
        dans le champ ``name``."""
        import importlib
        import FeatureCatalog as FC
        if command.startswith("@"):
            return self._set_direction(name, command)
        entry = FC.BY_COMMAND.get(command)
        if entry is None:
            return None
        factory = getattr(importlib.import_module(entry.module), entry.factory)
        child_obj = factory(self.obj.Document)
        if child_obj is None:
            return None
        child = FeaturePanel(child_obj, entry)
        child.on_done = lambda created, n=name: self._created(n, created)
        self.deactivate()                                        # le champ n'attend plus de clic : la fenêtre fille prend la main
        child.recompute()
        try:
            from FloatingDialog import show_panel
            show_panel(child, _gui(), nested_in=self.form)
        except Exception as exc:
            self.show_status("Création impossible : %s" % exc)
        return child

    def _chosen_direction(self, command):
        """(libellé, vecteur) de l'entrée « Composant X/Y/Z », « boussole » ou « coordonnées » du menu ; None si annulé."""
        if command.startswith("@axis:"):
            key = command[-1]
            return "Axe " + key, {"X": (1.0, 0.0, 0.0), "Y": (0.0, 1.0, 0.0), "Z": (0.0, 0.0, 1.0)}[key], key
        if command == "@compass":
            try:
                d = _gui().ActiveDocument.ActiveView.getViewDirection()
            except Exception:
                self.show_status("Direction de la boussole : aucune vue 3D active.")
                return None
            return "Direction de la boussole", (d.x, d.y, d.z), None
        text, ok = QtWidgets.QInputDialog.getText(self.form, "Éditer les coordonnées", "Direction X, Y, Z :", text="0, 0, 1")
        if not ok:
            return None
        try:
            x, y, z = (float(c) for c in text.replace(";", ",").split(","))
        except ValueError:
            self.show_status("Coordonnées : trois nombres séparés par des virgules sont attendus.")
            return None
        return "Direction (%g, %g, %g)" % (x, y, z), (x, y, z), None

    def _set_direction(self, name, command):
        """Direction donnée par une composante, la boussole ou des coordonnées : un vecteur, ou une droite repère créée."""
        chosen = self._chosen_direction(command)
        if chosen is None:
            return None
        label, vector, axis_key = chosen
        editor = self.editors[name]
        if isinstance(editor, _VectorEditor):
            editor.write(vector)
            editor.changed.emit()
            return None
        editor.write((datum_direction(self.obj.Document, label, vector, axis_key), ""))
        editor.changed.emit()
        return None

    def _created(self, name, created):
        editor = self.editors[name]
        value = (created, "")
        editor.write(list(editor.read()) + [value] if getattr(editor, "many", False) else value)
        editor.changed.emit()

    def _arm(self, name):
        """Arme le champ sans jamais le désarmer (un bouton de mode ne doit pas annuler l'attente d'un clic)."""
        if self._active != name:
            self.activate(name)

    def deactivate(self):
        if self._active is not None and self._active in self.editors:
            self.editors[self._active].set_active(False)
        self._active = None
        self.show_status()

    def activate_first_empty(self):
        for name in self._selection_fields():
            if self._is_empty(name) and name not in PS.DEFAULT_PLACEHOLDERS:     # les champs facultatifs ne s'arment pas seuls
                self.activate(name)
                return
        if self._active is not None:
            self.deactivate()

    def _advance(self, after):
        """Après une sélection : le champ vide suivant (les listes restent armées pour enchaîner les clics)."""
        names = self._selection_fields()
        start = names.index(after) + 1 if after in names else 0
        for name in names[start:] + names[:start]:
            if name != after and self._is_empty(name) and name not in PS.DEFAULT_PLACEHOLDERS:
                self._active = None
                self.activate(name)
                return
        self.deactivate()

    def _register_observer(self):
        if self._observer is not None:
            return
        try:
            observer = _Observer(self)
            _gui().Selection.addObserver(observer)
            self._observer = observer
        except Exception:                          # pas d'interface graphique (tests, console) : sélection par boutons seulement
            self._observer = None

    def _unregister_observer(self):
        if getattr(self, "_arrows", None) is not None:
            self._arrows.clear()
        if self._observer is None:
            return
        try:
            _gui().Selection.removeObserver(self._observer)
        except Exception:
            pass
        self._observer = None

    @staticmethod
    def _nearest_end(target, edge_name, pos):
        """``VertexN`` of ``target`` closest to the click position among the two ends of ``edge_name`` (None if unknown)."""
        try:
            shape = target.Shape
            ends = shape.getElement(edge_name).Vertexes
            click = App.Vector(*[float(c) for c in pos])
            end = min(ends, key=lambda v: (v.Point - click).Length)
            for i, v in enumerate(shape.Vertexes, 1):
                if v.isSame(end):
                    return "Vertex%d" % i
        except Exception:
            pass
        return None

    def on_pick(self, doc_name, obj_name, sub, pos):
        """Clic dans la vue 3D sur ``obj_name``/``sub`` : renseigne le champ armé (ou inverse un sens si c'est une flèche)."""
        if self._arrows is not None and self._arrows.handle_pick(obj_name):
            try:
                _gui().Selection.clearSelection()
            except Exception:
                pass
            return
        if self._active is None:
            return
        doc = App.getDocument(doc_name) if doc_name in App.listDocuments() else None
        target = doc.getObject(obj_name) if doc is not None else None
        if target is None or target is self.obj:
            return
        name = self._active
        spec = next(f for f in self.fields if f.name == name)
        editor = self.editors[name]
        sub = (sub or "").split(".")[-1] if sub else ""
        if spec.kind == "splinetable":
            editor.pick(target, sub)
            self._after_pick(name, advance=False)
            return
        if spec.kind == "vector":
            point = None
            try:
                if sub.startswith("Vertex"):
                    point = tuple(target.Shape.getElement(sub).Point)
            except Exception:
                point = None
            point = point or tuple(pos)
            editor.write(tuple(float(c) for c in point))
            self._after_pick(name, advance=False)
            return
        expected = PS.expected_sub(name)
        if expected == "Vertex" and sub.startswith("Edge"):          # a click on a curve picks its end nearest to the click
            sub = self._nearest_end(target, sub, pos) or sub
        if sub and expected and not sub.startswith(expected):
            self.show_status("%s : cliquez sur une %s (« %s » n'en est pas une)." % (spec.label, expected.lower(), sub))
            return
        if spec.kind == "link":
            editor.write((target, sub))
        elif spec.kind == "linklist":
            items = list(editor.read())
            same = [i for i, (o, s_) in enumerate(items) if o is target and s_ == sub]
            if same:                              # recliquer sur un élément déjà choisi le retire
                items.pop(same[0])
            else:
                items.append((target, sub))
            editor.write(items)
        elif hasattr(editor, "pick"):              # objlist en tableau : mode ajouter / insérer / remplacer
            editor.pick(target)
        else:                                      # objlist
            objs = list(editor.read())
            if any(o is target for o in objs):
                objs = [o for o in objs if o is not target]
            else:
                objs.append(target)
            editor.write(objs)
        self._after_pick(name, advance=spec.kind == "link")

    def _after_pick(self, name, advance):
        try:                                       # la vue ne garde pas l'élément surligné : le prochain clic sera de nouveau détecté
            _gui().Selection.clearSelection()
        except Exception:
            pass
        self._on_changed()
        if advance:
            self._advance(name)
        elif isinstance(self.editors[name], _VectorEditor):
            self.deactivate()

    def _refresh_actions(self):
        all_actions = PS.actions_for(self.entry.kind, self.obj)
        for action, button in self._anchored.items():
            button.setVisible(any(name == action for name, _label in all_actions))
        wanted = [(n, t) for n, t in all_actions if n not in self._anchored]
        wanted = [(n, ("<< Masquer les paramètres" if n == "toggle_params" and self._show_advanced else t)) for n, t in wanted]
        if [(n, t) for n, t in wanted] == [(b.property("action"), b.text()) for b in self._action_buttons]:
            return
        for b in self._action_buttons:
            self._action_lay.removeWidget(b)
            b.deleteLater()
        self._action_buttons = []
        for name, text in wanted:
            button = QtWidgets.QPushButton(text)
            button.setProperty("action", name)
            button.clicked.connect(lambda _c=False, n=name: self.run_action(n))
            self._action_lay.addWidget(button)
            self._action_buttons.append(button)
        self._action_box.setVisible(bool(wanted))

    def run_action(self, name):
        """Bouton d'action : modifie l'objet, relit les éditeurs puis recalcule."""
        if name == "toggle_params":                 # affiche / replie les paramètres avancés (aucun changement de l'objet)
            self._show_advanced = not self._show_advanced
            self._refresh_visibility()
            return
        message = self._write_all()
        if message:
            self.show_status(message)
            return
        PS.apply_action(self.entry.kind, self.obj, name)
        for spec in self.fields:
            self.editors[spec.name].write(PS.get_value(self.obj, spec))
        self._refresh_visibility()
        if self.live.isChecked():
            self.recompute()
            if name == "next_solution" and PS.solution_overflow(self.obj):          # past the last solution : back to the first
                self.obj.Solution = 0
                self._sync_editors()
                self.recompute()

    def _refresh_visibility(self):
        visible = {f.name for f in PS.visible_fields(self.entry.kind, self.obj, self.fields)}
        if not self._show_advanced:
            visible -= set(PS.advanced_fields(self.entry.kind))
        for name, (label, editor) in self._rows.items():
            label.setVisible(name in visible)
            editor.setVisible(name in visible)
            spec = next(f for f in self.fields if f.name == name)
            if name != "SubType":
                label.setText(PS.field_label(self.entry.kind, self.obj, spec))
            if hasattr(editor, "edit") and (name in PS.DEFAULT_PLACEHOLDERS or (self.entry.kind, name) in PS.PLACEHOLDERS_BY_SUBTYPE):
                editor.edit.setPlaceholderText(PS.placeholder(self.entry.kind, self.obj, name) or "Aucune sélection")
            enabled = PS.is_enabled(self.entry.kind, self.obj, name)           # greyed, not hidden, as in CATIA
            label.setEnabled(enabled)
            editor.setEnabled(enabled)
        for title, header in self._headers.items():
            header.setVisible(any(n in visible for n in PS.sections(self.entry.kind)[title]))
        self._refresh_actions()
        if self._active is not None and self._active not in visible:     # le champ armé vient d'être masqué
            self.deactivate()

    def _sync_editors(self):
        for spec in self.fields:
            self.editors[spec.name].write(PS.get_value(self.obj, spec))

    def _on_changed(self):
        self._write_all()
        sub = str(getattr(self.obj, "SubType", ""))
        if PS.after_profile_change(self.entry.kind, self.obj):     # the sub-type list depends on the profile type
            ed = self.editors.get("SubType")
            if ed is not None and hasattr(ed, "set_choices"):
                ed.set_choices(list(self.obj.getEnumerationsOfProperty("SubType")))
            self._sync_editors()
            sub = str(getattr(self.obj, "SubType", ""))
        if sub != self._last_sub:                                  # new type : its own default values
            self._last_sub = sub
            if PS.after_subtype_change(self.entry.kind, self.obj):
                self._sync_editors()
        self._refresh_visibility()
        if self.live.isChecked():
            self.recompute()
        if self._arrows is not None:
            self._arrows.refresh()

    def toggle_flip(self, name):
        """Clic sur une flèche de sens : inverse le champ booléen ``name`` (côté de la bille)."""
        editor = self.editors.get(name)
        if editor is not None:
            editor.write(not bool(editor.read()))
            self._on_changed()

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
        if self._active is not None:
            label = next((f.label for f in self.fields if f.name == self._active), self._active)
            lines.insert(0, '<span style="color:#2f6fd0">▶ Cliquez dans la vue 3D : %s</span>' % label)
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
        self._unregister_observer()
        commit_panel_transaction(self._transaction)
        _gui().Control.closeDialog()
        try:
            _gui().SendMsgToActiveView("ViewFit")
        except Exception:
            pass
        if self.on_done is not None:                                      # fenêtre fille : le parent reçoit l'objet créé
            self.on_done(self.obj)
        return True

    def reject(self):
        self._unregister_observer()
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
