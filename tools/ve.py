#!/usr/bin/env python3
"""
ve.py - the Value Engineering engine for ADCO Drawing Tools (docs/ve.md).

  python3 tools/ve.py rules import <checklist.xlsx>          # VE / lessons-learnt workbook -> ve/rules-library.json
  python3 tools/ve.py rules add <lessons.json>               # generic lessons from a project's VM register (no names, no prices)
  python3 tools/ve.py boq import <job> <boq.xlsx> [--sheet CostX] [--cols code=A,desc=B,qty=E,unit=F,rate=G,amount=I]
                                                              # optional pricing baseline -> output/ve/boq.json (+ reconciliation)
  python3 tools/ve.py boq summary <job>                       # reconciliation, statuses, credits ledger, cost centres
  python3 tools/ve.py check <job>                             # validate findings, rule outcomes and trade coverage; costs and package
  python3 tools/ve.py coverage <job>                          # BOQ trades by value: finding, reasoned no-finding, or NOT REVIEWED
  python3 tools/ve.py publish <job> [--hub-dir .tmp/ve-hub]   # writes for the hub (ve/<job>, findings, ideas untouched)
  python3 tools/ve.py intake <job>                            # which VE inputs exist; ask for the missing ones before the scan
  python3 tools/ve.py boq search <job> "lintel|bond beam"     # every BOQ row matching, incl. Incl / N/A lines (scope gaps)
  python3 tools/ve.py boq rows <job> "389 10566"              # the full record of cited rows
  python3 tools/ve.py verify-pack <job> [--ids VE-001,...]    # one pack per priced item for the independent verifier
  python3 tools/ve.py stamp <job> | stale <job>               # record source fingerprints; list findings whose sources changed
  python3 tools/ve.py precision <job> | calibration <job>     # team grades of Claude's items; estimate error by trade

Working files live in projects/<job>/output/ve/ and are git-ignored (rates and BOQ
values are commercially sensitive). The hub's database holds the authoritative records:
ve/<job> (settings, last run, totals), ve/<job>/findings/<id> (each finding's `ai` part,
written by reviews, and its `user` part, written only on the page), ve/<job>/ideas/<id>,
ve/<job>/coverage/_summary and ve/<job>/rules/_outcomes.

Money rules (brief s.13): unpriced is never zero; net saving =
baseline affected cost - alternative affected cost - implementation costs + separately
evidenced programme benefit; positive = reduction. Every cost or credit counts once.
"""
import argparse, datetime, hashlib, json, pathlib, re, sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
LIB = ROOT / "ve" / "rules-library.json"

DECISIONS = ["Identified", "Investigating", "Priced", "Submitted", "Approved", "Rejected", "Implemented", "Withdrawn"]
REALISATION = ["Forecast", "Agreed quote", "Committed adjustment", "Realised and reconciled"]
# The team's register (VE Output Register.xlsx): category and status key on every finding.
CATEGORIES = ["A – Consequential to existing VM", "B – Design / method VM", "C – Estimate allowance tightening",
              "D – Preliminaries", "E – Commercial lever", "F – Market retest"]
STATUS_KEYS = ["Probable", "Possible", "Check only", "Rate only", "Lever only", "Upside only"]
COUNTED = ("Probable", "Possible")      # the others are excluded from totals
TYPES = ["Optimisation", "Substitution", "Quantity correction", "Contradiction", "Scope gap", "Method / programme", "Commercial"]
CONFIDENCE = ["High", "Moderate", "Low"]
COMPLIANCE = ["Evidence supports", "Technical verification pending", "Does not satisfy"]
CONTRACT = ["Meets requirement", "Departure required", "Unresolved"]
RULE_OUTCOMES = ["Applicable - finding raised", "Applicable - reviewed, no finding", "Not applicable",
                 "Blocked - missing evidence", "Incomplete source rule - clarification required", "Not yet reviewed"]
# outcomes that claim a rule was tested: each needs its own evidence (doc + page/sheet/row/clause)
RULE_NEEDS_EVIDENCE = ("Applicable - reviewed, no finding", "Not applicable")
# Plain wording (owner's direction 09/12/2026): every item says the money, the saving details (or for
# a risk, what's not covered), how it was found and what to do; the title starts with the money.
PLAIN = ["money", "what", "how_found", "action"]
TITLE_RX = re.compile(r"^(Saving|Possible saving|Risk|Withdrawn|Client option)\b[^:]{0,80}:", re.I)
TOP_TRADES_SHARE = 0.6  # trades making up the first 60% of cost get two independent review passes (protocol 2)
TRADE_SHARE = 0.005     # a BOQ trade over 0.5% of the leaf total must be reviewed (finding or reasoned no-finding)
PROTOCOL = 2            # findings.json run.protocol; v2 adds the checks in validate_v2 (docs/ve.md "Protocol 2")
CONF_MAP = {"high": "High", "moderate": "Moderate", "medium": "Moderate", "low-moderate": "Low", "low": "Low"}
COST_BASIS = ["BOQ rate (as priced)", "BOQ rate, adjusted", "Subcontract quote", "Market price, installed",
              "Market price, supply only + labour added", "Mixed (see each line)"]
MEETS = ["Yes", "Yes, subject to approval", "No - departure", "Unknown - needs verification", "Not applicable"]
COMPLIANCE_V2 = COMPLIANCE + ["Not affected"]
CON_TYPES = ["DA condition", "Approved plans", "Performance Solution", "BASIX", "NatHERS", "Section J", "Acoustic",
             "Fire safety", "Accessibility", "Brief", "Operator", "Planning", "Geotechnical", "Structural", "Other"]
CON_EFFECTS = ["Not affected", "Kept", "Changes - approval needed", "Breaks"]
WOL = ["Lower", "Same", "Higher", "Unknown"]
END_USER = ["None", "Minor", "Significant", "Unknown"]
STAGES = ["Now (before design develops further)", "Before DD sign-off", "Before CC / permit documents",
          "Before the trade is let", "Before shop drawings / fabrication", "Before the work starts on site", "Any time"]
QTY_METHODS = ["Printed dimension", "Take-off (confirmed scale)", "Schedule", "BOQ quantity checked against drawings",
               "Not possible"]
VERIFY = ["Confirmed", "Corrected", "Rejected"]
PROBABILITY = ["Low", "Medium", "High"]
LIKELIHOOD = {"Probable": 0.8, "Possible": 0.4}
QTY_CHECK_MIN = 50000   # a priced item at or over this value needs its quantity checked against the drawings
SHORTLIST = 20
DESIGN_QUESTIONS = {
    "D1": "Could a building, wing, level or basement be deleted, deferred or staged?",
    "D2": "Could the basement extent, depth or RL change (raise it, shrink it, or delete it under one building)?",
    "D3": "Could apartments, plant or amenity be relocated to cut structure, excavation or facade?",
    "D4": "Is the structural grid regular? Could columns align to remove transfers, or be smaller?",
    "D5": "Could slab fold lines, set-downs, steps and thickness changes be simplified?",
    "D6": "Could cores, stairs and lift shafts be smaller, fewer or precast?",
    "D7": "Precast or in-situ: is the choice right for each element (columns, walls, edges, stairs)?",
    "D8": "Is the facade-to-floor-area ratio high? Could articulation, curves or setbacks be simplified?",
    "D9": "Could the roof form or roof structure be lighter or simpler?",
    "D10": "Do the ground conditions suit the foundation and retention system chosen?",
    "D11": "Could repeating units (apartments, rooms, bathrooms, kitchens) be standardised or reduced in type count?",
    "D12": "Could the construction sequence or staging cut time-related preliminaries?",
}
WARN_ONLY = ("programme_rate",)     # reported, never blocking: needs an input only the team has
DESIGN_OUTCOMES = ["Finding raised", "Reviewed, no finding", "Not applicable", "Blocked - missing evidence"]
INPUT_TYPES = {
    "boq": "Priced BOQ or estimate",
    "arch_ga": "Architectural GA plans, sections and elevations",
    "finishes": "Finishes schedules (FF&E, tiles, floor and wall finishes)",
    "joinery": "Joinery elevations and details",
    "door_window": "Door, window and glazing schedules",
    "structural": "Structural GA plans, sections and details",
    "civil": "Civil and stormwater drawings",
    "landscape": "Landscape drawings and planting schedule",
    "electrical": "Electrical layouts, lighting schedule and single-line diagram",
    "mechanical": "Mechanical layouts and equipment schedule",
    "hydraulic": "Hydraulic and fire services layouts",
    "specs": "Specifications",
    "da": "DA consent and conditions",
    "reports": "Consultant reports (BCA, access, FER, Section J, BASIX/NatHERS, acoustic, geotechnical)",
    "brief": "Client brief and operator requirements",
    "tender": "ADCO tender clarifications, qualifications and trade build-ups",
}
INPUT_STATUS = ["Present", "Requested", "Not available"]
BOQ_STATUSES = ["Priced", "Included elsewhere", "Composite allowance", "Provisional sum", "Not applicable",
                "Explicitly excluded", "Unpriced", "Zero-priced", "Coverage unresolved"]


def now():
    return datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds")


def vedir(job):
    d = ROOT / "projects" / job / "output" / "ve"
    d.mkdir(parents=True, exist_ok=True)
    return d


# ----------------------------------------------------------------------------- rules library
def _norm_words(t):
    return {w for w in re.findall(r"[a-z0-9]+", (t or "").lower()) if len(w) > 2}


HDR_WORDS = {"CATEGORY", "DISCIPLINE", "DISCPLINE", "OPPORTUNITY", "BENEFIT", "RISK", "ISSUE", "COMMENT",
             "CORRECTIVE ACTIONS", "BENEFIT / CORRETIVE ACTION", "TRADE/COMPONENT", "RECOMMENDATIONS / SOLUTIONS", "ITEM"}
PERSONAL_RX = re.compile(r"raised by|owner|name|contact|email|phone", re.I)
# people named in lesson text (checked against the source workbook 08/12/26); extend when new names appear
NAME_RX = re.compile(r"\b(Brendan Sonego|Jeff Smith|(?<=Email )Jeff)\b")


