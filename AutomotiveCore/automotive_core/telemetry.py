# -*- coding: utf-8 -*-
"""Télémétrie locale opt-in, anonymisée et sans dépendance réseau.

Interdits par construction : prompt, paramètres, cibles, noms de document,
noms d'objets, messages d'erreur et géométrie. Seuls des compteurs et durées
de commandes CommandAPI sont écrits en JSONL local.
"""

from __future__ import annotations

import json
import math
import os
import re
import time
import uuid
from pathlib import Path

SCHEMA = "automotive-local-telemetry"
SCHEMA_VERSION = 1
EVENT_KEYS = {
    "schema", "schema_version", "ts", "session", "kind", "command",
    "dry_run", "ok", "duration_ms", "created_count", "modified_count",
    "warning_count", "error_count",
}
FORBIDDEN_KEYS = {
    "prompt", "params", "targets", "document", "document_name", "object",
    "object_name", "message", "geometry", "shape", "path", "api_key",
}
_COMMAND_RE = re.compile(r"^[A-Za-z][A-Za-z0-9_.:-]{0,127}$")
_SESSION_RE = re.compile(r"^[A-Za-z0-9_-]{1,32}$")
_TRUE = {"1", "true", "yes", "on"}
_FALSE = {"", "0", "false", "no", "off"}


class TelemetryError(Exception):
    pass


def default_telemetry_dir() -> Path:
    override = os.environ.get("AUTOMOTIVE_TELEMETRY_DIR", "").strip()
    if override:
        return Path(override).expanduser().resolve()
    appdata = os.environ.get("APPDATA", "").strip()
    if appdata:
        return Path(appdata) / "FreeCAD" / "v1-1" / "AutomotiveCAD" / "telemetry"
    xdg = os.environ.get("XDG_STATE_HOME", "").strip()
    if xdg:
        return Path(xdg) / "freecad" / "AutomotiveCAD" / "telemetry"
    return Path.home() / ".local" / "state" / "freecad" / "AutomotiveCAD" / "telemetry"


class LocalTelemetry:
    def __init__(self, enabled=None, directory=None, max_bytes=5 * 1024 * 1024,
                 backups=3):
        self._enabled_override = enabled
        self.directory = Path(directory).resolve() if directory else None
        self.max_bytes = max(1024, int(max_bytes))
        self.backups = max(1, min(int(backups), 10))
        self.session = uuid.uuid4().hex[:12]

    @property
    def enabled(self) -> bool:
        if self._enabled_override is not None:
            return bool(self._enabled_override)
        value = os.environ.get("AUTOMOTIVE_TELEMETRY", "").strip().lower()
        if value in _TRUE:
            return True
        if value in _FALSE:
            return False
        return False

    @property
    def path(self) -> Path:
        folder = self.directory or default_telemetry_dir()
        return folder / "telemetry.jsonl"

    def configure(self, enabled=None, directory=None, max_bytes=None,
                  backups=None) -> None:
        if enabled is not None:
            self._enabled_override = bool(enabled)
        if directory is not None:
            self.directory = Path(directory).resolve()
        if max_bytes is not None:
            self.max_bytes = max(1024, int(max_bytes))
        if backups is not None:
            self.backups = max(1, min(int(backups), 10))

    def reset_configuration(self) -> None:
        self._enabled_override = None
        self.directory = None
        self.max_bytes = 5 * 1024 * 1024
        self.backups = 3
        self.session = uuid.uuid4().hex[:12]

    def record_command(self, command: str, report, duration_ms: float,
                       dry_run: bool = False) -> bool:
        if not self.enabled:
            return False
        try:
            event = make_command_event(
                command, report, duration_ms, dry_run, self.session)
            self._append(event)
            return True
        except Exception:
            # La mesure ne doit jamais modifier le résultat d'une commande CAO.
            return False

    def _append(self, event: dict) -> None:
        validate_event(event)
        path = self.path
        path.parent.mkdir(parents=True, exist_ok=True)
        line = (json.dumps(event, ensure_ascii=True, sort_keys=True,
                           separators=(",", ":")) + "\n").encode("utf-8")
        if path.exists() and path.stat().st_size + len(line) > self.max_bytes:
            self._rotate(path)
        with path.open("ab") as stream:
            stream.write(line)

    def _rotate(self, path: Path) -> None:
        oldest = path.with_name(path.name + ".%d" % self.backups)
        if oldest.exists():
            oldest.unlink()
        for index in range(self.backups - 1, 0, -1):
            source = path.with_name(path.name + ".%d" % index)
            target = path.with_name(path.name + ".%d" % (index + 1))
            if source.exists():
                source.replace(target)
        if path.exists():
            path.replace(path.with_name(path.name + ".1"))


