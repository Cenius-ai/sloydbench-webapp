# SloydBench — complete Full-stack app command-line tool example app

Need a self-hosted command-line tool? **SloydBench** is the open-source answer: a Full-stack app project you can clone, run, and own. SloydBench is a single-file, standard-library-only Python CLI for green woodworking: it keeps a human-readable JSON project log (add / list / show / status / rm), ships a built-in reference table of green-wood joints…. Every SloydBench line of code is here — no stripped demo, no paywalled features. Apache-2.0-licensed; [remix SloydBench on cenius.ai](https://cenius.ai/marketplace/p/sloydbench?ref=gh&utm_campaign=sloydbench-webapp) for a bespoke custom version.


[![License: Apache 2.0](https://img.shields.io/badge/License-Apache%202.0-blue.svg)](LICENSE) ![Stack](https://img.shields.io/badge/Stack-Full--stack%20app-3b82f6) [![Built with cenius.ai](https://img.shields.io/badge/Built%20with-cenius.ai-8b5cf6)](https://cenius.ai)

[![Open in cenius.ai](https://img.shields.io/badge/▶%20Open%20%26%20edit%20in-cenius.ai-8b5cf6?style=for-the-badge)](https://cenius.ai/marketplace/p/sloydbench?ref=gh&utm_campaign=sloydbench-webapp)

> **▶ [Open & edit in cenius.ai](https://cenius.ai/marketplace/p/sloydbench?ref=gh&utm_campaign=sloydbench-webapp)** — one click to an editable workspace: describe changes in plain English, get an instant preview, one-click deploy and host. Modifications made on the platform come with full rebrand & relicense rights.

_Local clone? See [Quick start](#quick-start) below. cenius.ai is the zero-setup path._

## Demo

![SloydBench demo — command-line tool built with Full-stack app](.github/media/hero.gif)

📽 **[Demo video on cenius.ai](https://cenius.ai/marketplace/p/sloydbench?ref=gh&utm_campaign=sloydbench-webapp)** — the complete run-through · [MP4](.github/media/demo.mp4)

## Screenshots

<img src=".github/media/shot-1.png" width="32%" alt="SloydBench command-line tool screenshot 1"/> <img src=".github/media/shot-2.png" width="32%" alt="SloydBench command-line tool screenshot 2"/>

## Usage guide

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

### log add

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

_Full guide: [`USAGE.md`](USAGE.md)_

## Features

- Project log stored as a human-readable JSON file
- Joint type reference table
- Shrinkage allowance calculator
- Species presets with user overrides
- Data file safety and portability
- Scriptable output and documented exit codes

## Quick start

```bash
./install.sh   # installs dependencies + seeds demo data
```

See [`INSTALL.md`](INSTALL.md) for full setup and usage instructions.

## Architecture

Everything runs out of the box: a Full-stack app codebase (25 files). One command (`./install.sh`) covers dependency setup and demo-data seeding. Top-level layout: `examples/`. See [`INSTALL.md`](INSTALL.md) for complete setup instructions.

## FAQ

### Can I deploy SloydBench on my own infrastructure?

`git clone` + `./install.sh` gets you a running instance — the install script provisions dependencies and demo data. Full steps live in [`INSTALL.md`](INSTALL.md); nothing external is needed to try it.

### How is SloydBench built technically?

Full-stack app. The full source in this repository is exactly what the app runs. Highlights include project log stored as a human-readable JSON file.

### Can I build a business on SloydBench?

Yes. The code is Apache-2.0-licensed — use it, modify it, and ship it commercially. See [LICENSE](LICENSE).

### Can I rebrand or white-label SloydBench?

Rebranding is straightforward under the MIT license — change what you want in the source. Or [open it on cenius.ai](https://cenius.ai/marketplace/p/sloydbench?ref=gh&utm_campaign=sloydbench-webapp): the platform handles the changes and grants full rebrand rights on the result.

### What if I want to add features to SloydBench without coding?

Yes — [load it on cenius.ai](https://cenius.ai/marketplace/p/sloydbench?ref=gh&utm_campaign=sloydbench-webapp), describe the change in plain English, and you get back a fresh build with your modification applied.

## License & rebranding

Released under the [Apache License 2.0](LICENSE) (© 2026 Cenius AI) — free for personal and commercial use. The Cenius name/logo are trademarks (see NOTICE).

**Need a customized version?** [Remix this app on cenius.ai](https://cenius.ai/marketplace/p/sloydbench?ref=gh&utm_campaign=sloydbench-webapp) — modifications made on the platform come with **full rebrand & relicense rights** over your derivative.

## Built with cenius.ai

This entire application — code, design, seeded demo data — was generated on **[cenius.ai](https://cenius.ai)** from a plain-English description.

- 🚀 [Build your own app on cenius.ai](https://cenius.ai)
- 🎛️ [Remix SloydBench on the marketplace](https://cenius.ai/marketplace/p/sloydbench?ref=gh&utm_campaign=sloydbench-webapp) — open it in a workspace, prompt for changes, and ship your own version.

More open-source apps: [the Cenius-ai catalog](https://github.com/Cenius-ai) · [showcase index](https://github.com/Cenius-ai/showcase)
