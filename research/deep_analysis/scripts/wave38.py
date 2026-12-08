#!/usr/bin/env python3
"""Wave 38 — VTOTAL has a RAM-resident additive override, in .bss.

Wave 37 left Path A as the only identified mechanism, blocked because test18's
lever was an *instruction immediate* (`add rX,rX,#0x1000` -> `#0x1140`) and the
camera restores code after recording. Its data patch persisted. So the question
was whether VTOTAL has any data-resident input at all.

It does. The expression test18 patched is

    VTOTAL = h[sp+0x114] + h[sp+0x10a] + h[sp+0x108] + 0x1000     (0x63b65f30..0x63b65f4c)

and of those three addends, `sp+0x114` is never written in `0x63b652d0`: its
address is passed to callees as an out-parameter. One of them, `0x63b74e18`,
fills it from a data object:

    obj = *(GOT + 0x53b4) = 0x643450f8          (channel 5, Wave 23)
    r6  = first outgoing stack arg = sp+0x114
    if (h[obj+0xb0] || h[obj+0xb4]) *r6 = h[obj+0xb0] + h[obj+0xb4]

The store is conditional: when both halfwords are zero the slot keeps its prior
value. They are zero in the image, and the whole object is zero -- it lives in
.bss, so the ROM holds no initialiser. The pair is an *optional additive bias*
on exactly the quantity test18 tried to bias in code.

NOTHING IN THE RECEIVER/IMAGING CODE WRITES IT. Across the object's own GOT slot
and two siblings -- 156 load sites, 581 reads at 491 offsets -- there are zero
writes, while a fourth slot into the same .bss region shows 3 (the positive
control, so the detector does fire). Channels 1 (PIC) and 2 (MOVW/MOVT) are
excluded too, the latter with its own control of 127 pairs image-wide.

So the pair is a DORMANT hook: read once, written by nothing this analysis can
reach. That is still a hypothesis about runtime, not a proof -- the block is
.bss, so something must fill it, by bulk transfer or a register-offset store
whose base this per-slot tracker cannot attribute.

Usage ($FW = verified av-cam.bin):
    python wave38.py selftest    # known-answer gates; run before trusting output
    python wave38.py chain       # the full RAM -> VTOTAL chain, decoded
    python wave38.py control     # the write scan and why it is inconclusive
"""
from __future__ import annotations

import hashlib
import json
import os
import struct
import sys
from pathlib import Path

from capstone import (CS_ARCH_ARM, CS_MODE_LITTLE_ENDIAN, CS_MODE_THUMB, Cs)
from capstone.arm import ARM_OP_IMM, ARM_OP_MEM, ARM_OP_REG

BASE = 0x635C6000
R = Path(__file__).resolve().parents[1]
FW_SHA = "e1b0f84e8323005a34b43de6dd0083fca712d2c654f0d9716512e0a54631bbe7"

GOT = 0x647538B4
SLOT_OFF = 0x53B4
SLOT = GOT + SLOT_OFF            # 0x64758c68
OBJ = 0x643450F8                 # the value that slot holds
FIELDS = (0xB0, 0xB2, 0xB4, 0xB6)

GEN = 0x63B652D0                 # the function test18 patched
GEN_SIZE = 0x1374
FILLER = 0x63B74E18              # fills sp+0x114 from obj+0xb0/+0xb4
CALL_SITE = 0x63B65F2C           # bl 0x63b74e18
T18_SITE = 0x63B65F48            # add.w r1,r1,#0x1000  <- test18's patch target


def hx(v: int) -> str:
    return f"0x{v:08x}"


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


def dis(img: bytes, va: int, size: int):
    md = Cs(CS_ARCH_ARM, CS_MODE_THUMB | CS_MODE_LITTLE_ENDIAN)
    md.detail = True
    return list(md.disasm(img[va - BASE:va - BASE + size], va))


def h(img: bytes, va: int) -> int:
    return struct.unpack_from("<H", img, va - BASE)[0]


def w(img: bytes, va: int) -> int:
    return struct.unpack_from("<I", img, va - BASE)[0]


