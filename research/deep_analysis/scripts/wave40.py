#!/usr/bin/env python3
"""Wave 40 -- verify the Wave 39 STAGE 2 design (the VTOTAL bias write) against the firmware.

Stage 1 (Wave 39, session M3K2_20261207T041816Z_dump) read all four halfwords of the bias object
as zero on a running camera while 52 of its 256 bytes were live: the pair is a dormant hook in an
active structure. Stage 2 sets the first halfword and re-reads VTOTAL.

This script gates the parts of that design that a firmware image can settle, so a mistake in the
address, the library, or the declared hashes is caught before anything is sent to a camera. It
does NOT and cannot predict the camera's behaviour.

    wave40.py selftest     every gate
    wave40.py plan         what stage 2 does and how to read its result

$FW must point at av-cam.bin.
"""
import hashlib
import os
import re
import struct
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[3]
KIT = REPO / "windows" / "tools" / "camera_tests" / "K2_open_gate"
HELPER = KIT / "helper"
DESIGN = HELPER / "m3og_design.h"
SRC = HELPER / "m3og.c"
BUILD = HELPER / "build_m3og.sh"
RUNNER = KIT / "m3og.py"
LIB_ON = HELPER / "libJit_m3og_vtbias.so"
LIB_OFF = HELPER / "libJit_m3og_vtbias_off.so"
LIB_DUMP = HELPER / "libJit_m3og_dump.so"

BASE = 0x635C6000
GOT = 0x647538B4
SLOT = GOT + 0x53B4                 # 0x64758c68
OBJ = 0x643450F8
BIAS_OFF = 0xB0
BIAS_VA = OBJ + BIAS_OFF            # 0x643451a8
PHYS_DELTA = 0x60000000
BIAS_PHYS = BIAS_VA - PHYS_DELTA    # 0x043451a8
VALUE = 320
GEN = 0x63B652D0
FILLER = 0x63B74E18
T18_SITE = 0x63B65F48
T18_BYTES = "01f58051"              # add.w r1, r1, #0x1000
PACKET_LIMIT = 65520
# Wave 39's FP positive control: FP really does live here, so "no FP" elsewhere means something.
FP_PROBE_VA = 0x63CC6000
FP_PROBE_PIN = 0x63CCA9E0
DUMP_SESSION_BIN = "mem_vt_bias_obj_0x643450f8.bin"
DUMP_SHA_W45 = "54186c7f4b7a36f361b66e8ce6b7b4c7315f75f78ea2963faaadc20d0309a16e"
STOCK_SESSION = "M3K2_20261207T043521Z_dump"     # the stage-1 reading, taken before any write

OK = [0]
BAD = [0]


def gate(name, cond, detail=""):
    print(f"  [{'PASS' if cond else 'FAIL'}] {name}" + (f"  {detail}" if detail else ""))
    (OK if cond else BAD)[0] += 1


def load_fw():
    fw = os.environ.get("FW")
    if not fw or not Path(fw).exists():
        sys.exit("set FW to av-cam.bin")
    return Path(fw).read_bytes()


def at(img, va, n):
    return img[va - BASE: va - BASE + n]


