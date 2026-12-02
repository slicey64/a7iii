#!/usr/bin/env python3
"""Build byte-derived function, dispatch-table, MMIO, and label-batch maps.

The image is a raw Thumb-2 LE ORIL image. Function extents are anchored at
push{...,lr} prologues and end at the first return or the next prologue. This
is a reproducible linear-sweep inventory, not a claim that every heuristic
anchor is a source-level function boundary.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import shutil
import subprocess
import struct
import sys
from collections import Counter, defaultdict, deque
from pathlib import Path
from bisect import bisect_right

from capstone import Cs, CS_ARCH_ARM, CS_MODE_THUMB, CS_MODE_LITTLE_ENDIAN, CS_OP_IMM, CS_OP_MEM, CS_OP_REG
from capstone.arm_const import ARM_REG_INVALID, ARM_REG_PC

BASE = 0x635C6000
EXPECTED_SIZE = 18_449_784
EXPECTED_SHA256 = "e1b0f84e8323005a34b43de6dd0083fca712d2c654f0d9716512e0a54631bbe7"
ROOT = Path(__file__).resolve().parent
IMAGE_DEFAULT = Path.home() / "a7iii/fw_unpacked/firmware.tar_unpacked/0700_part_image/dev/nflasha3_unpacked/av-cam.bin"
TAG_RE = re.compile(r"^([A-Z][A-Za-z0-9]{2,15})[:_ \]]")
MODULE_RE = re.compile(r"\b(FC/[A-Za-z0-9_]+)(?:/[A-Za-z0-9_.-]+)?")
TAG_TO_SHARD = {
    "AVIO": "video", "YAP": "video", "OLC": "video",
    "LiroSeq": "sequencer", "Sens": "sensor",
    "Reg0": "isp", "Reg1": "isp", "SHD": "isp", "DCV": "isp", "Stage": "isp",
}


def class_shard(owner: str) -> str | None:
    """Map only explicit RTTI class names to the first-pass domain shards."""
    if re.search(r"Camera::Imager::IMX410|ImagerDrvParam_IMX410", owner, re.I):
        return "sensor"
    if re.search(r"CaptureSequence|BLSequencerState|LiroSeq", owner, re.I):
        return "sequencer"
    if re.search(r"sfmc_enc::|(?:^|::)(?:Imola|Avc|Hevc|Movie)(?:_|::|$)", owner, re.I):
        return "video"
    if re.search(r"Camera::DFECore::|CamDcv|YcDataProcessor|YcPin", owner, re.I):
        return "isp"
    return None


def hx(value: int) -> str:
    return f"0x{value:08x}"


def sign_extend(value: int, bits: int) -> int:
    sign = 1 << (bits - 1)
    return (value ^ sign) - sign


def thumb_call_target(raw: bytes, va: int, mnemonic: str) -> int | None:
    """Decode a 32-bit Thumb BL/BLX immediate from its two halfwords."""
    if len(raw) != 4:
        return None
    h1, h2 = struct.unpack("<HH", raw)
    if (h1 & 0xF800) != 0xF000 or (h2 & 0xC000) != 0xC000:
        return None
    s = (h1 >> 10) & 1
    j1 = (h2 >> 13) & 1
    j2 = (h2 >> 11) & 1
    i1 = 1 ^ (j1 ^ s)
    i2 = 1 ^ (j2 ^ s)
    encoded = ((s << 24) | (i1 << 23) | (i2 << 22) |
               ((h1 & 0x03FF) << 12) | ((h2 & 0x07FF) << 1))
    displacement = sign_extend(encoded, 25)
    pc = ((va + 4) & ~3) if mnemonic == "blx" else va + 4
    return (pc + displacement) & 0xFFFFFFFF


def is_return(ins) -> bool:
    if ins.mnemonic == "bx" and ins.operands and ins.operands[0].type == CS_OP_REG:
        return ins.reg_name(ins.operands[0].reg) == "lr"
    if ins.mnemonic.startswith("pop"):
        return any(op.type == CS_OP_REG and ins.reg_name(op.reg) == "pc" for op in ins.operands)
    return False


def is_code_pointer(value: int, end: int) -> bool:
    target = value & ~1
    return bool(value & 1) and BASE <= target < end


def candidate_prologues(data: bytes) -> list[int]:
    out = []
    for off in range(0, len(data) - 1, 2):
        h1 = data[off] | (data[off + 1] << 8)
        if h1 & 0xFF00 == 0xB500:
            out.append(off)
        elif off + 3 < len(data) and h1 == 0xE92D:
            reglist = data[off + 2] | (data[off + 3] << 8)
            if reglist & 0x4000:
                out.append(off)
    return out


def pointer_tables(data: bytes, end: int) -> list[dict]:
    u32 = struct.Struct("<I").unpack_from
    tables = []
    off = 0
    while off + 4 <= len(data):
        if is_code_pointer(u32(data, off)[0], end):
            start = off
            entries = []
            while off + 4 <= len(data):
                value = u32(data, off)[0]
                if not is_code_pointer(value, end):
                    break
                entries.append(value)
                off += 4
            if len(entries) >= 6:
                tables.append({"table_va": BASE + start, "entries": entries})
        else:
            off += 4
    return tables


def string_lookup(data: bytes):
    """Validate a referenced C string at the referenced byte address.

    The firmware contains many printable byte runs inside instructions, so a
    printable run alone is not enough to call an address a string xref.
    """
    def at_va(va: int) -> tuple[int, str] | None:
        off = va - BASE
        if not 0 <= off < len(data):
            return None
        end = data.find(b"\0", off, min(len(data), off + 512))
        if end < off + 4:
            return None
        raw = data[off:end]
        if any((byte < 0x20 and byte not in (0x09, 0x0A, 0x0D)) or byte > 0x7E for byte in raw):
            return None
        return va, raw.decode("ascii")

    return at_va


def literal_target(ins) -> tuple[int, int] | None:
    """Return (literal VA, destination register) for an LDR literal."""
    if ins.mnemonic not in ("ldr", "ldr.w", "ldrsb", "ldrsh", "ldrb", "ldrh") or len(ins.operands) < 2:
        return None
    dest, mem = ins.operands[0], ins.operands[1]
    if dest.type != CS_OP_REG or mem.type != CS_OP_MEM or mem.mem.base != ARM_REG_PC:
        return None
    pc = (ins.address + 4) & ~3
    return pc + mem.mem.disp, dest.reg


def rtti_for_table(data: bytes, table_va: int, string_at):
    """Recognize an Itanium ABI vtable header immediately before a method run."""
    def word(va: int) -> int | None:
        off = va - BASE
        if not 0 <= off <= len(data) - 4:
            return None
        return struct.unpack_from("<I", data, off)[0]

    offset_to_top = word(table_va - 8)
    typeinfo_va = word(table_va - 4)
    if offset_to_top is None or typeinfo_va is None or not BASE <= typeinfo_va <= BASE + len(data) - 8:
        return None
    signed_offset = struct.unpack("<i", struct.pack("<I", offset_to_top))[0]
    if abs(signed_offset) > 0x10000:
        return None
    name_ptr = word(typeinfo_va + 4)
    name = string_at(name_ptr) if name_ptr is not None else None
    if not name:
        return None
    mangled = name[1]
    if not (mangled.startswith("N") or mangled.startswith("St") or mangled.startswith("Z")):
        return None
    demangled = mangled
    cxxfilt = shutil.which("c++filt")
    if cxxfilt:
        try:
            result = subprocess.run([cxxfilt, "-t", mangled], capture_output=True,
                                    text=True, timeout=2, check=False)
            if result.returncode == 0 and result.stdout.strip():
                demangled = result.stdout.strip()
        except (OSError, subprocess.TimeoutExpired):
            pass
    return {"offset_to_top": signed_offset, "typeinfo_va": typeinfo_va,
            "name_va": name[0], "mangled": mangled, "demangled": demangled}


def classify_strings(fmeta: dict, strings: dict[int, str]) -> None:
    for f in fmeta.values():
        text = [strings[va] for va in f["string_xrefs"] if va in strings]
        tags = Counter(
            m.group(1) for s in text
            if (m := TAG_RE.match(s)) and m.group(1) not in {"Unknown", "Error", "Warning", "Assert"}
        )
        modules = Counter(m.group(1) for s in text if (m := MODULE_RE.search(s)))
        f["tag_hint"] = tags.most_common(1)[0][0] if tags else "unknown"
        f["module_hint"] = modules.most_common(1)[0][0] if modules else ""


def disassemble_function(md, data: bytes, f: dict, limit: int = 120) -> list[str]:
    start = f["_off"]
    end = min(start + f["size"], len(data))
    lines = []
    for ins in md.disasm(data[start:end], BASE + start):
        lines.append(f"{ins.address:#010x}: {ins.mnemonic:<9} {ins.op_str}".rstrip())
        if is_return(ins) or len(lines) >= limit:
            break
    return lines


def build(args) -> None:
    image = Path(args.firmware).expanduser()
    data = image.read_bytes()
    digest = hashlib.sha256(data).hexdigest()
    if len(data) != EXPECTED_SIZE or digest != EXPECTED_SHA256:
        raise SystemExit(
            f"firmware pin mismatch: size={len(data)} sha256={digest}; "
            f"expected size={EXPECTED_SIZE} sha256={EXPECTED_SHA256}"
        )
    end = BASE + len(data)
    print(f"[image] {image} size={len(data)} sha256={digest}", flush=True)

    prologues = candidate_prologues(data)
    tables = pointer_tables(data, end)
    string_at = string_lookup(data)
    string_values = {}
    candidate_vas = {BASE + p for p in prologues}
    sorted_table_starts = sorted(t["table_va"] for t in tables)
    table_ends = {t["table_va"]: t["table_va"] + 4 * len(t["entries"]) for t in tables}

    def table_containing(va: int):
        index = bisect_right(sorted_table_starts, va) - 1
        if index < 0:
            return None
        start = sorted_table_starts[index]
        return (start, va - start) if va < table_ends[start] else None

    md = Cs(CS_ARCH_ARM, CS_MODE_THUMB | CS_MODE_LITTLE_ENDIAN)
    md.detail = True
    md.skipdata = False

    fmeta = {}
    table_literal_uses = defaultdict(list)
    mmio = defaultdict(lambda: {"hits": 0, "funcs": set(), "values": Counter(), "modes": Counter()})
    branch_mismatches = []
    total_direct_calls = 0
    decoded_functions = 0

    def record_data_reference(value: int, func_va: int, ins_va: int, dst_reg: int, mode: str) -> None:
        target_string = string_at(value)
        if target_string:
            fmeta[func_va]["string_xrefs"].add(target_string[0])
            string_values[target_string[0]] = target_string[1]
        table_ref = table_containing(value)
        if table_ref:
            table_start, table_offset = table_ref
            table_literal_uses[table_start].append((func_va, ins_va, dst_reg, table_offset, mode))
        if value >= 0x10000000 and value & 3 == 0 and not BASE <= value < end:
            page = value & 0xFFFFF000
            slot = mmio[page]
            slot["hits"] += 1
            slot["funcs"].add(func_va)
            slot["values"][value] += 1
            slot["modes"][mode] += 1

    for i, off in enumerate(prologues):
        next_off = prologues[i + 1] if i + 1 < len(prologues) else len(data)
        va = BASE + off
        f = {"va": va, "_off": off, "size": next_off - off,
             "callees": set(), "string_xrefs": set()}
        fmeta[va] = f
        did_decode = False
        movw_low = {}
        movt_high = {}
        instruction_index = 0
        for ins in md.disasm(data[off:next_off], va):
            instruction_index += 1
            if ins.address == va:
                did_decode = True
                decoded_functions += 1
            if ins.mnemonic in ("bl", "blx") and ins.operands and ins.operands[0].type == CS_OP_IMM:
                raw_target = thumb_call_target(ins.bytes, ins.address, ins.mnemonic)
                cap_target = ins.operands[0].imm & ~1
                if raw_target is None or (raw_target & ~1) != cap_target:
                    if len(branch_mismatches) < 32:
                        branch_mismatches.append({"site": hx(ins.address), "mnemonic": ins.mnemonic,
                                                  "raw_target": hx(raw_target) if raw_target is not None else None,
                                                  "capstone_target": hx(cap_target), "bytes": ins.bytes.hex()})
                else:
                    total_direct_calls += 1
                    if cap_target in candidate_vas:
                        f["callees"].add(cap_target)

            ref = literal_target(ins)
            if ref:
                lit_va, dst_reg = ref
                lit_off = lit_va - BASE
                if 0 <= lit_off <= len(data) - 4:
                    value = struct.unpack_from("<I", data, lit_off)[0]
                    record_data_reference(value, va, ins.address, dst_reg, "ldr_literal")

            # Some compiler-generated address references use a MOVW/MOVT pair
            # instead of a PC-relative literal. Reconstruct only matching
            # writes to the same register within a short instruction window.
            if (ins.mnemonic in ("movw", "movt") and len(ins.operands) >= 2
                    and ins.operands[0].type == CS_OP_REG and ins.operands[1].type == CS_OP_IMM):
                reg = ins.operands[0].reg
                immediate = ins.operands[1].imm & 0xFFFF
                if ins.mnemonic == "movw":
                    movw_low[reg] = (immediate, instruction_index)
                    if reg in movt_high and instruction_index - movt_high[reg][1] <= 12:
                        record_data_reference((movt_high[reg][0] << 16) | immediate,
                                              va, ins.address, reg, "movw_movt")
                else:
                    movt_high[reg] = (immediate, instruction_index)
                    if reg in movw_low and instruction_index - movw_low[reg][1] <= 12:
                        record_data_reference((immediate << 16) | movw_low[reg][0],
                                              va, ins.address, reg, "movw_movt")
            elif ins.operands and ins.operands[0].type == CS_OP_REG and ins.mnemonic.split(".")[0] not in (
                "cmp", "cmn", "tst", "teq", "str", "stm", "push", "pop", "b", "bl", "blx", "bx",
                "cbz", "cbnz", "nop", "it", "svc", "bkpt",
            ):
                written_reg = ins.operands[0].reg
                movw_low.pop(written_reg, None)
                movt_high.pop(written_reg, None)

            if is_return(ins):
                f["size"] = ins.address + ins.size - va
                break
        if not did_decode:
            del fmeta[va]
            continue

    starts = set(fmeta)
    for f in fmeta.values():
        f["callees"].intersection_update(starts)
    callers = defaultdict(set)
    for va, f in fmeta.items():
        for callee in f["callees"]:
            callers[callee].add(va)
    in_tables = defaultdict(list)
    for table in tables:
        for raw in table["entries"]:
            va = raw & ~1
            if va in fmeta:
                in_tables[va].append(table["table_va"])

    classify_strings(fmeta, string_values)

    # Direct-call graph reachability from all verified table entries.
    roots = set(in_tables)
    seen = set(roots)
    todo = deque(roots)
    while todo:
        for callee in fmeta[todo.popleft()]["callees"]:
            if callee not in seen:
                seen.add(callee)
                todo.append(callee)
    orphan_count = len(fmeta) - len(seen)
    metrics = {
        "firmware_sha256": digest,
        "file_size": len(data),
        "base": hx(BASE),
        "prologue_anchors": len(prologues),
        "functions_resolved": decoded_functions,
        "direct_calls_decoded": total_direct_calls,
        "direct_call_decode_mismatches": len(branch_mismatches),
        "pointer_tables": len(tables),
        "table_entry_functions": len(roots),
        "reachable_from_tables": len(seen),
        "reachable_percent": round((100.0 * len(seen) / len(fmeta)), 2) if fmeta else 0,
        "orphans_unreachable_from_tables": orphan_count,
        "mmio_candidate_pages": len(mmio),
        "mmio_candidate_address_references": sum(x["hits"] for x in mmio.values()),
    }

    dispatch = []
    class_counts = Counter()
    for table in tables:
        table_va = table["table_va"]
        users = table_literal_uses.get(table_va, [])
        evidence = []
        kind = "unknown"
        rtti = rtti_for_table(data, table_va, string_at)
        if rtti:
            kind = "vtable"
            evidence.append(
                f"Itanium RTTI header offset_to_top={rtti['offset_to_top']} "
                f"typeinfo={hx(rtti['typeinfo_va'])} name={rtti['mangled']}"
            )
        registrar = users[0][0] if users else None
        owner = (rtti["demangled"] if rtti else
                 (fmeta[registrar]["tag_hint"] if registrar in fmeta else "unknown"))
        for func_va, load_va, dst_reg, table_offset, mode in users:
            f = fmeta.get(func_va)
            if not f:
                continue
            off = f["_off"]
            stop_off = min(off + f["size"], len(data))
            insts = list(md.disasm(data[off:stop_off], func_va))
            idx = next((j for j, ins in enumerate(insts) if ins.address == load_va), None)
            if idx is None:
                continue
            base_regs = {dst_reg}
            for ins in insts[idx + 1:idx + 13]:
                # A copied pointer can still be followed as the table base.
                if ins.mnemonic in ("mov", "movs", "mov.w") and len(ins.operands) >= 2:
                    dst, src = ins.operands[0], ins.operands[1]
                    if dst.type == CS_OP_REG and src.type == CS_OP_REG and src.reg in base_regs:
                        base_regs.add(dst.reg)
                for op in ins.operands:
                    if op.type == CS_OP_MEM and op.mem.base in base_regs:
                        if op.mem.index != ARM_REG_INVALID:
                            kind = "command"
                            evidence.append(f"indexed table read in {hx(func_va)} at {hx(ins.address)}")
                        elif ins.mnemonic.startswith("str") and len(ins.operands) >= 2 and ins.operands[0].type == CS_OP_REG and ins.operands[0].reg in base_regs:
                            kind = "vtable"
                            evidence.append(f"table pointer stored to object in {hx(func_va)} at {hx(ins.address)}")
                if ins.mnemonic.startswith("stm") and any(
                    op.type == CS_OP_REG and op.reg in base_regs for op in ins.operands[1:]
                ):
                    kind = "vtable"
                    evidence.append(f"table pointer stored in register list by {hx(func_va)} at {hx(ins.address)}")
        if rtti:
            owner = rtti["demangled"]
        if users:
            evidence.append(f"{len(users)} code reference(s) into table; entry offsets: "
                            f"{','.join(hex(row[3]) for row in users[:8])}")
            evidence.append("reference encodings: " + ", ".join(
                f"{name}={count}" for name, count in Counter(row[4] for row in users).most_common()
            ))
        else:
            evidence.append("no direct code reference into this table found")
        if kind == "command":
            evidence.append("adjacent id/opcode table not established")
        class_counts[kind] += 1
        dispatch.append({
            "table_va": hx(table_va), "entries": len(table["entries"]), "kind": kind,
            "registrar": hx(registrar) if registrar is not None else None,
            "owner_guess": owner, "evidence": list(dict.fromkeys(evidence)),
            **({"rtti_name": rtti["mangled"], "rtti_name_va": hx(rtti["name_va"])} if rtti else {}),
        })

    (ROOT / "dispatch.json").write_text(json.dumps(dispatch, separators=(",", ":")) + "\n")

    # RTTI-backed table ownership provides concrete class context for methods,
    # including classes whose log strings are not directly referenced.
    owner_by_table = {
        row["table_va"]: row["owner_guess"] for row in dispatch
        if row["kind"] == "vtable" and row["owner_guess"] != "unknown"
    }
    for va, f in fmeta.items():
        owners = sorted({owner_by_table[hx(t)] for t in in_tables.get(va, []) if hx(t) in owner_by_table})
        f["class_hints"] = owners
        if not f.get("module_hint") and owners:
            f["module_hint"] = owners[0]

    function_json = []
    for va in sorted(fmeta):
        f = fmeta[va]
        table_vas = sorted(set(in_tables.get(va, [])))
        row = {
            "va": hx(va), "size": f["size"],
            "callers": [hx(v) for v in sorted(callers[va])],
            "callees": [hx(v) for v in sorted(f["callees"])],
            "in_table": bool(table_vas),
            "table_va": hx(table_vas[0]) if table_vas else None,
            "string_xrefs": [hx(v) for v in sorted(f["string_xrefs"])],
            "tag_hint": f["tag_hint"],
        }
        if len(table_vas) > 1:
            row["table_vas"] = [hx(v) for v in table_vas]
        if f.get("module_hint"):
            row["module_hint"] = f["module_hint"]
        if f.get("class_hints"):
            row["class_hints"] = f["class_hints"]
        function_json.append(row)
    (ROOT / "functions.json").write_text(json.dumps(function_json, separators=(",", ":")) + "\n")

    mmio_rows = []
    for page, slot in sorted(mmio.items()):
        if slot["hits"] < 2 and not any(v % 0x1000 == 0 for v in slot["values"]):
            continue
        tags = Counter(fmeta[va]["tag_hint"] for va in slot["funcs"] if va in fmeta)
        modules = Counter(fmeta[va]["module_hint"] for va in slot["funcs"] if va in fmeta and fmeta[va]["module_hint"])
        owners = Counter(owner for va in slot["funcs"] if va in fmeta for owner in fmeta[va].get("class_hints", []))
        tag_list = [k for k, _ in tags.most_common(8) if k != "unknown"]
        owner_list = [k for k, _ in owners.most_common(8)]
        owner_text = " ".join(owner_list)
        if "Sens" in tags or re.search(r"IMX410|ImagerDrvParam_IMX410", owner_text, re.I):
            block = "sensor_if"
        elif any(k in tags for k in ("Reg0", "Reg1", "SHD", "DCV", "Stage")) or re.search(r"Camera::DFECore::|CamDcv|YcDataProcessor|YcPin", owner_text, re.I):
            block = "isp"
        elif any(k in tags for k in ("AVIO", "YAP", "OLC")):
            block = "avio_pipeline"
        elif "sfmc_enc::" in owner_text:
            block = "encoder"
        elif any(re.search(r"(HDMI|LCD|EVF|Disp)", k, re.I) for k in tags) or re.search(r"VDF::VdfDisplay", owner_text, re.I):
            block = "display"
        elif any("DMA" in k.upper() for k in tags):
            block = "dma"
        else:
            block = "unknown"
        vals = slot["values"].most_common(24)
        mmio_rows.append({
            "page": hx(page), "hits": slot["hits"],
            "accessor_funcs": [hx(v) for v in sorted(slot["funcs"])],
            "block_guess": block, "tag_hints": tag_list,
            "module_hints": [k for k, _ in modules.most_common(8)],
            "class_hints": owner_list,
            "correlation_evidence": owner_list[:4],
            "reference_modes": dict(slot["modes"]),
            "address_values": [{"va": hx(v), "hits": n} for v, n in vals],
        })
    (ROOT / "mmio.json").write_text(json.dumps(mmio_rows, separators=(",", ":")) + "\n")

    # Build small first-pass label shards; no data leaves this machine here.
    shard_functions = defaultdict(list)
    for va, f in fmeta.items():
        shard = TAG_TO_SHARD.get(f["tag_hint"])
        if not shard:
            owner_shards = [class_shard(owner) for owner in f.get("class_hints", [])]
            shard = next((item for item in ("sensor", "sequencer", "video", "isp") if item in owner_shards), None)
        if shard:
            score = (len(f["string_xrefs"]), len(f["callees"]) + len(callers[va]))
            shard_functions[shard].append((score, va, f))
    batch_counts = {}
    batch_dir = ROOT / "batches"
    batch_dir.mkdir(exist_ok=True)
    for shard, items in sorted(shard_functions.items()):
        items.sort(key=lambda item: (-item[0][0], -item[0][1], item[1]))
        items = items[:args.batch_max]
        path = batch_dir / f"{shard}.jsonl"
        with path.open("w") as out:
            for _, va, f in items:
                strings = [string_values[x][:180] for x in sorted(f["string_xrefs"])[:12] if x in string_values]
                calls_named = []
                for callee in sorted(f["callees"]):
                    cf = fmeta.get(callee, {})
                    class_name = cf.get("class_hints", [])[0] if cf.get("class_hints") else None
                    if class_name:
                        calls_named.append(f"{class_name}:{hx(callee)}")
                    elif cf.get("tag_hint") not in (None, "unknown"):
                        calls_named.append(f"{cf['tag_hint']}:{hx(callee)}")
                    else:
                        calls_named.append(f"FUN_{hx(callee)}")
                subsystem_hint = f["tag_hint"] if f["tag_hint"] != "unknown" else next(
                    (owner for owner in f.get("class_hints", []) if class_shard(owner) == shard),
                    f.get("class_hints", ["unknown"])[0] if f.get("class_hints") else "unknown",
                )
                rec = {
                    "va": hx(va),
                    "subsystem_hint": subsystem_hint,
                    "disasm": "\n".join(disassemble_function(md, data, f, limit=120)),
                    "strings": strings, "calls_named": calls_named[:24],
                    "callers": len(callers[va]), "callees": len(f["callees"]),
                }
                out.write(json.dumps(rec, separators=(",", ":")) + "\n")
        (batch_dir / f"{shard}.ready").touch()
        batch_counts[shard] = len(items)

    metrics["dispatch_classification"] = dict(class_counts)
    metrics["rtti_vtables"] = sum(1 for row in dispatch if "rtti_name" in row)
    metrics["tables_with_code_registrar"] = sum(1 for row in dispatch if row["registrar"])
    metrics["functions_with_string_xrefs"] = sum(1 for f in fmeta.values() if f["string_xrefs"])
    metrics["functions_with_class_hints"] = sum(1 for f in fmeta.values() if f.get("class_hints"))
    metrics["mmio_reported_pages"] = len(mmio_rows)
    metrics["batch_records"] = batch_counts
    metrics["branch_decode_mismatches_sample"] = branch_mismatches
    (ROOT / "structural_metrics.json").write_text(json.dumps(metrics, indent=2) + "\n")

    print(f"[functions] anchors={len(prologues):,} resolved={decoded_functions:,} "
          f"direct_calls={total_direct_calls:,} reachable={len(seen):,}/{len(fmeta):,} "
          f"({metrics['reachable_percent']}%) orphans={orphan_count:,} "
          f"branch_mismatches={len(branch_mismatches)}", flush=True)
    print(f"[dispatch] tables={len(tables):,} entries={sum(len(t['entries']) for t in tables):,} "
          f"largest={max(tables, key=lambda t: len(t['entries']))['table_va']:#x}/"
          f"{max(len(t['entries']) for t in tables):,} class={dict(class_counts)}", flush=True)
    print(f"[mmio] candidate address pages={len(mmio):,} reported={len(mmio_rows):,} "
          f"hits={sum(x['hits'] for x in mmio.values()):,}", flush=True)
    print(f"[batches] {batch_counts}", flush=True)
    print(f"[outputs] {ROOT / 'functions.json'} {ROOT / 'dispatch.json'} {ROOT / 'mmio.json'}", flush=True)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("firmware", nargs="?", default=str(IMAGE_DEFAULT))
    parser.add_argument("--batch-max", type=int, default=2000,
                        help="maximum functions per prioritized subsystem shard")
    args = parser.parse_args()
    if args.batch_max < 1:
        parser.error("--batch-max must be positive")
    build(args)


if __name__ == "__main__":
    main()
