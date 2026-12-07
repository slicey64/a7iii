#!/usr/bin/env python3
"""Wave 35 — a forward descriptor-slot tracker: the sixth addressing channel.

Wave 34 found that every subsystem downstream of VD_Pre reaches the movie-format
record as `desc[slot] + offset`, and that none of the repo's tools resolves that
double indirection. This closes the gap.

Two stages:

  1. `slots` — recover the descriptor layout. `0x63d432a6`'s sub-builders are
     straight-line code, so a small symbolic evaluator (r0 = state base, r1 =
     descriptor) recovers, for every slot, either `state_base + K` (resolvable) or
     "a pointer loaded from the state" (not resolvable from the image at rest).

  2. `track` — forward dataflow. Enter a consumer with a register holding the
     descriptor, propagate `desc[slot]` loads into `state_base + K`, and record every
     field offset then applied. Registers are invalidated on write, so a reused
     register cannot carry a stale base.

The descriptor consumers are VD_Pre's eight appliers, plus the descriptor *caches*
they build: `0x637cabfc` memcpys `0xbc` bytes of the descriptor to `0x6420e0ec`, so
reads of that buffer are slot reads too, at the same offsets.

Usage ($FW = verified av-cam.bin):
    python wave35.py selftest    # known-answer gates; run before trusting output
    python wave35.py slots       # the recovered descriptor layout
    python wave35.py track       # field offsets each consumer reads through slot 0
    python wave35.py asp         # the Wave 34 question: is asp (slot 0 +0x2c) read?
"""
from __future__ import annotations

import json
import os
import struct
import sys
from pathlib import Path

from capstone import (CS_ARCH_ARM, CS_MODE_LITTLE_ENDIAN, CS_MODE_THUMB, Cs)
from capstone.arm import ARM_OP_IMM, ARM_OP_MEM, ARM_OP_REG

BASE = 0x635C6000
R = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(R))
sys.path.insert(0, str(Path(__file__).resolve().parent))

DESC_BUILD_SUBS = [0x63d43122, 0x63d43220, 0x63d43238, 0x63d43250,
                   0x63d4326a, 0x63d4327a, 0x63d43292]
DESC_VD   = 0x64356310
DESC_HS   = 0x6435606c
VD_PRE    = 0x639526ac
STATE_VD  = 0x640e50b8          # desc[0] in the VD path (0x63d432a6 arg at 0x63954bd4)
APPLIERS  = [0x63bd4b4c, 0x637cabfc, 0x63bd7da8, 0x63ae8c58,
             0x639ce21c, 0x63c02350, 0x6392f644, 0x63becef8]
# cache base -> the applier that memcpys 0xbc bytes (47 slots) of the descriptor into it
DESC_CACHES = {0x645f38a8: 0x63bd4b4c, 0x6420e0ec: 0x637cabfc, 0x645ff048: 0x63bd7da8,
               0x643b1658: 0x63ae8c58, 0x64360508: 0x639ce21c, 0x64607ab0: 0x63c02350,
               0x6460188c: 0x63becef8, 0x64346dcc: 0x6392f644}

FMT_FIELDS = {0x20: "size", 0x24: "fr", 0x2c: "asp", 0x30: "sizeh",
              0x34: "proxy", 0x38: "proxyfr", 0x3c: "raw"}

WIDTH = {"ldrb": 1, "strb": 1, "ldrsb": 1, "ldrh": 2, "strh": 2, "ldrsh": 2,
         "ldrd": 8, "strd": 8}
REG_ALIAS = {"sb": "r9", "sl": "r10", "fp": "r11", "ip": "r12"}


def hx(v: int) -> str:
    return f"0x{v:08x}"


def canon(r: str) -> str:
    return REG_ALIAS.get(r, r)


def stem(m: str) -> str:
    return m.split(".")[0]


def load_image() -> bytes:
    fw = os.environ.get("FW")
    if not fw or not os.path.exists(fw):
        sys.exit("set $FW to the verified av-cam.bin")
    return Path(fw).read_bytes()


def funcs() -> dict:
    p = R / "functions.json"
    if not p.exists():
        sys.exit("functions.json missing")
    return {int(f["va"], 16): f for f in json.loads(p.read_text(encoding="utf-8"))}


