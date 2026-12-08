#!/usr/bin/env python3
"""Find register-indirect virtual-dispatch-shaped calls in anchored Thumb functions.

Wave 25 adds an explicit dereference model.  A displacement of zero is meaningful
at both levels:

    Obj -> VPtr(obj, sub_off) -> SlotFn(vptr, slot_off) -> blx/bx rF

Thus ``ldr rV,[rObj]`` creates a VPtr, while a later ``ldr rF,[rV,#0]`` creates
slot 0.  The scanner keeps object roots and accumulated sub-object offsets, PIC
GOT-slot roots, and stack spills/reloads.  It reuses picxref's image/disassembler
helpers and structural_map's CFG spans; it never linearly disassembles the image.

Usage ($FW = verified av-cam.bin):
    python vdispatch.py selftest
    python vdispatch.py scan [--limit 60] [--cap 0x10000]
    python vdispatch.py find-slot 8 [--cap 0x10000]
    python vdispatch.py about-func 0x63690584 [--cap 0x10000]
"""
from __future__ import annotations

import argparse
import collections
import json
import os
import struct
import sys
from dataclasses import dataclass

R = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPTS = os.path.join(R, "scripts")
sys.path.insert(0, SCRIPTS)
sys.path.insert(0, R)

from capstone import Cs, CS_ARCH_ARM, CS_MODE_THUMB, CS_MODE_LITTLE_ENDIAN  # noqa: E402
from capstone.arm import ARM_OP_IMM, ARM_OP_MEM, ARM_OP_REG  # noqa: E402
from picxref import BASE, load, md_thumb  # noqa: E402
from structural_map import CODE_END, trace_cfg_lite  # noqa: E402

CAP = 0x10000
CALLER_SAVED = {"r0", "r1", "r2", "r3", "r12", "ip"}


@dataclass(frozen=True)
class Obj:
    """Pointer to an object/sub-object, with a symbolic root and accumulated offset."""
    origin: str
    sub_off: int = 0


@dataclass(frozen=True)
class VPtr:
    """Value loaded from an object's vptr location."""
    origin: str
    sub_off: int
    load_site: int


@dataclass(frozen=True)
class SlotFn:
    """Function pointer loaded from a vtable slot (including slot zero)."""
    origin: str
    sub_off: int
    slot_off: int
    vptr_site: int
    slot_site: int


@dataclass(frozen=True)
class StackPtr:
    frame_off: int


def _name(md, rid: int) -> str:
    name = md.reg_name(rid) or ""
    return {"ip": "r12", "fp": "r11", "sb": "r9", "sl": "r10"}.get(name, name)


def _pool(img: bytes, site: int, disp: int) -> int | None:
    """Read a Thumb literal word using aligned-down PC, matching picxref.py."""
    va = ((site + 4) & ~3) + disp
    off = va - BASE
    if off < 0 or off + 4 > len(img):
        return None
    return struct.unpack_from("<I", img, off)[0]


def _funcs() -> tuple[list[dict], dict[int, dict]]:
    rows = json.load(open(os.path.join(R, "functions.json"), encoding="utf-8"))
    byva = {int(row["va"], 16): row for row in rows}
    return rows, byva


def _span_disassembly(img, md, f: dict, anchors: set[int], cap: int):
    """Disassemble only trace_cfg_lite spans inside this functions.json extent."""
    va = int(f["va"], 16)
    size = min(int(f.get("size") or 0), cap)
    end = min(CODE_END, va + size)
    off = va - BASE
    if size <= 0 or off < 0 or off + size > len(img) or end <= va:
        return []
    lite = Cs(CS_ARCH_ARM, CS_MODE_THUMB | CS_MODE_LITTLE_ENDIAN)
    lite.detail = False
    mv = memoryview(img)
    _, _, _, _, _, spans = trace_cfg_lite(lite, img, mv, va, end, anchors)
    out = []
    seen = set()
    for start, stop in sorted(spans):
        if not (va <= start < stop <= end):
            continue
        for ins in md.disasm(mv[start - BASE:stop - BASE], start):
            if ins.address in seen:
                continue
            seen.add(ins.address)
            out.append(ins)
    return out


def _mem_disp(mem, lit: dict[str, int], md):
    """Return statically known memory displacement, including a literal index."""
    disp = int(mem.disp)
    if mem.index:
        # A shifted or unseeded index is outside this scanner's model.
        index_reg = _name(md, mem.index)
        return disp + lit[index_reg] if index_reg in lit else None
    return disp


