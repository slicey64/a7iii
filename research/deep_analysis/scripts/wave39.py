#!/usr/bin/env python3
"""Wave 39 — the camera test for the Wave 38 VTOTAL bias: stage 1, read-only.

Wave 38 found that VTOTAL's first addend is an out-parameter filled by
`0x63b74e18` from two halfwords of a .bss object, and that the store happens
only if one of them is non-zero:

    obj = *(GOT + 0x53b4) = 0x643450f8
    if (h[obj+0xb0] || h[obj+0xb4])  *out = h[obj+0xb0] + h[obj+0xb4]
    VTOTAL = h[sp+0x114] + h[sp+0x10a] + h[sp+0x108] + 0x1000

Both halfwords are zero in ROM and no write to them was found on any addressing
channel, so the pair looks like a dormant additive bias -- reachable in RAM,
which is the class of patch test18 showed survives a recording.

**The experiment has to measure before it perturbs**, for a reason worth stating:
the filler *replaces* that addend rather than adding to it. Writing `0xb0 = N`
does not make VTOTAL `normal + N`; it makes the first addend exactly `N`. The
normal value of `sp+0x114` is a stack slot, invisible to a RAM dump, so the
effect of a write is not predictable from the image alone. Stage 1 therefore
reads; stage 2 (a write) is specified in docs/01 and built once stage 1 returns
numbers.

Stage 1 is a new `DUMP` range in the kit's read-only dump library, which reports
the live bytes of the object. This driver verifies that change end to end: the
design entry, the rebuilt library, and the premise it rests on.

Usage ($FW = verified av-cam.bin):
    python wave39.py selftest    # known-answer gates; run before trusting output
    python wave39.py plan        # the two-stage experiment, and how to read it
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import struct
import sys
from pathlib import Path

from capstone import (CS_ARCH_ARM, CS_MODE_ARM, CS_MODE_LITTLE_ENDIAN,
                      CS_MODE_THUMB, Cs)

BASE = 0x635C6000
R = Path(__file__).resolve().parents[1]
REPO = Path(__file__).resolve().parents[3]
KIT = REPO / "windows" / "tools" / "camera_tests" / "K2_open_gate"
DESIGN = KIT / "helper" / "m3og_design.h"
DUMP_SO = KIT / "helper" / "libJit_m3og_dump.so"
M3OG = KIT / "m3og.py"
FW_SHA = "e1b0f84e8323005a34b43de6dd0083fca712d2c654f0d9716512e0a54631bbe7"

GOT = 0x647538B4
SLOT = GOT + 0x53B4
OBJ = 0x643450F8
RANGE_NAME = "vt_bias_obj"
RANGE_LEN = 0x100
FIELDS = (0xB0, 0xB2, 0xB4, 0xB6)
PACKET_LIMIT = 65520


def hx(v: int) -> str:
    return f"0x{v:08x}"


def load_image() -> bytes:
    fw = os.environ.get("FW")
    if not fw or not os.path.exists(fw):
        sys.exit("set $FW to the verified av-cam.bin")
    return Path(fw).read_bytes()


def design_ranges() -> list[tuple[str, int, int]]:
    t = DESIGN.read_text(encoding="utf-8")
    m = re.search(r"static const struct range DUMP\[N_DUMP\] = \{(.*?)\n\};", t, re.S)
    if not m:
        sys.exit("DUMP table not found in m3og_design.h")
    out = []
    for name, va, ln in re.findall(
            r'\{"([^"]+)",\s*(0x[0-9a-f]+)u?,\s*(0x[0-9a-f]+|\d+)u?\}', m.group(1)):
        out.append((name, int(va, 16),
                    int(ln, 16) if ln.startswith("0x") else int(ln)))
    return out


def n_dump() -> int:
    m = re.search(r"#define N_DUMP (\d+)", DESIGN.read_text(encoding="utf-8"))
    return int(m.group(1)) if m else -1


def exec_segments(blob: bytes) -> list[tuple[int, bytes]]:
    phoff, = struct.unpack_from("<I", blob, 0x1C)
    phe, = struct.unpack_from("<H", blob, 0x2A)
    phn, = struct.unpack_from("<H", blob, 0x2C)
    out = []
    for i in range(phn):
        o = phoff + i * phe
        typ, off, va, _, fsz, _, fl, _ = struct.unpack_from("<8I", blob, o)
        if typ == 1 and (fl & 1):
            out.append((va, blob[off:off + fsz]))
    return out


def fp_simd_count(code_segs, mode) -> int:
    """Count FP/SIMD instructions. The camera's core may lack NEON, and the kit's
    build flags exist to keep them out; this is the check that enforces it."""
    md = Cs(CS_ARCH_ARM, mode | CS_MODE_LITTLE_ENDIAN)
    n = 0
    for va, code in code_segs:
        for x in md.disasm(code, va):
            m = x.mnemonic
            if m and m[0] in "vf" and m not in ("vmrs", "vmsr"):
                n += 1
    return n


def declared_dump_sha() -> str | None:
    t = M3OG.read_text(encoding="utf-8")
    m = re.search(r'"dump": \("libJit_m3og_dump\.so", "([0-9a-f]{64})"', t)
    return m.group(1) if m else None


def cmd_plan(img: bytes) -> int:
    print("The two-stage experiment.\n")
    print("  STAGE 1 (shipped, read-only, no write to the camera):")
    print(f"    A new DUMP range `{RANGE_NAME}` at {hx(OBJ)}, {RANGE_LEN:#x} bytes.")
    print("    Run the kit's `dump` step and read two things out of the result:")
    print(f"      a) the halfwords at +0xb0/+0xb2/+0xb4/+0xb6 of {hx(OBJ)}")
    print("      b) rt_t18 / rt_t40, already in the dump, which hold the receiver VTOTAL")
    print("\n    How to read it:")
    print("      * all four zero  -> the pair is dormant live, as in ROM. Stage 2 is")
    print("        worth running, and nothing in the firmware should fight the write.")
    print("      * non-zero       -> something does fill it. Stage 2 must preserve the")
    print("        live value, and Wave 38's 'written by nothing' bound is wrong.")
    print("\n  STAGE 2 (specified, not shipped -- needs stage 1's numbers):")
    print("    Set h[obj+0xb0] = N, h[obj+0xb4] = 0, then dump rt_t18/rt_t40 again.")
    print("    Because the filler REPLACES the addend rather than adding to it,")
    print("    the informative quantity is the delta:")
    print("        VTOTAL_after - VTOTAL_before  =  N - h[sp+0x114]_normal")
    print("    So one run both proves the chain is live and measures the addend's")
    print("    normal value. If VTOTAL does not move at all, this path is not the")
    print("    one that feeds rt_t18/rt_t40 and Wave 38's lever is capture-side.")
    print("\n  Why not ship stage 2 now: the effect of the write is not predictable")
    print("  from the image, because sp+0x114's normal value is a stack slot. Writing")
    print("  blind could set VTOTAL to anything, including a value that does not")
    print("  recover without a battery pull.")
    return 0


def selftest(img: bytes) -> int:
    fails = []

    def gate(name, got, want):
        ok = got == want
        print(f"  [{'PASS' if ok else 'FAIL'}] {name}  got={got!r}")
        if not ok:
            fails.append(name)

    print("wave39 selftest")
    gate("firmware sha256", hashlib.sha256(img).hexdigest(), FW_SHA)

    # --- the premise this test rests on (Wave 38, re-pinned here independently)
    gate("the GOT slot still holds the object",
         hx(struct.unpack_from("<I", img, SLOT - BASE)[0]), hx(OBJ))
    md = Cs(CS_ARCH_ARM, CS_MODE_THUMB | CS_MODE_LITTLE_ENDIAN)
    md.detail = True
    vt = {x.address: (x.mnemonic, x.op_str)
          for x in md.disasm(img[0x63B65F30 - BASE:0x63B65F30 - BASE + 0x24], 0x63B65F30)}
    gate("VTOTAL's first addend is still sp+0x114",
         vt.get(0x63B65F34), ("ldrh.w", "r8, [sp, #0x114]"))
    gate("the 0x1000 bias is still at test18's site",
         vt.get(0x63B65F48), ("add.w", "r1, r1, #0x1000"))

    # --- the design change
    rs = design_ranges()
    names = [n for n, _, _ in rs]
    gate("N_DUMP matches the table length", (n_dump(), len(rs)), (25, 25))
    gate("the new range is present exactly once", names.count(RANGE_NAME), 1)
    ent = [r for r in rs if r[0] == RANGE_NAME]
    gate("its VA and length are the intended ones", ent, [(RANGE_NAME, OBJ, RANGE_LEN)])
    gate("the range covers every field it is for",
         all(OBJ <= OBJ + f < OBJ + RANGE_LEN for f in FIELDS), True)
    # the pre-existing ranges must survive untouched
    for keep in ("rt_t18", "rt_t40", "pin_param_table", "cam_core_state"):
        gate(f"pre-existing range {keep} is still there", names.count(keep), 1)
    gate("no duplicate range names", len(names), len(set(names)))

    # --- the rebuilt library
    blob = DUMP_SO.read_bytes()
    gate("the built dump library fits one upload packet", len(blob) <= PACKET_LIMIT, True)
    gate("it carries the new range's name once", blob.count(RANGE_NAME.encode()), 1)
    gate("it carries the object's address as a literal word",
         blob.count(struct.pack("<I", OBJ)) >= 1, True)
    gate("m3og.py's declared hash matches the built library",
         declared_dump_sha(), hashlib.sha256(blob).hexdigest())

    # --- no FP/SIMD, with a positive control
    segs = exec_segments(blob)
    gate("the library has one executable segment", len(segs), 1)
    gate("no FP/SIMD instruction in the built library (ARM state)",
         fp_simd_count(segs, CS_MODE_ARM), 0)
    # POSITIVE CONTROL: the camera's own code IS built with VFP, so the same
    # scanner must find FP instructions there. Without this, a zero means nothing.
    # 0x63cc6000 is the densest FP region in the image; 0x637a0000, the SGC code,
    # has none at all, which is why the control names a region rather than assuming.
    ctl = fp_simd_count(
        [(0x63CC6000, img[0x63CC6000 - BASE:0x63CC6000 - BASE + 0x80000])],
        CS_MODE_THUMB)
    gate("POSITIVE CONTROL: the same scanner finds FP in the camera's own code",
         ctl > 1000, True)
    # and one exact instance, so the control cannot drift into a false pass
    mdc = Cs(CS_ARCH_ARM, CS_MODE_THUMB | CS_MODE_LITTLE_ENDIAN)
    one = next(mdc.disasm(img[0x63CCA9E0 - BASE:0x63CCA9E0 - BASE + 4], 0x63CCA9E0))
    gate("POSITIVE CONTROL: the pinned VFP instance decodes as vpush {d8}",
         (one.mnemonic, one.op_str), ("vpush", "{d8}"))

    # --- negative control
    gate("negative control: a decoy address is not in the library",
         blob.count(struct.pack("<I", OBJ + 0x4000)), 0)

    print("\nSELFTEST " + ("PASS" if not fails else f"FAIL ({len(fails)}): {fails}"))
    return len(fails)


def main() -> int:
    cmd = sys.argv[1] if len(sys.argv) > 1 else "selftest"
    img = load_image()
    if cmd == "selftest":
        return selftest(img)
    if cmd == "plan":
        return cmd_plan(img)
    sys.exit(__doc__)


if __name__ == "__main__":
    sys.exit(main())
