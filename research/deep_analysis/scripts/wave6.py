#!/usr/bin/env python3
"""Parse and batch the firmware av_command_table lead for Wave 6."""
from __future__ import annotations

import hashlib
import json
import struct
from collections import Counter, defaultdict
from pathlib import Path

from capstone import Cs, CS_ARCH_ARM, CS_MODE_THUMB, CS_MODE_LITTLE_ENDIAN

BASE = 0x635C6000
SIZE = 18_449_784
SHA256 = "e1b0f84e8323005a34b43de6dd0083fca712d2c654f0d9716512e0a54631bbe7"
TABLE = 0x64739CA0
COUNT = 322
STRIDE = 16
ROOT = Path(__file__).resolve().parents[1]
IMAGE = Path(r"D:\a7iii\fw_unpacked\firmware.tar_unpacked\0700_part_image\dev\nflasha3_unpacked\av-cam.bin")
GT = {
    0x4000: (0x63BE4C70, 0x63BE6121, 0), 0x4001: (0x63DC5FE0, 0x63DC6117, 0),
    0x4002: (0x63BE403C, 0x63BE61C1, 1), 0x4003: (0x63BE3F70, 0x63BE61F5, 1),
    0x4004: (0x63BE3E54, 0x63DC6109, 1), 0x4005: (0x63DC6066, 0x63DC6117, 0),
    0x4006: (0x63BE2C80, 0x63BE7481, 0), 0x4007: (0x63BE2D28, 0x63BE72B5, 0),
}


def read_image():
    data = IMAGE.read_bytes()
    digest = hashlib.sha256(data).hexdigest()
    if len(data) != SIZE or digest != SHA256:
        raise SystemExit(f"firmware pin mismatch: {len(data)} {digest}")
    return data


def load(path):
    return json.loads(path.read_text(encoding="utf-8"))