def _sym_add(sym, amount: int):
    if isinstance(sym, Obj):
        return Obj(sym.origin, sym.sub_off + amount)
    if isinstance(sym, VPtr):
        # Preserve the vtable address adjustment for a following [vptr,#0] load.
        return VPtr(sym.origin, sym.sub_off + amount, sym.load_site)
    return None


def _stack_delta_update(ins, md, current: int) -> int:
    m = ins.mnemonic.lower().split(".")[0]
    ops = ins.operands
    if m in ("push", "stmdb") and ops:
        if m == "push" or (ops[0].type == ARM_OP_REG and _name(md, ops[0].reg) == "sp"):
            count = len(ops) if m == "push" else max(0, len(ops) - 1)
            return current - 4 * count
    if m in ("pop", "ldmia") and ops:
        if m == "pop" or (ops[0].type == ARM_OP_REG and _name(md, ops[0].reg) == "sp"):
            count = len(ops) if m == "pop" else max(0, len(ops) - 1)
            return current + 4 * count
    if m in ("add", "adds", "sub", "subs"):
        if len(ops) >= 2 and ops[0].type == ARM_OP_REG and _name(md, ops[0].reg) == "sp":
            imm = next((o.imm for o in reversed(ops) if o.type == ARM_OP_IMM), None)
            if imm is not None:
                return current + (int(imm) if m.startswith("add") else -int(imm))
    return current


