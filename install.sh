#!/usr/bin/env bash
# SloydBench install: project-level only, no system packages, NO network access.
# The tool is standard-library-only, so this install downloads nothing: pip runs
# with --no-index (never reaches an index) and --no-build-isolation (the
# setuptools already on the machine does the editable build). Installs, checks,
# then EXITS - it never starts anything in the background.
set -euo pipefail
cd "$(dirname "$0")"

PYTHON_BIN="${PYTHON_BIN:-python3}"

echo "SloydBench install"
echo "  interpreter: $("$PYTHON_BIN" --version 2>&1)"

# setuptools is a prerequisite (listed in INSTALL.md), not something this script fetches.
if ! "$PYTHON_BIN" -c "import setuptools" >/dev/null 2>&1; then
    echo "error: setuptools is missing; install it with your OS package manager and re-run" >&2
    exit 1
fi

# Offline editable install: puts the `sloydbench` console script on PATH without
# contacting any package index and without pulling in dependencies (there are none).
"$PYTHON_BIN" -m pip install --quiet --no-index --no-build-isolation --no-deps -e .

# Cheap self-check: a broken environment fails here, not at first use.
"$PYTHON_BIN" -c "import sloydbench; print('  sloydbench', sloydbench.VERSION, 'imported cleanly')"

# The test runner is already on most machines; nothing is downloaded to get it.
if "$PYTHON_BIN" -c "import pytest" >/dev/null 2>&1; then
    echo "  test runner: pytest available"
else
    echo "  test runner: not installed (python3 -m unittest -q needs nothing extra)"
fi

echo
echo "Setup complete (nothing downloaded, nothing started)."
echo "  Try it:   sloydbench --help"
echo "  Demo:     bash demo.sh"
echo "  Tests:    python3 -m unittest -q"
