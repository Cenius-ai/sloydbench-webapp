# Installing SloydBench

SloydBench is a single Python file plus a test suite. It has no runtime
dependencies, no database, no service and no network access.

## Prerequisites

| Requirement | Notes |
| --- | --- |
| Python 3.9 or newer | Verified on CPython 3.11. `python3 --version` to check. |
| pip + setuptools | Ship with CPython; used only to put the `sloydbench` command on PATH. |
| A writable home directory | The store lives in `$SLOYD` (default `~/.sloydbench`). |

Nothing else is required: no compiler, no system packages, no service manager, and no
network access. Do **not** run `sudo`, `apt-get`, `apk`, `yum` or `brew` for this tool -
there is nothing to install at system level.

## 1. Install the project (dependencies, then exit)

```bash
bash install.sh
```

What it does, in order:

1. checks that `setuptools` is importable (a prerequisite, never downloaded)
2. `python3 -m pip install --no-index --no-build-isolation --no-deps -e .` - an **offline**
   editable install of this project; `--no-index` means pip never contacts a package
   index, `--no-deps` is honest because there are no dependencies, and
   `--no-build-isolation` builds with the setuptools already on the machine
3. an import self-check so a broken environment fails here, not at first use
4. a note on whether `pytest` happens to be present (nothing is downloaded to get it)

It is idempotent and safe to re-run. It **exits**; it never starts a server, a daemon or
a background process. Network access is never required, at install time or at run time:
the test runner is optional (`python3 -m unittest -q` needs nothing) and is pinned in
`requirements-dev.txt` for anyone who wants it.

If you prefer not to install anything at all:

```bash
python3 sloydbench.py --help
```

works from a fresh clone with no install step.

## 2. There is no migrate or seed step

SloydBench has no database and no seed command:

* The ten joint records and the ten species presets are module-level constants inside
  `sloydbench.py`, so the reference tables work on a machine with zero data files.
* `logs.json` and `species_override.json` are created on the first write. Reading on a
  fresh machine is a normal empty state (`sloydbench log list` prints a hint and exits 0).
* To populate a store with sample data without touching your own, run the bundled demo
  (step 4 below) - it points `SLOYDBENCH_HOME` at a temp directory.

## 3. Verify

```bash
sloydbench --version                 # sloydbench 1.0.0
sloydbench --help                    # commands, examples and the exit-code table
sloydbench species                   # ten builtin presets, no data files needed
sloydbench log list                  # "No projects yet." + the command to run next
```

If `sloydbench` is not on PATH after install, use `python3 sloydbench.py ...` - both
forms run the same code.

## 4. Run the demo session (optional)

```bash
bash demo.sh
```

A complete non-interactive session: help, species, an override import, two shrinkage
intervals, the joint table, three projects, status changes, a JSON listing and a delete.
Everything happens in a throwaway `$SLOYDBENCH_HOME` that is removed on exit.

## 5. Run the tests

```bash
python3 -m unittest -q     # no extra tooling needed
pytest -q                  # same suite, if you installed the test extra
```

61 tests covering alias canonicalisation, the shrinkage interval maths, the empty-state
JSON shapes, the log lifecycle, species overrides, atomic writes and corrupt-file
handling. No network, no fixtures outside the test file.

## Configuration

| Variable | Default | Meaning |
| --- | --- | --- |
| `SLOYD` | `~/.sloydbench` | Directory holding all user data: `logs.json` and `species_override.json` (plus their `.bak` copies). Created on the first write. |
| `SLOYDBENCH_HOME` | - | Accepted alias for `SLOYD`, checked second. |

There are no secrets, no tokens and no URLs to configure. Those two variables are the
only environment the tool reads.

## Uninstall

```bash
python3 -m pip uninstall sloydbench
rm -rf "${SLOYD:-${SLOYDBENCH_HOME:-$HOME/.sloydbench}}"   # only if you want the data gone too
```

## Recovering from a corrupt store

If `logs.json` is damaged the tool exits 4 and names the file, the line and column, and
the sibling `logs.json.bak`, without writing anything:

```console
$ sloydbench log list
error: /home/you/.sloydbench/logs.json is not valid JSON at line 4 column 3 (Expecting ',' delimiter). Next: fix that line, or restore /home/you/.sloydbench/logs.json.bak over it
```

(The default path is `~/.sloydbench`; set `$SLOYD` to keep the store elsewhere.)

Either repair that line, or copy the backup over the file and re-run.
