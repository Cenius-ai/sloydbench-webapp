#!/usr/bin/env python3
"""SloydBench - green woodworking project log, joint reference and shrinkage maths.

A single-file, standard-library-only command line tool for green woodworkers:

  log        project entries (add / list / show / status / rm) in a local JSON store
  joints     the joint reference table with alias-aware lookup and --q search
  species    built-in shrinkage presets plus a user override file
  shrinkage  convert green dimensions across a moisture interval

Design direction (committed; see DESIGN.md): terminal-dark surface, system
monospace, compact density, one accent used only for structure, aligned columns
and rule lines as the shape language. The tool ships no colour, so the accent
lives here as a token for any non-CSS consumer:

  accent_hex    #b1632f
  accent_oklch  oklch(0.58 0.12 52)
  surface       terminal dark
  type          monospace
  density       compact

Data lives in the $SLOYD directory ($SLOYDBENCH_HOME is accepted as an alias;
default ~/.sloydbench) in logs.json and species_override.json. Every write is temp-file + os.replace with the previous
contents kept at <name>.bak. Exit codes: 0 ok, 2 usage/validation, 3 unknown
name or missing record, 4 corrupt/unreadable/unwritable data.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
import unicodedata
from datetime import date, datetime, timezone
from pathlib import Path
from collections.abc import Iterable, Sequence
from typing import Any

PROGRAM = "sloydbench"
VERSION = "1.0.0"

#: Moisture content at fibre saturation; the published totals are green->oven-dry.
FSP_MC = 30.0
STORE_VERSION = 1

EXIT_OK = 0
EXIT_USAGE = 2
EXIT_NOT_FOUND = 3
EXIT_DATA = 4

STATUSES = ("planned", "in_progress", "done", "abandoned")
AXES = ("tangential", "radial", "longitudinal")
DIMENSIONS = ("thickness", "width", "length")
DIMENSION_KEYS = {
    "thickness": "thickness_mm",
    "width": "width_mm",
    "length": "length_mm",
}
LOG_ACTIONS = ("add", "list", "show", "status", "rm")
TITLE_MAX_LEN = 80
MC_MIN = 0.0
MC_MAX = 100.0
SUGGEST_LIMIT = 3
SUGGEST_CUTOFF = 0.6

DESIGN_TOKENS = {
    "accent_hex": "#b1632f",
    "accent_oklch": "oklch(0.58 0.12 52)",
    "surface": "terminal dark",
    "type": "monospace",
    "density": "compact",
    "signature": "aligned columns, rule separators, one accent for primary status",
}

# --------------------------------------------------------------------------
# Built-in reference tables (module constants: a fresh install needs no files)
# --------------------------------------------------------------------------

BUILTIN_JOINTS: tuple[dict[str, Any], ...] = (
    {
        "name": "Mortise and tenon",
        "aliases": ["m and t", "mortice and tenon", "mortise tenon", "tenon"],
        "category": "Framing",
        "grain": "cross-grain",
        "use": "Joining a rail to a leg or a stretcher to a post in frames, stools and benches.",
        "strength": "high",
        "difficulty": "intermediate",
        "green_suitability": (
            "Tightens as it dries; draw-bore the peg and the joint will not loosen "
            "as the leg seasons."
        ),
        "description": (
            "A shouldered tenon housed in a mortise that resists both racking and pull-out."
        ),
    },
    {
        "name": "Wedged through tenon",
        "aliases": ["through tenon", "wedged tenon", "wedge tenon"],
        "category": "Framing",
        "grain": "cross-grain",
        "use": "Showing off a joint through a leg or stile while locking it against withdrawal.",
        "strength": "high",
        "difficulty": "advanced",
        "green_suitability": (
            "The wedge drives home as the mortise shrinks, so cut it now and wedge it "
            "again after a season."
        ),
        "description": (
            "A tenon that passes right through and is split by a wedge so it cannot pull back."
        ),
    },
    {
        "name": "Tusk tenon",
        "aliases": ["tusked tenon", "knock down tenon", "knockdown tenon"],
        "category": "Knock-down",
        "grain": "cross-grain",
        "use": (
            "Building a trestle table or bench that comes apart for transport, "
            "drawn tight by a wedge."
        ),
        "strength": "high",
        "difficulty": "advanced",
        "green_suitability": (
            "Season the tusk and the tenon dry so the wedge pulls tight rather than "
            "crushing green fibres."
        ),
        "description": (
            "A through tenon with a loose cross-ways tusk drawn tight by a wedge, "
            "made to knock down."
        ),
    },
    {
        "name": "Dovetail",
        "aliases": ["dovetails", "through dovetail", "lap dovetail"],
        "category": "Carcase",
        "grain": "cross-grain",
        "use": "Corner joints in chests, boxes and drawer sides where pull-out must be resisted.",
        "strength": "high",
        "difficulty": "advanced",
        "green_suitability": (
            "Green timber telegraphs the fit; cut a shade tight and let the pins close as it dries."
        ),
        "description": (
            "Flared pins that lock into tails so the corner resists being pulled "
            "apart along the grain."
        ),
    },
    {
        "name": "Housed dado",
        "aliases": ["dado", "housing", "housed joint", "housed dado joint"],
        "category": "Carcase",
        "grain": "cross-grain",
        "use": "Seating a shelf or divider into a carcase side so it cannot sag or slide.",
        "strength": "moderate",
        "difficulty": "beginner",
        "green_suitability": (
            "Cut the housing wide enough to allow for the shelf shrinking across its width."
        ),
        "description": (
            "A groove across the grain that takes a shelf panel and carries its load into the sides."
        ),
    },
    {
        "name": "Half-lap",
        "aliases": ["half lap", "halflap", "lap joint", "cross lap"],
        "category": "Framing",
        "grain": "long-grain",
        "use": "Crossing two members flat where a full tenon will not fit, as in a saw-horse.",
        "strength": "moderate",
        "difficulty": "beginner",
        "green_suitability": (
            "Shrinkage closes the shoulders; peg it or the halves will slide once the timber dries."
        ),
        "description": (
            "Two members cut away by half and laid into one another so their faces finish flush."
        ),
    },
    {
        "name": "Bridle joint",
        "aliases": ["bridle", "open mortise and tenon", "slip joint"],
        "category": "Framing",
        "grain": "cross-grain",
        "use": "Joining a leg to a rail where the joint will be seen, as on a ladder-back chair.",
        "strength": "moderate",
        "difficulty": "beginner",
        "green_suitability": (
            "Dries and grips eagerly; peg the cheeks to stop the stile splitting at the shoulder."
        ),
        "description": (
            "An open mortise that takes a slotted tenon, the exposed cousin of the mortise and tenon."
        ),
    },
    {
        "name": "Scarf joint",
        "aliases": ["scarf", "splice", "lengthening joint"],
        "category": "Lengthening",
        "grain": "long-grain",
        "use": "Lengthening a riven pole, gate bar or boat spar from two shorter pieces.",
        "strength": "low",
        "difficulty": "advanced",
        "green_suitability": (
            "Lengthwise shrinkage is small, so a well-fitted scarf stays put but needs "
            "pegging or lashing."
        ),
        "description": (
            "Two ends cut on a long taper and joined end to end to make one longer member."
        ),
    },
    {
        "name": "Rubbed edge joint",
        "aliases": ["rubbed joint", "rubbed edge", "edge joint", "glue joint"],
        "category": "Edge",
        "grain": "long-grain",
        "use": "Gluing two boards edge to edge for a seat or a table top.",
        "strength": "moderate",
        "difficulty": "beginner",
        "green_suitability": (
            "Only for near-dry stock; green boards will cup and part at the glue line as they season."
        ),
        "description": (
            "Trued edges rubbed together with glue until the squeeze film alone holds the pair."
        ),
    },
    {
        "name": "Drawbored dowel joint",
        "aliases": ["drawbore", "draw bore", "pegged joint", "dowel joint", "peg joint"],
        "category": "Edge",
        "grain": "long-grain",
        "use": "Pegging a green frame shut with tapered oak pins driven through offset holes.",
        "strength": "high",
        "difficulty": "intermediate",
        "green_suitability": (
            "The peg is riven dry oak; it swells in the green member and stays put for decades."
        ),
        "description": (
            "Offset holes drilled so a tapered peg drags the joint tight as it is driven home."
        ),
    },
)

BUILTIN_SPECIES: tuple[dict[str, Any], ...] = (
    {
        "name": "Oak (European)",
        "tangential": 10.2,
        "radial": 5.0,
        "longitudinal": 0.4,
        "note": "Ring-porous and strong; rives well green, expect wide movement across the grain.",
        "source": "European trade figures, rounded",
    },
    {
        "name": "Oak (Red, American)",
        "tangential": 8.9,
        "radial": 4.2,
        "longitudinal": 0.3,
        "note": "Dries faster than white oak; allow extra clearance in wide panels.",
        "source": "USDA Wood Handbook 2010, Table 4-3",
    },
    {
        "name": "Ash (White)",
        "tangential": 7.9,
        "radial": 4.0,
        "longitudinal": 0.3,
        "note": "Tough and springy; the classic green-wood handle and chair spindle timber.",
        "source": "USDA Wood Handbook 2010, Table 4-3",
    },
    {
        "name": "Maple (Hard)",
        "tangential": 9.9,
        "radial": 4.8,
        "longitudinal": 0.4,
        "note": "Dense and fine textured; saws green sweetly but moves noticeably across the width.",
        "source": "USDA Wood Handbook 2010, Table 4-3",
    },
    {
        "name": "Walnut (Black)",
        "tangential": 7.8,
        "radial": 5.5,
        "longitudinal": 0.3,
        "note": "Small tangential-to-radial spread, so it stays flat; darkens as it seasons.",
        "source": "USDA Wood Handbook 2010, Table 4-3",
    },
    {
        "name": "Beech (American)",
        "tangential": 11.9,
        "radial": 5.5,
        "longitudinal": 0.3,
        "note": "The most movement of the ten; ideal for turnings that are allowed to shrink.",
        "source": "USDA Wood Handbook 2010, Table 4-3",
    },
    {
        "name": "Cherry (Black)",
        "tangential": 7.1,
        "radial": 3.7,
        "longitudinal": 0.2,
        "note": "Calm and forgiving; a good first species for a green seat or a small box.",
        "source": "USDA Wood Handbook 2010, Table 4-3",
    },
    {
        "name": "Elm (American)",
        "tangential": 9.5,
        "radial": 4.2,
        "longitudinal": 0.3,
        "note": "Interlocked grain resists splitting; rives fuzzy while it is still wet.",
        "source": "USDA Wood Handbook 2010, Table 4-3",
    },
    {
        "name": "Birch (Yellow)",
        "tangential": 8.6,
        "radial": 5.8,
        "longitudinal": 0.3,
        "note": "Cheap and plentiful; seasons fast and will check if left lying in the round.",
        "source": "USDA Wood Handbook 2010, Table 4-3",
    },
    {
        "name": "Sweet chestnut (European)",
        "tangential": 7.0,
        "radial": 3.9,
        "longitudinal": 0.3,
        "note": "Coppice staple for stakes and rails; softer than oak and moves less.",
        "source": "European trade figures, rounded",
    },
)

# --------------------------------------------------------------------------
# Errors and the single output contract
# --------------------------------------------------------------------------


class SloydError(Exception):
    """The only error path in the tool: one message, one exit code, one next step."""

    def __init__(
        self,
        code: str,
        message: str,
        exit_code: int,
        next_step: str,
        context: dict[str, Any] | None = None,
    ) -> None:
        cleaned = message.strip().rstrip(".")
        super().__init__(cleaned)
        self.code = code
        self.message = cleaned
        self.exit_code = exit_code
        self.next_step = next_step.strip().rstrip(".")
        self.context = context or {}

    @property
    def sentence(self) -> str:
        terminator = "" if self.message.endswith(("?", "!")) else "."
        return f"{self.message}{terminator} Next: {self.next_step}"

    def as_json(self, command: str) -> dict[str, Any]:
        return {
            "ok": False,
            "command": command,
            "error": {
                "code": self.code,
                "message": self.sentence,
                "exit_code": self.exit_code,
                "context": self.context,
            },
        }


_COMMAND = ["sloydbench"]


def set_command(name: str) -> None:
    _COMMAND[0] = name


def current_command() -> str:
    return _COMMAND[0]


def usage_error(
    message: str,
    next_step: str,
    code: str = "USAGE",
    context: dict[str, Any] | None = None,
) -> SloydError:
    return SloydError(code, message, EXIT_USAGE, next_step, context)


def not_found_error(
    message: str,
    next_step: str,
    code: str = "NOT_FOUND",
    context: dict[str, Any] | None = None,
) -> SloydError:
    return SloydError(code, message, EXIT_NOT_FOUND, next_step, context)


def data_error(
    message: str,
    next_step: str,
    code: str = "CORRUPT_DATA",
    context: dict[str, Any] | None = None,
) -> SloydError:
    return SloydError(code, message, EXIT_DATA, next_step, context)


# --------------------------------------------------------------------------
# Small helpers: canonicalisation, suggestions, time, tables
# --------------------------------------------------------------------------

_SEPARATOR_CHARS = re.compile(r"[.\-_/,]")


def canonical_key(value: str) -> str:
    """NFKC, ampersand -> 'and', punctuation -> space, casefold, collapse whitespace."""
    text = unicodedata.normalize("NFKC", value or "")
    text = text.replace("&", " and ")
    text = _SEPARATOR_CHARS.sub(" ", text)
    text = text.casefold()
    return " ".join(text.split())


def _suggestions(query: str, candidates: Iterable[tuple[str, str]]) -> list[str]:
    """Up to three display names close to *query*; candidates are (key, display)."""
    import difflib  # lazy: typo recovery is a rare path, importing it always is not free

    lookup: dict[str, list[str]] = {}
    for key, display in candidates:
        bucket = lookup.setdefault(canonical_key(key), [])
        if display not in bucket:
            bucket.append(display)
    matches = difflib.get_close_matches(
        canonical_key(query), list(lookup), n=SUGGEST_LIMIT * 2, cutoff=SUGGEST_CUTOFF
    )
    ordered: list[str] = []
    for key in matches:
        for display in lookup[key]:
            if display not in ordered:
                ordered.append(display)
    return ordered[:SUGGEST_LIMIT]


def utc_now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def local_today() -> str:
    return date.today().isoformat()


def as_percent(value: float) -> str:
    return f"{value:.2f}"


def as_mm(value: float) -> str:
    return f"{value:.2f}"


def round_number(value: float) -> float:
    return round(float(value), 3)


def emit_json(payload: dict[str, Any]) -> None:
    sys.stdout.write(json.dumps(payload, indent=2, ensure_ascii=True) + "\n")


def render_table(
    headers: Sequence[str],
    rows: Sequence[Sequence[str]],
    aligns: str | None = None,
) -> list[str]:
    """Aligned columns with a dashed rule: the tool's committed shape language."""
    if not rows:
        return []
    justify = aligns or ("<" * len(headers))
    widths = [len(header) for header in headers]
    for row in rows:
        for index, cell in enumerate(row):
            widths[index] = max(widths[index], len(cell))

    def line(cells: Sequence[str]) -> str:
        parts = []
        for index, cell in enumerate(cells):
            if index < len(justify) and justify[index] == ">":
                parts.append(cell.rjust(widths[index]))
            else:
                parts.append(cell.ljust(widths[index]))
        return "  ".join(parts).rstrip()

    out = [line(headers), "  ".join("-" * width for width in widths)]
    out.extend(line(row) for row in rows)
    return out

