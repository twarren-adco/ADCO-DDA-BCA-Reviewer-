# Value engineering (VE)

The fourth tool. It reuses the project facts, drawings, scale engine, take-offs,
mark-ups and compliance issues, and adds findings: **opportunities** (ways to cut
cost without losing what the client, the DA or the brief requires) and **scope
risks** (work the pricing may not cover). Claude proposes; the project team
decides. Read this when a request starts with "Run the VE review on <job>".

## Data handling first

Rates, BOQ values, tender sums and subcontractor prices are **Confidential**
under the ADCO AI Acceptable Use Policy, and the hub's own sidebar says not to enter
prices. Before importing a live BOQ or estimate, flag this once to the user and
suggest a de-identified copy or a check of the Approved AI Tools Register. Without
a baseline, the review still runs: quantities come from take-offs and every rate
is an assumption, labelled as such. Never commit BOQ data: `projects/*/output/ve/`
and `*BoQ*.xlsx` are git-ignored.

## Pricing is per project

A BOQ or estimate belongs to one project only (the Kingy rated BoQ applies to
Kingscliff and nothing else). Each project's VE review needs its own: the user
uploads it on the hub's Drawings tab (spreadsheets are stored under `pricing/`,
as base64 text parts) and picks it in Value engineering, Review inputs. Restore it
like any other file (`dropzone.py plan --only pricing/<file>`, then `restore`); it
lands in `projects/<job>/pricing/` (git-ignored). Never reuse another job's BOQ
rates as if they were this job's; benchmark rates from elsewhere are assumptions
and say so in `rate_source`.

Known layout: the CostX export (Kingy): sheet `CostX`, header row 4,
`--cols code=A,desc=B,qty=C,unit=D,rate=E,amount=H,subtotal=I,element=N,bldg=R`.
Numbers are stored as text; leaf totals are in H and subtotals only in I. On
08/12/26 this reconciled exactly (5,176 leaf rows) with the two VE/VM credits at
rows 10610 to 10611. Another job's export may differ: check the header row and
columns before importing.

## Lessons from Kingscliff run 1 (09/12/2026)

The team's own VM register for Kingscliff had about 128 items; run 1 found about 8
of them. The causes, and the rules that now stop them:

1. **Rules were signed off without being tested.** 68 rules were marked "reviewed,
   no finding" in bulk; the team then found savings on several of them (columns,
   slab profile, lightweight roof, Xypex in lieu of tanking). Now `ve.py check`
   refuses "Applicable - reviewed, no finding" or "Not applicable" without the
   rule's own evidence (doc + page/sheet/row/clause) and a note. A rule nobody
   tested is `Not yet reviewed`, and says so on the hub.
2. **Services were marked blocked because there were no services drawings.** The
   BOQ priced them. **A BOQ line is evidence.** Where drawings are missing but the
   BOQ prices the scope, raise the item from the BOQ (status Possible or Rate
   only) and say what drawing would confirm it. "Blocked" is only for scope with
   neither drawings nor BOQ lines.
3. **Whole trades were never looked at** (landscape, joinery, FF&E, brickwork).
   Now `ve.py coverage <job>` lists every BOQ trade by value, and `ve.py check`
   fails while a trade over 0.5% of the BOQ has no finding and no reasoned entry
   in `coverage.json` `trades` ({trade: {status, note}}). Give each review agent
   a list of trades, not a list of topics.
4. **Brief changes were left out.** Deleting a building, a pool or a basement are
   the client's choices but belong on the register: `client_option: true`,
   `contract_status: "Departure required"`, category B. They show on the hub as
   client options and never count in the totals.
5. **ADCO's own tender documents weren't read.** At intake also read, if
   uploaded under `pricing/` or `reports/`: the tender clarifications and
   qualifications, the trade quote build-ups (e.g. dewatering), the CostX
   returnable, and any client or QS queries with ADCO's responses. A BOQ line's
   label can be wrong (Kingy row 389 "post-construction groundwater monitoring"
   is surface water treatment hire): check the build-up before calling it a saving.
6. **Earlier VM lists teach the next job.** When the team shares a project's VM
   register, write its generic lessons (no names, no prices, no quantities) to a
   JSON list and run `ve.py rules add <file>`; they join the library as rules
   with `origin: "register"` and survive a re-import of the workbook. Load the
   project's own list into `ve/<job>/ideas` so the next run checks each item
   against the reports (e.g. a deletion that breaks a Performance Solution).

## Lessons from Kingscliff run 2 (09/12/2026, blind test)

Run 2 reviewed every trade without seeing the team's register. Together with run 1 it
found 29 of the team's 82 ideas, partly found 14 and missed 38
(`projects/Kingy/output/ve-run2-comparison.md`). It also found large items the team
didn't have. What each review agent must now do as well:

7. **Products, not just rates.** For every product family priced inside a $/m2 rate
   or an item rate (light fittings, AC units, exhaust fans, pipework, tanks, tiles,
   joinery carcasses, cladding boards), propose an equal, cheaper product, even when
   the schedule isn't in the pack. Say which schedule would confirm it.
