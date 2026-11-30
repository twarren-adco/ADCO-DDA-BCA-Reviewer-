# Measure (take-offs)

The hub's **Measure** section. A take-off finds one
element across a job's drawings, measures it on calibrated sheets, colours it on
marked-up copies and publishes a quantity schedule the user can download as Excel.

Quantities are estimates for checking, not certified measurements. Never add
rates, prices or tender values: they are Confidential under ADCO's AI
Acceptable Use Policy.

## When a request comes in

A take-off request reads like "Do a take-off on <job>: <what>. Label it <key>.
Scope: <sheets>". Then:

1. **Restore and calibrate.** Restore the drawings from the hub (CLAUDE.md,
   "Where documents come from"). The scale results in
   `output/calibration.jsonl` are shared with the compliance tool; if they are
   missing, run the calibration steps (CLAUDE.md rule 4) first.
2. **Find how the element is shown.** Look at the legend and a sample sheet
   (`drawing.py render`, `text`, `find`). Prefer, in order:
   - a **legend colour fill** (e.g. "BW-BLOCKWORK" swatch, every wall filled in
     that colour): `tools/takeoff.py run` handles this directly;
   - **type tags** on the element (BW-090, BW-190 ...): used to type each wall;
   - **hatching or line style** only: not automated yet. Say so and propose a
     method before measuring.
3. **Pick the sheets.** If the request lists drawings ("only these drawings:
   sheet 378 ..."), measure exactly those (`--sheets 378,379,...`) and report any
   of them that has no confirmed scale. Otherwise use the plans that show the element once: zone sheets,
   not the overall sheets that repeat them, so nothing is counted twice. Only
   sheets with a confirmed whole-sheet scale are measured; others are listed as
   skipped with the reason.
4. **Run it.**
   `python3 tools/takeoff.py run <job> --legend <legend word> --key <key> [--name ...] [--sheets ...]`
   writes `output/takeoffs/<key>/takeoff.json`, a marked-up PDF and one PNG per sheet.
5. **Check it.** Open two or three marked-up PNGs and confirm the colour covers
   the element and nothing else. Compare a few wall lengths with printed
   dimensions. Report untagged walls (typed from thickness only) and skipped
   sheets.
6. **Heights and m².** Lengths are measured along each wall's centreline.
   Area needs wall heights from the sections; don't assume one. Leave m² out
   until heights are confirmed, and say so in the notes.
7. **Publish to the hub.**
   `python3 tools/takeoff.py publish <job> --key <key>` lists the PNGs and PDF
   to upload (Artifact, `url` = hub, `asset: true`, `file_paths`, max 25 per
   call). Put the returned ids into `takeoff.json` (`image_asset` per sheet,
   `pdf_asset`), run `publish` again, and send the printed write with
   ArtifactData (`collection: takeoffs/<job>/items`, `doc_id: <key>`).
8. **Commit** `output/takeoffs/<key>/takeoff.json` (not the PNGs or PDF).

## Other elements (example: precast edge extrusions, PE1)

`takeoff.py run` takes options for elements other than blockwork:
`--sheets "CONCRETE PROFILE PLAN"` (a title pattern; overall sheets are left out),
`--min-t/--max-t` (the width range kept, mm), `--tag 'PU\d+\.[A-Z]'` (the type tags,
matched to the nearest edge), `--unit lengths` and `--notes`. `--accept-viewport`
uses a sheet calibrated by one viewport when every dimension agrees and the scale
matches the title block (other ratios on the sheet were fall gradients); otherwise
only the checked viewport is measured and what lies outside is reported, not counted.
Kingy PE1: `--legend PRECAST --min-t 150 --max-t 700` keeps the 320 mm precast band
and drops the 50 mm strip drawn along the same edge.

## Splitting by type (example: Kingy PE2)

`--rules <file>.json` gives each piece a type and records how it was found, in this
order: a tag on the plan (`--tag`); `pairs` (one element drawn as a wide and a narrow
band side by side, counted once); `transfer` (tags carried from a reference sheet at
the same position, e.g. Level 1 to Level 3 of the same plan); `rules` (building,
level and width ranges taken from the schedule); otherwise "Type to confirm",
drawn in yellow with the candidates named. Never guess a type: when the plan and the
schedule don't settle it, it stays "to confirm". Each type gets its own colour on
the mark-up and the key box; the hub and the Excel download show a by-type summary.
See `projects/Kingy/output/takeoffs/PE2/rules.json`. `--full-width` measures plans
that run into the notes column; `--max-len` raises the single-piece limit (60 m).
Always look at the marked-up sheets for edges that stayed uncoloured.

## How the measuring works

Each piece of the element is a closed filled shape. From its area A and
perimeter P on the page: thickness t = (P - sqrt(P^2 - 16A)) / 4 and
centreline length L = A / t, converted with the sheet's confirmed scale. This
is exact for rectangles and close for L-shaped pieces. Duplicate shapes drawn
twice by the export are dropped.