def rules_import(path, out=LIB):
    """Every substantive row of every sheet becomes a source record with its sheet/row reference.
    Rows are not rules yet: duplicates are grouped, and the reviewer turns each into a
    project-specific question (docs/ve.md). Raw wording is kept verbatim."""
    import openpyxl
    wb = openpyxl.load_workbook(path, data_only=True)
    recs, per_sheet = [], {}
    for ws in wb.worksheets:
        rows = list(ws.iter_rows(values_only=True))
        # header: first row with two or more text cells
        # header: the row naming the lesson columns (skips project header blocks with names and sums)
        hdr_i = next((i for i, r in enumerate(rows) if sum(isinstance(c, str) and c.strip().upper() in HDR_WORDS for c in r) >= 2), None)
        if hdr_i is None:
            continue
        hdr = [str(c).strip() if c is not None else "" for c in rows[hdr_i]]
        drop = {j for j, h in enumerate(hdr) if PERSONAL_RX.search(h)}
        n = 0
        for i, r in enumerate(rows[hdr_i + 1:], start=hdr_i + 2):
            cells = {hdr[j] or f"col{j+1}": c for j, c in enumerate(r) if c not in (None, "") and j not in drop and j < len(hdr)}
            text = " | ".join(str(v).strip() for v in cells.values() if isinstance(v, str) and v.strip())
            if not text:              # keep short rows: flagged incomplete, never dropped
                continue
            n += 1
            recs.append({"rule_id": f"R-{len(recs)+1:03d}", "sheet": ws.title, "row": i, "raw_source": cells,
                         "raw_text": text, "review_question": "", "discipline": "", "tags": [], "applicability": "",
                         "evidence_needed": "", "cost_mechanism": "", "constraints": "", "specialist": "",
                         "duplicate_of": None, "incomplete": len(_norm_words(text)) < 3})
        per_sheet[ws.title] = n
    # duplicate groups: word-set overlap of 80% or more, earlier record is the primary
    for i, a in enumerate(recs):
        wa = _norm_words(a["raw_text"])
        for b in recs[:i]:
            if b["duplicate_of"]:
                continue
            wb_ = _norm_words(b["raw_text"])
            if wa and wb_ and len(wa & wb_) / max(len(wa | wb_), 1) >= 0.8:
                a["duplicate_of"] = b["rule_id"]; break
    for r in recs:      # names written into the lesson text itself
        for k, v in list(r["raw_source"].items()):
            if isinstance(v, str):
                r["raw_source"][k] = NAME_RX.sub("[ADCO contact]", v)
        r["raw_text"] = NAME_RX.sub("[ADCO contact]", r["raw_text"])
    # rules learnt from project VM registers (ve.py rules add) are not in the workbook: carry them over
    kept = []
    if out.exists():
        kept = [r for r in json.loads(out.read_text()).get("rules", []) if r.get("origin") == "register"]
    for r in kept:
        r["rule_id"] = f"R-{len(recs)+1:03d}"; recs.append(r)
    lib = {"source": re.sub(r"^[0-9a-f]{8}-", "", pathlib.Path(path).name), "imported_at": now(), "per_sheet": per_sheet,
           "records": len(recs), "distinct": sum(1 for r in recs if not r["duplicate_of"]), "rules": recs}
    if kept:
        lib["per_sheet"]["(learnt from VM registers)"] = len(kept)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(lib, indent=1, default=str))
    return lib


# ----------------------------------------------------------------------------- BOQ import and reconciliation
TOTAL_RX = re.compile(r"\b(sub-?\s?total|total|carried|brought forward|c/f|b/f|summary)\b", re.I)


def _num(v):
    if isinstance(v, (int, float)) and not isinstance(v, bool):
        return float(v)
    if isinstance(v, str) and re.fullmatch(r"\s*-?[\d,]*\.?\d+(e-?\d+)?\s*", v):   # CostX exports numbers as text
        return float(v.replace(",", ""))
    return None


def _status(row):
    """The pricing status of a leaf row (brief s.8). 'Incl', 'N/A' and blanks are distinct states."""
    texts = " ".join(str(row.get(k) or "") for k in ("desc", "unit", "rate_raw", "amount_raw", "note")).lower()
    amt, qty, rate = row.get("amount"), row.get("qty"), row.get("rate")
    if re.search(r"\bn/?a\b|not applicable", texts):
        return "Not applicable"
    if re.search(r"\bexcl(uded)?\b|by others|\bnic\b", texts) and not amt:
        # A priced row that mentions 'by others' or 'excluded' (e.g. 'connection by others') is priced
        # scope with a part left out, not an exclusion: boq_classify flags it part_excluded instead.
        return "Explicitly excluded"
    if re.search(r"\bincl(uded)?\b|included elsewhere|refer to", texts) and not amt:
        return "Included elsewhere"
    if re.search(r"\bp\.?\s?s\.?\b|provisional sum|prov\.? sum", texts):
        return "Provisional sum"
    if amt is not None and amt == 0:
        return "Zero-priced"
    if amt is not None:
        if qty is not None and rate is not None:
            return "Priced"
        return "Composite allowance"
    if qty is not None or rate is not None:
        return "Unpriced"
    return "Coverage unresolved"


def boq_rows(path, sheet=None, cols=None, header_row=None):
    import openpyxl
    from openpyxl.utils import column_index_from_string as ci
    wbv = openpyxl.load_workbook(path, data_only=True)
    wbf = openpyxl.load_workbook(path, data_only=False)
    wsv = wbv[sheet] if sheet else wbv.worksheets[0]
    wsf = wbf[wsv.title]
    cols = cols or {"code": "A", "desc": "B", "qty": "C", "unit": "D", "rate": "E", "amount": "F"}
    idx = {k: ci(v) for k, v in cols.items()}
    rows = []
    for r in range(1, wsv.max_row + 1):
        if header_row and r <= header_row:
            continue
        g = lambda k: wsv.cell(r, idx[k]).value if k in idx else None
        f = lambda k: wsf.cell(r, idx[k]).value if k in idx else None
        rec = {"row": r, "code": g("code"), "desc": g("desc"), "unit": g("unit"),
               "qty": _num(g("qty")), "rate": _num(g("rate")), "amount": _num(g("amount")),
               "rate_raw": g("rate") if _num(g("rate")) is None else None,
               "amount_raw": g("amount") if _num(g("amount")) is None else None,
               "formula": f("amount") if isinstance(f("amount"), str) and str(f("amount")).startswith("=") else None,
               "note": g("note") if "note" in idx else None,
               "subtotal": _num(g("subtotal")), "element": g("element"), "bldg": g("bldg")}
        if all(rec[k] in (None, "") for k in ("code", "desc", "qty", "rate", "amount", "amount_raw", "rate_raw", "subtotal")):
            continue
        rows.append(rec)
    return wsv.title, rows


def boq_classify(rows):
    """Role of every row: heading, leaf or total. Leaves get a pricing status and their trade.
    Totals are found from SUM formulas, 'total' wording, or a value only in the subtotal
    column (CostX), never from position alone. A 6-digit code heading starts a trade."""
    trade = None
    for r in rows:
        desc = str(r.get("desc") or "")
        f = (r.get("formula") or "").upper()
        code = str(r.get("code") or "").strip()
        if (f.startswith("=SUM") or (TOTAL_RX.search(desc) and r.get("qty") is None)
                or (r.get("subtotal") is not None and r.get("amount") is None and not r.get("amount_raw") and r.get("qty") is None)):
            r["role"] = "total"
            if r.get("amount") is None:
                r["amount"] = r.get("subtotal")
        elif r.get("qty") is None and r.get("rate") is None and r.get("amount") is None and not r.get("amount_raw") and not r.get("rate_raw"):
            r["role"] = "heading"
            if re.fullmatch(r"\d{6}", code):
                trade = desc.strip()
        else:
            r["role"] = "leaf"
            r["trade"] = trade
            r["status"] = _status(r)
            if r["status"] != "Explicitly excluded" and r.get("amount") and re.search(
                    r"\bexcl(uded)?\b|by others|\bnic\b", " ".join(str(r.get(k) or "") for k in ("desc", "note")).lower()):
                r["part_excluded"] = True
            amt = r.get("amount") or 0
            r["credit"] = bool(amt < 0 or (amt and re.search(r"\bcredit\b|\bsaving\b|\bve\b|\bvm\b|deduct", desc + " " + (trade or ""), re.I)))
    return rows


def boq_trades(rows):
    """Priced value and status counts per trade, from leaf rows only."""
    out = {}
    for r in rows:
        if r.get("role") != "leaf":
            continue
        t = out.setdefault(r.get("trade") or "(no trade heading)", {"amount": 0.0, "leaves": 0, "statuses": {}})
        t["amount"] = round(t["amount"] + (r.get("amount") or 0), 2); t["leaves"] += 1
        t["statuses"][r["status"]] = t["statuses"].get(r["status"], 0) + 1
    return out


def boq_reconcile(rows, grand_total=None):
    leaves = [r for r in rows if r["role"] == "leaf"]
    leaf_sum = round(sum(r["amount"] for r in leaves if r.get("amount") is not None), 2)
    totals = [r for r in rows if r["role"] == "total" and r.get("amount") is not None]
    naive = round(sum(r["amount"] for r in rows if r.get("amount") is not None), 2)
    if grand_total is None and totals:
        grand_total = max(totals, key=lambda r: r["amount"])["amount"]
    statuses = {}
    for r in leaves:
        statuses[r["status"]] = statuses.get(r["status"], 0) + 1
    credits = [{"row": r["row"], "desc": r["desc"], "amount": r["amount"]} for r in leaves if r.get("credit")]
    return {"leaf_sum": leaf_sum, "stated_total": grand_total,
            "difference": None if grand_total is None else round(leaf_sum - grand_total, 2),
            "reconciles": None if grand_total is None else abs(leaf_sum - grand_total) < 0.5,
            "naive_sum_all_amounts": naive,
            "naive_overcount_factor": None if not grand_total else round(naive / grand_total, 2),
            "leaf_rows": len(leaves), "status_counts": statuses,
            "credits": credits, "credits_total": round(sum(c["amount"] or 0 for c in credits), 2)}


def boq_import(job, path, sheet=None, cols=None, header_row=None, grand_total=None):
    title, rows = boq_rows(path, sheet, cols, header_row)
    boq_classify(rows)
    h = hashlib.sha256(pathlib.Path(path).read_bytes()).hexdigest()[:12]
    for r in rows:
        r["source_id"] = f"{h}:{title}:{r['row']}"     # immutable: workbook hash + sheet + row
    rec = boq_reconcile(rows, grand_total)
    rec["trades"] = boq_trades(rows)
    out = {"file": pathlib.Path(path).name, "sha12": h, "sheet": title, "imported_at": now(),
           "columns": cols, "reconciliation": rec, "rows": rows}
    (vedir(job) / "boq.json").write_text(json.dumps(out, indent=1, default=str))
    return out


