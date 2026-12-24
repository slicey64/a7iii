#!/usr/bin/env python3
"""Fold labels/*.jsonl back into functions.json (Codex runs this in phase 3).

Usage: python3 merge_labels.py [functions.json] [labels_dir]   (defaults: workspace functions.json, datasets/labels/)
Confidence gate: >=0.6 becomes 'name'; below becomes 'name_candidate' for review (never hardens a
cheap guess into a fact). Prints a coverage summary for the docs/10 scorecard."""
import sys, json, glob, os
from pathlib import Path
from collections import Counter

GATE = float(os.environ.get("MERGE_GATE", "0.6"))  # 0.5 suits this binary (RTTI-inferred names cap ~0.6)
ROOT = Path(__file__).resolve().parent.parent
funcs_path = sys.argv[1] if len(sys.argv) > 1 else ROOT / "functions.json"
labels_dir = sys.argv[2] if len(sys.argv) > 2 else ROOT / "datasets" / "labels"

data = json.load(open(funcs_path))
by_va = {str(f["va"]): f for f in data} if isinstance(data, list) else \
        {str(k): (v | {"va": k}) for k, v in data.items()}

labels = {}
for fp in sorted(glob.glob(os.path.join(labels_dir, "*.jsonl"))):
    for line in open(fp):
        line = line.strip()
        if not line:
            continue
        o = json.loads(line); labels[str(o["va"])] = o

named = cand = missing = 0
cats = Counter()
for va, o in labels.items():
    f = by_va.get(va)
    if not f:
        missing += 1; continue
    conf = float(o.get("confidence", 0))
    f["summary"] = o.get("summary", "")
    f["category"] = o.get("category", "unknown")
    f["confidence"] = conf
    f["label_tags"] = o.get("tags", [])
    nm = o.get("name", "")
    f.pop("name", None); f.pop("name_candidate", None)  # re-merge clean: never leave both fields
    if nm and conf >= GATE:
        f["name"] = nm; named += 1
    elif nm:
        f["name_candidate"] = nm; cand += 1
    cats[f["category"]] += 1

out = list(by_va.values())
json.dump(out, open(funcs_path, "w"), indent=0)
total = len(by_va)
print(f"functions: {total}")
print(f"labeled:   {len(labels)}  (named>={GATE}: {named}, candidate: {cand}, va-miss: {missing})")
print(f"coverage:  {100*named/total:.2f}% named, {100*(named+cand)/total:.2f}% with any label")
print("by category:", dict(cats.most_common()))
