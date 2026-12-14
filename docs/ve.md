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

- `money`: "Saving about $250k (BOQ row 1234 deleted)", "Risk about $80k,
  range $0–$160k", or "Not priced: needs <who/what>".
- `what`: shown as **Saving details** on an opportunity (what changes, where, and
  why it costs less) and **What's not covered** on a risk (what the pricing misses
  and why it matters). 1 to 3 short sentences, with BOQ rows and document pages
  inline. Explain a technical term the first time. A saving is an opportunity,
  not a fault: don't word it as something wrong with the design.
- `how_found`: one sentence: what was compared with what.
- `action`: one sentence: who does what.

The `title` starts with the money: "Saving about $40k: balcony fabric is
over-measured", "Risk not priced: acid sulfate soil treatment has no price",
"Client option, saving about $2.0M: delete one building", "Withdrawn: ...". Round
under $100k to the nearest $1k, above that to two significant figures.

## Where things live (hub database)

| Path | Written by | Holds |
|---|---|---|
| `ve/<job>` | page (`settings`: target, baseline, baseline_location, margin_pct, prelims_week, lump_sum, must_not_change, notes), session (`last_run`, `counts`, `maturity`, `package`, `protocol`, `protocol2_gaps`, `shortlist`, `top_risks`, `alternatives`, `sources`) | inputs from Review inputs; last run summary |
| `ve/<job>/findings/<id>` | session writes `ai`; page writes `user` | one finding. **A run never changes `user`** (decision, realisation, status_key, owner, notes, selected, grade, grade_reason, actual_net) |
| `ve/<job>/ideas/<id>` | page (Add idea); session sets `status`, `finding_id` | the user's own ideas |
| `ve/<job>/coverage/_summary` | session | `areas` [{area, status, note}], `trades` {BOQ trade: {status, note}}, `rule_outcomes` {outcome: n}, `gaps` [...], `sources` [{doc, revision, note}], `boq` {file, reconciles} |

Working files: `projects/<job>/output/ve/` (`findings.json`, `boq.json`,
`coverage.json`, `rules.json`), git-ignored.

## Protocol 2 (owner's direction 09/12/2026, after the critical review)

A run sets `run.protocol: 2` in `findings.json`. `ve.py check` then refuses to publish until
everything below is in place. Registers made earlier (Kingy runs 1 and 2) are protocol 1: the
same checks run and are reported as **gaps** (counts on the hub), not errors.