# ----------------------------------------------------------------------------- cost builds and the package
def affected_cost(lines):
    """Sum of quantity x installed rate. Any line without a quantity, unit or rate makes the
    whole build unpriced (None), never zero."""
    if not lines:
        return None
    tot = 0.0
    for ln in lines:
        q, r, u = ln.get("qty"), ln.get("rate"), ln.get("unit")
        if ln.get("programme") and r is None:     # weeks recorded, weekly preliminaries rate not set yet: priced later
            continue
        if ln.get("amount") is not None and q is None and r is None:      # agreed lump sum / quote
            tot += float(ln["amount"]); continue
        if q is None or r is None or not u:
            return None
        tot += float(q) * float(r)
    return round(tot, 2)


def net_saving(cost):
    """cost = {baseline: [lines], alternative: [lines], implementation: [lines], programme_benefit: [lines]}"""
    base, alt = affected_cost(cost.get("baseline")), affected_cost(cost.get("alternative"))
    if base is None or alt is None:
        return None
    impl = affected_cost(cost.get("implementation")) if cost.get("implementation") else 0.0
    prog = affected_cost(cost.get("programme_benefit")) if cost.get("programme_benefit") else 0.0
    if impl is None or prog is None:
        return None
    return round(base - alt - impl + prog, 2)


def contract_value(net, margin_pct):
    """The team's register: contract value = net trade saving plus margin (escalation and DD contingency not re-run)."""
    return None if net is None or margin_pct in (None, "") else round(net * (1 + float(margin_pct) / 100), 2)


def finding_calc(f):
    a = f.get("ai", f)
    c = a.get("cost") or {}
    base, alt = affected_cost(c.get("baseline")), affected_cost(c.get("alternative"))
    net = net_saving(c) if c else None
    rng = c.get("range") or {}
    pend = sum(float(ln.get("qty") or 0) * (1 if side == "programme_benefit" else -1)
               for side in ("implementation", "programme_benefit") for ln in c.get(side) or [] if ln.get("programme") and ln.get("rate") is None)
    return {"baseline_cost": base, "alternative_cost": alt, "net": net, "programme_weeks_unpriced": pend or None,
            "low": rng.get("low"), "high": rng.get("high"),
            "direction": "Unpriced" if net is None else ("Reduction" if net > 0 else "Increase" if net < 0 else "Neutral")}


def package(findings, shared_costs=None):
    """The selected, compatible package (brief s.14). Only findings marked selected, priced and not
    rejected/withdrawn are counted; mutually exclusive picks and overlap groups are reported, not summed."""
    sel, problems = [], []
    by_id = {f["id"]: f for f in findings}
    for f in findings:
        a, u = f.get("ai", f), f.get("user", {})
        if not (u.get("selected", a.get("selected"))):
            continue
        if u.get("decision", a.get("decision", "Identified")) in ("Rejected", "Withdrawn"):
            continue
        sel.append(f)
    ids = {f["id"] for f in sel}
    groups = {}
    for f in sel:
        dep = f.get("ai", f).get("dependencies") or {}
        for x in dep.get("excludes", []):
            if x in ids and f["id"] < x:
                problems.append(f"{f['id']} and {x} are mutually exclusive: choose one")
        for x in dep.get("requires", []):
            if x not in ids:
                problems.append(f"{f['id']} requires {x}, which is not selected")
        g = dep.get("overlap_group")
        if g:
            groups.setdefault(g, []).append(f["id"])
    for g, members in groups.items():
        if len(members) > 1:
            problems.append(f"overlap group {g}: {', '.join(members)} save on the same scope; keep one or recalculate them together")
    priced = [(f, finding_calc(f)["net"]) for f in sel]
    unpriced = [f["id"] for f, n in priced if n is None]
    total = round(sum(n for _, n in priced if n is not None), 2)
    shared = affected_cost(shared_costs) if shared_costs else 0.0
    if shared is None:
        problems.append("shared implementation costs are not fully priced")
    return {"selected": sorted(ids), "unpriced_selected": unpriced,
            "total_net": None if problems or shared is None else round(total - shared, 2),
            "gross_before_shared": total, "shared_costs": shared, "problems": problems}


def _live(f):
    a, u = f.get("ai", f), f.get("user", {})
    return not (u.get("decision", a.get("decision")) in ("Rejected", "Withdrawn") or a.get("withdrawn_by_review"))


def _value(f):
    a = f.get("ai", f)
    return (a.get("exposure") or {}).get("base") if a.get("kind") == "risk" else finding_calc(f)["net"]


def overlap_alternatives(findings):
    """Findings in one overlap_group save on (or expose) the same scope. Only one counts: the one
    marked dependencies.lead, else the largest priced one. Returns the ids of the others."""
    groups = {}
    for f in findings:
        a = f.get("ai", f)
        g = (a.get("dependencies") or {}).get("overlap_group")
        if g and _live(f):
            groups.setdefault((a.get("kind"), bool(a.get("client_option")), g), []).append(f)
    skip = set()
    for members in groups.values():
        if len(members) < 2:
            continue
        lead = [m for m in members if (m.get("ai", m).get("dependencies") or {}).get("lead")]
        if not lead:
            priced = [m for m in members if _value(m) is not None]
            lead = [max(priced, key=_value)] if priced else members[:1]
        keep = lead[0].get("id")
        skip |= {m.get("id") for m in members if m.get("id") != keep}
    return skip


def maturity_totals(findings):
    """Separate views of value that must not be added together (brief s.17)."""
    out = {"priced_under_review": 0.0, "approved_forecast": 0.0, "committed_or_realised": 0.0,
           "scope_exposure_base": 0.0, "unpriced_opportunities": 0, "unpriced_risks": 0,
           "probable": 0.0, "possible": 0.0, "excluded_from_totals": 0,
           "client_options": 0, "client_options_value": 0.0,
           "estimated_savings": 0.0, "estimated_exposure": 0.0, "estimated_items": 0}
    out.update({"alternatives_excluded": 0, "alternatives_savings": 0.0, "alternatives_exposure": 0.0})
    skip = overlap_alternatives(findings)
    for f in findings:
        a, u = f.get("ai", f), f.get("user", {})
        dec = u.get("decision", a.get("decision", "Identified"))
        real = u.get("realisation", a.get("realisation", "Forecast"))
        if dec in ("Rejected", "Withdrawn") or a.get("withdrawn_by_review"):
            continue
        fid = f.get("id") or a.get("id")
        if fid in skip:                     # another way of saving on the same scope: listed, counted once
            out["alternatives_excluded"] += 1
            v = (a.get("exposure") or {}).get("base") if a.get("kind") == "risk" else finding_calc(f)["net"]
            out["alternatives_exposure" if a.get("kind") == "risk" else "alternatives_savings"] += v or 0.0
            continue
        if a.get("kind") == "risk":
            ex = (a.get("exposure") or {}).get("base")
            if ex is None:
                out["unpriced_risks"] += 1
            elif a.get("estimate"):         # Claude's own estimate: shown on its own line, never mixed in
                out["estimated_exposure"] += ex; out["estimated_items"] += 1
            else:
                out["scope_exposure_base"] += ex
            continue
        if a.get("client_option"):          # a brief change for the client to choose: listed, never in totals
            n = finding_calc(f)["net"]
            out["client_options"] += 1
            if n is not None:
                out["client_options_value"] += n
            continue
        key = u.get("status_key", a.get("status_key", "Probable"))
        if key not in COUNTED:
            out["excluded_from_totals"] += 1; continue
        n = finding_calc(f)["net"]
        if n is None:
            out["unpriced_opportunities"] += 1; continue
        if a.get("estimate"):
            out["estimated_savings"] += n; out["estimated_items"] += 1; continue
        out["probable" if key == "Probable" else "possible"] += n
        if real in ("Committed adjustment", "Realised and reconciled"):
            out["committed_or_realised"] += n
        elif dec in ("Approved", "Implemented"):
            out["approved_forecast"] += n
        else:
            out["priced_under_review"] += n
    return {k: round(v, 2) if isinstance(v, float) else v for k, v in out.items()}


# ----------------------------------------------------------------------------- findings: validation and publishing
REQ = ["id", "kind", "title", "trade", "location", "current_requirement", "proposal", "evidence", "next_action"]


def key_of(a):
    base = "|".join(str(a.get(k) or "").lower().strip() for k in ("kind", "type", "trade", "location", "title"))
    return hashlib.sha1(base.encode()).hexdigest()[:10]


EST_CONF = ("Low", "Medium", "High")


def validate_estimate(a, est):
    """A Claude estimate (quantity from a take-off or the documents, rate from the BOQ or the market)
    must show its workings: method, confidence, every source with a reference or a URL and the date
    it was read, and every cost line with qty_source and rate_source. It is labelled as an estimate."""
    errs = []
    if not est.get("method"):
        errs.append("estimate needs a method (how the quantity and rate were found)")
    if est.get("confidence") not in EST_CONF:
        errs.append(f"estimate confidence must be one of {EST_CONF}")
    src = est.get("sources") or []
    if not src:
        errs.append("estimate needs sources")
    for x in src:
        if not isinstance(x, dict) or not (x.get("ref") or x.get("url")):
            errs.append("each estimate source needs a ref (doc/sheet/row) or a url"); break
        if x.get("url") and not x.get("accessed"):
            errs.append("a web source needs the date it was accessed"); break
    lines = []
    c = a.get("cost") or {}
    for side in ("baseline", "alternative", "implementation"):
        lines += c.get(side) or []
    lines += est.get("lines") or []
    for ln in lines:
        if ln.get("qty") is not None and not ln.get("qty_source"):
            errs.append("estimate line without qty_source"); break
        if ln.get("rate") is not None and not ln.get("rate_source"):
            errs.append("estimate line without rate_source"); break
    if "estimate" not in (a.get("money") or "").lower():
        errs.append("money must say it is an estimate, e.g. 'Saving about $40k (Claude estimate, range ...)'")
    if a.get("kind") == "risk" and (a.get("exposure") or {}).get("base") is None:
        errs.append("an estimated risk needs exposure {low, base, high}")
    return errs


