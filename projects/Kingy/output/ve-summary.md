# Kingy (Uniting Kingscliff): value engineering review, run 1 (08/12/2026, revised 09/12/2026)

Prices, rates and BOQ values are Confidential and are not in this file. They are held on the hub
(Value engineering section) and in the git-ignored `output/ve/` working files.

## Scope
Structure and ground, earthworks and spoil, facade and Section J, waterproofing, acoustics and
partitions, finishes, BOQ allowances and preliminaries. Pricing baseline: the job's rated BOQ
(CostX sheet), which reconciles. The two VE credits already in the BOQ (Ritek in lieu of formwork,
basement raft slab) were not re-claimed.

**Not reviewed:** services (no services drawings or specs).

## Register
47 items in total.
- **Opportunities (31):** 1 Probable, 17 Possible, 8 Check only, 4 Rate only, 1 Lever only.
  Only Probable and Possible items count toward the totals.
- **Scope risks (16).**

152 review rules were checked:

| Outcome | Rules |
|---|---|
| Finding raised | 23 |
| Reviewed, no finding (screening level) | 68 |
| Blocked, missing evidence (services, procurement, programme) | 60 |
| Incomplete source rule | 1 |

## Main opportunities
- **VE-009 Spoil disposal carried twice.** The civils cut rate includes disposal of surplus
  material, yet the same 13,200 m3 is also an ADCO provisional sum. VE-010 (retest the
  provisional-sum rate) is the alternative if the civils tenderer won't confirm.
- **VE-001 / VE-011 / VE-012 Piling platforms.** Priced at 1000 mm thick over about 14,250 m2,
  where the geotech suggests a 150–250 mm working platform. The basement mat area also exceeds
  the footprint.
- **VE-002 / VE-003 Secant wall toe and dewatering basis.** The geotech says sheet piles may be
  cheaper, and dewatering is priced as for an open excavation.
- **VE-004 / VE-005 Pile design.** Load testing could raise the geotechnical reduction factor
  above 0.48. Retest as CFA or screw piles.
- **VE-024 Basement soffit insulation.** The J1V3 report removes it for the RAC. Buildings A, B
  and C need checking under BASIX.
- **VE-025 Balcony waterproofing over-measured.** This is the one Probable item.
- **VE-020 / VE-023 Facade.** Change glass-infill balustrades to flat bar, and curved precast
  to faceted units.
- **VE-026 to VE-029 Wet-area membrane heights and partitions.** Rate differences between
  buildings, too many wall types, and ILU laundry walls the acoustic engineer says are over-specified.

## Main risks
- **VE-R03 / VE-R04 Acid sulfate soil and spoil.** ASS treatment is marked "Incl" with nothing
  covering it, and the spoil volume and bulking are understated.
- **VE-R01 / VE-R02 Dewatering and piles.** Dewatering approvals and effluent treatment aren't
  priced, and core pile lengths are "TBA" against an older geotech report.
- **VE-R05 FER Performance Solution 12.** Its cavity barriers and mineral-wool packing are not
  in the BOQ.
- **VE-R07 / VE-R08 Glazing.** RAC glazing is priced as single clear low-iron, against J1V3
  SHGC ≤ 0.33 with a 2.3% margin. Skylights don't meet the BASIX U-value.
- **VE-R13 / VE-R14 Acoustics.** Acoustic-rated access panels and ILU tile underlay are not priced.
- **VE-R15 / VE-R16 Waterproofing.** Spec items have no BOQ line, and the waterproofing design
  register has gaps.

## Gaps (documents needed)
- Services drawings and specs
- BASIX / NatHERS / ESD report for Buildings A, B and C
- Civil drawing C-10
- DA consent conditions and the dewatering approval
- Programme and preliminaries build-up
- RAC window schedule and BG&E glass schedule
- Client finishes specification