def main():
    data = read_image()
    off = TABLE - BASE
    rows = []
    for i in range(COUNT):
        entry = TABLE + i * STRIDE
        cid, handler, flag, checker = struct.unpack_from("<4I", data, off + i * STRIDE)
        if not (0x4000 <= cid <= 0x4161) or handler & 1 != 1 or checker & 1 != 1 or flag not in (0, 1):
            raise SystemExit(f"invalid record {i} at {entry:#x}: {cid:#x} {handler:#x} {flag} {checker:#x}")
        rows.append({"command_id": f"0x{cid:04x}", "entry_va": f"0x{entry:08x}",
                     "handler_va": f"0x{handler:08x}", "checker_va": f"0x{checker:08x}", "flag": flag})
    by_id = {int(r["command_id"], 0): r for r in rows}
    if len(rows) != COUNT or len(by_id) != COUNT or min(by_id) != 0x4000 or max(by_id) != 0x4161:
        raise SystemExit("record count/ID bounds do not match expected values")
    for cid, (h, c, f) in GT.items():
        r = by_id.get(cid)
        # The independent index reports handler starts with the Thumb bit stripped;
        # the image stores the callable pointer with bit 0 set. Checker values are
        # retained exactly as encoded by that index and the table bytes.
        if not r or (int(r["handler_va"], 0) & ~1, int(r["checker_va"], 0), r["flag"]) != (h, c, f):
            raise SystemExit(f"ground-truth mismatch for {cid:#x}: {r}")
    (ROOT / "av_command_table.json").write_text(json.dumps(rows, indent=2) + "\n", encoding="utf-8")

    funcs = load(ROOT / "functions.json")
    by_va = {int(f["va"], 0): f for f in funcs}
    ids_by_target = defaultdict(lambda: defaultdict(list))
    for r in rows:
        cid = r["command_id"]
        ids_by_target[int(r["handler_va"], 0) & ~1]["handler"].append(cid)
        ids_by_target[int(r["checker_va"], 0) & ~1]["checker"].append(cid)
    md = Cs(CS_ARCH_ARM, CS_MODE_THUMB | CS_MODE_LITTLE_ENDIAN)
    added = 0
    # Each absent target must decode at its address and begin with the observed
    # literal-load wrapper or a complete two-byte return/success stub.
    targets = sorted(ids_by_target)
    missing = [va for va in targets if va not in by_va]
    next_start = sorted(set(by_va) | set(targets))
    for va in missing:
        fo = va - BASE
        ins = list(md.disasm(data[fo:fo + 4], va, count=2))
        if not ins:
            continue
        first = ins[0]
        if first.mnemonic == "ldr" and "[pc," in first.op_str:
            cap = min(512, max(2, (BASE + len(data)) - va))
            extent = []
            for x in md.disasm(data[fo:fo + cap], va):
                extent.append(x)
                if x.mnemonic == "bx" and x.op_str == "lr":
                    break
                if x.mnemonic == "pop" and "pc" in x.op_str:
                    break
            if not extent or extent[0].address != va:
                continue
            size = extent[-1].address + extent[-1].size - va
            callees = [f"0x{int(x.op_str.split('#')[-1], 0):08x}" for x in extent
                       if x.mnemonic in ("bl", "blx") and "#" in x.op_str]
        elif first.mnemonic == "movs" and len(ins) > 1 and ins[1].mnemonic == "bx" and ins[1].op_str == "lr":
            size, callees = 4, []
        elif first.mnemonic == "bx" and first.op_str == "lr":
            size, callees = 2, []
        else:
            continue
        f = {"va": f"0x{va:08x}", "size": size, "callers": [], "callees": callees,
             "in_table": False, "table_va": None, "string_xrefs": [], "tag_hint": "unknown"}
        funcs.append(f)
        by_va[va] = f
        added += 1
    if added:
        funcs.sort(key=lambda f: int(f["va"], 0))
        (ROOT / "functions.json").write_text(json.dumps(funcs, separators=(",", ":")) + "\n", encoding="utf-8")
    # Recompute the starts accepted for batching after prologue anchoring.
    missing = [va for va in targets if va not in by_va]
    confidence_excluded = [va for va in targets if va in by_va and by_va[va].get("confidence") is not None]
    chosen = [va for va in targets if va in by_va and by_va[va].get("confidence") is None]
    outdir = ROOT / "datasets" / "batches"
    outdir.mkdir(exist_ok=True)
    shards = [chosen[i:i + 300] for i in range(0, len(chosen), 300)] or [[]]
    for si, shard in enumerate(shards, 1):
        name = "avcmd" if si == 1 else f"avcmd{si}"
        records = []
        for va in shard:
            f = by_va[va]
            roles = ids_by_target[va]
            hints = []
            for role in ("handler", "checker"):
                if roles.get(role):
                    hints.append("id=" + ",".join(roles[role]) + f"; role={role}")
            hint = "av_command " + " | ".join(hints)
            fo = va - BASE
            insns = list(md.disasm(data[fo:fo + min(int(f.get("size", 0)), 8192)], va, count=40))
            lines = [f"{x.address:#010x}: {x.mnemonic:<8} {x.op_str}".rstrip() for x in insns]
            strings = []
            # Existing map xrefs are retained as addresses; string bytes are only included when printable.
            for ref in f.get("string_xrefs", []):
                so = int(ref, 0) - BASE
                if 0 <= so < len(data):
                    end = data.find(b"\0", so, min(len(data), so + 512))
                    raw = data[so:end if end >= 0 else so]
                    if len(raw) >= 4 and all(32 <= b <= 126 for b in raw):
                        value = raw.decode("ascii")[:240]
                        if value not in strings:
                            strings.append(value)
                if len(strings) >= 6:
                    break
            calls_named = []
            for callee in f.get("callees", []):
                label = by_va.get(int(callee, 0), {}).get("name") or by_va.get(int(callee, 0), {}).get("name_candidate")
                if label and label not in calls_named:
                    calls_named.append(label)
                if len(calls_named) >= 12:
                    break
            records.append({"va": f["va"], "subsystem_hint": hint, "disasm": lines, "strings": strings,
                            "calls_named": calls_named, "callers": len(f.get("callers", [])),
                            "callees": len(f.get("callees", []))})
        (outdir / f"{name}.jsonl").write_text("".join(json.dumps(x, ensure_ascii=True) + "\n" for x in records), encoding="utf-8")
        (outdir / f"{name}.ready").write_text("", encoding="utf-8")
    flags = Counter(r["flag"] for r in rows)

    # Literal pointer occurrences and code references in known function extents.
    raw = struct.pack("<I", TABLE)
    ptr_offsets = [i for i in range(0, len(data) - 3, 4) if data[i:i + 4] == raw]
    refs = []
    mov_pair_refs = []
    for f in funcs:
        va, size = int(f["va"], 0), int(f["size"])
        fo = va - BASE
        md.detail = True
        insns = list(md.disasm(data[fo:fo + min(size, 8192)], va, count=0))
        for ix, ins in enumerate(insns):
            if "#64739ca0" in ins.op_str.lower() or "#0x64739ca0" in ins.op_str.lower():
                refs.append((va, ins.address, ins.mnemonic, ins.op_str))
            if ins.mnemonic == "movw" and len(ins.operands) >= 2:
                reg, low = ins.operands[0].reg, ins.operands[1].imm
                for later in insns[ix + 1:ix + 12]:
                    if later.mnemonic == "movt" and len(later.operands) >= 2 and later.operands[0].reg == reg:
                        if ((later.operands[1].imm << 16) | low) == TABLE:
                            mov_pair_refs.append((va, ins.address, later.address))
                        break

    print(json.dumps({"records": len(rows), "id_min": hex(min(by_id)), "id_max": hex(max(by_id)),
                      "array_start": hex(TABLE), "array_end_exclusive": hex(TABLE + COUNT * STRIDE),
                      "stride": STRIDE, "fields": {"id": 0, "handler": 4, "flag": 8, "checker": 12},
                      "flags": dict(flags), "targets_distinct": len(targets), "anchored": len(targets)-len(missing),
                      "newly_added_this_run": added, "wave6_added_estimate": max(added, len(funcs) - 59400), "missing_starts": [hex(x) for x in missing],
                      "confidence_excluded": len(confidence_excluded),
                      "batches": [len(x) for x in shards], "pointer_literal_offsets": [hex(BASE+x) for x in ptr_offsets],
                      "direct_refs": refs, "movw_movt_refs": mov_pair_refs}, indent=2))


if __name__ == "__main__":
    main()