def validate(findings):
    errs = []
    seen = set()
    for f in findings:
        a = f.get("ai", f)
        fid = f.get("id") or a.get("id")
        for k in REQ:
            if not (f.get(k) or a.get(k)):
                errs.append(f"{fid}: missing {k}")
        if fid in seen:
            errs.append(f"{fid}: duplicate id")
        seen.add(fid)
        if a.get("kind") not in ("opportunity", "risk"):
            errs.append(f"{fid}: kind must be opportunity or risk")
        if a.get("kind") == "opportunity" and a.get("category") not in CATEGORIES:
            errs.append(f"{fid}: category must be one of {CATEGORIES}")
        if a.get("kind") == "opportunity" and a.get("status_key") not in STATUS_KEYS:
            errs.append(f"{fid}: status_key must be one of {STATUS_KEYS}")
        if a.get("confidence") is not None and a.get("confidence") not in CONFIDENCE and not a.get("withdrawn_by_review"):
            errs.append(f"{fid}: confidence must be one of {CONFIDENCE}")
        if a.get("type") and a["type"] not in TYPES:
            errs.append(f"{fid}: type '{a['type']}' not in {TYPES}")
        if not (a.get("withdrawn_by_review")):
            for k in PLAIN:
                if not a.get(k):
                    errs.append(f"{fid}: missing plain-wording field '{k}' (money; what = saving details / what's not covered; how_found; action)")
            if a.get("title") and not TITLE_RX.match(a["title"]):
                errs.append(f"{fid}: title must start with the money, e.g. 'Saving about $40k: ...' or 'Risk not priced: ...'")
        if a.get("client_option") and a.get("contract_status") != "Departure required":
            errs.append(f"{fid}: a client option is a brief change: contract_status must be 'Departure required'")
        for ev in a.get("evidence") or []:
            if not (ev.get("doc") and (ev.get("page") or ev.get("sheet") or ev.get("row") or ev.get("clause"))):
                errs.append(f"{fid}: evidence needs a document and a page/sheet/row/clause (filename alone is not enough)")
        est = a.get("estimate")
        if est:
            errs += [f"{fid}: {e}" for e in validate_estimate(a, est)]
        c = a.get("cost") or {}
        for side in ("baseline", "alternative"):
            for ln in c.get(side) or []:
                if ln.get("rate") is not None and not ln.get("rate_source"):
                    errs.append(f"{fid}: {side} rate without rate_source")
    return errs


def normalise(f):
    """Controlled values only: fold confidence spellings onto CONFIDENCE."""
    a = f.get("ai", f)
    c = a.get("confidence")
    if isinstance(c, str) and c.strip().lower() in CONF_MAP:
        a["confidence"] = CONF_MAP[c.strip().lower()]
    return f


def _lines(a):
    c = a.get("cost") or {}
    out = []
    for side in ("baseline", "alternative", "implementation", "programme_benefit"):
        out += [(side, ln) for ln in c.get(side) or []]
    out += [("estimate", ln) for ln in (a.get("estimate") or {}).get("lines") or []]
    return out


def _priced(f):
    return _value(f) is not None


def validate_v2(f, constraint_ids=None):
    """Protocol 2: what an item must carry before the team sees it (docs/ve.md, Protocol 2)."""
    a = f.get("ai", f)
    if a.get("withdrawn_by_review"):
        return []
    e = []
    opp = a.get("kind") == "opportunity"
    val = _value(f)
    if opp:
        c = a.get("cost") or {}
        if c and c.get("basis") not in COST_BASIS:
            e.append(("cost_basis", f"cost.basis must be one of {COST_BASIS}"))
        if not c.get("implementation"):
            e.append(("implementation", "cost.implementation is required: redesign, re-certification, approvals, re-testing. "
                      "If none, one explicit zero line saying why ({desc: 'None: <why>', qty 1, unit item, rate 0, rate_source 'none needed'})"))
        pg = a.get("programme")
        if not isinstance(pg, dict) or not isinstance(pg.get("effect_weeks"), (int, float)) or "critical_path" not in pg or not pg.get("note"):
            e.append(("programme", "programme {effect_weeks (+ delay, - saving), critical_path true|false, note} is required"))
        elif pg["critical_path"] and pg["effect_weeks"]:
            side = "implementation" if pg["effect_weeks"] > 0 else "programme_benefit"
            pl = [ln for ln in c.get(side) or [] if ln.get("programme")]
            if not pl:
                e.append(("programme", f"a critical-path {'delay' if pg['effect_weeks'] > 0 else 'saving'} needs a {side} line "
                          "marked programme: true (weeks x time-related preliminaries per week)"))
            elif any(ln.get("rate") is None for ln in pl):
                e.append(("programme_rate", "programme weeks not priced: enter time-related preliminaries per week (hub, Review inputs)"))
        if a.get("meets_spec") not in MEETS:
            e.append(("meets_spec", f"meets_spec must be one of {MEETS} (detail goes in meets_spec_note)"))
        cs = a.get("compliance_status")
        if cs not in COMPLIANCE_V2:
            e.append(("compliance", f"compliance_status must be one of {COMPLIANCE_V2}"))
        elif cs == "Evidence supports":
            refs = a.get("compliance_refs") or []
            if not refs or not all(isinstance(r, dict) and r.get("doc") and (r.get("clause") or r.get("page")) and r.get("quote") for r in refs):
                e.append(("compliance", "'Evidence supports' needs compliance_refs [{doc, clause|page, quote}] copied verbatim "
                          "from the standards library or a report (never from memory)"))
        elif cs == "Technical verification pending" and not (a.get("consultant") or {}).get("who"):
            e.append(("compliance", "'Technical verification pending' needs consultant {who, question}"))
        for k, allowed in (("whole_of_life", WOL), ("end_user", END_USER)):
            x = a.get(k)
            if not isinstance(x, dict) or x.get("effect") not in allowed or not x.get("note"):
                e.append((k, f"{k} {{effect: one of {allowed}, note}} is required"))
        ko = a.get("knock_on")
        if not isinstance(ko, list) or (not ko and not a.get("knock_on_note")):
            e.append(("knock_on", "knock_on [{trade, effect, finding_id?}] is required; if none, [] and knock_on_note saying what was checked"))
        dl = a.get("deadline")
        if not isinstance(dl, dict) or dl.get("stage") not in STAGES:
            e.append(("deadline", f"deadline {{stage: one of {STAGES}, note}} is required"))
        if a.get("status_key") == "Possible" and not ((a.get("consultant") or {}).get("who") and (a.get("consultant") or {}).get("question")):
            e.append(("consultant", "a Possible item needs consultant {who, question}: who must confirm what"))
    else:
        ex = a.get("exposure") or {}
        if ex.get("base") is not None and ex.get("probability") not in PROBABILITY:
            e.append(("probability", f"exposure.probability must be one of {PROBABILITY}"))
        if a.get("type") == "Scope gap":
            bs = a.get("boq_search")
            if not isinstance(bs, dict) or not bs.get("terms") or "hits" not in bs or not bs.get("note"):
                e.append(("boq_search", "a scope gap needs boq_search {terms, hits (rows found, incl. 'Incl' lines), note "
                          "saying why the hits don't cover it} from 've.py boq search'"))
    # constraints (both kinds)
    if constraint_ids is not None:
        cl = a.get("constraints")
        if not isinstance(cl, list) or (not cl and not a.get("constraints_note")):
            e.append(("constraints", "constraints [{id, effect}] from constraints.json is required; if none apply, [] and constraints_note"))
        else:
            for x in cl:
                if not isinstance(x, dict) or x.get("id") not in constraint_ids or x.get("effect") not in CON_EFFECTS:
                    e.append(("constraints", f"constraint entry {x} needs an id from constraints.json and effect one of {CON_EFFECTS}")); break
            if opp and any(isinstance(x, dict) and x.get("effect") in ("Changes - approval needed", "Breaks") for x in cl) \
                    and a.get("contract_status") != "Departure required":
                e.append(("constraints", "it changes or breaks a constraint: contract_status must be 'Departure required'"))
    # measurement and verification (priced items)
    if val is not None and abs(val) >= QTY_CHECK_MIN:
        q = a.get("qty_check")
        if not isinstance(q, dict) or q.get("method") not in QTY_METHODS or not q.get("note") or (q.get("method") != "Not possible" and not q.get("ref")):
            e.append(("qty_check", f"priced at ${QTY_CHECK_MIN:,} or more: qty_check {{method: one of {QTY_METHODS}, ref (sheet/page), note}} is required"))
        elif q.get("method") == "Not possible" and a.get("confidence") == "High":
            e.append(("qty_check", "quantity not checked against the drawings: confidence can't be High"))
    if val is not None or a.get("client_option"):
        v = a.get("verification")
        if not isinstance(v, dict) or v.get("result") not in VERIFY or not v.get("checks") or not v.get("date"):
            e.append(("verification", "a priced item needs verification {date, result: Confirmed|Corrected|Rejected, checks [...], note} "
                      "from an independent verifier (docs/ve.md, Verify)"))
        elif v["result"] == "Rejected":
            e.append(("verification", "the verifier rejected it: withdraw it (withdrawn_by_review) or rework and re-verify"))
    return e


ROW_RX = re.compile(r"\brows?\s+(\d{2,6})(?:\s*(?:-|–|to)\s*(\d{2,6}))?", re.I)
ADJ_RX = re.compile(r"adjust|less|plus|minus|%|\bx\s*\d|×|discount|factor|average|comparable|similar|benchmark|"
                    r"pro.?rata|share|part of|portion|derived|from row|excl|incl|sum of|total|apportion|split|per |assum|[+,/&]|\band\b|\bto\b", re.I)


def cited_rows(src):
    """Every BOQ row named in a source string: 'row 10', 'rows 9551 (16) + 9752 (1)', 'rows 10155-10362'.
    Parenthesised notes, dollar amounts and quantities with units are not rows."""
    m = re.search(r"\brows?\b", str(src or ""), re.I)
    if not m:
        return set()
    t = re.sub(r"\([^)]*\)|\$[\d,.]+[kKmM]?|\d[\d,.]*\s*(?:m2|m3|m\b|mm|no\b|nr\b|%|kg|t\b|item|wk|week|lm|ea\b)", " ", src[m.end():])
    t = re.split(r"[;:]|\b(?:at|x|×|less|plus|of|per)\b", t, maxsplit=1)[0]
    out = set()
    for lo, hi in re.findall(r"\b(\d{2,6})\b(?:\s*(?:-|–|to)\s*(\d{2,6})\b)?", t):
        out.add(int(lo))
        if hi:
            out.add(int(hi))
    return out


