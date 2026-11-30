#!/usr/bin/env python3
"""
takeoff.py - measure and mark up one element across a job's drawings
(prototype: walls shown with a colour fill keyed in the sheet legend, e.g. blockwork).

  python3 tools/takeoff.py run <job> --legend BLOCKWORK --key BW1 [--sheets 378-387] [--colour #E8730C]
        -> projects/<job>/output/takeoffs/<KEY>/takeoff.json, marked-up PDF, one PNG per sheet
  python3 tools/takeoff.py publish <job> --key BW1
        -> prints the hub writes (upload the PNGs/PDF first; see docs/takeoff.md)

How it measures. The legend row whose label contains --legend (e.g. "BW-BLOCKWORK")
has a colour swatch beside it. Every shape on the sheet filled with exactly that
colour is one piece of that element. For each thin shape, from its area A and
perimeter P: thickness t = (P - sqrt(P^2 - 16A)) / 4 and centreline length = A / t.
Real sizes use the sheet's confirmed scale from calibration.jsonl; a sheet without
one is skipped and reported. Each wall is matched to the nearest type tag (BW-090,
BW-190 ...) and, failing that, named from its measured thickness.
"""
import argparse, collections, json, math, pathlib, re, sys

import pymupdf

ROOT = pathlib.Path(__file__).resolve().parent.parent
PT_MM = 25.4 / 72
CONFIRMED = ("CALIBRATED", "PRINTED SCALE")
STD_T = [90, 110, 140, 150, 190, 290]


def parse_sheets(s):
    out = set()
    for part in s.split(","):
        a, _, b = part.partition("-"); out.update(range(int(a), int(b or a) + 1))
    return out


def legend_colour(page, legend):
    lab = [w for w in page.get_text("words") if legend.upper() in w[4].upper()]
    if not lab:
        return None, None
    w = lab[0]; cy = (w[1] + w[3]) / 2
    drawings = page.get_drawings()
    # strict first (a small solid box right beside the label); then a taller, hatched box further left
    for reach, dy, hmax in ((70, 6, 14), (90, 9, 20)):
        best = None
        for d in drawings:
            f, r = d.get("fill"), d["rect"]
            if not f or r.x1 > w[0] + 2 or r.x0 < w[0] - reach or abs((r.y0 + r.y1) / 2 - cy) > dy:
                continue
            if not (4 <= r.width <= 40 and 2 <= r.height <= hmax) or min(f) > 0.92:
                continue    # a legend swatch is a small coloured box, not a background panel or a white fill
            if best is None or r.x1 > best[1].x1:
                best = (f, r)
        if best:
            return best[0], best[1]
    return None, None


def polygons(d):
    """Closed point loops of a filled drawing."""
    loops, cur = [], []
    for it in d["items"]:
        if it[0] == "l":
            a, b = it[1], it[2]
            if cur and (abs(cur[-1][0] - a.x) > 0.01 or abs(cur[-1][1] - a.y) > 0.01):
                loops.append(cur); cur = []
            if not cur:
                cur.append((a.x, a.y))
            cur.append((b.x, b.y))
        elif it[0] == "re":
            r = it[1]; loops.append([(r.x0, r.y0), (r.x1, r.y0), (r.x1, r.y1), (r.x0, r.y1), (r.x0, r.y0)])
        elif it[0] == "qu":
            q = it[1]; loops.append([(q.ul.x, q.ul.y), (q.ur.x, q.ur.y), (q.lr.x, q.lr.y), (q.ll.x, q.ll.y), (q.ul.x, q.ul.y)])
        elif it[0] == "c":
            a, b = it[1], it[4]
            if not cur:
                cur.append((a.x, a.y))
            cur.append((b.x, b.y))
    if cur:
        loops.append(cur)
    return [l for l in loops if len(l) >= 3]


def area_perim(pts):
    A = P = 0.0
    for (x0, y0), (x1, y1) in zip(pts, pts[1:] + pts[:1]):
        A += x0 * y1 - x1 * y0; P += math.hypot(x1 - x0, y1 - y0)
    return abs(A) / 2, P


def seg_dist(px, py, pts):
    """Distance from a point to the nearest edge of a polygon."""
    best = 1e9
    for (x0, y0), (x1, y1) in zip(pts, pts[1:] + pts[:1]):
        dx, dy = x1 - x0, y1 - y0; L2 = dx * dx + dy * dy
        u = 0 if L2 == 0 else max(0, min(1, ((px - x0) * dx + (py - y0) * dy) / L2))
        best = min(best, math.hypot(px - (x0 + u * dx), py - (y0 + u * dy)))
    return best


