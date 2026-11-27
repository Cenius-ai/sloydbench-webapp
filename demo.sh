#!/usr/bin/env bash
# Non-interactive end-to-end demo of SloydBench.
# Runs against a throwaway $SLOYD directory so your own store is never touched.
set -euo pipefail
cd "$(dirname "$0")"

PYTHON_BIN="${PYTHON_BIN:-python3}"
DEMO_HOME="$(mktemp -d)"
trap 'rm -rf "$DEMO_HOME"' EXIT
export SLOYD="$DEMO_HOME/store"

sloyd() { "$PYTHON_BIN" sloydbench.py "$@"; }
step() { printf '\n=== %s ===\n' "$1"; }

step "help: commands, examples and exit codes"
sloyd --help

step "species: ten built-in shrinkage presets"
sloyd species

step "species import: merge a yard override document"
sloyd species import examples/my_species.json
sloyd species

step "shrinkage: 40 mm green oak from 30% to 12% MC"
sloyd shrinkage --species "Oak (European)" --thickness 40 --width 210 --from-mc 30 --to-mc 12

step "shrinkage: the same board over a narrower interval (24% to 12% MC)"
sloyd shrinkage --species "Oak (European)" --thickness 40 --width 210 --from-mc 24 --to-mc 12

step "shrinkage: the imported Hazel preset"
sloyd shrinkage --species "Hazel (Common)" --thickness 50

step "joints: the reference table"
sloyd joints

step "joints: an alias resolves to one record"
sloyd joints "M&T"

step "joints: substring search"
sloyd joints --q wedge

step "log add: three projects"
sloyd log add --title "Green oak bench seat" \
  --species "Oak (European)" --joints "M&T" --joints "Drawbored dowel joint" \
  --thickness 40 --width 210 --length 900 --start-date 2024-05-01 \
  --notes "Riven from the gate oak; pegged while still wet."
sloyd log add --title "Hazel hurdle panel" \
  --species "Hazel (Common)" --joints "half lap" --joints "scarf joint" \
  --thickness 18 --width 140 --length 1200 --start-date 2024-05-08 \
  --notes "Four hurdles for the allotment edge."
sloyd log add --title "Ash saw-stool" \
  --species "Ash (White)" --joints "bridle joint" --joints "wedged tenon" \
  --thickness 35 --width 90 --length 620 --start-date 2024-04-19 \
  --notes "Third try at the splayed legs."

step "log list"
sloyd log list

step "log show: every joint with its one-line description"
sloyd log show L-0001

step "log status: advance a project"
sloyd log status L-0002 done

step "log list --status done"
sloyd log list --status done

step "log list --json (machine readable)"
sloyd log list --json

step "log rm: delete without the prompt"
sloyd log rm L-0003 --yes

step "species reset: drop the overrides again"
sloyd species reset --yes

printf '\n=== demo complete (nothing was written outside %s) ===\n' "$DEMO_HOME"
