#!/usr/bin/env python3
"""Build the targeted Wave 2 dispatch annotation and remaining label batches.

This script consumes the pinned local av-cam.bin plus the existing Wave 1 maps.
It does not regenerate functions.json, dispatch.json wholesale, or mmio.json.
"""
from __future__ import annotations

import argparse
import bisect
import hashlib
import json
import re
import struct
from collections import Counter
from pathlib import Path

from capstone import Cs, CS_ARCH_ARM, CS_MODE_THUMB, CS_MODE_LITTLE_ENDIAN, CS_OP_IMM, CS_OP_MEM
from capstone.arm_const import ARM_REG_PC

BASE = 0x635C6000
EXPECTED_SIZE = 18_449_784
EXPECTED_SHA256 = "e1b0f84e8323005a34b43de6dd0083fca712d2c654f0d9716512e0a54631bbe7"
ROOT = Path(__file__).resolve().parents[1]
IMAGE_DEFAULT = (Path.home() / "a7iii/fw_unpacked/firmware.tar_unpacked/0700_part_image"
                 / "dev/nflasha3_unpacked/av-cam.bin")
TARGET_TABLE = 0x646D719C

SHARDS = ("liro", "boot_rtos", "display", "af_ae_awb", "usb_storage", "power_clock")
DIRECT_PATTERNS = {
    "liro": re.compile(r"LiroSeq|UIPC|Uipc|InterRtos|InterRTOS"),
    "boot_rtos": re.compile(r"ORIL|fc_tsk_start|fc_top|Scheduler|scheduler|RTOS|Rtos|Kernel|kernel|Task"),
    "display": re.compile(r"VDF::Vdf(Display|Input)|VDF::Hdmi|VDF::Cec|Display|EVF|LCD|Hdmi|HDMI|Cec"),
    "af_ae_awb": re.compile(
        r"Camera::FC::aed::|Camera::Minna::Aed::|Camera::LC::MarioAfcState|"
        r"Camera::LC::PhaseAF::|AutoFocus|AutoExposure|WhiteBalance|AWB"),
    "usb_storage": re.compile(r"USB|Usb|Nflash|NFlash|Storage|FileSystem|filesystem|FatFs|Flash"),
    "power_clock": re.compile(
        r"DateTime|Datetime|DateTC|TimerManager|TCRun|RegeneHandler|"
        r"PowerManager|PowerMgr|ClockManager|ClockMgr|Battery|RTC"),
}
MMIO_SHARDS = {
    "0x50000000": ("display", "VDF::VdfInputReleasePinAndMem"),
    "0x4018c000": ("display", "VDF::VdfInputCmdSetFrameFrequency"),
    "0xfff00000": ("display", "VDF display output classes"),
    "0xf1000000": ("power_clock", "tcub timer and regene classes"),
    "0xfffff000": ("power_clock", "Camera::Minna::TimerManager"),
}


def hx(value: int) -> str:
    return f"0x{value:08x}"


def read_image(image: Path) -> bytes:
    data = image.expanduser().read_bytes()
    digest = hashlib.sha256(data).hexdigest()
    if len(data) != EXPECTED_SIZE or digest != EXPECTED_SHA256:
        raise SystemExit(
            f"firmware pin mismatch: size={len(data)} sha256={digest}; "
            f"expected size={EXPECTED_SIZE} sha256={EXPECTED_SHA256}"
        )
    print(f"[image] {image.expanduser()} size={len(data)} sha256={digest}")
    return data


def load_list(path: Path) -> list[dict]:
    value = json.loads(path.read_text())
    if not isinstance(value, list):
        raise SystemExit(f"expected a JSON list in {path}")
    return value


def c_string(data: bytes, va: int, limit: int = 256) -> str | None:
    off = va - BASE
    if off < 0 or off >= len(data):
        return None
    end = data.find(b"\0", off, min(len(data), off + limit))
    if end < off + 4:
        return None
    raw = data[off:end]
    if any((b < 0x20 and b not in (9, 10, 13)) or b > 0x7E for b in raw):
        return None
    return raw.decode("ascii")


def word_at(data: bytes, va: int) -> int | None:
    off = va - BASE
    if off < 0 or off > len(data) - 4:
        return None
    return struct.unpack_from("<I", data, off)[0]


def function_index(functions: list[dict]):
    by_va = {int(f["va"], 0): f for f in functions}
    starts = sorted(by_va)

    def containing(va: int) -> dict | None:
        i = bisect.bisect_right(starts, va) - 1
        if i < 0:
            return None
        f = by_va[starts[i]]
        return f if va < starts[i] + int(f["size"]) else None

    return by_va, starts, containing