def scan_function(img: bytes, md, f: dict, anchors: set[int], cap: int = CAP) -> list[dict]:
    """Scan one anchored function; memory/transfer decisions use PRE-state values."""
    insns = _span_disassembly(img, md, f, anchors, cap)
    if not insns:
        return []

    # Register state has independent symbolic classes; a nonzero field load carries both
    # Obj and VPtr interpretations until a later dereference resolves the shape.
    syms: dict[str, set] = {f"r{i}": {Obj(f"r{i}@entry")} for i in range(4)}
    literals: dict[str, int] = {}
    pics: dict[str, int] = {}
    stack: dict[int, set] = {}
    sp_delta = 0
    syms["sp"] = {StackPtr(0)}
    fn_va = int(f["va"], 16)
    fn_size = int(f.get("size") or 0)
    rows: list[dict] = []
    emitted = set()

    for ins in insns:
        m = ins.mnemonic.lower()
        stem = m.split(".")[0]
        ops = ins.operands
        try:
            written = {_name(md, rid) for rid in ins.regs_access()[1]}
        except Exception:
            written = set()

        # (1) Record a virtual dispatch from the PRE-instruction state.
        if stem in ("blx", "bx") and ops and ops[0].type == ARM_OP_REG:
            target_reg = _name(md, ops[0].reg)
            for sym in syms.get(target_reg, set()):
                if not isinstance(sym, SlotFn):
                    continue
                key = (fn_va, ins.address, sym.origin, sym.sub_off, sym.slot_off, sym.vptr_site)
                if key in emitted:
                    continue
                emitted.add(key)
                rows.append({
                    "function": fn_va,
                    "function_size": fn_size,
                    "site": ins.address,
                    "call": m,
                    "target_reg": target_reg,
                    "object_origin": sym.origin,
                    "sub_off": sym.sub_off,
                    "slot_off": sym.slot_off,
                    "vptr_site": sym.vptr_site,
                    "slot_site": sym.slot_site,
                    "depth": 2,
                    "span_model": "trace_cfg_lite",
                })

        # (2) Compute bindings/stack changes from PRE-state, without mutating it.
        new_sym: tuple[str, set] | None = None
        new_literal: tuple[str, int] | None = None
        new_pic: tuple[str, int] | None = None
        # A POP/LDMIA restores several registers in one instruction, so reloads need a
        # list. A single `new_sym` kept only the last register and silently dropped the
        # rest (wave 25 audit); an object spilled across a call and popped back into a
        # lower-numbered register lost its symbol. False negatives only.
        reload_syms: list[tuple[str, set]] = []
        stack_writes: list[tuple[int, set]] = []
        sp_after = _stack_delta_update(ins, md, sp_delta)

        if stem.startswith("ldr") and len(ops) == 2 and ops[1].type == ARM_OP_MEM \
                and _name(md, ops[1].mem.base) == "pc" and ops[0].type == ARM_OP_REG:
            value = _pool(img, ins.address, ops[1].mem.disp)
            if value is not None:
                new_literal = (_name(md, ops[0].reg), value)

        elif stem.startswith("ldr") and len(ops) == 2 and ops[0].type == ARM_OP_REG \
                and ops[1].type == ARM_OP_MEM:
            dest = _name(md, ops[0].reg)
            mem = ops[1].mem
            base_reg = _name(md, mem.base)
            disp = _mem_disp(mem, literals, md)
            vals: set = set()

            # A GOT/PIC-base load supplies a pointer root. Its slot comes from an
            # immediate displacement or a literal-loaded register index.
            if base_reg in pics and disp is not None:
                slot = (pics[base_reg] + disp) & 0xFFFFFFFF
                vals.add(Obj(f"mem[{slot:#010x}]"))

            # Stack spills/reloads use a stable offset from function-entry SP.
            base_syms = syms.get(base_reg, set())
            stack_base = next((x.frame_off for x in base_syms if isinstance(x, StackPtr)), None)
            if base_reg == "sp":
                stack_base = sp_delta
            if stack_base is not None and disp is not None:
                vals.update(stack.get(stack_base + disp, set()))

            if disp is not None:
                for base in base_syms:
                    if isinstance(base, Obj):
                        sub_off = base.sub_off + disp
                        # A nonzero field can be either an embedded vptr or a pointer
                        # to a sub-object. Keep both until the next dereference resolves it.
                        if disp != 0:
                            vals.add(Obj(base.origin, sub_off))
                        vals.add(VPtr(base.origin, sub_off, ins.address))
                    elif isinstance(base, VPtr):
                        vals.add(SlotFn(base.origin, base.sub_off, disp,
                                        base.load_site, ins.address))

            if vals:
                new_sym = (dest, vals)

        elif stem in ("mov", "movs", "mov.w") and len(ops) == 2 \
                and ops[0].type == ARM_OP_REG and ops[1].type == ARM_OP_REG:
            dest, src = _name(md, ops[0].reg), _name(md, ops[1].reg)
            if src in syms:
                new_sym = (dest, set(syms[src]))
            if src in literals:
                new_literal = (dest, literals[src])
            if src in pics:
                new_pic = (dest, pics[src])
            if src == "sp":
                new_sym = (dest, {StackPtr(sp_delta)})

        elif stem.startswith("add") and ops and ops[0].type == ARM_OP_REG \
                and any(o.type == ARM_OP_REG and _name(md, o.reg) == "pc" for o in ops[1:]):
            dest = _name(md, ops[0].reg)
            if dest in literals:
                # Thumb ADD Rd,PC is site+4 without PC alignment.
                new_pic = (dest, (literals[dest] + ins.address + 4) & 0xFFFFFFFF)

        elif stem in ("add", "adds", "add.w", "sub", "subs", "sub.w"):
            if ops and ops[0].type == ARM_OP_REG:
                dest = _name(md, ops[0].reg)
                imm = next((int(o.imm) for o in reversed(ops) if o.type == ARM_OP_IMM), None)
                src = None
                if len(ops) >= 2 and ops[1].type == ARM_OP_REG:
                    src = _name(md, ops[1].reg)
                elif len(ops) == 2 and ops[1].type == ARM_OP_IMM:
                    src = dest
                if imm is not None and src is not None:
                    amount = -imm if stem.startswith("sub") else imm
                    vals = {_sym_add(v, amount) for v in syms.get(src, set())}
                    vals.discard(None)
                    if vals:
                        new_sym = (dest, vals)
                    if src in pics:
                        new_pic = (dest, (pics[src] + amount) & 0xFFFFFFFF)
                    if src in literals:
                        new_literal = (dest, (literals[src] + amount) & 0xFFFFFFFF)

        # Stores to stack preserve PRE-state symbolic roots. PUSH/STMDB are handled likewise.
        if stem.startswith("str") and len(ops) >= 2 and ops[0].type == ARM_OP_REG \
                and ops[1].type == ARM_OP_MEM:
            mem = ops[1].mem
            bname = _name(md, mem.base)
            disp = _mem_disp(mem, literals, md)
            base_off = sp_delta if bname == "sp" else next(
                (v.frame_off for v in syms.get(bname, set()) if isinstance(v, StackPtr)), None)
            if base_off is not None and disp is not None:
                src = _name(md, ops[0].reg)
                stack_writes.append((base_off + disp, set(syms.get(src, set()))))

        if stem in ("push", "stmdb") and (stem == "push" or
                (ops and ops[0].type == ARM_OP_REG and _name(md, ops[0].reg) == "sp")):
            regs = ops if stem == "push" else ops[1:]
            new_base = sp_after
            for i, op in enumerate(regs):
                if op.type == ARM_OP_REG:
                    stack_writes.append((new_base + 4 * i,
                                         set(syms.get(_name(md, op.reg), set()))))

        if stem in ("pop", "ldmia") and (stem == "pop" or
                (ops and ops[0].type == ARM_OP_REG and _name(md, ops[0].reg) == "sp")):
            regs = ops if stem == "pop" else ops[1:]
            load_base = sp_delta
            # A POP's loaded registers are computed before their architectural writes.
            for i, op in enumerate(regs):
                if op.type == ARM_OP_REG:
                    vals = set(stack.get(load_base + 4 * i, set()))
                    if vals:
                        reload_syms.append((_name(md, op.reg), vals))

        # (3) Invalidate all architecturally written registers, plus caller-saved on calls.
        for reg in written:
            syms.pop(reg, None)
            literals.pop(reg, None)
            pics.pop(reg, None)
        is_call = stem in ("bl", "blx")
        if is_call:
            for reg in CALLER_SAVED:
                syms.pop(reg, None)
                literals.pop(reg, None)
                pics.pop(reg, None)
            # A call result may be a pointer. Retain this origin only if later loads
            # use it as an object/vptr chain; the scanner never treats the call itself
            # as a virtual dispatch.
            if ops and ops[0].type == ARM_OP_IMM:
                ret_root = f"ret({ops[0].imm & ~1:#010x})@{ins.address:#010x}"
                new_sym = ("r0", {Obj(ret_root)})
            elif stem == "blx" and ops and ops[0].type == ARM_OP_REG:
                new_sym = ("r0", {Obj(f"ret-indirect@{ins.address:#010x}")})

        # (4) Apply computed bindings after invalidation.
        if new_sym:
            syms[new_sym[0]] = set(new_sym[1])
        for reg, vals in reload_syms:
            syms[reg] = set(vals)
        if new_literal:
            literals[new_literal[0]] = new_literal[1]
        if new_pic:
            pics[new_pic[0]] = new_pic[1]
        for off, vals in stack_writes:
            stack[off] = vals
        sp_delta = sp_after
        syms["sp"] = {StackPtr(sp_delta)}

    return rows


