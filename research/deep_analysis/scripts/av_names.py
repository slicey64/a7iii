#!/usr/bin/env python3
"""Build the command-ID -> real name map from PC-relative-resolved debug strings.

Input  av_command_strings.json (from `picmap.py strings-for-commands`) + av_command_table.json.
Output AV_COMMAND_NAMES.md (committed doc) and av_command_names.json (local/ignored).

Handler strings carry the command's own name, e.g. 'SET_MOVIE_FORMAT[size:%d fr:%d ...]'.
Checker strings carry the checker's function name ('CheckSetMovieFormat') and the parameter names
('LiroSeq ParamCheckErr@%s[mov_size_req] cur:%d req:%d').
"""
import json, os, re, sys
from collections import Counter

R = sys.argv[1] if len(sys.argv) > 1 else os.path.join(os.path.dirname(__file__), "..")
rows = json.load(open(os.path.join(R, "av_command_strings.json")))
table = {c["command_id"]: c for c in json.load(open(os.path.join(R, "av_command_table.json")))}

NAME_RE = re.compile(r"^([A-Z][A-Z0-9_]{2,})")
PARAM_RE = re.compile(r"ParamCheckErr@%s\[([A-Za-z0-9_]+)\]")
CHECK_RE = re.compile(r"^(Check[A-Za-z0-9_]+)$")

cmds = {}
for r in rows:
    e = cmds.setdefault(r["command_id"], {"command_id": r["command_id"],
                                          "name": None, "checker_fn": None,
                                          "params": [], "handler_va": None,
                                          "checker_va": None, "raw": {}})
    e[f"{r['role']}_va"] = r["fn_va"]
    e["raw"][r["role"]] = r["strings"]
    for s in r["strings"]:
        if r["role"] == "handler":
            m = NAME_RE.match(s)
            if m and not e["name"]:
                e["name"] = m.group(1)
        else:
            m = CHECK_RE.match(s)
            if m and not e["checker_fn"]:
                e["checker_fn"] = m.group(1)
            p = PARAM_RE.search(s)
            if p and p.group(1) not in e["params"]:
                e["params"].append(p.group(1))

for cid, c in table.items():
    cmds.setdefault(cid, {"command_id": cid, "name": None, "checker_fn": None,
                          "params": [], "handler_va": None, "checker_va": None, "raw": {}})

out = sorted(cmds.values(), key=lambda x: int(x["command_id"], 16))
for c in out:
    c["flag"] = table[c["command_id"]]["flag"]
json.dump(out, open(os.path.join(R, "av_command_names.json"), "w"), indent=1)

named = [c for c in out if c["name"]]
withck = [c for c in out if c["checker_fn"]]
withp = [c for c in out if c["params"]]
prefix = Counter(c["name"].split("_")[0] for c in named)

L = ["# A7III av command names (fw 4.04, table `0x64739ca0`)", "",
     "Recovered by resolving PC-relative debug-string references; see `scripts/picmap.py`.",
     "Names and parameter names are the firmware's own strings, not inferred labels.", "",
     f"- Commands in table: {len(out)}",
     f"- With a recovered name: {len(named)}",
     f"- With a checker function name: {len(withck)}",
     f"- With recovered parameter names: {len(withp)}",
     f"- Name prefixes: " + ", ".join(f"{k} {v}" for k, v in prefix.most_common(8)), "",
     "| ID | flag | name | checker fn | parameters |", "|---|:-:|---|---|---|"]
for c in out:
    L.append(f"| {c['command_id']} | {c['flag']} | {c['name'] or ''} | {c['checker_fn'] or ''} | "
             f"{', '.join(c['params'])} |")
open(os.path.join(R, "AV_COMMAND_NAMES.md"), "w", encoding="utf-8").write("\n".join(L) + "\n")

print(f"commands {len(out)}; named {len(named)}; checker fns {len(withck)}; with params {len(withp)}")
print("prefixes:", dict(prefix.most_common(10)))
print("\nsample:")
for c in named[:12]:
    print(f"  {c['command_id']} {c['name']}  check={c['checker_fn']}  params={c['params'][:4]}")