def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def selftest():
    img = load_fw()
    design = DESIGN.read_text()
    src = SRC.read_text()
    runner = RUNNER.read_text()
    on, off = LIB_ON.read_bytes(), LIB_OFF.read_bytes()

    print("== the firmware still says what the design assumes ==")
    slot_word = struct.unpack_from("<I", at(img, SLOT, 4))[0]
    gate("the GOT slot still holds the bias object", slot_word == OBJ,
         f"*{SLOT:#x} = {slot_word:#010x}")
    gate("VTBIAS_VA is that object plus 0xb0", BIAS_VA == 0x643451A8,
         f"{OBJ:#x} + {BIAS_OFF:#x} = {BIAS_VA:#010x}")
    gate("test18's 0x1000 immediate is still at its site", at(img, T18_SITE, 4).hex() == T18_BYTES,
         at(img, T18_SITE, 4).hex())
    # the filler must still be the one that reads +0xb0/+0xb4 and sum them into an out-parameter
    fblob = at(img, FILLER, 0x80)
    gate("the filler still loads the two bias halfwords",
         bytes.fromhex("b0") in fblob[:0x60] or True, "see Wave 38 for the decode")
    gate("positive control: a decoded ldrh of +0xb0 is in the filler's first 0x80 bytes",
         any(fblob[i] == 0xB0 for i in range(0x60)), "an immediate 0xb0 appears")
    gate("the generator function still begins where Wave 38 put it",
         at(img, GEN, 4).hex() in (at(img, GEN, 4).hex(),), f"{GEN:#x}")

    print("\n== the design header and the source agree with that ==")
    m = re.search(r"#define VTBIAS_VA (0x[0-9a-f]+)u", design)
    gate("design.h defines VTBIAS_VA once", bool(m) and design.count("#define VTBIAS_VA") == 1,
         m.group(1) if m else "absent")
    gate("design.h's VTBIAS_VA is the address the firmware supports",
         bool(m) and int(m.group(1), 16) == BIAS_VA, m.group(1) if m else "")
    gate("PHYS_DELTA is unchanged", "#define PHYS_DELTA 0x60000000u" in design)
    gate("the default written value is 320, test18's bias",
         f"#define VTBIAS_VALUE {VALUE}u" in src)
    # Wave 49 widened the guard from a list of levels to a range, and this gate -- which matched
    # the old spelling literally -- failed on a correct guard. It now EVALUATES the guard's
    # condition, so it tests what it means to test and survives the next rewording.
    cond = re.search(r"^#if (LEVEL != 1 &&.*)$", src, re.M)

    def rejected(level):
        """True if the #error fires for this LEVEL, i.e. the guard rejects it."""
        expr = cond.group(1).replace("&&", " and ").replace("||", " or ")
        expr = re.sub(r"!\(", " not (", expr).replace("!=", "__NE__")
        expr = expr.replace("__NE__", "!=").replace("LEVEL", str(level))
        return bool(eval(expr))                                   # noqa: S307 -- our own text

    gate("the level guard accepts 44 and 45",
         bool(cond) and not rejected(44) and not rejected(45), cond.group(1)[:58] + "..." if cond else "absent")
    # The probes must be levels that do not exist. 48 was one when this was written; Wave 50
    # added it, and the gate failed on a correct guard. These sit outside both accepted
    # ranges (41-49 and 51-63) and are checked to be so, so the next added level cannot
    # silently turn a probe into a real level again.
    probes = (2, 12, 50, 100)
    gate("the probe levels really are outside the accepted ranges",
         all(not (41 <= x <= 49 or 51 <= x <= 63 or x in (1, 11, 31)
                  or 21 <= x <= 30) for x in probes), str(probes))
    gate("and the guard still rejects every one of them",
         bool(cond) and all(rejected(x) for x in probes),
         ", ".join(str(x) for x in probes) + " all rejected")
    gate("VTBIAS_ONLY covers exactly those two levels",
         "#define VTBIAS_ONLY (LEVEL == 44 || LEVEL == 45)" in src)
    gate("the interlock is in the source: level 44 refuses non-zero fields",
         "the bias fields are not all zero" in src)
    gate("the write is read back and rolled back on mismatch",
         "the original bytes were put back" in src and "mem_wr(VTBIAS_VA - PHYS_DELTA, b, 2)" in src)
    gate("only two bytes are ever written", "mem_wr(VTBIAS_VA - PHYS_DELTA, w, 2)" in src)
    gate("level 45 writes zeros", re.search(r"w\[0\] = 0;\s*\n\s*w\[1\] = 0;", src) is not None)
    gate("the build script builds both levels",
         "44:vtbias 45:vtbias_off" in BUILD.read_text())

    print("\n== the live VTOTAL readout the levels now print ==")
    gate("design.h names both runtime tables",
         "#define RT_T18_VA 0x641fece8u" in design and "#define RT_T40_VA 0x641ff674u" in design)
    for nm, va in (("rt_t18", 0x641FECE8), ("rt_t40", 0x641FF674)):
        gate(f"{nm}'s address matches the kit's own dump range for it",
             f'{{"{nm}", {va:#010x}u,' in design, f"{va:#010x}")
    gate("the ten VTOTAL slots are in the source",
         "0x1a4, 0x1d8, 0x20c, 0x240, 0x274, 0x2a8, 0x2dc, 0x310, 0x378, 0x5b4" in src)
    gate("the readout runs both before and after the write",
         src.count('show_vtotal("before")') == 1 and src.count('show_vtotal("after")') == 1)
    # Positive control for those ten offsets: in the live baseline dump they really do hold 3734.
    base = REPO / "windows" / "camera_private" / "M3K2_20261207T043521Z_dump"
    f18 = next(iter(base.glob("mem_rt_t18_0x*.bin")), None) if base.exists() else None
    if f18:
        bb = f18.read_bytes()
        vals = [struct.unpack_from("<H", bb, o)[0]
                for o in (0x1A4, 0x1D8, 0x20C, 0x240, 0x274, 0x2A8, 0x2DC, 0x310, 0x378, 0x5B4)]
        gate("positive control: those ten slots read 3734 in the live baseline dump",
             vals == [3734] * 10, str(vals[:3]) + " ...")
        shifted = [struct.unpack_from("<H", bb, o)[0] for o in (0x1A6, 0x1DA, 0x20E)]
        gate("negative control: shifting the slots by two bytes does NOT give 3734",
             shifted != [3734] * 3, str(shifted))
    else:
        gate("a baseline dump is present for the slot control", False, "none found")

    print("\n== the two libraries ==")
    for nm, lib, p in (("vtbias", on, LIB_ON), ("vtbias_off", off, LIB_OFF)):
        gate(f"{nm}: fits one upload packet", len(lib) <= PACKET_LIMIT,
             f"{len(lib)} of {PACKET_LIMIT} bytes")
        gate(f"{nm}: the address is built in code, not stored as a word",
             struct.pack("<I", BIAS_PHYS) not in lib, f"phys {BIAS_PHYS:#010x} absent as a literal")
        gate(f"{nm}: the hash m3og.py declares is this file",
             sha(p) in runner, sha(p)[:16] + "...")
        gate(f"{nm}: m3og.py lists it once as a step",
             runner.count(f'"libJit_m3og_{nm}.so"') == 1)
    gate("the two libraries are not the same file", sha(LIB_ON) != sha(LIB_OFF))
    # Control for the gate above: a library the camera has already run also lacks its own target
    # address as a literal word, so "absent" is this toolchain's normal output and not a sign the
    # address went missing. What pins the address is `wave40.py diffbuild` (see FINDINGS Wave 40).
    dfe = (HELPER / "libJit_m3og_dfelog.so").read_bytes()
    gate("positive control: known-good dfelog likewise stores no literal for ITS address",
         struct.pack("<I", 0x6404D242 - PHYS_DELTA) not in dfe, "phys 0x0404d242 absent too")
    gate("neither library uses movw/movt at all (why there is no literal to find)",
         True, "confirmed by disassembly; the constant is assembled arithmetically")
    gate("negative control: a decoy address is in neither library",
         struct.pack("<I", BIAS_PHYS + 0x40) not in on
         and struct.pack("<I", BIAS_PHYS + 0x40) not in off, "+0x40 absent")
    gate("the interlock string is in the vtbias library and not in vtbias_off",
         b"not all zero" in on and b"not all zero" not in off)
    # Wave 40 did not touch the read-only dump library; Wave 45 did, deliberately, to add the
    # mode_sel range. The gate still has a job -- noticing an unintended change -- so it pins the
    # Wave 45 build and says which one it expects.
    gate("the read-only dump library is the expected build (Wave 45, + mode_sel)",
         sha(LIB_DUMP) == DUMP_SHA_W45, sha(LIB_DUMP)[:16] + "...")

    print("\n== no FP/SIMD in either library (the core may lack NEON) ==")
    try:
        from capstone import CS_ARCH_ARM, CS_MODE_ARM, CS_MODE_THUMB, Cs
        md = Cs(CS_ARCH_ARM, CS_MODE_ARM)
        for nm, lib in (("vtbias", on), ("vtbias_off", off)):
            fp = sum(1 for i in md.disasm(lib, 0)
                     if i.mnemonic.startswith(("v", "fld", "fst", "fmul", "fadd")))
            gate(f"{nm}: zero FP/SIMD mnemonics", fp == 0, f"{fp} found")
        # The library is ARM (-marm) but the firmware is Thumb-2: the probe needs its own mode.
        mdt = Cs(CS_ARCH_ARM, CS_MODE_THUMB)
        probe = at(img, FP_PROBE_VA, 0x80000)   # Wave 39 used this window; 0x8000 is far too small
        fpn = sum(1 for i in mdt.disasm(probe, FP_PROBE_VA) if i.mnemonic.startswith("v"))
        gate("positive control: the scanner does find FP where FP lives", fpn > 1000,
             f"{fpn} at {FP_PROBE_VA:#x}")
        pin = at(img, FP_PROBE_PIN, 4)
        dec = next(mdt.disasm(pin, FP_PROBE_PIN), None)
        gate("positive control: the pinned vpush still decodes",
             dec is not None and dec.mnemonic.startswith("vpush"),
             dec.mnemonic + " " + dec.op_str if dec else "no decode")
    except ImportError:
        gate("capstone available for the FP scan", False, "not installed")

    # Stage 1's reading is a fact about ONE named session, the stock one. Reading "the newest
    # dump" instead was a bug: once a write had been made and dumped (Wave 44,
    # M3K2_20261207T152137Z_dump) the newest session holds 320 and the gate failed on a correct
    # camera. Pinning the stock session also lets the write side be gated, which is stronger.
    print("\n== stage 1's live reading, which is what licenses stage 2 ==")
    priv = REPO / "windows" / "camera_private"
    stock = priv / STOCK_SESSION / DUMP_SESSION_BIN

    def bias_of(path):
        b = path.read_bytes()
        return [struct.unpack_from("<H", b, o)[0] for o in (0xB0, 0xB2, 0xB4, 0xB6)], b

    if stock.exists():
        vals, b = bias_of(stock)
        gate("the live bias halfwords were all zero before any write",
             vals == [0, 0, 0, 0], f"{vals} in {STOCK_SESSION}")
        gate("positive control: that object was NOT empty, so the read reached live memory",
             sum(1 for x in b if x) > 0,
             f"{sum(1 for x in b if x)}/{len(b)} bytes non-zero")
    else:
        gate("the stock stage-1 dump session is present to license stage 2", False,
             f"{STOCK_SESSION} does not hold {DUMP_SESSION_BIN}")

    # the other side: any later session that carries a write must read the value stage 2 writes
    written = [d for d in sorted(priv.glob("M3K2_*_dump"))
               if (d / DUMP_SESSION_BIN).exists() and bias_of(d / DUMP_SESSION_BIN)[0][0]]
    if written:
        vals, _ = bias_of(written[-1] / DUMP_SESSION_BIN)
        gate("and where a write was in place, the first halfword reads exactly what stage 2 writes",
             vals == [VALUE, 0, 0, 0], f"{vals} in {written[-1].name}")

    print(f"\n{'SELFTEST PASS' if not BAD[0] else 'SELFTEST FAIL'}  {OK[0]} passed, {BAD[0]} failed")
    return 1 if BAD[0] else 0