# --------------------------------------------------------------------------
# Joint lookup (alias aware; one normaliser for the table and the log)
# --------------------------------------------------------------------------

JOINTS: tuple[dict[str, Any], ...] = BUILTIN_JOINTS

JOINT_BY_KEY: dict[str, dict[str, Any]] = {}
JOINT_SUGGESTION_KEYS: list[tuple[str, str]] = []
for _joint in JOINTS:
    JOINT_BY_KEY[canonical_key(_joint["name"])] = _joint
    JOINT_SUGGESTION_KEYS.append((_joint["name"], _joint["name"]))
    for _alias in _joint["aliases"]:
        JOINT_BY_KEY[canonical_key(_alias)] = _joint
        JOINT_SUGGESTION_KEYS.append((_alias, _joint["name"]))


def lookup_joint(value: str) -> dict[str, Any] | None:
    return JOINT_BY_KEY.get(canonical_key(value))


def suggest_joints(value: str) -> list[str]:
    return _suggestions(value, JOINT_SUGGESTION_KEYS)


def unknown_joint_error(value: str, exit_code: int = EXIT_USAGE) -> SloydError:
    suggestions = suggest_joints(value)
    if suggestions:
        message = f'unknown joint "{value}"; did you mean {", ".join(suggestions)}?'
    else:
        message = f'unknown joint "{value}"'
    next_step = "run 'sloydbench joints' to see the ten names and their aliases"
    context = {"query": value, "suggestions": suggestions}
    if exit_code == EXIT_NOT_FOUND:
        return not_found_error(message, next_step, "UNKNOWN_JOINT", context)
    return usage_error(message, next_step, "UNKNOWN_JOINT", context)


def resolve_joint_names(values: Iterable[str]) -> list[str]:
    """Canonical joint names in the order given, duplicates removed."""
    names: list[str] = []
    seen: set[str] = set()
    for raw in values:
        for piece in str(raw).split(","):
            label = piece.strip()
            if not label:
                continue
            joint = lookup_joint(label)
            if joint is None:
                raise unknown_joint_error(label, EXIT_USAGE)
            key = canonical_key(joint["name"])
            if key in seen:
                continue
            seen.add(key)
            names.append(joint["name"])
    return names


# --------------------------------------------------------------------------
# Species presets: builtin table, override document, merged view
# --------------------------------------------------------------------------


def species_key(name: str) -> str:
    return (name or "").strip().casefold()