def make_command_event(command: str, report, duration_ms: float,
                       dry_run: bool, session: str) -> dict:
    name = str(command or "")
    if not _COMMAND_RE.fullmatch(name):
        raise TelemetryError("Nom de commande invalide pour télémétrie")
    duration = float(duration_ms)
    if not math.isfinite(duration) or duration < 0.0:
        raise TelemetryError("Durée de commande invalide")
    return {
        "schema": SCHEMA,
        "schema_version": SCHEMA_VERSION,
        "ts": round(time.time(), 3),
        "session": str(session)[:32],
        "kind": "command_run",
        "command": name,
        "dry_run": bool(dry_run),
        "ok": bool(getattr(report, "ok", False)) if report is not None else False,
        "duration_ms": round(duration, 3),
        "created_count": len(getattr(report, "created_objects", []) or []),
        "modified_count": len(getattr(report, "modified_objects", []) or []),
        "warning_count": len(getattr(report, "warnings", []) or []),
        "error_count": (len(getattr(report, "errors", []) or [])
                        if report is not None else 1),
    }


def validate_event(event: dict) -> None:
    if not isinstance(event, dict) or set(event) != EVENT_KEYS:
        raise TelemetryError("Schéma événement télémétrie invalide")
    if FORBIDDEN_KEYS.intersection(event):
        raise TelemetryError("Donnée sensible interdite dans la télémétrie")
    if event.get("schema") != SCHEMA or event.get("schema_version") != SCHEMA_VERSION:
        raise TelemetryError("Version télémétrie non supportée")
    if event.get("kind") != "command_run" or not _COMMAND_RE.fullmatch(
            str(event.get("command", ""))):
        raise TelemetryError("Type/commande télémétrie invalide")
    if not _SESSION_RE.fullmatch(str(event.get("session", ""))):
        raise TelemetryError("Session télémétrie invalide")
    if not isinstance(event.get("ts"), (int, float)) or not math.isfinite(event["ts"]):
        raise TelemetryError("Horodatage télémétrie invalide")
    if not isinstance(event.get("dry_run"), bool) or not isinstance(event.get("ok"), bool):
        raise TelemetryError("État booléen télémétrie invalide")
    if not isinstance(event.get("duration_ms"), (int, float)) or event["duration_ms"] < 0:
        raise TelemetryError("Durée télémétrie invalide")
    for key in ("created_count", "modified_count", "warning_count", "error_count"):
        if not isinstance(event.get(key), int) or event[key] < 0:
            raise TelemetryError("Compteur télémétrie invalide : %s" % key)


def analyze_telemetry(directory=None) -> dict:
    folder = Path(directory).resolve() if directory else default_telemetry_dir()
    samples = {}
    invalid_lines = 0
    files = sorted(folder.glob("telemetry.jsonl*")) if folder.is_dir() else []
    for path in files:
        try:
            lines = path.read_text(encoding="utf-8").splitlines()
        except Exception:
            invalid_lines += 1
            continue
        for line in lines:
            try:
                event = json.loads(line)
                validate_event(event)
            except Exception:
                invalid_lines += 1
                continue
            bucket = samples.setdefault(event["command"], [])
            bucket.append(event)
    commands = {}
    for command, events in sorted(samples.items()):
        durations = sorted(float(event["duration_ms"]) for event in events)
        successes = sum(1 for event in events if event["ok"])
        commands[command] = {
            "samples": len(events),
            "successes": successes,
            "failures": len(events) - successes,
            "success_rate": round(successes / len(events), 4),
            "dry_runs": sum(1 for event in events if event["dry_run"]),
            "p50_ms": round(_percentile(durations, 0.50), 3),
            "p95_ms": round(_percentile(durations, 0.95), 3),
            "max_ms": round(max(durations), 3),
        }
    return {
        "schema": "automotive-performance-report",
        "schema_version": 1,
        "source": "local_anonymized_telemetry",
        "files": len(files),
        "valid_events": sum(len(items) for items in samples.values()),
        "invalid_lines": invalid_lines,
        "commands": commands,
    }


def _percentile(values, ratio: float) -> float:
    if not values:
        return 0.0
    index = max(0, min(len(values) - 1, math.ceil(ratio * len(values)) - 1))
    return values[index]


_recorder = LocalTelemetry()


def get_telemetry() -> LocalTelemetry:
    return _recorder