## Queries on the documents
- The Section J report names the site "Logan Central QLD".
- The waterproofing register carries template rows from another job.
- The file labelled "JLL Materials Specification" is a waterproofing materials spec (WIR-NC-0333).

## Revision 09/12/2026, after the team's VM register

- **VE-013 withdrawn.** BOQ row 389 is surface water treatment hire, not post-construction
  monitoring (team's dewatering build-up). The estimator should relabel the line.
- **VE-003 restated.** Dewatering is a 65-week quote spread across C.2 to C.7. The idea is now to
  switch it off once the ground floor resists uplift.
- **VE-007 downgraded.** ADCO has already answered the QS on the capping beam rate. All that
  remains is to check the spoil isn't priced twice.
- **Three checks on the team's items:**

  | Item | Team item | Problem |
  |---|---|---|
  | VE-R17 | 106 | It removes EV sprinklers the FER requires (FER Rev 02 p.46) |
  | VE-R18 | 125 | It relies on a J1V3 report that covers only the RAC |
  | VE-R19 | 108 | The admix in lieu of the membrane needs the waterproofing consultant (spec p.88) |

- **Every item rewritten in four plain lines:** the money, the saving details (or, for a risk, what's not
  covered), how it was found, what to do.
- **Rule outcomes rebuilt.** Rules not actually tested are now "Not yet reviewed" (154), instead
  of the earlier bulk "reviewed, no finding". This includes services rules the team found
  savings on (aluminium submains R-014, lighting R-013).
- **Team list loaded.** The team's 124 items are loaded as Kingy ideas on the hub, with the
  checks above against the matching items.
- **Trades nobody has reviewed yet** (each over 0.5% of the BOQ): ADCO design fees,
  reinforcement fix, post-tensioning, lifts, modular construction, door supply, control joints.

## Run 2 (09/12/2026): the trades run 1 didn't cover, reviewed blind

Six reviewers, one per trade group, each told to read every BOQ line in its trades plus the
reports and drawings. They were **not** shown the team's VM register, the lessons from it or
the run-1 findings, so the result is a fair test of what the tool picks up on its own.

- **177 new items: 149 savings (21 of them client options) and 28 risks**, VE-032 to
  VE-180 and VE-R20 to VE-R47. Seven duplicates found by two reviewers were merged.
- By trade group: electrical, lifts and fire 24, hydraulics, mechanical and ff&e 27, external works and landscape 44, fit-out and finishes 39, structure and masonry 31, commercial and scope 12.
- **Every BOQ trade over 0.5% of the cost is now covered** (`ve.py check` passes), against
  seven unreviewed after run 1.
- **Rule outcomes:** 55 rules now have a finding, 13 were tested with no finding, 14 don't
  apply, 23 are blocked, and 90 are still not yet reviewed.
- **Checked by hand before publishing:** the "Explicitly excluded" lines (VE-172) really are
  in the tender total; security is priced only to the basement and Building A (VE-R20); the
  PV plinths are a 200 mm slab under the whole array area (VE-032).
- VE-181 (cost by part of the scheme) was taken off the register: it's reference
  information, not a saving. It is kept in the git-ignored `output/ve/cost-by-part.txt`.

### Biggest new items (values on the hub only)

- VE-172: lines marked "Explicitly excluded" are still in the tender total.
- VE-R20: no security priced for Buildings B, C and RAC.
- VE-163: masonry "potential under-measure" allowances to confirm by remeasure.
- VE-115: plasterboard ceiling rates to retest.
- VE-150: one soffit formwork rate used for both 200 mm floors and the transfer slab.
- VE-148: concrete for hobs, upstands and core lids priced at over three times the slab rate.
- VE-144: door installation rates in the partitions package to retest.
- VE-167: temporary commercial kitchen.
- VE-116 / VE-117: cheaper R3.5 ceiling insulation in place of Kooltherm board.
- VE-032: PV plinths as discrete pads.
- VE-175 (client option): defer Building A to Stage 2.

### How run 1 + run 2 compare with the team's register

See `ve-run2-comparison.md`. Of the team's 82 distinct ideas (124 rows, many repeated per
building), the two runs found 29, partly found 14 and took the opposite view on 1. They
missed 38. On the hub, each team item now says "Did Claude find it?".