def short_species_name(name: str) -> str:
    return name.split(" (", 1)[0].strip()


def merged_species(overrides: Sequence[dict[str, Any]]) -> list[dict[str, Any]]:
    """Builtin rows first; an override replaces a builtin in place, new rows are appended."""
    merged: list[dict[str, Any]] = [
        {**row, "origin": "builtin"} for row in BUILTIN_SPECIES
    ]
    position = {species_key(row["name"]): index for index, row in enumerate(merged)}
    for row in overrides:
        replacement = {
            "name": row["name"],
            "tangential": row["tangential"],
            "radial": row["radial"],
            "longitudinal": row["longitudinal"],
            "note": row["note"],
            "source": row["source"],
            "origin": "override",
        }
        key = species_key(row["name"])
        if key in position:
            merged[position[key]] = replacement
        else:
            position[key] = len(merged)
            merged.append(replacement)
    return merged


def species_catalog() -> list[dict[str, Any]]:
    return merged_species(load_species_overrides())


def find_species(catalog: Sequence[dict[str, Any]], name: str) -> dict[str, Any] | None:
    wanted = species_key(name)
    for row in catalog:
        if species_key(row["name"]) == wanted:
            return row
    return None


def unknown_species_error(value: str, catalog: Sequence[dict[str, Any]]) -> SloydError:
    candidates: list[tuple[str, str]] = []
    for row in catalog:
        candidates.append((row["name"], row["name"]))
        short = short_species_name(row["name"])
        if short:
            candidates.append((short, row["name"]))
    suggestions = _suggestions(value, candidates)
    if suggestions:
        message = f'unknown species "{value}"; did you mean {", ".join(suggestions)}?'
    else:
        message = f'unknown species "{value}"'
    return not_found_error(
        message,
        "run 'sloydbench species' to see the preset names",
        "UNKNOWN_SPECIES",
        {"query": value, "suggestions": suggestions},
    )


# --------------------------------------------------------------------------
# Shrinkage maths: one linear model over the moisture interval, clamped at FSP
# --------------------------------------------------------------------------


def clamp_mc(value: float) -> float:
    return min(max(value, MC_MIN), FSP_MC)


def interval_span(from_mc: float, to_mc: float) -> float:
    """Moisture points covered by the interval, clamped to 0..FSP."""
    return clamp_mc(from_mc) - clamp_mc(to_mc)


def shrink_percent(total_pct: float, from_mc: float, to_mc: float) -> float:
    """Linear share of the published green->oven-dry total across the interval."""
    return total_pct * interval_span(from_mc, to_mc) / FSP_MC


def shrinkage_rows(
    species_row: dict[str, Any],
    dimensions: dict[str, float],
    from_mc: float,
    to_mc: float,
) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for dimension in DIMENSIONS:
        if dimension not in dimensions:
            continue
        green_mm = dimensions[dimension]
        for axis in AXES:
            total_pct = float(species_row[axis])
            percent = shrink_percent(total_pct, from_mc, to_mc)
            dried_mm = green_mm - green_mm * percent / 100.0
            rows.append(
                {
                    "dimension": dimension,
                    "green_mm": round_number(green_mm),
                    "axis": axis,
                    "total_pct": round_number(total_pct),
                    "shrink_pct": round_number(percent),
                    "dried_mm": round_number(dried_mm),
                    "change_mm": round_number(dried_mm - green_mm),
                }
            )
    return rows

# --------------------------------------------------------------------------
# Storage: paths, corrupt-file handling, atomic writes with .bak rotation
# --------------------------------------------------------------------------


STORE_ENV_VARS = ("SLOYD", "SLOYDBENCH_HOME")


def home_path() -> Path:
    """The $SLOYD directory: $SLOYD, then the $SLOYDBENCH_HOME alias, then ~/.sloydbench."""
    for variable in STORE_ENV_VARS:
        configured = os.environ.get(variable, "").strip()
        if configured:
            return Path(configured).expanduser()
    return Path.home() / ".sloydbench"


def logs_path() -> Path:
    return home_path() / "logs.json"


def override_path() -> Path:
    return home_path() / "species_override.json"


def backup_path(path: Path) -> Path:
    return path.with_name(path.name + ".bak")


def _read_text(path: Path) -> str | None:
    """Read a store file; None when absent. Corrupt or unreadable files raise exit 4."""
    bak = backup_path(path)
    try:
        raw = path.read_bytes()
    except FileNotFoundError:
        return None
    except OSError as exc:
        raise data_error(
            f"cannot read {path} ({exc.strerror or exc.__class__.__name__})",
            f"check the file permissions, or restore {bak} over it",
            "UNREADABLE_DATA",
            {"path": str(path), "backup": str(bak)},
        ) from exc
    try:
        return raw.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise data_error(
            f"{path} is not valid UTF-8 ({exc.reason} at byte {exc.start})",
            f"restore {bak} over it, or delete it to start a fresh store",
            "CORRUPT_DATA",
            {"path": str(path), "offset": exc.start, "backup": str(bak)},
        ) from exc


def _parse_json(path: Path, text: str) -> Any:
    bak = backup_path(path)
    try:
        return json.loads(text)
    except json.JSONDecodeError as exc:
        raise data_error(
            f"{path} is not valid JSON at line {exc.lineno} column {exc.colno} ({exc.msg})",
            f"fix that line, or restore {bak} over it",
            "CORRUPT_DATA",
            {
                "path": str(path),
                "line": exc.lineno,
                "column": exc.colno,
                "backup": str(bak),
            },
        ) from exc


def _shape_error(path: Path, detail: str) -> SloydError:
    bak = backup_path(path)
    return data_error(
        f"{path} has an unexpected shape: {detail}",
        f"restore {bak} over it, or delete it to start a fresh store",
        "CORRUPT_DATA",
        {"path": str(path), "backup": str(bak)},
    )


def load_logs() -> dict[str, Any]:
    path = logs_path()
    text = _read_text(path)
    if text is None:
        return {"version": STORE_VERSION, "entries": [], "last_id": ""}
    document = _parse_json(path, text)
    if not isinstance(document, dict):
        raise _shape_error(path, "the top level is not an object")
    if document.get("version") != STORE_VERSION:
        raise _shape_error(path, f"version {document.get('version')!r} is not {STORE_VERSION}")
    entries = document.get("entries")
    if not isinstance(entries, list):
        raise _shape_error(path, "'entries' is missing or is not an array")
    for entry in entries:
        if not isinstance(entry, dict) or "id" not in entry or "title" not in entry:
            raise _shape_error(path, "an entry is missing its id or title")
    last_id = document.get("last_id")
    return {
        "version": STORE_VERSION,
        "entries": entries,
        "last_id": last_id if isinstance(last_id, str) else "",
    }


def load_override_document() -> dict[str, Any]:
    path = override_path()
    text = _read_text(path)
    if text is None:
        return {"version": STORE_VERSION, "updated_at": "", "species": []}
    document = _parse_json(path, text)
    if not isinstance(document, dict):
        raise _shape_error(path, "the top level is not an object")
    if document.get("version") != STORE_VERSION:
        raise _shape_error(path, f"version {document.get('version')!r} is not {STORE_VERSION}")
    species = document.get("species")
    if not isinstance(species, list):
        raise _shape_error(path, "'species' is missing or is not an array")
    cleaned: list[dict[str, Any]] = []
    for row in species:
        if not isinstance(row, dict):
            raise _shape_error(path, "a species row is not an object")
        try:
            cleaned.append(normalise_species_row(row, "species", len(cleaned)))
        except SloydError as exc:
            raise _shape_error(path, exc.message) from exc
    return {
        "version": STORE_VERSION,
        "updated_at": str(document.get("updated_at") or ""),
        "species": cleaned,
    }


def load_species_overrides() -> list[dict[str, Any]]:
    return load_override_document()["species"]


def _write_bytes_atomic(path: Path, payload: bytes) -> None:
    import tempfile  # lazy: only a mutating command needs a temp file

    directory = path.parent
    try:
        directory.mkdir(parents=True, exist_ok=True)
    except OSError as exc:
        raise data_error(
            f"cannot create the data directory {directory} ({exc.strerror})",
            f"check the permissions on {directory.parent}, or set SLOYDBENCH_HOME elsewhere",
            "WRITE_FAILED",
            {"path": str(directory)},
        ) from exc

    handle_fd, temp_name = tempfile.mkstemp(
        prefix=path.name + ".", suffix=".tmp", dir=str(directory)
    )
    try:
        with os.fdopen(handle_fd, "wb") as handle:
            handle.write(payload)
            handle.flush()
            os.fsync(handle.fileno())
        if path.exists():
            _rotate_backup(path, directory)
        os.replace(temp_name, path)
    except OSError as exc:
        raise data_error(
            f"cannot write {path} ({exc.strerror or exc.__class__.__name__})",
            f"check the permissions on {directory} and re-run",
            "WRITE_FAILED",
            {"path": str(path)},
        ) from exc
    finally:
        if os.path.exists(temp_name):
            try:
                os.unlink(temp_name)
            except OSError:
                pass


