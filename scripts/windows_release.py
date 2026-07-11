# -*- coding: utf-8 -*-
"""Préparation sûre d'une installation Windows isolée (étape 28)."""
from __future__ import annotations
import argparse,hashlib,json,shutil,sys,zipfile
from pathlib import Path,PurePosixPath

ROOT=Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:sys.path.insert(0,str(ROOT))
from scripts.release_bundle import ReleaseError,verify_release_bundle

REQUIRED=("Automotive/Init.py","Automotive/InitGui.py","Automotive/package.xml",
    "AutomotiveCore/automotive_core/__init__.py","AdvancedSurface/Init.py",
    "AdvancedSurface/InitGui.py","AdvancedSurface/package.xml")

def _safe_destination(root,name):
    pure=PurePosixPath(name)
    if pure.is_absolute() or ".." in pure.parts or "\\" in name:raise ReleaseError("Chemin dangereux : %s"%name)
    destination=root.joinpath(*pure.parts).resolve()
    if root.resolve() not in destination.parents and destination!=root.resolve():raise ReleaseError("Sortie de destination : %s"%name)
    return destination
def prepare_isolated_install(bundle,destination,clean=False):
    bundle=Path(bundle).resolve();destination=Path(destination).resolve();manifest=verify_release_bundle(bundle)
    if destination.exists() and any(destination.iterdir()):
        if not clean:raise ReleaseError("Destination non vide : %s"%destination)
        shutil.rmtree(destination)
    destination.mkdir(parents=True,exist_ok=True)
    with zipfile.ZipFile(bundle) as archive:
        for info in archive.infolist():
            target=_safe_destination(destination,info.filename)
            if info.is_dir():target.mkdir(parents=True,exist_ok=True);continue
            target.parent.mkdir(parents=True,exist_ok=True)
            with archive.open(info) as source,target.open("wb") as output:shutil.copyfileobj(source,output)
    audit=audit_isolated_install(destination/"Mod",manifest)
    if not audit["valid"]:raise ReleaseError("Installation isolée invalide : %s"%"; ".join(audit["issues"]))
    return audit
def audit_isolated_install(mod_dir,manifest=None):
    root=Path(mod_dir).resolve();issues=[]
    for relative in REQUIRED:
        if not (root/relative).is_file():issues.append("Fichier requis absent : %s"%relative)
    actual=[]
    if root.is_dir():actual=sorted(p.relative_to(root).as_posix() for p in root.rglob("*") if p.is_file())
    expected=[]
    if manifest:
        expected=sorted(r["path"][4:] for r in manifest["files"] if r["path"].startswith("Mod/"))
        missing=sorted(set(expected)-set(actual));unexpected=sorted(set(actual)-set(expected))
        if missing:issues.append("%d fichier(s) manquant(s)"%len(missing))
        if unexpected:issues.append("%d fichier(s) inattendu(s)"%len(unexpected))
    return {"valid":not issues,"issues":issues,"mod_dir":str(root),"file_count":len(actual),
        "components":[name for name in ("Automotive","AutomotiveCore","AdvancedSurface") if (root/name).is_dir()],
        "manifest_checked":manifest is not None}
def file_sha256(path):
    digest=hashlib.sha256()
    with Path(path).open("rb") as stream:
        for chunk in iter(lambda:stream.read(1024*1024),b""):digest.update(chunk)
    return digest.hexdigest()
def main(argv=None):
    parser=argparse.ArgumentParser(description="Prépare une copie FreeCAD isolée vérifiée")
    parser.add_argument("bundle");parser.add_argument("destination");parser.add_argument("--clean",action="store_true")
    args=parser.parse_args(argv)
    try:audit=prepare_isolated_install(args.bundle,args.destination,args.clean)
    except ReleaseError as exc:print("WINDOWS_INSTALL_ERROR: %s"%exc,file=sys.stderr);return 1
    print(json.dumps(audit,ensure_ascii=False,sort_keys=True));print("WINDOWS_INSTALL_PREPARED_OK");return 0
def _script_cli_args():
    """Arguments directs sous Python et FreeCADCmd.

    FreeCADCmd ne définit pas ``__name__ == '__main__'`` pour un script ; son
    chemin reste toutefois présent dans sys.argv.
    """
    if __name__=="__main__":return sys.argv[1:]
    try:this=Path(__file__).resolve()
    except Exception:return None
    for index,arg in enumerate(sys.argv):
        if not str(arg).endswith(".py"):continue
        try:
            if Path(arg).resolve()==this:return sys.argv[index+1:]
        except Exception:continue
    return None
_cli_args=_script_cli_args()
if _cli_args is not None:raise SystemExit(main(_cli_args))
