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
TRADE_SHARE = 0.005     # a BOQ trade over 0.5% of the leaf total must be reviewed (finding or reasoned no-finding)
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
    if re.search(r"\bexcl(uded)?\b|by others|\bnic\b", texts):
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
    return {"baseline_cost": base, "alternative_cost": alt, "net": net,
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


def maturity_totals(findings):
    """Separate views of value that must not be added together (brief s.17)."""
    out = {"priced_under_review": 0.0, "approved_forecast": 0.0, "committed_or_realised": 0.0,
           "scope_exposure_base": 0.0, "unpriced_opportunities": 0, "unpriced_risks": 0,
           "probable": 0.0, "possible": 0.0, "excluded_from_totals": 0,
           "client_options": 0, "client_options_value": 0.0,
           "estimated_savings": 0.0, "estimated_exposure": 0.0, "estimated_items": 0}
    for f in findings:
        a, u = f.get("ai", f), f.get("user", {})
        dec = u.get("decision", a.get("decision", "Identified"))
        real = u.get("realisation", a.get("realisation", "Forecast"))
        if dec in ("Rejected", "Withdrawn") or a.get("withdrawn_by_review"):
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


def trade_coverage(job, findings, cov=None, share=TRADE_SHARE):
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
    for t, v in sorted(b["reconciliation"]["trades"].items(), key=lambda kv: -kv[1]["amount"]):
        pct = v["amount"] / total
        fs = sorted(by_trade.get(t, []))
        rv = reviewed.get(t) or {}
        state = "finding" if fs else (rv.get("status") or "")
        table.append({"trade": t, "amount": v["amount"], "share": round(pct * 100, 2), "findings": fs, "review": state, "note": rv.get("note", "")})
        if pct >= share and not fs and not (rv.get("status") and rv.get("note")):
            errs.append(f"trade '{t}' ({pct*100:.1f}% of cost) has no finding and no reviewed entry in coverage.json 'trades'")
    return table, errs


def load_findings(job):
    p = vedir(job) / "findings.json"
    if not p.exists():
        return {"run": {}, "findings": []}
    return json.loads(p.read_text())


def cmd_check(a):
    d = load_findings(a.job)
    fs = d.get("findings", [])
    errs = validate(fs)
    for f in fs:
        f["calc"] = finding_calc(f)
    pk = package(fs, d.get("shared_costs"))
    mt = maturity_totals(fs)
    ids = {f.get("id") for f in fs}
    rp, cp = vedir(a.job) / "rules.json", vedir(a.job) / "coverage.json"
    if rp.exists():
        errs += validate_rules(json.loads(rp.read_text()).get("outcomes", []), ids)
    cov = json.loads(cp.read_text()) if cp.exists() else {}
    _, terrs = trade_coverage(a.job, fs, cov)
    errs += terrs
    print(json.dumps({"findings": len(fs), "errors": errs, "package": pk, "maturity": mt}, indent=1))
    if errs:
        sys.exit(1)


def cmd_publish(a):
    """Writes for the hub. Each finding's `ai` part is replaced; its `user` part (decisions, notes,
    owners, written on the page) is copied back unchanged and the write is pinned with if_version.
    Pass --hub-dir with an ArtifactData list of ve/<job>/findings saved there, so versions are pinned."""
    d = load_findings(a.job)
    fs = d.get("findings", [])
    errs = validate(fs)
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
            "maturity": maturity_totals(fs), "package": package(fs, d.get("shared_costs"))}
    hp = out / "_head.json"; hp.write_text(json.dumps(head))
    writes.append({"op": "update" if a.head_exists else "set", "collection": "ve", "doc_id": a.job, "file_path": str(hp)})
    for name in ("coverage", "rules"):
        src = vedir(a.job) / f"{name}.json"
        if src.exists():
            writes.append({"op": "set", "collection": f"ve/{a.job}/{name}", "doc_id": "_summary" if name == "coverage" else "_outcomes", "file_path": str(src)})
    print(json.dumps(writes, indent=1))
    print(f"{len(writes)} writes. Send in ArtifactData batches of at most 50 (pin if_version on existing documents).")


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
                             "specialist": x.get("specialist", ""), "duplicate_of": None, "incomplete": False, "origin": "register"})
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
    if a.action == "import":
        out = boq_import(a.job, a.path, a.sheet, _cols(a.cols), a.header_row, a.total)
        print(json.dumps(out["reconciliation"], indent=1, default=str))
    else:
        b = json.loads((vedir(a.job) / "boq.json").read_text())
        print(json.dumps(b["reconciliation"], indent=1, default=str))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("rules"); s.add_argument("action", choices=["import", "show", "add"]); s.add_argument("path", nargs="?"); s.set_defaults(f=cmd_rules)
    s = sub.add_parser("boq"); s.add_argument("action", choices=["import", "summary"]); s.add_argument("job"); s.add_argument("path", nargs="?")
    s.add_argument("--sheet"); s.add_argument("--cols"); s.add_argument("--header-row", type=int); s.add_argument("--total", type=float); s.set_defaults(f=cmd_boq)
    s = sub.add_parser("check"); s.add_argument("job"); s.set_defaults(f=cmd_check)
    s = sub.add_parser("coverage"); s.add_argument("job"); s.set_defaults(f=cmd_coverage)
    s = sub.add_parser("publish"); s.add_argument("job"); s.add_argument("--hub-dir", default=".tmp/ve-hub")
    s.add_argument("--head-exists", action="store_true"); s.set_defaults(f=cmd_publish)
    a = ap.parse_args(); a.f(a)


if __name__ == "__main__":
    main()
