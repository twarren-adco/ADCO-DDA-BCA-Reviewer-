#!/usr/bin/env python3
"""
register.py - build the ADCO compliance pre-check register (.xlsx) from findings.json.

  python3 tools/register.py projects/<job>/output/findings.json \
          projects/<job>/output/<job>-compliance-register.xlsx [--job <job>]

With --job, the workbook also gets the Performance Solutions list from
project.md and a Drawings & scale appendix from calibration.jsonl.

findings.json:
{
  "project": {"name": "...", "job": "...", "pack": "...", "revision": "...", "ncc_edition": "...",
              "building_class": "...", "other_standards": "...", "reviewer_notes": "...",
              "buildings": ["Building A", "RAC"], "example": false},
  "findings": [
    {"id": "SAN-001", "building": "RAC", "level": "Level 1", "category": "Sanitary facilities",
     "item": "Ensuite, bedroom type T01", "sheet": "PLA-AR-RAC-4001 Rev C6", "location": "Plan 1",
     "source": "AS 1428.1-2021", "clause": "15.2.3", "requirement": "<verbatim quote>",
     "drawing_shows": "...", "basis": "Printed dimension | Calibrated geometry 1:20 | Visual",
     "status": "Non-compliant", "action": "...", "rfi_to": "Architect",
     "evidence": {"file": "drawings/x.pdf", "page": 4, "region": [x0, y0, x1, y1], "mark": [x, y]}}
  ]
}
An "action" that starts with "RFI:" goes to the RFI sheet, addressed to rfi_to.
"evidence" (PDF points, top-left origin) puts a cropped image of the drawing in the
register, with a ring at "mark".
"""
import argparse, datetime, io, json, pathlib, re, sys

from openpyxl import Workbook
from openpyxl.chart import BarChart, Reference
from openpyxl.chart.label import DataLabelList
from openpyxl.drawing.image import Image as XLImage
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.worksheet.datavalidation import DataValidation

ROOT = pathlib.Path(__file__).resolve().parent.parent
# Owner's direction 30/11/26: the register lists issues only. Items found compliant
# are not recorded (a "Compliant" row in findings.json is left out of the workbook).
STATUSES = ["Non-compliant", "Not shown on drawings",
            "Unable to verify", "Performance Solution required"]
# status colours: fill, text
STATUS_STYLE = {"Non-compliant": ("FBDADA", "A1161F"),
                "Not shown on drawings": ("FFEDC7", "8A5300"), "Unable to verify": ("E7EAF0", "434B57"),
                "Performance Solution required": ("DCE6F7", "0047BB")}
BLUE, BLUE80, BLUE10, CHAR, GREY = "0047BB", "346CC9", "E6EDF8", "58595B", "B2B2B2"
FONT = "Arial"
COLS = [("ID", "id", 10), ("Building", "building", 12), ("Level", "level", 10),
        ("Category", "category", 18), ("Item", "item", 28), ("Sheet / Rev", "sheet", 18),
        ("Location", "location", 14), ("Source", "source", 16), ("Clause", "clause", 9),
        ("Requirement (verbatim)", "requirement", 48), ("Drawing shows", "drawing_shows", 44),
        ("Status", "status", 17), ("Action / RFI", "action", 44), ("Evidence", None, 34)]
DISCLAIMER = ("Pre-check only. Prepared with AI assistance from the drawings listed, to identify potential "
              "issues early and sharpen RFIs. It is not a BCA/NCC compliance assessment, access audit or "
              "certification, and it does not replace the registered certifier, BCA consultant, access "
              "consultant or fire engineer. Items marked 'Unable to verify' need information the drawings "
              "do not show.")

thin = Side(style="thin", color="D9DFEA")
BORDER = Border(left=thin, right=thin, top=thin, bottom=thin)
F = lambda **k: Font(name=FONT, **k)
WRAP = Alignment(wrap_text=True, vertical="top")


