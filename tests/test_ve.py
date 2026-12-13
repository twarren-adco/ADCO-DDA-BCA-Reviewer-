"""Tests for tools/ve.py with synthetic fixtures only (no live BOQ or checklist data).
Cases mirror the VE brief s.8 (BOQ statuses, subtotal handling, credits), s.13 (money rules),
s.14 (package) and s.20 (tests)."""
import importlib.util, json, pathlib, sys
import pytest

ROOT = pathlib.Path(__file__).resolve().parent.parent
spec = importlib.util.spec_from_file_location("ve", ROOT / "tools" / "ve.py")
ve = importlib.util.module_from_spec(spec); spec.loader.exec_module(ve)


def make_boq(path):
    import openpyxl
    wb = openpyxl.Workbook(); ws = wb.active; ws.title = "CostX"
    ws.append(["Code", "Description", "Qty", "Unit", "Rate", "Amount"])          # 1 header
    ws.append(["1", "SUBSTRUCTURE", None, None, None, None])                      # 2 heading
    ws.append(["1.1", "Bored piers 600 dia", 100, "m", 250, 25000])               # 3 priced
    ws.append(["1.2", "Pile caps", None, "item", None, "Incl"])                   # 4 included elsewhere
    ws.append(["1.3", "Dewatering", None, None, None, "N/A"])                     # 5 not applicable
    ws.append(["1.4", "Contaminated soil disposal", None, None, None, "Excl"])    # 6 excluded
    ws.append(["1.5", "Rock excavation provisional sum (PS)", None, "item", None, 15000])  # 7 PS
    ws.append(["1.6", "Termite barrier", 200, "m2", None, None])                  # 8 unpriced (qty, no rate)
    ws.append(["1.7", "Underslab vapour barrier", 200, "m2", 0, 0])               # 9 zero-priced
    ws.append(["1.8", "Preliminaries allowance", None, None, None, 10000])        # 10 composite
    ws.append([None, "Subtotal substructure", None, None, None, "=SUM(F3:F10)"])  # 11 subtotal (formula)
    ws.append(["9.1", "VE credit - reduce slab thickness", None, None, None, -5000])  # 12 credit
    ws.append([None, "TOTAL", None, None, None, "=SUM(F11:F12)"])                 # 13 total
    wb.save(path)
    # openpyxl does not compute formulas: write a cached-value twin for data_only reads
    wb2 = openpyxl.load_workbook(path)
    return path


@pytest.fixture
def boq(tmp_path, monkeypatch):
    p = make_boq(tmp_path / "Synthetic BoQ.xlsx")
    monkeypatch.setattr(ve, "ROOT", tmp_path)
    return p


def classify(p):
    _, rows = ve.boq_rows(p, "CostX", header_row=1)
    return {r["row"]: r for r in ve.boq_classify(rows)}


def test_statuses_are_distinct(boq):
    r = classify(boq)
    assert r[2]["role"] == "heading"
    assert r[3]["status"] == "Priced"
    assert r[4]["status"] == "Included elsewhere"
    assert r[5]["status"] == "Not applicable"
    assert r[6]["status"] == "Explicitly excluded"
    assert r[7]["status"] == "Provisional sum"
    assert r[8]["status"] == "Unpriced"
    assert r[9]["status"] == "Zero-priced"
    assert r[10]["status"] == "Composite allowance"


def test_subtotals_are_not_leaves(boq):
    r = classify(boq)
    assert r[11]["role"] == "total" and r[13]["role"] == "total"


def test_credit_detected_and_counted_once(boq):
    r = classify(boq)
    assert r[12]["credit"] is True
    rec = ve.boq_reconcile(list(r.values()), grand_total=45000)
    # leaves: 25000 + 15000 + 0 + 10000 - 5000 = 45000
    assert rec["leaf_sum"] == 45000 and rec["reconciles"] is True
    assert rec["credits_total"] == -5000 and len(rec["credits"]) == 1


def test_naive_sum_double_counts(boq):
    r = classify(boq)
    rows = list(r.values())
    for x in rows:                       # simulate cached formula values as a live workbook has
        if x["row"] == 11: x["amount"] = 50000
        if x["row"] == 13: x["amount"] = 45000
    rec = ve.boq_reconcile(rows)
    assert rec["stated_total"] == 50000 or rec["stated_total"] == 45000
    assert rec["leaf_sum"] == 45000
    assert rec["naive_sum_all_amounts"] > rec["leaf_sum"]