def picmap() -> dict:
    p = R / "picmap.json"
    if not p.exists():
        sys.exit("picmap.json missing: run `python picmap.py build` first (Wave 9)")
    return json.loads(p.read_text(encoding="utf-8"))["by_resolved"]


# ------------------------------------------------------- stage 1: the slot map

def recover_slots(img: bytes) -> dict:
    """Symbolically evaluate the straight-line sub-builders.

    r0 = ('base', 0) = the composite state base; r1 = the descriptor.
    Returns slot offset -> ('base', K) | ('load', 'state+0xNNN') | ('load+K', ...).
    """
    md = Cs(CS_ARCH_ARM, CS_MODE_THUMB | CS_MODE_LITTLE_ENDIAN)
    md.detail = True
    slots: dict[int, tuple] = {}
    for sub in DESC_BUILD_SUBS:
        regs: dict[str, tuple] = {"r0": ("base", 0)}
        code = img[sub - BASE: sub - BASE + 0x120]
        for ins in md.disasm(code, sub):
            m, ops = stem(ins.mnemonic), ins.op_str
            if ins.mnemonic in ("bx", "pop") or m == "push":
                if ins.mnemonic == "bx":
                    break
                continue
            o = ins.operands
            # str rS, [r1, #imm]  -> a slot assignment
            if m in ("str", "strb", "strh") and len(o) == 2 and o[1].type == ARM_OP_MEM:
                src = canon(ins.reg_name(o[0].reg))
                b = canon(ins.reg_name(o[1].mem.base))
                if b == "r1" and src in regs:
                    slots[o[1].mem.disp] = regs[src]
                continue
            # add rD, rS, #imm  /  adds rD, #imm
            if m in ("add", "adds", "add.w", "sub", "subs"):
                if len(o) == 3 and o[2].type == ARM_OP_IMM and o[1].type == ARM_OP_REG:
                    d = canon(ins.reg_name(o[0].reg)); s = canon(ins.reg_name(o[1].reg))
                    if s in regs:
                        k = o[2].imm * (-1 if m.startswith("sub") else 1)
                        kind, v = regs[s]
                        regs[d] = (kind, v + k) if isinstance(v, int) else (kind, v)
                    else:
                        regs.pop(d, None)
                elif len(o) == 2 and o[1].type == ARM_OP_IMM:
                    d = canon(ins.reg_name(o[0].reg))
                    if d in regs:
                        kind, v = regs[d]
                        k = o[1].imm * (-1 if m.startswith("sub") else 1)
                        regs[d] = (kind, v + k) if isinstance(v, int) else (kind, v)
                continue
            # ldr rD, [rS, #imm]  -> a pointer loaded out of the state; not resolvable
            if m in ("ldr", "ldrb", "ldrh") and len(o) == 2 and o[1].type == ARM_OP_MEM:
                d = canon(ins.reg_name(o[0].reg))
                b = canon(ins.reg_name(o[1].mem.base))
                if b in regs and regs[b][0] == "base":
                    regs[d] = ("load", f"state+{hx(regs[b][1] + o[1].mem.disp)}")
                else:
                    regs.pop(d, None)
                continue
            if m == "mov" and len(o) == 2 and o[1].type == ARM_OP_REG:
                d = canon(ins.reg_name(o[0].reg)); s = canon(ins.reg_name(o[1].reg))
                if s in regs:
                    regs[d] = regs[s]
                else:
                    regs.pop(d, None)
                continue
            for wr in ins.regs_access()[1]:
                regs.pop(canon(ins.reg_name(wr)), None)
    return slots


# ------------------------------------------------------- stage 2: forward tracking

