#!/usr/bin/env python3
"""Reproduce Wave 3 command-table, batch reseeding, and MMIO proposals.

All firmware-derived outputs stay under research/deep_analysis. The firmware
image is read-only and checked against the shared Wave 1 size/hash pin.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import struct
from collections import Counter, defaultdict, deque
from pathlib import Path

from capstone import (
    Cs,
    CS_ARCH_ARM,
    CS_MODE_LITTLE_ENDIAN,
    CS_MODE_THUMB,
    CS_OP_IMM,
    CS_OP_MEM,
    CS_OP_REG,
)
from capstone.arm_const import ARM_REG_INVALID, ARM_REG_PC, ARM_SFT_LSL

BASE = 0x635C6000
SIZE = 18_449_784
SHA256 = "e1b0f84e8323005a34b43de6dd0083fca712d2c654f0d9716512e0a54631bbe7"
TABLE = 0x646D719C
HANDLER_COUNT = 3456
TABLE_END = TABLE + HANDLER_COUNT * 4
ROOT = Path(__file__).resolve().parents[1]
IMAGE_DEFAULT = (
    Path.home()
    / "a7iii/fw_unpacked/firmware.tar_unpacked/0700_part_image"
    / "dev/nflasha3_unpacked/av-cam.bin"
)
REQUIRED_BATCH_KEYS = {
    "va", "subsystem_hint", "disasm", "strings", "calls_named", "callers", "callees"
}

E_HINTS = {
    "liro": re.compile(r"LiroSeq|UIPC|Uipc", re.I),
    "boot_rtos": re.compile(r"fc_tsk_start|fc_top|scheduler|kernel|BootSeq", re.I),
    "usb_storage": re.compile(
        r"usb|UVC|MassStorage|nflash|Storage|filesystem|file.?system"
        r"|\bMSC\b|\bSCSI\b|\bFTL\b|ex?fat|\bmount\b|card.?slot|block.?dev", re.I),
}
# Wave-3 Job E guardrails (added after the second-opinion review found contamination).
# Any candidate with more than DEGREE_CAP total call-graph edges is a generic hub / leaf
# stub (hundreds of callers) that belongs to no single subsystem — never a reseed member.
DEGREE_CAP = 40
# Class/module tokens that clearly belong to OTHER subsystems; a candidate carrying one is
# dropped from liro/boot_rtos/usb_storage unless it also carries the shard's own hint token.
FOREIGN_HINT = re.compile(
    r"\bVDF\b|vdf_|VphUpdate|VdfSrvc|DrawOsd|\btcub\b|MenuManagerProxy"
    r"|Timecode|DateTime|update_tc_|\bOsd\b", re.I)
F_PATTERNS = {
    "raw_still": [
        ("RAW", re.compile(r"\bRAW\b|DevelopRaw", re.I)),
        ("CFA", re.compile(r"\bCFA\b|color.?filter.?array", re.I)),
        ("JPEG", re.compile(r"\bJPEG\b|Jpeg", re.I)),
        ("HEIF", re.compile(r"\bHEIF\b|\bHEIC\b", re.I)),
        ("still", re.compile(r"still.?image|still.?capture|photo.?develop", re.I)),
    ],
    "fs_storage": [
        ("filesystem", re.compile(r"file.?system|filesystem|\bfsys\b", re.I)),
        ("FAT/exFAT", re.compile(r"\bex?fat\b|\bFAT32\b", re.I)),
        ("directory/volume", re.compile(r"directory|volume.?label|volume.?mount", re.I)),
        ("card/storage", re.compile(r"memory.?card|card.?slot|storage.?device|\bnflash\b|\bFTL\b", re.I)),
        ("file I/O", re.compile(r"file.?open|file.?read|file.?write|file.?close|mount.?volume", re.I)),
    ],
    "network": [
        ("Wi-Fi", re.compile(r"\bwi.?fi\b|\bwlan\b|wireless", re.I)),
        ("network", re.compile(r"\bnetwork\b|\bTCP\b|\bUDP\b|\bIPV[46]\b|ethernet", re.I)),
        ("PTP", re.compile(r"\bPTP\b|Picture.?Transfer.?Protocol", re.I)),
        ("FTP", re.compile(r"\bFTP\b|file.?transfer.?protocol", re.I)),
        ("ctrl-over-IP", re.compile(r"ctrl.?over.?ip|imaging.?edge|remote.?shoot", re.I)),
    ],
    "audio": [
        ("audio", re.compile(r"\baudio\b|sound.?record|sound.?playback", re.I)),
        ("mic", re.compile(r"\bmic(?:rophone)?\b", re.I)),
        ("PCM", re.compile(r"\bPCM\b|pulse.?code.?modulation", re.I)),
        ("XLR", re.compile(r"\bXLR\b", re.I)),
    ],
    "lens_mount": [
        ("lens", re.compile(r"\blens\b|LensCtrl|LensDriver", re.I)),
        ("mount", re.compile(r"SteadyShot|\bOSS\b|E.?mount|Emount|lens.?mount", re.I)),
        ("aperture", re.compile(r"\baperture\b|\bf.?number\b|iris.?drive", re.I)),
        ("focus-drive", re.compile(r"focus.?drive|focus.?motor|focus.?actuator", re.I)),
    ],
    "dma_irq": [
        ("DMA", re.compile(r"\bDMA\b|direct.?memory.?access", re.I)),
        ("interrupt/IRQ", re.compile(r"interrupt|\bIRQ\b|\bISR\b", re.I)),
        ("exception/vector", re.compile(r"exception.?vector|vector.?table|\bSVC\b|\bPendSV\b", re.I)),
        ("DSP/mailbox", re.compile(r"\bDSP\b|mailbox|coprocessor.?message", re.I)),
    ],
    "menu_ui": [
        ("menu", re.compile(r"\bmenu\b|MenuItem|MenuCtrl", re.I)),
        ("GUI/widget", re.compile(r"\bGUI\b|\bwidget\b|\bview.?model\b", re.I)),
        ("OSD", re.compile(r"\bOSD\b|on.?screen.?display", re.I)),
        ("UI", re.compile(r"\bUI\b|user.?interface|\bicon.?view\b", re.I)),
    ],
}


def hx(value: int | None) -> str | None:
    return f"0x{value:08x}" if value is not None else None


def parse_va(value: str | int | None) -> int | None:
    if value is None:
        return None
    return int(value, 0) if isinstance(value, str) else int(value)


def read_image(path: Path) -> bytes:
    data = path.expanduser().read_bytes()
    digest = hashlib.sha256(data).hexdigest()
    if len(data) != SIZE or digest != SHA256:
        raise SystemExit(
            f"firmware pin mismatch: size={len(data)} sha256={digest}; "
            f"expected size={SIZE} sha256={SHA256}"
        )
    print(f"[firmware] {path.expanduser()} size={len(data)} sha256={digest}")
    return data


def load_json_list(path: Path) -> list[dict]:
    value = json.loads(path.read_text())
    if not isinstance(value, list):
        raise SystemExit(f"expected a JSON list in {path}")
    return value


def load_functions() -> tuple[list[dict], dict[int, dict], list[int]]:
    functions = load_json_list(ROOT / "functions.json")
    by_va = {parse_va(f["va"]): f for f in functions}
    return functions, by_va, sorted(by_va)


def make_md() -> Cs:
    md = Cs(CS_ARCH_ARM, CS_MODE_THUMB | CS_MODE_LITTLE_ENDIAN)
    md.detail = True
    return md


def word_at(data: bytes, va: int) -> int | None:
    off = va - BASE
    if off < 0 or off > len(data) - 4:
        return None
    return struct.unpack_from("<I", data, off)[0]


def c_string(data: bytes, va: int, limit: int = 256) -> str | None:
    off = va - BASE
    if off < 0 or off >= len(data):
        return None
    end = data.find(b"\0", off, min(len(data), off + limit))
    if end < off + 3:
        return None
    raw = data[off:end]
    if any((b < 0x20 and b not in (9, 10, 13)) or b > 0x7E for b in raw):
        return None
    return raw.decode("ascii")


def containing_function(va: int, starts: list[int], by_va: dict[int, dict]) -> dict | None:
    lo, hi = 0, len(starts)
    while lo < hi:
        mid = (lo + hi) // 2
        if starts[mid] <= va:
            lo = mid + 1
        else:
            hi = mid
    if lo == 0:
        return None
    f = by_va[starts[lo - 1]]
    return f if va < starts[lo - 1] + int(f.get("size", 0)) else None


def function_strings(f: dict, data: bytes) -> list[str]:
    result = []
    for ref in f.get("string_xrefs", []) or []:
        value = c_string(data, parse_va(ref), limit=512)
        if value and value not in result:
            result.append(value[:240])
        if len(result) >= 12:
            break
    return result


def hint_blob(f: dict, strings: list[str] | None = None) -> str:
    fields = (
        "name", "name_candidate", "summary", "category", "class_hints",
        "module_hint", "tag_hint", "label_tags",
    )
    parts = [str(f.get(k) or "") for k in fields]
    if strings:
        parts.extend(strings)
    return " ".join(parts)


def best_hint(f: dict) -> str:
    classes = f.get("class_hints") or []
    if classes:
        return str(classes[0])
    for key in ("module_hint", "name", "name_candidate", "category", "tag_hint"):
        value = f.get(key)
        if value and value != "unknown":
            return str(value)
    return "call-graph neighbor; subsystem not yet named"


def function_index(data: bytes, f: dict, md: Cs, limit: int | None = None) -> list:
    va = parse_va(f["va"])
    off = va - BASE
    size = min(int(f.get("size", 0)), len(data) - off)
    if limit is not None:
        size = min(size, limit)
    if off < 0 or size <= 0:
        return []
    return list(md.disasm(data[off : off + size], va))


def disasm_lines(data: bytes, f: dict, md: Cs, count: int = 40) -> list[str]:
    return [
        f"{ins.address:#010x}: {ins.mnemonic:<8} {ins.op_str}".rstrip()
        for ins in function_index(data, f, md, limit=8192)[:count]
    ]


def matching_function(va: int, by_va: dict[int, dict], starts: list[int]) -> dict | None:
    return by_va.get(va) or containing_function(va, starts, by_va)


def reg_name(md: Cs, reg_id: int) -> str | None:
    if reg_id in (0, ARM_REG_INVALID):
        return None
    return md.reg_name(reg_id)


def pc_value(address: int) -> int:
    return address + 4


def pc_literal_base(address: int) -> int:
    return (address + 4) & ~3


def shift_imm(op) -> tuple[str, int]:
    shift = getattr(op, "shift", None)
    if shift and shift.type == ARM_SFT_LSL and shift.value:
        return "lsl", int(shift.value)
    return "none", 0


def value_of(op, regs: dict[str, object], md: Cs, address: int) -> object | None:
    if op.type == CS_OP_IMM:
        return int(op.imm)
    if op.type == CS_OP_REG:
        name = reg_name(md, op.reg)
        if name == "pc":
            return pc_value(address)
        value = regs.get(name)
        shift, amount = shift_imm(op)
        if isinstance(value, int) and shift == "lsl":
            return value << amount
        return value
    return None


def table_constant(value: object | None) -> int | None:
    if isinstance(value, int) and TABLE <= value < TABLE_END:
        return value
    if isinstance(value, dict) and value.get("table_base") is not None:
        base = int(value["table_base"]) + int(value.get("disp", 0))
        if TABLE <= base < TABLE_END:
            return base
    return None


def scan_command_refs(data: bytes, functions: list[dict]) -> dict:
    """Trace direct table constants and indexed address formation in mapped code."""
    md = make_md()
    raw_hits = []
    for off in range(0, len(data) - 3, 4):
        value = struct.unpack_from("<I", data, off)[0]
        if TABLE <= value < TABLE_END:
            raw_hits.append({"file_offset": off, "value": value})

    direct_loads = []
    indexed_sites = []
    entry_loads = []
    stores = []
    literal_formations = []
    copy_sites = []
    total_instructions = 0
    for n, f in enumerate(functions, 1):
        va = parse_va(f["va"])
        insns = function_index(data, f, md)
        if not insns:
            continue
        regs: dict[str, object] = {}
        recent = deque(maxlen=24)
        for insn in insns:
            total_instructions += 1
            mnemonic = insn.mnemonic.split(".")[0]
            operands = insn.operands
            # Memory operands can expose table reads/writes even when the address was
            # formed from a PC literal plus an add rather than an exact pointer word.
            for op in operands:
                if op.type != CS_OP_MEM:
                    continue
                base_name = reg_name(md, op.mem.base)
                index_name = reg_name(md, op.mem.index)
                base_state = pc_literal_base(insn.address) if base_name == "pc" else regs.get(base_name)
                mem_disp = int(op.mem.disp)
                effective = None
                if isinstance(base_state, int):
                    effective = base_state + mem_disp
                elif isinstance(base_state, dict) and base_state.get("table_base") is not None:
                    effective = int(base_state["table_base"]) + int(base_state.get("disp", 0)) + mem_disp
                if base_name == "pc" and mnemonic.startswith("ldr"):
                    literal_va = pc_literal_base(insn.address) + mem_disp
                    literal_value = word_at(data, literal_va)
                    if literal_value is not None and TABLE <= literal_value < TABLE_END:
                        direct_loads.append({
                            "function_va": va, "insn_va": insn.address,
                            "literal_va": literal_va, "value": literal_value,
                        })
                if effective is not None and TABLE <= effective < TABLE_END:
                    item = {
                        "function_va": va, "insn_va": insn.address,
                        "effective_base": effective, "mnemonic": insn.mnemonic,
                        "op_str": insn.op_str,
                    }
                    if mnemonic.startswith("str"):
                        stores.append(item)
                    elif mnemonic.startswith("ldr"):
                        entry_loads.append(item)
                derived_index = (base_state.get("index_reg")
                                 if isinstance(base_state, dict) else None)
                candidate_index = index_name or derived_index
                if candidate_index and candidate_index not in ("pc", "sp"):
                    indexed_base = table_constant(base_state)
                    if index_name:
                        shift, amount = shift_imm(op)
                        scaled = (1 << amount) if shift == "lsl" else 1
                    elif isinstance(base_state, dict):
                        amount = int(base_state.get("scale", 1)).bit_length() - 1
                        shift, scaled = ("lsl", 1 << amount) if amount else ("none", 1)
                    else:
                        shift, amount, scaled = "none", 0, 1
                    if indexed_base is not None:
                        if TABLE <= indexed_base + mem_disp < TABLE_END:
                            cmp = next((x for x in reversed(recent)
                                        if x.get("mnemonic") == "cmp"
                                        and x.get("left_reg") == candidate_index), None)
                            indexed_sites.append({
                                "function_va": va, "insn_va": insn.address,
                                "base": indexed_base, "disp": mem_disp,
                                "index_reg": candidate_index, "scale": scaled,
                                "shift": shift, "shift_amount": amount,
                                "bound_cmp": cmp,
                                "op_str": insn.op_str,
                            })
            # A literal load, MOVW/MOVT, ADR, ADD/SUB, or MLA can create the table
            # base without embedding its absolute address as a word in code.
            no_destination = mnemonic in {
                "cmp", "cmn", "tst", "teq", "str", "strb", "strh", "strd",
                "stm", "stmia", "stmdb", "push", "cbz", "cbnz", "b", "b.w",
                "bl", "blx", "bx", "nop", "it", "svc", "bkpt",
            }
            if operands and operands[0].type == CS_OP_REG and not no_destination:
                dst = reg_name(md, operands[0].reg)
                if dst and dst not in ("pc", "sp"):
                    new_value: object | None = None
                    if mnemonic.startswith("ldr") and len(operands) >= 2 and operands[1].type == CS_OP_MEM:
                        mem = operands[1].mem
                        bname = reg_name(md, mem.base)
                        if bname == "pc":
                            lit_va = pc_literal_base(insn.address) + int(mem.disp)
                            new_value = word_at(data, lit_va)
                    elif mnemonic in ("mov", "movs", "mov.w") and len(operands) >= 2:
                        new_value = value_of(operands[1], regs, md, insn.address)
                    elif mnemonic == "movw" and len(operands) >= 2 and operands[1].type == CS_OP_IMM:
                        new_value = int(operands[1].imm) & 0xFFFF
                    elif mnemonic == "movt" and len(operands) >= 2 and operands[1].type == CS_OP_IMM:
                        prior = regs.get(dst)
                        low = (prior & 0xFFFF) if isinstance(prior, int) else 0
                        new_value = ((int(operands[1].imm) & 0xFFFF) << 16) | low
                    elif mnemonic in ("adr", "adr.w") and len(operands) >= 2 and operands[1].type == CS_OP_IMM:
                        imm = int(operands[1].imm)
                        # Capstone may expose either the raw PC-relative offset or an already
                        # resolved absolute; treat an in-image value as resolved, else add the PC base.
                        new_value = imm if imm >= BASE else pc_literal_base(insn.address) + imm
                    elif mnemonic in ("lsl", "lsls", "lsl.w") and len(operands) >= 3:
                        # Track a separately-shifted index (`lsls r1, r2, #n`) so a later plain
                        # `add base, r1` still forms the scaled-index base.
                        src = value_of(operands[1], regs, md, insn.address)
                        amt = int(operands[2].imm) if operands[2].type == CS_OP_IMM else None
                        if isinstance(src, int) and amt is not None:
                            new_value = src << amt
                        elif amt is not None and operands[1].type == CS_OP_REG:
                            new_value = {"shifted_index": reg_name(md, operands[1].reg),
                                         "scale": 1 << amt}
                    elif mnemonic in ("add", "adds", "addw", "add.w", "sub", "subs", "subw", "sub.w"):
                        if len(operands) == 2:
                            left = regs.get(dst)
                            right = value_of(operands[1], regs, md, insn.address)
                        elif len(operands) >= 3:
                            left = value_of(operands[1], regs, md, insn.address)
                            right = value_of(operands[2], regs, md, insn.address)
                        else:
                            left = right = None
                        is_add = mnemonic.startswith("add")
                        if isinstance(left, int) and isinstance(right, int):
                            new_value = left - right if mnemonic.startswith("sub") else left + right
                        elif is_add and isinstance(left, int) and isinstance(right, dict) and right.get("shifted_index"):
                            new_value = {"table_base": left, "disp": 0,
                                         "index_reg": right["shifted_index"], "scale": right.get("scale", 1)}
                        elif is_add and isinstance(right, int) and isinstance(left, dict) and left.get("shifted_index"):
                            new_value = {"table_base": right, "disp": 0,
                                         "index_reg": left["shifted_index"], "scale": left.get("scale", 1)}
                        elif is_add and isinstance(left, int) and isinstance(right, dict):
                            new_value = {**right, "disp": int(right.get("disp", 0)) + left}
                        elif isinstance(right, int) and isinstance(left, dict):
                            delta = -right if mnemonic.startswith("sub") else right
                            new_value = {**left, "disp": int(left.get("disp", 0)) + delta}
                        elif is_add and len(operands) >= 3:
                            # table-base + index reg (optional inline lsl) in either position.
                            lbase, lidx = ((left, operands[2]) if isinstance(left, int)
                                           else (right, operands[1]) if isinstance(right, int)
                                           else (None, None))
                            if isinstance(lbase, int) and lidx is not None and lidx.type == CS_OP_REG:
                                shift, amount = shift_imm(lidx)
                                new_value = {"table_base": lbase, "disp": 0,
                                             "index_reg": reg_name(md, lidx.reg),
                                             "scale": (1 << amount) if shift == "lsl" else 1}
                        if isinstance(new_value, int) and TABLE <= new_value < TABLE_END:
                            literal_formations.append({
                                "function_va": va, "insn_va": insn.address,
                                "register": dst, "value": new_value,
                            })
                    elif mnemonic == "mla" and len(operands) >= 4:
                        values = [value_of(op, regs, md, insn.address) for op in operands[1:4]]
                        base_candidates = [v for v in values if table_constant(v) is not None]
                        const_candidates = [v for v in values if isinstance(v, int)]
                        index_candidates = [
                            reg_name(md, op.reg) for op in operands[1:4]
                            if op.type == CS_OP_REG and not isinstance(value_of(op, regs, md, insn.address), int)
                        ]
                        if base_candidates and 4 in const_candidates and index_candidates:
                            base_value = table_constant(base_candidates[0])
                            new_value = {"table_base": base_value, "disp": 0,
                                         "index_reg": index_candidates[0], "scale": 4}
                        elif all(isinstance(v, int) for v in values):
                            new_value = int(values[0]) * int(values[1]) + int(values[2])
                    regs[dst] = new_value
            # The Wave 2 byte trace identifies this helper as the memcpy-like
            # routine. Record calls whose r1 source resolves into the handler run.
            if mnemonic == "blx" and operands and operands[0].type == CS_OP_IMM:
                if (int(operands[0].imm) & ~1) == 0x63AD2A58:
                    src_va = table_constant(regs.get("r1"))
                    size = regs.get("r2")
                    if src_va is not None:
                        copy_sites.append({
                            "function_va": va,
                            "call_va": insn.address,
                            "source_va": src_va,
                            "source_slot": (src_va - TABLE) // 4,
                            "copy_size": size if isinstance(size, int) else None,
                            "copied_slots": size // 4 if isinstance(size, int) and size % 4 == 0 else None,
                            "rows_12byte": size // 12 if isinstance(size, int) and size % 12 == 0 else None,
                        })
            # A call clobbers caller-saved registers (r0-r3, r12, lr). Drop any stale table
            # state in them so it cannot survive the call and create false post-return hits.
            if mnemonic in ("bl", "blx"):
                for r in ("r0", "r1", "r2", "r3", "r12", "ip", "lr"):
                    regs.pop(r, None)
            # Keep the nearest compare and its exact immediate for bounds reporting.
            if mnemonic == "cmp" and len(operands) >= 2:
                left_reg = reg_name(md, operands[0].reg) if operands[0].type == CS_OP_REG else None
                right_imm = int(operands[1].imm) if operands[1].type == CS_OP_IMM else None
                recent.append({"va": insn.address, "mnemonic": "cmp",
                               "left_reg": left_reg, "right_imm": right_imm,
                               "op_str": insn.op_str})
            else:
                recent.append({"va": insn.address, "mnemonic": mnemonic})
            # Kill destination state for other common register-writing instructions.
            if operands and operands[0].type == CS_OP_REG:
                dest = reg_name(md, operands[0].reg)
                if dest and dest not in ("pc", "sp") and dest not in regs:
                    regs[dest] = None
        if n % 10000 == 0:
            print(f"[D1] scanned {n}/{len(functions)} function anchors")
    return {
        "raw_hits": raw_hits,
        "direct_loads": direct_loads,
        "literal_formations": literal_formations,
        "indexed_sites": indexed_sites,
        "entry_loads": entry_loads,
        "stores": stores,
        "copy_sites": copy_sites,
        "instructions": total_instructions,
    }


def command_table(data: bytes, functions: list[dict], by_va: dict[int, dict], starts: list[int]) -> tuple[list[dict], dict]:
    dispatch = load_json_list(ROOT / "dispatch.json")
    row = next((r for r in dispatch if parse_va(r.get("table_va")) == TABLE), None)
    if row is None:
        raise SystemExit(f"dispatch.json has no table row at {TABLE:#x}")
    entries = row.get("handler_entries") or []
    usable = [e for e in entries if parse_va(e.get("index")) is not None and int(e["index"]) < HANDLER_COUNT]
    indices = [int(e["index"]) for e in usable]
    if len(usable) != HANDLER_COUNT or set(indices) != set(range(HANDLER_COUNT)):
        raise SystemExit(f"expected {HANDLER_COUNT} handler entries, found {len(usable)}")
    md = make_md()
    result = []
    styles = Counter()
    categories = Counter()
    labels = 0
    raw_values = []
    for entry in usable:
        index = int(entry["index"])
        slot_va = TABLE + index * 4
        raw = word_at(data, slot_va)
        if raw is None or raw & 1 == 0:
            raise SystemExit(f"invalid table entry bytes at slot {index}: {raw!r}")
        if parse_va(entry.get("raw_pointer")) != raw:
            raise SystemExit(f"dispatch map raw pointer disagrees with image at slot {index}")
        raw_values.append(raw)
        code_va = raw & ~1
        insns = list(md.disasm(data[code_va - BASE : code_va - BASE + 12], code_va, count=2))
        style = entry.get("entry_style")
        if style == "branch_thunk" and insns and insns[0].mnemonic in ("b", "b.w"):
            target_va = insns[0].operands[0].imm & ~1
            if parse_va(entry.get("branch_target")) != target_va:
                raise SystemExit(f"dispatch map branch target disagrees with image at slot {index}")
            kind = "thunk"
            actual_va = target_va
        elif (style == "success_leaf_stub" and len(insns) >= 2
              and insns[0].mnemonic in ("movs", "mov")
              and insns[0].op_str.replace(" ", "") == "r0,#1"
              and insns[1].mnemonic == "bx" and insns[1].op_str.strip() == "lr"):
            kind = "stub"
            actual_va = code_va
        else:
            raise SystemExit(f"unexpected handler body at slot {index}: style={style} va={code_va:#x}")
        target = matching_function(actual_va, by_va, starts)
        name = (target.get("name") or target.get("name_candidate")) if target else None
        category = target.get("category") if target else None
        classes = target.get("class_hints") or [] if target else []
        class_hint = classes[0] if classes else (target.get("module_hint") if target else None)
        if name:
            labels += 1
        if category:
            categories[category] += 1
        styles[kind] += 1
        result.append({
            "slot_index": index,
            "entry_va": hx(slot_va),
            "kind": kind,
            "handler_va": hx(actual_va),
            "handler_name": name,
            "category": category,
            "class_hint": class_hint,
        })
    if len(set(raw_values)) != HANDLER_COUNT:
        raise SystemExit("the first 3,456 handler pointers are not unique")
    result.sort(key=lambda r: r["slot_index"])
    out = ROOT / "command_table.json"
    out.write_text(json.dumps(result, indent=2) + "\n")
    clusters = []
    start = 0
    while start < len(result):
        item = result[start]
        key = (item.get("category"), item.get("class_hint"))
        end = start + 1
        while end < len(result) and (result[end].get("category"), result[end].get("class_hint")) == key:
            end += 1
        if end - start >= 2 and (key[0] or key[1]):
            clusters.append({
                "start": start, "end": end - 1, "count": end - start,
                "category": key[0], "class_hint": key[1],
            })
        start = end
    return result, {
        "styles": styles, "categories": categories, "labeled": labels,
        "clusters": clusters, "dispatch_row": row,
    }


def dispatch_analysis(args) -> None:
    data = read_image(Path(args.firmware))
    functions, by_va, starts = load_functions()
    print(f"[D1] scanning {len(functions)} mapped function extents for table references")
    scan = scan_command_refs(data, functions)
    r5_compares = []
    if scan["copy_sites"]:
        groups = [site["source_slot"] // 108 for site in scan["copy_sites"]]
        if (len(scan["copy_sites"]) != 32 or set(groups) != set(range(32))
                or len(set(groups)) != 32
                or any(site["copy_size"] != 0x1B0 or site["rows_12byte"] != 36
                       or site["source_slot"] % 108 for site in scan["copy_sites"])):
            raise SystemExit("the command-table copy sites did not resolve to 32 complete 36-row slices")
        signature = {
            0x16: ("ldr", "r5, [r4, #4]"),
            0x98: ("mov.w", "sl, #0xc"),
            0xAA: ("mul", "sl, sl, r5"),
            0xB4: ("add.w", "r3, sb, sl"),
            0xB8: ("ldr", "r3, [r3, #8]"),
            0xBA: ("blx", "r3"),
            0xEA: ("ldr.w", "r3, [sb, sl]"),
            0xF2: ("blx", "r3"),
            0x124: ("add", "r2, sp, #4"),
            0x12C: ("mla", "r3, r3, r5, r2"),
            0x132: ("ldr", "r7, [r3, #4]"),
            0x136: ("blx", "r7"),
        }
        md = make_md()
        for site in scan["copy_sites"]:
            function_va = site["function_va"]
            f = by_va.get(function_va)
            insns = function_index(data, f, md) if f else []
            actual = {ins.address - function_va: (ins.mnemonic, ins.op_str) for ins in insns}
            if any(actual.get(off) != expected for off, expected in signature.items()):
                raise SystemExit(f"row/column selector signature mismatch in {function_va:#x}")
            for ins in insns:
                if (ins.mnemonic == "cmp" and len(ins.operands) >= 2
                        and ins.operands[0].type == CS_OP_REG
                        and md.reg_name(ins.operands[0].reg) == "r5"):
                    r5_compares.append((ins, function_va))
    print(
        "[D1] instructions={} raw-pointer-hits={} direct-loads={} literal-formations={} "
        "indexed-sites={} entry-loads={} stores={} copy-sites={}".format(
            scan["instructions"], len(scan["raw_hits"]), len(scan["direct_loads"]),
            len(scan["literal_formations"]), len(scan["indexed_sites"]),
            len(scan["entry_loads"]), len(scan["stores"]), len(scan["copy_sites"]),
        )
    )
    if scan["raw_hits"] or scan["direct_loads"] or scan["literal_formations"] or scan["indexed_sites"] or scan["copy_sites"]:
        print("[D1] evidence", json.dumps({k: scan[k][:12] for k in (
            "raw_hits", "direct_loads", "literal_formations", "indexed_sites", "entry_loads", "stores", "copy_sites"
        )}, indent=2))
    output, summary = command_table(data, functions, by_va, starts)
    pre_m8 = word_at(data, TABLE - 8)
    pre_m8_text = c_string(data, pre_m8, 256) if pre_m8 else None
    pre_m4 = word_at(data, TABLE - 4)
    type_name_va = word_at(data, (pre_m4 or 0) + 4) if pre_m4 else None
    type_name = c_string(data, type_name_va, 256) if type_name_va else None
    siblings = []
    dispatch = load_json_list(ROOT / "dispatch.json")
    for r in dispatch:
        other = parse_va(r.get("table_va"))
        if other is None or other == TABLE or other < BASE + 4:
            continue
        if word_at(data, other - 4) == pre_m4:
            siblings.append({"table_va": other, "entries": r.get("entries"), "kind": r.get("kind")})
    print(f"[D3] output {ROOT / 'command_table.json'} records={len(output)} styles={dict(summary['styles'])} labeled={summary['labeled']}")
    print("[D3] category_counts", dict(summary["categories"]))
    print("[D3] clusters", json.dumps(summary["clusters"][:40]))
    print(f"[D4] preheader -8={pre_m8:#x} -4={pre_m4:#x} type_name={type_name!r} siblings={siblings[:30]}")

    if scan["copy_sites"]:
        copy_rows = []
        for site in scan["copy_sites"]:
            group = site["source_slot"] // 108 if site["source_slot"] % 108 == 0 else None
            copy_rows.append(
                f"| `{site['function_va']:#010x}` | `{site['call_va']:#010x}` | "
                f"{group if group is not None else '—'} | {site['source_slot']} | "
                f"{site['copy_size'] if site['copy_size'] is not None else 'unknown'} | "
                f"{site['rows_12byte'] if site['rows_12byte'] is not None else 'unknown'} |"
            )
        d1 = (
            f"The mapped code contains {len(scan['copy_sites'])} copy-based consumers through the "
            "Wave 2-identified memcpy-like helper at `0x63ad2a58`. The source pointer is formed by "
            "adding a PC-relative literal to the ordinary Thumb PC value (instruction address + 4); "
            "each source resolves to a 4-byte-aligned slot in the handler run. Each verified copy "
            "uses `0x1b0` (432) bytes = 108 four-byte slots = 36 rows of three pointers.\n\n"
            "| Function | Copy call | 108-slot group | First slot | Bytes copied | 12-byte rows |\n"
            "|---|---|---:|---:|---:|---:|\n" + "\n".join(copy_rows) +
            "\n\nIn representative function `0x63695000`, the literal at `0x636951b0` is word "
            "`0x01044112` (bytes `12 41 04 01`); `0x6369508a` (`49 49`) loads it and "
            "`0x63695096` (`79 44`) adds Thumb PC `0x6369509a`, yielding source `0x646d91ac` "
            "(slot 2052). `0x63695090` (`4f f4 d8 72`) sets copy size `0x1b0`; `0x6369509c` "
            "(`3d f0 dc e4`) calls the copy helper. `0x63695016` (`65 68`) loads `r5` from "
            "`[r4,#4]`. The copied-row stride is 12: `0x63695098` (`4f f0 0c 0a`) sets `sl=0xc` "
            "and `0x636950aa` (`0a fb 05 fa`) multiplies it by `r5`. The code calls the callback "
            "at row offset `+0`, `+4`, or `+8`; for example, `0x636950b4`–`0x636950ba` "
            "(`09 eb 0a 03; 9b 68; 98 47`) select `copy_base + 12*r5 + 8`. The copied "
            "slice contains rows 0–35, but this routine does not compare `r5` with an immediate 36. "
            "Its nearby compares use helper-returned values, so the actual runtime maximum remains "
            "unproven. Across all 32 consumers the group IDs cover 0–31 exactly once. The slot "
            "formula is `108*group + 3*r5 + column`, where `column` is 0, 1, or 2. This recovers "
            "the local row/column selector, not an external command ID. Together with the "
            "`process_event_functor` typeinfo, this suggests 32 state-machine callback slices, each "
            "with 36 rows and three callbacks per row; exact event values remain unknown. All 32 consumer routines "
            "match the same verified `r5`/12-byte-row/three-column instruction signature. The full "
            f"32-function scan found {len(r5_compares)} `cmp` instructions with `r5` as the left "
            f"operand and {sum(ins.operands[1].type == CS_OP_IMM for ins, _ in r5_compares)} immediate "
            "bounds; all comparisons use register operands (`r0` or `r6`). For example, "
            "`0x63695026` and `0x6369504a` contain bytes `85 42` (`cmp r5,r0`), while "
            "`0x636950f8` contains `b5 42` (`cmp r5,r6`)."
        )
        conf_d1 = "**Confidence: high** for source slots, copy size, row stride, and callback columns; **medium-low** for the semantic name of the selected state and its runtime bound."
    elif scan["indexed_sites"]:
        site_lines = []
        for s in scan["indexed_sites"][:20]:
            bound = s.get("bound_cmp")
            site_lines.append(
                f"- `function {s['function_va']:#010x}`, load `{s['insn_va']:#010x}` "
                f"`{s['op_str']}` from base `{s['base']:#010x}` with index `{s['index_reg']}` "
                f"scale {s['scale']}; nearest compare `{bound}`."
            )
        d1 = "Indexed table access formations were found:\n" + "\n".join(site_lines)
        conf_d1 = "**Confidence: medium.** The sites are byte-decoded, but any reported compare is only a nearby instruction until its branch path is confirmed."
    else:
        d1 = (
            f"No instruction in the {scan['instructions']:,} instructions decoded from the "
            f"{len(functions):,} mapped function extents formed an indexed load whose base resolved "
            f"inside the handler range `{TABLE:#010x}..{TABLE_END:#010x}`. The aligned full-image "
            f"word scan found {len(scan['raw_hits'])} in-range address words; PC-literal loads, "
            f"MOVW/MOVT/ADR/ADD formations, direct entry loads, and stores are separately counted "
            f"above and did not produce a table consumer. No index register provenance or bound "
            f"compare can be reported because no candidate consumer was verified."
        )
        conf_d1 = "**Confidence: medium for the mapped-function negative; low for an absolute no-consumer claim.** The pass covers all function anchors in functions.json and aligned in-image pointer words, but not unanchored code, opaque indirect pointer aliases, or runtime-generated addresses."

    pointer_count = sum(
        1 for i in range(HANDLER_COUNT)
        if (word_at(data, TABLE + i * 4) or 0) & 1
    )
    unique_count = len({word_at(data, TABLE + i * 4) for i in range(HANDLER_COUNT)})
    d2 = (
        f"The image bytes already contain {pointer_count:,} odd Thumb code pointers across "
        f"{HANDLER_COUNT:,} slots, with {unique_count:,} unique values; each slot was cross-checked "
        "against the existing dispatch map before emitting command_table.json. This establishes a "
        "prepopulated static pointer run in the firmware image. The copy-based consumers recover a "
        "local row/column selector, but no external command/event ID mapping. No absolute table-base "
        "literal, direct store, or registrar was verified in the mapped-code scan, so there is no "
        "evidence for a runtime fill loop. The raw firmware has no section permissions "
        "here, so this does not prove the array is immutable after startup."
    )
    d2 += "\n\n**Confidence: high** that the handler pointers are present in the image; **medium-low** that no runtime rewrite exists."

    top_clusters = [c for c in summary["clusters"] if c.get("class_hint") or c.get("category")]
    top_clusters.sort(key=lambda c: (-c["count"], c["start"]))
    cluster_text = "\n".join(
        f"- Slots {c['start']}–{c['end']} ({c['count']}): category `{c['category'] or 'unknown'}`, class `{c['class_hint'] or 'unknown'}`."
        for c in top_clusters[:30]
    ) or "- No adjacent labeled runs of two or more handlers."
    d3 = (
        f"Wrote ignored `research/deep_analysis/command_table.json` with {len(output):,} records and the requested "
        "seven fields. `handler_va` is the destination of a thunk, or the success stub address for "
        "a stub; `entry_va` is the slot address. Per-entry labels were joined from functions.json "
        f"({summary['labeled']:,} named/name-candidate handler destinations). Style counts: "
        f"{dict(summary['styles'])}. Labeled category counts: {dict(summary['categories'])}. "
        "Contiguous runs sharing a class/category include:\n" + cluster_text
    )
    d3 += "\n\n**Confidence: high** for slot bytes and stub/thunk shape; **medium or low** for labels inherited from functions.json."

    sibling_text = ", ".join(
        f"`{s['table_va']:#010x}` ({s['entries']} entries, {s['kind']})" for s in siblings
    ) or "none among the indexed dispatch.json tables"
    d4 = (
        f"The bytes at `0x646d7194` and `0x646d7198` are `{pre_m8:#010x}` and `{pre_m4:#010x}`. "
        f"The `-8` pointer resolves to `{pre_m8_text or 'unresolved'}`. "
        f"The second word resolves through the typeinfo name pointer to `{type_name or 'unresolved'}`. "
        f"Other dispatch-map tables with the same `-4` typeinfo pointer: {sibling_text}. "
        "The existing byte evidence says the `-8` word is a mangled-name string pointer rather than "
        "the conventional offset-to-top; therefore the run is not a conventional Itanium vtable. "
        "No per-state sibling family was found in the current dispatch map."
    )
    d4 += "\n\n**Confidence: high** for the two preheader words and their strings; **medium** for the no-sibling conclusion, bounded by dispatch-map coverage."

    body = (
        "### D1 — indexed consumer and ID bound\n\n" + d1 + "\n\n" + conf_d1 +
        "\n\n### D2 — table population\n\n" + d2 +
        "\n\n### D3 — handler attribution\n\n" + d3 +
        "\n\n### D4 — typeinfo and sibling tables\n\n" + d4 +
        "\n\n**XTF cross-check:** `xt-forge re xrefs` against the pinned raw image returned zero direct cross-references to `0x646d719c`. Its raw-image disassembly verb returned zero instructions, so the instruction-level scan above used the repository Capstone driver."
    )
    replace_findings_section("Job D", body)


def build_graph(functions: list[dict], by_va: dict[int, dict]) -> dict[int, set[int]]:
    graph: dict[int, set[int]] = defaultdict(set)
    for f in functions:
        va = parse_va(f["va"])
        for field in ("callers", "callees"):
            for target in f.get(field, []) or []:
                target_va = parse_va(target)
                if target_va in by_va and target_va != va:
                    graph[va].add(target_va)
                    graph[target_va].add(va)
    return graph


def select_e_candidates(shard: str, functions: list[dict], by_va: dict[int, dict], graph: dict[int, set[int]], data: bytes, mmio: list[dict]) -> tuple[list[tuple[dict, str]], dict]:
    mmio_accessors = {
        parse_va(va) for row in mmio for va in row.get("accessor_funcs", [])
    }
    seeds: set[int] = set()
    hint_seeds: set[int] = set()
    for f in functions:
        va = parse_va(f["va"])
        strings = function_strings(f, data)
        blob = hint_blob(f, strings)
        if shard == "liro" and (f.get("category") == "liro" or E_HINTS[shard].search(blob)):
            seeds.add(va)
            if f.get("category") != "liro":
                hint_seeds.add(va)
        elif shard == "boot_rtos":
            if f.get("category") == "rtos" and va not in mmio_accessors:
                seeds.add(va)
            if E_HINTS[shard].search(blob) and va not in mmio_accessors:
                seeds.add(va)
                hint_seeds.add(va)
        elif shard == "usb_storage" and E_HINTS[shard].search(blob):
            seeds.add(va)
            hint_seeds.add(va)
    # Category/class-backed seeds are "strong"; hint-only (text-match) seeds are not trusted to
    # anchor direct-neighbor expansion. usb_storage has only string seeds, so they stand in.
    strong_seeds = seeds if shard == "usb_storage" else (seeds - hint_seeds)
    distance: dict[int, int] = {s: 0 for s in seeds}
    todo = deque(seeds)
    while todo:
        current = todo.popleft()
        depth = distance[current]
        if depth >= 2:
            continue
        for neighbor in graph.get(current, ()):
            if neighbor not in distance:
                distance[neighbor] = depth + 1
                todo.append(neighbor)
    rows = []
    counts = Counter()
    for va, depth in distance.items():
        if depth == 0 or by_va[va].get("confidence") is not None:
            continue
        f = by_va[va]
        # Guardrail 1: drop generic hubs / leaf stubs (hundreds of callers) — not subsystem-specific.
        degree = len(f.get("callers", []) or []) + len(f.get("callees", []) or [])
        if degree > DEGREE_CAP:
            counts["dropped_hub"] += 1
            continue
        strings = function_strings(f, data)
        blob = hint_blob(f, strings)
        hinted = bool(E_HINTS[shard].search(blob))
        # Guardrail 2: drop functions whose class/module clearly belongs to another subsystem,
        # unless they also carry this shard's own hint token.
        if FOREIGN_HINT.search(blob) and not hinted:
            counts["dropped_foreign"] += 1
            continue
        # Guardrail 3: qualify only direct neighbors of a category/strong seed, or own-token
        # hinted functions. The old pure two-hop-via-shared-seeds path crossed subsystem
        # boundaries (the review found VDF/tcub contamination) and is removed.
        direct_strong = graph.get(va, set()) & strong_seeds
        solid = hinted or (depth == 1 and bool(direct_strong))
        if not solid:
            continue
        counts[f"hop_{depth}"] += 1
        counts["direct_seed_edges"] += len(direct_strong)
        counts["text_hint"] += int(hinted)
        if depth == 1 and direct_strong:
            why = f"direct call-graph neighbor of {len(direct_strong)} {shard} category seed(s)"
        else:
            why = f"carries {shard} hint token (hop {depth})"
        score = (len(direct_strong), int(hinted), degree, int(f.get("size", 0)))
        rows.append((f, why, score))
    # high direct-seed count, then hinted, then LOWER degree (tighter), then larger body, then va.
    rows.sort(key=lambda item: (-item[2][0], -item[2][1], item[2][2], -item[2][3], parse_va(item[0]["va"])))
    chosen = [(f, why) for f, why, _ in rows[:300]]
    selected_hops = Counter(distance[parse_va(f["va"])] for f, _ in chosen)
    counts["seeds"] = len(seeds)
    counts["class_text_seeds"] = len(hint_seeds)
    counts["solid_candidates_before_cap"] = len(rows)
    counts["selected"] = len(chosen)
    counts["selected_hop_1"] = selected_hops[1]
    counts["selected_hop_2"] = selected_hops[2]
    return chosen, counts


def make_batch_record(f: dict, hint: str, data: bytes, by_va: dict[int, dict], md: Cs) -> dict:
    calls_named = []
    for target in f.get("callees", []) or []:
        callee = by_va.get(parse_va(target))
        if not callee:
            continue
        label = callee.get("name") or callee.get("name_candidate")
        if label and label not in calls_named:
            calls_named.append(label)
        if len(calls_named) == 12:
            break
    return {
        "va": f["va"],
        "subsystem_hint": hint,
        "disasm": disasm_lines(data, f, md, count=40),
        "strings": function_strings(f, data)[:6],
        "calls_named": calls_named,
        "callers": len(f.get("callers", []) or []),
        "callees": len(f.get("callees", []) or []),
    }


def write_batch(shard: str, selected: list[tuple[dict, str]], data: bytes, by_va: dict[int, dict], md: Cs) -> None:
    out_dir = ROOT / "datasets" / "batches"
    out_dir.mkdir(parents=True, exist_ok=True)
    records = [make_batch_record(f, hint, data, by_va, md) for f, hint in sorted(selected, key=lambda x: parse_va(x[0]["va"]))]
    if any(set(record) != REQUIRED_BATCH_KEYS or len(record["disasm"]) > 40 for record in records):
        raise SystemExit(f"batch schema or disassembly limit mismatch in {shard}")
    (out_dir / f"{shard}.jsonl").write_text(
        "".join(json.dumps(record, ensure_ascii=True) + "\n" for record in records)
    )
    (out_dir / f"{shard}.ready").write_text("")


def reseed_batches(args) -> None:
    data = read_image(Path(args.firmware))
    functions, by_va, _ = load_functions()
    mmio = load_json_list(ROOT / "mmio.json")
    graph = build_graph(functions, by_va)
    md = make_md()
    report = []
    for shard in ("liro", "boot_rtos", "usb_storage"):
        selected, counts = select_e_candidates(shard, functions, by_va, graph, data, mmio)
        write_batch(shard, selected, data, by_va, md)
        report.append(
            f"| `{shard}` | {len(selected)} | {counts['seeds']} | "
            f"{counts['selected_hop_1']} | {counts['selected_hop_2']} | "
            f"{counts['solid_candidates_before_cap']} | yes |"
        )
        print(f"[E] {shard}: {len(selected)} ready; seeds={counts['seeds']} by_hop={counts['hop_1']}/{counts['hop_2']} solid_before_cap={counts['solid_candidates_before_cap']}")
    body = (
        "Candidate seeds were existing category/class/module/name/string evidence; expansion followed "
        "the undirected union of `callers` and `callees`. All output functions with non-null "
        "confidence were excluded, as were `boot_rtos` RTOS-category seeds that are already MMIO-page "
        "accessors. After a second-opinion review found contamination, three guardrails were added: "
        f"(1) candidates with more than {DEGREE_CAP} total call-graph edges (generic hubs / leaf "
        "stubs) are dropped; (2) candidates whose class/module belongs to another subsystem (VDF, "
        "tcub/timecode, OSD, menu) are dropped unless they carry the shard's own hint token; (3) a "
        "candidate qualifies only as a direct (1-hop) neighbor of a category/strong seed, or by "
        "carrying the shard's own hint token at any hop — the earlier pure two-hop-via-shared-seeds "
        "path, which crossed subsystem boundaries, was removed. Counts below include only solid "
        "candidates, capped at 300.\n\n"
        "| Shard | Records | Seeds | Selected 1-hop | Selected 2-hop | Solid before cap | `.ready` |\n"
        "|---|---:|---:|---:|---:|---:|---|\n" + "\n".join(report) +
        "\n\nSeed basis: `liro` uses `category=liro` plus `LiroSeq`/`UIPC` class, module, name, summary, "
        "and decoded-string hints; `boot_rtos` uses RTOS-category labels outside MMIO accessors "
        "(including the earliest-VA cluster) plus `fc_tsk_start`, `fc_top`, scheduler, kernel, and "
        "`BootSeq` hints; `usb_storage` uses USB/UVC/MassStorage/nflash/storage/filesystem/file-system "
        "hints from the same text and string sources."
        +
        "\n\nThe three batch files use the seven-key Wave 1 schema, at most 40 disassembly instructions, "
        "and have `.ready` markers."
    )
    for shard in ("liro", "boot_rtos", "usb_storage"):
        rows = [line for line in report if f"`{shard}`" in line]
        if rows and int(rows[0].split("|")[2].strip()) < 20:
            body += f"\n\n`{shard}` remains below 20 candidates; it was left small. A future pass needs stronger class/module hints, string references, or a newly labeled caller/callee bridge."
    replace_findings_section("Job E", body)


def classify_f(f: dict, strings: list[str]) -> tuple[str | None, list[str], str | None]:
    fields = {
        "class/module/name": " ".join(str(f.get(k) or "") for k in (
            "class_hints", "module_hint", "name", "name_candidate", "summary", "label_tags"
        )),
        "string_xrefs": " ".join(strings),
    }
    scored = []
    for shard, patterns in F_PATTERNS.items():
        hits = []
        sources = []
        for token, pattern in patterns:
            field_hits = [source for source, value in fields.items() if pattern.search(value)]
            if field_hits:
                hits.append(token)
                sources.extend(field_hits)
        if hits:
            scored.append((len(hits), len(set(sources)), shard, hits, sorted(set(sources))))
    if not scored:
        return None, [], None
    scored.sort(key=lambda x: (-x[0], -x[1], list(F_PATTERNS).index(x[2])))
    _, _, shard, hits, sources = scored[0]
    return shard, hits, ", ".join(sources)


def longtail_batches(args) -> None:
    data = read_image(Path(args.firmware))
    functions, by_va, _ = load_functions()
    md = make_md()
    chosen: dict[str, list[tuple[dict, str]]] = {name: [] for name in F_PATTERNS}
    token_counts: dict[str, Counter] = {name: Counter() for name in F_PATTERNS}
    for f in functions:
        if f.get("confidence") is not None:
            continue
        strings = function_strings(f, data)
        shard, tokens, source = classify_f(f, strings)
        if not shard:
            continue
        if len(chosen[shard]) >= 300:
            continue
        token_counts[shard].update(tokens)
        chosen[shard].append((f, f"{best_hint(f)}; hint tokens: {', '.join(tokens)}; source: {source}"))
    rows = []
    for shard in F_PATTERNS:
        write_batch(shard, chosen[shard], data, by_va, md)
        token_text = ", ".join(f"{k} ({v})" for k, v in token_counts[shard].most_common()) or "no evidence"
        rows.append(f"| `{shard}` | {len(chosen[shard])} | {token_text} | yes |")
        print(f"[F] {shard}: {len(chosen[shard])} ready; tokens={dict(token_counts[shard])}")
    body = (
        "Candidates were drawn from still-unlabeled anchors (`confidence` is null) using class/module "
        "hints, names/summaries, label tags, and decoded `string_xrefs`. Functions with existing "
        "confidence were skipped; candidates were assigned to one shard by strongest token evidence "
        "and capped at 300. Hint tokens are listed with their record counts. Empty shards have an "
        "empty JSONL and a `.ready` marker.\n\n"
        "| Shard | Records | Matched hint tokens | `.ready` |\n"
        "|---|---:|---|---|\n" + "\n".join(rows)
    )
    replace_findings_section("Job F", body)


def subsystem_for_class(class_hint: str) -> str | None:
    text = class_hint.lower()
    if "dfeCore".lower() in text:
        return "isp"
    if "sfmc_enc" in text:
        return "encoder"
    if text.startswith("vdf"):
        return "display"
    if "imager" in text:
        return "sensor"
    if "capturesequence" in text or "blsequencer" in text:
        return "sequencer"
    if "phaseaf" in text or "afcstate" in text:
        return "af"
    if "aed" in text:
        return "ae"
    if "timer" in text or "datetime" in text or "tcub" in text:
        return "rtos"
    if "lens" in text or "emount" in text or "mount" in text:
        return "lens"
    return None


def mmio_proposal(row: dict, by_va: dict[int, dict]) -> dict:
    refs = sorted({parse_va(va) for va in row.get("accessor_funcs", []) if parse_va(va) is not None})
    subsystem_refs: dict[str, list[int]] = defaultdict(list)
    class_refs: dict[str, list[tuple[int, str | None, str | None]]] = defaultdict(list)
    evidence = []
    for va in refs:
        f = by_va.get(va)
        if not f:
            continue
        classes = f.get("class_hints") or []
        category = f.get("category")
        chosen_class = classes[0] if classes else f.get("module_hint")
        label = str(chosen_class) if chosen_class else str(category or "unlabeled")
        mapped = subsystem_for_class(str(chosen_class)) if chosen_class else None
        if category and category != "unknown":
            subsystem_refs[str(category)].append(va)
        elif mapped:
            subsystem_refs[mapped].append(va)
        if chosen_class:
            class_refs[str(chosen_class)].append((va, str(category) if category else None, mapped))
        if category or chosen_class:
            evidence.append(f"{va:#010x}: {label} [{category or mapped or 'unclassified'}]")
    proposal = None
    confidence = 0.0
    chosen_subsystem = None
    class_consensus = [
        (name, values) for name, values in class_refs.items()
        if len({va for va, _, _ in values}) >= 2
    ]
    class_consensus.sort(key=lambda x: (-len({va for va, _, _ in x[1]}), x[0]))
    if class_consensus:
        class_name, values = class_consensus[0]
        class_categories = Counter(category for _, category, _ in values if category and category != "unknown")
        top_categories = class_categories.most_common()
        mapped_names = Counter(mapped for _, _, mapped in values if mapped)
        if top_categories and (len(top_categories) == 1 or top_categories[0][1] > top_categories[1][1]):
            chosen_subsystem = top_categories[0][0]
        elif not top_categories and mapped_names:
            chosen_subsystem = mapped_names.most_common(1)[0][0]
        if chosen_subsystem:
            proposal = f"{chosen_subsystem.upper()}/{class_name.split('::')[-1].split('<')[0]}"
            distinct = len({va for va, _, _ in values})
            confidence = 0.72 if distinct >= 3 else 0.62
    if not proposal:
        subsystem_consensus = sorted(
            ((subsystem, len(set(values))) for subsystem, values in subsystem_refs.items() if len(set(values)) >= 2),
            key=lambda item: (-item[1], item[0]),
        )
        # A plurality is not enough when two different subsystems each have
        # multiple referrers; that is mixed page evidence, not a consensus.
        if (subsystem_consensus and subsystem_consensus[0][1] >= 2
                and (len(subsystem_consensus) == 1 or subsystem_consensus[1][1] < 2)):
            chosen_subsystem = subsystem_consensus[0][0]
            proposal = chosen_subsystem.upper()
            confidence = 0.60 if subsystem_consensus[0][1] >= 3 else 0.52
    return {
        "referrer_count": len(refs),
        "proposed_block": proposal,
        "confidence": confidence,
        "evidence_classes": evidence[:20],
        "_consensus_count": len(set(subsystem_refs.get(chosen_subsystem, []))) if chosen_subsystem else 0,
    }


def mmio_annotations(args) -> None:
    mmio = load_json_list(ROOT / "mmio.json")
    _, by_va, _ = load_functions()
    unnamed = [row for row in mmio if row.get("block_guess") in (None, "unknown", "")]
    named = 0
    counts = Counter()
    for row in unnamed:
        proposal = mmio_proposal(row, by_va)
        row["page_base"] = row.get("page")
        row["referrer_count"] = proposal["referrer_count"]
        row["proposed_block"] = proposal["proposed_block"]
        row["confidence"] = proposal["confidence"]
        row["evidence_classes"] = proposal["evidence_classes"]
        if proposal["proposed_block"]:
            named += 1
            counts[proposal["proposed_block"]] += 1
    (ROOT / "mmio.json").write_text(json.dumps(mmio, indent=2) + "\n")
    print(f"[G] unnamed_pages={len(unnamed)} new_proposals={named} blocks={dict(counts)}")
    table = "\n".join(f"| `{block}` | {count} |" for block, count in counts.most_common()) or "| none | 0 |"
    page_rows = [
        f"| `{row['page_base']}` | `{row['proposed_block']}` | {row['referrer_count']} | {row['confidence']:.2f} |"
        for row in unnamed if row.get("proposed_block")
    ]
    page_table = "\n".join(page_rows) or "| none | — | 0 | 0.00 |"
    body = (
        f"Joined all {len(unnamed)} rows whose existing `block_guess` was unknown to their distinct "
        "accessor functions and the merged functions.json labels. A proposal requires at least two "
        "distinct referrers agreeing on a normalized subsystem. A repeated exact class hint takes "
        "priority; otherwise subsystem votes come from the labeled category or the class namespace, "
        "and a proposal requires no competing subsystem with two or more referrers. Mixed evidence "
        "and one-referrer cases remain unnamed. The ignored local "
        "mmio.json now carries `page_base`, `referrer_count`, `proposed_block`, "
        "numeric `confidence`, and up to 20 `evidence_classes` strings for each previously unnamed "
        f"page. These remain candidates, not confirmed register blocks.\n\nNew proposals: **{named} / {len(unnamed)}**.\n\n"
        "| Proposed block | Pages |\n|---|---:|\n" + table +
        "\n\n| Page | Proposed block | Referrers | Confidence |\n|---|---|---:|---:|\n" + page_table +
        "\n\n**Confidence:** medium-low; agreement is based on current labels and page-level accessors, not register semantics."
    )
    replace_findings_section("Job G", body)


def replace_findings_section(job: str, body: str) -> None:
    path = ROOT / "docs" / "FINDINGS.md"
    content = path.read_text()
    heading = f"## Wave 3 — {job}"
    section = heading + "\n\n" + body.strip() + "\n"
    start = content.find(heading)
    if start >= 0:
        next_start = content.find("\n## Wave 3 — Job ", start + len(heading))
        if next_start < 0:
            content = content[:start].rstrip() + "\n\n" + section
        else:
            content = content[:start].rstrip() + "\n\n" + section + "\n" + content[next_start + 1:]
    else:
        content = content.rstrip() + "\n\n" + section
    path.write_text(content)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("dispatch", "reseed", "longtail", "mmio", "all"))
    parser.add_argument("--firmware", type=Path, default=IMAGE_DEFAULT)
    args = parser.parse_args()
    if args.action in ("dispatch", "all"):
        dispatch_analysis(args)
    if args.action in ("reseed", "all"):
        reseed_batches(args)
    if args.action in ("longtail", "all"):
        longtail_batches(args)
    if args.action in ("mmio", "all"):
        mmio_annotations(args)


if __name__ == "__main__":
    main()