def _rotate_backup(path: Path, directory: Path) -> None:
    """Copy the current file to <name>.bak through a temp file, so .bak is never partial."""
    import tempfile  # lazy: see _write_bytes_atomic

    previous = path.read_bytes()
    bak = backup_path(path)
    handle_fd, temp_name = tempfile.mkstemp(
        prefix=bak.name + ".", suffix=".tmp", dir=str(directory)
    )
    try:
        with os.fdopen(handle_fd, "wb") as handle:
            handle.write(previous)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temp_name, bak)
    finally:
        if os.path.exists(temp_name):
            try:
                os.unlink(temp_name)
            except OSError:
                pass


def dump_document(document: dict[str, Any]) -> bytes:
    return (json.dumps(document, indent=2, ensure_ascii=True) + "\n").encode("utf-8")


def save_logs(document: dict[str, Any]) -> None:
    _write_bytes_atomic(logs_path(), dump_document(document))


def save_overrides(species_rows: Sequence[dict[str, Any]]) -> None:
    document = {
        "version": STORE_VERSION,
        "updated_at": utc_now(),
        "species": [
            {
                "name": row["name"],
                "tangential": row["tangential"],
                "radial": row["radial"],
                "longitudinal": row["longitudinal"],
                "note": row["note"],
                "source": row["source"],
            }
            for row in species_rows
        ],
    }
    _write_bytes_atomic(override_path(), dump_document(document))


# --------------------------------------------------------------------------
# Entry helpers
# --------------------------------------------------------------------------

_ENTRY_ID = re.compile(r"^[Ll]-?0*(\d+)$")


def normalise_entry_id(value: str) -> str:
    match = _ENTRY_ID.match((value or "").strip())
    if not match:
        raise usage_error(
            f'"{value}" is not a project id (they look like L-0001)',
            "run 'sloydbench log list' to see the ids",
        )
    return f"L-{int(match.group(1)):04d}"


def next_entry_id(entries: Sequence[dict[str, Any]], last_id: str = "") -> str:
    """max(issued ids) + 1, so a deleted id is never handed out again."""
    highest = 0
    candidates = [str(entry.get("id", "")) for entry in entries] + [str(last_id)]
    for candidate in candidates:
        match = re.fullmatch(r"L-(\d+)", candidate)
        if match:
            highest = max(highest, int(match.group(1)))
    return f"L-{highest + 1:04d}"


def find_entry(entries: Sequence[dict[str, Any]], entry_id: str) -> dict[str, Any] | None:
    for entry in entries:
        if entry.get("id") == entry_id:
            return entry
    return None


def entry_json(entry: dict[str, Any]) -> dict[str, Any]:
    """The documented LogEntry key order."""
    dimensions = entry.get("green_dimensions") or {}
    return {
        "id": entry["id"],
        "title": entry["title"],
        "species": entry["species"],
        "joints": list(entry.get("joints") or []),
        "green_dimensions": {
            "thickness_mm": dimensions.get("thickness_mm"),
            "width_mm": dimensions.get("width_mm"),
            "length_mm": dimensions.get("length_mm"),
        },
        "start_date": entry.get("start_date", ""),
        "status": entry.get("status", "planned"),
        "notes": entry.get("notes", ""),
        "created_at": entry.get("created_at", ""),
        "updated_at": entry.get("updated_at", ""),
    }


def joint_detail(entry: dict[str, Any]) -> list[dict[str, Any]]:
    details: list[dict[str, Any]] = []
    for name in entry.get("joints") or []:
        joint = lookup_joint(name)
        details.append(
            {
                "name": name,
                "description": joint["description"] if joint else "",
                "category": joint["category"] if joint else "",
                "grain": joint["grain"] if joint else "",
            }
        )
    return details


def format_dimensions(dimensions: dict[str, Any]) -> str:
    parts = []
    for dimension in DIMENSIONS:
        value = dimensions.get(DIMENSION_KEYS[dimension])
        if value is None:
            parts.append(f"{dimension} -")
        else:
            parts.append(f"{dimension} {as_mm(value)} mm")
    return "  ".join(parts)


def render_entry(entry: dict[str, Any], with_joint_detail: bool) -> list[str]:
    lines = [
        ("id", entry["id"]),
        ("title", entry["title"]),
        ("species", entry["species"]),
        ("status", entry.get("status", "planned")),
        ("start_date", entry.get("start_date", "")),
        ("created_at", entry.get("created_at", "")),
        ("updated_at", entry.get("updated_at", "")),
        ("green dims", format_dimensions(entry.get("green_dimensions") or {})),
        ("notes", entry.get("notes") or "(no notes)"),
    ]
    width = max(len(label) for label, _ in lines)
    out = [f"{label.ljust(width)}  {value}" for label, value in lines]
    joints = entry.get("joints") or []
    if not joints:
        out.append(f"{'joints'.ljust(width)}  (none recorded)")
        return out
    out.append(f"{'joints'.ljust(width)}  {len(joints)}")
    for name in joints:
        out.append(f"  {name}")
        if with_joint_detail:
            joint = lookup_joint(name)
            description = joint["description"] if joint else "(no longer in the joint table)"
            out.append(f"    {description}")
    return out

# --------------------------------------------------------------------------
# Validation helpers (each failure is one line naming the field and a fix)
# --------------------------------------------------------------------------


def require_title(value: str | None) -> str:
    title = (value or "").strip()
    if not title:
        raise usage_error(
            "log add needs --title",
            're-run with --title, e.g. --title "Bench seat"',
            "VALIDATION",
            {"field": "title"},
        )
    if len(title) > TITLE_MAX_LEN:
        raise usage_error(
            f"title is {len(title)} characters; the limit is {TITLE_MAX_LEN}",
            "shorten the title and re-run",
            "VALIDATION",
            {"field": "title", "max_length": TITLE_MAX_LEN},
        )
    return title


def require_species(value: str | None, catalog: Sequence[dict[str, Any]]) -> str:
    if not (value or "").strip():
        raise usage_error(
            "log add needs --species",
            're-run with --species, e.g. --species "Oak (European)"',
            "VALIDATION",
            {"field": "species"},
        )
    row = find_species(catalog, value.strip())
    if row is None:
        error = unknown_species_error(value.strip(), catalog)
        raise usage_error(error.message, error.next_step, error.code, error.context)
    return row["name"]


def parse_start_date(value: str | None) -> str:
    if value is None or not str(value).strip():
        return local_today()
    text = str(value).strip()
    try:
        parsed = date.fromisoformat(text)
    except ValueError as exc:
        raise usage_error(
            f'--start-date "{text}" is not an ISO date (YYYY-MM-DD)',
            "re-run with --start-date 2024-05-01",
            "VALIDATION",
            {"field": "start_date"},
        ) from exc
    return parsed.isoformat()


def positive_dimension(value: float | None, dimension: str) -> float | None:
    if value is None:
        return None
    if value <= 0:
        raise usage_error(
            f"--{dimension} must be greater than 0 (got {value:g})",
            f"re-run with a positive --{dimension} in millimetres",
            "VALIDATION",
            {"field": dimension},
        )
    return float(value)


def require_status(value: str | None) -> str:
    text = (value or "").strip()
    if text not in STATUSES:
        raise usage_error(
            f'"{text}" is not a status',
            "use one of " + ", ".join(STATUSES),
            "VALIDATION",
            {"field": "status", "allowed": list(STATUSES)},
        )
    return text


def validate_moisture(value: float, flag: str) -> float:
    if value < MC_MIN or value > MC_MAX:
        raise usage_error(
            f"--{flag} {value:g} is outside 0 to 100 percent moisture content",
            f"re-run with --{flag} between 0 and 100",
            "VALIDATION",
            {"field": flag, "min": MC_MIN, "max": MC_MAX},
        )
    return float(value)


def confirm(prompt: str, assume_yes: bool, json_mode: bool) -> bool:
    """Never prompt when --yes or --json is given, and never block on a non-TTY."""
    if assume_yes:
        return True
    if json_mode:
        raise usage_error(
            "refusing to change stored data without --yes in --json mode",
            "re-run with --yes",
            "CONFIRMATION_REQUIRED",
        )
    if not sys.stdin.isatty():
        return False
    sys.stderr.write(f"{prompt} [y/N] ")
    sys.stderr.flush()
    answer = sys.stdin.readline().strip().casefold()
    return answer in ("y", "yes")