def fill(c): return PatternFill("solid", fgColor=c)


def header_row(ws, row, labels, widths=None):
    for j, h in enumerate(labels, 1):
        c = ws.cell(row, j, h)
        c.font = F(bold=True, color="FFFFFF", size=10)
        c.fill = fill(BLUE)
        c.alignment = Alignment(wrap_text=True, vertical="center")
        c.border = BORDER
        if widths:
            ws.column_dimensions[c.column_letter].width = widths[j - 1]
    ws.row_dimensions[row].height = 30


def band(ws, title, sub, ncols, logo=True):
    """ADCO blue title band across the top of a sheet."""
    for r in (1, 2, 3):
        for j in range(1, ncols + 1):
            ws.cell(r, j).fill = fill(BLUE)
    ws.row_dimensions[1].height = 10
    ws.row_dimensions[2].height = 34
    ws.row_dimensions[3].height = 22
    t = ws.cell(2, 2, title); t.font = F(bold=True, size=18, color="FFFFFF"); t.alignment = Alignment(vertical="bottom")
    s = ws.cell(3, 2, sub); s.font = F(size=10, color="E6EDF8"); s.alignment = Alignment(vertical="top")
    if logo:
        p = ROOT / "tools" / "assets" / "adco_logo_white.png"
        if p.exists():
            im = XLImage(str(p)); im.height = 58; im.width = int(58 * 288 / 364)
            ws.add_image(im, ws.cell(1, ncols).coordinate if ncols > 3 else "A1")


def evidence_image(job, ev):
    """Crop the drawing around the evidence region and ring the marked point."""
    import pymupdf
    from PIL import Image, ImageDraw
    pdf = ROOT / "projects" / job / ev["file"]
    if not pdf.exists():
        return None
    page = pymupdf.open(pdf)[ev["page"] - 1]
    x0, y0, x1, y1 = ev["region"]
    zoom = 520 / max(1, (x1 - x0))
    pix = page.get_pixmap(matrix=pymupdf.Matrix(zoom, zoom), clip=pymupdf.Rect(x0, y0, x1, y1), alpha=False)
    im = Image.open(io.BytesIO(pix.tobytes("png"))).convert("RGB")
    d = ImageDraw.Draw(im)
    if ev.get("mark"):
        mx, my = (ev["mark"][0] - x0) * zoom, (ev["mark"][1] - y0) * zoom
        r = max(14, im.width * 0.05)
        d.ellipse([mx - r, my - r, mx + r, my + r], outline=(225, 30, 40), width=4)
    d.rectangle([0, 0, im.width - 1, im.height - 1], outline=(178, 178, 178), width=1)
    b = io.BytesIO(); im.save(b, "PNG"); b.seek(0)
    return b, im.size


