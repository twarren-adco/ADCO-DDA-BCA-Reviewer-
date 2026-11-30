#!/usr/bin/env python3
"""
hubsync.py - publish a job's issues to the Issues tab of the Compliance Pre-check page.

  python3 tools/hubsync.py evidence <job>   # 1. render drawing crops to .tmp/hubsync/<job>/evidence/*.png
      -> upload them: Artifact publish, url = hub, asset: true, file_paths: [...]
         then put each returned asset id into findings.json as "evidence_asset"
  python3 tools/hubsync.py items <job>      # 2. write one JSON per issue + the register header
      -> ArtifactData batch on the hub (prints the writes to send)
  python3 tools/hubsync.py sheets <job>     # sheet list for the Measure / Mark-up drawing pickers
      -> ArtifactData set on jobs/<job>/files/_sheets

Items live at registers/<job>/items/<id>; the header at registers/<job>.
Compliant rows are left out, as in the register. Items in the hub that are no
longer in findings.json are listed so they can be deleted in the same batch.
"""
import argparse, datetime, json, pathlib, re, sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
from register import evidence_image, STATUSES  # noqa: E402

KEEP = ["building", "level", "category", "item", "sheet", "location", "source", "clause", "requirement",
        "drawing_shows", "basis", "status", "action", "rfi_to", "ps_ref", "evidence_asset"]


def load(job):
    p = ROOT / "projects" / job / "output" / "findings.json"
    d = json.loads(p.read_text())
    return p, d, [f for f in d.get("findings", []) if f.get("status") != "Compliant"]


def cmd_evidence(a):
    _, _, fs = load(a.job)
    out = ROOT / ".tmp" / "hubsync" / a.job / "evidence"
    out.mkdir(parents=True, exist_ok=True)
    made = []
    for f in fs:
        if not f.get("evidence") or f.get("evidence_asset"):
            continue
        got = evidence_image(a.job, f["evidence"])
        if not got:
            print(f"  {f['id']}: drawing not restored, skipped")
            continue
        p = out / f"{f['id']}.png"
        p.write_bytes(got[0].getvalue())
        made.append(str(p))
    print(json.dumps(made, indent=1))
    print(f"{len(made)} image(s). Upload with Artifact (asset: true, file_paths), then set evidence_asset in findings.json.")


def cmd_items(a):
    _, d, fs = load(a.job)
    bad = [f["id"] for f in fs if f.get("status") not in STATUSES]
    if bad:
        sys.exit(f"invalid status on {bad}")
    out = ROOT / ".tmp" / "hubsync" / a.job / "items"
    out.mkdir(parents=True, exist_ok=True)
    writes = []
    for f in fs:
        body = {k: f[k] for k in KEEP if f.get(k) not in (None, "")}
        p = out / f"{f['id']}.json"
        p.write_text(json.dumps(body))
        writes.append({"op": "set", "collection": f"registers/{a.job}/items", "doc_id": f["id"], "file_path": str(p)})
    head = {"updatedAt": datetime.datetime.now(datetime.timezone.utc).isoformat(), "count": len(fs),
            "project": {k: v for k, v in d.get("project", {}).items() if k in ("name", "pack", "revision", "ncc_edition", "building_class", "buildings")}}
    hp = out.parent / "register.json"; hp.write_text(json.dumps(head))
    writes.append({"op": "set", "collection": "registers", "doc_id": a.job, "file_path": str(hp)})
    print(json.dumps(writes, indent=1))
    print(f"{len(writes)} write(s): send as one ArtifactData batch (pin if_version on documents that already exist; "
          "delete items no longer in findings.json). Batches hold at most 50 writes.")


def cmd_sheets(a):
    """Sheet list for the hub's drawing pickers: jobs/<job>/files/_sheets."""
    base = ROOT / "projects" / a.job / "output"
    idx = json.loads((base / "sheet-index.json").read_text())
    cal = {}
    cj = base / "calibration.jsonl"
    if cj.exists():
        cal = {json.loads(l)["sheet"]: json.loads(l) for l in cj.read_text().splitlines() if l.strip()}
    def kind(v):
        if v.startswith(("CALIBRATED", "PRINTED SCALE")):
            return "scale"
        if v.startswith(("SCHEDULE", "NOTHING TO MEASURE")):
            return "text"
        if v.startswith("SCAN"):
            return "image"
        return "noscale"
    rows = []
    for r in sorted(idx, key=lambda r: r["sheet"]):
        c = cal.get(r["sheet"], {}); v = c.get("verdict") or ""
        src = re.sub(r" \[p[\d,-]+\](\.pdf)$", r"\1", pathlib.Path(r["file"]).name)   # chunk -> the file as uploaded
        m = re.search(r" \[p([\d,-]+)\]\.pdf$", r["file"])
        pages = []
        for part in (m.group(1).split(",") if m else []):
            x, _, y = part.partition("-"); pages += list(range(int(x), int(y or x) + 1))
        orig = pages[r["page_in_file"] - 1] if pages and r.get("page_in_file", 0) <= len(pages) else r.get("page_in_file")
        sc = int(c["calibrated_scale"]) if c.get("calibrated_scale") else None
        if not sc and (c.get("verdict") or "").startswith("CALIBRATED BY VIEWPORT") and len(c.get("viewports") or []) == 1:
            sc = c["viewports"][0]["scale"]       # one checked viewport: the editor says so
        rows.append([r["sheet"], r.get("drawing") or "", (r.get("title") or "")[:70], kind(v), sc, src, orig,
                     "viewport" if "VIEWPORT" in v else ""])
    out = ROOT / ".tmp" / "hubsync" / a.job; out.mkdir(parents=True, exist_ok=True)
    p = out / "sheets.json"
    p.write_text(json.dumps({"cols": ["sheet", "drawing", "title", "kind", "scale", "file", "page", "scale_note"], "rows": rows,
                             "updated_at": datetime.datetime.now(datetime.timezone.utc).isoformat()}, separators=(",", ":")))
    print(f"{len(rows)} sheets, {p.stat().st_size // 1024} KB -> {p}")
    print(json.dumps({"op": "set", "collection": f"jobs/{a.job}/files", "doc_id": "_sheets", "file_path": str(p)}))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("evidence"); s.add_argument("job"); s.set_defaults(f=cmd_evidence)
    s = sub.add_parser("items"); s.add_argument("job"); s.set_defaults(f=cmd_items)
    s = sub.add_parser("sheets"); s.add_argument("job"); s.set_defaults(f=cmd_sheets)
    a = ap.parse_args(); a.f(a)


if __name__ == "__main__":
    main()