def normalise_species_row(row: dict[str, Any], where: str, index: int) -> dict[str, Any]:
    """Validate one species row, raising an exit-2 error that names the bad field."""
    label = f"{where}[{index}]"
    name = row.get("name")
    if not isinstance(name, str) or not name.strip():
        raise usage_error(
            f"{label}.name must be a non-empty string",
            f"add a name to {label} and re-run the import",
            "VALIDATION",
            {"field": f"{label}.name"},
        )
    numbers: dict[str, float] = {}
    for field in AXES:
        value = row.get(field)
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            raise usage_error(
                f"{label}.{field} must be a number (total shrinkage percent)",
                f"give {field} a positive number, e.g. 8.4",
                "VALIDATION",
                {"field": f"{label}.{field}"},
            )
        if value <= 0 or value > MC_MAX:
            raise usage_error(
                f"{label}.{field} must be greater than 0 and at most 100 (got {value:g})",
                f"give {field} a positive percentage, e.g. 8.4",
                "VALIDATION",
                {"field": f"{label}.{field}"},
            )
        numbers[field] = round_number(float(value))
    note = row.get("note", "")
    if note is None:
        note = ""
    if not isinstance(note, str):
        raise usage_error(
            f"{label}.note must be a string",
            "quote the note text and re-run the import",
            "VALIDATION",
            {"field": f"{label}.note"},
        )
    source = row.get("source", "") or "User override"
    if not isinstance(source, str):
        raise usage_error(
            f"{label}.source must be a string",
            "quote the source text and re-run the import",
            "VALIDATION",
            {"field": f"{label}.source"},
        )
    return {
        "name": name.strip(),
        "tangential": numbers["tangential"],
        "radial": numbers["radial"],
        "longitudinal": numbers["longitudinal"],
        "note": note.strip(),
        "source": source.strip() or "User override",
    }


def validate_import_document(raw: Any) -> list[dict[str, Any]]:
    if isinstance(raw, list):
        collection: Any = raw
    elif isinstance(raw, dict):
        version = raw.get("version", STORE_VERSION)
        if version != STORE_VERSION:
            raise usage_error(
                f"override document version {version!r} is not {STORE_VERSION}",
                f"set \"version\": {STORE_VERSION} and re-run the import",
                "VALIDATION",
                {"field": "version"},
            )
        collection = raw.get("species")
        if collection is None:
            raise usage_error(
                "override document has no 'species' array",
                'wrap the rows in {"version": 1, "species": [...]} and re-run the import',
                "VALIDATION",
                {"field": "species"},
            )
    else:
        raise usage_error(
            "override document must be an object or an array",
            'wrap the rows in {"version": 1, "species": [...]} and re-run the import',
            "VALIDATION",
            {"field": "document"},
        )
    if not isinstance(collection, list):
        raise usage_error(
            "'species' must be an array of rows",
            'make "species" an array and re-run the import',
            "VALIDATION",
            {"field": "species"},
        )
    rows: list[dict[str, Any]] = []
    for index, row in enumerate(collection):
        if not isinstance(row, dict):
            raise usage_error(
                f"species[{index}] is not an object",
                "give each row name, tangential, radial and longitudinal and re-run the import",
                "VALIDATION",
                {"field": f"species[{index}]"},
            )
        rows.append(normalise_species_row(row, "species", index))
    if not rows:
        raise usage_error(
            "override document contains no species rows",
            "add at least one row and re-run the import",
            "VALIDATION",
            {"field": "species"},
        )
    return rows

# --------------------------------------------------------------------------
# Commands: log
# --------------------------------------------------------------------------


def cmd_log(args: argparse.Namespace) -> int:
    action = (args.action or "").strip()
    if not action:
        sys.stdout.write(build_log_parser().format_help())
        return EXIT_OK
    handlers = {
        "add": ("log add", cmd_log_add),
        "list": ("log list", cmd_log_list),
        "show": ("log show", cmd_log_show),
        "status": ("log status", cmd_log_status),
        "rm": ("log rm", cmd_log_rm),
    }
    if action in handlers:
        name, handler = handlers[action]
        set_command(name)
        return handler(args)
    suggestions = _suggestions(action, [(name, name) for name in LOG_ACTIONS])
    if suggestions:
        message = f'unknown log subcommand "{action}"; did you mean {", ".join(suggestions)}?'
    else:
        message = f'unknown log subcommand "{action}"'
    raise usage_error(
        message,
        "use one of " + ", ".join(LOG_ACTIONS),
        "USAGE",
        {"query": action, "suggestions": suggestions},
    )


def _log_arguments(args: argparse.Namespace, expected: int, usage: str) -> list[str]:
    extra = [value for value in (args.rest or []) if value is not None]
    if len(extra) < expected:
        raise usage_error(
            f"missing argument(s): {usage}",
            f"re-run as: sloydbench {usage}",
        )
    if len(extra) > expected:
        raise usage_error(
            f'unexpected argument "{extra[expected]}"',
            f"re-run as: sloydbench {usage}",
        )
    return extra


def cmd_log_add(args: argparse.Namespace) -> int:
    catalog = species_catalog()
    document = load_logs()
    entries = document["entries"]

    title = require_title(args.title)
    species_name = require_species(args.species, catalog)
    joint_names = resolve_joint_names(args.joints or [])
    dimensions = {
        DIMENSION_KEYS[dimension]: positive_dimension(getattr(args, dimension), dimension)
        for dimension in DIMENSIONS
    }
    start_date = parse_start_date(args.start_date)
    stamp = utc_now()

    entry = {
        "id": next_entry_id(entries, document.get("last_id", "")),
        "title": title,
        "species": species_name,
        "joints": joint_names,
        "green_dimensions": dimensions,
        "start_date": start_date,
        "status": "planned",
        "notes": (args.notes or "").strip(),
        "created_at": stamp,
        "updated_at": stamp,
    }
    entries.append(entry)
    document["last_id"] = entry["id"]
    save_logs(document)

    if args.json:
        emit_json(
            {
                "ok": True,
                "command": "log add",
                "action": "created",
                "entry": entry_json(entry),
                "joint_details": joint_detail(entry),
            }
        )
        return EXIT_OK
    sys.stdout.write(f"created {entry['id']}\n")
    sys.stdout.write("\n".join(render_entry(entry, with_joint_detail=False)) + "\n")
    return EXIT_OK


def cmd_log_list(args: argparse.Namespace) -> int:
    document = load_logs()
    entries = document["entries"]
    status_filter = None
    if args.status_filter is not None:
        status_filter = require_status(args.status_filter)
    rows = [entry for entry in entries if status_filter in (None, entry.get("status"))]
    rows.sort(key=lambda entry: str(entry.get("id", "")))

    if not rows:
        if status_filter is None:
            hint = (
                "No projects yet. Add one with: sloydbench log add --title Bench "
                '--species "Oak (European)" --joints "Mortise and tenon"'
            )
        else:
            hint = (
                f"no projects with status {status_filter}; "
                + f"{len(entries)} project(s) in the log"
            )
    else:
        hint = f"{len(rows)} project(s) listed in id order"
        if status_filter is not None:
            hint = f"{len(rows)} project(s) with status {status_filter}"

    if args.json:
        emit_json(
            {
                "ok": True,
                "command": "log list",
                "count": len(rows),
                "entries": [
                    {
                        "id": entry.get("id", ""),
                        "title": entry.get("title", ""),
                        "species": entry.get("species", ""),
                        "status": entry.get("status", ""),
                        "joint_count": len(entry.get("joints") or []),
                        "start_date": entry.get("start_date", ""),
                        "updated_at": entry.get("updated_at", ""),
                    }
                    for entry in rows
                ],
                "hint": hint,
            }
        )
        return EXIT_OK

    if not rows:
        if status_filter is None:
            sys.stdout.write(hint + "\n")
        else:
            sys.stdout.write(f"No projects with status {status_filter}.\n")
            sys.stdout.write(
                f"Next: run 'sloydbench log list' to see all {len(entries)} project(s).\n"
            )
        return EXIT_OK

    table_rows = [
        [
            entry.get("id", ""),
            entry.get("title", ""),
            entry.get("species", ""),
            entry.get("status", ""),
            str(len(entry.get("joints") or [])),
        ]
        for entry in rows
    ]
    lines = render_table(
        ["id", "title", "species", "status", "joints"], table_rows, "<<<<>"
    )
    sys.stdout.write("\n".join(lines) + "\n")
    filter_note = f" with status {status_filter}" if status_filter else ""
    sys.stdout.write(f"{len(rows)} project(s){filter_note}.\n")
    return EXIT_OK


def cmd_log_show(args: argparse.Namespace) -> int:
    (raw_id,) = _log_arguments(args, 1, "log show L-0001")
    entry_id = normalise_entry_id(raw_id)
    document = load_logs()
    entry = find_entry(document["entries"], entry_id)
    if entry is None:
        raise not_found_error(
            f"no project with id {entry_id}",
            "run 'sloydbench log list' to see the ids",
        )
    if args.json:
        emit_json(
            {
                "ok": True,
                "command": "log show",
                "entry": entry_json(entry),
                "joint_details": joint_detail(entry),
            }
        )
        return EXIT_OK
    sys.stdout.write("\n".join(render_entry(entry, with_joint_detail=True)) + "\n")
    return EXIT_OK


