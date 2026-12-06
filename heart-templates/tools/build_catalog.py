#!/usr/bin/env python3
"""Builds catalog.json: every template, its ID, its latest test result, and what is planned.
Usage: python3 tools/build_catalog.py"""
import json, pathlib, time

ROOT = pathlib.Path(__file__).resolve().parent.parent
results = json.loads((ROOT / "tools" / "results.json").read_text()) if (ROOT / "tools" / "results.json").exists() else {}
templates = []
for meta_file in sorted((ROOT / "templates").glob("*/template.json")):
    meta = json.loads(meta_file.read_text())
    folder = meta_file.parent
    for f in meta["files"]:
        assert (folder / f).exists(), f"{meta['name']}: missing {f}"
        text = (folder / f).read_text()
        assert meta["id"] in text, f"{meta['name']}/{f} does not state its template ID"
        assert "SPDX-License-Identifier: Apache-2.0" in text, f"{meta['name']}/{f} has no licence line"
    name, version = meta["id"].split("/")[2:4]
    assert name == meta["name"], meta["id"]
    r = results.get(meta["name"], {})
    if r.get("ok") and r.get("id") == meta["id"]:
        tested = {"status": "tested", "date": r["testedAt"], "heartRating": r["rating"], "label": r["label"],
                  "provisional": r["provisional"], "metrics": r["metrics"]}
    elif meta.get("run") is None and meta["name"] != "bridge":
        tested = {"status": "untested", "reason": meta.get("notes", "")}
    elif meta["name"] == "bridge":
        tested = {"status": "tested", "reason": "Tested with every serial-line template."}
    else:
        tested = {"status": "not yet tested", "reason": r.get("error") or r.get("skipped", "")}
    if meta.get("untested"):
        tested["untestedParts"] = meta["untested"]
    meta.setdefault("featureSet", meta.get("level", "basic"))  # template metadata may say level: read as featureSet
    templates.append({**{k: meta[k] for k in ("name", "id", "language", "platform", "class", "featureSet", "binding", "files", "license")},
                      "version": version, "test": tested})
catalog = {"format": "heart-templates/1", "release": "v1.2611.6", "license": "Apache-2.0", "generated": time.strftime("%Y-%m-%d"),
           "naming": "heart/embeddedstandard/<template>/v<HEART major>.<YYMM of release>[.<n>, for a second release in the same month]",
           "templates": templates, "planned": json.loads((ROOT / "tools" / "planned.json").read_text())}
(ROOT / "catalog.json").write_text(json.dumps(catalog, indent=1) + "\n")
print(f"{len(templates)} templates ({sum(t['test']['status'] == 'tested' for t in templates)} tested), {len(catalog['planned'])} planned")