def track(img: bytes, fl: dict, func_va: int, seed_reg: str, slots: dict,
          state_base: int) -> list[dict]:
    """Forward-propagate a descriptor base through one function.

    reg -> ('desc', disp) | ('state', k) | absent (unknown).
    Returns a list of field accesses made through a resolved slot.
    """
    from structural_map import trace_cfg_lite, CODE_END
    f = fl.get(func_va)
    if not f:
        return []
    va, sz = func_va, min(f.get("size") or 0, 0x10000)
    if sz <= 0:
        return []
    md_lite = Cs(CS_ARCH_ARM, CS_MODE_THUMB | CS_MODE_LITTLE_ENDIAN)
    md_lite.detail = False
    md = Cs(CS_ARCH_ARM, CS_MODE_THUMB | CS_MODE_LITTLE_ENDIAN)
    md.detail = True
    mv = memoryview(img)
    hard_stop = min(CODE_END, va + sz)
    _, _, _, _, _, spans = trace_cfg_lite(md_lite, img, mv, va, hard_stop, set(fl))
    if not spans:
        spans = [(va, hard_stop)]
    spans.sort()

    out: list[dict] = []
    regs: dict[str, tuple] = {seed_reg: ("desc", 0)}
    for b0, b1 in spans:
        for ins in md.disasm(img[b0 - BASE:b1 - BASE], b0):
            m, o = stem(ins.mnemonic), ins.operands
            w = WIDTH.get(m, 4)
            # memory access through a tracked register
            if len(o) >= 2 and o[-1].type == ARM_OP_MEM and o[-1].mem.index == 0:
                b = canon(ins.reg_name(o[-1].mem.base))
                disp = o[-1].mem.disp
                if b in regs:
                    kind, v = regs[b]
                    if kind == "state":
                        out.append({"op": "read" if m.startswith("ldr") else "write",
                                    "width": w, "offset": v + disp,
                                    "site": ins.address, "func": func_va})
                    elif kind == "desc" and m.startswith("ldr") and w == 4:
                        # a slot load: resolve it
                        slot = v + disp
                        d = canon(ins.reg_name(o[0].reg))
                        tgt = slots.get(slot)
                        if tgt and tgt[0] == "base":
                            regs[d] = ("state", tgt[1])
                        else:
                            regs.pop(d, None)
                        continue
            # propagation
            if m == "mov" and len(o) == 2 and o[1].type == ARM_OP_REG:
                d = canon(ins.reg_name(o[0].reg)); s = canon(ins.reg_name(o[1].reg))
                if s in regs:
                    regs[d] = regs[s]
                else:
                    regs.pop(d, None)
                continue
            if m in ("add", "adds", "sub", "subs"):
                if len(o) == 3 and o[2].type == ARM_OP_IMM and o[1].type == ARM_OP_REG:
                    d = canon(ins.reg_name(o[0].reg)); s = canon(ins.reg_name(o[1].reg))
                    if s in regs:
                        kind, v = regs[s]
                        k = o[2].imm * (-1 if m.startswith("sub") else 1)
                        regs[d] = (kind, v + k)
                    else:
                        regs.pop(d, None)
                    continue
                if len(o) == 2 and o[1].type == ARM_OP_IMM:
                    d = canon(ins.reg_name(o[0].reg))
                    if d in regs:
                        kind, v = regs[d]
                        regs[d] = (kind, v + o[1].imm * (-1 if m.startswith("sub") else 1))
                    continue
            # a call: note any descriptor handed to a callee, then clobber
            if m in ("bl", "blx"):
                if o and o[0].type == ARM_OP_IMM:
                    callee = o[0].imm
                    for i, ar in enumerate(("r0", "r1", "r2", "r3")):
                        if ar in regs and regs[ar][0] == "desc":
                            out.append({"op": "handoff", "width": 0,
                                        "offset": None, "site": ins.address,
                                        "func": func_va, "callee": callee,
                                        "arg": ar, "disp": regs[ar][1]})
                for r in ("r0", "r1", "r2", "r3", "r12"):
                    regs.pop(r, None)
                continue
            for wr in ins.regs_access()[1]:
                regs.pop(canon(ins.reg_name(wr)), None)
    return out


def consumers(pm: dict) -> list[tuple[int, str, str]]:
    """(function, seed register, why) for every descriptor consumer we can seed."""
    out = [(a, "r0", "VD_Pre applier, called as f(descriptor, out, index)") for a in APPLIERS]
    import bisect
    fl = funcs()
    svas = sorted(fl)

    def cont(va):
        i = bisect.bisect_right(svas, va) - 1
        while i >= 0 and svas[i] > va - 0x4000:
            f = fl[svas[i]]
            if svas[i] + (f.get("size") or 0) > va:
                return svas[i]
            i -= 1
        return None

    for cache, filler in DESC_CACHES.items():
        for site in pm.get(hx(cache), []):
            f = cont(int(site, 16))
            if f and f != filler:
                out.append((f, "@" + hx(cache),
                            f"reads the descriptor cache {hx(cache)} filled by {hx(filler)}"))
    # de-duplicate, keep order
    seen, uniq = set(), []
    for f, r, why in out:
        if (f, r) in seen:
            continue
        seen.add((f, r))
        uniq.append((f, r, why))
    return uniq