8. **Read the structural drawings as design.** List fold lines, set-downs, column and
   wall sizes, cores that change size, precast vs in-situ, transfer zones and the
   basement level, and ask whether each could be simpler.
9. **Read the joinery elevations.** Waterfall ends, door heights, handles, overhead
   doors, laundry joinery and headboards are only visible there.
10. **List every amenity as a client option** (generator, DAS, sculptures, boulders,
    shade structures, TVs, feature lighting, water features, pool) and every
    commercial risk that could be transferred (weather, escalation).
11. **A pure deletion still needs its workings.** Record the alternative as an explicit
    zero line ({desc: "Nothing: line deleted or not needed", qty 1, unit item, rate 0});
    an empty alternative counts as unpriced.
12. **Rule evidence is a list of {doc, page|sheet|row|clause}**, never free text.

## Pricing an unpriced item: Claude estimates (owner's direction 09/12/2026)

"Not priced" is a last resort. Where the BOQ doesn't give the number, estimate it and show the
workings:

1. **Quantity:** printed on the drawings or schedules; else measured from vector geometry on a
   sheet with a confirmed scale (CLAUDE.md hierarchy); else the BOQ quantity for the element; else
   a stated assumption with a wide range.
2. **Rate:** the job's own BOQ rate for the item (cite the row); else a comparable BOQ rate,
   adjusted (show the adjustment); else a published market price (page title, URL, date read).
   A supplier price is usually supply only: add labour and say where it came from.
3. **Record it** as `estimate: {by, date, confidence (Low|Medium|High), method, assumptions,
   sources: [{what, ref | url + accessed}], lines (risks)}` with full cost lines (qty_source and
   rate_source on every line) and a range (`cost.range` or `exposure` low/base/high). `money`
   says "Claude estimate". `ve.py check` rejects an estimate without these.
4. Estimates are totalled **separately** (`estimated_savings`, `estimated_exposure`) and never
   added to the Probable / Possible / exposure totals priced from the BOQ. The hub shows them on
   their own line, with the workings and sources in the item pane.
5. **Web searches are generic.** The BOQ and project are Confidential: never put the project,
   client, address, consultants, quantities or BOQ rates into a search or URL.
6. If an item can't honestly be estimated (a lump sum with no description), leave it unpriced
   and say what would price it.

## Writing each item plainly (owner's direction 09/12/2026)

Every finding has four plain lines (owner's direction 09/12/2026), and `ve.py check` rejects an item without them:

- `money`: "Saving about $1.45M (BOQ row 10566 deleted)", "Risk about $117k,
  range $0–$234k", or "Not priced: needs <who/what>".
- `what`: shown as **Saving details** on an opportunity (what changes, where, and
  why it costs less) and **What's not covered** on a risk (what the pricing misses
  and why it matters). 1 to 3 short sentences, with BOQ rows and document pages
  inline. Explain a technical term the first time. A saving is an opportunity,
  not a fault: don't word it as something wrong with the design.
- `how_found`: one sentence: what was compared with what.
- `action`: one sentence: who does what.

The `title` starts with the money: "Saving about $40k: balcony fabric is
over-measured", "Risk not priced: acid sulfate soil treatment has no price",
"Client option, saving about $6.1M: delete Building A", "Withdrawn: ...". Round
under $100k to the nearest $1k, above that to two significant figures.

## Where things live (hub database)

| Path | Written by | Holds |
|---|---|---|
| `ve/<job>` | page (`settings`: target, baseline, baseline_location, margin_pct, lump_sum, must_not_change, notes), session (`last_run`, `counts`, `maturity`, `package`) | inputs from Review inputs; last run summary |
| `ve/<job>/findings/<id>` | session writes `ai`; page writes `user` | one finding. **A run never changes `user`** (decision, realisation, status_key, owner, notes, selected) |
| `ve/<job>/ideas/<id>` | page (Add idea); session sets `status`, `finding_id` | the user's own ideas |
| `ve/<job>/coverage/_summary` | session | `areas` [{area, status, note}], `trades` {BOQ trade: {status, note}}, `rule_outcomes` {outcome: n}, `gaps` [...], `sources` [{doc, revision, note}], `boq` {file, reconciles} |

Working files: `projects/<job>/output/ve/` (`findings.json`, `boq.json`,
`coverage.json`, `rules.json`), git-ignored.

## Procedure

1. **Intake.** Session-start steps from CLAUDE.md (restore drawings, progress).
   Read project facts, consultant reports (DA conditions, Performance Solutions:
   a VE change must not break one), and with ArtifactData: `ve/<job>` (settings:
   target, baseline, `must_not_change`, notes), the `ideas` collection, and the
   existing `findings` collection saved to `.tmp/ve-hub/ve/<job>/findings/` (for
   `if_version` and the user parts). Reuse `takeoffs/<job>/items` and
   `registers/<job>/items`.