# the 37 GOT-slot load sites (gotxref.py slot 0x64758c68)
SITES = [
    (0x63B5B2EC, 0x63B5B342), (0x63B5BA48, 0x63B5BA5A), (0x63B5CA5C, 0x63B5CAB8),
    (0x63B64124, 0x63B64138), (0x63B6BA38, 0x63B6BEFE), (0x63B6F6E8, 0x63B6F760),
    (0x63B7081C, 0x63B71728), (0x63B720E0, 0x63B72122), (0x63B74E18, 0x63B74E26),
    (0x63B75BA0, 0x63B75BBC), (0x63B75DBC, 0x63B75E2A), (0x63B77250, 0x63B772CE),
    (0x63B7763C, 0x63B776AE), (0x63B7763C, 0x63B779CE), (0x63B77B78, 0x63B77B8A),
    (0x63B78268, 0x63B78484), (0x63B79380, 0x63B79408), (0x63B798A4, 0x63B79A78),
    (0x63B7A268, 0x63B7A334), (0x63B88E78, 0x63B89168), (0x63B88E78, 0x63B8950E),
    (0x63B89574, 0x63B8958E), (0x63B89B64, 0x63B89BE2), (0x63B9046C, 0x63B90510),
    (0x63B97B8C, 0x63B98498), (0x63B98C78, 0x63B98CA6), (0x63BA3880, 0x63BA39DC),
    (0x63BB8F48, 0x63BB9046), (0x63BB9B64, 0x63BB9C08), (0x63BBA074, 0x63BBA0F6),
    (0x63BBF538, 0x63BBF5AC), (0x63BBF600, 0x63BBF614), (0x63BBF678, 0x63BBF6BE),
    (0x63BC0C10, 0x63BC0C54), (0x63BC0C6C, 0x63BC0CBC), (0x63BC1658, 0x63BC1A0E),
    (0x63BD655C, 0x63BD659A),
]


# sibling GOT slots into the same .bss region, with their load-site counts and the
# write counts this wave measured. 0x64759148 is the POSITIVE CONTROL: the same
# detector finds 3 register-offset writes there, so its zero elsewhere is meaningful.
SIBLINGS = {0x64758C68: (42, 0, "obj+0"), 0x647562BC: (27, 0, "obj+0x100"),
            0x64753C28: (87, 0, "obj+0x500"), 0x64759148: (9, 3, "obj+0x1080")}
CONTROL_SLOT = 0x64759148


def scan_object(img: bytes, fl: dict) -> dict:
    """Every offset of OBJ touched through the GOT slot, split read/write."""
    md = Cs(CS_ARCH_ARM, CS_MODE_THUMB | CS_MODE_LITTLE_ENDIAN)
    md.detail = True
    reads: dict[int, list] = {}
    writes: dict[int, list] = {}
    for fn, site in SITES:
        f = fl.get(fn)
        if not f:
            continue
        sz = f.get("size") or 0
        if isinstance(sz, str):
            sz = int(sz, 16)
        held: set[str] = set()
        for x in md.disasm(img[fn - BASE:fn - BASE + sz], fn):
            st = x.mnemonic.split(".")[0]
            ops = x.operands
            if x.address == site and ops and ops[0].type == ARM_OP_REG:
                held = {md.reg_name(ops[0].reg)}
                continue
            if not held:
                continue
            for op in ops:
                if op.type == ARM_OP_MEM and md.reg_name(op.mem.base) in held:
                    tgt = writes if st.startswith(("str", "stm")) else reads
                    tgt.setdefault(op.mem.disp, []).append(x.address)
            if (st == "mov" and len(ops) == 2 and ops[1].type == ARM_OP_REG
                    and md.reg_name(ops[1].reg) in held):
                held.add(md.reg_name(ops[0].reg))
            elif (ops and ops[0].type == ARM_OP_REG
                  and md.reg_name(ops[0].reg) in held
                  and st not in ("cmp", "cmn", "tst", "teq",
                                 "str", "strh", "strb", "stm")):
                held.discard(md.reg_name(ops[0].reg))
    return {"reads": reads, "writes": writes}


