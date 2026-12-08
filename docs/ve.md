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

## Where things live (hub database)

| Path | Written by | Holds |
|---|---|---|
| `ve/<job>` | page (`settings`), session (`last_run`, `counts`, `maturity`, `package`) | inputs from Review inputs; last run summary |
| `ve/<job>/findings/<id>` | session writes `ai`; page writes `user` | one finding. **A run never changes `user`** (decision, realisation, owner, notes, selected) |
| `ve/<job>/ideas/<id>` | page (Add idea); session sets `status`, `finding_id` | the user's own ideas |
| `ve/<job>/coverage/_summary` | session | `areas` [{area, status, note}], `rule_outcomes` {outcome: n}, `gaps` [...], `sources` [{doc, revision, note}], `boq` {file, reconciles} |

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
   record an outcome for each in `rules.json`: `Applicable - finding raised`,
   `Applicable - reviewed, no finding`, `Not applicable`, `Blocked - missing
   evidence`, `Incomplete source rule - clarification required`.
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
   programme benefit; positive is a saving. A missing quantity, unit or rate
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