## Pricing the unpriced items (09/12/2026): Claude estimates

The 45 items left "not priced" after run 2 were priced as Claude estimates (method in
docs/ve.md). The quantity comes from the drawings (confirmed scale only), the BOQ or a stated
assumption. The rate comes from the BOQ first, then published market prices (generic web
searches only, with links and dates). Each item on the hub shows its workings, range,
assumptions and sources. Values are on the hub only.

- **41 priced, 4 still unpriced:**
  - VE-005: no evidence of a saving; the BOQ piling rates already look keen; downgraded to Check only.
  - VE-008: the N50 supply rows carry no rate.
  - VE-028: duplicate wall codes already share a rate; the TBC build-ups need the re-rated schedule.
  - VE-R45: the tender conditions' novation clause is needed.
- **Confidence:** 1 High (VE-R17), 7 Medium, 33 Low. Many market rates are thin, so labour,
  fees and specialist rates are labelled ASSUMPTION in the workings.
- **Estimates are totalled on their own line** on the hub, never added to the BOQ-priced totals.
  VE-001 and VE-012 overlap (a thinner mat leaves less to reuse). VE-R17 to VE-R19 only arise if
  the team's items 106, 125 and 108 are adopted.
- **Corrections found while pricing:**
  - VE-R31: the pool plant is in an enclosed basement room, so the risk is vents and mounts, not an outdoor screen.
  - VE-R40: the flooring headings say "complete with preparation", so the item is now "confirm the rates include grinding and levelling over PT slabs".
  - VE-R44: the temporary-works strengthening allowance is two rows under Building A, not one per building.
  - VE-R30: the landscape BOQ uses the landscape legends and planting plan; only some items were measured from the civil sheet.
  - VE-R01: treatment is already in BOQ row 389 (surface water treatment hire), so the gap is approvals, testing and reporting.
- **Queries raised while pricing:**
  - Building B laundry walls look under-measured.
  - Building A access panel rate is higher than elsewhere.
  - RAC wall panelling height may be over-measured.
  - The RAC curved precast is priced at the straight rate.
  - The flyscreen / security screen note also applies to the RAC.

## Protocol 2 (09/12/2026)

After a critical review of the VE method, protocol 2 was added (`docs/ve.md`). This register was made
under protocol 1, so the new checks are reported on the hub as open gaps, not errors:

- **Totals now count each overlap group once.** 41 items save on, or expose, scope that another item
  already counts. They are shown as alternatives and no longer added to the totals.
- **Every cited BOQ row was checked against the BOQ:** 970 distinct rows. All exist. One item
  (VE-057) cited one row where the quantity came from three or four; the citation was corrected.
  Confidence values were normalised (35 items).
- **Constraints register:** `constraints.json` was seeded with 222 verbatim constraints from the FER,
  the BCA report and the access report. The DA consent, BASIX/NatHERS, Section J, acoustic and brief
  constraints are still to add; the DA consent and brief aren't in the pack.
- **Still open on every item:** implementation cost, programme effect, compliance and constraints
  check, whole-of-life and end-user effect, deadline, knock-on effects, quantity check (items of
  $50k or more) and independent verification. The design-level pass hasn't been run, and the
  finishes, lighting, services, civil and landscape schedules, DA consent and brief were never
  requested.
- **Benchmark:** runs 1 and 2 were blind. The library now holds 56 rules learnt from Kingy, so any
  further Kingy run is open-book.

## Protocol 2 rework (09/12/2026): register now passes protocol 2

The register was brought up to protocol 2 and now passes `ve.py check` with no errors and no gaps.
Values are on the hub only.