def boq_crosscheck(findings, boq):
    """Every BOQ row a finding cites must exist and be a priced leaf; a line whose rate (or quantity)
    source cites exactly one row with no adjustment must match that row (rate within 1%, quantity no more
    than the row's). Catches mistyped rows, headings cited as prices and mislabelled lines."""
    rows = {r["row"]: r for r in boq["rows"]}
    errs = []
    for f in findings:
        a = f.get("ai", f)
        if a.get("withdrawn_by_review"):
            continue
        fid = f.get("id") or a.get("id")
        cited = set()
        for ev in a.get("evidence") or []:
            if not re.search(r"boq|costx|bill of quant", str(ev.get("doc", "")), re.I):
                continue
            for lo, hi in re.findall(r"(\d{2,6})(?:\s*(?:-|–|to)\s*(\d{2,6}))?", str(ev.get("row") or "")):
                cited.add(int(lo)); hi and cited.add(int(hi))
        for side, ln in _lines(a):
            for key in ("rate_source", "qty_source"):
                src = str(ln.get(key) or "")
                if not re.search(r"boq|row", src, re.I):
                    continue
                m = ROW_RX.findall(src)
                cited |= cited_rows(src)
                if len(m) != 1 or m[0][1] or ADJ_RX.search(src):
                    continue
                r = rows.get(int(m[0][0]))
                if not r or r.get("role") != "leaf":
                    continue                     # reported below
                if key == "rate_source" and ln.get("rate") is not None and r.get("rate"):
                    if abs(abs(float(ln["rate"])) - abs(r["rate"])) > max(0.01 * abs(r["rate"]), 0.01):
                        errs.append(f"{fid}: {side} line '{str(ln.get('desc'))[:40]}' rate {ln['rate']} doesn't match BOQ row {r['row']} rate {r['rate']} "
                                    "(say how it was adjusted in rate_source, or correct it)")
                if key == "qty_source" and ln.get("qty") is not None and r.get("qty") and side in ("baseline",):
                    if float(ln["qty"]) > r["qty"] * 1.01 + 0.01:
                        errs.append(f"{fid}: baseline quantity {ln['qty']} is more than BOQ row {r['row']} holds ({r['qty']})")
        for n in sorted(cited):
            r = rows.get(n)
            if not r:
                errs.append(f"{fid}: cites BOQ row {n}, which isn't in the BOQ")
            elif r.get("role") not in ("leaf", "heading", "total"):
                errs.append(f"{fid}: BOQ row {n} has role {r.get('role')}")
    return errs


def validate_constraints(cons):
    errs, ids = [], set()
    for c in cons.get("constraints", []):
        cid = c.get("id")
        if not cid or cid in ids:
            errs.append(f"constraint {cid}: missing or duplicate id")
        ids.add(cid)
        if c.get("type") not in CON_TYPES:
            errs.append(f"constraint {cid}: type must be one of {CON_TYPES}")
        s = c.get("source") or {}
        if not (s.get("doc") and (s.get("page") or s.get("clause") or s.get("sheet"))):
            errs.append(f"constraint {cid}: source needs doc and page/clause/sheet")
        if not c.get("text"):
            errs.append(f"constraint {cid}: text (verbatim) is required")
    return errs, ids


def validate_coverage_v2(job, cov, findings):
    errs, warns = [], []
    ids = {f.get("id") for f in findings}
    dp = {x.get("q"): x for x in cov.get("design_pass") or [] if isinstance(x, dict)}
    for q, text in DESIGN_QUESTIONS.items():
        x = dp.get(q)
        if not x or x.get("outcome") not in DESIGN_OUTCOMES:
            errs.append(f"design pass {q} ('{text}') needs an outcome: one of {DESIGN_OUTCOMES}")
        elif x["outcome"] == "Finding raised" and not (x.get("finding_ids") and all(i in ids for i in x["finding_ids"])):
            errs.append(f"design pass {q}: 'Finding raised' must list existing finding_ids")
        elif x["outcome"] != "Finding raised" and not x.get("note"):
            errs.append(f"design pass {q}: say what was checked (note)")
        elif x["outcome"] != "Finding raised":
            if INCOMPLETE_RX.search(x.get("note") or ""):
                errs.append(f"design pass {q}: the note says the check wasn't finished ('{INCOMPLETE_RX.search(x['note']).group(0)}'): "
                            "finish it, or record 'Blocked - missing evidence' with the document needed")
            errs += [f"design pass {q}: {m}" for m in _verification_errs(x.get("verification"))]
    inp = cov.get("inputs") or {}
    for k, text in INPUT_TYPES.items():
        x = inp.get(k) or {}
        if x.get("status") not in INPUT_STATUS:
            errs.append(f"input '{k}' ({text}) needs status one of {INPUT_STATUS} (run 've.py intake {job}' and ask for what's missing)")
    lib = json.loads(LIB.read_text()) if LIB.exists() else {"rules": []}
    own = sum(1 for r in lib["rules"] if r.get("source_job") == job)
    bm = cov.get("benchmark")
    if bm not in ("blind", "open-book"):
        errs.append("coverage.benchmark must be 'blind' or 'open-book'")
    elif own and bm == "blind" and not cov.get("excluded_own_rules"):
        errs.append(f"the library holds {own} rules learnt from {job}'s own VM register: this run is 'open-book', not blind")
    dh = cov.get("data_handling") or {}
    if "boq_used" not in dh:
        errs.append("coverage.data_handling {boq_used, approval} is required")
    elif dh.get("boq_used") and str(dh.get("approval", "")).strip().lower() in ("", "pending", "none"):
        warns.append("a Confidential BOQ was used and no Approved AI Tools Register decision is recorded (coverage.data_handling.approval)")
    return errs, warns


def validate_rules(rules, finding_ids=()):
    """A rule outcome is a claim. 'Reviewed, no finding' and 'Not applicable' need the rule's own
    evidence; 'finding raised' must name findings that exist. Untested rules say so."""
    errs = []
    for r in rules:
        rid, o = r.get("rule_id"), r.get("outcome")
        if o not in RULE_OUTCOMES:
            errs.append(f"{rid}: outcome '{o}' not in {RULE_OUTCOMES}"); continue
        if o in RULE_NEEDS_EVIDENCE:
            ev = r.get("evidence") or []
            if not ev or not all(isinstance(e, dict) and e.get("doc") and (e.get("page") or e.get("sheet") or e.get("row") or e.get("clause")) for e in ev):
                errs.append(f"{rid}: '{o}' needs evidence (doc + page/sheet/row/clause); if it wasn't tested, use 'Not yet reviewed'")
            if not r.get("note"):
                errs.append(f"{rid}: '{o}' needs a note saying what was checked")
        if o == "Applicable - finding raised":
            ids = r.get("finding_ids") or []
            if not ids or (finding_ids and any(i not in finding_ids for i in ids)):
                errs.append(f"{rid}: 'finding raised' must list existing finding_ids")
    return errs


# A "no" whose own note says the check wasn't finished is not a "no" (Kingy D5, 13/12/2026:
# "fold lines were not counted sheet by sheet" was recorded as "reviewed, no finding").
INCOMPLETE_RX = re.compile(r"\bnot (?:been |yet )?(?:counted|checked|read|measured|taken off|reviewed|fully)\b|sheet by sheet|"
                           r"\bpartial(?:ly)? (?:check|review)|\b(?:didn't|did not|couldn't|could not|wasn't|was not) (?:check|read|count|measure)", re.I)
# Lesson results that say "nothing to raise": each is checked by an independent verifier, like a saving.
RULE_VERIFIED = ("Applicable - reviewed, no finding", "Not applicable", "Blocked - missing evidence")


def _verification_errs(v):
    if not isinstance(v, dict) or v.get("result") not in VERIFY or len(v.get("checks") or []) < 2:
        return ["needs an independent verification {result: Confirmed|Corrected|Rejected, checks [at least 2], note} "
                "('ve.py verify-pack <job> --rules')"]
    if v["result"] == "Rejected":
        return ["the verifier rejected this answer: review it again"]
    return []


def _row_set(s):
    out = set()
    for lo, hi in re.findall(r"(\d{1,6})(?:\s*(?:-|–|to)\s*(\d{1,6}))?", str(s or "")):
        lo = int(lo); hi = int(hi) if hi else lo
        out |= set(range(lo, hi + 1)) if 0 <= hi - lo <= 5000 else {lo}
    return out


def boq_hits(rows, terms):
    """Priced leaf rows whose description matches any of the terms (case-insensitive regexes)."""
    rx = [re.compile(t, re.I) for t in terms if t]
    return sorted(r["row"] for r in rows if r.get("role") == "leaf" and r.get("amount")
                  and any(x.search(r.get("desc") or "") for x in rx))


def lessons_summary(outcomes, lib_rules):
    """Counts for the hub: every lesson in the library against its result for this job."""
    by = {o.get("rule_id"): o for o in outcomes}
    res = [by.get(r["rule_id"], {}).get("outcome") or "No result" for r in lib_rules]
    n = lambda *ks: sum(1 for x in res if x in ks)
    return {"total": len(lib_rules), "answered": len(res) - n("No result", "Not yet reviewed"),
            "raised": n("Applicable - finding raised"), "no_finding": n("Applicable - reviewed, no finding"),
            "not_applicable": n("Not applicable"), "blocked": n("Blocked - missing evidence"),
            "unclear": n("Incomplete source rule - clarification required"),
            "not_reviewed": n("Not yet reviewed"), "no_result": n("No result"),
            "verified": sum(1 for r in lib_rules if (by.get(r["rule_id"], {}).get("verification") or {}).get("result") in ("Confirmed", "Corrected"))}


