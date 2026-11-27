# SloydBench usage

```
sloydbench <command> [options]
sloydbench log <add|list|show|status|rm> [options]
```

Options in brackets are optional. Every command accepts `--json` and `-h/--help`.
Results go to stdout, failures go to stderr as one `error: ... Next: ...` line.

Contents: [log add](#log-add) · [log list](#log-list) · [log show](#log-show) ·
[log status](#log-status) · [log rm](#log-rm) · [joints](#joints) ·
[species](#species) · [shrinkage](#shrinkage) · [exit codes](#exit-codes)

---

## log add

Create one project entry and echo it back.

| Flag | Required | Meaning |
| --- | --- | --- |
| `--title TEXT` | yes | 1 to 80 characters, trimmed |
| `--species NAME` | yes | a name from the merged species table, e.g. `"Oak (European)"` |
| `--joints NAME` | no | repeatable and/or comma separated; any joint name or alias |
| `--thickness MM` / `--width MM` / `--length MM` | no | green dimensions, each greater than 0 |
| `--start-date YYYY-MM-DD` | no | defaults to today |
| `--notes TEXT` | no | free text, may be empty |
| `--json` | no | emit the JSON envelope |

Notes:

* The entry gets the next id (`L-0001`, `L-0002`, ... - never a deleted one), status
  `planned`, and `created_at` / `updated_at` in UTC to the second.
* Joints are resolved through the alias table **before** anything is written, and stored
  as canonical names in the order you gave them with duplicates removed. `M&T`,
  `mortise and tenon` and `m and t` all store as `Mortise and tenon`.
* A missing `--title`, an unknown species, an unknown joint, a title over 80 characters,
  a non-positive dimension or a bad date exits **2** and writes nothing.

```console
$ sloydbench log add --title "Bench seat" --species "Oak (European)" --joints "M&T,dovetail" --thickness 40
created L-0001
...
$ sloydbench log add --title "Frame" --species Oke
error: unknown species "Oke"; did you mean Oak (European), Oak (Red, American)? Next: run 'sloydbench species' to see the preset names
```

JSON: `ok, command ("log add"), action ("created"), entry, joint_details`.

## log list

Print every entry in id order: `id`, `title`, `species`, `status`, `joints` count.

| Flag | Meaning |
| --- | --- |
| `--status STATUS` | filter to `planned`, `in_progress`, `done` or `abandoned` |
| `--json` | emit the JSON envelope |

An empty store prints one line and exits 0:

```
No projects yet. Add one with: sloydbench log add --title Bench --species "Oak (European)" --joints "Mortise and tenon"
```

JSON: `ok, command ("log list"), count, entries[], hint`. Each entry:
`id, title, species, status, joint_count, start_date, updated_at`.

## log show

`sloydbench log show <id>` prints the whole record: id, title, species, status,
start date, timestamps, green dimensions (or `-` for a dimension you left out), notes,
and every stored joint name followed by its one-line description on the next line.

`<id>` accepts `L-0001`, `l-1`, `1` and `L-1` for the same entry. An unknown id exits
**3**: `error: no project with id L-9999. Next: run 'sloydbench log list' to see the ids`.

JSON: `ok, command ("log show"), entry, joint_details[]` where each detail is
`name, description, category, grain`.

## log status

`sloydbench log status <id> <status>` moves an entry between `planned`, `in_progress`,
`done` and `abandoned`, refreshes `updated_at` and echoes both statuses:

```
$ sloydbench log status L-0001 done
L-0001 planned -> done (updated_at 2024-05-01T09:30:00Z)
```

Setting the status it already has is a no-op (`L-0001 is already done; nothing changed.`,
exit 0). An unknown status word exits **2** and lists the four allowed values; an unknown
id exits **3**.

JSON: `ok, command ("log status"), action ("status_changed" | "unchanged"), id,
previous_status, status, updated_at, entry`.

## log rm

`sloydbench log rm <id>` deletes one entry after a y/N confirmation.

| Flag | Meaning |
| --- | --- |
| `--yes` | skip the prompt entirely (required when the tool cannot prompt) |
| `--json` | emit the JSON envelope |

* Answering `n` (or running with no TTY and no `--yes`) prints
  `Cancelled. Nothing deleted.` and exits 0 - it never blocks waiting for input.
* `--json` without `--yes` refuses with exit 2 rather than prompting, because a scripted
  caller must not be asked a question.
* A successful delete prints `Deleted L-0001 Bench seat. 1 project(s) remain.`

JSON: `ok, command ("log rm"), action ("deleted" | "cancelled"), id, title, remaining`.

## joints

```
sloydbench joints                 # the whole table
sloydbench joints "M&T"           # resolve one name or alias
sloydbench joints --q wedge       # substring search
```

The table prints aligned columns (`name`, `category`, `grain`, `strength`, `difficulty`)
with the green-suitability and description lines underneath each row.

* Lookup is case- and alias-insensitive through one normaliser: NFKC, `&` becomes `and`,
  `.` `-` `_` `/` `,` become spaces, then casefold and collapse whitespace. `M&T`,
  `m and t`, `Mortice & Tenon` and `mortise tenon` all land on `Mortise and tenon`.
* `--q` searches name, aliases and use. No match prints
  `No joints match "wedge". Run sloydbench joints to see all 10.` and exits 0.
* An unknown joint exits **3** with up to three suggestions.
* `python3 sloydbench.py joints --json` and `joints NAME --json` both work; the envelope
  is `ok, command ("joints"), count, joints[], hint` (or `joint` for a single record).

## species

```
sloydbench species                      # builtin + override rows
sloydbench species import FILE          # merge an override document
sloydbench species reset --yes          # clear every override
```

The listing prints `name`, `T %`, `R %`, `L %`, `origin` (`builtin` or `override`) and
`source`, with the working note under each row. The origin marker is derived at render
time by testing the name against the builtin table, so nothing redundant is stored.

An override document is JSON - either the wrapped form or a bare array:

```json
{
  "version": 1,
  "species": [
    {
      "name": "Hazel (Common)",
      "tangential": 6.2,
      "radial": 3.4,
      "longitudinal": 0.2,
      "note": "Coppice staple for hurdles and hoops.",
      "source": "User override"
    }
  ]
}
```

* `name` and the three percentages are required; percentages must be greater than 0 and
  at most 100. `note` and `source` are optional (`source` defaults to `User override`).
* An override whose case-insensitive name matches a builtin replaces it in the merged
  view only; the builtin constant is never mutated. Overrides win in `shrinkage` too.
* Import reports `added`, `replaced` and the total stored: shadowing a builtin row counts
  as `replaced`.
* A missing file, invalid JSON or a bad field exits **2** naming the offending field;
  a corrupt `species_override.json` on disk exits **4**.
* `reset` with no overrides prints `No overrides to remove.` and exits 0.

JSON: `ok, command ("species"), count, species[], hint` with rows
`name, tangential, radial, longitudinal, note, source, origin`;
for import: `ok, command ("species import"), action, file, added, replaced, total`;
for reset: `ok, command ("species reset"), action, removed, total`.

## shrinkage

```
sloydbench shrinkage --species NAME [--thickness MM] [--width MM] [--length MM]
                     [--from-mc 30] [--to-mc 12] [--json]
```

| Flag | Default | Meaning |
| --- | --- | --- |
| `--species NAME` | required | a name from the merged species table |
| `--thickness` / `--width` / `--length` | none | green millimetres; at least one is required |
| `--from-mc` | 30 | starting moisture content, 0 to 100 |
| `--to-mc` | 12 | target moisture content, 0 to 100 |

The maths, per axis, is one linear model:

```
span      = clamp(from_mc, 0, 30) - clamp(to_mc, 0, 30)
shrink_%  = species_total_% * span / 30
dried_mm  = green_mm - green_mm * shrink_% / 100
change_mm = dried_mm - green_mm
```

So `--from-mc 30 --to-mc 12` crosses 18 points and `--from-mc 24 --to-mc 12` crosses 12:
the wider interval moves 1.5x as much. Values above 30 % MC clamp to the fibre-saturation
point, negatives clamp to 0, and `--to-mc` above `--from-mc` reports swelling with
negative `shrink`/`change` values.

An unknown species exits **3** with suggestions; a dimension missing entirely, a
non-positive dimension, or a moisture value outside 0-100 exits **2**.

JSON: `ok, command ("shrinkage"), species, from_mc, to_mc, delta_mc, fsp_mc, count,
rows[], hint`, each row `dimension, green_mm, axis, total_pct, shrink_pct, dried_mm,
change_mm`.

## Exit codes

| Code | Constant | When |
| --- | --- | --- |
| 0 | `EXIT_OK` | success, including empty listings and declined confirmations |
| 2 | `EXIT_USAGE` | bad flags, unknown joint on `log add`, unknown species on `log add`, out-of-range moisture, invalid override document, `--json` without `--yes` |
| 3 | `EXIT_NOT_FOUND` | unknown project id, unknown joint name in `joints NAME`, unknown species in `shrinkage` |
| 4 | `EXIT_DATA` | corrupt, unreadable or unwritable `logs.json` / `species_override.json` |

Nothing else is ever returned, and `--help` prints this table.

## Environment

| Variable | Default | Meaning |
| --- | --- | --- |
| `SLOYD` | `~/.sloydbench` | store directory for all user data; created on the first write |
| `SLOYDBENCH_HOME` | - | accepted alias for `SLOYD` (checked second) |

## Formatting guarantees

* Deterministic: identical input and store produce byte-identical text and JSON, so the
  output can be diffed or checked into a log.
* ASCII only - no colour, no smart quotes, no emoji, no box-drawing characters, so the
  output survives pipes, `cut`, `awk` and `grep`.
* Column widths come from the data, so the tables stay aligned whatever is in the store.