- **Every item enriched.** Agents working trade by trade filled the protocol-2 fields on all items:
  cost basis, implementation cost, programme effect, compliance and constraints, whole-of-life and
  end-user effect, knock-on effects, deadline, consultant and quantity check.
- **Second passes and the design-level pass.**
  - Preliminaries and piling had a second pass (both now at 2 passes).
  - The design-level pass answered every design question.
  - Together they gave 15 new items: VE-181 to VE-191 and VE-R48 to VE-R51.
  - Four repeated existing items, so they were folded into VE-001, VE-002, VE-012 and VE-R02.
  - One priced the unpriced VE-005 and replaced its content.
- **Independent verification of every priced item.**
  - Eight verifiers tried to break 224 items: 62 Confirmed, 151 Corrected and 12 Rejected.
  - The 12 rejected items are withdrawn, each with its reason: VE-004, 011, 039, 042, 058, 084,
    167, 172, 177, 186, R34 and R41.
  - Corrections were applied mechanically from the verifiers' files, and the title amounts were
    recomputed.
  - VE-119's external render was split out as VE-192, because it changes the approved external
    finishes.
- **Overlap groups corrected.** Many groups held items that price different rows, so their savings
  add rather than replace each other. These were taken out of their groups so they count:
  - the pool items;
  - the GRC edges;
  - masonry and shotcrete;
  - tiling by building;
  - the render items;
  - the shower screens;
  - the metal roofs.

  Where items really are alternatives, a lead is set:
  - VE-001 leads the piling mat;
  - VE-005 leads pile type;
  - VE-185 leads pile capacity;
  - VE-156 leads the precast edges;
  - VE-182 leads the temporary kitchen.

  The double count between VE-146 and the metal-roof items is removed.
- **Constraints register.** It holds 369 entries. Seven consent conditions the verifiers found
  missing were added verbatim: C3, C13(a), C14, C27, E3, E4 and E16.
- **Tool fix.** The BOQ import labelled priced rows that mention "by others" or "excluded" (e.g.
  "connection by others") as "Explicitly excluded". Such rows are now Priced and flagged
  part-excluded. 20 Kingy rows were relabelled, which is what caused the false VE-172 and VE-R34.
- **Still needed from the team:**
  - the time-related preliminaries per week, so the two items with programme weeks can be priced
    (hub, Review inputs);
  - a decision on the Approved AI Tools Register for the BOQ;
  - the missing inputs: finishes, civil, landscape, electrical, mechanical and hydraulic drawings,
    the brief, ADCO's tender clarifications and the acoustic report requirements.

## Lessons rerun (14/12/2026, after the flat-plate soffit miss)

- **Every lesson answered.** All 220 lessons in the library (164 from the VE workbook, 56 from
  the team register) now have a result, shown one by one on the hub's Lessons learnt view and in
  the Excel download's "Lessons learnt" sheet.

  | Result | Lessons |
  |---|---|
  | Finding raised | 141 |
  | Reviewed, no finding | 27 |
  | Not applicable | 20 |
  | Blocked (input missing) | 31 |
  | Unclear | 1 (R-079) |

- **Every "no" checked twice.** All 78 "no" answers were re-checked by a separate reviewer.
  One was overturned: R-013 is covered by VE-049. Each "reviewed, no finding" lists the BOQ rows
  it looked at and why none of them is a saving.
- **New items.** 37 items were added: VE-193 to VE-214 and VE-R52 to VE-R66. The checkers
  withdrew two of them, VE-194 and VE-197.
  - VE-206 is the flat-soffit item: a flat soffit under the wet-area set-downs in Buildings A,
    B and C. It answers lessons R-006, R-185 and R-027.
- **Leads to follow up:**
  - the robe mirror at row 5821 may duplicate rows 5707 and 5708;
  - VE-203 (delete the generator) must be checked against DA condition F23 (flood).
