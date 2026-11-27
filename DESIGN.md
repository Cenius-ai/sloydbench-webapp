# SloydBench design direction

This is the committed design source of truth for the product. SloydBench is a
terminal tool, so the direction is expressed as output rules plus the token set in
`DESIGN_TOKENS` at the top of `sloydbench.py` - there is no CSS, no HTML and no
browser surface. A token block is committed rather than a stylesheet because the
honest surface of this product is a pipe.

```python
DESIGN_TOKENS = {
    "accent_hex": "#b1632f",
    "accent_oklch": "oklch(0.58 0.12 52)",
    "surface": "terminal dark",
    "type": "monospace",
    "density": "compact",
    "signature": "aligned columns, rule separators, one accent for primary status",
}
```

| Token | Value | How it is applied |
| --- | --- | --- |
| Accent | `oklch(0.58 0.12 52)` / `#b1632f` (hue 52) | One accent only. It is never emitted as ANSI - the accent is reserved for the primary status signal in any future colour-aware consumer (the hex form is the one to hand to a non-CSS tool; the `oklch()` form is the canonical value). |
| Surface | terminal dark | The tool targets a dark terminal. The palette is therefore a single neutral ramp inherited from the terminal itself, not a slate default with a blue accent. |
| Type | monospace | System monospace only: no download, no bundled font, no `@font-face`, so the tool renders in an air-gapped terminal exactly as it does here. |
| Density | compact | One leading blank line between blocks, two spaces between columns, no decorative padding or frames. |
| Shape | aligned columns + rule lines | The header row is left-aligned, numeric columns right-aligned, and a single dashed rule (`-----`) separates headers from rows. The same table renderer is used by `log list`, `joints`, `species` and `shrinkage`. |
| Signal | no colour-only signal | Every state - `planned`, `in_progress`, `done`, `abandoned`, `builtin`, `override` - is spelled out in a column. Nothing is communicated by colour, weight or glyph alone, which is what keeps the output readable when piped to a file or viewed by a colour-blind reader. |

## Type ramp

Four registers, applied consistently:

| Register | Use |
| --- | --- |
| `label  value` (label padded to the longest label) | record detail blocks: `log show`, `log add`, `joints NAME`, the `shrinkage` header |
| table row | listings: `log list`, `joints`, `species`, `shrinkage` rows |
| `  key   text` (two-space indent) | per-row notes and joint descriptions under a table row |
| `error: ... Next: ...` | the single-line failure register, always on stderr |

## Layout skeleton

1. `--help` first: commands, common options, one example per subcommand, then the exit
   code table and the data location. A user who types nothing but the tool's name gets
   the whole map.
2. Command output: optional label/value header block, blank line, table, footer count.
3. Empty states are one line of why plus the command to type next - never a bare
   "no results" and never a spinner (the tool is single-shot and synchronous).

## Colour policy

No colour is emitted at all, at any verbosity, on any stream. This is a deliberate
choice, not an omission:

* it makes output byte-identical everywhere (a determinism requirement of this build);
* it satisfies `NO_COLOR` by construction and keeps pipes clean;
* the accent therefore lives only in this document and in `DESIGN_TOKENS`, ready for a
  consumer that can render it.

## Contrast

Because the surface is the user's own terminal, contrast is inherited from their theme.
The tool never sets a background, never dims text with an ANSI attribute, and never
relies on a light-on-dark assumption: every line is plain foreground text at 100 %
weight, so the reader's own contrast settings apply.