def validate_rules_v2(outcomes, lib_rules, findings, boq_rows, cov):
    """Protocol 2 for the lessons-learnt library (owner's direction 13/12/2026): every lesson gets a
    result; a 'no' says what was searched in the BOQ and accounts for every priced row it finds; every
    'no' is independently verified; 'blocked' names the missing input. Returns [(code, message)]."""
    out = []
    by = {o.get("rule_id"): o for o in outcomes}
    live = {f.get("id") for f in findings if _live(f)}
    inputs = (cov or {}).get("inputs") or {}
    for r in lib_rules:
        if r["rule_id"] not in by:
            out.append(("lessons", f"{r['rule_id']}: no result recorded for this lesson: every lesson in the library needs one"))
    for o in outcomes:
        rid, oc, note = o.get("rule_id"), o.get("outcome"), o.get("note") or ""
        if oc == "Not yet reviewed":
            out.append(("lessons", f"{rid}: not yet reviewed: every lesson needs a result before the run is complete"))
        if oc == "Applicable - finding raised" and o.get("finding_ids") and not any(i in live for i in o["finding_ids"]):
            out.append(("lessons", f"{rid}: every finding it names is withdrawn ({', '.join(o['finding_ids'])}): review the lesson again"))
        if oc in RULE_VERIFIED:
            m = INCOMPLETE_RX.search(note)
            if m:
                out.append(("lessons", f"{rid}: the note says the check wasn't finished ('{m.group(0)}'): finish it, or record what is missing"))
            out += [("lesson_verification", f"{rid}: {x}") for x in _verification_errs(o.get("verification"))]
        if oc == "Applicable - reviewed, no finding" and boq_rows is not None:
            terms = o.get("boq_terms") or []
            if not terms:
                out.append(("lesson_boq", f"{rid}: say which BOQ terms were searched (boq_terms, e.g. ['set-?down', 'downturn'])"))
            else:
                seen = set()
                for c in o.get("boq_considered") or []:
                    if isinstance(c, dict) and c.get("why"):
                        seen |= _row_set(c.get("rows"))
                miss = [x for x in boq_hits(boq_rows, terms) if x not in seen]
                if miss:
                    out.append(("lesson_boq", f"{rid}: the BOQ prices {len(miss)} rows matching {terms} that the answer doesn't account for "
                                f"(rows {', '.join(map(str, miss[:8]))}{'…' if len(miss) > 8 else ''}): list them in boq_considered "
                                "[{rows, why}] or raise a finding"))
        if oc == "Blocked - missing evidence":
            need = o.get("needs_input")
            if need not in INPUT_TYPES:
                out.append(("lessons", f"{rid}: 'blocked' must name the missing input (needs_input: one of {list(INPUT_TYPES)})"))
            elif (inputs.get(need) or {}).get("status") == "Present":
                out.append(("lessons", f"{rid}: blocked on '{need}', but that input is Present: review the lesson"))
    return out


def trade_coverage(job, findings, cov=None, share=TRADE_SHARE, protocol=1):
    """Every BOQ trade above `share` of the leaf total needs a finding (evidence citing one of its
    rows) or a reasoned entry in coverage.json 'trades'. Returns (table, errors)."""
    p = vedir(job) / "boq.json"
    if not p.exists():
        return [], []
    b = json.loads(p.read_text())
    rows = {r["row"]: r for r in b["rows"]}
    total = b["reconciliation"]["leaf_sum"] or 1
    by_trade = {}
    for f in findings:
        a = f.get("ai", f)
        if a.get("withdrawn_by_review"):
            continue
        for ev in a.get("evidence") or []:
            for n in re.findall(r"\d+", str(ev.get("row") or "")):
                t = (rows.get(int(n)) or {}).get("trade")
                if t:
                    by_trade.setdefault(t, set()).add(f.get("id") or a.get("id"))
    reviewed = (cov or {}).get("trades") or {}
    table, errs = [], []
    cum = 0.0
    for t, v in sorted(b["reconciliation"]["trades"].items(), key=lambda kv: -kv[1]["amount"]):
        pct = v["amount"] / total
        top = cum < TOP_TRADES_SHARE; cum += pct
        fs = sorted(by_trade.get(t, []))
        rv = reviewed.get(t) or {}
        state = "finding" if fs else (rv.get("status") or "")
        table.append({"trade": t, "amount": v["amount"], "share": round(pct * 100, 2), "findings": fs, "review": state, "note": rv.get("note", "")})
        if pct >= share and not fs and not (rv.get("status") and rv.get("note")):
            errs.append(f"trade '{t}' ({pct*100:.1f}% of cost) has no finding and no reviewed entry in coverage.json 'trades'")
        if protocol >= 2 and top and int(rv.get("passes") or 0) < 2:
            errs.append(f"trade '{t}' is in the top {int(TOP_TRADES_SHARE*100)}% of cost: it needs two independent review passes "
                        "(coverage.json trades[t].passes = 2) because single runs miss different things")
    return table, errs


def rank(findings):
    """The shortlist: live, priced, counted opportunities that aren't overlap alternatives, ordered by
    net x likelihood (Probable 0.8, Possible 0.4), halved if it needs a departure. Top risks by
    exposure x probability. Implementation and programme costs are already inside net."""
    skip = overlap_alternatives(findings)
    pw = {"Low": 0.2, "Medium": 0.5, "High": 0.8}
    opps, risks = [], []
    for f in findings:
        a, u = f.get("ai", f), f.get("user", {})
        if not _live(f) or f.get("id") in skip:
            continue
        v = _value(f)
        if v is None:
            continue
        if a.get("kind") == "risk":
            risks.append({"id": f["id"], "score": round(v * pw.get((a.get("exposure") or {}).get("probability"), 0.5), 2)})
            continue
        key = u.get("status_key", a.get("status_key"))
        if a.get("client_option") or key not in LIKELIHOOD or v <= 0:
            continue
        sc = v * LIKELIHOOD[key] * (0.5 if a.get("contract_status") == "Departure required" else 1.0)
        opps.append({"id": f["id"], "score": round(sc, 2), "deadline": (a.get("deadline") or {}).get("stage", "")})
    opps.sort(key=lambda x: -x["score"]); risks.sort(key=lambda x: -x["score"])
    return {"shortlist": opps[:SHORTLIST], "top_risks": risks[:10]}


def source_fingerprints(job):
    """What the run read: each restored file's sha256 (source_manifest.json) and the BOQ's hash."""
    out = {}
    mp = ROOT / "projects" / job / "output" / "source_manifest.json"
    if mp.exists():
        for r in json.loads(mp.read_text()).get("restored", []):
            out[r.get("local") or r.get("path")] = r.get("sha256")
    bp = vedir(job) / "boq.json"
    if bp.exists():
        out["BOQ"] = json.loads(bp.read_text()).get("sha12")
    return out


def protocol_of(d):
    return int((d.get("run") or {}).get("protocol") or 1)


def full_check(job, d):
    """All checks. Protocol-2 rules are errors on a protocol-2 run; on an older run they are
    reported as gaps (counts by check), so the register still publishes with the gap shown."""
    fs = [normalise(f) for f in d.get("findings", [])]
    proto = protocol_of(d)
    errs, warns, gaps = validate(fs), [], {}
    ids = {f.get("id") for f in fs}
    rp, cp = vedir(job) / "rules.json", vedir(job) / "coverage.json"
    if rp.exists():
        errs += validate_rules(json.loads(rp.read_text()).get("outcomes", []), ids)
    cov = json.loads(cp.read_text()) if cp.exists() else {}
    _, terrs = trade_coverage(job, fs, cov, protocol=proto)
    errs += terrs
    bp = vedir(job) / "boq.json"
    if bp.exists():
        errs += boq_crosscheck(fs, json.loads(bp.read_text()))
    conp = ROOT / "projects" / job / "output" / "constraints.json"
    cids = None
    v2 = []
    if conp.exists():
        cerrs, cids = validate_constraints(json.loads(conp.read_text()))
        v2 += [("constraints_file", x) for x in cerrs]
    else:
        v2.append(("constraints_file", f"projects/{job}/output/constraints.json is missing: build the constraints register first"))
        cids = set()
    for f in fs:
        v2 += [(k, f"{f.get('id')}: {m}") for k, m in validate_v2(f, cids)]
    cerr, warns = validate_coverage_v2(job, cov, fs)
    v2 += [("coverage", x) for x in cerr]
    if rp.exists() and LIB.exists():
        brows = json.loads(bp.read_text())["rows"] if bp.exists() else None
        v2 += validate_rules_v2(json.loads(rp.read_text()).get("outcomes", []), json.loads(LIB.read_text())["rules"], fs, brows, cov)
    soft = [x for x in v2 if x[0] in WARN_ONLY]
    v2 = [x for x in v2 if x[0] not in WARN_ONLY]
    if soft:
        warns.append(f"{len(soft)} items have programme weeks with no weekly preliminaries rate: enter it in the hub's Review inputs")
    if proto >= 2:
        errs += [m for _, m in v2]
    else:
        for k, _ in v2:
            gaps[k] = gaps.get(k, 0) + 1
        if v2:
            warns.append(f"made under protocol {proto}: {len(v2)} protocol-2 gaps ({', '.join(f'{k} {n}' for k, n in sorted(gaps.items()))}); "
                         "they block publishing once run.protocol is 2")
    return fs, errs, warns, gaps, v2


def load_findings(job):
    p = vedir(job) / "findings.json"
    if not p.exists():
        return {"run": {}, "findings": []}
    return json.loads(p.read_text())


def cmd_check(a):
    d = load_findings(a.job)
    fs, errs, warns, gaps, v2 = full_check(a.job, d)
    for f in fs:
        f["calc"] = finding_calc(f)
    out = {"findings": len(fs), "protocol": protocol_of(d), "errors": errs, "warnings": warns, "protocol2_gaps": gaps,
           "package": package(fs, d.get("shared_costs")), "maturity": maturity_totals(fs), **rank(fs)}
    if a.gaps:
        out["protocol2_gap_list"] = [m for _, m in v2]
    print(json.dumps(out, indent=1))
    if errs:
        sys.exit(1)


