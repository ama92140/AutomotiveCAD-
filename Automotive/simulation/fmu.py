# -*- coding: utf-8 -*-
"""Inspection statique et sûre des FMU FMI 2/3, sans exécuter de binaire."""
from __future__ import annotations
import hashlib, json, zipfile
from pathlib import Path, PurePosixPath
import xml.etree.ElementTree as ET

MAX_ENTRIES = 10000
MAX_UNCOMPRESSED = 512 * 1024 * 1024
MAX_XML = 10 * 1024 * 1024


def _hash(path):
    h = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""): h.update(chunk)
    return h.hexdigest()


def _safe_members(archive):
    infos = archive.infolist()
    if len(infos) > MAX_ENTRIES: raise ValueError("FMU : trop de fichiers")
    if sum(info.file_size for info in infos) > MAX_UNCOMPRESSED:
        raise ValueError("FMU : taille décompressée excessive")
    for info in infos:
        path = PurePosixPath(info.filename.replace("\\", "/"))
        if path.is_absolute() or ".." in path.parts or info.flag_bits & 0x1:
            raise ValueError("FMU : entrée ZIP dangereuse")
    return infos


def _variables(root, version):
    out = []
    model_vars = root.find("ModelVariables")
    if model_vars is None: return out
    if str(version).startswith("2"):
        for scalar in model_vars.findall("ScalarVariable"):
            child = next(iter(scalar), None)
            out.append({"name": scalar.get("name", ""),
                "value_reference": scalar.get("valueReference", ""),
                "causality": scalar.get("causality", "local"),
                "variability": scalar.get("variability", "continuous"),
                "type": child.tag if child is not None else "Unknown",
                "unit": child.get("unit", "") if child is not None else ""})
    else:
        for var in list(model_vars):
            out.append({"name": var.get("name", ""),
                "value_reference": var.get("valueReference", ""),
                "causality": var.get("causality", "local"),
                "variability": var.get("variability", "continuous"),
                "type": var.tag, "unit": var.get("unit", "")})
    return out


def inspect_fmu(path):
    path = Path(path).expanduser()
    if not path.is_file() or path.suffix.lower() != ".fmu":
        raise ValueError("Un fichier .fmu local est requis")
    with zipfile.ZipFile(path) as archive:
        infos = _safe_members(archive)
        names = {info.filename for info in infos}
        if "modelDescription.xml" not in names:
            raise ValueError("FMU : modelDescription.xml absent")
        info = archive.getinfo("modelDescription.xml")
        if info.file_size > MAX_XML: raise ValueError("FMU : modelDescription.xml trop grand")
        raw = archive.read(info)
    upper = raw.upper()
    if b"<!DOCTYPE" in upper or b"<!ENTITY" in upper:
        raise ValueError("FMU : DTD/entités XML interdites")
    try: root = ET.fromstring(raw)
    except ET.ParseError as exc: raise ValueError("FMU : XML invalide") from exc
    version = root.get("fmiVersion", "")
    if not (version.startswith("2.") or version.startswith("3.")):
        raise ValueError("Version FMI non prise en charge : %s" % version)
    interfaces = [name for name in ("ModelExchange", "CoSimulation", "ScheduledExecution")
                  if root.find(name) is not None]
    variables = _variables(root, version)
    binaries = sorted({PurePosixPath(name).parts[1] for name in names
                       if name.startswith("binaries/") and len(PurePosixPath(name).parts) > 2})
    return {"file_name": path.name, "sha256": _hash(path), "fmi_version": version,
            "model_name": root.get("modelName", ""),
            "instantiation_token": root.get("instantiationToken", root.get("guid", "")),
            "interfaces": interfaces, "variables": variables,
            "inputs": [v for v in variables if v["causality"] == "input"],
            "outputs": [v for v in variables if v["causality"] == "output"],
            "binary_platforms": binaries, "executes_binaries": False}