def detect(pdf, page_no, legend, scale, tmin=40, tmax=400, tag_re=None, region=None):
    page = pymupdf.open(pdf)[page_no - 1]
    col, sw = legend_colour(page, legend)
    if col is None:
        return None, "no legend swatch for '%s'" % legend
    H, W = page.rect.height, page.rect.width
    tags = [(w[4], (w[0] + w[2]) / 2, (w[1] + w[3]) / 2) for w in page.get_text("words") if re.fullmatch(tag_re or r"[A-Z]{2}-\d{2,3}[A-Z]?", w[4])]
    prefix = legend_prefix(page, legend)
    walls, seen, outside = [], set(), 0
    for d in page.get_drawings():
        f = d.get("fill")
        if not f or any(abs(a - b) > 0.01 for a, b in zip(f, col)):
            continue
        r = d["rect"]
        if sw and r.intersects(sw) or r.y0 > H * 0.86 or r.x0 > W * 0.84:
            continue        # the legend swatch, title block and notes column
        if region and not pymupdf.Rect(region) + (-10, -10, 10, 10) & r == r:
            outside += 1
            continue        # outside the checked viewport
        for pts in polygons(d):
            A, P = area_perim(pts[:-1] if pts[0] == pts[-1] else pts)
            if A <= 0 or P * P < 16 * A:
                continue
            t = (P - math.sqrt(P * P - 16 * A)) / 4
            L = A / t if t else 0
            key = (round(r.x0, 1), round(r.y0, 1), round(A, 1))
            if key in seen or L < 2:
                continue
            seen.add(key)
            cx = sum(x for x, _ in pts) / len(pts); cy = sum(y for _, y in pts) / len(pts)
            t_mm, L_mm = t * PT_MM * scale, L * PT_MM * scale
            if not (tmin <= t_mm <= tmax) or L_mm > 60000:
                continue    # not this element: a room fill, a trim strip or a legend block in the same colour
            if tag_re:      # tags sit beside the element with a leader: nearest tag to the shape's edge
                ring = pts[:-1] if pts[0] == pts[-1] else pts
                near = sorted(tags, key=lambda tg: seg_dist(tg[1], tg[2], ring))
                tag = near[0][0] if near and seg_dist(near[0][1], near[0][2], ring) < 80 else None
                typ = tag or "Untagged"
            else:
                near = [tg for tg in tags if tg[0].startswith(prefix)] if prefix else tags
                near = sorted(near, key=lambda tg: math.hypot(tg[1] - cx, tg[2] - cy))
                tag = near[0][0] if near and math.hypot(near[0][1] - cx, near[0][2] - cy) < 60 else None
                nominal = min(STD_T, key=lambda s: abs(s - t_mm))
                typ = tag or (f"{prefix}{nominal:03d}" if prefix else f"{nominal} mm")
            walls.append({"pts": [(round(x, 2), round(y, 2)) for x, y in pts], "length_mm": round(L_mm), "thickness_mm": round(t_mm),
                          "type": typ, "tagged": bool(tag), "c": (round(cx, 1), round(cy, 1))})
    return {"colour": col, "walls": walls, "outside": outside}, None


def legend_prefix(page, legend):
    lab = [w[4] for w in page.get_text("words") if legend.upper() in w[4].upper()]
    m = re.match(r"([A-Z]{2})-", lab[0]) if lab else None
    return m.group(1) + "-" if m else ""


def where(row):
    """Building and level from the drawing number and title."""
    d, t = row.get("drawing") or "", (row.get("title") or "").upper()
    m = re.search(r"-(OA|A|B|C|RAC)-", d)
    bld = {"OA": "Site", "A": "Building A", "B": "Building B", "C": "Building C", "RAC": "RAC"}.get(m.group(1), "") if m else ""
    lv = re.search(r"BASEMENT|GROUND|LEVEL\s*0?\d|ROOF", t)
    lvl = lv.group(0).title().replace("Level 0", "Level ") if lv else ""
    zn = re.search(r"ZONE\s+[A-Z]", t)
    return bld or "Unknown building", " ".join(x for x in (lvl, zn.group(0).title() if zn else "") if x)


def hexcol(h):
    h = h.lstrip("#"); return tuple(int(h[i:i + 2], 16) / 255 for i in (0, 2, 4))