def perf_solutions(job):
    md = ROOT / "projects" / job / "project.md"
    if not md.exists():
        return []
    m = re.search(r"\| Known Performance Solutions \| (.*?) \|\n", md.read_text())
    if not m:
        return []
    items = re.split(r"\s(?=\d{1,2}\.\s)", m.group(1))
    out = []
    for it in items:
        mm = re.match(r"(\d{1,2})\.\s+(.*)", it.strip())
        if mm:
            clause, _, desc = mm.group(2).partition(" - ")
            d = desc.strip() or clause.strip()
            out.append((int(mm.group(1)), clause.strip(), d[:1].upper() + d[1:]))
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("src"); ap.add_argument("dst"); ap.add_argument("--job")
    a = ap.parse_args()
    data = json.loads(open(a.src).read())
    proj, findings = data.get("project", {}), data.get("findings", [])
    findings = [f for f in findings if f.get("status") != "Compliant"]
    for f in findings:
        # the measurement basis is kept for the audit trail, stated at the end of "Drawing shows"
        b = (f.get("basis") or "").strip()
        if b and b not in ("-", "Document text") and b.lower() not in (f.get("drawing_shows") or "").lower():
            f["drawing_shows"] = (f.get("drawing_shows") or "").rstrip() + f" ({b[:1].lower() + b[1:]})"
    bad = [f.get("id") for f in findings if f.get("status") not in STATUSES]
    if bad:
        sys.exit(f"Invalid status on: {bad}. Allowed: {STATUSES}")
    job = a.job or proj.get("job")
    example = proj.get("example")
    today = datetime.date.today().strftime("%d/%m/%Y")

    wb = Workbook()

    # ---------------- Cover ----------------
    c = wb.active; c.title = "Cover"; c.sheet_view.showGridLines = False
    widths = [3, 30, 70, 3]
    for j, w in enumerate(widths, 1):
        c.column_dimensions[c.cell(1, j).column_letter].width = w
    for r in range(1, 9):
        for j in range(1, 5):
            c.cell(r, j).fill = fill(BLUE)
    p = ROOT / "tools" / "assets" / "adco_logo_white.png"
    if p.exists():
        im = XLImage(str(p)); im.height = 120; im.width = int(120 * 288 / 364); c.add_image(im, "B2")
    c.row_dimensions[1].height = 14
    c.cell(5, 3, "Compliance Pre-check").font = F(bold=True, size=26, color="FFFFFF")
    c.cell(6, 3, "BCA (NCC Volume One) and DDA Premises Standards drawing review").font = F(size=12, color="E6EDF8")
    c.cell(7, 3, proj.get("name", "")).font = F(bold=True, size=14, color="FFFFFF")
    for r, h in ((2, 22), (3, 22), (4, 22), (5, 36), (6, 20), (7, 24), (8, 14)):
        c.row_dimensions[r].height = h
    row = 10
    if example:
        cell = c.cell(row, 2, "LAYOUT EXAMPLE. Findings marked EXAMPLE are illustrative only and have not been "
                              "assessed against the NCC or AS 1428.1. The project facts and GEN items are real.")
        c.merge_cells(start_row=row, start_column=2, end_row=row, end_column=3)
        cell.font = F(bold=True, color="A1161F"); cell.fill = fill("FBDADA"); cell.alignment = WRAP
        c.row_dimensions[row].height = 32; row += 2
    facts = [("Project", proj.get("name", "")), ("Job code", job or ""), ("Drawing pack", proj.get("pack", "")),
             ("Revision / date", proj.get("revision", "")), ("NCC edition applied", proj.get("ncc_edition", "")),
             ("Building class(es)", proj.get("building_class", "")), ("Other documents", proj.get("other_standards", "")),
             ("Register issued", today), ("Notes", proj.get("reviewer_notes", ""))]
    for k, v in facts:
        kc = c.cell(row, 2, k); kc.font = F(bold=True, color=CHAR, size=10); kc.alignment = WRAP
        vc = c.cell(row, 3, v); vc.font = F(size=11); vc.alignment = WRAP
        for j in (2, 3):
            c.cell(row, j).border = Border(bottom=thin)
        c.row_dimensions[row].height = max(20, 15 * (len(str(v)) // 85 + 1))
        row += 1
    row += 1
    c.cell(row, 2, "Status key").font = F(bold=True, color=BLUE, size=11); row += 1
    keys = {"Non-compliant": "Drawing clearly shows the requirement not met",
            "Not shown on drawings": "The element or information should be shown but is absent",
            "Unable to verify": "Can't be judged from drawings (wrong information type, visual only, unreliable scale, source not in library)",
            "Performance Solution required": "Departs from DTS and appears to rely on, or need, a Performance Solution"}
    for s, d in keys.items():
        bg, fg = STATUS_STYLE[s]
        sc = c.cell(row, 2, s); sc.fill = fill(bg); sc.font = F(bold=True, color=fg, size=10); sc.alignment = Alignment(vertical="center", indent=1)
        dc = c.cell(row, 3, d); dc.font = F(size=10, color=CHAR); dc.alignment = Alignment(wrap_text=True, vertical="center")
        c.row_dimensions[row].height = 30 if len(d) > 75 else 20; row += 1
    row += 1
    c.cell(row, 2, "Disclaimer").font = F(bold=True, color=BLUE, size=11); row += 1
    dc = c.cell(row, 2, DISCLAIMER); c.merge_cells(start_row=row, start_column=2, end_row=row, end_column=3)
    dc.font = F(size=9, color=CHAR, italic=True); dc.alignment = WRAP; c.row_dimensions[row].height = 52

    # ---------------- Register ----------------
    ws = wb.create_sheet("Register"); ws.sheet_view.showGridLines = False
    band(ws, "Compliance register", f"{proj.get('name', '')}  ·  {proj.get('pack', '')}  ·  issued {today}", len(COLS))
    HR = 5
    header_row(ws, HR, [h for h, _, _ in COLS], [w for _, _, w in COLS])
    sc_idx = [h for h, _, _ in COLS].index("Status") + 1
    ev_idx = len(COLS)
    order = {s: i for i, s in enumerate(["Non-compliant", "Performance Solution required", "Not shown on drawings", "Unable to verify"])}
    rows = sorted(findings, key=lambda f: (order[f["status"]], f.get("building", ""), f["id"]))
    for i, f in enumerate(rows, HR + 1):
        h = 60
        for j, (_, key, _) in enumerate(COLS, 1):
            if key is None:
                continue
            cell = ws.cell(i, j, f.get(key, ""))
            cell.alignment = WRAP; cell.border = BORDER; cell.font = F(size=9.5)
            h = max(h, 13 * (len(str(f.get(key, ""))) // max(1, int(COLS[j - 1][2] * 1.1)) + 1))
        ws.cell(i, 1).font = F(size=9.5, bold=True, color=BLUE)
        if str(f["id"]).startswith("EXAMPLE"):
            ws.cell(i, 1).font = F(size=9, bold=True, color="A1161F")
        bg, fg = STATUS_STYLE[f["status"]]
        st = ws.cell(i, sc_idx); st.fill = fill(bg); st.font = F(size=9.5, bold=True, color=fg)
        st.alignment = Alignment(wrap_text=True, vertical="top")
        req = ws.cell(i, [k for _, k, _ in COLS].index("requirement") + 1)
        req.font = F(size=9.5, italic=True, color=CHAR)
        ws.cell(i, ev_idx).border = BORDER
        if f.get("evidence") and job:
            got = evidence_image(job, f["evidence"])
            if got:
                b, (w, hh) = got
                img = XLImage(b); img.width = 236; img.height = int(236 * hh / w)
                ws.add_image(img, ws.cell(i, ev_idx).coordinate)
                h = max(h, img.height * 0.75 + 8)
        ws.row_dimensions[i].height = min(409, h)
    last = HR + max(1, len(rows))
    dv = DataValidation(type="list", formula1='"' + ",".join(STATUSES) + '"', allow_blank=True)
    ws.add_data_validation(dv)
    col = ws.cell(HR, sc_idx).column_letter
    dv.add(f"{col}{HR + 1}:{col}{last + 200}")
    ws.freeze_panes = ws.cell(HR + 1, 3)
    ws.auto_filter.ref = f"A{HR}:{ws.cell(HR, len(COLS) - 1).column_letter}{last}"
    ws.page_setup.orientation = "landscape"; ws.page_setup.paperSize = ws.PAPERSIZE_A3
    ws.page_setup.fitToWidth = 1; ws.page_setup.fitToHeight = 0; ws.sheet_properties.pageSetUpPr.fitToPage = True
    ws.print_title_rows = f"{HR}:{HR}"

    # ---------------- Summary ----------------
    sm = wb.create_sheet("Summary", 1); sm.sheet_view.showGridLines = False
    buildings = proj.get("buildings") or sorted({f.get("building", "") for f in findings if f.get("building")})
    ncol = max(8, len(buildings) + 3)
    band(sm, "Summary", f"{len(findings)} issue{'s' if len(findings) != 1 else ''} identified  ·  {proj.get('name', '')}", ncol)
    sm.column_dimensions["A"].width = 3; sm.column_dimensions["B"].width = 32
    r0 = 5
    header_row(sm, r0, ["", "Status"] + buildings + ["Total"])
    sm.cell(r0, 1).fill = fill("FFFFFF"); sm.cell(r0, 1).border = Border()
    for j in range(3, 3 + len(buildings) + 1):
        sm.column_dimensions[sm.cell(r0, j).column_letter].width = 13
    rl = "Register"
    bcol = ws.cell(HR, 2).column_letter
    for i, s in enumerate(STATUSES, r0 + 1):
        bg, fg = STATUS_STYLE[s]
        c1 = sm.cell(i, 2, s); c1.fill = fill(bg); c1.font = F(bold=True, color=fg, size=10); c1.border = BORDER
        for k, b in enumerate(buildings):
            cc = sm.cell(i, 3 + k, f'=COUNTIFS({rl}!${col}:${col},$B{i},{rl}!${bcol}:${bcol},"{b}")')
            cc.font = F(size=11); cc.alignment = Alignment(horizontal="center"); cc.border = BORDER
        tc = sm.cell(i, 3 + len(buildings), f"=COUNTIF({rl}!${col}:${col},$B{i})")
        tc.font = F(bold=True, size=11); tc.alignment = Alignment(horizontal="center"); tc.border = BORDER
        sm.row_dimensions[i].height = 22
    tr = r0 + len(STATUSES) + 1
    sm.cell(tr, 2, "Total").font = F(bold=True)
    for k in range(len(buildings) + 1):
        L = sm.cell(r0, 3 + k).column_letter
        cc = sm.cell(tr, 3 + k, f"=SUM({L}{r0 + 1}:{L}{tr - 1})"); cc.font = F(bold=True); cc.alignment = Alignment(horizontal="center")
        cc.border = Border(top=Side(style="medium", color=BLUE))
    # chart: totals by status (static values so every viewer renders it)
    cr = tr + 2
    sm.cell(cr, 2, "Items by status").font = F(bold=True, color=BLUE, size=11)
    for i, s in enumerate(STATUSES):
        sm.cell(cr + 1 + i, 10, s); sm.cell(cr + 1 + i, 11, sum(1 for f in findings if f["status"] == s))
        sm.cell(cr + 1 + i, 10).font = F(size=8, color="FFFFFF"); sm.cell(cr + 1 + i, 11).font = F(size=8, color="FFFFFF")
    ch = BarChart(); ch.type = "bar"; ch.style = 10; ch.height = 6.5; ch.width = 16
    ch.add_data(Reference(sm, min_col=11, min_row=cr + 1, max_row=cr + len(STATUSES)), titles_from_data=False)
    ch.set_categories(Reference(sm, min_col=10, min_row=cr + 1, max_row=cr + len(STATUSES)))
    ch.legend = None; ch.y_axis.majorGridlines = None; ch.x_axis.scaling.orientation = "maxMin"
    s0 = ch.series[0]; s0.graphicalProperties.solidFill = BLUE; s0.graphicalProperties.line.solidFill = BLUE
    from openpyxl.chart.marker import DataPoint
    for k, st in enumerate(STATUSES):
        pt = DataPoint(idx=k); pt.graphicalProperties.solidFill = STATUS_STYLE[st][1]; pt.graphicalProperties.line.solidFill = STATUS_STYLE[st][1]
        s0.dPt.append(pt)
    s0.dLbls = DataLabelList(); s0.dLbls.showVal = True
    s0.dLbls.showSerName = False; s0.dLbls.showCatName = False; s0.dLbls.showLegendKey = False
    ch.x_axis.delete = False; ch.y_axis.delete = True; ch.gapWidth = 60
    sm.add_chart(ch, sm.cell(cr + 1, 2).coordinate)
    # top issues
    tr2 = cr + 15
    sm.cell(tr2, 2, "Top issues").font = F(bold=True, color=BLUE, size=11)
    top = [f for f in rows if f["status"] in ("Non-compliant", "Performance Solution required", "Not shown on drawings")][:10]
    # columns: B id | C building | D-E item | F status | G-(last) action
    lastc = 3 + len(buildings)
    spans = [(2, 2, "ID"), (3, 3, "Building"), (4, 5, "Item"), (6, 6, "Status"), (7, max(7, lastc), "Action")]
    def put(r, vals, head=False):
        for (c0, c1, _), v in zip(spans, vals):
            for cc_ in range(c0, c1 + 1):
                sm.cell(r, cc_).border = BORDER
                if head: sm.cell(r, cc_).fill = fill(BLUE)
            cc = sm.cell(r, c0, v); cc.alignment = WRAP
            cc.font = F(bold=True, color="FFFFFF", size=10) if head else F(size=9.5)
            if c1 > c0: sm.merge_cells(start_row=r, start_column=c0, end_row=r, end_column=c1)
    put(tr2 + 1, [h for _, _, h in spans], head=True); sm.row_dimensions[tr2 + 1].height = 24
    for i, f in enumerate(top, tr2 + 2):
        put(i, [f["id"], f.get("building", ""), f["item"], f["status"], f.get("action", "")])
        bg, fg = STATUS_STYLE[f["status"]]
        sm.cell(i, 6).fill = fill(bg); sm.cell(i, 6).font = F(size=9.5, bold=True, color=fg)
        sm.cell(i, 2).font = F(size=9.5, bold=True, color=BLUE)
        aw = sum(sm.column_dimensions[sm.cell(1, k).column_letter].width or 13 for k in range(7, max(7, lastc) + 1))
        sm.row_dimensions[i].height = max(30, 14 * (len(f.get("action", "")) // max(10, int(aw * 0.95)) + 1),
                                          14 * (len(f["item"]) // 24 + 1), 14 * (len(f["status"]) // 12 + 1))

    # ---------------- RFIs ----------------
    rf = wb.create_sheet("RFIs"); rf.sheet_view.showGridLines = False
    band(rf, "Draft RFIs", "Ready to paste into the RFI register. Check and edit before issue.", 6)
    header_row(rf, 5, ["RFI", "To", "Question", "Reference", "From item", "Status"], [9, 16, 70, 26, 12, 17])
    n = 0
    for f in rows:
        act = f.get("action", "")
        if not act.startswith("RFI:"):
            continue
        n += 1
        vals = [f"RFI-{n:03d}", f.get("rfi_to", "Architect"), act[4:].strip(), f.get("sheet", ""), f["id"], f["status"]]
        for j, v in enumerate(vals, 1):
            cc = rf.cell(5 + n, j, v); cc.font = F(size=10); cc.alignment = WRAP; cc.border = BORDER
        rf.cell(5 + n, 1).font = F(size=10, bold=True, color=BLUE)
        bg, fg = STATUS_STYLE[f["status"]]
        rf.cell(5 + n, 6).fill = fill(bg); rf.cell(5 + n, 6).font = F(size=9.5, bold=True, color=fg)
        rf.row_dimensions[5 + n].height = max(30, 14 * (len(act) // 80 + 1))
    rf.freeze_panes = "A6"

    # ---------------- Performance Solutions ----------------
    ps = perf_solutions(job) if job else []
    if ps:
        pw = wb.create_sheet("Performance Solutions"); pw.sheet_view.showGridLines = False
        band(pw, "Performance Solutions", "As listed in the fire engineering report. Noted, not assessed by this pre-check.", 4)
        header_row(pw, 5, ["PS", "NCC clause(s)", "Description", "Register items"], [6, 26, 90, 16])
        for i, (num, clause, desc) in enumerate(ps, 6):
            refs = ", ".join(f["id"] for f in findings if str(f.get("ps_ref")) == str(num))
            for j, v in enumerate([num, clause, desc, refs], 1):
                cc = pw.cell(i, j, v); cc.font = F(size=10); cc.alignment = WRAP; cc.border = BORDER
            pw.cell(i, 1).font = F(size=10, bold=True, color=BLUE)
            pw.row_dimensions[i].height = max(22, 14 * (len(desc) // 95 + 1))

    # ---------------- Drawings & scale ----------------
    if job:
        base = ROOT / "projects" / job / "output"
        si, cj = base / "sheet-index.json", base / "calibration.jsonl"
        if si.exists() and cj.exists():
            idx = json.loads(si.read_text())
            cal = {json.loads(l)["sheet"]: json.loads(l) for l in cj.read_text().splitlines() if l.strip()}
            dw = wb.create_sheet("Drawings & scale"); dw.sheet_view.showGridLines = False
            band(dw, "Drawings and scale basis", "Every sheet in the pack, and how its scale was confirmed before anything was measured.", 7)
            header_row(dw, 5, ["Sheet", "Drawing", "Title", "Rev", "Printed scale", "Scale basis", "Scale used"], [7, 20, 56, 6, 14, 30, 11])
            BASIS = [("CALIBRATED FROM GRIDS", "Grid spacings"), ("CALIBRATED FROM LEVELS", "Level heads"),
                     ("CALIBRATED FROM MATCHING", "Matched to calibrated sheets"), ("CALIBRATED BY VIEWPORT", "Printed dimensions, per viewport"),
                     ("CALIBRATED", "Printed dimensions"), ("PRINTED SCALE BY VIEWPORT", "Printed viewport scale (per viewport)"),
                     ("PRINTED SCALE", "Printed viewport scale"), ("SCHEDULE", "Schedule, read as text"),
                     ("NOTHING TO MEASURE", "Nothing to measure"), ("SCAN", "Image only, not measured")]
            for i, r in enumerate(sorted(idx, key=lambda x: x["sheet"]), 6):
                v = (cal.get(r["sheet"]) or {}).get("verdict", "")
                basis = next((b for k, b in BASIS if v.startswith(k)), v.split(" - ")[0].capitalize())
                scv = (cal.get(r["sheet"]) or {}).get("calibrated_scale")
                vals = [r["sheet"], r.get("drawing", ""), r.get("title", ""), r.get("rev", ""), r.get("scale", ""), basis, f"1:{int(scv)}" if scv else ""]
                for j, val in enumerate(vals, 1):
                    cc = dw.cell(i, j, val); cc.font = F(size=9); cc.border = BORDER
                if not scv and not v.startswith(("SCHEDULE", "NOTHING")):
                    dw.cell(i, 6).font = F(size=9, color="8A5300")
            dw.freeze_panes = "C6"; dw.auto_filter.ref = f"A5:G{5 + len(idx)}"

    for s in wb.worksheets:
        s.sheet_properties.tabColor = BLUE if s.title in ("Cover", "Summary", "Register") else BLUE80
        s.page_setup.fitToWidth = 1; s.page_setup.fitToHeight = 0; s.sheet_properties.pageSetUpPr.fitToPage = True
        if s.title != "Cover":
            s.page_setup.orientation = "landscape"
        s.print_options.horizontalCentered = True
        s.page_margins.left = s.page_margins.right = 0.4; s.page_margins.top = s.page_margins.bottom = 0.5
        s.oddFooter.left.text = "ADCO Compliance Pre-check · " + (proj.get("name") or "")
        s.oddFooter.right.text = "Page &P of &N"
        s.oddFooter.left.size = s.oddFooter.right.size = 8
    wb.save(a.dst)
    print(f"wrote {a.dst}  ({len(findings)} findings, {n} RFIs)")


if __name__ == "__main__":
    main()