def cmd_log_status(args: argparse.Namespace) -> int:
    entry_id_raw, status_raw = _log_arguments(args, 2, "log status L-0001 done")
    entry_id = normalise_entry_id(entry_id_raw)
    new_status = require_status(status_raw)
    document = load_logs()
    entry = find_entry(document["entries"], entry_id)
    if entry is None:
        raise not_found_error(
            f"no project with id {entry_id}",
            "run 'sloydbench log list' to see the ids",
        )
    previous = entry.get("status", "planned")
    if previous == new_status:
        if args.json:
            emit_json(
                {
                    "ok": True,
                    "command": "log status",
                    "action": "unchanged",
                    "id": entry_id,
                    "previous_status": previous,
                    "status": previous,
                    "updated_at": entry.get("updated_at", ""),
                    "entry": entry_json(entry),
                }
            )
            return EXIT_OK
        sys.stdout.write(f"{entry_id} is already {previous}; nothing changed.\n")
        return EXIT_OK

    entry["status"] = new_status
    entry["updated_at"] = utc_now()
    save_logs(document)

    if args.json:
        emit_json(
            {
                "ok": True,
                "command": "log status",
                "action": "status_changed",
                "id": entry_id,
                "previous_status": previous,
                "status": new_status,
                "updated_at": entry["updated_at"],
                "entry": entry_json(entry),
            }
        )
        return EXIT_OK
    sys.stdout.write(
        f"{entry_id} {previous} -> {new_status} (updated_at {entry['updated_at']})\n"
    )
    return EXIT_OK


def cmd_log_rm(args: argparse.Namespace) -> int:
    (raw_id,) = _log_arguments(args, 1, "log rm L-0001 --yes")
    entry_id = normalise_entry_id(raw_id)
    document = load_logs()
    entry = find_entry(document["entries"], entry_id)
    if entry is None:
        raise not_found_error(
            f"no project with id {entry_id}",
            "run 'sloydbench log list' to see the ids",
        )
    title = entry.get("title", "")
    if not confirm(f"Delete {entry_id} {title}?", args.yes, args.json):
        if args.json:
            emit_json(
                {
                    "ok": True,
                    "command": "log rm",
                    "action": "cancelled",
                    "id": entry_id,
                    "title": title,
                    "remaining": len(document["entries"]),
                }
            )
            return EXIT_OK
        sys.stdout.write("Cancelled. Nothing deleted.\n")
        sys.stdout.write("Next: re-run with --yes to delete without a prompt.\n")
        return EXIT_OK

    document["entries"] = [item for item in document["entries"] if item.get("id") != entry_id]
    save_logs(document)
    remaining = len(document["entries"])
    if args.json:
        emit_json(
            {
                "ok": True,
                "command": "log rm",
                "action": "deleted",
                "id": entry_id,
                "title": title,
                "remaining": remaining,
            }
        )
        return EXIT_OK
    tail = f"{remaining} project(s) remain." if remaining else "No projects remain."
    sys.stdout.write(f"Deleted {entry_id} {title}. {tail}\n")
    return EXIT_OK


# --------------------------------------------------------------------------
# Commands: joints
# --------------------------------------------------------------------------


def joint_json(joint: dict[str, Any]) -> dict[str, Any]:
    return {
        "name": joint["name"],
        "aliases": list(joint["aliases"]),
        "category": joint["category"],
        "grain": joint["grain"],
        "use": joint["use"],
        "strength": joint["strength"],
        "difficulty": joint["difficulty"],
        "green_suitability": joint["green_suitability"],
        "description": joint["description"],
    }


def joint_table_lines(joints: Sequence[dict[str, Any]]) -> list[str]:
    rows = [
        [
            joint["name"],
            joint["category"],
            joint["grain"],
            joint["strength"],
            joint["difficulty"],
        ]
        for joint in joints
    ]
    lines = render_table(["name", "category", "grain", "strength", "difficulty"], rows)
    out: list[str] = [lines[0], lines[1]]
    for index, joint in enumerate(joints):
        out.append(lines[2 + index])
        out.append(f"  green   {joint['green_suitability']}")
        out.append(f"  about   {joint['description']}")
        if index != len(joints) - 1:
            out.append("")
    return out


def cmd_joints(args: argparse.Namespace) -> int:
    set_command("joints")
    query = (args.q or "").strip()
    if args.name and query:
        raise usage_error(
            "give either a joint name or --q, not both",
            're-run with just one, e.g. sloydbench joints --q "wedge"',
        )
    if args.name:
        joint = lookup_joint(args.name)
        if joint is None:
            raise unknown_joint_error(args.name, EXIT_NOT_FOUND)
        if args.json:
            emit_json({"ok": True, "command": "joints", "joint": joint_json(joint)})
            return EXIT_OK
        rows = [
            ("name", joint["name"]),
            ("aliases", "; ".join(joint["aliases"]) or "(none)"),
            ("category", joint["category"]),
            ("grain", joint["grain"]),
            ("strength", joint["strength"]),
            ("difficulty", joint["difficulty"]),
            ("use", joint["use"]),
            ("green suitability", joint["green_suitability"]),
            ("description", joint["description"]),
        ]
        width = max(len(label) for label, _ in rows)
        sys.stdout.write(
            "\n".join(f"{label.ljust(width)}  {value}" for label, value in rows) + "\n"
        )
        return EXIT_OK

    if query:
        needle = query.casefold()
        selected = [
            joint
            for joint in JOINTS
            if needle in joint["name"].casefold()
            or any(needle in alias.casefold() for alias in joint["aliases"])
            or needle in joint["use"].casefold()
        ]
    else:
        selected = list(JOINTS)

    if not selected:
        hint = f'No joints match "{query}". Run sloydbench joints to see all {len(JOINTS)}.'
        if args.json:
            emit_json(
                {
                    "ok": True,
                    "command": "joints",
                    "count": 0,
                    "joints": [],
                    "hint": hint,
                }
            )
            return EXIT_OK
        sys.stdout.write(hint + "\n")
        return EXIT_OK

    if args.json:
        hint = (
            f'{len(selected)} joints match "{query}"'
            if query
            else f"all {len(selected)} joints"
        )
        emit_json(
            {
                "ok": True,
                "command": "joints",
                "count": len(selected),
                "joints": [joint_json(joint) for joint in selected],
                "hint": hint,
            }
        )
        return EXIT_OK

    if query:
        sys.stdout.write(f'{len(selected)} joints match "{query}".\n\n')
    sys.stdout.write("\n".join(joint_table_lines(selected)) + "\n")
    if not query:
        sys.stdout.write(f"\n{len(selected)} joints.\n")
    return EXIT_OK

# --------------------------------------------------------------------------
# Commands: species
# --------------------------------------------------------------------------


def cmd_species(args: argparse.Namespace) -> int:
    action = (args.action or "").strip()
    if not action:
        set_command("species")
        return cmd_species_list(args)
    if action == "import":
        set_command("species import")
        return cmd_species_import(args)
    if action == "reset":
        set_command("species reset")
        return cmd_species_reset(args)
    suggestions = _suggestions(action, [("import", "import"), ("reset", "reset")])
    message = f'unknown species subcommand "{action}"'
    if suggestions:
        message = message + "; did you mean " + ", ".join(suggestions) + "?"
    raise usage_error(
        message,
        "use 'species' to list, 'species import FILE' or 'species reset --yes'",
        "USAGE",
        {"query": action, "suggestions": suggestions},
    )


def cmd_species_list(args: argparse.Namespace) -> int:
    catalog = species_catalog()
    overrides = sum(1 for row in catalog if row["origin"] == "override")
    if not catalog:
        hint = "No species presets available."
        if args.json:
            emit_json(
                {
                    "ok": True,
                    "command": "species",
                    "count": 0,
                    "species": [],
                    "hint": hint,
                }
            )
            return EXIT_OK
        sys.stdout.write(hint + "\n")
        return EXIT_OK

    if args.json:
        emit_json(
            {
                "ok": True,
                "command": "species",
                "count": len(catalog),
                "species": [
                    {
                        "name": row["name"],
                        "tangential": row["tangential"],
                        "radial": row["radial"],
                        "longitudinal": row["longitudinal"],
                        "note": row["note"],
                        "source": row["source"],
                        "origin": row["origin"],
                    }
                    for row in catalog
                ],
                "hint": f"{len(catalog)} species presets ({overrides} override)",
            }
        )
        return EXIT_OK

    rows = [
        [
            row["name"],
            as_percent(row["tangential"]),
            as_percent(row["radial"]),
            as_percent(row["longitudinal"]),
            row["origin"],
            row["source"],
        ]
        for row in catalog
    ]
    lines = render_table(
        ["name", "T %", "R %", "L %", "origin", "source"], rows, "<>>><<"
    )
    out = [lines[0], lines[1]]
    for index, row in enumerate(catalog):
        out.append(lines[2 + index])
        out.append(f"  note  {row['note'] or '(no note)'}")
    sys.stdout.write("\n".join(out) + "\n")
    sys.stdout.write(
        f"\n{len(catalog)} species presets "
        f"({len(catalog) - overrides} builtin, {overrides} override).\n"
    )
    return EXIT_OK


