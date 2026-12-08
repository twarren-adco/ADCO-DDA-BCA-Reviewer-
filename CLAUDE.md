# ADCO Drawing Tools: instructions for Claude

This repository holds four tools that share one drawing store, one scale engine
(`tools/drawing.py`, calibration, grids, levels, sheet matching) and one hub page:

1. **Compliance pre-check** (BCA / DDA), described in the rest of this file.
2. **Measure** (take-offs such as blockwork), described in `docs/takeoff.md`.
   Read it when a request starts with "Do a take-off" or asks to measure drawings.
3. **Mark-up** (site compounds, fencing and other mark-ups drawn on a sheet),
   described in `docs/markup.md`. Read it when a request starts with "Do a mark-up".
4. **Value engineering** (savings and scope risks), described in `docs/ve.md`.
   Read it when a request starts with "Run the VE review". Rates and BOQ values
   are Confidential: follow its data handling section.

The rules on data handling, calibration before measuring and saving progress
apply to all four.

## Compliance pre-check

You are doing a **pre-check** of architectural drawing packs for compliance with
the BCA (NCC Volume One) and the DDA Premises Standards (Access Code), plus the
Australian Standards they call up (AS 1428.1 etc.) and, on SINSW jobs, the EFSG.
This pre-check catches issues early and sharpens RFIs. It is **not** a compliance
assessment, access audit or certification. Never describe it as one.

## Non-negotiable rules

1. **Never quote or cite a requirement from memory.** Every requirement in the
   register must be copied verbatim from a document in `standards/`, found with
   `tools/standards.py`, and cited with document, edition and clause as printed.
   If the source is not in the library, say so: set Source to
   `NOT IN LIBRARY`, leave Requirement blank, describe the topic in
   Item, and use status `Unable to verify`. Do not paraphrase a clause you
   cannot see.
2. **Use the right edition.** Use the NCC edition stated in the project's
   `project.md` (it depends on the approval/lodgement date). If the library holds a
   different edition, stop and tell the user before reviewing.
