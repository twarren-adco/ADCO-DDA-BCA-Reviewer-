# Kingy: compliance pre-check, test run (30/11/2026)

A pre-check of the drawings, not a compliance assessment or certification.

## How this run differs from a full review

The standards library (NCC 2022 A2, AS 1428.1) is not connected yet, so no
requirement was taken from the library. Requirements in the register are quoted
word for word from the consultant reports, with report, item and page, and each
is marked "test run: not yet checked against the library". Where no report
quotes the requirement, the item is "NOT IN LIBRARY" / Unable to verify.

## Scope

- Building: RAC (Class 9c), tender issue Rev C4 to C6, 24/07/2026.
- Checklist sections: 2 Doors (door schedule and types), 4 Sanitary facilities
  (common and household accessible WCs), 5 Stairs and balustrades (FS RAC 1 to 4).
- Reports read first: FER Rev 02 (ADP, 29/07/2026; 15 Performance Solutions
  extracted to `performance-solutions.json`), SWP BCA report R2.1 (Aug 2026),
  purple apple access report Rev 4 (5/11/2024). Extracts in `report-extracts/`.
- Not in scope this run: Buildings A, B, C; egress travel distances; car parking;
  hearing augmentation; signage; ramps (no pedestrian ramps on the RAC stair sheets).

## Checked and not raised

- Household accessible WCs (HHF06 North / South): mirror images, so one left-hand
  and one right-hand per level. The access report's concern (8.20, both right-hand)
  is resolved on the tender set.
- RAC bedroom entry doors: type D52.C, 1210 clear (access report cites 1070).
  D52.A (870 clear) serves utility / linen / clinical rooms, not bedrooms.
- Stair handrails noted 900 (within 865 to 1000 quoted by SWP D3D22, outside the
  20 mm margin). 2R + G = 629 (550 to 700). Flights at most 16 risers (max 18).
- Stair riser counts agree with the floor-to-floor heights (e.g. 19 x 189.5 = 3600).
- Fire stair widths reduced by hydrants: covered by FER Performance Solution 14
  (800 mm assessed); pinch widths not measured this run.

## Top issues

- STR-001 Non-compliant: FS RAC 4 Level 3 top-landing barrier dimensioned 900
  (1 m required as quoted by SWP); still open from SWP 10.1 item 7.
- FIR-001 Not shown: vision panels to RAC 1/3/4 stair discharge doors, a condition
  of FER Performance Solution 4.
- STR-002 / STR-003 No construction tolerance: risers up to 189.5 (limit 190) and
  goings at 250 (limit 250).
- DOR-001: accessible WC doors 865 clear; confirm 850 vs 870 minimum.
- GEN-002: the FER assessed the 50% set of 23/01/2026, not the tender set, and has
  internal inconsistencies (22 noted in `performance-solutions.json`).

## Information gaps / suggested RFIs

See the Action column of the register (13 items). Clear openings missing for
external doors D04.C/D/E; contrasting nosings not shown; bollards at the porte
cochère not shown.

## Measurement basis

Printed dimensions and schedule values only; no geometry was measured this run.
