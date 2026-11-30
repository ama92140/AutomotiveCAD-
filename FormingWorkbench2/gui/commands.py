"""F2_ commands. FreeCAD/Qt imports are deferred into method bodies."""
import os
import tempfile

from FormingWorkbench2.core.log import logger


def _icon(name):
    import FormingWorkbench2
    return os.path.join(FormingWorkbench2.get_module_path(), "Resources",
                        "icons", name)


class _Command:
    name = ""
    label = ""
    tip = ""
    icon = "forming2.svg"

    def GetResources(self):
        return {"MenuText": self.label, "ToolTip": self.tip,
                "Pixmap": _icon(self.icon)}

    def IsActive(self):
        import FreeCAD as App
        return App.ActiveDocument is not None

    def Activated(self):
        raise NotImplementedError


def _project():
    from FormingWorkbench2.model import objects
    return objects.ensure_project()


def _show_panel(page=None):
    """Open the task panel if it exists (Task 11); otherwise do nothing."""
    try:
        from FormingWorkbench2.gui import panel
    except ModuleNotFoundError:
        logger.warning("Panneau Forming 2 indisponible")
        return None
    return panel.show(page) if hasattr(panel, "show") else None


class NewProject(_Command):
    name = "F2_NewProject"
    label = "Nouveau projet"
    tip = "Cree un projet d'emboutissage"

    def IsActive(self):
        # Creates the document itself, so usable from an empty session.
        return True

    def Activated(self):
        from FormingWorkbench2.model import objects
        project = objects.ensure_project()
        if not project.ProcessSteps:
            doc = project.Document
            step = objects.create(doc, "ProcessStep", "Draw")
            project.addObject(step)
            project.ProcessSteps = [step]
            doc.recompute()
        return project


class SolverSettings(_Command):
    name = "F2_SolverSettings"
    label = "Parametres solveur"
    tip = "Edite les parametres du solveur"

    def Activated(self):
        _project()
        _show_panel("settings")


def _hdf5_available():
    try:
        import h5py  # noqa: F401
        return True
    except ImportError:
        return False


def _refresh_plugins():
    """Reload user plugins from the configured directory (opt-in)."""
    try:
        from FormingWorkbench2.core import config
        directory = config.plugin_directory()
    except ImportError:  # headless: no FreeCAD preferences
        return
    if not directory:
        return
    from FormingWorkbench2.solver import plugins
    plugins.REGISTRY.clear()
    plugins.REGISTRY.load_directory(directory)
    for filename, err in plugins.REGISTRY.load_errors:
        logger.error("Plugin %s non charge: %s", filename, err)


def run_solver(project, path=None, progress=None, should_cancel=None):
    """Solve ``project``, store the result on it and write the results file.

    Returns ``(output, path)``.
    """
    from FormingWorkbench2.deckio import results
    from FormingWorkbench2.model import objects
    mode = getattr(project.Settings, "Mode", "Explicit")
    if mode == "Implicit":
        from FormingWorkbench2.solver.implicit import (
            IncrementalImplicitSolver as Engine)
    else:
        from FormingWorkbench2.solver.explicit import (
            ExplicitDynamicSolver as Engine)
    _refresh_plugins()
    out = Engine().solve(objects.to_input(project), progress=progress,
                         should_cancel=should_cancel)
    res = project.Result
    if res is not None:
        for key, value in out.as_dict().items():
            if key != "StopReason" and hasattr(res, key):
                setattr(res, key, float(value))
        res.StopReason = out.stop_reason
        res.Summary = "%s: %s" % (mode, out.stop_reason)
    if path is None:
        ext = ".h5" if _hdf5_available() else ".json"
        path = os.path.join(tempfile.gettempdir(),
                            "forming2_%s%s" % (project.Name, ext))
    results.write_results(path, out)
    return out, path


class RunSolver(_Command):
    name = "F2_RunSolver"
    label = "Lancer le solveur"
    tip = "Execute la simulation d'emboutissage"

    def Activated(self):
        project = _project()
        out, path = run_solver(project)
        logger.info("Resultats ecrits: %s (%s)", path, out.stop_reason)
        project.Document.recompute()


class ShowHistory(_Command):
    name = "F2_ShowHistory"
    label = "Historique"
    tip = "Affiche l'historique de convergence"

    def Activated(self):
        _project()
        _show_panel("history")


class ImportDeck(_Command):
    name = "F2_ImportDeck"
    label = "Importer un deck"
    tip = "Importe un deck solveur"

    def Activated(self):
        from PySide import QtWidgets
        import FreeCAD as App
        from FormingWorkbench2.model import job
        path, _ = QtWidgets.QFileDialog.getOpenFileName(
            None, "Importer un deck", "", "Deck (*.deck *.txt);;Tous (*)")
        if path:
            job.import_deck(App.ActiveDocument, path)


class ExportDeck(_Command):
    name = "F2_ExportDeck"
    label = "Exporter un deck"
    tip = "Exporte le projet en deck solveur"

    def Activated(self):
        from PySide import QtWidgets
        from FormingWorkbench2.model import job
        path, _ = QtWidgets.QFileDialog.getSaveFileName(
            None, "Exporter un deck", "", "Deck (*.deck *.txt);;Tous (*)")
        if path:
            job.export_deck(_project(), path)


_COMMANDS = [NewProject, SolverSettings, RunSolver, ShowHistory,
             ImportDeck, ExportDeck]
COMMAND_NAMES = [c.name for c in _COMMANDS]


def register():
    import FreeCADGui as Gui
    for c in _COMMANDS:
        Gui.addCommand(c.name, c())
