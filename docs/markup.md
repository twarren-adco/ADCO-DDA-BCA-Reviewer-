# Mark-up (drawing mark-ups)

The hub's **Mark-up** section: drawing things onto a sheet, such as site
compounds, perimeter fencing, hoardings, crane zones and laydown areas, with
lengths and areas from the sheet's confirmed scale. It is separate from
**Measure** (take-offs, `docs/takeoff.md`), which finds and counts what the
drawings already show.

Two ways in:

- **The editor (on the hub).** The user picks one sheet and draws on it: lengths
  (polylines), areas (polygons and rectangles), counts and notes, each with a
  label and colour. Quantities use the sheet's confirmed scale from the sheet list
  (`hubsync.py sheets` publishes it, with each sheet's original page); with no
  confirmed scale the user sets one on screen from a known distance, and the basis
  is saved. Saving writes `markups/<job>/items/<id>` with `items` (totals per
  label), `sheets` (with a PNG of the marked-up sheet in the file store) and
  `editor` (`sheet`, `file`, `page`, `scale`, `scale_basis`, `page_w`, `page_h` and
  `shapes`: `{type: line|area|rect|count|text|calib, pts: [[x, y] ...] in PDF points
  from the top-left of the original page, label, colour}`). The editor reads the
  stored PDF chunk in the browser (pdf.js), so nothing needs a Claude session.
- **A request to Claude**, described below, for mark-ups worked out from the
  drawing (e.g. "fence the Stage 1 boundary with gates at Lorien Way").

To turn an editor mark-up into a marked-up PDF, read the `editor` block and draw
the shapes on a copy of the page with PyMuPDF (same coordinates), then publish as
in step 5.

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