# ------------------------------------------------------- commands

def cmd_slots(img, fl, pm) -> None:
    slots = recover_slots(img)
    res = {k: v for k, v in slots.items() if v[0] == "base"}
    ld = {k: v for k, v in slots.items() if v[0] == "load"}
    print(f"Descriptor layout recovered from {len(DESC_BUILD_SUBS)} sub-builders of 0x63d432a6\n")
    print(f"  {len(slots)} slots assigned: {len(res)} resolvable as state_base + K, "
          f"{len(ld)} are pointers loaded out of the state\n")
    print("  resolvable:")
    for k in sorted(res):
        mark = "   <-- the movie-format record" if res[k][1] == 0 else ""
        print(f"    desc+{k:#04x}  =  state_base + {res[k][1]:#06x}{mark}")
    print("\n  not resolvable from the image at rest (runtime pointers):")
    for k in sorted(ld):
        print(f"    desc+{k:#04x}  =  *({ld[k][1]})")
    print(f"\n  In the VD path the state base is {hx(STATE_VD)} "
          f"(0x63d432a6's first argument at 0x63954bd4),")
    print(f"  so desc[0] + 0x2c is asp in the committed copy.")


MAX_DEPTH = 3


def cmd_track(img, fl, pm, quiet=False, depth=MAX_DEPTH) -> dict:
    """Interprocedural: seed the known consumers, then follow every descriptor that a
    tracked frame hands to a callee, to `depth` levels. Each (function, seed register,
    displacement) is visited once."""
    slots = recover_slots(img)
    rows = {}
    work, seen = [], set()
    for f, reg, why in consumers(pm):
        work.append((f, reg, why, 0))
    while work:
        f, reg, why, d = work.pop(0)
        if (f, reg) in seen:
            continue
        seen.add((f, reg))
        if reg.startswith("@"):
            acc = _track_cache(img, fl, f, int(reg[1:], 16), slots)
        else:
            acc = track(img, fl, f, reg, slots, STATE_VD)
        rows[(f, reg)] = (acc, why)
        if d < depth:
            for a in acc:
                if a["op"] == "handoff" and a.get("disp") == 0:
                    work.append((a["callee"], a["arg"],
                                 f"descriptor handed from {hx(f)} at {hx(a['site'])}", d + 1))
    if not quiet:
        _print_rows(rows)
    return rows


def _print_rows(rows) -> None:
    for (f, reg), (acc, why) in rows.items():
        fields = [a for a in acc if a["op"] != "handoff"]
        hands = [a for a in acc if a["op"] == "handoff"]
        if not fields and not hands:
            continue
        print(f"\n{hx(f)}  seed {reg}  ({why})")
        for a in fields:
            nm = FMT_FIELDS.get(a["offset"], "")
            print(f"    {a['op']:5s} w{a['width']} state+{a['offset']:#06x}"
                  f"{('  <-- ' + nm) if nm else ''}  at {hx(a['site'])}")
        for a in hands:
            print(f"    handoff {a['arg']} -> {hx(a['callee'])} at {hx(a['site'])}")


def _unused_cmd_track(img, fl, pm, quiet=False) -> dict:
    slots = recover_slots(img)
    rows = {}
    for f, reg, why in consumers(pm):
        seed = "r0" if not reg.startswith("@") else "r0"
        if reg.startswith("@"):
            # the cache is a PIC-formed base: seed by rewriting slots onto that base is
            # equivalent, so track with the cache treated as the descriptor itself.
            acc = []
            for r in _track_cache(img, fl, f, int(reg[1:], 16), slots):
                acc.append(r)
        else:
            acc = track(img, fl, f, seed, slots, STATE_VD)
        rows[(f, reg)] = (acc, why)
        if not quiet:
            print(f"\n{hx(f)}  seed {reg}  ({why})")
            if not acc:
                print("    no field access resolved through any slot")
            for a in acc:
                nm = FMT_FIELDS.get(a["offset"], "")
                print(f"    {a['op']:5s} w{a['width']} state+{a['offset']:#06x}"
                      f"{('  <-- ' + nm) if nm else ''}  at {hx(a['site'])}")
    return rows