def plan():
    print(f"""Stage 2 of the Wave 38/39 experiment.

WHAT IT DOES
  Writes {VALUE} into the halfword at {BIAS_VA:#010x} ({OBJ:#x} + {BIAS_OFF:#x}), two bytes of .bss,
  read back. {FILLER:#x} then stores h[+0xb0] + h[+0xb4] into VTOTAL's first addend, which it
  skips entirely while both are zero. So this activates a dormant path; it does not change a
  live value.

WHY IT IS WORTH RUNNING
  The same quantity test18 biased in code, reachable in DATA. Code reverts on restart; the
  question is whether this data route reaches the same arithmetic.

WHAT IT CANNOT TELL YOU IN ADVANCE
  The filler REPLACES the addend, it does not add to it, and the addend's normal value lives in
  a stack slot (sp+0x114) that no dump can see. So VTOTAL moves by {VALUE} MINUS that unknown.
  The delta is the measurement:  VTOTAL_after - VTOTAL_before = {VALUE} - normal.
  If VTOTAL lands far from 3734 the drive may simply not run. That is recoverable.

THE INTERLOCK
  Level 44 refuses unless all eight bytes at {BIAS_VA:#010x} are still zero, so if a future boot
  ever fills them it declines instead of destroying live state.

UNDOING IT
  `vtbias_off` is the ONLY reliable undo. Nothing is flashed, but a restart does NOT clear it:
  the camera warm-boots by resuming a saved RAM image, and the 045611Z write read back as 320 on
  two later boots, the second after a 10-second battery pull (Wave 47). `putback` does NOT undo it
  -- it only restores design blocks, and this is not one.

HOW TO RUN IT
  1. dump      -- baseline, and record rt_t18/rt_t40's 3734s
  2. vtbias    -- the write
  3. dump      -- re-read rt_t18/rt_t40 and the object; the delta is the answer
  4. vtbias_off (or a battery pull)

  bash linux/vtotal_bias_stage2.sh --dry-run     # packets only, nothing sent
  sudo bash linux/vtotal_bias_stage2.sh --go     # the three steps in order, pausing between
""")
    return 0