def make_disassembler():
    md = Cs(CS_ARCH_ARM, CS_MODE_THUMB | CS_MODE_LITTLE_ENDIAN)
    md.detail = True
    return md


def disassemble_at(md, data: bytes, va: int, count: int = 2):
    off = va - BASE
    if off < 0 or off >= len(data):
        return []
    return list(md.disasm(data[off:min(len(data), off + 24)], va, count=count))


def dispatch(args) -> None:
    data = read_image(Path(args.firmware))
    functions = load_list(ROOT / "functions.json")
    dispatch_path = ROOT / "dispatch.json"
    tables = load_list(dispatch_path)
    row = next((x for x in tables if int(x["table_va"], 0) == TARGET_TABLE), None)
    if row is None or int(row["entries"]) != 3457:
        raise SystemExit("the pinned Wave 1 dispatch row at 0x646d719c was not found as expected")

    by_va, starts, containing = function_index(functions)
    md = make_disassembler()
    end = BASE + len(data)
    values = [word_at(data, TARGET_TABLE + i * 4) for i in range(3457)]
    if any(v is None for v in values):
        raise SystemExit("dispatch run extends beyond the pinned firmware image")
    if len(set(values[:3456])) != 3456:
        raise SystemExit("the first 3,456 dispatch pointers are not unique")

    handler_entries = []
    styles = Counter()
    entry_resolutions = Counter()
    branch_resolutions = Counter()
    branch_targets = Counter()
    for index, raw in enumerate(values):
        assert raw is not None
        va = raw & ~1
        text_at_raw = c_string(data, raw)
        text_at_aligned = c_string(data, va)
        if index == 3456 and text_at_raw:
            handler_entries.append({
                "index": index,
                "entry_va": hx(TARGET_TABLE + index * 4),
                "raw_pointer": hx(raw),
                "resolution": "trailing_data_string",
                "string_va": hx(raw),
                "string": text_at_raw,
            })
            styles["trailing_data_string"] += 1
            continue
        if not (raw & 1) or not (BASE <= va < end):
            raise SystemExit(f"unexpected non-code pointer at table index {index}: {raw:#x}")

        f = by_va.get(va)
        contained = f or containing(va)
        insns = disassemble_at(md, data, va, count=2)
        first = insns[0] if insns else None
        branch = None
        if first and first.mnemonic in ("b", "b.w") and first.operands and first.operands[0].type == CS_OP_IMM:
            branch = first.operands[0].imm & ~1
            branch_targets[hx(branch)] += 1
            style = "branch_thunk"
        elif (len(insns) >= 2 and insns[0].mnemonic in ("movs", "mov")
              and insns[0].op_str.replace(" ", "") == "r0,#1"
              and insns[1].mnemonic == "bx" and insns[1].op_str.strip() == "lr"):
            style = "success_leaf_stub"
        else:
            style = "other_entry"
        styles[style] += 1
        if style == "success_leaf_stub":
            match = "resolved_leaf_stub_body"
        elif style == "branch_thunk":
            match = "resolved_branch_thunk"
        else:
            match = "exact_function" if f else "interior_function" if contained else "unmapped"
        entry_resolutions[match] += 1
        item = {
            "index": index,
            "entry_va": hx(TARGET_TABLE + index * 4),
            "raw_pointer": hx(raw),
            "handler_va": hx(va),
            "resolution": match,
            "entry_style": style,
        }
        if branch is not None:
            item["branch_target"] = hx(branch)
            dest = containing(branch)
            target_function = by_va.get(branch)
            branch_resolution = ("exact_function" if target_function else
                                 "interior_function" if dest else "unmapped")
            item["branch_target_resolution"] = branch_resolution
            branch_resolutions[branch_resolution] += 1
            target_function = target_function or dest
            if target_function:
                item["branch_target_function_va"] = target_function["va"]
                item["branch_target_context"] = {
                    "name": target_function.get("name"),
                    "name_candidate": target_function.get("name_candidate"),
                    "summary": target_function.get("summary"),
                    "category": target_function.get("category"),
                    "class_hints": target_function.get("class_hints"),
                    "module_hint": target_function.get("module_hint"),
                    "tag_hint": target_function.get("tag_hint"),
                    "caller_count": len(target_function.get("callers", [])),
                    "callee_count": len(target_function.get("callees", [])),
                    "in_table": target_function.get("in_table"),
                }
        if contained:
            item["function_context"] = {
                "va": contained["va"],
                "resolution": "exact_function" if f else "interior_function",
                "name": contained.get("name"),
                "name_candidate": contained.get("name_candidate"),
                "summary": contained.get("summary"),
                "category": contained.get("category"),
                "confidence": contained.get("confidence"),
                "class_hints": contained.get("class_hints"),
                "module_hint": contained.get("module_hint"),
                "tag_hint": contained.get("tag_hint"),
                "caller_count": len(contained.get("callers", [])),
                "callee_count": len(contained.get("callees", [])),
                "in_table": contained.get("in_table"),
            }
        handler_entries.append(item)

    name_minus8 = word_at(data, TARGET_TABLE - 8)
    typeinfo_va = word_at(data, TARGET_TABLE - 4)
    type_name_va = word_at(data, typeinfo_va + 4) if typeinfo_va is not None else None
    name_m8 = c_string(data, name_minus8) if name_minus8 is not None else None
    type_name = c_string(data, type_name_va) if type_name_va is not None else None
    if len(handler_entries) != 3457 or styles["success_leaf_stub"] + styles["branch_thunk"] != 3456:
        raise SystemExit(f"handler run did not resolve to expected split: {styles}")

    row.update({
        "kind": "command",
        "classification": "inferred state-machine event-handler array; command IDs unverified",
        "confidence": 0.35,
        "owner_guess": "sfmc_enc::sm_output_ state-machine event handlers (inferred)",
        "handler_count": 3456,
        "handler_style_counts": dict(styles),
        "handler_resolution_counts": dict(entry_resolutions),
        "branch_target_resolution_counts": dict(branch_resolutions),
        "branch_target_counts": dict(branch_targets),
        "preheader": {
            "word_minus_8_va": hx(TARGET_TABLE - 8),
            "word_minus_8_value": hx(name_minus8) if name_minus8 is not None else None,
            "word_minus_8_string": name_m8,
            "word_minus_4_va": hx(TARGET_TABLE - 4),
            "word_minus_4_value": hx(typeinfo_va) if typeinfo_va is not None else None,
            "typeinfo_name_va": hx(type_name_va) if type_name_va is not None else None,
            "typeinfo_name": type_name,
        },
        "handler_entries": handler_entries,
    })
    evidence = [
        "Byte scan: entries 0..3455 are unique odd in-image pointers; each resolves to a success leaf stub or a b.w thunk.",
        "Entry 3456 at 0x646da79c is raw 0x63ebb4f7, which points to ASCII NORMAL_RECORDING; exclude it from the handler count.",
        "The -8 preheader word points to the process_event_functor_i mangled name; the -4 word points to typeinfo named process_event_functor.",
        "The -8 word is not the conventional signed offset-to-top value; this is not a conventional Itanium vtable prefix.",
        f"Resolution scan: entry bodies={dict(entry_resolutions)}; branch destinations={dict(branch_resolutions)}.",
        "No registrar or index-to-handler consumer was verified; handler-array classification is low confidence and opcode/command IDs remain unknown.",
    ]
    row["evidence"] = list(dict.fromkeys((row.get("evidence") or []) + evidence))
    dispatch_path.write_text(json.dumps(tables, indent=2) + "\n")
    print(f"[dispatch] table={hx(TARGET_TABLE)} handlers=3456 style_counts={dict(styles)}")
    print(f"[dispatch] preheader={type_name!r}; trailing_data={name if (name := c_string(data, values[-1])) else None!r}")