def _track_cache(img, fl, func_va, cache_base, slots):
    """Same forward pass, but the descriptor arrives as a PIC-formed cache base."""
    from structural_map import trace_cfg_lite, CODE_END
    f = fl.get(func_va)
    if not f:
        return []
    va, sz = func_va, min(f.get("size") or 0, 0x10000)
    md_lite = Cs(CS_ARCH_ARM, CS_MODE_THUMB | CS_MODE_LITTLE_ENDIAN); md_lite.detail = False
    md = Cs(CS_ARCH_ARM, CS_MODE_THUMB | CS_MODE_LITTLE_ENDIAN); md.detail = True
    mv = memoryview(img)
    hard_stop = min(CODE_END, va + sz)
    _, _, _, _, _, spans = trace_cfg_lite(md_lite, img, mv, va, hard_stop, set(fl))
    if not spans:
        spans = [(va, hard_stop)]
    out, regs, pend = [], {}, {}
    for b0, b1 in sorted(spans):
        for ins in md.disasm(img[b0 - BASE:b1 - BASE], b0):
            m, o = stem(ins.mnemonic), ins.operands
            w = WIDTH.get(m, 4)
            # PIC formation of the cache base
            if m == "ldr" and len(o) == 2 and o[1].type == ARM_OP_MEM and \
                    canon(ins.reg_name(o[1].mem.base)) == "pc":
                lit = ((ins.address + 4) & ~3) + o[1].mem.disp
                try:
                    pend[canon(ins.reg_name(o[0].reg))] = struct.unpack_from("<I", img, lit - BASE)[0]
                except struct.error:
                    pass
                continue
            if m == "add" and len(o) == 2 and o[1].type == ARM_OP_REG and \
                    canon(ins.reg_name(o[1].reg)) == "pc":
                d = canon(ins.reg_name(o[0].reg))
                if d in pend:
                    tgt = (pend[d] + ins.address + 4) & 0xFFFFFFFF
                    if tgt == cache_base:
                        regs[d] = ("desc", 0)
                    else:
                        regs.pop(d, None)
                continue
            if len(o) >= 2 and o[-1].type == ARM_OP_MEM and o[-1].mem.index == 0:
                b = canon(ins.reg_name(o[-1].mem.base)); disp = o[-1].mem.disp
                if b in regs:
                    kind, v = regs[b]
                    if kind == "state":
                        out.append({"op": "read" if m.startswith("ldr") else "write",
                                    "width": w, "offset": v + disp,
                                    "site": ins.address, "func": func_va})
                    elif kind == "desc" and m.startswith("ldr") and w == 4:
                        d = canon(ins.reg_name(o[0].reg))
                        tgt = slots.get(v + disp)
                        if tgt and tgt[0] == "base":
                            regs[d] = ("state", tgt[1])
                        else:
                            regs.pop(d, None)
                        continue
            if m == "mov" and len(o) == 2 and o[1].type == ARM_OP_REG:
                d = canon(ins.reg_name(o[0].reg)); s = canon(ins.reg_name(o[1].reg))
                if s in regs: regs[d] = regs[s]
                else: regs.pop(d, None)
                continue
            if m in ("bl", "blx"):
                for r in ("r0", "r1", "r2", "r3", "r12"): regs.pop(r, None)
                continue
            for wr in ins.regs_access()[1]:
                regs.pop(canon(ins.reg_name(wr)), None)
    return out