def cmd_publish(a):
    """Writes for the hub. Each finding's `ai` part is replaced; its `user` part (decisions, notes,
    owners, written on the page) is copied back unchanged and the write is pinned with if_version.
    Pass --hub-dir with an ArtifactData list of ve/<job>/findings saved there, so versions are pinned."""
    d = load_findings(a.job)
    fs, errs, warns, gaps, _ = full_check(a.job, d)
    if errs:
        sys.exit("fix findings.json first:\n  " + "\n  ".join(errs))
    existing = {}
    hd = ROOT / a.hub_dir / "ve" / a.job / "findings"
    if hd.exists():
        for p in hd.glob("*.json"):
            j = json.loads(p.read_text())
            existing[p.stem] = j
    out = vedir(a.job) / "hub"; out.mkdir(exist_ok=True)
    writes = []
    run_id = d.get("run", {}).get("id") or now()
    for f in fs:
        aipart = {k: v for k, v in f.items() if k not in ("user", "calc")}
        aipart["key"] = aipart.get("key") or key_of(aipart)
        aipart["calc"] = finding_calc(f)
        aipart["run_id"] = run_id
        p = out / f"{f['id']}.json"
        ex = existing.get(f["id"])
        if ex:
            ver = ex.get("version") or ex.get("_version")
            prev = (ex.get("data") or ex).get("ai") or {}
            if prev.get("key") and prev["key"] != aipart["key"]:
                aipart["needs_review"] = True          # same id, changed scope: keep the user's decision visible as stale
            # full replace of `ai` (so dropped fields go), with the page's `user` part copied back
            # unchanged; if_version makes the write fail if someone edited it since the list was read
            p.write_text(json.dumps({"ai": aipart, "user": (ex.get("data") or ex).get("user") or {}, "updatedAt": now()}))
            w = {"op": "set", "collection": f"ve/{a.job}/findings", "doc_id": f["id"], "file_path": str(p)}
            if ver:
                w["if_version"] = ver
        else:
            p.write_text(json.dumps({"ai": aipart, "user": {}, "updatedAt": now()}))
            w = {"op": "set", "collection": f"ve/{a.job}/findings", "doc_id": f["id"], "file_path": str(p)}
        writes.append(w)
    head = {"updatedAt": now(), "last_run": d.get("run", {}), "counts": {
                "opportunities": sum(1 for f in fs if f.get("kind") == "opportunity"),
                "risks": sum(1 for f in fs if f.get("kind") == "risk")},
            "maturity": maturity_totals(fs), "package": package(fs, d.get("shared_costs")),
            "protocol": protocol_of(d), "protocol2_gaps": gaps, "warnings": warns,
            "alternatives": sorted(overlap_alternatives(fs)), "sources": source_fingerprints(a.job), **rank(fs)}
    hp = out / "_head.json"; hp.write_text(json.dumps(head))
    writes.append({"op": "update" if a.head_exists else "set", "collection": "ve", "doc_id": a.job, "file_path": str(hp)})
    rp = vedir(a.job) / "rules.json"
    if rp.exists() and LIB.exists():
        lib = json.loads(LIB.read_text())["rules"]
        rd = json.loads(rp.read_text())
        by = {o.get("rule_id"): o for o in rd.get("outcomes", [])}
        # every lesson in the library, in workbook order, with its result: the hub lists all of them
        rd["outcomes"] = [{**{"rule_id": r["rule_id"], "outcome": "No result"}, **by.get(r["rule_id"], {}),
                           "sheet": r.get("sheet"), "row": r.get("row"), "rule": r.get("raw_text"),
                           "origin": r.get("origin") or "workbook", "source_job": r.get("source_job")} for r in lib]
        rd["summary"] = lessons_summary(list(by.values()), lib)
        head["lessons"] = rd["summary"]
        hp.write_text(json.dumps(head))
        # a hub document holds at most 256 KB: spill the outcomes into _outcomes-2, -3 ... (the hub joins them)
        parts, cur = [], []
        for o in rd["outcomes"]:
            if cur and len(json.dumps(cur + [o])) > RULES_PART_BYTES:
                parts.append(cur); cur = []
            cur.append(o)
        parts.append(cur)
        rd["outcomes"], rd["parts"] = parts[0], len(parts)
        (out / "_rules.json").write_text(json.dumps(rd))
        for i, part in enumerate(parts[1:], 2):
            (out / f"_rules-{i}.json").write_text(json.dumps({"part": i, "outcomes": part}))
    cp = vedir(a.job) / "coverage.json"
    if cp.exists():
        writes.append({"op": "set", "collection": f"ve/{a.job}/coverage", "doc_id": "_summary", "file_path": str(cp)})
    if (out / "_rules.json").exists():
        n = json.loads((out / "_rules.json").read_text()).get("parts", 1)
        writes.append({"op": "set", "collection": f"ve/{a.job}/rules", "doc_id": "_outcomes", "file_path": str(out / "_rules.json")})
        writes += [{"op": "set", "collection": f"ve/{a.job}/rules", "doc_id": f"_outcomes-{i}", "file_path": str(out / f"_rules-{i}.json")} for i in range(2, n + 1)]
    elif (vedir(a.job) / "rules.json").exists():
        writes.append({"op": "set", "collection": f"ve/{a.job}/rules", "doc_id": "_outcomes", "file_path": str(vedir(a.job) / "rules.json")})
    print(json.dumps(writes, indent=1))
    print(f"{len(writes)} writes. Send in ArtifactData batches of at most 50 (pin if_version on existing documents).")


RULES_PART_BYTES = 200_000  # well under the hub's 256 KB per document


def cmd_coverage(a):
    d = load_findings(a.job)
    cp = vedir(a.job) / "coverage.json"
    table, errs = trade_coverage(a.job, d.get("findings", []), json.loads(cp.read_text()) if cp.exists() else {})
    for t in table:
        print(f"{t['share']:6.2f}%  {t['trade'][:40]:40}  {', '.join(t['findings'])[:40] or t['review'] or '-- NOT REVIEWED --'}")
    print("\n".join(errs) or "every trade over the threshold is covered")


def rules_add(path, out=LIB):
    """Add generic lessons from a project's VM register (a JSON list prepared by the reviewer:
    {category, discipline, opportunity, benefit, applies_when, check}). No names, prices or
    project-specific quantities. Each becomes a rule with origin 'register'."""
    lib = json.loads(out.read_text())
    new = json.loads(pathlib.Path(path).read_text())
    have = {_frozen(r["raw_text"]) for r in lib["rules"]}
    added = 0
    for x in new["rules"]:
        text = " | ".join(str(x.get(k)).strip() for k in ("category", "discipline", "opportunity", "benefit") if x.get(k))
        if MONEY_RX.search(text) or NAME_RX.search(text):
            sys.exit(f"remove prices/names first: {text[:80]}")
        if _frozen(text) in have:
            continue
        lib["rules"].append({"rule_id": f"R-{len(lib['rules'])+1:03d}", "sheet": "VM register: " + new.get("source", "project"),
                             "row": None, "raw_source": x, "raw_text": text, "review_question": x.get("check", ""),
                             "discipline": x.get("discipline", ""), "tags": x.get("tags", []), "applicability": x.get("applies_when", ""),
                             "evidence_needed": x.get("check", ""), "cost_mechanism": x.get("benefit", ""), "constraints": x.get("constraints", ""),
                             "specialist": x.get("specialist", ""), "duplicate_of": None, "incomplete": False, "origin": "register",
                             "source_job": new.get("source_job", "")})
        added += 1
    lib["records"] = len(lib["rules"]); lib["distinct"] = sum(1 for r in lib["rules"] if not r["duplicate_of"])
    lib["per_sheet"]["(learnt from VM registers)"] = sum(1 for r in lib["rules"] if r.get("origin") == "register")
    out.write_text(json.dumps(lib, indent=1, default=str))
    return added


MONEY_RX = re.compile(r"\$\s?\d|\d{2,3},\d{3}")


def _frozen(t):
    return frozenset(_norm_words(t))


def cmd_rules(a):
    if a.action == "add":
        print(f"{rules_add(a.path)} rule(s) added"); return
    if a.action == "import":
        lib = rules_import(a.path)
        print(json.dumps({k: lib[k] for k in ("source", "per_sheet", "records", "distinct")}, indent=1))
    else:
        lib = json.loads(LIB.read_text())
        print(json.dumps({k: lib[k] for k in ("source", "per_sheet", "records", "distinct")}, indent=1))


def _cols(s):
    return dict(kv.split("=") for kv in s.split(",")) if s else None


def cmd_boq(a):
    if a.action == "search":
        return cmd_boq_search(a)
    if a.action == "rows":
        return cmd_boq_rows(a)
    if a.action == "import":
        out = boq_import(a.job, a.path, a.sheet, _cols(a.cols), a.header_row, a.total)
        print(json.dumps(out["reconciliation"], indent=1, default=str))
    else:
        b = json.loads((vedir(a.job) / "boq.json").read_text())
        print(json.dumps(b["reconciliation"], indent=1, default=str))


def cmd_boq_search(a):
    """Search every BOQ row (incl. 'Incl', N/A and zero lines) for terms, before calling scope 'not priced'."""
    b = json.loads((vedir(a.job) / "boq.json").read_text())
    rx = re.compile(a.path, re.I)
    hits = [r for r in b["rows"] if rx.search(" ".join(str(r.get(k) or "") for k in ("desc", "note", "element", "code")))]
    for r in hits:
        print(f"row {r['row']:>6}  {r.get('role',''):7} {r.get('status',''):22} {r.get('trade','')[:18]:18} {str(r.get('desc'))[:70]}")
    print(f"{len(hits)} rows match /{a.path}/. Record them in boq_search {{terms, hits, note}}.")


def cmd_boq_rows(a):
    b = json.loads((vedir(a.job) / "boq.json").read_text())
    rows = {r["row"]: r for r in b["rows"]}
    for n in re.findall(r"\d+", a.path or ""):
        r = rows.get(int(n))
        print(json.dumps(r, default=str) if r else f"row {n}: not in the BOQ")


