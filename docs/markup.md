# Mark-up (drawing mark-ups)

The hub's **Mark-up** section: drawing things onto a sheet, such as site
compounds, perimeter fencing, hoardings, crane zones and laydown areas, with
lengths and areas from the sheet's confirmed scale. It is separate from
**Measure** (take-offs, `docs/takeoff.md`), which finds and counts what the
drawings already show.

Status: request-driven prototype. The user describes the mark-up; a Claude
session draws it. Drawing directly on the page is the next step.

## When a request comes in

A request reads like "Do a mark-up on <job>: <what>. Drawing: sheet 3 (PLA-AR-OA-0002 SITE PLAN). Name it <name>".
The sheet numbers are the job's sheet index numbers (the hub's drawing picker).

1. **Restore and calibrate.** Restore the drawings from the hub (CLAUDE.md).
   Use only a sheet with a confirmed whole-sheet scale (`output/calibration.jsonl`);
   if the named sheet has none, say so and suggest one that does.
2. **Place it.** Work out positions from the drawing itself: grid lines,
   boundaries, street names, building outlines, printed dimensions. If the
   description is ambiguous (which corner, which gate), choose the most
   sensible reading, say what you chose, and offer to move it.
3. **Draw it** on a copy of the sheet with PyMuPDF: filled polygons for areas,
   thick polylines for fences and hoardings, a label on each item, and a key
   box listing every item with its length (m) or area (m²) at the sheet's scale.
   Real sizes: `real mm = pt × 25.4 / 72 × scale`.
4. **Save** `output/markups/<name>/markup.json` with
   `{name, notes, items: [{label, length_m?, area_m2?}], sheets: [{sheet, drawing}]}`,
   the marked-up PDF and a PNG of each sheet (PNGs and PDFs stay out of git).
5. **Publish to the hub.** Upload the PNGs and PDF (Artifact, `url` = hub,
   `asset: true`, `file_paths`), add `image_asset` per sheet and `pdf_asset`,
   then ArtifactData `set` on `collection: markups/<job>/items`, `doc_id: <name>`.
6. **Commit** `markup.json`.

Mark-ups are planning sketches for discussion. Say so in the notes; they are not
set-out drawings.