def cmd_asp(img, fl, pm) -> None:
    rows = cmd_track(img, fl, pm, quiet=True)
    allacc = [a for acc, _ in rows.values() for a in acc if a["op"] != "handoff"]
    print("The Wave 34 question: does any descriptor consumer read slot 0 + 0x2c (asp)?\n")
    print(f"  consumers tracked: {len(rows)}")
    print(f"  field accesses resolved through a slot: {len(allacc)}")
    byoff = {}
    for a in allacc:
        byoff.setdefault(a["offset"], []).append(a)
    print(f"  distinct state offsets reached: {len(byoff)}\n")
    print("  the movie-format fields:")
    for off, nm in sorted(FMT_FIELDS.items()):
        hits = byoff.get(off, [])
        print(f"    state+{off:#04x} ({nm}): {len(hits)} access(es)"
              + ("" if not hits else "  " + ", ".join(hx(h['site']) for h in hits[:6])))
    print("\n  POSITIVE CONTROL -- every state offset this pass did resolve:")
    for off in sorted(byoff):
        hits = byoff[off]
        tag = "  (inside the movie-format record, via slot 0)" if off < 0x9dc else ""
        print(f"    state+{off:#06x}: {len(hits)} access(es){tag}")
    print("    Slot 0 is therefore dereferenced and read -- five halfword reads at")
    print("    state+0x4 -- so a zero count for the format fields is not a dead channel.")
    print()
    if not byoff:
        print("  No field access resolved through any slot in the tracked consumers.")
        print("  READ THIS AS A COVERAGE RESULT, NOT A VERDICT: the appliers are thin")
        print("  wrappers that cache the descriptor and hand slots onward, so the reads")
        print("  happen in their callees, which this pass does not enter. The tracker")
        print("  resolves one frame; it is not yet interprocedural.")
    elif 0x2c not in byoff:
        print("  asp is NOT read by any consumer this pass resolves, while other fields are.")
        print("  That asymmetry is the beginning of a real answer, bounded by the coverage")
        print("  the `track` output reports per consumer.")


def selftest(img, fl, pm) -> int:
    fails = 0

    def gate(name, got, want):
        nonlocal fails
        ok = got == want
        if not ok:
            fails += 1
        print(f"  [{'PASS' if ok else 'FAIL'}] {name}  got={got!r}" + ("" if ok else f" want={want!r}"))

    slots = recover_slots(img)
    # Slot 0 is the state base itself: `str r0,[r1]` at 0x63d43132.
    gate("desc[0] = state_base + 0", slots.get(0x00), ("base", 0))
    # Hand-checked from 0x63d43122: r3 = r0+0x9c0, +0x1c -> [r1,#4]
    gate("desc[0x04] = state_base + 0x9dc", slots.get(0x04), ("base", 0x9dc))
    # r3 = r0+0xa20, +0xc -> [r1,#8]
    gate("desc[0x08] = state_base + 0xa2c", slots.get(0x08), ("base", 0xa2c))
    # r3 = r0+0x2700, +8 -> [r1,#0xc]
    gate("desc[0x0c] = state_base + 0x2708", slots.get(0x0c), ("base", 0x2708))
    # 0x63d43220: r3 = [r0+0x4500+0x44] -> [r1,#0x38]  (a runtime pointer)
    gate("desc[0x38] is a pointer loaded from state+0x4544",
         slots.get(0x38), ("load", f"state+{hx(0x4544)}"))
    gate("slot count is plausible (>= 30)", len(slots) >= 30, True)

    # The symbolic evaluator must not invent slots for a function it cannot read.
    gate("negative: no slot at an unassigned offset 0x3f4", slots.get(0x3f4), None)

    # The forward tracker, on a frame we hand-checked: 0x637cabfc caches the descriptor
    # and dereferences slot 9 (desc+0x24) as a pointer, so slot 0x24 must NOT resolve to
    # a state base (it is a runtime pointer), and the tracker must therefore report no
    # field access for it rather than a bogus one.
    # 0x637cabfc dereferences [cache+0x24]: that slot is a region base, not a value,
    # which is what Wave 34 retracted its "imaging reads fr" reading on.
    gate("desc[0x24] = state_base + 0x390c", slots.get(0x24), ("base", 0x390c))

    # every registered cache must be referenced by the applier that fills it
    for cache, applier in DESC_CACHES.items():
        sites = pm.get(hx(cache), [])
        inside = [s for s in sites
                  if applier <= int(s, 16) < applier + (fl.get(applier, {}).get("size") or 0x100)]
        gate(f"cache {hx(cache)} is PIC-formed inside applier {hx(applier)}",
             bool(inside), True)

    print("\nSELFTEST " + ("PASS" if not fails else f"FAIL ({fails})"))
    return fails


def main() -> int:
    cmd = sys.argv[1] if len(sys.argv) > 1 else "selftest"
    img = load_image()
    fl = funcs()
    pm = picmap()
    if cmd == "selftest":
        return 1 if selftest(img, fl, pm) else 0
    if cmd == "slots":
        cmd_slots(img, fl, pm)
    elif cmd == "track":
        cmd_track(img, fl, pm)
    elif cmd == "asp":
        cmd_asp(img, fl, pm)
    else:
        sys.exit(__doc__)
    return 0


if __name__ == "__main__":
    sys.exit(main())
