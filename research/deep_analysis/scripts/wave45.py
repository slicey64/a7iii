#!/usr/bin/env python3
"""Wave 45 -- the dispatch above the Path A VTOTAL generator, and the byte that gates it.

Wave 44 measured the Wave 38 bias properly for the first time: 320 sat in 0x643451a8 through a
recording, and afterwards sgc1_param (the camera's own H x V) and rt_t18/rt_t40 were byte-identical
to stock. A null, but an ambiguous one -- a bias on a generator that never ran looks exactly like a
bias that was ignored.

This wave reads the generator's only call site and finds the generator is one arm of a four-way
dispatch, behind a guard byte:

    0x63b7081c, the sole caller of 0x63b652d0
      sb  = the GOT, 0x647538b4
      r3  = *(sb + 0x25a4)            = 0x64616546      (one pointer in the whole image)
      r6  = BYTE [r3 + 6]             = byte 0x6461654c
      if r6 != 0                      -> 0x63b6ed18 , and the generator NEVER RUNS
      m   = [arg1 + 0x6b4]
      if m == 0                       -> 0x63b652d0  the generator
      elif m == 1                     -> 0x63b69920
      elif m == 2                     -> 0x63b6c238
      else                            -> nothing

So one byte decides whether the Wave 38 lever sits on a live path. It is .bss -- zero in the image,
unknown live -- which is exactly the shape of the question Wave 39 answered for the bias itself, and
it is answered the same way: a new read-only DUMP range, mode_sel at 0x64616546.

Worth recording for the wave after this one: r4, the descriptor the generator writes its VTOTAL
into (+0x72/+0x74/+0x76/+0x78, with the bias-fed addend raw at +0x4e), is the SAME object on every
arm -- argument 4 to both 0x63b6ed18 and 0x63b652d0, a stack argument to the other two. So the
descriptor is the right instrument whichever arm runs, and finding its address answers the question
for all four paths at once.

    wave45.py selftest     every gate
    wave45.py diffbuild    prove the new range's address is baked into the built library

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
RUNNER = KIT / "m3og.py"
LIB_DUMP = HELPER / "libJit_m3og_dump.so"

BASE = 0x635C6000
GOT = 0x647538B4
SEL_DISP = 0x25A4
SEL_SLOT = GOT + SEL_DISP           # 0x64755e58
SEL_OBJ = 0x64616546
SEL_OFF = 6
SEL_VA = SEL_OBJ + SEL_OFF          # 0x6461654c
RANGE_LEN = 0x20
DISPATCH = 0x63B7081C
GEN = 0x63B652D0
ARMS = {0x63B70858: 0x63B6ED18, 0x63B7086C: GEN, 0x63B70886: 0x63B69920, 0x63B70930: 0x63B6C238}
PACKET_LIMIT = 65520
DESC_STORES = (0x72, 0x74, 0x76, 0x78)
BIAS_ADDEND_OFF = 0x4E
POOL_WORD = 0x63B65BB4              # a literal-pool word a linear sweep reads as `ldr r4,[r5,r3]`
# Two words in the image point at the selector object: the GOT slot the dispatch loads, and one
# more at 0x64707f6c, below the GOT -- a second table that also reaches it.
SEL_PTRS = (0x64707F6C, SEL_SLOT)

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


def word(img, va):
    return struct.unpack_from("<I", at(img, va, 4))[0]


def bl_target(img, va):
    """The target of the Thumb-2 BL/BLX at `va`, or None if it is not one."""
    w, w2 = struct.unpack_from("<HH", at(img, va, 4))
    if (w & 0xF800) != 0xF000 or (w2 & 0xD000) not in (0xC000, 0xD000):
        return None
    s = (w >> 10) & 1
    j1, j2 = (w2 >> 13) & 1, (w2 >> 11) & 1
    imm = ((s << 24) | ((1 - (j1 ^ s)) << 23) | ((1 - (j2 ^ s)) << 22)
           | ((w & 0x3FF) << 12) | ((w2 & 0x7FF) << 1))
    if s:
        imm -= 1 << 25
    tgt = va + 4 + imm
    return tgt & ~3 if (w2 & 0xD000) == 0xC000 else tgt


def disasm(img, va, n):
    from capstone import CS_ARCH_ARM, CS_MODE_LITTLE_ENDIAN, CS_MODE_THUMB, Cs
    md = Cs(CS_ARCH_ARM, CS_MODE_THUMB | CS_MODE_LITTLE_ENDIAN)
    md.detail = True
    return list(md.disasm(at(img, va, n * 4), va))


def find(ins, va):
    return next((i for i in ins if i.address == va), None)


def selftest():
    img = load_fw()
    design = DESIGN.read_text()
    runner = RUNNER.read_text()

    print("== the address came from the image, it was not guessed ==")
    found = tuple(BASE + i for i in range(0, len(img) - 3)
                  if img[i:i + 4] == struct.pack("<I", SEL_OBJ))
    gate("the only two words in the image that point at the selector object are the known ones",
         found == SEL_PTRS, " ".join(f"{f:#x}" for f in found))
    gate("and that word is the GOT slot the dispatch loads",
         word(img, SEL_SLOT) == SEL_OBJ,
         f"*{SEL_SLOT:#x} = GOT+{SEL_DISP:#x} = {word(img, SEL_SLOT):#010x}")
    gate("the guard byte is that object plus 6", SEL_VA == 0x6461654C,
         f"{SEL_OBJ:#x} + {SEL_OFF} = {SEL_VA:#010x}")
    gate("it is .bss: the object reads zero in the image, so the ROM holds no initialiser",
         at(img, SEL_OBJ, RANGE_LEN) == bytes(RANGE_LEN),
         at(img, SEL_OBJ, 8).hex())

    print("\n== the dispatch really is shaped the way the design says ==")
    ins = disasm(img, DISPATCH, 90)
    gate("0x63b7081c is a function start (push.w of r4..lr)",
         ins and ins[0].mnemonic == "push.w" and "r4" in ins[0].op_str,
         f"{ins[0].mnemonic} {ins[0].op_str}" if ins else "no disassembly")
    lit = find(ins, 0x63B7083A)
    pool = None
    if lit and "[pc" in lit.op_str:
        p = ((0x63B7083A + 4) & ~3) + int(lit.op_str.split("#")[1].rstrip("]"), 0)
        pool = word(img, p)
    gate("the literal it loads is the slot displacement 0x25a4", pool == SEL_DISP,
         f"{pool:#x}" if pool is not None else "not a pc-relative load")
    sel_read = find(ins, 0x63B70842)
    gate("0x63b70842 reads BYTE +6 of the loaded pointer",
         sel_read is not None and sel_read.mnemonic == "ldrb"
         and sel_read.op_str.replace(" ", "") == "r6,[r3,#6]",
         f"{sel_read.mnemonic} {sel_read.op_str}" if sel_read else "missing")
    guard = find(ins, 0x63B7084E)
    gate("0x63b7084e branches past the generator's arm when that byte is non-zero",
         guard is not None and guard.mnemonic == "cbz" and "r6" in guard.op_str
         and "0x63b7085e" in guard.op_str,
         f"{guard.mnemonic} {guard.op_str}" if guard else "missing")
    mode = find(ins, 0x63B7085E)
    gate("and when it is zero the mode comes from [arg1 + 0x6b4]",
         mode is not None and mode.mnemonic == "ldr.w"
         and mode.op_str.replace(" ", "") == "r3,[r5,#0x6b4]",
         f"{mode.mnemonic} {mode.op_str}" if mode else "missing")

    print("\n== the four arms ==")
    for site, want in sorted(ARMS.items()):
        got = bl_target(img, site)
        gate(f"{site:#x} calls {want:#x}", got == want,
             f"{got:#x}" if got else "not a BL")
    gate("the generator has exactly one call site in the whole image",
         sum(1 for off in range(0, len(img) - 4, 2)
             if bl_target(img, BASE + off) == GEN) == 1)

    print("\n== the descriptor is the same object on every arm (for the next wave) ==")
    genins = disasm(img, GEN, 12)
    a4 = find(genins, 0x63B652EA)
    gate("the generator's r4 is its fourth argument",
         a4 is not None and a4.mnemonic == "mov" and a4.op_str.replace(" ", "") == "r4,r3",
         f"{a4.mnemonic} {a4.op_str}" if a4 else "missing")
    # The control for Wave 41's claim that r4 is never reassigned: a linear sweep of the
    # generator decodes 0x63b65bb4 as `ldr r4,[r5,r3]`, but it is data -- the proof being that an
    # instruction inside the same function loads it as a pc-relative literal.
    pool = {}
    for i in disasm(img, GEN, 0x1374 // 4):
        if i.mnemonic.startswith("ldr") and "[pc" in i.op_str:
            try:
                pool[((i.address + 4) & ~3)
                     + int(i.op_str.split("#")[1].rstrip("]"), 0)] = i.address
            except (IndexError, ValueError):
                pass
    gate("the apparent later write to r4 is a literal-pool word the function itself loads",
         POOL_WORD in pool,
         f"*{POOL_WORD:#x} = {word(img, POOL_WORD):#x}, loaded by "
         f"{pool.get(POOL_WORD, 0):#x}")
    d4 = find(ins, 0x63B70834)
    gate("the dispatch takes the descriptor from its sixth argument, [sp,#0xe4]",
         d4 is not None and d4.op_str.replace(" ", "") == "r4,[sp,#0xe4]",
         f"{d4.mnemonic} {d4.op_str}" if d4 else "missing")
    body = disasm(img, 0x63B65F30, 50)
    stores = {int(i.op_str.split("#")[1].rstrip("]"), 0) for i in body
              if i.mnemonic == "strh.w" and "[r4," in i.op_str.replace(" ", "")}
    gate("the generator stores VTOTAL through r4 at +0x72 and +0x74",
         {0x72, 0x74} <= stores, f"offsets seen: {sorted(hex(s) for s in stores)}")
    gate("and the bias-fed addend itself at +0x4e", BIAS_ADDEND_OFF in stores)

    print("\n== the kit carries the range, and only at the dump level ==")
    gate("the design declares mode_sel at the object, 0x20 bytes",
         f'{{"mode_sel", {SEL_OBJ:#010x}u, {RANGE_LEN:#05x}u}}' in design
         or f'{{"mode_sel", 0x64616546u, 0x20u}}' in design)
    gate("it is guarded so only LEVEL 1 (the read-only dump) carries it",
         re.search(r"#if LEVEL == 1\s*\n\s*\{\"mode_sel\"", design) is not None)
    gate("N_DUMP is 28 for the dump level and 25 for the rest",
         "#define N_DUMP 28" in design and "#define N_DUMP 25" in design)
    dump_match = re.search(r"static const struct range DUMP\[N_DUMP\] = \{(.*?)\n\};", design, re.S)
    dump_body = dump_match.group(1) if dump_match else ""
    level1_blocks = re.findall(r"#if LEVEL == 1\s*(.*?)#endif", dump_body, re.S)
    level1_text = "\n".join(level1_blocks)
    unguarded = re.sub(r"#if LEVEL == 1\s*.*?#endif", "", dump_body, flags=re.S)
    gate("rt_t24 and rt_t28 are both in LEVEL 1 DUMP initializer blocks",
         '"rt_t24"' in level1_text and '"rt_t28"' in level1_text
         and '"rt_t24"' not in unguarded and '"rt_t28"' not in unguarded)
    want = hashlib.sha256(LIB_DUMP.read_bytes()).hexdigest()
    gate("the runner pins the rebuilt dump library", want in runner, want[:16])
    gate("and the old pinned hash is kept, so a leftover copy is still recognised",
         "8bcb061bdd345844476a126fc381eb031c7838f82b9d62b8f828578eedea532b" in runner)
    n = LIB_DUMP.stat().st_size
    gate("the dump library still fits one upload packet", n <= PACKET_LIMIT,
         f"{n} of {PACKET_LIMIT} bytes")

    print(f"\n{'SELFTEST PASS' if not BAD[0] else 'SELFTEST FAIL'}"
          f"  {OK[0]} passed, {BAD[0]} failed")
    return 1 if BAD[0] else 0


def diffbuild():
    """Build the dump library twice, once with mode_sel's address moved, as wave40 does.

    The toolchain assembles these addresses arithmetically, so no literal word can be grepped for;
    the only proof the declared address reached the binary is that changing it changes the binary.
    """
    import shutil
    import subprocess
    import tempfile
    flags = ("-target arm-linux-gnueabi -mcpu=cortex_a5-neon-vfp2-vfp3-vfp4 -marm "
             "-mno-unaligned-access -std=gnu11 -Os -Wall -Wextra -Werror -fPIC -shared -nostdlib "
             "-ffreestanding -fno-builtin -fno-stack-protector -fno-asynchronous-unwind-tables "
             "-fno-unwind-tables -fvisibility=hidden -fomit-frame-pointer -fno-ident "
             "-Wl,-soname,libJit.so -Wl,--no-undefined -Wl,-z,now -Wl,--build-id=none "
             "-Wl,-z,max-page-size=4096 -g0 -s -DLEVEL=1").split()

    def build(d, out):
        r = subprocess.run([sys.executable, "-m", "ziglang", "cc", *flags, "m3og.c", "-o", out],
                           cwd=d, capture_output=True)
        if r.returncode:
            print(r.stderr.decode(errors="replace")[-600:])
            return None
        return hashlib.sha256((Path(d) / out).read_bytes()).hexdigest()

    with tempfile.TemporaryDirectory() as d:
        for f in ("m3og.c", "m3og_design.h"):
            shutil.copy(HELPER / f, Path(d) / f)
        same = build(d, "same.so")
        dh = Path(d) / "m3og_design.h"
        dh.write_text(dh.read_text().replace(f'{{"mode_sel", {SEL_OBJ:#010x}u',
                                             f'{{"mode_sel", {SEL_OBJ + 0x100:#010x}u'))
        alt = build(d, "alt.so")
    committed = hashlib.sha256(LIB_DUMP.read_bytes()).hexdigest()
    print(f"  committed library  : {committed}")
    print(f"  plain rebuild      : {same}")
    print(f"  mode_sel VA + 0x100: {alt}")
    gate("the committed dump library rebuilds bit for bit", same == committed)
    gate("moving the range's address changes the library, so the address is baked in",
         alt is not None and alt != committed)
    print(f"\n{'DIFFBUILD PASS' if not BAD[0] else 'DIFFBUILD FAIL'}"
          f"  {OK[0]} passed, {BAD[0]} failed")
    return 1 if BAD[0] else 0


if __name__ == "__main__":
    mode = sys.argv[1] if len(sys.argv) > 1 else "selftest"
    sys.exit({"selftest": selftest, "diffbuild": diffbuild}.get(mode, selftest)())
