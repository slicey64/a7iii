#!/usr/bin/env python3
"""Build byte-derived function, dispatch-table, MMIO, and label-batch maps.

Rebuilt in Wave 16 (P1) to replace the Wave-1 push-only linear-sweep scanner:
- Anchors Thumb functions in `.text` (`BASE..CODE_END`) from unioned sources:
  1. `push {...,lr}` prologues (`0xB5xx`, `0xE92D` bit 14)
  2. Stored Thumb pointers (`p & 1`) in `.rodata`/`.data` and pointer tables
  3. Iteratively discovered `BL` targets and out-of-function `B`/`B.W` tail calls
  4. Backward walk from `push` prologues past pre-push `ldr [pc]`/`add pc`/`mov`
  with ARM32 `BLX` targets excluded and fallthrough prologue clusters collapsed.
- Computes function extents by intra-function CFG traversal (following `b`,
  `b.w`, conditional branches, `cbz`/`cbnz`, `tbb`/`tbh` jump tables; stopping
  paths at unconditional returns without truncating the function at the first
  return; skipping inline literal pools and jump-table bytes).
- Resolves PIC `ldr rD,[pc,#imm]` + `add rD,pc` references alongside raw
  literal-pool loads and `MOVW`/`MOVT` pairs, with full register-write
  invalidation.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import struct
import subprocess
import sys
from bisect import bisect_right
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
from capstone.arm_const import ARM_CC_AL, ARM_REG_INVALID, ARM_REG_PC

BASE = 0x635C6000
CODE_END = 0x63DCE15C  # End of Thumb .text veneer; .init_array begins at 0x63dce15c
EXPECTED_SIZE = 18_449_784
EXPECTED_SHA256 = "e1b0f84e8323005a34b43de6dd0083fca712d2c654f0d9716512e0a54631bbe7"
ROOT = Path(__file__).resolve().parent.parent
IMAGE_DEFAULT = Path(r"D:\a7iii\fw_unpacked\firmware.tar_unpacked\0700_part_image\dev\nflasha3_unpacked\av-cam.bin")

TAG_RE = re.compile(r"^([A-Z][A-Za-z0-9]{2,15})[:_ \]]")
MODULE_RE = re.compile(r"\b(FC/[A-Za-z0-9_]+)(?:/[A-Za-z0-9_.-]+)?")
TAG_TO_SHARD = {
    "AVIO": "video", "YAP": "video", "OLC": "video",
    "LiroSeq": "sequencer", "Sens": "sensor",
    "Reg0": "isp", "Reg1": "isp", "SHD": "isp", "DCV": "isp", "Stage": "isp",
}
COND_BRANCHES = {
    "beq", "bne", "bcs", "bhs", "bcc", "blo", "bmi", "bpl",
    "bvs", "bvc", "bhi", "bls", "bge", "blt", "bgt", "ble",
}
CALLER_SAVED = ("r0", "r1", "r2", "r3", "r12", "ip")
LIT_RE = re.compile(r"\[pc(?:,\s*#(-?(?:0x[0-9a-fA-F]+|\d+)))?\]")


def resolve_firmware_path(explicit: str | None = None) -> Path:
    if explicit:
        return Path(explicit).expanduser()
    env_fw = os.environ.get("FW")
    if env_fw:
        return Path(env_fw).expanduser()
    return IMAGE_DEFAULT


def load_verified_image(path: Path) -> bytes:
    data = path.read_bytes()
    digest = hashlib.sha256(data).hexdigest()
    if len(data) != EXPECTED_SIZE or digest != EXPECTED_SHA256:
        raise SystemExit(
            f"firmware pin mismatch: size={len(data)} sha256={digest}; "
            f"expected size={EXPECTED_SIZE} sha256={EXPECTED_SHA256}"
        )
    return data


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
    encoded = (
        (s << 24) | (i1 << 23) | (i2 << 22)
        | ((h1 & 0x03FF) << 12) | ((h2 & 0x07FF) << 1)
    )
    displacement = sign_extend(encoded, 25)
    pc = ((va + 4) & ~3) if mnemonic == "blx" else va + 4
    return (pc + displacement) & 0xFFFFFFFF


def is_return(ins) -> bool:
    """True for an unconditional return instruction (Detail CsInsn)."""
    if ins.cc != ARM_CC_AL:
        return False
    st = ins.mnemonic.lower().split(".")[0]
    if st == "bx" and ins.operands and ins.operands[0].type == CS_OP_REG:
        return ins.reg_name(ins.operands[0].reg) == "lr"
    if st in ("pop", "ldm", "ldmia", "ldmdb"):
        return any(op.type == CS_OP_REG and ins.reg_name(op.reg) == "pc" for op in ins.operands)
    if st == "mov" and len(ins.operands) == 2 and ins.operands[0].type == CS_OP_REG and ins.operands[1].type == CS_OP_REG:
        return ins.reg_name(ins.operands[0].reg) == "pc" and ins.reg_name(ins.operands[1].reg) == "lr"
    if st == "ldr" and ins.operands and ins.operands[0].type == CS_OP_REG:
        return ins.reg_name(ins.operands[0].reg) == "pc"
    return False


def is_uncond_ret_lite(mnemonic: str, op_str: str) -> bool:
    m = mnemonic.lower()
    st = m.split(".")[0]
    if m == "bx" and op_str == "lr":
        return True
    if st == "pop" and m in ("pop", "pop.w") and "pc" in op_str:
        return True
    if st in ("ldm", "ldmia", "ldmdb") and m in (st, st + ".w") and "sp!" in op_str and "pc" in op_str:
        return True
    if m in ("mov", "mov.w") and op_str == "pc, lr":
        return True
    if st == "ldr" and m in ("ldr", "ldr.w") and op_str.startswith("pc,"):
        return True
    return False


def is_code_pointer(value: int, end: int) -> bool:
    target = value & ~1
    return bool(value & 1) and BASE <= target < end


def candidate_prologues(data: bytes, code_len: int | None = None) -> list[int]:
    limit = code_len if code_len is not None else len(data)
    out = []
    for off in range(0x30, limit - 1, 2):
        h1 = data[off] | (data[off + 1] << 8)
        if h1 & 0xFF00 == 0xB500:
            out.append(off)
        elif off + 3 < limit and h1 == 0xE92D:
            reglist = data[off + 2] | (data[off + 3] << 8)
            if reglist & 0x4000:
                out.append(off)
    return out


def arm_blx_targets(data: bytes, code_len: int) -> set[int]:
    """Identify ARM32 function starts targeted by Thumb BLX instructions."""
    out = {BASE}
    for off in range(0, code_len - 3, 2):
        h1, h2 = struct.unpack_from("<HH", data, off)
        if (h1 & 0xF800) == 0xF000 and (h2 & 0xD001) == 0xC000:
            s = (h1 >> 10) & 1
            j1 = (h2 >> 13) & 1
            j2 = (h2 >> 11) & 1
            i1 = 1 ^ (j1 ^ s)
            i2 = 1 ^ (j2 ^ s)
            encoded = (
                (s << 24) | (i1 << 23) | (i2 << 22)
                | ((h1 & 0x03FF) << 12) | ((h2 & 0x07FF) << 1)
            )
            tgt = (((BASE + off + 4) & ~3) + sign_extend(encoded, 25)) & 0xFFFFFFFF
            if BASE <= tgt < BASE + code_len:
                out.add(tgt)
    return out


def stored_thumb_pointers(data: bytes, code_len: int) -> set[int]:
    """Scan aligned words in .rodata/.data for Thumb code pointers into .text."""
    out = set()
    code_end = BASE + code_len
    for off in range(code_len, len(data) - 3, 4):
        w = struct.unpack_from("<I", data, off)[0]
        if (w & 1) and BASE <= (w & ~1) < code_end:
            b = data[off:off + 4]
            if all(0x20 <= x <= 0x7E for x in b):
                continue
            out.add(w & ~1)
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
    """Validate a referenced C string at the referenced byte address."""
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
            result = subprocess.run(
                [cxxfilt, "-t", mangled], capture_output=True, text=True, timeout=2, check=False
            )
            if result.returncode == 0 and result.stdout.strip():
                demangled = result.stdout.strip()
        except (OSError, subprocess.TimeoutExpired):
            pass
    return {
        "offset_to_top": signed_offset,
        "typeinfo_va": typeinfo_va,
        "name_va": name[0],
        "mangled": mangled,
        "demangled": demangled,
    }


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


def _resolve_jump_table(
    data: bytes, addr: int, mnemonic: str, op_str: str, prev_insns: list[tuple[int, int, str, str]], hard_stop: int
) -> tuple[list[int], set[int], int]:
    """Decode tbb/tbh table targets and byte span, bounded by preceding cmp and min target."""
    tstart = addr + 4
    n_cases = None
    idx_reg = op_str.split(",")[1].strip().rstrip("]").strip()
    for k in range(len(prev_insns) - 2, max(-1, len(prev_insns) - 8), -1):
        _, _, pm, pop = prev_insns[k]
        if pm.split(".")[0] == "cmp" and pop.startswith(idx_reg + ", #"):
            imm = int(pop.split("#", 1)[1], 0)
            nxt_m = prev_insns[k + 1][2].split(".")[0] if k + 1 < len(prev_insns) else ""
            n_cases = imm if nxt_m in ("bhs", "bcs", "blo", "bcc") else imm + 1
            break
    if n_cases is None or n_cases > 512:
        n_cases = 256
    esz = 1 if mnemonic == "tbb" else 2
    min_tgt = hard_stop
    targets = []
    jbytes = set()
    table_end = tstart
    for idx_i in range(n_cases):
        e_va = tstart + idx_i * esz
        if e_va >= min_tgt or e_va + esz > hard_stop:
            break
        val = data[e_va - BASE] if esz == 1 else struct.unpack_from("<H", data, e_va - BASE)[0]
        if val == 0:
            break
        tgt = tstart + 2 * val
        if not (tstart <= tgt < hard_stop):
            break
        if tgt < min_tgt:
            min_tgt = tgt
        for b in range(e_va, e_va + esz):
            jbytes.add(b)
        table_end = e_va + esz
        targets.append(tgt)
    if esz == 1 and (table_end & 1) and table_end < min_tgt:
        jbytes.add(table_end)
    return targets, jbytes, table_end


def trace_cfg_lite(
    md_lite: Cs,
    data: bytes,
    mv: memoryview,
    va: int,
    hard_stop: int,
    all_anchors: set[int],
    code_end: int = CODE_END,
) -> tuple[int, set[int], set[int], set[int], set[int], list[tuple[int, int]]]:
    """Walk intra-function CFG via disasm_lite; return max_end, callees, tail_calls, pools, jtables, blocks."""
    visited = set()
    pool_slots = set()
    jtable_bytes = set()
    q = deque([va])
    max_end = va
    callees = set()
    tail_calls = set()
    code_spans = []
    blocks = 0
    while q and blocks < 2000:
        pc = q.popleft()
        if pc in visited or pc < va or pc >= hard_stop or pc in pool_slots or pc in jtable_bytes:
            continue
        blocks += 1
        cur_pc = pc
        block_start = pc
        block_end = pc
        prev_insns: list[tuple[int, int, str, str]] = []
        while cur_pc < hard_stop:
            span_end = min(hard_stop, cur_pc + 128)
            insns = list(md_lite.disasm_lite(mv[cur_pc - BASE:span_end - BASE], cur_pc))
            if not insns or insns[0][0] != cur_pc:
                break
            terminated = False
            for addr, sz, m, op in insns:
                if addr in visited or addr >= hard_stop or addr in pool_slots or addr in jtable_bytes:
                    terminated = True
                    break
                visited.add(addr)
                block_end = addr + sz
                if block_end > max_end:
                    max_end = block_end
                prev_insns.append((addr, sz, m, op))
                st = m.split(".")[0]
                if "[pc" in op and st in ("ldr", "ldrb", "ldrh", "ldrsb", "ldrsh", "ldrd", "vldr"):
                    mm = LIT_RE.search(op)
                    if mm:
                        disp = int(mm.group(1), 0) if mm.group(1) else 0
                        lit_va = ((addr + 4) & ~3) + disp
                        if va <= lit_va < min(code_end, va + 0x1010) and disp >= 0:
                            pool_slots.add(lit_va)
                            pool_slots.add(lit_va + 2)
                            if st in ("ldrd", "vldr"):
                                pool_slots.add(lit_va + 4)
                                pool_slots.add(lit_va + 6)
                if st in ("bl", "blx"):
                    if op.startswith("#") and st == "bl":
                        tgt = int(op[1:], 0) & ~1
                        if BASE <= tgt < code_end:
                            callees.add(tgt)
                    continue
                if is_uncond_ret_lite(m, op):
                    terminated = True
                    break
                if m in ("tbb", "tbh"):
                    tgts, jbytes, table_end = _resolve_jump_table(data, addr, m, op, prev_insns, hard_stop)
                    jtable_bytes.update(jbytes)
                    if table_end > max_end:
                        max_end = table_end
                    for t in tgts:
                        q.append(t)
                    terminated = True
                    break
                if st in ("cbz", "cbnz") and ", #" in op:
                    tgt = int(op.rsplit("#", 1)[1], 0) & ~1
                    if va <= tgt < hard_stop:
                        q.append(tgt)
                    continue
                if st in COND_BRANCHES and op.startswith("#"):
                    tgt = int(op[1:], 0) & ~1
                    if va <= tgt < hard_stop:
                        q.append(tgt)
                    continue
                if m in ("b", "b.w") and op.startswith("#"):
                    tgt = int(op[1:], 0) & ~1
                    if tgt in all_anchors and tgt != va:
                        tail_calls.add(tgt)
                    elif va <= tgt < hard_stop:
                        q.append(tgt)
                    else:
                        tail_calls.add(tgt)
                    terminated = True
                    break
                if m in ("bx", "bx.w") or (m in ("mov", "mov.w") and op.startswith("pc,")) or (
                    m in ("ldr", "ldr.w") and op.startswith("pc,")
                ):
                    terminated = True
                    break
            if terminated:
                break
            last_addr, last_sz, _, _ = insns[-1]
            if last_addr + last_sz <= cur_pc:
                break
            cur_pc = last_addr + last_sz
        if block_end > block_start:
            code_spans.append((block_start, block_end))
    return max_end, callees, tail_calls, pool_slots, jtable_bytes, code_spans


def disassemble_function(md, data: bytes, f: dict, limit: int = 120) -> list[str]:
    start = f["_off"]
    end = min(start + f["size"], len(data))
    lines = []
    for ins in md.disasm(data[start:end], BASE + start):
        lines.append(f"{ins.address:#010x}: {ins.mnemonic:<9} {ins.op_str}".rstrip())
        if is_return(ins) or len(lines) >= limit:
            break
    return lines


def find_getter_vas(data: bytes, md: Cs | None = None) -> set[int]:
    """Detect `ldr r0,[pc,#imm]; add r0,pc; bx lr` thunks/arms across .text."""
    if md is None:
        md = Cs(CS_ARCH_ARM, CS_MODE_THUMB | CS_MODE_LITTLE_ENDIAN)
        md.detail = True
    getter_vas: set[int] = set()
    tail = b"\x78\x44\x70\x47"
    i = data.find(tail)
    while i != -1 and BASE + i < CODE_END:
        va_ldr = BASE + i - 2
        if i >= 2 and (i - 2) % 2 == 0 and data[i - 1] == 0x48:
            ins = list(md.disasm(data[i - 2:i + 4], va_ldr))[:3]
            if len(ins) == 3:
                a, b, c = ins
                if (
                    a.mnemonic.startswith("ldr")
                    and len(a.operands) > 1
                    and a.operands[1].type == CS_OP_MEM
                    and md.reg_name(a.operands[1].mem.base) == "pc"
                    and md.reg_name(a.operands[0].reg) == "r0"
                    and b.mnemonic.startswith("add")
                    and md.reg_name(b.operands[0].reg) == "r0"
                    and any(o.type == CS_OP_REG and md.reg_name(o.reg) == "pc" for o in b.operands)
                    and c.mnemonic == "bx"
                    and c.operands
                    and md.reg_name(c.operands[0].reg) == "lr"
                ):
                    getter_vas.add(va_ldr)
        i = data.find(tail, i + 2)
    return getter_vas


def discover_functions(data: bytes) -> tuple[dict[int, dict], dict]:
    """Multi-source anchor discovery, backward prologue walk, dedupe, and CFG extents."""
    mv = memoryview(data)
    code_len = CODE_END - BASE
    md_lite = Cs(CS_ARCH_ARM, CS_MODE_THUMB | CS_MODE_LITTLE_ENDIAN)
    md_lite.detail = False

    arm_starts = arm_blx_targets(data, code_len)
    pushes = {BASE + o for o in candidate_prologues(data, code_len)}
    ptrs = stored_thumb_pointers(data, code_len)
    tables = pointer_tables(data, BASE + len(data))
    for t in tables:
        for e in t["entries"]:
            v = e & ~1
            if BASE <= v < CODE_END:
                ptrs.add(v)

    anchors = (pushes | ptrs) - arm_starts
    frontier = sorted(anchors)
    all_pools: set[int] = set()
    all_jtables: set[int] = set()
    bl_discovered: set[int] = set()
    round_no = 0
    while frontier and round_no < 6:
        round_no += 1
        sorted_a = sorted(anchors)
        new_tgts: set[int] = set()
        for va in frontier:
            idx = bisect_right(sorted_a, va)
            hs = sorted_a[idx] if idx < len(sorted_a) else CODE_END
            _, cal, tc, pools, jts, _ = trace_cfg_lite(md_lite, data, mv, va, hs, anchors)
            all_pools.update(pools)
            all_jtables.update(jts)
            bl_discovered.update(cal)
            for t in cal | tc:
                if t not in anchors and t not in arm_starts and BASE <= t < CODE_END:
                    ins = next(md_lite.disasm_lite(mv[t - BASE:t - BASE + 4], t), None)
                    if ins and ins[0] == t:
                        new_tgts.add(t)
        anchors |= new_tgts
        frontier = sorted(new_tgts)

    # Drop push-only false anchors inside literal pools or jump tables
    fake_in_data = (anchors & (all_pools | all_jtables)) - ptrs - bl_discovered
    anchors -= fake_in_data

    # Walk backward from push anchors past contiguous pre-push ldr/add-pc/mov instructions
    walked: set[int] = set()
    for p in sorted(pushes - arm_starts - fake_in_data):
        if p not in anchors or any(p - d in anchors for d in (2, 4, 6, 8, 10, 12)):
            continue
        cur = p
        for _ in range(4):
            if cur - 2 < BASE or (cur - 2) in all_pools or (cur - 2) in all_jtables:
                break
            h = struct.unpack_from("<H", data, cur - 2 - BASE)[0]
            if 0x4800 <= h <= 0x4FFF:
                ins = next(md_lite.disasm_lite(mv[cur - 2 - BASE:cur - BASE], cur - 2), None)
                if ins and ins[0] == cur - 2:
                    mm = LIT_RE.search(ins[3])
                    if mm:
                        disp = int(mm.group(1), 0) if mm.group(1) else 0
                        if ((cur - 2 + 4) & ~3) + disp >= p:
                            cur -= 2
                            continue
                break
            elif 0x4478 <= h <= 0x447F or (0x4600 <= h <= 0x46FF and h != 0x46C0):
                cur -= 2
                continue
            break
        if cur < p:
            walked.add(cur)
    anchors |= walked

    # Collapse fallthrough prologue clusters to the lowest start
    sorted_a = sorted(anchors)
    drop: set[int] = set()
    for i, a in enumerate(sorted_a):
        if a in drop:
            continue
        j = i + 1
        while j < len(sorted_a) and sorted_a[j] <= a + 12:
            b = sorted_a[j]
            reaches_b = False
            for addr, _, m, op in md_lite.disasm_lite(mv[a - BASE:b - BASE + 4], a):
                if addr == b:
                    reaches_b = True
                    break
                if addr > b:
                    break
                if is_uncond_ret_lite(m, op) or m in ("b", "b.w", "tbb", "tbh", "bx", "bx.w"):
                    break
            if reaches_b:
                drop.add(b)
            j += 1
    anchors -= drop

    # Seed any remaining uncovered getter shapes (e.g. PIC-called leaf getters not inside
    # an existing function's CFG span).
    sorted_a = sorted(anchors)
    covered_spans: list[tuple[int, int]] = []
    for i, va in enumerate(sorted_a):
        hs = sorted_a[i + 1] if i + 1 < len(sorted_a) else CODE_END
        mx, _, _, _, _, _ = trace_cfg_lite(md_lite, data, mv, va, hs, anchors)
        if mx > va:
            covered_spans.append((va, mx))
    span_starts = [s for s, _ in covered_spans]
    getter_vas = find_getter_vas(data)
    added_getters = 0
    for g in sorted(getter_vas):
        if g in arm_starts:
            continue
        idx = bisect_right(span_starts, g) - 1
        if idx >= 0 and covered_spans[idx][0] <= g < covered_spans[idx][1]:
            continue
        anchors.add(g)
        added_getters += 1

    sorted_a = sorted(anchors)
    fmeta: dict[int, dict] = {}
    for i, va in enumerate(sorted_a):
        hs = sorted_a[i + 1] if i + 1 < len(sorted_a) else CODE_END
        mx, cal, tc, pools, jts, spans = trace_cfg_lite(md_lite, data, mv, va, hs, anchors)
        sz = mx - va
        if sz <= 0:
            continue
        fmeta[va] = {
            "va": va,
            "_off": va - BASE,
            "size": sz,
            "callees": (cal | tc),
            "string_xrefs": set(),
            "_spans": spans,
            "_pools": pools,
            "_jts": jts,
        }

    stats = {
        "prologue_anchors": len(pushes),
        "stored_thumb_ptrs": len(ptrs),
        "bl_discovered": len(bl_discovered),
        "walked_back": len(walked),
        "fake_in_data_dropped": len(fake_in_data),
        "clusters_collapsed": len(drop),
        "uncovered_getters_added": added_getters,
        "arm_blx_excluded": len(arm_starts),
        "cfg_rounds": round_no,
    }
    return fmeta, stats


def build(args) -> None:
    image = resolve_firmware_path(args.firmware)
    data = load_verified_image(image)
    digest = hashlib.sha256(data).hexdigest()
    mv = memoryview(data)
    end = BASE + len(data)
    print(f"[image] {image} size={len(data)} sha256={digest}", flush=True)

    fmeta, dstats = discover_functions(data)
    tables = pointer_tables(data, end)
    string_at = string_lookup(data)
    string_values: dict[int, str] = {}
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

    table_literal_uses = defaultdict(list)
    mmio = defaultdict(lambda: {"hits": 0, "funcs": set(), "values": Counter(), "modes": Counter()})
    branch_mismatches = []
    total_direct_calls = 0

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

    # Single detail pass over each function's CFG code spans to collect PIC, literal, MOVW/MOVT & BL checks
    for va, f in fmeta.items():
        movw_low: dict[int, tuple[int, int]] = {}
        movt_high: dict[int, tuple[int, int]] = {}
        pend_pic: dict[str, int] = {}
        instruction_index = 0
        seen_ins: set[int] = set()
        for b_start, b_end in f["_spans"]:
            for ins in md.disasm(mv[b_start - BASE:b_end - BASE], b_start):
                if ins.address in seen_ins:
                    continue
                seen_ins.add(ins.address)
                instruction_index += 1
                m = ins.mnemonic.lower()
                st = m.split(".")[0]
                ops = ins.operands

                if m in ("bl", "blx") and ops and ops[0].type == CS_OP_IMM:
                    raw_target = thumb_call_target(ins.bytes, ins.address, m)
                    cap_target = ops[0].imm & ~1
                    if raw_target is None or (raw_target & ~1) != cap_target:
                        if len(branch_mismatches) < 32:
                            branch_mismatches.append({
                                "site": hx(ins.address), "mnemonic": m,
                                "raw_target": hx(raw_target) if raw_target is not None else None,
                                "capstone_target": hx(cap_target), "bytes": ins.bytes.hex(),
                            })
                    else:
                        total_direct_calls += 1

                try:
                    written_ids = ins.regs_access()[1]
                    written_names = {md.reg_name(r) for r in written_ids}
                except Exception:
                    written_ids = []
                    written_names = set()

                new_pend = None
                pic_target = None

                ref = literal_target(ins)
                if ref:
                    lit_va, dst_reg = ref
                    lit_off = lit_va - BASE
                    if 0 <= lit_off <= len(data) - 4:
                        value = struct.unpack_from("<I", data, lit_off)[0]
                        new_pend = (md.reg_name(dst_reg), value)
                        if value >= 0x10000000 or BASE <= value < end:
                            record_data_reference(value, va, ins.address, dst_reg, "ldr_literal")

                elif st == "add" and len(ops) >= 2 and any(
                    o.type == CS_OP_REG and o.reg == ARM_REG_PC for o in ops
                ):
                    rd_name = md.reg_name(ops[0].reg)
                    if rd_name in pend_pic:
                        pic_target = ((pend_pic[rd_name] + ins.address + 4) & 0xFFFFFFFF, ops[0].reg)

                # Invalidate overwritten registers before applying new bindings
                for w in written_names:
                    pend_pic.pop(w, None)
                if st in ("bl", "blx"):
                    for w in CALLER_SAVED:
                        pend_pic.pop(w, None)

                if pic_target is not None:
                    record_data_reference(pic_target[0], va, ins.address, pic_target[1], "pic_add_pc")
                if new_pend is not None:
                    pend_pic[new_pend[0]] = new_pend[1]

                # MOVW / MOVT pairs
                if st in ("movw", "movt") and len(ops) >= 2 and ops[0].type == CS_OP_REG and ops[1].type == CS_OP_IMM:
                    reg = ops[0].reg
                    immediate = ops[1].imm & 0xFFFF
                    if st == "movw":
                        movw_low[reg] = (immediate, instruction_index)
                        if reg in movt_high and instruction_index - movt_high[reg][1] <= 12:
                            record_data_reference((movt_high[reg][0] << 16) | immediate, va, ins.address, reg, "movw_movt")
                    else:
                        movt_high[reg] = (immediate, instruction_index)
                        if reg in movw_low and instruction_index - movw_low[reg][1] <= 12:
                            record_data_reference((immediate << 16) | movw_low[reg][0], va, ins.address, reg, "movw_movt")
                else:
                    for wid in written_ids:
                        movw_low.pop(wid, None)
                        movt_high.pop(wid, None)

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
        "code_end": hx(CODE_END),
        **dstats,
        "functions_resolved": len(fmeta),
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
        owner = (
            rtti["demangled"] if rtti
            else (fmeta[registrar]["tag_hint"] if registrar in fmeta else "unknown")
        )
        for func_va, load_va, dst_reg, table_offset, mode in users:
            f = fmeta.get(func_va)
            if not f:
                continue
            stop_va = min(func_va + f["size"], load_va + 64)
            insts = list(md.disasm(mv[load_va - BASE:stop_va - BASE], load_va))
            if not insts or insts[0].address != load_va:
                continue
            base_regs = {dst_reg}
            for ins in insts[1:13]:
                if ins.mnemonic in ("mov", "movs", "mov.w") and len(ins.operands) >= 2:
                    dst, src = ins.operands[0], ins.operands[1]
                    if dst.type == CS_OP_REG and src.type == CS_OP_REG and src.reg in base_regs:
                        base_regs.add(dst.reg)
                for op in ins.operands:
                    if op.type == CS_OP_MEM and op.mem.base in base_regs:
                        if op.mem.index != ARM_REG_INVALID:
                            kind = "command"
                            evidence.append(f"indexed table read in {hx(func_va)} at {hx(ins.address)}")
                        elif (
                            ins.mnemonic.startswith("str")
                            and len(ins.operands) >= 2
                            and ins.operands[0].type == CS_OP_REG
                            and ins.operands[0].reg in base_regs
                        ):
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
            evidence.append(
                f"{len(users)} code reference(s) into table; entry offsets: "
                f"{','.join(hex(row[3]) for row in users[:8])}"
            )
            evidence.append(
                "reference encodings: " + ", ".join(
                    f"{name}={count}" for name, count in Counter(row[4] for row in users).most_common()
                )
            )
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
        elif any(k in tags for k in ("Reg0", "Reg1", "SHD", "DCV", "Stage")) or re.search(
            r"Camera::DFECore::|CamDcv|YcDataProcessor|YcPin", owner_text, re.I
        ):
            block = "isp"
        elif any(k in tags for k in ("AVIO", "YAP", "OLC")):
            block = "avio_pipeline"
        elif "sfmc_enc::" in owner_text:
            block = "encoder"
        elif any(re.search(r"(HDMI|LCD|EVF|Disp)", k, re.I) for k in tags) or re.search(
            r"VDF::VdfDisplay", owner_text, re.I
        ):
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
    batch_dir = ROOT / "datasets" / "batches"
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

    print(
        f"[functions] anchors={dstats['prologue_anchors']:,} resolved={len(fmeta):,} "
        f"direct_calls={total_direct_calls:,} reachable={len(seen):,}/{len(fmeta):,} "
        f"({metrics['reachable_percent']}%) orphans={orphan_count:,} "
        f"string_xref_funcs={metrics['functions_with_string_xrefs']:,} "
        f"branch_mismatches={len(branch_mismatches)}",
        flush=True,
    )
    print(
        f"[dispatch] tables={len(tables):,} entries={sum(len(t['entries']) for t in tables):,} "
        f"largest={max(tables, key=lambda t: len(t['entries']))['table_va']:#x}/"
        f"{max(len(t['entries']) for t in tables):,} class={dict(class_counts)}",
        flush=True,
    )
    print(
        f"[mmio] candidate address pages={len(mmio):,} reported={len(mmio_rows):,} "
        f"hits={sum(x['hits'] for x in mmio.values()):,}",
        flush=True,
    )
    print(f"[batches] {batch_counts}", flush=True)
    print(f"[outputs] {ROOT / 'functions.json'} {ROOT / 'dispatch.json'} {ROOT / 'mmio.json'}", flush=True)


def selftest(args) -> int:
    """Verify all P1 positive controls and sanity invariants against functions.json and image."""
    image = resolve_firmware_path(args.firmware)
    data = load_verified_image(image)
    fn_path = ROOT / "functions.json"
    if not fn_path.exists():
        raise SystemExit(f"missing {fn_path}; run build first")
    fl = json.loads(fn_path.read_text(encoding="utf-8"))
    byva = {int(f["va"], 16): f for f in fl}

    getter_vas = find_getter_vas(data)

    sorted_vas = sorted(byva)
    covered_getters = 0
    for g in getter_vas:
        idx = bisect_right(sorted_vas, g) - 1
        if idx >= 0:
            fva = sorted_vas[idx]
            if fva <= g < fva + byva[fva]["size"]:
                covered_getters += 1

    # Check overlapping +2/+4/+6 duplicates (distinct from adjacent 2-byte bx lr stubs)
    overlapping_dups = [
        v for v in sorted_vas
        if any((v - d) in byva and byva[v - d]["size"] > d for d in (2, 4, 6))
    ]
    plus2_nonstub = [v for v in sorted_vas if (v - 2) in byva and byva[v - 2]["size"] > 2]

    fails = []

    def gate(name: str, ok: bool, detail: str = "") -> None:
        print(f"  [{'PASS' if ok else 'FAIL'}] {name}{'  ' + detail if detail else ''}")
        if not ok:
            fails.append(name)

    print("structural_map selftest")
    gate("dispatcher start 0x63be589c present, 0x63be58a2 absent",
         0x63be589c in byva and 0x63be58a2 not in byva,
         f"size={byva.get(0x63be589c, {}).get('size')}")
    gate("caller recovery: 0x6392651c calls 0x63be589c",
         0x6392651c in byva and "0x63be589c" in byva[0x6392651c]["callees"])
    gate("handler start 0x63be50bc present, 0x63be50be absent",
         0x63be50bc in byva and 0x63be50be not in byva,
         f"size={byva.get(0x63be50bc, {}).get('size')}")
    c70 = byva.get(0x63be4c70)
    gate("extent not truncated: 0x63be4c70 includes 0x63be4e9c",
         c70 is not None and 0x63be4c70 + c70["size"] >= 0x63be4e9c,
         f"end={hx(0x63be4c70 + c70['size'])}" if c70 else "missing")
    gate("leaf coverage: 0x63be5844 and 0x63be5764 present",
         0x63be5844 in byva and 0x63be5764 in byva)
    gate("getter shape coverage >= 1,611 covered in functions.json",
         covered_getters >= 1611,
         f"{covered_getters}/{len(getter_vas)} covered (standalone={len(getter_vas & byva.keys())})")
    gate("dedupe: zero overlapping +2/+4/+6 duplicates",
         len(overlapping_dups) == 0 and len(plus2_nonstub) == 0,
         f"overlaps={len(overlapping_dups)}, plus2_nonstub={len(plus2_nonstub)}")

    reg_expected = [0x63be403c, 0x63be44c8, 0x63be09b4, 0x63be161c, 0x63be15c8,
                    0x63be92d0, 0x63be9304, 0x63be61c0, 0x6392651c]
    reg_ok = all(v in byva and 16 <= byva[v]["size"] <= 4096 for v in reg_expected)
    gate("no regression on 9 control functions", reg_ok,
         ", ".join(f"{hx(v)}:{byva.get(v, {}).get('size')}" for v in reg_expected))

    sizes = sorted(f["size"] for f in fl)
    gate("sanity: total >= 59,615, max < 65,536, canary 0x640453e8 absent",
         len(fl) >= 59615 and sizes[-1] < 65536 and 0x640453e8 not in byva,
         f"count={len(fl):,} min={sizes[0]} med={sizes[len(sizes)//2]} p99={sizes[int(0.99*len(sizes))]} max={sizes[-1]}")

    print(f"\n{'SELFTEST PASS' if not fails else 'SELFTEST FAIL: ' + ', '.join(fails)}")
    return 1 if fails else 0


def main() -> None:
    if len(sys.argv) > 1 and sys.argv[1] in ("selftest", "build"):
        parser = argparse.ArgumentParser(description=__doc__)
        sub = parser.add_subparsers(dest="cmd", required=True)
        p_build = sub.add_parser("build")
        p_build.add_argument("firmware", nargs="?", default=None)
        p_build.add_argument("--batch-max", type=int, default=2000)
        p_test = sub.add_parser("selftest")
        p_test.add_argument("firmware", nargs="?", default=None)
        args = parser.parse_args()
        if args.cmd == "selftest":
            sys.exit(selftest(args))
        if args.batch_max < 1:
            parser.error("--batch-max must be positive")
        build(args)
    else:
        parser = argparse.ArgumentParser(description=__doc__)
        parser.add_argument("firmware", nargs="?", default=None)
        parser.add_argument("--batch-max", type=int, default=2000)
        args = parser.parse_args()
        if args.batch_max < 1:
            parser.error("--batch-max must be positive")
        build(args)


if __name__ == "__main__":
    main()