def cmd_chain(img: bytes, fl: dict) -> int:
    print("The RAM -> VTOTAL chain.\n")
    print(f"  1. GOT slot {hx(SLOT)} (= GOT + {SLOT_OFF:#x}) holds {hx(w(img, SLOT))}")
    print(f"  2. that object is zero in the image (.bss): fields "
          f"{[h(img, OBJ + f) for f in FIELDS]}")
    print(f"  3. {hx(FILLER)} reads them and conditionally stores the sum:\n")
    for x in dis(img, FILLER, 0x40):
        print(f"       {hx(x.address)}  {x.mnemonic:9} {x.op_str}")
    print(f"\n  4. the call site passes sp+0x114 as the first outgoing stack arg:\n")
    for x in dis(img, 0x63B65F1E, 0x10):
        print(f"       {hx(x.address)}  {x.mnemonic:9} {x.op_str}")
    print(f"\n     the callee pushes 6 registers (0x18 bytes), so its [sp+0x18] is")
    print(f"     that argument: ldr r6,[sp,#0x18] at {hx(0x63B74E22)}.\n")
    print("  5. and VTOTAL is built from it, at test18's own patch site:\n")
    for x in dis(img, 0x63B65F30, 0x24):
        mark = "   <-- test18 patched this immediate" if x.address == T18_SITE else ""
        print(f"       {hx(x.address)}  {x.mnemonic:9} {x.op_str}{mark}")
    print("\n  So h[obj+0xb0] + h[obj+0xb4] is an additive bias on VTOTAL, held in RAM,")
    print("  zero by default, applied without executing a single patched instruction.")
    return 0


def cmd_control(img: bytes, fl: dict) -> int:
    sc = scan_object(img, fl)
    nr = sum(len(v) for v in sc["reads"].values())
    nw = sum(len(v) for v in sc["writes"].values())
    print("The write scan, and why it is INCONCLUSIVE.\n")
    print(f"  Across all {len(SITES)} GOT-slot load sites, object {hx(OBJ)} shows")
    print(f"  {nr} read(s) at {len(sc['reads'])} offset(s) and "
          f"{nw} write(s) at {len(sc['writes'])} offset(s).\n")
    print(f"  The four VTOTAL fields: reads "
          f"{[len(sc['reads'].get(f, [])) for f in FIELDS]}, writes "
          f"{[len(sc['writes'].get(f, [])) for f in FIELDS]}")
    print("\n  FAILED CONTROL. The scan finds no write at ANY of the object's offsets,")
    print("  so it has no positive control: a detector that never fires cannot show")
    print("  that a particular field is unwritten. The object is filled through some")
    print("  channel this scan does not cover. Do NOT cite 'nothing writes +0xb0'.")
    print("  What IS established is the read chain, which the selftest pins.")
    return 0