def cmd_species_import(args: argparse.Namespace) -> int:
    source = (args.path or "").strip()
    if not source:
        raise usage_error(
            "species import needs a file path",
            "re-run as: sloydbench species import my_species.json",
        )
    path = Path(source).expanduser()
    if not path.exists():
        raise usage_error(
            f"cannot read {source} (no such file)",
            "check the path and re-run, e.g. sloydbench species import my_species.json",
            "VALIDATION",
            {"path": source},
        )
    try:
        text = path.read_text(encoding="utf-8")
    except UnicodeDecodeError as exc:
        raise usage_error(
            f"{source} is not valid UTF-8 (byte {exc.start})",
            "save the document as UTF-8 and re-run the import",
            "VALIDATION",
            {"path": source},
        ) from exc
    except OSError as exc:
        raise usage_error(
            f"cannot read {source} ({exc.strerror or exc.__class__.__name__})",
            "check the permissions on that file and re-run the import",
            "VALIDATION",
            {"path": source},
        ) from exc
    try:
        raw = json.loads(text)
    except json.JSONDecodeError as exc:
        raise usage_error(
            f"{source} is not valid JSON at line {exc.lineno} column {exc.colno} ({exc.msg})",
            "fix that line and re-run the import",
            "VALIDATION",
            {"path": source, "line": exc.lineno, "column": exc.colno},
        ) from exc

    incoming = validate_import_document(raw)
    existing = load_species_overrides()
    builtin_names = {species_key(row["name"]) for row in BUILTIN_SPECIES}
    merged: list[dict[str, Any]] = list(existing)
    position = {species_key(row["name"]): index for index, row in enumerate(merged)}
    added = 0
    replaced = 0
    for row in incoming:
        key = species_key(row["name"])
        if key in position:
            merged[position[key]] = row
            replaced += 1
        else:
            position[key] = len(merged)
            merged.append(row)
            if key in builtin_names:
                replaced += 1
            else:
                added += 1
    save_overrides(merged)

    if args.json:
        emit_json(
            {
                "ok": True,
                "command": "species import",
                "action": "imported",
                "file": str(path),
                "added": added,
                "replaced": replaced,
                "total": len(merged),
            }
        )
        return EXIT_OK
    sys.stdout.write(
        f"Imported {len(incoming)} species from {source}: "
        f"{added} added, {replaced} replaced, {len(merged)} override(s) stored.\n"
    )
    sys.stdout.write("Next: run 'sloydbench species' to see the merged table.\n")
    return EXIT_OK


def cmd_species_reset(args: argparse.Namespace) -> int:
    existing = load_species_overrides()
    if not existing:
        hint = "No overrides to remove."
        if args.json:
            emit_json(
                {
                    "ok": True,
                    "command": "species reset",
                    "action": "unchanged",
                    "removed": 0,
                    "total": len(BUILTIN_SPECIES),
                    "hint": hint,
                }
            )
            return EXIT_OK
        sys.stdout.write(hint + "\n")
        return EXIT_OK
    if not confirm(f"Remove {len(existing)} species override(s)?", args.yes, args.json):
        if args.json:
            emit_json(
                {
                    "ok": True,
                    "command": "species reset",
                    "action": "cancelled",
                    "removed": 0,
                    "total": len(existing),
                }
            )
            return EXIT_OK
        sys.stdout.write("Cancelled. Nothing removed.\n")
        sys.stdout.write("Next: re-run with --yes to clear the overrides.\n")
        return EXIT_OK
    save_overrides([])
    if args.json:
        emit_json(
            {
                "ok": True,
                "command": "species reset",
                "action": "reset",
                "removed": len(existing),
                "total": len(BUILTIN_SPECIES),
            }
        )
        return EXIT_OK
    sys.stdout.write(
        f"Removed {len(existing)} override(s). "
        f"{len(BUILTIN_SPECIES)} builtin presets remain.\n"
    )
    return EXIT_OK


# --------------------------------------------------------------------------
# Commands: shrinkage
# --------------------------------------------------------------------------


def cmd_shrinkage(args: argparse.Namespace) -> int:
    set_command("shrinkage")
    catalog = species_catalog()
    if not (args.species or "").strip():
        raise usage_error(
            "shrinkage needs --species NAME",
            're-run with --species, e.g. --species "Oak (European)" --thickness 40',
        )
    species_row = find_species(catalog, args.species.strip())
    if species_row is None:
        raise unknown_species_error(args.species.strip(), catalog)

    dimensions: dict[str, float] = {}
    for dimension in DIMENSIONS:
        value = positive_dimension(getattr(args, dimension), dimension)
        if value is not None:
            dimensions[dimension] = value
    if not dimensions:
        raise usage_error(
            "give at least one of --thickness, --width, --length",
            "re-run with a green dimension in millimetres, e.g. --thickness 40",
            "VALIDATION",
            {"fields": list(DIMENSIONS)},
        )

    from_mc = validate_moisture(args.from_mc, "from-mc")
    to_mc = validate_moisture(args.to_mc, "to-mc")
    rows = shrinkage_rows(species_row, dimensions, from_mc, to_mc)
    delta = interval_span(from_mc, to_mc)

    if args.json:
        if delta < 0:
            hint = "negative change_mm means the piece swells at the higher moisture content"
        elif delta == 0:
            hint = "from_mc and to_mc are equal, so nothing moves"
        else:
            hint = f"{len(rows)} rows across {delta:g} moisture points"
        emit_json(
            {
                "ok": True,
                "command": "shrinkage",
                "species": species_row["name"],
                "from_mc": round_number(from_mc),
                "to_mc": round_number(to_mc),
                "delta_mc": round_number(delta),
                "fsp_mc": FSP_MC,
                "count": len(rows),
                "rows": rows,
                "hint": hint,
            }
        )
        return EXIT_OK

    header = [
        ("species", species_row["name"]),
        ("from_mc", f"{from_mc:g}"),
        ("to_mc", f"{to_mc:g}"),
        ("delta_mc", f"{delta:g}"),
        ("fibre sat.", f"{FSP_MC:g}"),
    ]
    width = max(len(label) for label, _ in header)
    out = [f"{label.ljust(width)}  {value}" for label, value in header]
    if delta < 0:
        out.append(
            "note: --to-mc is above --from-mc, so the figures show swelling (negative shrink)."
        )
    elif delta == 0:
        out.append("note: --from-mc and --to-mc are equal, so nothing moves.")
    out.append("")
    table_rows = [
        [
            row["dimension"],
            row["axis"],
            as_percent(row["total_pct"]),
            as_percent(row["shrink_pct"]),
            as_mm(row["green_mm"]),
            as_mm(row["dried_mm"]),
            as_mm(row["change_mm"]),
        ]
        for row in rows
    ]
    headers = [
        "dimension",
        "axis",
        "total %",
        "shrink %",
        "green mm",
        "dried mm",
        "change mm",
    ]
    out.extend(render_table(headers, table_rows, "<<>>>>>"))
    sys.stdout.write("\n".join(out) + "\n")
    return EXIT_OK

# --------------------------------------------------------------------------
# Argparse plumbing: every parse failure becomes one stderr line, help epilogs
# carry one example per subcommand
# --------------------------------------------------------------------------


def _tidy_message(message: str) -> str:
    text = " ".join(message.split())
    if text.startswith("the following arguments are required:"):
        missing = text.split(":", 1)[1].strip()
        return f"missing required argument(s): {missing}"
    if text.startswith("unrecognized arguments:"):
        return "unrecognized argument(s):" + text.split(":", 1)[1]
    return text


class SloydArgumentParser(argparse.ArgumentParser):
    """Argparse that never prints a usage block: it raises one SloydError instead."""

    def error(self, message: str) -> None:  # type: ignore[override]
        raise usage_error(
            _tidy_message(message), f"run '{self.prog} --help' for the flags"
        )

    def exit(self, status: int = 0, message: str | None = None) -> None:  # type: ignore[override]
        if message:
            raise usage_error(
                _tidy_message(message), f"run '{self.prog} --help' for the flags"
            )
        raise SystemExit(status)


LOG_EPILOG = """\
subcommands
  add     create an entry from --title, --species, --joints, dimensions, --start-date
  list    print id, title, species, status and joint count (--status to filter)
  show    print one entry with a one-line description for every stored joint
  status  move an entry: planned | in_progress | done | abandoned
  rm      delete an entry (asks first; add --yes to skip the prompt)

examples
  sloydbench log add --title "Bench seat" --species "Oak (European)" --joints "M&T" --thickness 40
  sloydbench log list
  sloydbench log list --status in_progress --json
  sloydbench log show L-0001
  sloydbench log status L-0001 done
  sloydbench log rm L-0001 --yes
"""

JOINTS_EPILOG = """\
examples
  sloydbench joints
  sloydbench joints "M&T"
  sloydbench joints --q wedge
  sloydbench joints dovetail --json
"""

SPECIES_EPILOG = """\
subcommands
  (none)          list every builtin row merged with the override file
  import FILE     validate and merge a {"version": 1, "species": [...]} document
  reset           remove every override (asks first; add --yes to skip the prompt)

examples
  sloydbench species
  sloydbench species import examples/my_species.json
  sloydbench species reset --yes
  sloydbench species --json
"""