2. **Review rules.** If `ve/rules-library.json` exists (`ve.py rules import
   "<checklist>.xlsx"`), turn each distinct record into a project question and
   record an outcome for each in `rules.json` (`{"outcomes": [{rule_id, outcome,
   note, evidence, finding_ids}]}`): `Applicable - finding raised` (with
   `finding_ids`), `Applicable - reviewed, no finding` or `Not applicable` (each
   with its own `evidence` and a `note` saying what was checked), `Blocked -
   missing evidence` (neither drawings nor BOQ lines), `Incomplete source rule -
   clarification required`, or `Not yet reviewed`. Never assign outcomes in bulk
   by category. Hand each review agent the rules for its trades and have it
   return an outcome per rule.
3. **Pricing baseline (optional).** `python3 tools/ve.py boq import <job>
   <file> --sheet <sheet> --cols code=A,desc=B,qty=E,unit=F,rate=G,amount=I
   --header-row N [--total X]`, then read the reconciliation. Leaf rows only;
   subtotals come from SUM formulas or "total" wording. Keep the statuses apart:
   Priced, Included elsewhere ("Incl"), Composite allowance, Provisional sum,
   Not applicable ("N/A"), Explicitly excluded, Unpriced, Zero-priced, Coverage
   unresolved. Credits already in the BOQ are listed once and never claimed
   again as savings. If it doesn't reconcile, say so in coverage and use the
   BOQ as indicative only.
4. **Find opportunities and scope risks**, trade by trade, from the drawings at
   confirmed scales (CLAUDE.md measurement hierarchy), the take-offs and the
   BOQ. Check each idea in `ideas`: it becomes a finding (`origin: "user"`,
   `idea_id`) or gets `status` "Not taken forward: <reason>".
5. **Write `findings.json`**: `{"run": {"id", "date", "scope"}, "findings":
   [...], "shared_costs": [...]}`. Each finding:
   - `id` (`VE-001`, risks `VE-R01`; keep ids stable across runs), `kind`
     (`opportunity` | `risk`), `type` (Optimisation, Substitution, Quantity
     correction, Contradiction, Scope gap, Method / programme, Commercial),
     `title`, `trade`, `location`, `current_requirement`, `proposal` (for a
     risk: what may be missing), `next_action`;
   - for opportunities, the team's register fields (VE Output Register.xlsx):
     `category` (A – Consequential to existing VM, B – Design / method VM,
     C – Estimate allowance tightening, D – Preliminaries, E – Commercial lever,
     F – Market retest) and `status_key`: Probable (evidence in our own documents
     or price, low design risk), Possible (needs consultant, client or trade
     partner input), or Check only / Rate only / Lever only / Upside only, which
     are excluded from totals (e.g. a programme-week rate or the margin is a
     lever, not a saving). `meets_spec` answers "Does VE still meet
     specifications?";
   - `evidence`: [{`doc`, `sheet` | `page` | `row` | `clause`, `note`}]. A file
     name alone is not evidence;
   - `cost`: {`baseline`, `alternative`, `implementation`, `programme_benefit`}:
     lines of {`desc`, `qty`, `unit`, `rate`, `rate_source`, `qty_source`} or an
     agreed `amount`; optional `range` {`low`, `high`}. Risks use `exposure`
     {`low`, `base`, `high`} instead;
   - `confidence` (High / Moderate / Low), `compliance_status` (Evidence
     supports / Technical verification pending / Does not satisfy),
     `contract_status` (Meets requirement / Departure required / Unresolved),
     `assumptions`, `risks`, `programme`, `quote` (verbatim), `rule_ids`,
     `dependencies` {`requires`, `excludes`, `overlap_group`}.
   Money rules: net = baseline − alternative − implementation + evidenced
   programme benefit; positive is a saving in `findings.json` and on the page.
   The Excel export follows the team's register: net trade, negative = reduction,
   contract value = net × (1 + margin) from Review inputs; escalation and DD
   contingency are not re-run. A missing quantity, unit or rate
   makes the finding **Unpriced, never zero**. Count each cost or credit once;
   findings on the same scope share an `overlap_group`.
   A change that needs a DA modification, departs from a Performance Solution
   or the brief, or isn't in `must_not_change`'s spirit is `contract_status:
   Departure required`, not hidden.
6. **Check and publish.** `python3 tools/ve.py check <job>` (fix every error),
   write `coverage.json`, then `python3 tools/ve.py publish <job> [--head-exists]`
   and send the printed writes with ArtifactData in batches (each existing
   finding is a `set` that copies the `user` part back, pinned with `if_version`).
   Update `ideas` and the progress strip. Never delete a finding that has a user
   decision: mark it `withdrawn_by_review: true` with a reason instead.
7. **Summary.** `projects/<job>/output/ve-summary.md` (no prices if it will be
   committed): scope, sources, coverage gaps, top opportunities and risks, what
   needs a consultant. Commit only files without rates.

## Tests

`python3 -m pytest tests/test_ve.py` (synthetic fixtures only).