| Gap it closes | What every item (or the run) must now carry |
|---|---|
| Overlaps counted twice | Totals count one item per `overlap_group` (the one marked `dependencies.lead`, else the largest). The others show as "alternatives", never added in |
| Savings without the cost of making the change | `cost.implementation` on every opportunity: redesign, re-certification, approvals, re-testing. A genuine nil is one explicit zero line saying why |
| Time ignored | `programme {effect_weeks (+ delay / - saving), critical_path, note}`. A critical-path change needs a line marked `programme: true` (weeks x time-related preliminaries per week) in `implementation` (delay) or `programme_benefit` (saving) |
| Mixed cost bases | `cost.basis`: BOQ rate (as priced) / BOQ rate, adjusted / Subcontract quote / Market price, installed / Market price, supply only + labour added / Mixed. Supply prices need labour, delivery and GST treatment stated in `rate_source` |
| BOQ rows never checked | Automatic: every cited row must exist; a line citing one row with no adjustment must match its rate (within 1%) and not exceed its quantity. Say the adjustment in `rate_source` ("row 9564 rate plus 20% for ...") |
| Compliance asserted, never checked | `compliance_status`: Evidence supports / Technical verification pending / Does not satisfy / Not affected. "Evidence supports" needs `compliance_refs [{doc, clause or page, quote}]`, copied verbatim from `standards/` (`standards.py search`) or a report, never from memory. `meets_spec` is one of Yes / Yes, subject to approval / No - departure / Unknown - needs verification / Not applicable, with detail in `meets_spec_note` |
| No constraints register | `projects/<job>/output/constraints.json` before any idea (see Constraints). Every item lists `constraints [{id, effect}]`, effect Not affected / Kept / Changes - approval needed / Breaks; changes or breaks force `contract_status: Departure required` |
| Cost cutting, not value | `whole_of_life {effect Lower/Same/Higher/Unknown, note}` (maintenance, durability, replacement) and `end_user {effect None/Minor/Significant/Unknown, note}` (residents, operator, staff) |
| Knock-on effects missed | `knock_on [{trade, effect, finding_id}]`, or `[]` with `knock_on_note` saying what was checked |
| Scope risks are opinion | `exposure.probability` Low/Medium/High. A "Scope gap" needs `boq_search {terms, hits, note}` from `ve.py boq search`, which also finds Incl, N/A and zero lines |
| BOQ quantities reused unchecked | Any item worth $50k or more: `qty_check {method: Printed dimension / Take-off (confirmed scale) / Schedule / BOQ quantity checked against drawings / Not possible, ref, note}`. "Not possible" caps confidence below High |
| Self-checked items | `verification {date, result Confirmed/Corrected/Rejected, checks, note}` on every priced item and client option, from an independent verifier (see Verify). Rejected items are withdrawn or reworked |
| 227 items, no order | `deadline {stage, note}` (the last stage the idea is still worth doing) on every opportunity; the hub's **Shortlist** shows the top 20 by net x likelihood (Probable 0.8, Possible 0.4), halved when a departure is needed |
| "Possible" with no owner | Every Possible item names `consultant {who, question}` |
| Confidence spelt seven ways | `confidence` is High / Moderate / Low (Medium is folded into Moderate) |
| Whole-building ideas missed | The design-level pass (below), recorded in `coverage.json design_pass` |
| Schedules missing, products guessed | `ve.py intake <job>` lists the 16 input types; ask for the missing ones before the scan, record each in `coverage.json inputs {key: {status Present/Requested/Not available, ref or note}}` |
| One run misses what another finds | Trades making up the first 60% of BOQ value get two independent review passes (`coverage.json trades[t].passes = 2`), merged before verification |
| Open-book runs reported as blind | `coverage.json benchmark: blind | open-book`; the check refuses "blind" when the library holds rules learnt from this job (`source_job`) |
| Confidential data | `coverage.json data_handling {boq_used, approval}`: where the Approved AI Tools Register decision is recorded. A warning shows on every check until it is |
| Stale findings | `ve.py stamp <job>` records the sha256 of every source and the BOQ in `run.sources`; `ve.py stale <job>` lists findings citing a changed source, which get `needs_review` |
| No measure of usefulness | Team grade on each hub item (Accept / Accept with changes / Already known / Reject + reason); `ve.py precision <job>` reports it. Ask the team to grade at least 30 items per job |
| Estimates never tested | The hub's "Quoted / actual net" field on each item; `ve.py calibration <job>` writes the % error by trade to `ve/calibration.json` (no prices). Adjust the next job's estimates by it and say so |

### Constraints

Before ideas, read the DA consent, the approved plans list, every consultant report and the brief,
and write `projects/<job>/output/constraints.json` (no prices; commit it):

```json
{"constraints": [{"id": "C-01", "type": "DA condition", "source": {"doc": "DA consent", "page": 12, "clause": "Condition 34"},
  "text": "<verbatim>", "applies_to": ["facade", "landscape"]}]}
```

Types: DA condition, Approved plans, Performance Solution, BASIX, NatHERS, Section J, Acoustic, Fire
safety, Accessibility, Brief, Operator, Planning, Geotechnical, Structural, Other. Copy each
Performance Solution's conditions from `performance-solutions.json`. Hand each review agent the
constraints for its trades with the rules.

### Design-level pass (before the trade passes)

One agent, whole-building view, answering each question in `ve.py`'s `DESIGN_QUESTIONS`
(D1 delete/defer/stage a building or basement; D2 basement extent and RL; D3 relocations; D4 grid,
transfers, column sizes; D5 fold lines and set-downs; D6 cores and stairs; D7 precast vs in-situ;
D8 facade ratio and articulation; D9 roof; D10 ground vs foundations; D11 unit-type count; D12
staging and preliminaries). Each gets an outcome (Finding raised with ids / Reviewed, no finding /
Not applicable / Blocked - missing evidence) and a note in `coverage.json design_pass`.

### Verify