def test_import_writes_immutable_source_ids(boq, tmp_path):
    out = ve.boq_import("JOB", boq, "CostX", header_row=1, grand_total=45000)
    ids = [r["source_id"] for r in out["rows"]]
    assert len(ids) == len(set(ids)) and all(":CostX:" in i for i in ids)
    assert (tmp_path / "projects/JOB/output/ve/boq.json").exists()


# ---------------------------------------------------------------- money rules
L = lambda q, u, r: {"qty": q, "unit": u, "rate": r, "rate_source": "test"}


def test_unpriced_is_not_zero():
    assert ve.affected_cost([L(10, "m2", None)]) is None
    assert ve.affected_cost([]) is None
    assert ve.net_saving({"baseline": [L(10, "m2", 100)], "alternative": [L(10, "m2", None)]}) is None


def test_net_saving_formula():
    c = {"baseline": [L(100, "m2", 200)], "alternative": [L(100, "m2", 150)],
         "implementation": [{"amount": 1000}], "programme_benefit": [{"amount": 500}]}
    assert ve.net_saving(c) == 20000 - 15000 - 1000 + 500


def test_increase_is_negative():
    f = {"id": "VE-1", "ai": {"cost": {"baseline": [L(1, "item", 100)], "alternative": [L(1, "item", 300)]}}}
    assert ve.finding_calc(f)["direction"] == "Increase"


# ---------------------------------------------------------------- package
def F(i, base, alt, **dep):
    return {"id": i, "kind": "opportunity", "ai": {"kind": "opportunity", "selected": True, "dependencies": dep,
            "cost": {"baseline": [L(1, "item", base)], "alternative": [L(1, "item", alt)]}}, "user": {}}


def test_package_sums_compatible():
    pk = ve.package([F("A", 100, 50), F("B", 200, 100)])
    assert pk["total_net"] == 150 and not pk["problems"]


def test_package_blocks_exclusive_and_overlap():
    pk = ve.package([F("A", 100, 50, excludes=["B"]), F("B", 200, 100)])
    assert pk["total_net"] is None and "mutually exclusive" in pk["problems"][0]
    pk = ve.package([F("A", 100, 50, overlap_group="slab"), F("B", 200, 100, overlap_group="slab")])
    assert pk["total_net"] is None


def test_package_user_rejection_wins():
    a = F("A", 100, 50); a["user"] = {"decision": "Rejected"}
    assert ve.package([a, F("B", 200, 100)])["total_net"] == 100


def test_package_missing_requirement():
    pk = ve.package([F("A", 100, 50, requires=["C"])])
    assert "requires C" in pk["problems"][0]


def test_maturity_views_separate():
    a = F("A", 100, 50); a["user"] = {"decision": "Approved"}
    b = F("B", 100, 70)
    c = F("C", 100, 90); c["user"] = {"decision": "Approved", "realisation": "Realised and reconciled"}
    r = {"id": "R", "ai": {"kind": "risk", "exposure": {"base": 400}}, "user": {}}
    u = {"id": "U", "ai": {"kind": "opportunity"}, "user": {}}
    m = ve.maturity_totals([a, b, c, r, u])
    assert m == {"priced_under_review": 30, "approved_forecast": 50, "committed_or_realised": 10,
                 "scope_exposure_base": 400, "unpriced_opportunities": 1, "unpriced_risks": 0,
                 "probable": 90, "possible": 0, "excluded_from_totals": 0,
                 "client_options": 0, "client_options_value": 0,
                 "estimated_savings": 0, "estimated_exposure": 0, "estimated_items": 0,
                 "alternatives_excluded": 0, "alternatives_savings": 0, "alternatives_exposure": 0}
    lever = F("L", 100, 0); lever["ai"]["status_key"] = "Lever only"
    p = F("P", 100, 60); p["ai"]["status_key"] = "Possible"
    m = ve.maturity_totals([lever, p])
    assert m["excluded_from_totals"] == 1 and m["possible"] == 40 and m["priced_under_review"] == 40


def test_contract_value_adds_margin():
    assert ve.contract_value(100000, 7) == 107000 and ve.contract_value(None, 7) is None and ve.contract_value(5, None) is None


