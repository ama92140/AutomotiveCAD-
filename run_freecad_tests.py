#!/usr/bin/env python3
from __future__ import annotations

import argparse
import importlib.util
import os
import sys
import traceback
from pathlib import Path


def _running_under_freecad() -> bool:
    executable = Path(sys.executable).name.lower()
    if 'freecadcmd' in executable or executable == 'freecad':
        return True
    return importlib.util.find_spec('FreeCAD') is not None


def _ensure_repo_on_path(repo_root: Path) -> None:
    # Le site-packages de FreeCAD peut contenir des paquets tiers (Jupyter...)
    # dont les plugins pytest s'auto-chargent et cassent la collecte.
    os.environ.setdefault('PYTEST_DISABLE_PLUGIN_AUTOLOAD', '1')
    repo_root_str = str(repo_root)
    if repo_root_str not in sys.path:
        sys.path.insert(0, repo_root_str)
    pythonpath = [part for part in os.environ.get('PYTHONPATH', '').split(os.pathsep) if part]
    if repo_root_str not in pythonpath:
        pythonpath.insert(0, repo_root_str)
    os.environ['PYTHONPATH'] = os.pathsep.join(pythonpath)
    os.chdir(repo_root)


def _import_required_modules():
    try:
        import FreeCAD  # noqa: F401
    except Exception as exc:
        print('[run_freecad_tests] ERROR: module FreeCAD absent.', file=sys.stderr)
        print('[run_freecad_tests] Run this script with FreeCADCmd.exe.', file=sys.stderr)
        print(f'[run_freecad_tests] Import error: {exc}', file=sys.stderr)
        return None, None, None, 2

    try:
        import Part  # noqa: F401
    except Exception as exc:
        print('[run_freecad_tests] ERROR: module Part absent.', file=sys.stderr)
        print(f'[run_freecad_tests] Import error: {exc}', file=sys.stderr)
        return None, None, None, 2

    gui_available = False
    gui_error = None
    try:
        import FreeCADGui
        # Sous FreeCADCmd, FreeCADGui s'importe mais est un stub sans
        # addCommand/Control : ne déclarer la GUI disponible que si l'API
        # de commandes existe réellement.
        gui_available = hasattr(FreeCADGui, 'addCommand')
        if not gui_available:
            gui_error = 'FreeCADGui importé mais sans addCommand (mode console)'
    except Exception as exc:
        gui_error = str(exc)

    try:
        import pytest
    except Exception as exc:
        print('[run_freecad_tests] ERROR: pytest unavailable in FreeCAD Python.', file=sys.stderr)
        print(f'[run_freecad_tests] Import error: {exc}', file=sys.stderr)
        return None, None, None, 2

    return pytest, gui_available, gui_error, 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description='Run FreeCAD-compatible pytest targets from FreeCADCmd.')
    parser.add_argument('--repo', default=str(Path(__file__).resolve().parent), help='Repository root to test.')
    parser.add_argument('--pytest-arg', dest='pytest_args', action='append', default=[], help='Extra argument forwarded to pytest.')
    args = parser.parse_args(argv)

    repo_root = Path(args.repo).resolve()
    _ensure_repo_on_path(repo_root)

    if not _running_under_freecad():
        print('[run_freecad_tests] ERROR: not running under FreeCADCmd/FreeCAD Python.', file=sys.stderr)
        return 2

    pytest_mod, gui_available, gui_error, code = _import_required_modules()
    if code:
        return code

    os.environ['ADVANCEDSURFACE_FREECADGUI_AVAILABLE'] = '1' if gui_available else '0'

    test_targets = [
        str(repo_root / 'tests' / 'test_workbench_bootstrap.py'),
        str(repo_root / 'tests' / 'test_workbench_imports.py'),
        str(repo_root / 'tests' / 'test_advancedsurface_freecadcmd.py'),
        # Historiquement absent de la liste (5 tests) : le runner et un
        # `pytest tests/` complet donnaient des totaux différents (72 vs 77).
        str(repo_root / 'tests' / 'test_advancedsurface_stabilization.py'),
        # Durcissement AdvancedSurface (étape 3).
        str(repo_root / 'tests' / 'test_advancedsurface_hardening.py'),
        # Exposition CommandAPI (étape 4).
        str(repo_root / 'tests' / 'test_command_api_exposure.py'),
        # Agent Bridge MVP (étape 5).
        str(repo_root / 'tests' / 'test_agent_bridge.py'),
        # Vehicle Architecture Tools MVP (étape 6).
        str(repo_root / 'tests' / 'test_vehicle_architecture.py'),
        # Convergence AutomotiveVehicle ↔ VehicleContext (étape 7).
        str(repo_root / 'tests' / 'test_vehicle_convergence.py'),
        # Ergonomie calibrée depuis ergo_data (étape 8).
        str(repo_root / 'tests' / 'test_vehicle_ergonomics.py'),
        # Géométries ergonomiques de référence (étape 9).
        str(repo_root / 'tests' / 'test_ergo_reference_geometry.py'),
        # Bilan ergonomique JSON/HTML traçable (étape 10).
        str(repo_root / 'tests' / 'test_ergonomics_reporting.py'),
        # Runtime sécurisé des agents pilotes (étape 11).
        str(repo_root / 'tests' / 'test_safe_agent_runtime.py'),
        # Fournisseurs Claude + DeepSeek, validation locale (étape 13).
        str(repo_root / 'tests' / 'test_ai_providers.py'),
        # Packaging runtime reproductible et vérifiable (étape 14).
        str(repo_root / 'tests' / 'test_release_bundle.py'),
        # Infrastructure i18n FR/EN du dock IA (étape 15).
        str(repo_root / 'tests' / 'test_i18n.py'),
        # Télémétrie locale anonymisée + performances (étape 16).
        str(repo_root / 'tests' / 'test_telemetry.py'),
        # Santé, récupération et migrations des documents (étape 17).
        str(repo_root / 'tests' / 'test_document_lifecycle.py'),
        # Assemblages industriels, BOM et propriétés de masse (étape 18).
        str(repo_root / 'tests' / 'test_assembly.py'),
        # Extraction et benchmark de sections automobiles (étape 19).
        str(repo_root / 'tests' / 'test_section_comparison.py'),
        # Règles métier et verdicts de sections (étape 20).
        str(repo_root / 'tests' / 'test_section_validation.py'),
        # Interopérabilité et audit des imports CAO (étape 21).
        str(repo_root / 'tests' / 'test_cad_interoperability.py'),
        # Simulation fédérée multi-domaines et FMI (étape 23 ; étape 22 différée).
        str(repo_root / 'tests' / 'test_simulation_federation.py'),
        # Fil numérique et gestion de configuration (étape 24).
        str(repo_root / 'tests' / 'test_digital_thread.py'),
        # PDM/PLM léger local (étape 25).
        str(repo_root / 'tests' / 'test_pdm.py'),
        # Qualité géométrique et continuité des surfaces (étape 26).
        str(repo_root / 'tests' / 'test_surface_quality.py'),
        # Golden masters et non-régression géométrique (étape 27).
        str(repo_root / 'tests' / 'test_geometry_regression.py'),
        # Bundle Windows et validation sur copie installée (étape 28).
        str(repo_root / 'tests' / 'test_windows_release.py'),
        # Exigences, preuves et homologation interne (étape 29).
        str(repo_root / 'tests' / 'test_compliance.py'),
        # Agents spécialisés, RAG sourcé et évaluations métier (étape 30).
        str(repo_root / 'tests' / 'test_multi_agent.py'),
        # SBOM et readiness release candidate (étape 31).
        str(repo_root / 'tests' / 'test_release_candidate.py'),
        # Collecte réelle des preuves de qualification (étape 32).
        str(repo_root / 'tests' / 'test_qualification.py'),
    ]
    # Socle commun (étape 2) : tests automotive_core découverts par motif.
    test_targets.extend(
        str(path) for path in sorted((repo_root / 'tests').glob('test_automotive_core_*.py'))
    )
    pytest_argv = ['-ra', '-q', *test_targets, *args.pytest_args]

    print('[run_freecad_tests] FreeCAD-compatible test runner')
    print(f'[run_freecad_tests] repo_root={repo_root}')
    print(f'[run_freecad_tests] sys.executable={sys.executable}')
    print(f'[run_freecad_tests] FreeCADGui available={gui_available}')
    if gui_error:
        print(f'[run_freecad_tests] FreeCADGui import note={gui_error}')
    print(f"[run_freecad_tests] pytest args={' '.join(pytest_argv)}")

    try:
        result = pytest_mod.main(pytest_argv)
    except SystemExit as exc:
        result = exc.code if isinstance(exc.code, int) else 1
    except Exception:
        print('[run_freecad_tests] ERROR: unexpected exception while running pytest.', file=sys.stderr)
        traceback.print_exc()
        return 1

    try:
        exit_code = int(result)
    except Exception:
        exit_code = 1
    print(f'[run_freecad_tests] completed with exit_code={exit_code}')
    return exit_code


def _script_cli_args() -> list[str] | None:
    """Arguments CLI si ce fichier est exécuté directement, sinon None.

    PIÈGE FreeCAD : FreeCADCmd exécute les scripts avec ``__name__`` égal au
    nom du fichier (jamais ``"__main__"``) — l'ancien garde ``__main__`` ne se
    déclenchait donc JAMAIS sous FreeCADCmd : exit 0 sans lancer un seul test.
    FreeCADCmd passe en revanche le chemin du script dans sys.argv ; on
    détecte l'exécution directe par là, sans déclencher main() sur un simple
    ``import run_freecad_tests``.
    """
    if __name__ == '__main__':
        return sys.argv[1:]
    try:
        this_file = Path(__file__).resolve()
    except Exception:
        return None
    for index, arg in enumerate(sys.argv):
        if not arg.endswith('.py'):
            continue
        try:
            if Path(arg).resolve() == this_file:
                return sys.argv[index + 1:]
        except Exception:
            continue
    return None


_cli_args = _script_cli_args()
if _cli_args is not None:
    raise SystemExit(main(_cli_args))
