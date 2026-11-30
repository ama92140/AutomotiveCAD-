"""Readable, line-oriented input deck for FormingWorkbench2.

The grammar is *inspired by* the keyword-per-line style of ``.pc`` decks but
is a distinct, documented format (clean-room design). It is NOT
interchangeable with PAM-STAMP.

Grammar (one record per line, deterministic order, ``#`` starts a comment)::

    FORMINGDECK 2
    ANALYSIS EXPLICIT|IMPLICIT
    CONTROL <field> <json-scalar>      one line per SolverControls field
    MATERIAL <json-object>
    SHEET <json-object>
    BLANK <json-object>
    TOOL <json-object>                 zero or more
    STEP <json-object>                 zero or more, in order
    DRAWBEAD <json-object>             zero or more, in order

Payloads are compact JSON with sorted keys, which keeps the round trip
lossless (floats use their shortest exact representation). JSON reads
tuples back as lists; round trip is exact for list-valued fields, which is
what SolverInput uses.
"""
import json
from dataclasses import fields

from ..solver.base import SolverControls, SolverInput, SolverMode

DECK_TAG = "FORMINGDECK"
DECK_VERSION = 2


class DeckError(ValueError):
    """Raised when a deck is malformed or has a wrong/missing version."""


def _dumps(value) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"))


def write_deck(data: SolverInput) -> str:
    """Serialize ``data`` to deck text."""
    c = data.controls
    lines = ["%s %d" % (DECK_TAG, DECK_VERSION),
             "ANALYSIS %s" % c.mode.name]
    for f in fields(SolverControls):
        if f.name == "mode":
            continue
        lines.append("CONTROL %s %s" % (f.name, _dumps(getattr(c, f.name))))
    lines.append("MATERIAL " + _dumps(data.material))
    lines.append("SHEET " + _dumps(data.sheet))
    lines.append("BLANK " + _dumps(data.blank))
    lines.extend("TOOL " + _dumps(t) for t in data.tools)
    lines.extend("STEP " + _dumps(s) for s in data.steps)
    lines.extend("DRAWBEAD " + _dumps(d) for d in data.drawbeads)
    return "\n".join(lines) + "\n"


def _loads(payload: str, lineno: int):
    try:
        return json.loads(payload)
    except ValueError as exc:
        raise DeckError("line %d: invalid payload (%s)" % (lineno, exc)) from exc


def read_deck(text: str) -> SolverInput:
    """Parse deck text into a ``SolverInput``."""
    records = []
    for lineno, raw in enumerate(text.splitlines(), 1):
        line = raw.strip()
        if line and not line.startswith("#"):
            records.append((lineno, line))
    if not records or records[0][1].split()[0] != DECK_TAG:
        raise DeckError("missing '%s %d' version tag" % (DECK_TAG, DECK_VERSION))
    parts = records[0][1].split()
    if parts[1:] != [str(DECK_VERSION)]:
        raise DeckError("unsupported deck version %r (expected %d)"
                        % (" ".join(parts[1:]), DECK_VERSION))

    mode = None
    ctrl = {}
    sections = {"MATERIAL": None, "SHEET": None, "BLANK": None}
    lists = {"TOOL": [], "STEP": [], "DRAWBEAD": []}
    names = {f.name for f in fields(SolverControls)} - {"mode"}
    for lineno, line in records[1:]:
        key, _, rest = line.partition(" ")
        rest = rest.strip()
        if key == "ANALYSIS":
            try:
                mode = SolverMode[rest]
            except KeyError:
                raise DeckError("line %d: unknown analysis %r" % (lineno, rest)) from None
        elif key == "CONTROL":
            name, _, payload = rest.partition(" ")
            if name not in names:
                raise DeckError("line %d: unknown control %r" % (lineno, name))
            ctrl[name] = _loads(payload, lineno)
        elif key in sections:
            sections[key] = _loads(rest, lineno)
        elif key in lists:
            lists[key].append(_loads(rest, lineno))
        else:
            raise DeckError("line %d: unknown keyword %r" % (lineno, key))
    if mode is None:
        raise DeckError("missing ANALYSIS line")
    for name, value in sections.items():
        if value is None:
            raise DeckError("missing %s section" % name)
    return SolverInput(
        material=sections["MATERIAL"], sheet=sections["SHEET"],
        blank=sections["BLANK"], tools=lists["TOOL"], steps=lists["STEP"],
        drawbeads=lists["DRAWBEAD"],
        controls=SolverControls(mode=mode, **ctrl))