# ---------------------------------------------------------------- validation and publishing
def good(i="VE-001"):
    return {"id": i, "kind": "opportunity", "type": "Substitution", "category": "B – Design / method VM", "status_key": "Possible", "title": "Saving about $1k: t", "trade": "Concrete",
            "location": "Basement", "current_requirement": "x", "proposal": "y", "next_action": "z",
            "money": "Saving about $1k", "what": "w", "how_found": "h", "action": "a",
            "evidence": [{"doc": "A-1000.pdf", "sheet": "A-1000"}]}


def test_validate_rejects_filename_only_evidence():
    f = good(); f["evidence"] = [{"doc": "A-1000.pdf"}]
    assert any("filename alone" in e for e in ve.validate([f]))
    assert ve.validate([good()]) == []
    f = good(); f["status_key"] = "Maybe"
    assert any("status_key" in e for e in ve.validate([f]))


def test_validate_rate_needs_source():
    f = good(); f["cost"] = {"baseline": [{"qty": 1, "unit": "m", "rate": 5}]}
    assert any("rate_source" in e for e in ve.validate([f]))


def test_publish_never_overwrites_user_part(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(ve, "ROOT", tmp_path)
    d = tmp_path / "projects/J/output/ve"; d.mkdir(parents=True)
    (d / "findings.json").write_text(json.dumps({"run": {"id": "r2"}, "findings": [good("VE-001"), good("VE-002")]}))
    hub = tmp_path / ".tmp/ve-hub/ve/J/findings"; hub.mkdir(parents=True)
    prev = {"ai": {"key": ve.key_of(good())}, "user": {"decision": "Approved", "notes": "keep me"}}
    (hub / "VE-001.json").write_text(json.dumps({"data": prev, "version": "v7"}))

    class A: job = "J"; hub_dir = ".tmp/ve-hub"; head_exists = False
    ve.cmd_publish(A)
    out = capsys.readouterr().out
    writes = json.loads(out[:out.rindex("]") + 1])
    w1 = next(w for w in writes if w.get("doc_id") == "VE-001")
    w2 = next(w for w in writes if w.get("doc_id") == "VE-002")
    assert w1["if_version"] == "v7"
    assert json.loads(pathlib.Path(w1["file_path"]).read_text())["user"] == prev["user"]
    assert w2["op"] == "set"


def test_rules_import_groups_duplicates(tmp_path):
    import openpyxl
    wb = openpyxl.Workbook(); ws = wb.active; ws.title = "Design"
    ws.append(["Item", "Description", "Comment"])
    ws.append([1, "Rationalise slab thickness across typical floors", "Check structural design"])
    ws.append([2, "Rationalise slab thickness across typical floors", "Check structural design again"])
    ws.append([3, "Use precast stairs instead of in situ", ""])
    ws.append([4, "x", None])
    ws.cell(1, 1).value = None
    ws["A1"], ws["B1"], ws["C1"] = "Category", "Opportunity", "Comment"
    ws2 = wb.create_sheet("NRSC")                       # project header block: names and sums, never imported
    ws2.append(["PROJECT NAME", None, "Synthetic School"]); ws2.append(["Original Contract Sum", None, 1234567])
    ws2.append(["Site Manager", None, "A Person"]); ws2.append([None])
    ws2.append(["ITEM", "RAISED BY", "CATEGORY", "TRADE/COMPONENT", "ISSUE"])
    ws2.append(["1", "B Person", "Procurement", "Temporary works", "Temporary works not priced in the BoQ"])
    p = tmp_path / "rules.xlsx"; wb.save(p)
    lib = ve.rules_import(p, tmp_path / "lib.json")
    assert lib["per_sheet"] == {"Design": 4, "NRSC": 1}
    recs = {r["row"]: r for r in lib["rules"] if r["sheet"] == "Design"}
    assert recs[3]["duplicate_of"] == recs[2]["rule_id"]
    assert recs[5]["incomplete"] is True
    assert lib["distinct"] == 4
    txt = json.dumps(lib)
    assert "Person" not in txt and "1234567" not in txt and "Synthetic School" not in txt


def test_costx_layout_text_numbers_and_subtotal_column(tmp_path, monkeypatch):
    """CostX exports: numbers as text, leaf totals in H, subtotals only in I, trade headings with 6-digit codes."""
    import openpyxl
    monkeypatch.setattr(ve, "ROOT", tmp_path)
    wb = openpyxl.Workbook(); ws = wb.active; ws.title = "CostX"
    ws.append(["Code", "Description", "Quantity", "UOM", "Rate", "SubTotal", "Factor", "Total", "Total"])
    ws.append(["002100", "DEMOLITION"])
    ws.append(["A.1", "Subcontractor preliminaries", "1", "item", "1000.5", "1000.5", None, "1000.5"])
    ws.append(["A.2", "WHS Provisions", "1", "item", None, "Incl", None, "Incl"])
    ws.append([None, "TOTAL Demolition", None, None, None, "1000.5", None, None, "1000.5"])
    ws.append(["058002", "VE/VM - CLARIFIED"])
    ws.append([None, "Alternative formwork", "1", "Item", "-200", "-200", None, "-200"])
    ws.append([None, "TOTAL VE/VM - Clarified", None, None, None, "-200", None, None, "-200"])
    ws.append([None, None, None, None, None, "800.5", None, None, "800.5"])
    p = tmp_path / "costx.xlsx"; wb.save(p)
    out = ve.boq_import("J", p, "CostX", {"code": "A", "desc": "B", "qty": "C", "unit": "D", "rate": "E", "amount": "H", "subtotal": "I"}, header_row=1)
    rec = out["reconciliation"]
    assert rec["leaf_sum"] == 800.5 and rec["stated_total"] == 1000.5 or rec["stated_total"] == 800.5
    assert rec["status_counts"] == {"Priced": 2, "Included elsewhere": 1}
    assert rec["credits_total"] == -200 and rec["trades"]["DEMOLITION"]["amount"] == 1000.5
    rec2 = ve.boq_reconcile(out["rows"], grand_total=800.5)
    assert rec2["reconciles"] is True


# ---------------------------------------------------------------- plain wording, rule evidence, trade coverage, client options
def test_plain_wording_required():
    f = good(); del f["how_found"]
    assert any("how_found" in e for e in ve.validate([f]))
    f = good(); f["title"] = "Spoil disposal carried twice"
    assert any("title must start with the money" in e for e in ve.validate([f]))
    f = good(); f["title"] = "Risk not priced: no ASS treatment"
    assert ve.validate([f]) == []


def test_rule_outcome_needs_its_own_evidence():
    bad = [{"rule_id": "R-004", "outcome": "Applicable - reviewed, no finding", "note": "screened"}]
    assert any("needs evidence" in e for e in ve.validate_rules(bad))
    ok = [{"rule_id": "R-004", "outcome": "Applicable - reviewed, no finding", "note": "columns already 250 thick",
           "evidence": [{"doc": "S-1100", "sheet": "S-1100"}]},
          {"rule_id": "R-005", "outcome": "Not yet reviewed"},
          {"rule_id": "R-006", "outcome": "Applicable - finding raised", "finding_ids": ["VE-001"]}]
    assert ve.validate_rules(ok, {"VE-001"}) == []
    assert any("finding_ids" in e for e in ve.validate_rules([{"rule_id": "R-1", "outcome": "Applicable - finding raised", "finding_ids": ["VE-9"]}], {"VE-001"}))


def test_trade_coverage_gate(tmp_path, monkeypatch):
    monkeypatch.setattr(ve, "ROOT", tmp_path)
    d = tmp_path / "projects/J/output/ve"; d.mkdir(parents=True)
    rows = [{"row": 1, "trade": "PILING", "role": "leaf"}, {"row": 2, "trade": "JOINERY", "role": "leaf"}, {"row": 3, "trade": "SIGNS", "role": "leaf"}]
    rec = {"leaf_sum": 1000.0, "trades": {"PILING": {"amount": 600.0}, "JOINERY": {"amount": 399.0}, "SIGNS": {"amount": 1.0}}}
    (d / "boq.json").write_text(json.dumps({"rows": rows, "reconciliation": rec}))
    f = good(); f["evidence"] = [{"doc": "BoQ", "row": 1}]
    table, errs = ve.trade_coverage("J", [f], {})
    assert [e for e in errs if "JOINERY" in e] and not [e for e in errs if "PILING" in e or "SIGNS" in e]
    _, errs = ve.trade_coverage("J", [f], {"trades": {"JOINERY": {"status": "Reviewed - no finding", "note": "standard spec"}}})
    assert errs == []


def test_client_option_listed_not_counted():
    o = F("O", 100, 0); o["ai"].update({"client_option": True, "status_key": "Possible"})
    m = ve.maturity_totals([o])
    assert m["client_options"] == 1 and m["client_options_value"] == 100 and m["possible"] == 0
    g = good(); g["client_option"] = True
    assert any("Departure required" in e for e in ve.validate([g]))


def test_rules_add_refuses_prices_and_keeps_register_rules(tmp_path):
    lib = tmp_path / "lib.json"
    lib.write_text(json.dumps({"source": "x", "per_sheet": {}, "records": 0, "distinct": 0, "rules": []}))
    src = tmp_path / "l.json"
    src.write_text(json.dumps({"source": "Job VM register", "rules": [{"category": "Electrical", "opportunity": "Aluminium submains in lieu of copper", "benefit": "cheaper cable"}]}))
    assert ve.rules_add(src, lib) == 1 and ve.rules_add(src, lib) == 0
    src.write_text(json.dumps({"source": "J", "rules": [{"category": "Landscape", "opportunity": "Delete palms saving $149,626"}]}))
    with pytest.raises(SystemExit):
        ve.rules_add(src, lib)


def test_estimate_needs_workings_and_stays_separate():
    f = good()
    f["money"] = "Saving about $1k"
    f["cost"] = {"baseline": [{"desc": "x", "qty": 10, "unit": "m2", "rate": 100, "qty_source": "A-1000 take-off", "rate_source": "BOQ row 5"}],
                 "alternative": [{"desc": "y", "qty": 10, "unit": "m2", "rate": 0, "qty_source": "A-1000 take-off", "rate_source": "deletion"}]}
    f["estimate"] = {"method": "take-off", "confidence": "Medium", "sources": [{"url": "https://x"}]}
    errs = ve.validate([f])
    assert any("accessed" in e for e in errs) and any("say it is an estimate" in e for e in errs)
    f["money"] = "Saving about $1k (Claude estimate)"
    f["estimate"]["sources"] = [{"url": "https://x", "accessed": "2026-12-09"}]
    assert ve.validate([f]) == []
    t = ve.maturity_totals([f])
    assert t["estimated_items"] == 1 and t["probable"] == 0 and t["possible"] == 0


# ----------------------------------------------------------------------------- protocol 2


def V2(i="X", net_base=100000, net_alt=40000, **over):
    """A complete protocol-2 opportunity; tests knock one field out at a time."""
    a = {"kind": "opportunity", "status_key": "Probable", "confidence": "Moderate", "contract_status": "Meets requirement",
         "cost": {"basis": "BOQ rate (as priced)", "baseline": [L(1, "item", net_base)], "alternative": [L(1, "item", net_alt)],
                  "implementation": [{"desc": "None: no redesign", "qty": 1, "unit": "item", "rate": 0, "rate_source": "none needed"}]},
         "programme": {"effect_weeks": 0, "critical_path": False, "note": "no change"},
         "meets_spec": "Yes", "compliance_status": "Not affected",
         "whole_of_life": {"effect": "Same", "note": "same product life"}, "end_user": {"effect": "None", "note": "not visible"},
         "knock_on": [], "knock_on_note": "checked structure and services", "deadline": {"stage": "Before the trade is let", "note": ""},
         "constraints": [], "constraints_note": "none apply",
         "qty_check": {"method": "Printed dimension", "ref": "A-201", "note": "matches"},
         "verification": {"date": "2026-12-09", "result": "Confirmed", "checks": ["row read"], "note": ""}}
    a.update(over)
    return {"id": i, "ai": a, "user": {}}


def codes(f, cids=frozenset({"C-01"})):
    return {k for k, _ in ve.validate_v2(f, set(cids))}


def test_v2_complete_item_passes():
    assert codes(V2()) == set()


def test_overlap_group_counts_once_largest_or_lead():
    a, b = F("A", 100, 50, overlap_group="g"), F("B", 100, 20, overlap_group="g")
    m = ve.maturity_totals([a, b])
    assert m["probable"] == 80 and m["alternatives_excluded"] == 1 and m["alternatives_savings"] == 50
    a["ai"]["dependencies"]["lead"] = True
    assert ve.maturity_totals([a, b])["probable"] == 50
    r1 = {"id": "R1", "ai": {"kind": "risk", "exposure": {"base": 300}, "dependencies": {"overlap_group": "x"}}, "user": {}}
    r2 = {"id": "R2", "ai": {"kind": "risk", "exposure": {"base": 500}, "dependencies": {"overlap_group": "x"}}, "user": {}}
    m = ve.maturity_totals([r1, r2])
    assert m["scope_exposure_base"] == 500 and m["alternatives_exposure"] == 300


def test_implementation_is_mandatory_but_can_be_explicit_zero():
    f = V2(); f["ai"]["cost"].pop("implementation")
    assert "implementation" in codes(f)
    assert ve.finding_calc(V2())["net"] == 60000


def test_critical_path_delay_needs_programme_line():
    f = V2(programme={"effect_weeks": 3, "critical_path": True, "note": "redesign"})
    assert "programme" in codes(f)
    f["ai"]["cost"]["implementation"].append({"desc": "3 weeks prelims", "qty": 3, "unit": "wk", "rate": 1000, "rate_source": "settings", "programme": True})
    assert "programme" not in codes(f)


def test_controlled_values():
    f = V2(meets_spec="Yes - needs engineer acceptance", confidence="medium")
    assert "meets_spec" in codes(f)
    ve.normalise(f)
    assert f["ai"]["confidence"] == "Moderate"
    assert any("confidence" in e for e in ve.validate([{"id": "Z", "ai": {"confidence": "Medium-ish"}}]))


def test_evidence_supports_needs_verbatim_refs():
    f = V2(compliance_status="Evidence supports")
    assert "compliance" in codes(f)
    f["ai"]["compliance_refs"] = [{"doc": "AS 3740-2021", "clause": "3.8", "quote": "..."}]
    assert "compliance" not in codes(f)


def test_constraint_change_forces_departure():
    f = V2(constraints=[{"id": "C-01", "effect": "Changes - approval needed"}])
    assert "constraints" in codes(f)
    f["ai"]["contract_status"] = "Departure required"
    assert "constraints" not in codes(f)
    assert "constraints" in codes(V2(constraints=[{"id": "C-99", "effect": "Kept"}]))


def test_qty_check_and_verification_on_priced_items():
    f = V2(); f["ai"].pop("qty_check")
    assert "qty_check" in codes(f)
    assert "qty_check" not in codes(V2(net_base=20000, net_alt=0, qty_check=None))
    assert "qty_check" in codes(V2(qty_check={"method": "Not possible", "note": "no sheet"}, confidence="High"))
    assert "verification" in codes(V2(verification={"date": "x", "result": "Rejected", "checks": ["a"]}))


def test_possible_needs_consultant_and_scope_gap_needs_boq_search():
    assert "consultant" in codes(V2(status_key="Possible"))
    r = {"id": "R", "ai": {"kind": "risk", "type": "Scope gap", "exposure": {"base": 1000}, "constraints": [], "constraints_note": "n",
                           "verification": {"date": "d", "result": "Confirmed", "checks": ["c"]}}}
    assert {"probability", "boq_search"} <= codes(r)


def test_boq_crosscheck():
    boq = {"rows": [{"row": 10, "role": "leaf", "qty": 50, "rate": 100}, {"row": 11, "role": "heading", "qty": None, "rate": None}]}
    def G(rate_src, rate=100, qty=50, qty_src="BOQ row 10", ev_row="10"):
        return {"id": "G", "ai": {"evidence": [{"doc": "Synthetic BoQ.xlsx", "row": ev_row}],
                "cost": {"baseline": [{"desc": "x", "qty": qty, "unit": "m", "rate": rate, "rate_source": rate_src, "qty_source": qty_src}]}}}
    assert ve.boq_crosscheck([G("BOQ row 10")], boq) == []
    assert "doesn't match" in ve.boq_crosscheck([G("BOQ row 10", rate=150)], boq)[0]
    assert ve.boq_crosscheck([G("BOQ row 10 less 20%", rate=80)], boq) == []
    assert "more than" in ve.boq_crosscheck([G("BOQ row 10", qty=60)], boq)[0]
    assert ve.boq_crosscheck([G("BOQ row 10", qty=60, qty_src="BOQ rows 10 + 12")], boq)[-1].endswith("isn't in the BOQ")
    assert "isn't in the BOQ" in ve.boq_crosscheck([G("BOQ row 10", ev_row="99")], boq)[0]


def test_coverage_v2_design_pass_inputs_benchmark(tmp_path, monkeypatch):
    lib = tmp_path / "lib.json"
    lib.write_text(json.dumps({"rules": [{"rule_id": "R-1", "source_job": "J"}]}))
    monkeypatch.setattr(ve, "LIB", lib)
    errs, warns = ve.validate_coverage_v2("J", {"benchmark": "blind", "data_handling": {"boq_used": True, "approval": "pending"}}, [])
    assert any("D1" in e for e in errs) and any("input 'boq'" in e for e in errs) and any("open-book" in e for e in errs)
    assert warns
    cov = {"benchmark": "open-book", "data_handling": {"boq_used": False},
           "design_pass": [{"q": q, "outcome": "Not applicable", "note": "n",
                            "verification": {"result": "Confirmed", "checks": ["a", "b"]}} for q in ve.DESIGN_QUESTIONS],
           "inputs": {k: {"status": "Present"} for k in ve.INPUT_TYPES}}
    assert ve.validate_coverage_v2("J", cov, []) == ([], [])


def test_rank_skips_alternatives_and_client_options():
    a, b = V2("A"), V2("B", 100000, 90000)
    a["ai"]["dependencies"] = {"overlap_group": "g"}; b["ai"]["dependencies"] = {"overlap_group": "g"}
    c = V2("C", 500000, 0, client_option=True)
    p = V2("P", 100000, 0, status_key="Possible", contract_status="Departure required")
    r = ve.rank([a, b, c, p])
    assert [x["id"] for x in r["shortlist"]] == ["A", "P"] and r["shortlist"][1]["score"] == 20000


def test_top_trades_need_two_passes(tmp_path, monkeypatch):
    monkeypatch.setattr(ve, "vedir", lambda job: tmp_path)
    (tmp_path / "boq.json").write_text(json.dumps({"rows": [], "reconciliation": {"leaf_sum": 100, "trades": {
        "BIG": {"amount": 70}, "SMALL": {"amount": 30}}}}))
    cov = {"trades": {"BIG": {"status": "Reviewed", "note": "n", "passes": 1}, "SMALL": {"status": "Reviewed", "note": "n"}}}
    _, errs = ve.trade_coverage("J", [], cov, protocol=2)
    assert len(errs) == 1 and "BIG" in errs[0]
    cov["trades"]["BIG"]["passes"] = 2
    assert ve.trade_coverage("J", [], cov, protocol=2)[1] == []


def test_priced_row_mentioning_by_others_is_not_excluded():
    """A priced row such as 'mirror cabinet, electrical connection by others' is priced scope with a
    part left out, not an exclusion (a run-2 verifier found 20 such rows mislabelled)."""
    priced = {"desc": "LED mirror cabinet, electrical connection by others", "qty": 10, "rate": 900, "amount": 9000}
    assert ve._status(priced) == "Priced"
    assert ve._status({"desc": "Fire hydrant booster - by others"}) == "Explicitly excluded"
    rows = ve.boq_classify([{"row": 1, "code": "1", "desc": priced["desc"], "qty": 10, "rate": 900, "amount": 9000}])
    assert rows[0].get("part_excluded") is True


# --- lessons-learnt coverage (owner's direction 13/12/2026) -------------------------------------
LIB_RULES = [{"rule_id": "R-1", "raw_text": "flat plate soffits"}, {"rule_id": "R-2", "raw_text": "x"}]
VER = {"result": "Confirmed", "checks": ["opened S-2010", "searched the BOQ"], "note": "ok"}
BOQ_ROWS = [{"row": 897, "role": "leaf", "desc": "For slab setdowns", "amount": 77914.0},
            {"row": 898, "role": "leaf", "desc": "Edge forms", "amount": 100.0},
            {"row": 899, "role": "leaf", "desc": "Slab setdown (Incl)", "amount": None}]


def lcodes(outs, cov=None, findings=()):
    return [c for c, _ in ve.validate_rules_v2(outs, LIB_RULES, list(findings), BOQ_ROWS, cov or {})]


def test_every_lesson_needs_a_result():
    assert lcodes([{"rule_id": "R-1", "outcome": "Applicable - finding raised", "finding_ids": ["VE-1"]}],
                  findings=[{"id": "VE-1"}]) == ["lessons"]          # R-2 has no result


def test_not_yet_reviewed_blocks_a_protocol_2_run():
    outs = [{"rule_id": r, "outcome": "Not yet reviewed"} for r in ("R-1", "R-2")]
    assert lcodes(outs).count("lessons") == 2


def test_a_no_must_account_for_every_priced_boq_row_it_finds():
    base = {"rule_id": "R-1", "outcome": "Applicable - reviewed, no finding", "note": "checked S-2010",
            "evidence": [{"doc": "S", "sheet": "S-2010"}], "verification": VER}
    other = {"rule_id": "R-2", "outcome": "Not applicable", "note": "no pool", "evidence": [{"doc": "A", "sheet": "1"}], "verification": VER}
    assert "lesson_boq" in lcodes([base, other])                                     # no terms given
    assert "lesson_boq" in lcodes([{**base, "boq_terms": ["set-?down"]}, other])     # row 897 unexplained (899 unpriced)
    ok = {**base, "boq_terms": ["set-?down"], "boq_considered": [{"rows": "897", "why": "topside step, kept"}]}
    assert lcodes([ok, other]) == []


def test_a_no_that_admits_an_unfinished_check_is_rejected():
    o = {"rule_id": "R-1", "outcome": "Not applicable", "note": "fold lines were not counted sheet by sheet",
         "evidence": [{"doc": "S", "sheet": "1"}], "verification": VER}
    assert "lessons" in lcodes([o, {**o, "rule_id": "R-2", "note": "no pool on site"}])


def test_every_no_is_independently_verified():
    o = {"rule_id": "R-1", "outcome": "Not applicable", "note": "no pool", "evidence": [{"doc": "A", "sheet": "1"}]}
    assert lcodes([o, {**o, "rule_id": "R-2", "verification": VER}]) == ["lesson_verification"]
    assert lcodes([{**o, "verification": {**VER, "result": "Rejected"}}, {**o, "rule_id": "R-2", "verification": VER}]) == ["lesson_verification"]


def test_blocked_must_name_an_input_that_is_really_missing():
    o = {"rule_id": "R-1", "outcome": "Blocked - missing evidence", "note": "no landscape set", "verification": VER}
    two = lambda x: [x, {**x, "rule_id": "R-2", "needs_input": "landscape"}]
    assert "lessons" in lcodes(two(o), cov={"inputs": {"landscape": {"status": "Not available"}}})
    assert lcodes(two({**o, "needs_input": "landscape"}), cov={"inputs": {"landscape": {"status": "Not available"}}}) == []
    assert "lessons" in lcodes(two({**o, "needs_input": "landscape"}), cov={"inputs": {"landscape": {"status": "Present"}}})


def test_a_raised_lesson_whose_findings_are_all_withdrawn_is_reopened():
    outs = [{"rule_id": r, "outcome": "Applicable - finding raised", "finding_ids": ["VE-1"]} for r in ("R-1", "R-2")]
    assert lcodes(outs, findings=[{"id": "VE-1", "withdrawn_by_review": True}]).count("lessons") == 2


def test_design_pass_no_needs_verification_and_a_finished_check():
    cov = {"design_pass": [{"q": q, "outcome": "Not applicable", "note": "checked", "verification": VER} for q in ve.DESIGN_QUESTIONS]}
    assert not [e for e in ve.validate_coverage_v2("J", cov, [])[0] if e.startswith("design pass")]
    cov["design_pass"][4] = {"q": "D5", "outcome": "Reviewed, no finding", "note": "fold lines not counted"}
    errs = [e for e in ve.validate_coverage_v2("J", cov, [])[0] if e.startswith("design pass D5")]
    assert len(errs) == 2


def test_lessons_summary_counts_every_library_lesson():
    s = ve.lessons_summary([{"rule_id": "R-1", "outcome": "Not applicable", "verification": VER}], LIB_RULES)
    assert (s["total"], s["answered"], s["no_result"], s["verified"]) == (2, 1, 1, 1)
