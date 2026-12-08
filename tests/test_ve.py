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
                 "scope_exposure_base": 400, "unpriced_opportunities": 1, "unpriced_risks": 0}


# ---------------------------------------------------------------- validation and publishing
def good(i="VE-001"):
    return {"id": i, "kind": "opportunity", "type": "Substitution", "title": "t", "trade": "Concrete",
            "location": "Basement", "current_requirement": "x", "proposal": "y", "next_action": "z",
            "evidence": [{"doc": "A-1000.pdf", "sheet": "A-1000"}]}


def test_validate_rejects_filename_only_evidence():
    f = good(); f["evidence"] = [{"doc": "A-1000.pdf"}]
    assert any("filename alone" in e for e in ve.validate([f]))
    assert ve.validate([good()]) == []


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
    ws2 = wb.create_sheet("NRSC"); ws2.append(["Ref", "Scope risk"]); ws2.append(["N1", "Temporary works not priced in the BoQ"])
    p = tmp_path / "rules.xlsx"; wb.save(p)
    lib = ve.rules_import(p, tmp_path / "lib.json")
    assert lib["per_sheet"] == {"Design": 4, "NRSC": 1}
    recs = {r["row"]: r for r in lib["rules"] if r["sheet"] == "Design"}
    assert recs[3]["duplicate_of"] == recs[2]["rule_id"]
    assert recs[5]["incomplete"] is True
    assert lib["distinct"] == 4