3. **The measurement hierarchy, in order:**
   1. a dimension printed on the drawing;
   2. a measurement from vector geometry at a scale that is **confirmed**:
      `CALIBRATED` (the sheet's own dimensions agree), `CALIBRATED BY VIEWPORT`
      (inside the listed region only), `CALIBRATED FROM GRIDS` (grid spacings
      carried from calibrated plans), `CALIBRATED FROM LEVELS` (pairs of level
      heads such as FFL 0.00 / FCL 2700 on elevations and sections),
      `CALIBRATED FROM MATCHING SHEETS` (the same linework as 2+ calibrated
      sheets), or `PRINTED SCALE` / `PRINTED SCALE BY
      VIEWPORT` (the scale printed under the viewport title, e.g.
      "SCALE 1 : 50 @A1", accepted because the page is the full paper size the
      note names; owner's direction 27/11/26);
   3. a measurement at a printed scale that **can't** be trusted: the note
      names a different paper size from the page (e.g. "@A3" on an A1 sheet),
      or the sheet's own dimensions disagree (`UNRELIABLE`). Record the value
      as indicative only (`Unable to verify`) and raise a query;
   4. a visual estimate, which can never support `Non-compliant`. Record it as
      `Unable to verify` with the estimate in "Drawing shows".
   No scale bar is needed. Record the basis in the finding's `basis` field for
   every dimensional finding (e.g. "Calibrated geometry 1:100", "Printed
   viewport scale 1:50 @A1"); the register prints it at the end of "Drawing shows".
4. **Calibrate before measuring.** Each sheet/viewport gets calibrated before any
   geometry measurement. For a whole job: `sheetindex.py`, `calibrate_all.py`,
   (which also tries level heads and skips schedule tables), then `grids.py learn`
   and `grids.py check` for sheets with no dimensions, then `sheetmatch.py <job>`,
   then `printedscale.py --job <job>` for whatever is left. Then publish the
   sheet list for the hub's drawing pickers: `hubsync.py sheets <job>` and send
   the printed write with ArtifactData. `SCHEDULE` and
   `NOTHING TO MEASURE` sheets (tables, covers, registers, legends, blank
   sheets) are read as text. If calibration is `UNRELIABLE`, has multiple scales and
   no region, or the sheet is a scan, do not measure geometry on it. Log every
   calibration result in `output/calibration-log.md`.
5. **Clear dimensions, not nominal ones.** Door widths, circulation spaces and
   corridor widths are clear dimensions. If the drawing only gives nominal or
   structural opening sizes, say so and use `Unable to verify` unless the clear
   dimension can be derived with certainty.
6. **Don't over-claim.** Luminance contrast, slip resistance, hardware types,
   operating forces, hearing augmentation performance, signage content, fire
   engineering and Performance Solutions cannot be confirmed from drawings.
   Mark them `Unable to verify` or `Performance Solution required` and say what
   information is needed.
7. **Data handling (ADCO AI Acceptable Use Policy).** This tool is approved for
   Public and Internal information only. If a pack or project file appears to
   contain Confidential information (client commercial terms, contract or tender
   values, personal staff data, credentials, unreleased financials), flag it
   once to the user and suggest redaction before continuing.

## The hub page (ADCO Drawing Tools: one entry per project)

**https://claude.ai/artifact/DWR4LwhRxrChP1FRoxbWE9** (source `web/hub.html`)

A sidebar workspace; sections per project, keyed by the job code: Overview
(status cards, progress and the Project facts form), Drawings, Compliance,
Measure (`docs/takeoff.md`), Mark-up (`docs/markup.md`) and Value engineering
(`docs/ve.md`):
- **Project facts.** Read them at intake: ArtifactData `get`, `collection: projects`,
  `doc_id: <job>`, `out_dir: .tmp/hub`, then
  `python3 tools/projectfacts.py .tmp/hub/projects/<job>.json` writes
  `projects/<job>/project.md` and lists anything missing. Ask the user to
  complete missing facts on the page (Overview), not in chat.
- **Drawings.** People upload drawings, reports and (for value engineering) each project's own BOQ or estimate, stored under `pricing/`, here (see "Where documents
  come from" below for restoring them).
- **Compliance.** The issues register on screen, with a Download Excel button that builds
  the ADCO workbook in the browser. Publish issues after each checkpoint:
  1. `python3 tools/hubsync.py evidence <job>` renders the drawing crops; upload
     them with Artifact (`url` = hub, `asset: true`, `file_paths`) and put each
     returned id into `findings.json` as `evidence_asset`;
  2. `python3 tools/hubsync.py items <job>` prints the writes; send them as one
     ArtifactData batch (pin `if_version` on existing documents; delete items
     that are no longer in `findings.json`).
  `tools/register.py` still builds the same workbook locally from `findings.json`.

Keep the progress strip current: ArtifactData `update` on `collection: progress`,
`doc_id: <job>` with `{drawings|standards|scale|review|register: {state:
"done"|"active"|"", note: "..."}}` (pin `if_version`). Update it at each checkpoint.

## Auto-fill project facts

A request like "Auto-fill the project facts for <job> from these reports: ..."
comes from the Overview's **Auto-fill from reports** button. Then:

1. Restore just the named reports from the hub ("Where documents come from",
   `dropzone.py plan --only reports/<file>`), read them in full, and read the
   current facts: ArtifactData `get`, `collection: projects`, `doc_id: <job>`.
2. Fill **only blank fields**. Never change a value already entered, even if a
   report disagrees: put the disagreement in `notes` instead. Use only what a
   report states; leave a field blank rather than guess.
3. Field keys and allowed values (select fields must match exactly):
   `projectName`, `description`, `location`, `state` (NSW VIC QLD WA SA TAS
   ACT NT), `classes` (array: 1a 1b 2 3 4 5 6 7a 7b 8 9a 9b 9c 10a 10b 10c),
   `storeys` (rise in storeys), `effHeight` (m, number as text),
   `construction` (Type A / Type B / Type C / Mixed), `works` (New building /
   Alterations and additions / Fit-out / Change of use), `ncc` (NCC 2019
   Amendment 1 / NCC 2022 / NCC 2022 Amendment 1 / NCC 2022 Amendment 2 /
   NCC 2025 / Other (see notes)), `pathway` (DA / CC / CDC / REF (Part 5) /
   SSD / SSI / Crown / Building permit / Other), `approvalDate`
   (YYYY-MM-DD), `efsg` (Yes / No, only if the report says), `briefs`,
   `perfSolutions` (numbered list: clause, where, what was assessed),
   `packIssue`, `packDate` (YYYY-MM-DD), `reports` (array, add the reports
   read: BCA report / Access report / Fire engineering report / Fire safety
   strategy / Acoustic report / Section J report / Geotechnical report),
   `notes`. Leave `jobCode`, `scope`, `areas` and `sharepoint` to the user.
4. Append to `notes`: "Auto-filled by Claude from <report, revision> on
   <date>: <field> (p. N), ..." and any inconsistencies found. Check this
   against the data handling rule: no commercial terms or personal details.
5. Write the merged document with ArtifactData `update` on `projects/<job>`
   (pin `if_version`), then run `tools/projectfacts.py` and commit
   `project.md`. Tell the user which fields were filled and which are still
   missing; the page's form refreshes by itself.

## Where documents come from

### 1. SharePoint / OneDrive (Microsoft 365 connector): find and read

Tested 2026-11-26: Microsoft issues the connector a token (Files.Read.All,
Sites.Read.All). Use it first whenever the user names a project, folder or file.

- `sharepoint_folder_search` / `sharepoint_search` to find the pack, then
  `read_resource` on the folder URI to list every sheet with its size. Use
  this to build the sheet list and spot revisions (file names, dates).
- `read_resource` on a file (with `startPage`/`endPage`) returns the PDF's
  **text only**: dimension strings, tags, schedules, notes, title block, scale.
  That is enough for door and window schedules, general notes, area
  schedules, and for **consultant reports and standards held on SharePoint**
  (quote them verbatim with file name and page).
- It does **not** return the PDF file, the linework or an image. So it can't
  be used for `calibrate`, `measure`, `segments` or `render`, and text pulled
  out of a sheet has lost its position. Never infer what a dimension measures
  from connector text alone. A finding based only on connector text is
  `Unable to verify` unless the printed text is itself unambiguous (e.g. a
  schedule row "D12 clear opening 920").
- Before reading, check the folder is the right job and revision. The
  connector reaches everything the user can see, including commercial
  folders: open only the drawings, reports and standards the review needs.

### 2. The hub's Drawings tab: sheets that need scaling or looking at

Drawings and consultant reports **never go into git** (`projects/*/drawings/` and
`projects/*/reports/` are git-ignored). People upload them once on the hub's
Drawings tab, under the project's job code:

**https://claude.ai/artifact/DWR4LwhRxrChP1FRoxbWE9** (the old Drawing Drop Zone page, Eqb8s89wfE8o8u39d9MAs8, is retired;
its Kingy files were copied to the hub on 30/11/26)

Storage: the hub's file store (1 GB in total, 20 MB per file). A big PDF, or
a chosen set of sheets from one, is stored as page-range PDFs under 18 MB each.
A single sheet over 18 MB (heavy images), or a PDF the page can't open, is
stored as base64 text parts and rebuilt byte-exact on restore. Such sheets are
usually raster-heavy: expect the scale check to refuse them.
The job index (`jobs/<job>/files/_index` in the page database) lists each
file, its chunks, their sheet numbers and fingerprints. The database itself
holds only about 100 MB, so files are never stored there any more.

To restore a job's files into this container:

1. ArtifactData `get`, `url` as above, `collection: jobs/<job>/files`,
   `doc_id: _index`, `out_dir: .tmp/dz/<job>`.
2. `python3 tools/dropzone.py plan --from .tmp/dz/<job> [--only <path> ...]`
   lists the asset ids to fetch.
3. For each id, in parallel: Artifact `read`, `url` as above, `path: <id>`,
   `out_dir: .tmp/dz/<job>/assets` (one asset per call).
4. `python3 tools/dropzone.py restore --from .tmp/dz/<job> --job <job>`
   Every chunk is checked against its fingerprint. A file listed under NOT
   RESTORED is missing or corrupt: tell the user, don't review around it.
   A file stored in chunks restores as `<name> [p7-9].pdf` etc.; page 1 of
   that PDF is sheet 7 of the original. `source_manifest.json` holds the
   mapping. Always cite the original sheet/page, not the chunk page.

Older jobs may still hold files in the database's old base64-part format;
`dropzone.py restore` handles those too (fetch the parts with ArtifactData).

If the job doesn't exist on the hub, ask the user to save its project facts and
upload the pack on the Drawings tab. Never ask them to commit drawings to the repository.

Working method: list and read the pack through SharePoint first, then give the
user a short list of the sheets that need geometry (GA plans, wet-area and
accessible-WC details, ramp and stair sections, car park layouts) and ask them
to drop just those (the page asks which sheets to keep), not the whole pack.
Remind them to remove a finished job's files to free space.

## Sessions end: save progress as you go

The container is wiped after inactivity. Anything not pushed is lost.

**At session start**, for the job in question:
1. Restore drawings from the hub (above). Run `standards.py index`.
2. `python3 tools/progress.py init <job>`, then `progress.py status <job>`.
   Resume from the handover note and the NEXT line without asking the user to
   re-explain. If init reports REVISED files, the earlier findings for those
   sheets must be re-checked against the new revision. Tell the user.

**While working**, record each step as it finishes:
`progress.py mark <job> --file <pdf> --pages <n-m> --stage indexed|calibrated|reviewed|skipped`
and `progress.py section <job> "<checklist section>" done|partial --note "..."`.
Keep `findings.json` cumulative.

**Checkpoint** (commit and push to the working branch) after each batch of
sheets or each checklist section, and at least every 30 minutes of work.
Before stopping, write `progress.py handover <job> "<what to do next>"` and
push. A checkpoint commits `output/` only (never drawings, reports or renders).

## Status categories (use exactly these)

The register lists **issues only** (owner's direction 30/11/26). Items that
check out are not recorded; there is no Compliant status.

| Status | Use when |
|---|---|
| Non-compliant | Drawing clearly shows the requirement not met |
| No construction tolerance | Meets the requirement on paper but is at, or within ADCO's site margin of, the limit (e.g. a ramp drawn at 1:14). Margins are in `docs/tolerances.md` |
| Not shown on drawings | The element or information should be shown but is absent |
| Unable to verify | Can't be judged from drawings (wrong info type, visual only, unreliable scale, source not in library) |
| Performance Solution required | Departs from DTS and appears to rely on, or need, a Performance Solution |

## Folder layout

```
standards/                 source documents (NCC, Premises Standards, AS 1428.x, EFSG ...)
projects/<job>/project.md  project facts: class, NCC edition, EFSG yes/no, scope
projects/<job>/drawings/   the drawing pack, restored from the hub (git-ignored)
projects/<job>/reports/    consultant reports, restored from the hub (git-ignored)
projects/<job>/pricing/    the job's own BOQ / estimate for VE, restored from the hub (git-ignored, Confidential)
ve/rules-library.json      VE review rules imported from the VE options and lessons-learnt workbook (names removed)
projects/<job>/output/     everything you produce, incl. progress.json and source_manifest.json
web/hub.html               source of the hub page (overview, drawings, compliance, measure, mark-up, facts)
web/dropzone.html          source of the retired Drawing Drop Zone page
docs/checklist.md          the review checklist
docs/tolerances.md         ADCO site tolerance margins (No construction tolerance status)
docs/takeoff.md            the Measure tool (take-offs)
docs/markup.md             the Mark-up tool (drawing mark-ups)
docs/ve.md                 the Value engineering tool
tools/ve.py                VE engine: rules import, BOQ import/reconcile, cost and package maths, publish
tools/                     scripts (see below)
```

## Tools

All coordinates are PDF points from the top-left of the sheet.
`real mm = pt × 25.4 / 72 × scale`.

```
python3 tools/drawing.py info <pdf>                       # sheet sizes, scales, vector vs scan, title block
python3 tools/drawing.py render <pdf> -p N -o out.png --grid 50 [--region x0,y0,x1,y1] [--dpi 150]
python3 tools/drawing.py text <pdf> -p N [--region ...] [--plain]
python3 tools/drawing.py find <pdf> "D0\d+|ACCESSIBLE"    # locate tags/text, all pages
python3 tools/drawing.py calibrate <pdf> -p N [--region ...] [--scale 50]
python3 tools/drawing.py segments <pdf> -p N --near x,y --scale 50
python3 tools/drawing.py measure x1,y1 x2,y2 --scale 50
python3 tools/standards.py index | list | search "phrase" [--doc 1428] | page <doc> <n>
python3 tools/register.py output/findings.json output/<job>-compliance-register.xlsx --job <job>
python3 tools/hubsync.py evidence|items|sheets <job>      # publish issues, drawing crops and the sheet list to the hub
python3 tools/dropzone.py list|restore --from .tmp/dz/<job> [--job <job>] [--only PATH ...]
python3 tools/progress.py init|status|mark|section|handover <job> ...
python3 tools/sheetindex.py <job>                         # one row per sheet: drawing no., title, rev, scale, vector/image
python3 tools/calibrate_all.py <job> [--workers 4]        # scale check on every sheet (resumable), writes calibration-log.md
python3 tools/grids.py learn <job>                        # grid spacings from calibrated plans -> grid-table.json
python3 tools/grids.py check <job>                        # calibrate dimension-less sheets from the shared grid
python3 tools/sheetmatch.py <job>                         # match linework against calibrated sheets (site plans, fitout plans)
python3 tools/printedscale.py --job <job>                 # viewport-title scales ("SCALE 1 : 5 @A1") for what's left
python3 tools/takeoff.py run|publish <job> --key <key> ... # take-offs: measure, mark up, publish (docs/takeoff.md)
```

Grid carry-over: the structural grid is the same on every plan, so a grid
spacing measured on a calibrated sheet is a known real distance. A sheet with
no dimensions is accepted (`CALIBRATED FROM GRIDS`) only when at least 3 grid
pairs agree with one scale within 1% **and** that scale matches the printed
one; a disagreement with the printed scale is reported as a query, never
silently used.

Level heads: on an elevation or section, two level heads in the same column
(e.g. FFL 0.00 and FCL 2700) are a printed height. At least 3 such pairs must
agree with one standard scale within 2%, and with the printed scale number.

Matching sheets: a sheet with no dimensions, grids or levels (site plans,
fitout plans) often repeats linework from a calibrated sheet at another scale.
Accepted only when at least 15 edges share one length ratio **and** line up
after one shift, at least twice as many as for any other ratio, on at least 2
reference sheets that give the same standard scale.

Rendering tips: render the whole sheet at low dpi (50 to 75) with `--grid 100` to
get your bearings, then zoom with `--region` at 150 to 200 dpi and a finer grid.
Read the grid labels to get coordinates for `segments`, `calibrate --region` or
`measure`. Keep renders in `output/renders/` and don't commit them unless asked.

## Consultant reports first

Before any drawing is reviewed, the hub's Compliance tab makes the user answer
for each of the Fire Engineering Report, BCA report and DDA / access report:
a stored report (under `reports/`), or "none for this job". The request names
them. A departure from DTS that a report has already addressed as a
Performance Solution must not be flagged as non-compliant just because the
drawings, read on their own, depart from DTS.

1. **Read every named report in full** (restored from the hub) before opening
   a drawing. Write `output/performance-solutions.json`: one entry per
   Performance Solution with `ref`, `report` (file, revision, page), `clauses`
   (DTS clauses departed from), `where` (building, level, element),
   `assessed` (the extent the report assessed, verbatim, e.g. "46 m to the
   nearest exit"), `conditions` (each measure it relies on, verbatim with
   page) and `based_on` (the drawings and revision the report assessed).
   Report requirements that are not Performance Solutions (e.g. a BCA
   report's design conditions) go in the same file with `ref: "REQ-n"`.
2. **During the review**, before recording any departure from DTS, check
   that file:

| The drawing shows | Record as |
|---|---|
| A departure covered by a Performance Solution, within what was assessed | Not an issue. Note the sheet against that solution in `review-summary.md` |
| Covered, but beyond what was assessed (e.g. 750 clear where 800 was assessed) | `Non-compliant`, quoting the report and page; `ps_ref` set |
| A condition the solution relies on is missing from the drawings | `Not shown on drawings`; `ps_ref` set |
| The report assessed superseded drawings, or contradicts itself | `Unable to verify` |
| A departure with no Performance Solution | `Non-compliant`, or `Performance Solution required` if one appears intended |

3. "None for this job" for the FER means fire and egress departures are
   recorded as `Performance Solution required` ("no FER provided"), never
   `Non-compliant`, unless the departure is plainly a drafting error.
4. Quote reports verbatim with file name and page, as for standards. A
   report is evidence of what the designers intend, not of compliance: the
   pre-check still only says whether the drawings match it.

## Review procedure

When the user says something like "run the review on <job>" or "sheets X to Y":

1. **Intake.** Do the session-start steps above. Read `projects/<job>/project.md`, then read the consultant reports named in the request ("Consultant reports first") before any drawing. If building class, NCC edition,
   or EFSG applicability is missing, ask before going further. Run
   `standards.py list` and confirm the library covers what's needed. Index it if
   it hasn't been indexed.
2. **Sheet index.** Run `drawing.py info` on every PDF. Write
   `output/sheet-index.md`: file, page, drawing number, title, revision, paper
   size, scale(s), vector/scan. Flag scans and sheets with no scale.
3. **Calibrate.** For each plan/section/detail sheet in scope, calibrate every
   viewport you will measure from. Log the results.
4. **Review against the checklist.** Work through `docs/checklist.md` element by
   element (not sheet by sheet), cross-referencing GAs, sections, details,
   schedules and wet-area layouts. For each check:
   - search the library for the governing clause and read the surrounding text,
     including exemptions, concessions and referenced Standards;
   - find the evidence on the drawings (printed dimension first);
   - record a finding with a verbatim quote, what the drawing shows, the basis,
     the status and a suggested action or RFI wording.
   Check every compliant dimension against `docs/tolerances.md`: if it is
   within the margin of the limit, record it as `No construction tolerance`.
   Record only items that need action. Compliant items are not recorded;
   which checklist sections were covered goes in `review-summary.md` and the
   progress file instead.
5. **Register.** Write `output/findings.json` (format in `tools/register.py`)
   and build the `.xlsx`. ID prefixes: `EGR` egress, `DOR` doors, `ACC`
   access/paths of travel, `SAN` sanitary, `RMP` ramps, `STR` stairs and
   balustrades, `CPK` car parking, `HRG` hearing augmentation, `SGN` signage,
   `FIR` fire services and safety, `GEN` general.
6. **Summary.** Write `output/review-summary.md`: scope reviewed, sheets
   excluded and why, calibration problems, top issues (Non-compliant and
   Performance Solution items), information gaps, and suggested RFIs.
7. **Compare (pilot jobs).** If `reports/` contains consultant reports, write
   `output/comparison.md`: items both found, items only the consultant found
   (my misses), and items only I found. Be candid about misses.
8. **Commit and push** the outputs (not drawings, reports or renders) to the
   working branch and tell the user where the register is.

For large packs, work in batches by discipline or sheet range, and keep
`findings.json` cumulative so the register can be rebuilt at any point.

## Style of findings

- "Drawing shows" states facts: "Clear opening dimensioned 850 between door
  stop and leaf (A-201, grid C4)". It doesn't say "seems OK".
- Actions are short and specific and can be pasted into an RFI.
- Plain Australian English. No jargon that the design team wouldn't use.