def scan(img: bytes, md, byva: dict[int, dict], cap: int = CAP,
         functions: set[int] | None = None) -> list[dict]:
    anchors = set(byva)
    rows = []
    for va in sorted(byva):
        if functions is not None and va not in functions:
            continue
        f = byva[va]
        size = int(f.get("size") or 0)
        if size <= 0 or size > cap:
            continue
        rows.extend(scan_function(img, md, f, anchors, cap))
    rows.sort(key=lambda row: (row["function"], row["site"], row["slot_off"], row["sub_off"]))
    return rows


def _fmt_row(row: dict, byva: dict[int, dict]) -> str:
    f = byva.get(row["function"], {})
    name = f.get("name") or ""
    hint = (f.get("class_hints") or [""])[0]
    return (f"func {row['function']:#010x} site {row['site']:#010x} "
            f"{row['call']} {row['target_reg']} slot={row['slot_off']:#x} "
            f"sub={row['sub_off']:#x} obj={row['object_origin']} "
            f"vptr@{row['vptr_site']:#010x} {name} {hint}").rstrip()


def cmd_scan(args) -> int:
    img, md, (_, byva) = load(), md_thumb(), _funcs()
    rows = scan(img, md, byva, args.cap)
    counts = collections.Counter(row["slot_off"] for row in rows)
    print(f"virtual-dispatch-shaped sites: {len(rows)} in {len(byva):,} anchored functions")
    print("top slot offsets:")
    for slot, count in counts.most_common(args.limit):
        print(f"  slot {slot:#x}: {count}")
    print("\nsites:")
    for row in rows[:args.limit]:
        print("  " + _fmt_row(row, byva))
    return 0


def cmd_find_slot(args) -> int:
    want = int(args.bytes, 0)
    img, md, (_, byva) = load(), md_thumb(), _funcs()
    rows = [row for row in scan(img, md, byva, args.cap) if row["slot_off"] == want]
    print(f"slot offset {want:#x}: {len(rows)} site(s)")
    for row in rows[:args.limit]:
        print("  " + _fmt_row(row, byva))
    return 0


def cmd_about_func(args) -> int:
    want = int(args.va, 0)
    img, md, (_, byva) = load(), md_thumb(), _funcs()
    f = byva.get(want)
    if f is None:
        print(f"function {want:#010x}: not in functions.json")
        return 1
    rows = scan(img, md, byva, args.cap, functions={want})
    print(f"function {want:#010x} size={int(f.get('size') or 0):#x} "
          f"name={f.get('name') or '-'} dispatches={len(rows)}")
    for row in rows:
        print("  " + _fmt_row(row, byva))
    return 0


