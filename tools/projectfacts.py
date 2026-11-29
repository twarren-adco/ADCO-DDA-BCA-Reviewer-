#!/usr/bin/env python3
"""
projectfacts.py - write projects/<job>/project.md from the facts saved on the
Compliance Pre-check page (https://claude.ai/artifact/DWR4LwhRxrChP1FRoxbWE9).

  1. ArtifactData get, url as above, collection "projects", doc_id <job>,
     out_dir .tmp/hub  ->  .tmp/hub/projects/<job>.json
  2. python3 tools/projectfacts.py .tmp/hub/projects/<job>.json

Prints the facts still missing (building class, NCC edition, EFSG, scope):
ask the user to fill those in on the page before reviewing.
"""
import json, pathlib, sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
REQUIRED = {"classes": "Building class(es)", "ncc": "NCC edition", "efsg": "EFSG applies?", "scope": "Scope of this review"}


def main():
    src = json.loads(pathlib.Path(sys.argv[1]).read_text())
    f = src.get("data", src)
    job = f.get("jobCode") or pathlib.Path(sys.argv[1]).stem
    j = lambda v: ", ".join(v) if isinstance(v, list) else (v or "")
    rows = [
        ("Job code", job),
        ("Project", f.get("projectName")),
        ("Project description", f.get("description")),
        ("Location", ", ".join(x for x in (f.get("location"), f.get("state")) if x)),
        ("Building class(es)", j(f.get("classes"))),
        ("Rise in storeys / effective height", " / ".join(x for x in (f.get("storeys"), (f.get("effHeight") or "") and f"{f['effHeight']} m") if x)),
        ("Type of construction", f.get("construction")),
        ("Nature of works", f.get("works")),
        ("NCC edition to apply", f.get("ncc")),
        ("Approval pathway and date", " ".join(x for x in (f.get("pathway"), f.get("approvalDate")) if x)),
        ("State variations", f.get("state")),
        ("EFSG applies?", f.get("efsg")),
        ("Other briefs or standards", f.get("briefs")),
        ("Known Performance Solutions", f.get("perfSolutions")),
        ("Drawing pack", " ".join(x for x in (f.get("packIssue"), f.get("packDate")) if x)),
        ("SharePoint folder", f.get("sharepoint")),
        ("Consultant reports provided", j(f.get("reports"))),
        ("Priority areas", j(f.get("areas"))),
        ("Scope of this review", f.get("scope")),
    ]
    md = [f"# Project: {job}", "", "> Written by tools/projectfacts.py from the Compliance Pre-check page "
          f"(saved {f.get('updatedAt', '')}). Edit the page, not this file.", "",
          "| Item | Detail |", "|---|---|"]
    md += [f"| {k} | {str(v or '').replace('|', '/').replace(chr(10), ' ')} |" for k, v in rows]
    md += ["", "## Notes for the reviewer", "", f.get("notes") or "-", ""]
    out = ROOT / "projects" / job / "project.md"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text("\n".join(md))
    print(f"wrote {out}")
    miss = [lab for k, lab in REQUIRED.items() if not f.get(k)]
    if miss:
        print("MISSING before review: " + "; ".join(miss))


if __name__ == "__main__":
    main()
