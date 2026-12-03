#!/usr/bin/env python3
"""Reproduce Wave 4 static lever scans and command-table label attribution.

The firmware is read-only and hash-pinned. Generated JSON stays under
research/deep_analysis and is ignored by Git.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import struct
from collections import Counter, defaultdict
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
from capstone.arm_const import ARM_REG_PC, ARM_REG_SP

BASE = 0x635C6000
SIZE = 18_449_784
SHA256 = "e1b0f84e8323005a34b43de6dd0083fca712d2c654f0d9716512e0a54631bbe7"
ROOT = Path(__file__).resolve().parents[1]
IMAGE_DEFAULT = (
    Path.home()
    / "a7iii/fw_unpacked/firmware.tar_unpacked/0700_part_image"
    / "dev/nflasha3_unpacked/av-cam.bin"
)
ATTRIBUTED_OUT = ROOT / "command_table_attributed.json"
CALLBACK_OFFSETS = (0, 4, 8)

DURATION_VALUES = {
    1800, 1799, 1740, 3600, 54000, 43200, 45000, 108000,
}
FILE_SIZE_VALUES = {
    0xFFFFFFFF, 0xFFFFFFFE, 0x80000000, 0x7FFFFFFF,
    0x40000000, 0x3FFFFFFF, 0x20000000, 0x10000000,
}
TARGET_VALUES = DURATION_VALUES | FILE_SIZE_VALUES

THERMAL_RE = re.compile(
    r"thermal|temperature|overheat|imager.?temp|sensor.?temp|heat.?reduction",
    re.I,
)
RECORD_RE = re.compile(
    r"movie|record(?:ing)?(?:\b|[_ -])|rec[_ -]|xavc|clip|duration|auto.?stop|"
    r"file.?size|time.?limit",
    re.I,
)
MENU_RE = re.compile(r"\b(menu|mode|resolution|frame.?rate|format)\b", re.I)


def parse_va(value: str | int | None) -> int | None:
    if value is None:
        return None
    return int(value, 0) if isinstance(value, str) else int(value)


def hx(value: int | None) -> str | None:
    return f"0x{value:08x}" if value is not None else None


def read_image(path: Path) -> bytes:
    data = path.expanduser().read_bytes()
    digest = hashlib.sha256(data).hexdigest()
    if len(data) != SIZE or digest != SHA256:
        raise SystemExit(
            f"firmware pin mismatch: size={len(data)} sha256={digest}; "
            f"expected size={SIZE} sha256={SHA256}"
        )
    print(
        f"[firmware] {path.expanduser()} size={len(data)} sha256={digest}",
        flush=True,
    )
    return data


def load_list(path: Path) -> list[dict]:
    value = json.loads(path.read_text())
    if not isinstance(value, list):
        raise SystemExit(f"expected a JSON list in {path}")
    return value


def load_functions() -> tuple[list[dict], dict[int, dict]]:
    functions = load_list(ROOT / "functions.json")
    return functions, {int(f["va"], 0): f for f in functions}


def word_at(data: bytes, va: int) -> int | None:
    offset = va - BASE
    if offset < 0 or offset > len(data) - 4:
        return None
    return struct.unpack_from("<I", data, offset)[0]


def insn_bytes(data: bytes, insn) -> str:
    offset = insn.address - BASE
    return data[offset : offset + insn.size].hex(" ")


def insn_record(data: bytes, insn) -> dict:
    return {
        "va": hx(insn.address),
        "bytes": insn_bytes(data, insn),
        "mnemonic": insn.mnemonic,
        "op_str": insn.op_str,
    }


def ascii_strings(data: bytes) -> list[tuple[int, str]]:
    """Return printable ASCII runs with an address, bounded to realistic C strings."""
    result = []
    i = 0
    while i < len(data):
        if not 0x20 <= data[i] <= 0x7E:
            i += 1
            continue
        start = i
        while i < len(data) and 0x20 <= data[i] <= 0x7E:
            i += 1
        if 4 <= i - start <= 2048:
            result.append((BASE + start, data[start:i].decode("ascii", "replace")))
    return result


def make_disassembler() -> Cs:
    md = Cs(CS_ARCH_ARM, CS_MODE_THUMB | CS_MODE_LITTLE_ENDIAN)
    md.detail = True
    return md


def function_insns(data: bytes, md: Cs, function: dict):
    va = parse_va(function["va"])
    size = int(function.get("size", 0))
    offset = va - BASE
    if va is None or offset < 0 or size <= 0 or offset >= len(data):
        return []
    size = min(size, len(data) - offset)
    return list(md.disasm(data[offset : offset + size], va))


def string_kind(text: str) -> list[str]:
    kinds = []
    if THERMAL_RE.search(text):
        kinds.append("thermal")
    if RECORD_RE.search(text):
        kinds.append("recording")
    if MENU_RE.search(text):
        kinds.append("menu_mode")
    return kinds


def metadata_text(function: dict) -> str:
    values = []
    for key in (
        "name", "name_candidate", "summary", "category", "class_hints",
        "module_hint", "tag_hint", "label_tags",
    ):
        value = function.get(key)
        if value:
            values.append(str(value))
    return " ".join(values)


def capstone_operand_constant(op, md: Cs, registers: dict[str, tuple[int, str]]):
    if op.type == CS_OP_IMM:
        return (int(op.imm) & 0xFFFFFFFF, "immediate")
    if op.type == CS_OP_REG:
        return registers.get(md.reg_name(op.reg))
    return None


def set_destination_constant(insn, md: Cs, data: bytes, registers: dict[str, tuple[int, str]]) -> None:
    """Track simple straight-line constants only; branches/calls clear the state."""
    if not insn.operands or insn.operands[0].type != CS_OP_REG:
        return
    dest = md.reg_name(insn.operands[0].reg)
    mnemonic = insn.mnemonic.split(".")[0]
    ops = insn.operands
    value: int | None = None
    origin = hx(insn.address) or ""

    if mnemonic in ("ldr", "ldrb", "ldrh") and len(ops) >= 2 and ops[1].type == CS_OP_MEM:
        mem = ops[1].mem
        if mem.base == ARM_REG_PC and mnemonic == "ldr":
            literal_va = ((insn.address + 4) & ~3) + int(mem.disp)
            value = word_at(data, literal_va)
            origin = f"literal@{hx(literal_va)}"
    elif mnemonic == "adr" and len(ops) >= 2 and ops[1].type == CS_OP_IMM:
        value = int(ops[1].imm) & 0xFFFFFFFF
        origin = f"adr@{hx(insn.address)}"
    elif mnemonic == "movw" and len(ops) >= 2 and ops[1].type == CS_OP_IMM:
        value = int(ops[1].imm) & 0xFFFF
        origin = f"movw@{hx(insn.address)}"
    elif mnemonic == "movt" and len(ops) >= 2 and ops[1].type == CS_OP_IMM:
        low = registers.get(dest, (0, ""))[0] & 0xFFFF
        value = low | ((int(ops[1].imm) & 0xFFFF) << 16)
        origin = f"movt@{hx(insn.address)}"
    elif mnemonic in ("mov", "movs") and len(ops) >= 2:
        source = capstone_operand_constant(ops[1], md, registers)
        if source is not None:
            value, source_origin = source
            origin = f"{source_origin}->{hx(insn.address)}"
    elif mnemonic in ("add", "adds", "sub", "subs"):
        if len(ops) >= 3 and ops[1].type == CS_OP_REG:
            left = registers.get(md.reg_name(ops[1].reg))
            right = capstone_operand_constant(ops[2], md, registers)
            if left is not None and right is not None:
                value = (
                    left[0] + right[0] if mnemonic.startswith("add")
                    else left[0] - right[0]
                ) & 0xFFFFFFFF
                origin = f"{left[1]}+/-{right[1]}@{hx(insn.address)}"
        elif len(ops) == 2 and ops[1].type == CS_OP_IMM and dest in registers:
            old, old_origin = registers[dest]
            value = (
                old + int(ops[1].imm) if mnemonic.startswith("add")
                else old - int(ops[1].imm)
            ) & 0xFFFFFFFF
            origin = f"{old_origin}+/-imm@{hx(insn.address)}"

    if value is None:
        registers.pop(dest, None)
    else:
        registers[dest] = (value & 0xFFFFFFFF, origin)


def branch_record(data: bytes, insns: list, index: int) -> dict | None:
    for branch in insns[index + 1 : index + 4]:
        if branch.mnemonic == "it" or branch.mnemonic.startswith("ite") or branch.mnemonic.startswith("itt"):
            continue
        mnemonic = branch.mnemonic.split(".")[0]
        if mnemonic.startswith("b") and mnemonic not in ("bic", "bkpt", "bl", "blx") and branch.operands:
            target = None
            if branch.operands[0].type == CS_OP_IMM:
                target = int(branch.operands[0].imm) & ~1
            return {
                **insn_record(data, branch),
                "target_va": hx(target),
                "fallthrough_va": hx(branch.address + branch.size),
            }
        break
    return None


def event_counter_audit(data: bytes, functions: list[dict]) -> dict:
    """Record the bytes around the unlabelled 0x340/0x341 counter gates."""
    md = make_disassembler()
    by_va = {parse_va(function["va"]): function for function in functions}
    cache: dict[int, list] = {}

    def get_insns(function_va: int) -> list:
        if function_va not in cache:
            function = by_va.get(function_va)
            cache[function_va] = function_insns(data, md, function) if function else []
        return cache[function_va]

    def instruction(function_va: int, address: int) -> dict | None:
        return next(
            (insn_record(data, insn) for insn in get_insns(function_va) if insn.address == address),
            None,
        )

    def branch_after(function_va: int, address: int) -> dict | None:
        insns = get_insns(function_va)
        index = next((i for i, insn in enumerate(insns) if insn.address == address), None)
        return branch_record(data, insns, index) if index is not None else None

    main_va = 0x63B61618
    caller_va = 0x63B591C0
    outer_va = 0x63BB7098
    sibling_va = 0x63B5EA64
    exit_va = 0x63B617F4
    exit_offset = exit_va - BASE
    exit_insns = list(md.disasm(data[exit_offset : exit_offset + 4], exit_va))
    exit_record = insn_record(data, exit_insns[0]) if exit_insns else None
    main_function = by_va.get(main_va, {})
    sibling_function = by_va.get(sibling_va, {})

    return {
        "primary_0x340_gate": {
            "function_va": hx(main_va),
            "function_size": main_function.get("size"),
            "function_label": main_function.get("name") or main_function.get("name_candidate"),
            "call_chain": {
                "outer_call": instruction(outer_va, 0x63BB7178),
                "state_byte_compare": instruction(caller_va, 0x63B591D6),
                "skip_if_not_one": instruction(caller_va, 0x63B591DA),
                "handler_call": instruction(caller_va, 0x63B591E0),
            },
            "event_id_compare": instruction(main_va, 0x63B61668),
            "event_id_match_branch": branch_after(main_va, 0x63B61668),
            "counter_increment": [
                instruction(main_va, address)
                for address in (0x63B6167A, 0x63B6167E, 0x63B61680)
            ],
            "threshold_load": instruction(main_va, 0x63B616C4),
            "threshold_compare": instruction(main_va, 0x63B616C8),
            "threshold_branch": branch_after(main_va, 0x63B616C8),
            "branch_target_instruction_outside_mapped_extent": exit_record,
            "guards_before_threshold": [
                instruction(main_va, address)
                for address in (
                    0x63B616AC, 0x63B616AE, 0x63B616B0, 0x63B616B2,
                    0x63B616B4, 0x63B616B6, 0x63B616BA, 0x63B616BC,
                    0x63B616BE, 0x63B616C2,
                )
            ],
            "fallthrough_flag_writes": [
                instruction(main_va, address)
                for address in (0x63B616D2, 0x63B616D4, 0x63B616D8)
            ],
            "counter_reset": instruction(main_va, 0x63B6177A),
            "semantic_limit": (
                "Bytes show a halfword event counter and flag transition; no code/string/map path "
                "ties these flags to movie auto-stop."
            ),
        },
        "sibling_0x341_gate": {
            "function_va": hx(sibling_va),
            "function_size": sibling_function.get("size"),
            "function_label": sibling_function.get("name") or sibling_function.get("name_candidate"),
            "event_id_constant": instruction(sibling_va, 0x63B5EAEE),
            "event_id_compare": instruction(sibling_va, 0x63B5EAF6),
            "counter_increment": [
                instruction(sibling_va, address)
                for address in (0x63B5ED4C, 0x63B5ED50, 0x63B5ED56)
            ],
            "counter_enabled_check": instruction(sibling_va, 0x63B5ED5A),
            "threshold_compare": instruction(sibling_va, 0x63B5ED5C),
            "threshold_branch": branch_after(sibling_va, 0x63B5ED5C),
            "over_threshold_path": [
                instruction(sibling_va, address)
                for address in (0x63B5ED62, 0x63B5ED64, 0x63B5ED68, 0x63B5ED6E)
            ],
            "semantic_limit": "A separate unlabelled event counter; no movie-stop link is established.",
        },
    }


def analyze_levers(data: bytes, functions: list[dict]) -> dict:
    md = make_disassembler()
    all_strings = ascii_strings(data)
    interesting = {
        va: text for va, text in all_strings if string_kind(text)
    }
    dispatch_rows = load_list(ROOT / "dispatch.json")
    mmio_rows = load_list(ROOT / "mmio.json")

    def dispatch_owner(location: int) -> str | None:
        for row in dispatch_rows:
            start = parse_va(row.get("table_va"))
            end = start + int(row.get("entries", 0)) * 4 if start is not None else 0
            if start is not None and start <= location < end:
                return row["table_va"]
        return None
    by_string_functions: dict[int, dict] = {}
    raw_pointer_refs: dict[int, list[int]] = defaultdict(list)
    compare_hits = []
    signal_functions = []
    compare_counts = Counter()
    offset_5f6_function_users: set[int] = set()

    # Preserve pointer-table evidence as a separate layer from instruction xrefs.
    # Many C++/RTOS strings sit in metadata arrays and a data pointer alone does
    # not prove that executable code consumes that entry.
    for offset in range(0, len(data) - 3, 4):
        value = struct.unpack_from("<I", data, offset)[0]
        if value in interesting:
            raw_pointer_refs[value].append(BASE + offset)

    for function in functions:
        insns = function_insns(data, md, function)
        if not insns:
            continue
        registers: dict[str, tuple[int, str]] = {}
        refs: dict[int, dict] = {}
        compares = []

        for index, insn in enumerate(insns):
            mnemonic = insn.mnemonic.split(".")[0]
            if any(
                op.type == CS_OP_MEM
                and int(op.mem.disp) == 0x5F6
                and op.mem.base not in (ARM_REG_PC, ARM_REG_SP)
                for op in insn.operands
            ):
                offset_5f6_function_users.add(parse_va(function["va"]))
            if mnemonic in ("cmp", "cmn") and len(insn.operands) >= 2:
                operands = [capstone_operand_constant(op, md, registers) for op in insn.operands[:2]]
                candidates = [value for value in operands if value is not None and value[0] in TARGET_VALUES]
                compare_counts[mnemonic] += 1
                for value, origin in candidates:
                    item = {
                        "function_va": function["va"],
                        "function_size": function.get("size"),
                        "compare": insn_record(data, insn),
                        "value": hx(value),
                        "value_source": origin,
                        "branch": branch_record(data, insns, index),
                    }
                    compare_hits.append(item)
                    compares.append(item)

            # Record references to relevant strings loaded through a PC literal or ADR.
            if mnemonic == "ldr" and len(insn.operands) >= 2 and insn.operands[1].type == CS_OP_MEM:
                mem = insn.operands[1].mem
                if mem.base == ARM_REG_PC:
                    literal_va = ((insn.address + 4) & ~3) + int(mem.disp)
                    pointer = word_at(data, literal_va)
                    if pointer in interesting:
                        refs[pointer] = insn_record(data, insn)
            elif mnemonic == "adr" and len(insn.operands) >= 2 and insn.operands[1].type == CS_OP_IMM:
                pointer = int(insn.operands[1].imm) & 0xFFFFFFFF
                if pointer in interesting:
                    refs[pointer] = insn_record(data, insn)

            # Include map-provided string xrefs, then maintain only a conservative
            # straight-line constant set for literal/movw/movt-fed register compares.
            if mnemonic.startswith("b") and mnemonic not in ("bic", "bkpt", "bl", "blx"):
                registers.clear()
            elif mnemonic in ("bl", "blx"):
                for reg in ("r0", "r1", "r2", "r3", "r12"):
                    registers.pop(reg, None)
            else:
                set_destination_constant(insn, md, data, registers)
                if insn.operands and insn.operands[0].type == CS_OP_REG:
                    value = registers.get(md.reg_name(insn.operands[0].reg))
                    if value is not None and value[0] in interesting:
                        refs[value[0]] = {
                            **insn_record(data, insn),
                            "source": value[1],
                        }

        for ref in function.get("string_xrefs", []) or []:
            target = parse_va(ref)
            if target is None:
                continue
            text = None
            offset = target - BASE
            if 0 <= offset < len(data):
                end = data.find(b"\0", offset, min(len(data), offset + 512))
                if end > offset:
                    try:
                        candidate = data[offset:end].decode("ascii")
                        if all(0x20 <= ord(char) <= 0x7E or char in "\t\r\n" for char in candidate):
                            text = candidate
                    except UnicodeDecodeError:
                        pass
            if text and string_kind(text):
                refs.setdefault(target, {"va": hx(target), "source": "functions.json string_xrefs"})

        typed_refs = []
        for va, ref in sorted(refs.items()):
            text = interesting.get(va)
            if text is None:
                offset = va - BASE
                end = data.find(b"\0", offset, min(len(data), offset + 512))
                text = data[offset:end].decode("ascii", "replace") if end > offset else ""
            typed_refs.append({"string_va": hx(va), "text": text, "kinds": string_kind(text), "xref": ref})
        if typed_refs:
            fcopy = {
                "function_va": function["va"],
                "name": function.get("name") or function.get("name_candidate"),
                "category": function.get("category"),
                "class_hints": function.get("class_hints"),
                "module_hint": function.get("module_hint"),
                "function_context": metadata_text(function),
                "string_refs": typed_refs,
                "constant_compares": compares,
            }
            signal_functions.append(fcopy)
            for ref in typed_refs:
                by_string_functions.setdefault(parse_va(ref["string_va"]), fcopy)

    # Keep all matching functions for review, sorted to put direct thermal and
    # recording evidence first. No symbol name is treated as proof by itself.
    signal_functions.sort(
        key=lambda f: (
            -sum("thermal" in kind for r in f["string_refs"] for kind in r["kinds"]),
            -sum("recording" in kind for r in f["string_refs"] for kind in r["kinds"]),
            parse_va(f["function_va"]) or 0,
        )
    )
    compare_hits.sort(key=lambda h: (parse_va(h["function_va"]) or 0, parse_va(h["compare"]["va"]) or 0))

    # Relevant constants embedded in the image help distinguish an absent compare
    # from a value that is assembled from multiple instructions.
    literal_counts = Counter()
    for offset in range(0, len(data) - 3, 4):
        value = struct.unpack_from("<I", data, offset)[0]
        if value in TARGET_VALUES:
            literal_counts[value] += 1

    string_pointer_hits = []
    for va, text in sorted(interesting.items()):
        kinds = string_kind(text)
        if not any(kind in ("thermal", "recording") for kind in kinds):
            continue
        locations = raw_pointer_refs.get(va, [])
        if locations:
            string_pointer_hits.append(
                {
                    "string_va": hx(va),
                    "text": text,
                    "kinds": kinds,
                    "pointer_words": [
                        {
                            "va": hx(location),
                            "dispatch_table_va": dispatch_owner(location),
                        }
                        for location in locations
                    ],
                }
            )

    state_table = next(
        (row for row in dispatch_rows if parse_va(row.get("table_va")) == 0x646D719C),
        None,
    )
    thermal_mmio = []
    thermal_mmio_re = re.compile(r"thermal|temperature|overheat|imager.?temp|sensor.?temp", re.I)
    for row in mmio_rows:
        evidence = " ".join(
            str(row.get(key) or "")
            for key in (
                "block_guess", "proposed_block", "tag_hints", "module_hints", "class_hints",
                "correlation_evidence", "evidence_classes",
            )
        )
        if thermal_mmio_re.search(evidence):
            thermal_mmio.append(
                {
                    "page": row.get("page_base", row.get("page")),
                    "block_guess": row.get("block_guess"),
                    "proposed_block": row.get("proposed_block"),
                    "referrer_count": row.get("referrer_count", row.get("hits")),
                    "evidence": evidence[:500],
                }
            )

    return {
        "image_base": hx(BASE),
        "functions_scanned": len(functions),
        "dispatch_rows_scanned": len(dispatch_rows),
        "mmio_pages_scanned": len(mmio_rows),
        "recording_state_table": state_table,
        "thermal_mmio_candidates": thermal_mmio,
        "offset_0x5f6_function_users": [hx(va) for va in sorted(offset_5f6_function_users)],
        "event_counter_audit": event_counter_audit(data, functions),
        "matching_ascii_strings": len(interesting),
        "string_reference_functions": len(signal_functions),
        "raw_string_pointer_hits": string_pointer_hits,
        "target_compare_count": len(compare_hits),
        "embedded_target_word_counts": {hx(k): v for k, v in sorted(literal_counts.items())},
        "compare_hits": compare_hits,
        "signal_functions": signal_functions,
    }


def class_hint(function: dict | None) -> str | None:
    if not function:
        return None
    hints = function.get("class_hints")
    if isinstance(hints, list):
        values = [str(v) for v in hints if v]
        if values:
            return "; ".join(values)
    elif hints:
        return str(hints)
    module = function.get("module_hint")
    return str(module) if module else None


def slot_identity(record: dict) -> tuple[str | None, str | None]:
    return record.get("category"), record.get("class_hint")


def attribute_command_table() -> tuple[list[dict], list[dict], dict]:
    functions, by_va = load_functions()
    commands = load_list(ROOT / "command_table.json")
    if len(commands) != 3456:
        raise SystemExit(f"expected 3,456 command-table slots, found {len(commands)}")
    output = []
    for expected_slot, entry in enumerate(commands):
        slot = int(entry["slot_index"])
        if slot != expected_slot:
            raise SystemExit(f"non-contiguous slot index at record {expected_slot}: {slot}")
        handler_va = parse_va(entry.get("handler_va"))
        function = by_va.get(handler_va)
        row = slot // 3
        callback_position = slot % 3
        output.append(
            {
                "slot_index": slot,
                "row": row,
                "callback_position": callback_position,
                "callback_offset": f"+0x{CALLBACK_OFFSETS[callback_position]:x}",
                "handler_va": hx(handler_va),
                "handler_name": (function.get("name") or function.get("name_candidate")) if function else None,
                "category": function.get("category") if function else None,
                "class_hint": class_hint(function),
            }
        )

    row_records = []
    for row in range(len(output) // 3):
        slots = output[row * 3 : row * 3 + 3]
        signatures = sorted({slot_identity(record) for record in slots if any(slot_identity(record))})
        signature = signatures[0] if len(signatures) == 1 else None
        if len(signatures) > 1:
            signature = ("mixed", "mixed")
        row_records.append(
            {
                "row": row,
                "consumer_group": row // 36,
                "local_row": row % 36,
                "category": signature[0] if signature else None,
                "class_hint": signature[1] if signature else None,
                "resolved_slot_count": sum(parse_va(x["handler_va"]) in by_va for x in slots),
                "slots": [x["slot_index"] for x in slots],
            }
        )

    clusters = []
    for record in row_records:
        key = (record["category"], record["class_hint"])
        if clusters and clusters[-1]["_key"] == key and clusters[-1]["row_end"] + 1 == record["row"]:
            clusters[-1]["row_end"] = record["row"]
            clusters[-1]["row_count"] += 1
            clusters[-1]["resolved_slots"] += record["resolved_slot_count"]
        else:
            clusters.append(
                {
                    "row_start": record["row"],
                    "row_end": record["row"],
                    "row_count": 1,
                    "category": record["category"],
                    "class_hint": record["class_hint"],
                    "resolved_slots": record["resolved_slot_count"],
                    "_key": key,
                }
            )
    for cluster in clusters:
        cluster.pop("_key", None)

    unattributed = [
        r["row"]
        for r in row_records
        if r["category"] is None and r["class_hint"] is None
    ]
    unattributed_ranges = []
    for row in unattributed:
        if unattributed_ranges and unattributed_ranges[-1]["row_end"] + 1 == row:
            unattributed_ranges[-1]["row_end"] = row
            unattributed_ranges[-1]["row_count"] += 1
        else:
            unattributed_ranges.append(
                {"row_start": row, "row_end": row, "row_count": 1}
            )

    mapped_targets = {
        parse_va(record["handler_va"])
        for record in output
        if parse_va(record["handler_va"]) in by_va
    }
    mapped_callback_counts = Counter(
        record["callback_offset"]
        for record in output
        if parse_va(record["handler_va"]) in by_va
    )
    summary = {
        "slots": len(output),
        "rows": len(row_records),
        "mapped_handler_functions": len(mapped_targets),
        "mapped_handler_slots": sum(parse_va(x["handler_va"]) in by_va for x in output),
        "unmapped_handler_slots": sum(parse_va(x["handler_va"]) not in by_va for x in output),
        "labeled_handler_slots": sum(bool(x["handler_name"] or x["category"] or x["class_hint"]) for x in output),
        "mapped_callback_position_counts": {
            f"+0x{offset:x}": mapped_callback_counts.get(f"+0x{offset:x}", 0)
            for offset in CALLBACK_OFFSETS
        },
        "unattributed_row_ranges": unattributed_ranges,
        "clusters": clusters,
        "groups": [
            {
                "consumer_group": group,
                "row_start": group * 36,
                "row_end": group * 36 + 35,
                "resolved_slots": sum(r["resolved_slot_count"] for r in row_records[group * 36 : group * 36 + 36]),
            }
            for group in range(32)
        ],
    }
    return output, row_records, summary


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--firmware", type=Path, default=IMAGE_DEFAULT)
    parser.add_argument("--job-h", action="store_true", help="scan duration, file-size, thermal, and mode evidence")
    parser.add_argument("--job-i", action="store_true", help="write ignored command_table_attributed.json")
    args = parser.parse_args()
    if not args.job_h and not args.job_i:
        parser.error("choose --job-h and/or --job-i")

    data = read_image(args.firmware)
    if args.job_h:
        functions, _ = load_functions()
        report = analyze_levers(data, functions)
        print(json.dumps(report, indent=2))
    if args.job_i:
        output, rows, summary = attribute_command_table()
        payload = {"slots": output, "rows": rows, "summary": summary}
        ATTRIBUTED_OUT.write_text(json.dumps(payload, indent=2) + "\n")
        print(json.dumps({"output": str(ATTRIBUTED_OUT), **summary}, indent=2))


if __name__ == "__main__":
    main()