def cmd_run(a):
    base = ROOT / "projects" / a.job
    idx = {r["sheet"]: r for r in json.loads((base / "output" / "sheet-index.json").read_text())}
    cal = {json.loads(l)["sheet"]: json.loads(l) for l in (base / "output" / "calibration.jsonl").read_text().splitlines() if l.strip()}
    if a.sheets and re.fullmatch(r"[\d,\s-]+", a.sheets):
        sheets = sorted(parse_sheets(a.sheets))
    elif a.sheets:   # a title pattern, e.g. "CONCRETE PROFILE PLAN": overall sheets are left out (zone sheets repeat them)
        sheets = sorted(s for s, r in idx.items() if re.search(a.sheets, r.get("title") or "", re.I)
                        and not re.search(r"OVERALL", r.get("title") or "", re.I) and r["kind"] != "raster")
    else:       # default: wall setout plans, zone sheets rather than the overall ones (no double counting)
        sheets = sorted(s for s, r in idx.items() if re.search(r"WALL SETOUT PLAN", r.get("title") or "", re.I)
                        and not re.search(r"OVERALL", r.get("title") or "", re.I) and r["kind"] != "raster")
    out = base / "output" / "takeoffs" / a.key
    (out / "sheets").mkdir(parents=True, exist_ok=True)
    mark = hexcol(a.colour)
    doc_out = pymupdf.open()
    result = {"key": a.key, "name": a.name or f"{a.legend.title()} take-off", "legend": a.legend, "colour": a.colour,
              "sheets": [], "skipped": [], "groups": []}
    groups = collections.defaultdict(lambda: {"length_mm": 0, "count": 0})
    for s in sheets:
        row, c = idx.get(s), cal.get(s, {})
        if not row:
            continue
        sc, region, basis = c.get("calibrated_scale"), None, None
        v = c.get("verdict") or ""
        if a.accept_viewport and v.startswith("CALIBRATED BY VIEWPORT") and len(c.get("viewports") or []) == 1:
            vp = c["viewports"][0]; printed = re.search(r"1\s*:\s*(\d+)", row.get("scale") or "")
            if vp.get("agree") == vp.get("of") and vp.get("of", 0) >= 3 and printed and int(printed.group(1)) == vp["scale"]:
                sc, basis = vp["scale"], f"one checked viewport at 1:{vp['scale']} ({vp['agree']}/{vp['of']} dimensions agree, same as the title block)"
            else:   # measure inside the checked viewport only, as the scale rules allow
                sc, region = vp["scale"], vp["region"]
                basis = f"inside the checked viewport only, 1:{vp['scale']} ({vp['agree']}/{vp['of']} dimensions agree)"
        elif not sc or not v.startswith(CONFIRMED) or "VIEWPORT" in v:
            sc = None
        if not sc:
            result["skipped"].append({"sheet": s, "drawing": row.get("drawing"), "why": "no confirmed whole-sheet scale"}); continue
        det, err = detect(base / row["file"], row["page_in_file"], a.legend, sc, a.min_t, a.max_t, a.tag, region)
        if err:
            result["skipped"].append({"sheet": s, "drawing": row.get("drawing"), "why": err}); continue
        if not det["walls"]:
            result["skipped"].append({"sheet": s, "drawing": row.get("drawing"), "why": "no %s shown" % a.legend.lower()}); continue
        bld, lvl = where(row)
        if bld == "Unknown building" and result["sheets"]:
            bld = result["sheets"][-1]["building"]      # drawing number misread: same building as the sheet before
        tot = sum(w["length_mm"] for w in det["walls"])
        for w in det["walls"]:
            g = groups[(bld, lvl, w["type"])]; g["length_mm"] += w["length_mm"]; g["count"] += 1
        # mark-up: copy the sheet, fill each wall in the key colour, label it, add a key box
        src = pymupdf.open(base / row["file"])
        doc_out.insert_pdf(src, from_page=row["page_in_file"] - 1, to_page=row["page_in_file"] - 1)
        pg = doc_out[-1]
        for w in det["walls"]:
            pts = [pymupdf.Point(x, y) for x, y in w["pts"]]
            sh = pg.new_shape(); sh.draw_polyline(pts); sh.finish(color=mark, fill=mark, width=1.2, fill_opacity=0.85, closePath=True); sh.commit()
            if w["length_mm"] > 1500:
                pg.insert_text(pymupdf.Point(w["c"][0] + 3, w["c"][1] - 3), a.key, fontsize=6, color=mark)
        W, H = pg.rect.width, pg.rect.height
        box = pymupdf.Rect(W * 0.66, H * 0.03, W * 0.82, H * 0.03 + 54)
        sh = pg.new_shape(); sh.draw_rect(box); sh.finish(color=(0, 0.28, 0.73), fill=(1, 1, 1), width=1.5); sh.commit()
        sh = pg.new_shape(); sh.draw_rect(pymupdf.Rect(box.x0 + 8, box.y0 + 10, box.x0 + 30, box.y0 + 22)); sh.finish(color=mark, fill=mark); sh.commit()
        pg.insert_text(pymupdf.Point(box.x0 + 36, box.y0 + 20), f"{a.key}  {result['name']}", fontsize=9, color=(0, 0, 0))
        pg.insert_text(pymupdf.Point(box.x0 + 8, box.y0 + 38), f"This sheet: {tot / 1000:,.1f} m in {len(det['walls'])} {a.unit} (1:{int(sc)})", fontsize=8, color=(0.2, 0.2, 0.2))
        pg.insert_text(pymupdf.Point(box.x0 + 8, box.y0 + 49), "ADCO take-off - check before use", fontsize=6.5, color=(0.35, 0.35, 0.35))
        png = out / "sheets" / f"{s}.png"
        pix = pg.get_pixmap(matrix=pymupdf.Matrix(1600 / W, 1600 / W), alpha=False); pix.save(png)
        types = collections.Counter(w["type"] for w in det["walls"])
        result["sheets"].append({"sheet": s, "drawing": row.get("drawing"), "title": row.get("title"), "building": bld, "level": lvl,
                                 "scale": sc, "walls": len(det["walls"]), "length_m": round(tot / 1000, 1),
                                 "untagged": sum(1 for w in det["walls"] if not w["tagged"]), "types": dict(types), "scale_basis": basis, "outside_viewport": det.get("outside", 0),
                                 "png": str(png.relative_to(ROOT))})
        print(f"sheet {s:>3} {row.get('drawing',''):<18} {bld:<11} {lvl:<18} {len(det['walls']):>3} {a.unit} {tot/1000:8.1f} m  {dict(types)}", flush=True)
    for (bld, lvl, typ), g in sorted(groups.items()):
        result["groups"].append({"group": f"{bld} · {lvl}".strip(" ·"), "type": typ, "length_m": round(g["length_mm"] / 1000, 1), "count": g["count"]})
    result["total_length_m"] = round(sum(g["length_mm"] for g in groups.values()) / 1000, 1)
    result["notes"] = a.notes or (f"{len(result['sheets'])} sheets measured; {len(result['skipped'])} skipped. Walls found by the legend colour for "
                       f"'{a.legend}' and measured along their centreline on calibrated sheets. Wall heights not applied, so no m²: "
                       "confirm heights from the sections.")
    pdfp = out / f"{a.job}-{a.key}-marked-up.pdf"
    if len(doc_out):
        doc_out.save(pdfp, garbage=3, deflate=True)
        result["pdf"] = str(pdfp.relative_to(ROOT))
    (out / "takeoff.json").write_text(json.dumps(result, indent=1))
    print(f"TOTAL {result['total_length_m']:,.1f} m on {len(result['sheets'])} sheets; skipped {len(result['skipped'])}: "
          + ", ".join(f"{x['sheet']} ({x['why']})" for x in result["skipped"]))