After merging, run `ve.py verify-pack <job>` and give each pack to a verifier agent that did not
write the item. Its brief: try to break the claim. Re-open every cited BOQ row (is the label right?
check the build-up), the drawing or page, the quantity and the rate; check the constraints and
compliance refs; check implementation and programme are realistic; check it isn't already credited
(rows 10610 to 10611 on Kingy) or counted in another item. It returns Confirmed, Corrected (with
the correction) or Rejected (with the reason). Record it in `verification`.

### Lessons coverage (owner's direction 13/12/2026, after the flat-plate soffit miss)

Every lesson in `ve/rules-library.json` (workbook and team register) must get an answer, and
`ve.py check` fails a protocol-2 run until it does:

- **No lesson left untouched.** Every library rule needs an outcome in `rules.json`. `Not yet
  reviewed` and a missing outcome are errors. A lesson marked `Applicable - finding raised` whose
  findings are all withdrawn is re-opened.
- **A "no" needs proof.** `Applicable - reviewed, no finding`, `Not applicable` and `Blocked`
  answers carry `evidence` and a `note`. A note that admits the check wasn't finished ("not
  counted", "not checked sheet by sheet", "partially reviewed", "did not read") is rejected: finish
  it, or record `Blocked - missing evidence`. The same applies to design-pass answers.
- **The BOQ cross-check.** A `reviewed, no finding` answer lists `boq_terms` (regexes for what the
  lesson is about, e.g. `set-?down`, `downturn`). Every priced BOQ row that matches must be
  explained in `boq_considered: [{"rows": "897, 913-951", "why": "..."}]`. If the BOQ prices the
  thing the lesson says to remove, the answer is not "no".
- **Blocked names what is missing.** `needs_input` is an `INPUT_TYPES` key (e.g. `structural`), and
  it must not be marked Present in `coverage.json inputs`.
- **Every "no" is verified.** `ve.py verify-pack <job> --rules` writes one pack per "no" answer to
  `.tmp/ve/verify/<job>/rules/` (the lesson, the answer, the matching priced BOQ rows, the findings
  named). A verifier that did not give the answer tries to break it and returns
  `verification: {"result": "Confirmed"|"Corrected"|"Rejected", "checks": [...at least 2]}`.
  Design-pass answers other than `Finding raised` need the same `verification`. A Rejected answer
  is reviewed again.

Publishing writes every library lesson to `ve/<job>/rules/_outcomes` with its workbook sheet and
row, and the head's `lessons` block (total, answered, raised, no finding, not applicable, blocked,
not reviewed, verified). The hub's **Lessons learnt** view lists them with counts ("220 of 220
checked") and the Excel download has a Lessons learnt sheet that lines up with the workbook.

## Procedure

1. **Intake.** Session-start steps from CLAUDE.md (restore drawings, progress). Run `ve.py intake
   <job>` and ask the user for the missing inputs (finishes, lighting and services schedules, joinery
   elevations, DA consent, brief, tender clarifications) before scanning; record `coverage.json
   inputs`. Read project facts, consultant reports and with ArtifactData: `ve/<job>` (settings:
   target, baseline, `must_not_change`, margin, time-related preliminaries per week, notes), the
   `ideas` collection, and the existing `findings` saved to `.tmp/ve-hub/ve/<job>/findings/` (for
   `if_version` and the user parts). Reuse `takeoffs/<job>/items` and `registers/<job>/items`.
   Record `benchmark` and `data_handling` in coverage.
2. **Constraints register** (above).
3. **Pricing baseline (optional).** `python3 tools/ve.py boq import <job> <file> --sheet <sheet>
   --cols code=A,desc=B,qty=E,unit=F,rate=G,amount=I --header-row N [--total X]`, then read the
   reconciliation. Keep the statuses apart: Priced, Included elsewhere ("Incl"), Composite
   allowance, Provisional sum, Not applicable ("N/A"), Explicitly excluded, Unpriced, Zero-priced,
   Coverage unresolved. Credits already in the BOQ are listed once and never claimed again as
   savings. If it doesn't reconcile, say so in coverage and use the BOQ as indicative only.
