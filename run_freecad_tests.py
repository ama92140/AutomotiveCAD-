from __future__ import annotations

import argparse
import os
import platform
import shutil
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent
WINDOWS_EXAMPLE = r'"C:\\Program Files\\FreeCAD 0.21\\bin\\FreeCADCmd.exe" "C:\\path\\to\\freecad-automotive\\run_freecad_tests.py" --repo "C:\\path\\to\\freecad-automotive"'


def build_windows_command(repo: Path) -> str:
    if os.name == "nt":
        repo_str = str(repo)
        return f'"C:\\Program Files\\FreeCAD 0.21\\bin\\FreeCADCmd.exe" "{repo_str}\\run_freecad_tests.py" --repo "{repo_str}"'
    return WINDOWS_EXAMPLE


def print_plan(repo: Path) -> None:
    print("AdvancedSurface Windows FreeCAD verification")
    print("Repo:", repo)
    print("Exact Windows command:")
    print(build_windows_command(repo))
    print()
    print("Checklist:")
    for item in [
        "1. Load AdvancedSurface/InitGui.py and register the 8 preserved command IDs.",
        "2. Create the six surfacic objects: Loft, Sweep, Fill, ThroughCurves, Offset, Blend.",
        "3. Apply simple geometry cases for loft/sweep/offset/blend and boundary/section inputs for fill/through-curves.",
        "4. Recompute and inspect non-null BREP results plus validation metadata.",
        "5. Exercise transaction behavior with accept/cancel and Undo/Redo.",
    ]:
        print(item)


def try_runtime_probe(repo: Path) -> int:
    freecadcmd = shutil.which("FreeCADCmd")
    if not freecadcmd:
        print("FreeCADCmd not available on this machine.")
        print_plan(repo)
        return 0
    print("FreeCADCmd detected at:", freecadcmd)
    print("This script currently documents the exact Windows invocation and runtime checklist.")
    print_plan(repo)
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--repo", type=Path, default=REPO_ROOT)
    parser.add_argument("--print-windows-command", action="store_true")
    args = parser.parse_args(argv)

    repo = args.repo.resolve()
    if args.print_windows_command:
        print(build_windows_command(repo))
        return 0

    print(f"Platform: {platform.system()} {platform.release()}")
    return try_runtime_probe(repo)


if __name__ == "__main__":
    raise SystemExit(main())