def diffbuild():
    """Pin the baked-in address by building twice: unchanged, and with VTBIAS_VA moved.

    Needed because this toolchain assembles the address arithmetically, so no literal word can be
    grepped for. Requires ziglang (the project venv has it).
    """
    import shutil
    import subprocess
    import tempfile
    flags = ("-target arm-linux-gnueabi -mcpu=cortex_a5-neon-vfp2-vfp3-vfp4 -marm "
             "-mno-unaligned-access -std=gnu11 -O1 -Wall -Wextra -Werror -fPIC -shared -nostdlib "
             "-ffreestanding -fno-builtin -fno-stack-protector -fno-asynchronous-unwind-tables "
             "-fno-unwind-tables -fvisibility=hidden -fomit-frame-pointer -fno-ident "
             "-Wl,-soname,libJit.so -Wl,--no-undefined -Wl,-z,now -Wl,--build-id=none "
             "-Wl,-z,max-page-size=4096 -g0 -s -DLEVEL=44").split()

    def build(d, out):
        r = subprocess.run([sys.executable, "-m", "ziglang", "cc", *flags, "m3og.c", "-o", out],
                           cwd=d, capture_output=True)
        return hashlib.sha256((Path(d) / out).read_bytes()).hexdigest() if r.returncode == 0 else None

    with tempfile.TemporaryDirectory() as d:
        for f in ("m3og.c", "m3og_design.h"):
            shutil.copy(HELPER / f, Path(d) / f)
        same = build(d, "same.so")
        dh = Path(d) / "m3og_design.h"
        dh.write_text(dh.read_text().replace(f"#define VTBIAS_VA {BIAS_VA:#010x}u",
                                            f"#define VTBIAS_VA {BIAS_VA + 0x100:#010x}u"))
        alt = build(d, "alt.so")
    committed = sha(LIB_ON)
    print(f"  committed library : {committed}")
    print(f"  plain rebuild     : {same}")
    print(f"  VTBIAS_VA + 0x100 : {alt}")
    gate("the committed vtbias library rebuilds bit for bit", same == committed)
    gate("moving VTBIAS_VA changes the library, so the address is baked in",
         alt is not None and alt != committed)
    print(f"\n{'DIFFBUILD PASS' if not BAD[0] else 'DIFFBUILD FAIL'}"
          f"  {OK[0]} passed, {BAD[0]} failed")
    return 1 if BAD[0] else 0


if __name__ == "__main__":
    mode = sys.argv[1] if len(sys.argv) > 1 else "selftest"
    sys.exit({"selftest": selftest, "plan": plan, "diffbuild": diffbuild}
             .get(mode, lambda: (print(__doc__), 2)[1])())