SHRINKAGE_EPILOG = """\
examples
  sloydbench shrinkage --species "Oak (European)" --thickness 40
  sloydbench shrinkage --species "Oak (European)" --thickness 40 --width 210 --from-mc 30 --to-mc 12
  sloydbench shrinkage --species "Beech (American)" --width 300 --from-mc 24 --to-mc 12 --json
"""


def build_log_parser() -> SloydArgumentParser:
    parser = SloydArgumentParser(
        prog="sloydbench log",
        description="Green woodworking project log.",
        epilog=LOG_EPILOG,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument("action", nargs="?", metavar="SUBCOMMAND", help="add | list | show | status | rm")
    parser.add_argument("rest", nargs="*", metavar="ARG", help="<id>, or <id> <status> for status")
    parser.add_argument("--title", metavar="TEXT", help="project title, 1 to 80 characters")
    parser.add_argument("--species", metavar="NAME", help='species preset, e.g. "Oak (European)"')
    parser.add_argument(
        "--joints",
        metavar="NAME",
        action="append",
        default=[],
        help="joint name or alias; repeatable, comma-separated values allowed",
    )
    parser.add_argument("--thickness", type=float, metavar="MM", help="green thickness in millimetres")
    parser.add_argument("--width", type=float, metavar="MM", help="green width in millimetres")
    parser.add_argument("--length", type=float, metavar="MM", help="green length in millimetres")
    parser.add_argument("--start-date", metavar="YYYY-MM-DD", help="defaults to today")
    parser.add_argument("--notes", metavar="TEXT", default="", help="free text")
    parser.add_argument(
        "--status",
        dest="status_filter",
        metavar="STATUS",
        help="log list filter: planned | in_progress | done | abandoned",
    )
    parser.add_argument("--yes", action="store_true", help="skip the confirmation prompt")
    parser.add_argument("--json", action="store_true", help="emit one JSON object on stdout")
    return parser


def build_joints_parser() -> SloydArgumentParser:
    parser = SloydArgumentParser(
        prog="sloydbench joints",
        description="Joint reference table with alias-aware lookup.",
        epilog=JOINTS_EPILOG,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument("name", nargs="?", metavar="NAME", help="a joint name or alias, e.g. M&T")
    parser.add_argument("--q", metavar="TEXT", help="substring search over name, aliases and use")
    parser.add_argument("--json", action="store_true", help="emit one JSON object on stdout")
    return parser


def build_species_parser() -> SloydArgumentParser:
    parser = SloydArgumentParser(
        prog="sloydbench species",
        description="Built-in species shrinkage presets plus the override file.",
        epilog=SPECIES_EPILOG,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument(
        "action", nargs="?", metavar="SUBCOMMAND", help="import FILE | reset (omit to list)"
    )
    parser.add_argument("path", nargs="?", metavar="FILE", help="override document for import")
    parser.add_argument("--yes", action="store_true", help="skip the confirmation prompt")
    parser.add_argument("--json", action="store_true", help="emit one JSON object on stdout")
    return parser


def build_shrinkage_parser() -> SloydArgumentParser:
    parser = SloydArgumentParser(
        prog="sloydbench shrinkage",
        description="Convert green dimensions to dried sizes across a moisture interval.",
        epilog=SHRINKAGE_EPILOG,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument("--species", metavar="NAME", help='species preset, e.g. "Oak (European)"')
    parser.add_argument("--thickness", type=float, metavar="MM", help="green thickness in millimetres")
    parser.add_argument("--width", type=float, metavar="MM", help="green width in millimetres")
    parser.add_argument("--length", type=float, metavar="MM", help="green length in millimetres")
    parser.add_argument("--from-mc", type=float, default=FSP_MC, metavar="PCT", help="starting moisture content (default 30)")
    parser.add_argument("--to-mc", type=float, default=12.0, metavar="PCT", help="target moisture content (default 12)")
    parser.add_argument("--json", action="store_true", help="emit one JSON object on stdout")
    return parser


COMMAND_PARSERS = {
    "log": build_log_parser,
    "joints": build_joints_parser,
    "species": build_species_parser,
    "shrinkage": build_shrinkage_parser,
}

COMMAND_HANDLERS = {
    "log": cmd_log,
    "joints": cmd_joints,
    "species": cmd_species,
    "shrinkage": cmd_shrinkage,
}

TOP_HELP = f"""\
{PROGRAM} {VERSION} - green woodworking project log, joint reference and shrinkage maths

usage
  sloydbench <command> [options]
  sloydbench log <add|list|show|status|rm> [options]

commands
  log add        create a project entry
  log list       list entries (--status planned|in_progress|done|abandoned)
  log show       print one entry with a description for every joint
  log status     move an entry between planned, in_progress, done, abandoned
  log rm         delete an entry (asks first; --yes to skip the prompt)
  joints         print the joint reference table (--q <text> to search)
  joints NAME    resolve one joint by name or alias, e.g. M&T
  species        list builtin and override species presets
  species import merge a species override document
  species reset  remove every override (asks first; --yes to skip the prompt)
  shrinkage      convert green dimensions to dried sizes across a moisture interval

common options
  --json         one JSON object on stdout, first two keys ok and command
  --yes          skip the confirmation prompt on rm and species reset
  -h, --help     help for the command
  --version      print the version

examples
  sloydbench log add --title "Bench seat" --species "Oak (European)" --joints "M&T" --thickness 40
  sloydbench log list
  sloydbench log show L-0001
  sloydbench log status L-0001 done
  sloydbench log rm L-0001 --yes
  sloydbench joints
  sloydbench joints "M&T"
  sloydbench joints --q wedge
  sloydbench species
  sloydbench species import examples/my_species.json
  sloydbench species reset --yes
  sloydbench shrinkage --species "Oak (European)" --thickness 40 --from-mc 30 --to-mc 12

exit codes
  0  ok
  2  usage or validation error
  3  unknown name or missing record
  4  corrupt, unreadable or unwritable data file

data
  $SLOYD (alias $SLOYDBENCH_HOME; default ~/.sloydbench) holds logs.json and
  species_override.json; the previous contents of each file are kept at <name>.bak
"""


def cmd_help(arguments: Sequence[str]) -> int:
    if not arguments:
        sys.stdout.write(TOP_HELP)
        return EXIT_OK
    target = arguments[0].strip()
    if target in COMMAND_PARSERS:
        sys.stdout.write(COMMAND_PARSERS[target]().format_help())
        return EXIT_OK
    suggestions = _suggestions(target, [(name, name) for name in COMMAND_PARSERS])
    message = f'unknown command "{target}"'
    if suggestions:
        message = message + "; did you mean " + ", ".join(suggestions) + "?"
    raise usage_error(
        message,
        "run 'sloydbench --help' for the command list",
        "USAGE",
        {"query": target, "suggestions": suggestions},
    )


def dispatch(arguments: Sequence[str]) -> int:
    if not arguments:
        sys.stdout.write(TOP_HELP)
        return EXIT_OK
    head = arguments[0]
    if head in ("-h", "--help"):
        sys.stdout.write(TOP_HELP)
        return EXIT_OK
    if head == "help":
        return cmd_help(arguments[1:])
    if head in ("--version", "-V"):
        sys.stdout.write(f"{PROGRAM} {VERSION}\n")
        return EXIT_OK
    if head.startswith("-"):
        raise usage_error(
            f'unknown option "{head}"',
            "run 'sloydbench --help' for the command list",
        )
    if head not in COMMAND_PARSERS:
        suggestions = _suggestions(head, [(name, name) for name in COMMAND_PARSERS])
        message = f'unknown command "{head}"'
        if suggestions:
            message = message + "; did you mean " + ", ".join(suggestions) + "?"
        raise usage_error(
            message,
            "run 'sloydbench --help' for the command list",
            "USAGE",
            {"query": head, "suggestions": suggestions},
        )
    parsed = COMMAND_PARSERS[head]().parse_args(list(arguments[1:]))
    return COMMAND_HANDLERS[head](parsed)


def report_failure(error: SloydError, json_mode: bool) -> int:
    if json_mode:
        emit_json(error.as_json(current_command()))
    sys.stderr.write(f"error: {error.sentence}\n")
    return error.exit_code


def main(argv: Sequence[str] | None = None) -> int:
    arguments = list(sys.argv[1:] if argv is None else argv)
    json_mode = "--json" in arguments
    try:
        return dispatch(arguments)
    except SloydError as error:
        return report_failure(error, json_mode)
    except SystemExit as exit_request:
        code = exit_request.code
        return int(code) if isinstance(code, int) else EXIT_OK
    except OSError as error:
        failure = data_error(
            f"unexpected I/O failure ({error.strerror or error.__class__.__name__})",
            "re-run the command; if it repeats, check the data directory permissions",
            "WRITE_FAILED",
        )
        return report_failure(failure, json_mode)
    except Exception as error:  # noqa: BLE001 - fail closed, never dump a traceback
        failure = data_error(
            f"unexpected failure ({error.__class__.__name__}: {error})",
            "re-run the command; if it repeats, report it with the command line",
            "INTERNAL_ERROR",
        )
        return report_failure(failure, json_mode)


if __name__ == "__main__":
    sys.exit(main())