def class_text(f: dict) -> str:
    return " ".join((f.get("class_hints") or []) + ([f["module_hint"]] if f.get("module_hint") else []))


def best_hint(f: dict) -> str:
    classes = f.get("class_hints") or []
    if classes:
        return str(classes[0])
    if f.get("module_hint"):
        return str(f["module_hint"])
    tag = f.get("tag_hint")
    return str(tag) if tag and tag != "unknown" else "unlabeled subsystem candidate"


def choose_batches(args) -> None:
    data = read_image(Path(args.firmware))
    functions = load_list(ROOT / "functions.json")
    mmio = load_list(ROOT / "mmio.json")
    by_va = {f["va"]: f for f in functions}
    labels = {f["va"]: f for f in functions if f.get("name")}
    md = make_disassembler()

    candidates: dict[str, dict[str, tuple[str, str]]] = {s: {} for s in SHARDS}
    assigned: set[str] = set()
    # Explicit RTTI/module matches take priority. Wave 1 integrated rows are excluded.
    for shard in SHARDS:
        pattern = DIRECT_PATTERNS[shard]
        for f in functions:
            if f.get("confidence") is not None or f["va"] in assigned:
                continue
            if pattern.search(class_text(f)):
                candidates[shard][f["va"]] = (best_hint(f), "explicit class/module hint")
                assigned.add(f["va"])

    # Add only page associations tied to the requested domains by the existing MMIO map.
    page_accessors: dict[str, list[str]] = {s: [] for s in SHARDS}
    for page in mmio:
        association = MMIO_SHARDS.get(page["page"])
        if not association:
            continue
        shard, page_owner = association
        for va in page["accessor_funcs"]:
            f = by_va.get(va)
            if not f or f.get("confidence") is not None or va in assigned:
                continue
            page_accessors[shard].append(va)

    def degree(va: str) -> tuple[int, int, int]:
        f = by_va[va]
        return (len(f.get("callers", [])) + len(f.get("callees", [])),
                len(f.get("callers", [])), int(f.get("size", 0)))

    for shard in SHARDS:
        page_rows = []
        for page in mmio:
            association = MMIO_SHARDS.get(page["page"])
            if association and association[0] == shard:
                page_rows.append((page, association[1]))
        extras = []
        for page, page_owner in page_rows:
            for va in page["accessor_funcs"]:
                f = by_va.get(va)
                if not f or f.get("confidence") is not None or va in assigned or va in candidates[shard]:
                    continue
                extras.append((va, page["page"], page_owner))
        # Prefer exact page-class accessors, then connected accessors, while keeping a shard bounded.
        extras.sort(key=lambda x: (
            0 if page_owner_in_function(by_va[x[0]], x[2]) else 1,
            -degree(x[0])[0], -degree(x[0])[1], -degree(x[0])[2], int(x[0], 0)
        ))
        room = max(0, 400 - len(candidates[shard]))
        for va, page, page_owner in extras[:room]:
            candidates[shard][va] = (
                f"MMIO page {page} (page correlation: {page_owner}; inferred)",
                "MMIO page association",
            )
            assigned.add(va)

    out_dir = ROOT / "datasets" / "batches"
    out_dir.mkdir(parents=True, exist_ok=True)
    required = {"va", "subsystem_hint", "disasm", "strings", "calls_named", "callers", "callees"}
    for shard in SHARDS:
        selected = candidates[shard]
        records = []
        for va in sorted(selected, key=lambda x: int(x, 0)):
            f = by_va[va]
            off = int(va, 0) - BASE
            lines = []
            for ins in md.disasm(data[off:off + min(int(f["size"]), 8192)], int(va, 0), count=40):
                lines.append(f"{ins.address:#010x}: {ins.mnemonic:<8} {ins.op_str}".rstrip())
            strings = []
            for ref in f.get("string_xrefs", []):
                value = c_string(data, int(ref, 0), limit=512)
                if value and value not in strings:
                    strings.append(value[:240])
                if len(strings) >= 6:
                    break
            calls_named = []
            for callee in f.get("callees", []):
                label = labels.get(callee, {}).get("name")
                if label and label not in calls_named:
                    calls_named.append(label)
                if len(calls_named) >= 12:
                    break
            hint, source = selected[va]
            records.append({
                "va": va,
                "subsystem_hint": hint,
                "disasm": lines,
                "strings": strings,
                "calls_named": calls_named,
                "callers": len(f.get("callers", [])),
                "callees": len(f.get("callees", [])),
            })
        if any(set(record) != required for record in records):
            raise SystemExit(f"schema mismatch in {shard}")
        batch_path = out_dir / f"{shard}.jsonl"
        batch_path.write_text("".join(json.dumps(record, ensure_ascii=True) + "\n" for record in records))
        (out_dir / f"{shard}.ready").write_text("")
        source_counts = Counter(source for _, source in selected.values())
        print(f"[batch] {shard}: {len(records)} {dict(source_counts)} ready")


def page_owner_in_function(f: dict, owner: str) -> bool:
    return owner in ((f.get("class_hints") or []) + ([f["module_hint"]] if f.get("module_hint") else []))


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--firmware", default=str(IMAGE_DEFAULT))
    parser.add_argument("action", choices=("dispatch", "batches", "all"))
    args = parser.parse_args()
    if args.action in ("dispatch", "all"):
        dispatch(args)
    if args.action in ("batches", "all"):
        choose_batches(args)


if __name__ == "__main__":
    main()