def cmd_publish(a):
    base = ROOT / "projects" / a.job / "output" / "takeoffs" / a.key
    t = json.loads((base / "takeoff.json").read_text())
    missing = [s["png"] for s in t["sheets"] if not s.get("image_asset")]
    if missing or (t.get("pdf") and not t.get("pdf_asset")):
        print("Upload these with Artifact (url = hub, asset: true, file_paths), then set image_asset on each sheet and pdf_asset in takeoff.json:")
        print(json.dumps([str(ROOT / m) for m in missing] + ([str(ROOT / t["pdf"])] if t.get("pdf") and not t.get("pdf_asset") else []), indent=1))
        return
    import datetime
    doc = {k: t[k] for k in ("key", "name", "colour", "total_length_m", "groups", "notes") if k in t}
    doc["pdf_asset"] = t.get("pdf_asset")
    doc["sheets"] = [{k: s.get(k) for k in ("sheet", "drawing", "title", "building", "level", "walls", "length_m", "image_asset")} for s in t["sheets"]]
    doc["updatedAt"] = datetime.datetime.now(datetime.timezone.utc).isoformat()
    p = base / "hub.json"; p.write_text(json.dumps(doc))
    print(json.dumps({"op": "set", "collection": f"takeoffs/{a.job}/items", "doc_id": a.key, "file_path": str(p)}))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("run"); s.add_argument("job"); s.add_argument("--legend", required=True); s.add_argument("--key", required=True)
    s.add_argument("--name"); s.add_argument("--sheets", help="sheet numbers (378-387,390) or a title pattern")
    s.add_argument("--colour", default="#E8730C")
    s.add_argument("--min-t", type=float, default=40, help="narrowest piece kept, mm (default 40)")
    s.add_argument("--max-t", type=float, default=400, help="widest piece kept, mm (default 400)")
    s.add_argument("--tag", help="regex for the element's type tags, e.g. 'PU\\d+\\.[A-Z]' (default: BW-090 style)")
    s.add_argument("--unit", default="walls", help="what one piece is called in the key box (default walls)")
    s.add_argument("--accept-viewport", action="store_true", help="use a sheet calibrated by one viewport whose scale matches the title block")
    s.add_argument("--notes"); s.set_defaults(f=cmd_run)
    s = sub.add_parser("publish"); s.add_argument("job"); s.add_argument("--key", required=True); s.set_defaults(f=cmd_publish)
    a = ap.parse_args(); a.f(a)


if __name__ == "__main__":
    main()