def cmd_intake(a):
    """Which VE inputs the job has (from the sheet index and restored files), and what to ask for."""
    out = ROOT / "projects" / a.job / "output"
    names = []
    si = out / "sheet-index.json"
    if si.exists():
        j = json.loads(si.read_text())
        rows = j if isinstance(j, list) else j.get("sheets", [])
        names += [" ".join(str(r.get(k) or "") for k in ("file", "title", "number", "drawing_no")) for r in rows if isinstance(r, dict)]
    for sub in ("drawings", "reports", "pricing"):
        d = ROOT / "projects" / a.job / sub
        if d.exists():
            names += [str(p.relative_to(d.parent)) for p in d.rglob("*") if p.is_file()]
    if (vedir(a.job) / "boq.json").exists():
        names.append("pricing/boq.json (imported)")
    blob = "\n".join(names).lower()
    hints = {"boq": r"pricing/|boq|estimate|costx", "arch_ga": r"architect|general arrangement|floor plan|\bga\b",
             "finishes": r"finish|ff&e|tile schedule|\bt-\d", "joinery": r"joinery", "door_window": r"door|window|glaz",
             "structural": r"structur|\bs-\d", "civil": r"civil|stormwater|\bc-\d", "landscape": r"landscape|planting",
             "electrical": r"electrical|lighting|single.?line|\be-\d", "mechanical": r"mechanical|\bm-\d",
             "hydraulic": r"hydraulic|fire services|sprinkler|\bh-\d", "specs": r"specification|\bspec\b",
             "da": r"consent|\bda\b|condition", "reports": r"reports/", "brief": r"brief", "tender": r"clarification|qualification|tender"}
    for k, text in INPUT_TYPES.items():
        seen = bool(re.search(hints[k], blob))
        print(f"{'found  ' if seen else 'MISSING'}  {k:12} {text}")
    print("\nAsk the user for the MISSING inputs before the scan (hub Drawings tab), then record each in coverage.json "
          "inputs {key: {status: Present|Requested|Not available, ref|note}}.")


def _verify_pack_rules(job, d, rows, want=None):
    """One file per lesson answered 'no' (no finding, not applicable, blocked) or not yet answered, for an
    independent verifier: the lesson as written in the workbook, the answer, and every priced BOQ row
    matching its search terms."""
    lib = {r["rule_id"]: r for r in json.loads(LIB.read_text())["rules"]}
    rp = vedir(job) / "rules.json"
    outs = {o["rule_id"]: o for o in (json.loads(rp.read_text()).get("outcomes", []) if rp.exists() else [])}
    od = ROOT / ".tmp" / "ve" / "verify" / job / "rules"; od.mkdir(parents=True, exist_ok=True)
    fids = {f["id"]: f.get("ai", f).get("title") for f in d.get("findings", [])}
    n = 0
    for rid, lr in lib.items():
        o = outs.get(rid) or {"rule_id": rid, "outcome": "No result"}
        if want and rid not in want:
            continue
        if not want and o.get("outcome") not in RULE_VERIFIED:
            continue
        hits = boq_hits(list(rows.values()), o.get("boq_terms") or []) if rows else []
        pack = {"lesson": lr, "answer": o, "boq_hits": [rows[r] for r in hits[:80]], "boq_hit_count": len(hits),
                "findings_named": {i: fids.get(i) for i in o.get("finding_ids") or []}}
        (od / f"{rid}.json").write_text(json.dumps(pack, indent=1, default=str)); n += 1
    print(f"{n} lesson verification packs in {od} (git-ignored; Confidential). Brief: docs/ve.md, Verify.")


def cmd_verify_pack(a):
    """One file per priced finding for an independent verifier: the finding and the text of every BOQ row it cites."""
    d = load_findings(a.job)
    bp = vedir(a.job) / "boq.json"
    rows = {r["row"]: r for r in json.loads(bp.read_text())["rows"]} if bp.exists() else {}
    want = set(a.ids.split(",")) if a.ids else None
    if getattr(a, "rules", False):
        return _verify_pack_rules(a.job, d, rows, want)
    od = ROOT / ".tmp" / "ve" / "verify" / a.job; od.mkdir(parents=True, exist_ok=True)
    n = 0
    for f in d.get("findings", []):
        a2 = f.get("ai", f)
        if a2.get("withdrawn_by_review") or (want and f["id"] not in want):
            continue
        if not want and _value(f) is None and not a2.get("client_option"):
            continue
        cited = set()
        for ev in a2.get("evidence") or []:
            cited |= {int(x) for x in re.findall(r"\d{2,6}", str(ev.get("row") or ""))}
        for _, ln in _lines(a2):
            for k in ("rate_source", "qty_source"):
                for lo, hi in ROW_RX.findall(str(ln.get(k) or "")):
                    cited.add(int(lo)); hi and cited.add(int(hi))
        pack = {"finding": f, "calc": finding_calc(f), "boq_rows": [rows[r] for r in sorted(cited) if r in rows][:60]}
        (od / f"{f['id']}.json").write_text(json.dumps(pack, indent=1, default=str)); n += 1
    print(f"{n} verification packs in {od} (git-ignored; Confidential). Brief: docs/ve.md, Verify.")


def cmd_stale(a):
    """Findings whose cited sources changed since the run (new drawing revision or a new BOQ)."""
    d = load_findings(a.job)
    then = (d.get("run") or {}).get("sources") or {}
    now_ = source_fingerprints(a.job)
    changed = {k for k in set(then) | set(now_) if then.get(k) != now_.get(k)}
    if not then:
        print("this run recorded no source fingerprints (run.sources); record them with 've.py stamp'"); return
    if not changed:
        print("no source has changed since the run"); return
    print("changed: " + ", ".join(sorted(changed)))
    stems = {pathlib.Path(k).stem.split(" [")[0].lower() for k in changed if k != "BOQ"}
    hit = []
    for f in d.get("findings", []):
        a2 = f.get("ai", f)
        docs = " ".join(str(e.get("doc", "")) for e in a2.get("evidence") or []).lower()
        if ("BOQ" in changed and re.search(r"boq|costx", docs)) or any(s and s in docs for s in stems):
            hit.append(f["id"])
    print(f"{len(hit)} findings cite a changed source and need re-checking (set needs_review): " + ", ".join(hit))


def cmd_stamp(a):
    d = load_findings(a.job)
    d.setdefault("run", {})["sources"] = source_fingerprints(a.job)
    (vedir(a.job) / "findings.json").write_text(json.dumps(d, indent=1))
    print(f"recorded {len(d['run']['sources'])} source fingerprints in run.sources")


def _hub_findings(job, hub_dir):
    hd = ROOT / hub_dir / "ve" / job / "findings"
    out = []
    for p in sorted(hd.glob("*.json")) if hd.exists() else []:
        j = json.loads(p.read_text()); j = j.get("data") or j
        out.append((p.stem, j.get("ai") or {}, j.get("user") or {}))
    return out


def cmd_precision(a):
    """The team's grading of Claude's items (hub: Your decision, Team grade): how many are useful."""
    g = {}
    by_reason = {}
    for fid, ai, u in _hub_findings(a.job, a.hub_dir):
        k = u.get("grade")
        if k:
            g[k] = g.get(k, 0) + 1
            if k == "Reject" and u.get("grade_reason"):
                by_reason.setdefault(u["grade_reason"], []).append(fid)
    n = sum(g.values())
    if not n:
        print("no items graded yet: ask the team to grade at least 30 (hub, Value engineering, item, Team grade)"); return
    useful = g.get("Accept", 0) + g.get("Accept with changes", 0)
    print(json.dumps({"graded": n, "grades": g, "useful_share": round(useful / n, 3),
                      "new_to_team_share": round(sum(v for k, v in g.items() if k != "Already known" and k != "Reject") / n, 3),
                      "reject_reasons": by_reason}, indent=1))


def cmd_calibration(a):
    """Claude estimates against the quotes or actuals the team recorded (user.actual_net): % error by trade.
    Writes ve/calibration.json (percentages only, no prices) so the next estimate can be adjusted."""
    rows = []
    for fid, ai, u in _hub_findings(a.job, a.hub_dir):
        act = u.get("actual_net")
        if act in (None, "") or not ai.get("estimate"):
            continue
        est = (ai.get("calc") or {}).get("net") if ai.get("kind") != "risk" else (ai.get("exposure") or {}).get("base")
        if not est:
            continue
        rows.append({"id": fid, "trade": ai.get("trade", ""), "confidence": ai["estimate"].get("confidence"),
                     "error_pct": round((float(est) - float(act)) / abs(float(act)) * 100, 1) if float(act) else None})
    by = {}
    for r in rows:
        if r["error_pct"] is not None:
            by.setdefault(r["trade"], []).append(r["error_pct"])
    summary = {t: {"n": len(v), "mean_error_pct": round(sum(v) / len(v), 1)} for t, v in by.items()}
    cp = ROOT / "ve" / "calibration.json"
    allc = json.loads(cp.read_text()) if cp.exists() else {}
    allc[a.job] = {"updated": now(), "by_trade": summary, "items": len(rows)}
    cp.write_text(json.dumps(allc, indent=1))
    print(json.dumps(allc[a.job], indent=1))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("rules"); s.add_argument("action", choices=["import", "show", "add"]); s.add_argument("path", nargs="?"); s.set_defaults(f=cmd_rules)
    s = sub.add_parser("boq"); s.add_argument("action", choices=["import", "summary", "search", "rows"]); s.add_argument("job"); s.add_argument("path", nargs="?")
    s.add_argument("--sheet"); s.add_argument("--cols"); s.add_argument("--header-row", type=int); s.add_argument("--total", type=float); s.set_defaults(f=cmd_boq)
    s = sub.add_parser("check"); s.add_argument("job"); s.add_argument("--gaps", action="store_true", help="list every protocol-2 gap"); s.set_defaults(f=cmd_check)
    s = sub.add_parser("intake"); s.add_argument("job"); s.set_defaults(f=cmd_intake)
    s = sub.add_parser("verify-pack"); s.add_argument("job"); s.add_argument("--ids")
    s.add_argument("--rules", action="store_true", help="packs for lessons answered 'no' (or --ids R-001,...)"); s.set_defaults(f=cmd_verify_pack)
    s = sub.add_parser("stale"); s.add_argument("job"); s.set_defaults(f=cmd_stale)
    s = sub.add_parser("stamp"); s.add_argument("job"); s.set_defaults(f=cmd_stamp)
    for name, fn in (("precision", cmd_precision), ("calibration", cmd_calibration)):
        s = sub.add_parser(name); s.add_argument("job"); s.add_argument("--hub-dir", default=".tmp/ve-hub"); s.set_defaults(f=fn)
    s = sub.add_parser("coverage"); s.add_argument("job"); s.set_defaults(f=cmd_coverage)
    s = sub.add_parser("publish"); s.add_argument("job"); s.add_argument("--hub-dir", default=".tmp/ve-hub")
    s.add_argument("--head-exists", action="store_true"); s.set_defaults(f=cmd_publish)
    a = ap.parse_args(); a.f(a)


if __name__ == "__main__":
    main()