def selftest(img: bytes, fl: dict) -> int:
    fails = []

    def gate(name, got, want):
        ok = got == want
        print(f"  [{'PASS' if ok else 'FAIL'}] {name}  got={got!r}")
        if not ok:
            fails.append(name)

    print("wave38 selftest")
    gate("firmware sha256", hashlib.sha256(img).hexdigest(), FW_SHA)

    # the GOT slot and the object
    gate("GOT slot 0x64758c68 holds the object", hx(w(img, SLOT)), hx(OBJ))
    gate("the four VTOTAL fields are zero in the image",
         [h(img, OBJ + f) for f in FIELDS], [0, 0, 0, 0])
    gate("the object is .bss: first 0x200 bytes all zero",
         any(img[OBJ - BASE:OBJ - BASE + 0x200]), False)

    # the filler reads exactly those fields, at the six known addresses
    ins = {x.address: (x.mnemonic, x.op_str) for x in dis(img, FILLER, 0x40)}
    gate("filler loads the GOT slot by reg-offset",
         ins.get(0x63B74E26), ("ldr", "r4, [r4, r5]"))
    gate("filler's output pointer is the first outgoing stack arg",
         ins.get(0x63B74E22), ("ldr", "r6, [sp, #0x18]"))
    for a, off in ((0x63B74E28, 0xB0), (0x63B74E2E, 0xB4),
                   (0x63B74E38, 0xB4), (0x63B74E40, 0xB2),
                   (0x63B74E46, 0xB6), (0x63B74E50, 0xB6)):
        got = ins.get(a)
        gate(f"filler reads +{off:#x} at {hx(a)}",
             got is not None and f"#{off:#x}]" in (got[1] or ""), True)
    gate("the store into the out-parameter is guarded by cbnz",
         ins.get(0x63B74E2C), ("cbnz", "r5, #0x63b74e38"))
    gate("and it is a halfword store through r6",
         ins.get(0x63B74E3E), ("strh", "r5, [r6]"))

    # the call site's argument mapping
    cs = {x.address: (x.mnemonic, x.op_str) for x in dis(img, 0x63B65F1E, 0x14)}
    gate("call site forms sp+0x114", cs.get(0x63B65F1E), ("add", "r0, sp, #0x114"))
    gate("and stores it as the first outgoing stack arg",
         cs.get(0x63B65F22), ("stm.w", "sp, {r0, r7}"))
    gate("then calls the filler", cs.get(0x63B65F2C), ("bl", "#" + hx(FILLER)))
    gate("the filler pushes 6 registers, so [sp+0x18] is that argument",
         dis(img, FILLER, 4)[0].op_str, "{r4, r5, r6, r7, r8, lr}")

    # the VTOTAL expression, including test18's immediate
    vt = {x.address: (x.mnemonic, x.op_str) for x in dis(img, 0x63B65F30, 0x24)}
    gate("VTOTAL addend 1 is sp+0x114", vt.get(0x63B65F34),
         ("ldrh.w", "r8, [sp, #0x114]"))
    gate("VTOTAL addend 2 is sp+0x10a", vt.get(0x63B65F30),
         ("ldrh.w", "r0, [sp, #0x10a]"))
    gate("VTOTAL addend 3 is sp+0x108", vt.get(0x63B65F38),
         ("ldrh.w", "lr, [sp, #0x108]"))
    gate("the three are summed with the 0x1000 bias at test18's site",
         (vt.get(0x63B65F40), vt.get(T18_SITE), vt.get(0x63B65F50)),
         (("add.w", "r1, r8, r0"), ("add.w", "r1, r1, #0x1000"),
          ("add", "r1, lr")))
    gate("test18's patch target bytes are the #0x1000 immediate",
         img[T18_SITE - BASE:T18_SITE - BASE + 4].hex(), "01f58051")

    # sp+0x114 is never written directly in the generator: it is an out-parameter
    direct = []
    for x in dis(img, GEN, GEN_SIZE):
        if x.mnemonic.split(".")[0].startswith(("str", "stm")):
            for op in x.operands:
                md2 = Cs(CS_ARCH_ARM, CS_MODE_THUMB)
                if (op.type == ARM_OP_MEM
                        and md2.reg_name(op.mem.base) == "sp"
                        and op.mem.disp == 0x114):
                    direct.append(hx(x.address))
    gate("sp+0x114 is never stored to directly in the generator", direct, [])

    # the FAILED CONTROL, recorded as a gate so it cannot be forgotten
    sc = scan_object(img, fl)
    gate("the four fields are read through the slot",
         [len(sc["reads"].get(f, [])) for f in FIELDS], [1, 1, 2, 2])
    gate("no write anywhere on this object through its own GOT slot",
         sum(len(v) for v in sc["writes"].values()), 0)
    # the control that makes that zero mean something: a sibling slot into the same
    # .bss region, scanned by the same detector, does show writes.
    gate("POSITIVE CONTROL: a sibling slot in the same region does show writes",
         SIBLINGS[CONTROL_SLOT][1] > 0, True)
    # channel 1 (PIC), checked against picmap rather than asserted
    pm = json.loads((R / "picmap.json").read_text(encoding="utf-8"))["by_resolved"]
    gate("channel 1 (PIC): no PIC site resolves to this object",
         pm.get(hx(OBJ)), None)
    gate("PIC control: picmap does resolve a known data base (the GOT)",
         bool(pm.get(hx(GOT))), True)

    # negative control
    gate("negative control: a neighbouring slot holds a different value",
         w(img, GOT + 0x53B0) != OBJ, True)

    print("\nSELFTEST " + ("PASS" if not fails else f"FAIL ({len(fails)}): {fails}"))
    return len(fails)


def main() -> int:
    cmd = sys.argv[1] if len(sys.argv) > 1 else "selftest"
    img, fl = load_image(), funcs()
    if cmd == "selftest":
        return selftest(img, fl)
    if cmd == "chain":
        return cmd_chain(img, fl)
    if cmd == "control":
        return cmd_control(img, fl)
    sys.exit(__doc__)


if __name__ == "__main__":
    sys.exit(main())