4. **Design-level pass** (above).
5. **Trade passes.** Give each agent a list of BOQ trades (not topics), the rules and constraints
   for them, and the lessons above. Trades in the first 60% of value get two agents working
   independently. Turn each rule into a project question and record an outcome for each in
   `rules.json` (`{"outcomes": [{rule_id, outcome, note, evidence, finding_ids}]}`):
   `Applicable - finding raised` (with `finding_ids`), `Applicable - reviewed, no finding` or `Not
   applicable` (each with its own `evidence` and a `note`), `Blocked - missing evidence` (neither
   drawings nor BOQ lines), `Incomplete source rule - clarification required`, or `Not yet
   reviewed`. Never assign outcomes in bulk. Check each idea in `ideas`: it becomes a finding
   (`origin: "user"`, `idea_id`) or gets `status` "Not taken forward: <reason>".
6. **Merge** the passes: one item per idea, overlap groups (with a `lead`) where ideas share
   scope, `knock_on` links between trades.
7. **Write `findings.json`**: `{"run": {"id", "date", "scope", "protocol": 2}, "findings": [...],
   "shared_costs": [...]}`. Each finding carries the protocol-2 fields above plus:
   - `id` (`VE-001`, risks `VE-R01`; keep ids stable across runs), `kind` (`opportunity` | `risk`),
     `type` (Optimisation, Substitution, Quantity correction, Contradiction, Scope gap, Method /
     programme, Commercial), `title`, `trade`, `location`, `current_requirement`, `proposal` (for a
     risk: what may be missing), `next_action`, and the four plain lines;
   - for opportunities, `category` (A – Consequential to existing VM, B – Design / method VM,
     C – Estimate allowance tightening, D – Preliminaries, E – Commercial lever, F – Market retest)
     and `status_key`: Probable (evidence in our own documents or price, low design risk), Possible
     (needs consultant, client or trade partner input), or Check only / Rate only / Lever only /
     Upside only, which are excluded from totals;
   - `evidence`: [{`doc`, `sheet` | `page` | `row` | `clause`, `note`}]. A file name alone is not evidence;
   - `cost`: {`basis`, `baseline`, `alternative`, `implementation`, `programme_benefit`}: lines of
     {`desc`, `qty`, `unit`, `rate`, `rate_source`, `qty_source`} or an agreed `amount`; optional
     `range` {`low`, `high`}. Risks use `exposure` {`low`, `base`, `high`, `probability`};
   - `confidence`, `compliance_status`, `contract_status` (Meets requirement / Departure required /
     Unresolved), `assumptions`, `risks`, `quote` (verbatim), `rule_ids`, `dependencies`
     {`requires`, `excludes`, `overlap_group`, `lead`}.
   Money rules: net = baseline − alternative − implementation + evidenced programme benefit;
   positive is a saving. The hub and the Excel export both show contract value = net × (1 +
   margin) from Review inputs; escalation and DD contingency are not re-run. A missing quantity,
   unit or rate makes the finding **Unpriced, never zero**. A change that needs a DA modification,
   departs from a Performance Solution or the brief, or isn't in `must_not_change`'s spirit is
   `contract_status: Departure required`, not hidden.
8. **Verify** (above), then `ve.py stamp <job>`.
9. **Check and publish.** `python3 tools/ve.py check <job>` (fix every error; `--gaps` lists
   protocol-2 gaps on an older run), write `coverage.json`, then `python3 tools/ve.py publish <job>
   [--head-exists]` and send the printed writes with ArtifactData in batches (each existing finding
   is a `set` that copies the `user` part back, pinned with `if_version`). Update `ideas` and the
   progress strip. Never delete a finding that has a user decision: mark it `withdrawn_by_review:
   true` with a reason instead.
10. **Summary.** `projects/<job>/output/ve-summary.md` (no prices if it will be committed): scope,
    sources, inputs missing, coverage gaps, the shortlist and its deadlines, top risks, what needs a
    consultant (from `consultant`), how many items the verifier corrected or rejected, and whether
    the run was blind or open-book. Commit only files without rates.
11. **After the team has used it.** Ask the team to grade at least 30 items on the hub; run `ve.py
    precision`. When quotes come in, record them on the item; run `ve.py calibration`. When drawings
    or the BOQ are revised, run `ve.py stale` before anything else.

## Tests

`python3 -m pytest tests/test_ve.py` (synthetic fixtures only; one test per protocol-2 rule).

The hub stores the lessons list in `ve/<job>/rules/_outcomes`, and spills it into `_outcomes-2`, `_outcomes-3` and so on when it passes 200 KB (a hub document holds at most 256 KB). `publish` prints the writes for every part; the hub joins them.