def cmd_selftest(_args) -> int:
    img, md, (_, byva) = load(), md_thumb(), _funcs()
    controls = {0x635E3C50, 0x635E3C6C, 0x635F7344, 0x63690584, 0x6374B6C4}
    rows = scan(img, md, byva, _args.cap, functions=controls)
    bysite = collections.defaultdict(list)
    for row in rows:
        bysite[row["site"]].append(row)

    gates: list[tuple[str, bool, str]] = []
    hit_308 = [r for r in bysite.get(0x635E3C60, []) if r["slot_off"] == 0x308]
    gates.append(("shape gate (not R15 — see audit A1): 0x635e3c50 slot +0x308",
                  bool(hit_308), f"{len(hit_308)} row(s)"))
    hit_30c = [r for r in bysite.get(0x635E3C7C, []) if r["slot_off"] == 0x30C]
    gates.append(("shape gate (not R15 — see audit A1): 0x635e3c6c slot +0x30c",
                  bool(hit_30c), f"{len(hit_30c)} row(s)"))
    hit_slot0 = [r for r in bysite.get(0x635F7358, []) if r["slot_off"] == 0]
    gates.append(("R15 positive (real object, unresolved target): 0x635f7358 double-deref slot 0",
                  bool(hit_slot0), f"{len(hit_slot0)} row(s)"))
    subobj = [r for r in hit_308 if r["sub_off"] == 0x14]
    gates.append(("shape gate (not R15 — see audit A1): +0x14 vptr offset retained",
                  bool(subobj), f"{len(subobj)} row(s)"))
    gates.append(("direct-bl negative: 0x635f734c is not a dispatch site",
                  0x635F734C not in bysite, "no event at direct BL"))
    impossible = [r for r in rows if r["slot_off"] == 0x7FC]
    gates.append(("R14 negative: impossible slot +0x7fc has no control hits",
                  not impossible, f"{len(impossible)} row(s)"))
    callback = [r for r in bysite.get(0x63690646, []) if r["slot_off"] == 0]
    gates.append(("single-deref callback at 0x63690646 is not slot 0",
                  not callback, f"{len(callback)} slot-zero row(s)"))
    # The strongest control available: both ends are RTTI-named and the slot is
    # populated in the raw image. Object r0 and the slot target 0x63cbbb2a are both
    # tagged N3VDF17SubsystemAccessorE; vtable 0x646b57b0 has all 825 slots filled
    # with Thumb code pointers, and +0x904 holds 0x63cbbb2b (`adds r0,#4; bx lr`).
    # Unlike the 0x635e3c50/0x635e3c6c pair, this control cannot be satisfied by a
    # chain that walks the LIRO image header into a zero word (wave 25 audit, A1).
    vdf = [r for r in bysite.get(0x6374B6CE, [])
           if r["slot_off"] == 0x904 and r["sub_off"] == 0]
    gates.append(("R15 positive (class-confirmed, populated slot): "
                  "0x6374b6c4 dispatches slot +0x904",
                  bool(vdf), f"{len(vdf)} row(s)"))

    ok = True
    print("vdispatch selftest")
    for label, passed, detail in gates:
        print(f"  [{'PASS' if passed else 'FAIL'}] {label}  {detail}")
        ok &= passed
    print(f"\nSELFTEST {'PASS' if ok else 'FAIL'}")
    return 0 if ok else 1


def main() -> int:
    parser = argparse.ArgumentParser()
    subs = parser.add_subparsers(dest="cmd", required=True)
    def add_cap(sub):
        sub.add_argument("--cap", type=lambda x: int(x, 0), default=CAP)
        return sub

    add_cap(subs.add_parser("selftest"))
    p = add_cap(subs.add_parser("scan"))
    p.add_argument("--limit", type=int, default=60)
    p = add_cap(subs.add_parser("find-slot"))
    p.add_argument("bytes")
    p.add_argument("--limit", type=int, default=100)
    p = add_cap(subs.add_parser("about-func"))
    p.add_argument("va")
    args = parser.parse_args()
    if args.cap <= 0 or args.cap > 0x10000:
        parser.error("--cap must be in 1..0x10000")
    return {"selftest": cmd_selftest, "scan": cmd_scan,
            "find-slot": cmd_find_slot, "about-func": cmd_about_func}[args.cmd](args)


if __name__ == "__main__":
    raise SystemExit(main())
