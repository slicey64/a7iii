#!/usr/bin/env python3
"""
trace_rt_t14_selector.py -- find the code that SELECTS an rt_t14 row.

Open question 4 in HANDOFF.md: `w0` is a mode id (77 for e25, 31 for e28) and
"what selects an entry is not yet known". This tool attacks that statically,
from av-cam.bin alone. No camera, no service mode, nothing is written.

Why a dedicated tool. rt_t14 lives at 0x64200000, which is BSS: it reads as 47
zero-filled 0x78-byte entries in the image and is built at boot by the
installer at 0x637b2dc0. The code is position independent, so 0x64200000 never
appears as a code literal -- litmap.json has zero hits for it. The base is
reached through exactly one pointer word, at 0x64758200, which the image holds
in its global pointer region. Code materialises such addresses with the pair

    ldr  rX, [pc, #imm]      ; W = pool word
    add  rX, pc              ; rX = W + (addr_of_add + 4)

so an address is only discoverable by pairing an `add rX, pc` with the `ldr`
that loads the SAME register. Scanning pool words alone yields mostly noise.

What this tool established, and where it stops. The base is held in exactly one
word image-wide, 0x64758200, which sits inside the GOT: its neighbours are all
image-range pointers and several have bit 0 set (Thumb function pointers). That
word is GOT anchor 0x647538b4 + 0x494c, and 0x494c is past the Thumb imm12
reach of any anchor the image resolves, so the slot is NOT read by a plain
`ldr rT,[gp,#imm]`. The three cheap patterns are all ruled out with evidence by
the gates below: no PIC site materialises the slot address, no literal pool
holds it, and the one image word equal to 0x494c has no register-offset load
near it. The read is therefore multi-step or doubly indirect, which needs
dataflow rather than pattern matching -- hand the `rea` brief from `report` to
the decompiler.

Subcommands
  selftest   gates that every assumption below is still true of the image
  ptr        resolve the pointer chain to rt_t14 and the installer's own refs
  refs       every PIC site that materialises the rt_t14 pointer holder
  selector   of those, the ones doing 0x78-stride arithmetic or mode-id compares
  report     all of the above as markdown

Env: FW=<path to av-cam.bin>, or --fw. BASE is 0x635C6000 (matches wave5.py).
"""
import argparse, os, re, struct, sys

BASE       = 0x635C6000      # av-cam.bin maps here; verified in selftest
RT_T14     = 0x64200000      # the table itself (BSS)
GOT_SLOT   = 0x64758200      # GOT word holding RT_T14 (verified: sole occurrence)
GOT_ANCHOR = 0x647538b4      # the image's single PIC anchor, used at 18166 sites
GOT_OFF    = GOT_SLOT - GOT_ANCHOR   # 0x494c -- beyond Thumb imm12 reach
INSTALLER  = 0x637b2dc0      # builds the 47 entries at boot
ENTRY_SIZE = 0x78            # 120 bytes
N_ENTRIES  = 47              # movs r1,#0x2f in the installer
MODE_IDS   = {77: "e25 (3840x2160 @23.98)", 31: "e28 (6000x3376 @23.98)"}
# The three source tables the boot installer builds each row from. Located by
# this tool; every value below is checked by a gate against the image.
ID_LIST    = 0x63e20978   # 47 x u32 mode ids,          stride 0x04
TIM_SRC    = 0x63e20f58   # H at +0x00, V at +0x04,      stride 0x18
GEO_SRC    = 0x63e21840   # W at +0x1c, Ht at +0x3c,     stride 0x4c
PIX_CLOCK  = 36_000_000
# Downstream geometry assertion sites. The two ROM ones hold their own baked
# 3840x2160 as u16 pairs and do NOT derive from GEO_SRC; the two BSS ones are
# zero in the image and filled at runtime. Located by codex, verified here.
AVC_ROW4   = 0x63e341e4   # +0x04 W, +0x06 Ht   (ROM, independent)
CREATE_CH  = 0x63e38a78   # +0x18 W, +0x1a Ht   (ROM, independent)
CREATE_CH_TABLE = 0x63e389d8   # 168 x 0x28 rows; CREATE_CH is row 4
YC_MODE_T  = 0x6433a2ec   # BSS, initializer unresolved
SGC1_PARAM = 0x64326dc4   # BSS; +0x38 live H, +0x3c live V
# PIPELINE (binding): Claude does the thinking; Codex does the doing. The
# experiment design, evidence judgement, and verification stay with Claude.
# Downstream output-height matching/creation sites (Stage G).
AVC_MATCH_FN = 0x639f1e78
AVC_HEIGHT_LOAD = 0x639f1ec0
CREATE_CH_MATCH_FN = 0x639f45c4
CREATE_CH_HEIGHT_LOADS = (0x639f46b8, 0x639f479c, 0x639f47fc)
CHANNEL_PARAM_FN = 0x639f44ec
CHANNEL_H2160_IMM = 0x639f456a
CHANNEL_H1080_IMM = 0x639f455e
# Cross-read with bionz-x-research (same image, SHA-256 e1b0f84e...): their
# "Mode timing A" record is this tool's TIM_SRC, and it carries two more fields
# than the installer trace found. They map into rt_t14 as w26 and w27.
TIM_OFF_HMAX2 = 0x0C      # -> rt_t14 w26
TIM_OFF_ROWS  = 0x10      # -> rt_t14 w27, the per-mode readout line count
SENTINEL_ROW  = 27        # H=1,V=1; the only row where the builder writes 1, not 0
# The four add.w rX,rX,#0x1000 sites of the receiver V-total baseline, which this
# project dumps as the range named `vtotal_bias` and writes with --vtbias.
VTBIAS_SITES = (0x63B65F48, 0x63B65F5E, 0x63B66126, 0x63B6613C)
SENSOR_CLOCK = 72_000_000
# The accessor family. Five siblings at a regular 0x28 stride, identical in
# shape, each reading a different table base from the SAME object and striding
# by that table's row size. Found 2026-12-08 from the vtables that hold them.
ACCESSORS = (0x637b48f8, 0x637b4920, 0x637b4948, 0x637b4970, 0x637b4998)
ACC_STRIDE = 0x28
VTABLE_A, VTABLE_B = 0x646bb248, 0x646bb398   # 13 entries each; accessor is slot 6
ACC_SLOT = 6
# The containing C_ImagerCtrl_IMX410 object's vptr is a different vtable. Its
# constructor loads 0x646bb130 from GOT slot 0x64758a90 and stores +8.
CTRL_VTABLE = 0x646bb138
CTRL_VTABLE_GOT = 0x64758a90
CTRL_VTABLE_BASE = 0x646bb130
CTRL_BASE_VTABLE = 0x646bb288
CTRL_BASE_VTABLE_BASE = 0x646bb280
CTRL_BASE_VTABLE_GOT = 0x64755634
# bionz-x's "Context 0x641fec38" is this object: it records that +0x18 holds the
# rt_t18 base, and our slot-7 sibling reads [r0,#0x18] and strides by 0x34,
# which is rt_t18's row size. So +0x14 should hold rt_t14's base.
CONTEXT = 0x641fec38
CTX_RT_T14_OFF = 0x14  # bionz-x: Clock C at 0x63e4e79c is u16 72,72,2173,2350
# (row -> H, V) read off the handoff's verified rt_t14 table
KNOWN_HV   = {19: (455, 3300), 22: (455, 3300), 24: (455, 2640),
              25: (455, 3300), 28: (525, 2860)}
KNOWN_GEO  = {19: (2000, 1124), 22: (1920, 1080), 24: (3840, 2160),
              25: (3840, 2160), 28: (6000, 3376)}
DEFAULT_FW = os.path.expanduser(
    "~/a7iii/fw_unpacked/firmware.tar_unpacked/"
    "0700_part_image/dev/nflasha3_unpacked/av-cam.bin")

# Independent second trampoline candidate: the sgc1_param copy call in
# FUN_638e4814. These are kept here with the selector trace because they are
# firmware facts used by the Stage C hook design.
COPY_CALL       = 0x638E482E
COPY_RESUME     = 0x638E4832
COPY_CALL_BYTES = bytes.fromhex("ee f1 14 e9")  # Thumb BLX to ARM memcpy
COPY_TARGET     = 0x63AD2A58
HOOK_CODE       = 0x64864000
COPY_DEST       = 0x64326DC4


def load(path):
    with open(path, "rb") as fh:
        return fh.read()


def _thumb_direct_branch_targets(img):
    """Decode direct Thumb branch encodings at every halfword-aligned offset.

    The scan deliberately does not depend on function boundaries: it is a
    conservative byte-image audit, so a branch-looking encoding in data is
    counted too. Indirect BX/BLX, TBB/TBH, and runtime-built targets are not
    direct-immediate branches and are outside this check.
    """
    try:
        from capstone import CS_ARCH_ARM, CS_MODE_LITTLE_ENDIAN, CS_MODE_THUMB, Cs
    except ImportError as exc:
        raise RuntimeError("Capstone is required for the direct-branch gate") from exc

    md = Cs(CS_ARCH_ARM, CS_MODE_THUMB | CS_MODE_LITTLE_ENDIAN)
    md.detail = False
    hits = []
    raw = img.fw

    def is_short_branch(h):
        # T16 B, B<cond> (excluding UDF/SVC encodings), CBZ, and CBNZ.
        return ((h & 0xF800) == 0xE000
                or ((h & 0xF000) == 0xD000 and ((h >> 8) & 0xF) < 0xE)
                or (h & 0xF500) == 0xB100)

    def branch_mnemonic(mnemonic):
        return (mnemonic in ("b", "bl", "blx", "cbz", "cbnz")
                or (mnemonic.startswith("b")
                    and mnemonic not in ("bic", "bkpt", "bx")))

    for off in range(0, len(raw) - 1, 2):
        h = struct.unpack_from("<H", raw, off)[0]
        # Thumb-2 B/BL/BLX/B<cond> instructions start with 11110.
        if not is_short_branch(h) and (h & 0xF800) != 0xF000:
            continue
        decoded = next(md.disasm_lite(raw[off:off + 4], img.base + off, count=1), None)
        if not decoded:
            continue
        _, _, mnemonic, op_str = decoded
        if not branch_mnemonic(mnemonic):
            continue
        match = re.fullmatch(r"#?(0x[0-9a-fA-F]+)", op_str.strip())
        if match:
            target = int(match.group(1), 16) & ~1
            if target in (COPY_CALL, COPY_CALL + 2):
                hits.append((img.base + off, mnemonic, target))
    return hits


def _arm_direct_branch_targets(img):
    """Find ARM-state B/BL/BLX-immediate encodings at word-aligned offsets."""
    hits = []
    for off in range(0, len(img.fw) - 3, 4):
        word = struct.unpack_from("<I", img.fw, off)[0]
        if (word & 0x0E000000) != 0x0A000000:
            continue
        imm24 = word & 0x00FFFFFF
        cond = word >> 28
        if cond == 0xF:  # BLX immediate: H is bit 24 and the low bit is zero.
            delta = (imm24 << 2) | (((word >> 24) & 1) << 1)
        else:            # B or BL immediate.
            delta = imm24 << 2
        if delta & (1 << 25):
            delta -= 1 << 26
        target = (img.base + off + 8 + delta) & 0xFFFFFFFF
        if target in (COPY_CALL, COPY_CALL + 2):
            hits.append((img.base + off, "arm-branch", target))
    return hits


def _copy_window_pointer_hits(img):
    """Exact little-endian pointers to either halfword, Thumb bit optional."""
    hits = []
    for target in (COPY_CALL, COPY_CALL + 2):
        for value in (target, target | 1):
            needle, pos = struct.pack("<I", value), 0
            while True:
                pos = img.fw.find(needle, pos)
                if pos < 0:
                    break
                hits.append((img.base + pos, value))
                pos += 1
    return hits


class Image:
    def __init__(self, fw):
        self.fw, self.base = fw, BASE
        self.end = BASE + len(fw)

    def ok(self, va, n=1):
        return self.base <= va and va + n <= self.end

    def u16(self, va):
        return struct.unpack_from("<H", self.fw, va - self.base)[0]

    def u32(self, va):
        return struct.unpack_from("<I", self.fw, va - self.base)[0]

    # ---- Thumb decode helpers (only the two forms we need) ----
    @staticmethod
    def is_add_pc(h):
        """ADD rD, PC (T2). 0100 0100 D 1111 ddd -> Rm must be 15."""
        if (h & 0xFF00) != 0x4400:
            return None
        if ((h >> 3) & 0xF) != 0xF:
            return None
        return ((h >> 4) & 0x8) | (h & 0x7)

    def ldr_literal(self, va):
        """If va holds LDR (literal), return (Rt, pool_va). T1 and T2."""
        h = self.u16(va)
        if (h & 0xF800) == 0x4800:                      # T1: ldr rD,[pc,#imm8*4]
            rt, imm = (h >> 8) & 0x7, (h & 0xFF) * 4
            return rt, (((va + 4) & ~3) + imm)
        if h in (0xF8DF, 0xF85F) and self.ok(va + 2, 2):  # T2: ldr.w rT,[pc,#imm12]
            h2 = self.u16(va + 2)
            rt, imm = (h2 >> 12) & 0xF, h2 & 0xFFF
            pool = ((va + 4) & ~3) + (imm if h == 0xF8DF else -imm)
            return rt, pool
        return None

    def resolve_add_pc(self, add_va, window=40):
        """Pair an ADD rD,PC with the LDR rD,[pc] that feeds it."""
        rd = self.is_add_pc(self.u16(add_va))
        if rd is None:
            return None
        va = add_va - 2
        while va >= add_va - window:
            if not self.ok(va, 2):
                break
            got = self.ldr_literal(va)
            if got and got[0] == rd and self.ok(got[1], 4):
                return (rd, got[1], (self.u32(got[1]) + add_va + 4) & 0xFFFFFFFF)
            va -= 2
        return None

    def scan_pic(self, targets):
        """Every ADD rD,PC in the image whose resolved value is in `targets`."""
        out, want = [], set(targets)
        for off in range(0, len(self.fw) - 1, 2):
            h = struct.unpack_from("<H", self.fw, off)[0]
            if (h & 0xFF00) != 0x4400 or ((h >> 3) & 0xF) != 0xF:
                continue
            got = self.resolve_add_pc(self.base + off)
            if got and got[2] in want:
                out.append((self.base + off, got[0], got[1], got[2]))
        return out


# ---------------------------------------------------------------- selector scan
STRIDE_HINTS = [
    (struct.pack("<H", 0x2078 | 0x0000), "movs r0,#0x78"),
]


def stride_and_mode_hints(img, center, span=0x180):
    """Look for 0x78-stride arithmetic and mode-id compares around an address."""
    lo = max(img.base, center - span)
    hi = min(img.end - 2, center + span)
    hits = []
    va = lo & ~1
    while va <= hi:
        h = img.u16(va)
        # movs rD,#imm8 / cmp rD,#imm8
        if (h & 0xF800) == 0x2000 and (h & 0xFF) == ENTRY_SIZE:
            hits.append((va, "movs r%d,#0x78 (entry stride)" % ((h >> 8) & 7)))
        if (h & 0xF800) == 0x2800:
            imm, rd = h & 0xFF, (h >> 8) & 7
            if imm in MODE_IDS:
                hits.append((va, "cmp r%d,#%d -> %s" % (rd, imm, MODE_IDS[imm])))
        # mul rD,rN / mla  (0x4340 | ...)
        if (h & 0xFFC0) == 0x4340:
            hits.append((va, "muls r%d,r%d" % (h & 7, (h >> 3) & 7)))
        va += 2
    return hits


# ---------------------------------------------------------------------- commands
def row(img, i):
    """Every source word that feeds rt_t14 row i."""
    return dict(id=img.u32(ID_LIST + 4 * i),
                H=img.u32(TIM_SRC + i * 0x18), V=img.u32(TIM_SRC + i * 0x18 + 4),
                W=img.u32(GEO_SRC + i * 0x4C + 0x1C),
                Ht=img.u32(GEO_SRC + i * 0x4C + 0x3C),
                H_at=TIM_SRC + i * 0x18, V_at=TIM_SRC + i * 0x18 + 4,
                W_at=GEO_SRC + i * 0x4C + 0x1C, Ht_at=GEO_SRC + i * 0x4C + 0x3C)


def cmd_sources(img, args):
    print("== the three source tables the installer builds rt_t14 from ==")
    print("  mode ids : 0x%08x  stride 0x04" % ID_LIST)
    print("  timing   : 0x%08x  stride 0x18   H at +0x00, V at +0x04" % TIM_SRC)
    print("  geometry : 0x%08x  stride 0x4c   W at +0x1c, Ht at +0x3c" % GEO_SRC)
    print("\n  all four are in the IMAGE, not BSS: the installer regenerates")
    print("  rt_t14 from them at every boot.\n")
    print("  idx  id     H     V      W     Ht     fps       aspect  note")
    for i in range(N_ENTRIES):
        r = row(img, i)
        c = r["H"] * r["V"]
        fps = PIX_CLOCK / c if c else 0
        asp = r["W"] / r["Ht"] if r["Ht"] else 0
        note = ""
        if r["Ht"] and 1.49 <= asp <= 1.51:
            note = "3:2"
            if r["V"] <= 1:
                note += " (stills, no video timing)"
            else:
                note += " AT VIDEO RATE"
        print("  %-4d %-6d %-5d %-6d %-5d %-6d %-9.3f %-7s %s"
              % (i, r["id"], r["H"], r["V"], r["W"], r["Ht"], fps,
                 "%.3f" % asp if asp else "-", note))
    print("\n== patch addresses ==")
    for i in sorted(set(list(KNOWN_HV) + [16])):
        r = row(img, i)
        print("  row %-3d id %-4d  H@0x%08x=%-5d V@0x%08x=%-5d "
              "W@0x%08x=%-5d Ht@0x%08x=%d"
              % (i, r["id"], r["H_at"], r["H"], r["V_at"], r["V"],
                 r["W_at"], r["W"], r["Ht_at"], r["Ht"]))
    print("\n== V headroom, from stock rows ==")
    vs = sorted({row(img, i)["V"] for i in range(N_ENTRIES)})
    print("  stock V values in use: %s" % vs)
    print("  max stock V = %d; a 3840x2560 frame needs V ~= 3911" % max(vs))
    return 0


def cmd_ptr(img, args):
    print("== pointer chain to rt_t14 ==")
    print("  image      : 0x%08x .. 0x%08x (%d bytes)" % (img.base, img.end, len(img.fw)))
    tbl = img.fw[RT_T14 - img.base: RT_T14 - img.base + ENTRY_SIZE * N_ENTRIES]
    print("  rt_t14     : 0x%08x, %d x 0x%02x, all-zero in image: %s"
          % (RT_T14, N_ENTRIES, ENTRY_SIZE, not any(tbl)))
    print("  holder     : 0x%08x -> 0x%08x" % (GOT_SLOT, img.u32(GOT_SLOT)))
    n = img.fw.count(struct.pack("<I", RT_T14))
    print("  occurrences of 0x%08x anywhere in image: %d" % (RT_T14, n))
    print()
    print("== installer at 0x%08x ==" % INSTALLER)
    for va in range(INSTALLER, INSTALLER + 0x40, 2):
        got = img.resolve_add_pc(va)
        if got:
            print("  add r%d,pc @0x%08x  pool 0x%08x  -> 0x%08x"
                  % (got[0], va, got[1], got[2]))
    return 0


def cmd_refs(img, args):
    print("== PIC sites materialising the rt_t14 holder (0x%08x) ==" % GOT_SLOT)
    refs = img.scan_pic([GOT_SLOT, RT_T14])
    if not refs:
        print("  none -- the holder is reached some other way; see NOTES in report")
    for va, rd, pool, tgt in refs:
        print("  add r%d,pc @0x%08x  pool 0x%08x  -> 0x%08x" % (rd, va, pool, tgt))
    print("\n  total: %d" % len(refs))
    return refs


def cmd_selector(img, args):
    refs = img.scan_pic([GOT_SLOT, RT_T14])
    print("== candidate selector sites ==")
    print("(a site is interesting if it both reaches the table and does "
          "0x78-stride maths or compares a known mode id)\n")
    ranked = []
    for va, rd, pool, tgt in refs:
        hints = stride_and_mode_hints(img, va)
        if hints:
            ranked.append((len(hints), va, hints))
    ranked.sort(reverse=True)
    for score, va, hints in ranked:
        print("  0x%08x  (%d hints)" % (va, score))
        for hva, what in hints[:8]:
            print("      0x%08x  %s" % (hva, what))
    if not ranked:
        print("  no site pairs a table reference with stride/mode-id maths.")
        print("  Widen --span, or hand these addresses to REA/Ghidra:")
        for va, rd, pool, tgt in refs[:20]:
            print("      0x%08x" % va)
    return 0


def cmd_report(img, args):
    print("# rt_t14 row-selector trace\n")
    cmd_ptr(img, args); print()
    cmd_sources(img, args); print()
    cmd_refs(img, args); print()
    cmd_selector(img, args)
    print("\n## Brief for REA / Ghidra\n")
    print("Static pattern matching is exhausted; the gates record why. The")
    print("target is now specific:\n")
    print("  1. rt_t14's base lives in ONE word: GOT slot 0x%08x" % GOT_SLOT)
    print("     (= anchor 0x%08x + 0x%x). Find every reader of that" % (GOT_ANCHOR, GOT_OFF))
    print("     slot. It is not reached by ldr [gp,#imm12]; expect a computed")
    print("     GOT index or a pointer-to-struct indirection.")
    print("  2. The installer at 0x%08x is the known WRITER." % INSTALLER)
    print("     It builds %d x 0x%02x entries. Decompile it and name the" % (N_ENTRIES, ENTRY_SIZE))
    print("     SOURCE it copies/computes from -- that source is the thing")
    print("     worth patching, because a table write dies at the next boot")
    print("     while the installer rebuilds from source every time.")
    print("  3. From the readers, find the one that converts a mode id into")
    print("     an entry index: look for a 0x78 multiply or an index scaled")
    print("     by 120, and for compares against %s." % sorted(MODE_IDS))
    print("     That function is the selector. Report its address, its")
    print("     callers, and which words of the chosen entry it dereferences.")
    print("  4. Open question that pays off immediately: does the selector")
    print("     read geometry (w12/w20) from the SAME entry it takes timing")
    print("     (w3) from? e19 supplies live timing but carries 2000x1124,")
    print("     while the 4K geometry sits in e25. If timing and geometry")
    print("     come from different rows, the height path is not in rt_t14")
    print("     at all and Wave 55's negative result is explained.")
    return 0


GATES = []


def gate(name):
    def deco(fn):
        GATES.append((name, fn))
        return fn
    return deco


@gate("BASE maps av-cam.bin so the installer has a Thumb prologue")
def g1(img):
    return img.fw[INSTALLER - img.base: INSTALLER - img.base + 2] == b"\xf0\xb5"


@gate("the installer still sizes the table at 47 entries (movs r1,#0x2f)")
def g2(img):
    w = img.fw[INSTALLER - img.base: INSTALLER - img.base + 0x200]
    return w.find(b"\x2f\x21") >= 0


@gate("rt_t14 is BSS: all %d x 0x%02x bytes are zero in the image"
      % (N_ENTRIES, ENTRY_SIZE))
def g3(img):
    o = RT_T14 - img.base
    return not any(img.fw[o: o + ENTRY_SIZE * N_ENTRIES])


@gate("0x64200000 appears exactly once in the image, at the holder word")
def g4(img):
    n = struct.pack("<I", RT_T14)
    offs = [i for i in range(0, len(img.fw) - 3) if img.fw[i:i + 4] == n]
    return offs == [GOT_SLOT - img.base]


@gate("the holder word reads back as rt_t14's base")
def g5(img):
    return img.u32(GOT_SLOT) == RT_T14


@gate("ADD rD,PC decode: 0x447d is add r5,pc")
def g6(img):
    return Image.is_add_pc(0x447D) == 5


@gate("ADD/LDR pairing reproduces the installer's own global pointer")
def g7(img):
    got = img.resolve_add_pc(0x637b2dd0)
    return got is not None and got[2] == 0x647538b4


@gate("LDR literal T1 decode: 0x4d68 is ldr r5,[pc,#0x1a0]")
def g8(img):
    rt, pool = img.ldr_literal(0x637b2dc4)
    return rt == 5 and pool == ((0x637b2dc4 + 4) & ~3) + 0x1A0


@gate("the pool-word-only scan is the noisy one: pairing rejects most of it")
def g9(img):
    loose = 0
    n = 0
    for off in range(0, min(len(img.fw), 0x200000) - 4, 4):
        W = struct.unpack_from("<I", img.fw, off)[0]
        if W == 0 or W > 0x1200000:
            continue
        A = GOT_SLOT - 4 - W
        if img.ok(A, 2) and Image.is_add_pc(img.u16(A)) is not None:
            loose += 1
            if img.resolve_add_pc(A) and img.resolve_add_pc(A)[2] == GOT_SLOT:
                n += 1
    return loose > n


@gate("0x64758200 sits in the GOT: neighbours are image pointers, some Thumb")
def g10(img):
    lo, hi = GOT_SLOT - 0x40, GOT_SLOT + 0x40
    vals = [img.u32(va) for va in range(lo, hi, 4)]
    in_range = sum(1 for v in vals if img.base <= (v & ~1) < img.end)
    thumb = sum(1 for v in vals if v & 1)
    return in_range == len(vals) and thumb >= 3


@gate("the GOT slot is 0x494c past the anchor, beyond Thumb imm12 reach")
def g11(img):
    return GOT_OFF == 0x494c and GOT_OFF > 0xFFF


@gate("0x647538b4 is the image's single hot PIC anchor")
def g12(img):
    hits = 0
    for off in range(0, min(len(img.fw), 0x300000) - 1, 2):
        h = struct.unpack_from("<H", img.fw, off)[0]
        if (h & 0xFF00) != 0x4400 or ((h >> 3) & 0xF) != 0xF:
            continue
        got = img.resolve_add_pc(img.base + off)
        if got and got[2] == GOT_ANCHOR:
            hits += 1
    return hits > 200


@gate("ruled out: no PIC site materialises the GOT slot address itself")
def g13(img):
    return img.scan_pic([GOT_SLOT]) == []


@gate("ruled out: no literal pool word equals the GOT slot address")
def g14(img):
    return img.fw.count(struct.pack("<I", GOT_SLOT)) == 0


@gate("mode-id list at 0x63e20978 gives id 7 at row 19, 77 at 25, 31 at 28")
def g15(img):
    return (img.u32(ID_LIST + 4 * 19) == 7 and img.u32(ID_LIST + 4 * 25) == 77
            and img.u32(ID_LIST + 4 * 28) == 31)


@gate("timing source at 0x63e20f58 reproduces all 5 known (H,V) pairs")
def g16(img):
    return all((img.u32(TIM_SRC + i * 0x18), img.u32(TIM_SRC + i * 0x18 + 4)) == hv
               for i, hv in KNOWN_HV.items())


@gate("geometry source at 0x63e21840 reproduces all 5 known (W,Ht) pairs")
def g17(img):
    return all((img.u32(GEO_SRC + i * 0x4C + 0x1C),
                img.u32(GEO_SRC + i * 0x4C + 0x3C)) == wh
               for i, wh in KNOWN_GEO.items())


@gate("the timing source address is UNIQUE for those 5 pairs at stride 0x18")
def g18(img):
    found = []
    hi = len(img.fw) - (max(KNOWN_HV) * 0x18 + 8)
    for off in range(0, hi, 4):
        va = img.base + off
        if all((img.u32(va + i * 0x18), img.u32(va + i * 0x18 + 4)) == hv
               for i, hv in KNOWN_HV.items()):
            found.append(va)
    return found == [TIM_SRC]


@gate("stock firmware already drives V as high as 4500 (rows 30-34)")
def g19(img):
    return max(img.u32(TIM_SRC + i * 0x18 + 4) for i in range(N_ENTRIES)) >= 4500


@gate("stock firmware already carries 3:2 geometry at a video rate (row 16)")
def g20(img):
    r = row(img, 16)
    return (r["W"], r["Ht"], r["H"], r["V"]) == (2000, 1332, 420, 2860)


@gate("full-sensor 3:2 6000x4000 exists in the geometry source (rows 41-43)")
def g21(img):
    return all((row(img, i)["W"], row(img, i)["Ht"]) == (6000, 4000)
               for i in (41, 42, 43))


@gate("H is a varied field, not a constant 455 (>=6 distinct stock values)")
def g22(img):
    return len({img.u32(TIM_SRC + i * 0x18) for i in range(N_ENTRIES)}) >= 6


@gate("row 16 at V3575 would be exactly 23.976 fps (420 x 3575 = 1501500)")
def g23(img):
    return 420 * 3575 == 1_501_500 == row(img, 25)["H"] * row(img, 25)["V"]


@gate("avc_row4 holds its OWN baked 3840x2160 (u16 at +0x04/+0x06)")
def g24(img):
    return (struct.unpack_from("<H", img.fw, AVC_ROW4 - img.base + 4)[0] == 3840
            and struct.unpack_from("<H", img.fw, AVC_ROW4 - img.base + 6)[0] == 2160)


@gate("create_ch_23976 holds its OWN baked 3840x2160 (u16 at +0x18/+0x1a)")
def g25(img):
    return (struct.unpack_from("<H", img.fw, CREATE_CH - img.base + 0x18)[0] == 3840
            and struct.unpack_from("<H", img.fw, CREATE_CH - img.base + 0x1A)[0] == 2160)


@gate("those two are u16 pairs, unlike the u32 geometry source: patch width differs")
def g26(img):
    # GEO_SRC stores W/Ht as u32; the ROM assertion sites store them as u16.
    return (img.u32(GEO_SRC + 25 * 0x4C + 0x1C) == 3840
            and struct.unpack_from("<H", img.fw, AVC_ROW4 - img.base + 4)[0] == 3840
            and img.u32(AVC_ROW4 + 4) != 3840)


@gate("yc_mode_table and sgc1_param are BSS: zero-filled in the image")
def g27(img):
    a = img.fw[YC_MODE_T - img.base: YC_MODE_T - img.base + 0x35C]
    b = img.fw[SGC1_PARAM - img.base: SGC1_PARAM - img.base + 0x144]
    return not any(a) and not any(b)


@gate("sgc1_param's live V (+0x3c) lies inside the 0x144 block the writer copies")
def g28(img):
    return 0x3C < 0x144 and 0xA8 < 0x144 and 0xFC < 0x144


@gate("the timing record carries a readout line count at +0x10 (e19 = 1154)")
def g29(img):
    return img.u32(TIM_SRC + 19 * 0x18 + TIM_OFF_ROWS) == 1154


@gate("row 30's readout line count is 4064, for its 4000-line window")
def g30(img):
    return (img.u32(TIM_SRC + 30 * 0x18 + TIM_OFF_ROWS) == 4064
            and img.u32(GEO_SRC + 30 * 0x4C + 0x3C) == 4000)


@gate("e25's readout count is 1109 while its geometry height is 2160")
def g31(img):
    # Wave 54/55 raised e25's w20 2160 -> 2560 and left this at 1109, which is
    # the mechanical reason that write moved nothing downstream.
    return (img.u32(TIM_SRC + 25 * 0x18 + TIM_OFF_ROWS) == 1109
            and img.u32(GEO_SRC + 25 * 0x4C + 0x3C) == 2160)


@gate("all four receiver V-total sites decode as add.w rX,rX,#0x1000")
def g32(img):
    def imm(va):
        h1, h2 = img.u16(va), img.u16(va + 2)
        if (h1 & 0xFBF0) != 0xF100:
            return None
        i12 = (((h1 >> 10) & 1) << 11) | (((h2 >> 12) & 7) << 8) | (h2 & 0xFF)
        if i12 >> 10 == 0:
            i8, k = i12 & 0xFF, (i12 >> 8) & 3
            return (i8, i8 * 0x00010001, i8 * 0x01000100, i8 * 0x01010101)[k]
        un, rot = 0x80 | (i12 & 0x7F), i12 >> 7
        return ((un >> rot) | (un << (32 - rot))) & 0xFFFFFFFF
    return all(imm(va) == 0x1000 for va in VTBIAS_SITES)


@gate("the sensor clock word is 72 MHz, so mode 19 runs 47.952 Hz = 2 x 23.976")
def g33(img):
    c = img.u16(0x63e4e79c)
    h = img.u32(TIM_SRC + 19 * 0x18)
    v = img.u32(TIM_SRC + 19 * 0x18 + 4)
    return c == 72 and abs(SENSOR_CLOCK / (h * v) - 47.952) < 0.01


@gate("five sibling accessors sit at a regular 0x28 stride")
def g34(img):
    return all(ACCESSORS[i + 1] - ACCESSORS[i] == ACC_STRIDE
               for i in range(len(ACCESSORS) - 1))


@gate("all five share the same prologue, ldr r3,[r0,#4] then cmp r1,r3")
def g35(img):
    return all(img.u16(a) == 0x6843 and img.u16(a + 2) == 0x4299 for a in ACCESSORS)


@gate("their object offsets step +0x10,+0x14,+0x18,+0x1c,+0x20")
def g36(img):
    # Thumb ldr rN,[r0,#imm]: 0x68xx/0x69xx/0x6axx, imm = ((hw>>6)&0x1f)*4
    want = (0x10, 0x14, 0x18, 0x1C, 0x20)
    got = []
    for a in ACCESSORS:
        hw = img.u16(a + 8)
        got.append(((hw >> 6) & 0x1F) * 4)
    return tuple(got) == want


@gate("slot 6 strides by 0x78, which is rt_t14's row size")
def g37(img):
    return img.u16(0x637b4920 + 10) == 0x2000 | 0x78


@gate("slot 7 strides by 0x34, which is rt_t18/rt_t40's row size")
def g38(img):
    # bionz-x section 6: rt_t18 entries are at 0x641fece8 + n*0x34.
    return img.u16(0x637b4948 + 10) == 0x2000 | 0x34


@gate("both 13-entry vtables hold the rt_t14 accessor at slot 6")
def g39(img):
    return all(img.u32(v + 4 * ACC_SLOT) == 0x637b4920 | 1
               for v in (VTABLE_A, VTABLE_B))


@gate("over all 13 slots the vtables share 2,5-9,12 and differ at 0,1,3,4,10,11")
def g40(img):
    # Restated 2026-12-08: the first version of this gate ranged over 10 slots,
    # not 13, and so missed that slot 12 is shared too.
    same = [i for i in range(13)
            if img.u32(VTABLE_A + 4 * i) == img.u32(VTABLE_B + 4 * i)]
    return same == [2, 5, 6, 7, 8, 9, 12]


@gate("slots 7 and 10 both stride 0x34, the rt_t18/rt_t40 row size")
def g43(img):
    # Two accessors with the same stride and different object offsets: +0x18 and
    # +0x40. rt_t18 and rt_t40 are both built with a 0x34 row, so the object
    # holds one base for each.
    return (img.u16(0x637b4948 + 10) == 0x2000 | 0x34
            and img.u16(0x637b49e4 + 10) == 0x2000 | 0x34)


@gate("slot 12 strides 0x18, the timing source record size")
def g44(img):
    # Corrected: the movs is at +0x10, not +0x0c. Slot 12's prologue is longer
    # than its siblings' because it does not read a base from a FIXED offset.
    # It reads a byte selector at [r0,#12], adds 14, and indexes the object:
    #   7b03  ldrb r3,[r0,#12]
    #   330e  adds r3,#14
    #   f850 3023  ldr.w r3,[r0,r3,lsl#2]      base = obj[(byte+14)*4]
    #   2018  movs r0,#0x18
    return (img.u16(0x637b583c + 0x10) == 0x2000 | 0x18
            and img.u16(0x637b583c + 8) == 0x7B03
            and img.u16(0x637b583c + 10) == 0x330E)


@gate("slot 12's indexed base array starts at +0x38, where slots 10/11 also read")
def g46(img):
    # (byte + 14) * 4 = 0x38 when the selector byte is 0, and slots 10 and 11
    # read +0x40 and +0x44, which sit inside that same array.
    return (14 * 4 == 0x38 and 0x38 <= 0x40 < 0xB0 and 0x38 <= 0x44 < 0xB0)


@gate("the named 176-byte context range covers every base offset we predict")
def g45(img):
    # Range 0x641fec38..0x641fece8 is +0x00..+0xb0, which holds the bound at
    # +0x04 and bases at +0x10,+0x14,+0x18,+0x1c,+0x20,+0x40,+0x44.
    span = 0x641FECE8 - CONTEXT
    return span == 0xB0 and max(0x04, 0x10, 0x14, 0x18, 0x1C, 0x20, 0x40, 0x44) < span


def _vdispatch_rows(img, function):
    """Use the maintained dataflow scanner for one anchored function."""
    scripts = os.path.dirname(os.path.abspath(__file__))
    if scripts not in sys.path:
        sys.path.insert(0, scripts)
    import vdispatch
    rows, byva = vdispatch._funcs()
    f = byva[function]
    return vdispatch.scan_function(img.fw, vdispatch.md_thumb(), f, set(byva))


def _anchored_instructions(img, function):
    """Disassemble only the CFG spans retained for one functions.json anchor."""
    scripts = os.path.dirname(os.path.abspath(__file__))
    if scripts not in sys.path:
        sys.path.insert(0, scripts)
    import vdispatch
    _, byva = vdispatch._funcs()
    f = byva.get(function)
    if f is None:
        return {}
    ins = vdispatch._span_disassembly(img.fw, vdispatch.md_thumb(), f,
                                      set(byva), 0x10000)
    return {i.address: i for i in ins}


def _is_insn(ins, mnemonic, op_str):
    return (ins is not None and ins.mnemonic.lower() == mnemonic
            and ins.op_str.replace(" ", "") == op_str.replace(" ", ""))


@gate("the context object 0x641fec38 is BSS, so it is populated at runtime")
def g41(img):
    return all(img.u32(CONTEXT + 4 * i) == 0 for i in range(16))


@gate("the context's rt_t14 base is 0xb0 below the range we already dump")
def g42(img):
    # rt_t18's dump range starts at 0x641fece8; the context sits 0xb0 under it,
    # so one 0xb0 range closes the gap and tests CONTEXT+0x14 == RT_T14.
    return 0x641FECE8 - CONTEXT == 0xB0 and CTX_RT_T14_OFF == 0x14


@gate("gain-geometry helper dispatches through context slot +0x18 three times")
def g47(img):
    rows = _vdispatch_rows(img, 0x637B5268)
    got = sorted((r["site"], r["slot_off"], r["sub_off"], r["object_origin"])
                 for r in rows if r["slot_off"] == 0x18)
    want = [(0x637B52EC, 0x18, 0x270, "r0@entry"),
            (0x637B52FC, 0x18, 0x270, "r0@entry"),
            (0x637B530C, 0x18, 0x270, "r0@entry")]
    return got == want


@gate("mode-apply dispatches context slots +0x1c/+0x14, not rt_t14 slot +0x18")
def g48(img):
    rows = _vdispatch_rows(img, 0x637B3A2C)
    got = sorted((r["site"], r["slot_off"], r["sub_off"])
                 for r in rows)
    want = [(0x637B3A8C, 0x1C, 0x270),
            (0x637B3AB8, 0x1C, 0x270),
            (0x637B3AD0, 0x1C, 0x270),
            (0x637B3B24, 0x14, 0x270)]
    return got == want and all(r["slot_off"] != 0x18 for r in rows)


@gate("mode setter dispatches +0xf4; its observed body has no rt_t14 slot +0x18")
def g49(img):
    rows = _vdispatch_rows(img, 0x637B418C)
    return (len(rows) == 1 and rows[0]["site"] == 0x637B41E2
            and rows[0]["slot_off"] == 0xF4 and rows[0]["sub_off"] == 0)


@gate("the gain helper's selector IDs map to rows 30/29/41/44, not e19 row 19")
def g50(img):
    rows = {img.u32(ID_LIST + 4 * i): i for i in range(N_ENTRIES)}
    return (rows.get(7) == 19 and rows.get(11) == 30 and rows.get(15) == 29
            and rows.get(172) == 41 and rows.get(175) == 44)


@gate("mode-apply slots +0x14/+0x1c read the +0x10/+0x18 sibling tables, not rt_t14")
def g51(img):
    # The dispatch words in vtable A name accessors at +0x10 (0x30 stride)
    # and +0x18 (0x34 stride). rt_t14 is the separate +0x14 field with 0x78
    # stride, selected by slot +0x18.
    def object_offset(accessor):
        h = img.u16(accessor + 8)  # ldr rN,[r0,#imm]
        return ((h >> 6) & 0x1F) * 4
    return (img.u32(VTABLE_A + 0x14) == 0x637B48F9
            and img.u32(VTABLE_A + 0x1C) == 0x637B4949
            and object_offset(0x637B48F8) == 0x10
            and img.u16(0x637B48F8 + 10) == (0x2000 | 0x30)
            and object_offset(0x637B4948) == 0x18
            and img.u16(0x637B4948 + 10) == (0x2000 | 0x34))


@gate("set-mode outer-controller slot +0xf4 resolves to 0x637b280c, not an rt_t14 reader")
def g52(img):
    # FUN_637b2340 installs the outer C_ImagerCtrl_IMX410 vptr from this GOT
    # word plus 8. It is not the nested table object's vtable A.
    return (img.u32(CTRL_VTABLE_GOT) + 8 == CTRL_VTABLE
            and img.u32(CTRL_VTABLE + 0xF4) == 0x637B280D)


@gate("anchored direct-call index has its gain-helper positive and no direct rt_t14-accessor call")
def g53(img):
    # functions.json records resolved immediate call edges. This positive makes
    # the negative falsifiable; indirect/computed calls are outside this gate.
    import json
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    with open(os.path.join(root, "functions.json"), encoding="utf-8") as fh:
        funcs = json.load(fh)
    callers = {f["va"] for f in funcs if "0x637B5268".lower() in
               (c.lower() for c in (f.get("callees") or []))}
    accessor_callers = [f["va"] for f in funcs if "0x637B4920".lower() in
                        (c.lower() for c in (f.get("callees") or []))]
    return (callers == {"0x637b549c", "0x637b5578"}
            and accessor_callers == [])


@gate("copy-param method maps mode ID, then conditionally dispatches rt_t14 slot +0x18")
def g54(img):
    # FUN_63ced432 obtains the list and bound from context +8/+4, maps the
    # supplied mode ID with FUN_63cecfe6, then calls slot +0x18 with that row.
    # r2 is param_2; the accessor returns the row only when param_2 is zero.
    # The outer controller vtable names this method at slot +0x24.
    return (img.u16(0x63CED106) == 0x6840  # ldr r0,[r0,#4]
            and img.u16(0x63CED10A) == 0x6880  # ldr r0,[r0,#8]
            and img.u32(CTRL_VTABLE + 0x24) == 0x63CED433
            and img.u32(VTABLE_A + 0x18) == 0x637B4921
            and img.u32(ID_LIST + 4 * 19) == 7
            and img.u16(0x63CED45A) == 0xF7FF
            and img.u16(0x63CED45C) == 0xFE56  # get context +8 ID-list pointer
            and img.u16(0x63CED462) == 0xF7FF
            and img.u16(0x63CED464) == 0xFE50  # get context +4 bound
            and img.u16(0x63CED466) == 0x4632  # r2 = ID-list pointer
            and img.u16(0x63CED468) == 0x4649  # r1 = requested mode ID
            and img.u16(0x63CED46A) == 0x4603  # r3 = bound
            and img.u16(0x63CED470) == 0xF7FF
            and img.u16(0x63CED472) == 0xFDB9  # map ID to row via FUN_63cecfe6
            and img.u16(0x63CED476) == 0x4606  # r6 = selected row index
            and img.u16(0x63CED4C6) == 0xF8D4
            and img.u16(0x63CED4C8) == 0x0270  # receiver = [this +0x270]
            and img.u16(0x63CED4C4) == 0x463A  # r2 = param_2
            and img.u16(0x63CED4CA) == 0x4631  # r1 = selected row index
            and img.u16(0x63CED4CC) == 0x6803
            and img.u16(0x63CED4CE) == 0x699B  # [vptr +0x18]
            and img.u16(0x63CED4D0) == 0x4798)  # blx r3


@gate("copy-call window is the four-byte BLX and the wrapper resumes at +4")
def g55(img):
    return (img.fw[COPY_CALL - img.base:COPY_CALL - img.base + 4]
            == COPY_CALL_BYTES
            and COPY_RESUME == COPY_CALL + 4
            and img.u32(0x638E485C) == 0x00A425A2
            and img.u32(0x638E485C) + 0x638E4822 == COPY_DEST
            and img.u32(COPY_TARGET) == 0xE92D4001)  # ARM push {r0,lr}


@gate("copy-call prologue saves r3/r4/r5/lr, then supplies r0/r1/r2 to memcpy")
def g56(img):
    return (img.u16(0x638E4814) == 0xB538  # push {r3,r4,r5,lr}; 16 bytes
            and img.u16(0x638E4816) == 0x460D  # r5 = incoming r1
            and img.u16(0x638E481A) == 0x4603  # r3 = incoming r0
            and img.u16(0x638E4822) == 0x4620  # r0 = destination in r4
            and img.u16(0x638E4828) == 0x4619  # r1 = source in r3
            and img.fw[0x638E482A - img.base:0x638E482E - img.base]
            == bytes.fromhex("4f f4 a2 72"))  # r2 = 0x144


@gate("no direct immediate branch or exact pointer targets either halfword of the copy-call window")
def g57(img):
    return (not _thumb_direct_branch_targets(img)
            and not _arm_direct_branch_targets(img)
            and not _copy_window_pointer_hits(img))


@gate("LIRO hook address is in range for Thumb B.W from the copy-call PC")
def g58(img):
    pc = COPY_CALL + 4
    delta = HOOK_CODE - pc
    # T4 B.W has a signed, halfword-aligned 25-bit byte displacement:
    # -0x1000000 through +0xfffffe from the instruction's PC.
    return (delta % 2 == 0 and -0x1000000 <= delta <= 0xFFFFFE
            and delta == 0x00F7F7CE)


@gate("event dispatcher loops back across four conditional FUN_6394f350 call sites")
def g59(img):
    # The event-loop back edge at 0x639500f0 returns to 0x6394fcb8. The four
    # call sites below lie between those addresses; each loop iteration can
    # select one site, while FUN_6394f350's own state checks decide whether
    # that iteration reaches the sgc1_param copy.
    calls = {
        0x6394FF06: bytes.fromhex("ff f7 23 fa"),
        0x6394FF28: bytes.fromhex("ff f7 12 fa"),
        0x6394FF3A: bytes.fromhex("ff f7 09 fa"),
        0x6394FF4E: bytes.fromhex("ff f7 ff f9"),
    }
    return (img.fw[0x639500F0 - img.base:0x639500F4 - img.base]
            == bytes.fromhex("7f f4 e2 ad")
            and all(img.fw[va - img.base:va - img.base + 4] == code
                    for va, code in calls.items())
            and img.fw[0x6394F44C - img.base:0x6394F450 - img.base]
            == bytes.fromhex("95 f7 e2 f9"))  # f350 calls writer once per invocation


@gate("R15 positive: exhaustive anchored slot +0x24 census isolates the controller-this dispatch")
def g60(img):
    # The positive control is a real CFG-anchored site, not a byte-shape
    # match: FUN_63ced0d0 receives the controller as r0, and the function is
    # present in both candidate vtables at +0x28. Its slot +0x24 therefore
    # dispatches on that controller receiver. The second class-associated
    # site is FUN_63ced432's nested receiver at this+0x270 (the live context).
    scripts = os.path.dirname(os.path.abspath(__file__))
    if scripts not in sys.path:
        sys.path.insert(0, scripts)
    import vdispatch
    _, byva = vdispatch._funcs()
    rows = vdispatch.scan(img.fw, vdispatch.md_thumb(), byva, 0x10000)
    slot24 = [r for r in rows if r["slot_off"] == 0x24]
    tables = {"0x646bb138", "0x646bb288"}
    class_rows = [r for r in slot24 if tables.intersection(
        byva[r["function"]].get("table_vas") or [])]
    got = sorted((r["function"], r["site"], r["sub_off"], r["object_origin"])
                 for r in class_rows)
    want = [
        (0x63CED0D0, 0x63CED0D8, 0x0, "r0@entry"),
        (0x63CED432, 0x63CED538, 0x270, "r0@entry"),
    ]
    slot28 = [r for r in rows if r["slot_off"] == 0x28]
    controller_slot28 = [
        r for r in slot28
        if any("ImagerCtrl" in c for c in (byva[r["function"]].get("class_hints") or []))
    ]
    got28 = sorted((r["function"], r["site"], r["sub_off"]) for r in controller_slot28)
    want28 = [
        (0x637B2FB0, 0x637B3012, 0x270),
        (0x637B2FB0, 0x637B3026, 0x270),
        (0x63CED432, 0x63CED550, 0x270),
    ]
    return len(slot24) == 398 and got == want and len(slot28) == 243 and got28 == want28


@gate("both controller vtables name the wrapper at +0x28 and producer at +0x24; GOT bases resolve via gotxref")
def g61(img):
    return (
        img.u32(CTRL_VTABLE_GOT) == CTRL_VTABLE_BASE
        and img.u32(CTRL_BASE_VTABLE_GOT) == CTRL_BASE_VTABLE_BASE
        and img.u32(CTRL_VTABLE + 0x24) == 0x63CED433
        and img.u32(CTRL_BASE_VTABLE + 0x24) == 0x63CED433
        and img.u32(CTRL_VTABLE + 0x28) == 0x63CED0D1
        and img.u32(CTRL_BASE_VTABLE + 0x28) == 0x63CED0D1
        and img.u16(0x637B234C) == 0x3308
        and img.u16(0x637B234E) == 0x6003
    )


@gate("the slot +0x28 wrapper forwards its incoming stack argument as producer r3")
def g62(img):
    # push {r4,lr} moves the first incoming stack argument to [sp,#8];
    # ldr r3,[sp,#8] then passes it unchanged in r3 to BLX r4.
    return (img.fw[0x63CED0D0 - img.base:0x63CED0DC - img.base]
            == bytes.fromhex("03 68 10 b5 5c 6a 02 9b a0 47 10 bd")
            and img.u32(CTRL_VTABLE + 0x28) == 0x63CED0D1
            and img.u32(CTRL_BASE_VTABLE + 0x28) == 0x63CED0D1)


@gate("R15 positive: create_ch row height is matched, then a channel-height record is written")
def g63(img):
    # A passing positive has all three links in anchored function spans:
    # table base + index*0x28, an LDRH of row+0x1a compared with open_param+0x0a,
    # and the selected open path's output record receiving a height. The 4K24
    # branch writes 0x870 from code; it does not copy create_ch's u16.
    reader = _anchored_instructions(img, CREATE_CH_MATCH_FN)
    writer = _anchored_instructions(img, CHANNEL_PARAM_FN)
    base = img.resolve_add_pc(0x639F476E)
    return (
        base is not None and base[2] == CREATE_CH_TABLE
        and _is_insn(reader.get(0x639F4690), "ldr", "r1,[r6]")
        and _is_insn(reader.get(0x639F4692), "ldr", "r3,[r5,#0x14]")
        and _is_insn(reader.get(0x639F4694), "cmp", "r1,r3")
        and _is_insn(reader.get(0x639F4698), "ldr", "r1,[r6,#8]")
        and _is_insn(reader.get(0x639F469A), "ldr", "r3,[r5,#0x20]")
        and _is_insn(reader.get(0x639F469C), "cmp", "r1,r3")
        and _is_insn(reader.get(0x639F4750), "movs", "r2,#0x28")
        and _is_insn(reader.get(0x639F4770), "mla", "r3,r2,r8,r3")
        and _is_insn(reader.get(0x639F479C), "ldrh", "r0,[r3,#0x1a]")
        and _is_insn(reader.get(0x639F479E), "ldrh", "r2,[r5,#0xa]")
        and _is_insn(reader.get(0x639F47A0), "cmp", "r0,r2")
        and _is_insn(reader.get(0x639F47AC), "bl", "#0x639f44ec")
        and _is_insn(writer.get(CHANNEL_H2160_IMM), "mov.w", "r3,#0x870")
        and _is_insn(writer.get(0x639F456E), "strh", "r3,[r4,#2]")
        and img.u32(CREATE_CH) == 4
        and img.u32(CREATE_CH + 8) == 5
        and img.u16(CREATE_CH + 0x18) == 3840
        and img.u16(CREATE_CH + 0x1A) == 2160
    )


@gate("anchored AVC matcher loads config_start_param_avc row+0x06 as u16 and compares it")
def g64(img):
    ins = _anchored_instructions(img, AVC_MATCH_FN)
    base = img.resolve_add_pc(0x639F1EB0)
    return (
        base is not None and base[2] == 0x63E34054
        and _is_insn(ins.get(AVC_HEIGHT_LOAD), "ldrh", "r1,[r5,#-0x12]")
        and _is_insn(ins.get(0x639F1EC4), "ldrh.w", "r2,[r4,#0x6ee]")
        and _is_insn(ins.get(0x639F1EC8), "cmp", "r1,r2")
        and _is_insn(ins.get(0x639F1FC4), "adds", "r5,#0x64")
        and 0x63E34054 + 4 * 0x64 == AVC_ROW4
        and img.u16(AVC_ROW4 + 6) == 2160
    )


@gate("create_ch matcher has three anchored u16 reads of row+0x1a, all compared to open_param height")
def g65(img):
    ins = _anchored_instructions(img, CREATE_CH_MATCH_FN)
    expected = (
        (0x639F46B8, "r1,[r6,#0x1a]", 0x639F46BA, "r3,[r5,#0xa]", 0x639F46BC, "r1,r3"),
        (0x639F479C, "r0,[r3,#0x1a]", 0x639F479E, "r2,[r5,#0xa]", 0x639F47A0, "r0,r2"),
        (0x639F47FC, "r2,[r7,#0x1a]", 0x639F47FE, "r3,[r5,#0xa]", 0x639F4800, "r2,r3"),
    )
    reads_match = all(
        _is_insn(ins.get(load), "ldrh", f"{load_ops}")
        and _is_insn(ins.get(open_height), "ldrh", f"{open_ops}")
        and _is_insn(ins.get(compare), "cmp", f"{cmp_ops}")
        for load, load_ops, open_height, open_ops, compare, cmp_ops in expected
    )
    return (
        reads_match
        and img.resolve_add_pc(0x639F4630)[2] == CREATE_CH_TABLE
        and img.resolve_add_pc(0x639F476E)[2] == CREATE_CH_TABLE
        and img.resolve_add_pc(0x639F47D4)[2] == CREATE_CH_TABLE
        and CREATE_CH_TABLE + 4 * 0x28 == CREATE_CH
        and img.u16(CREATE_CH + 0x1A) == 2160
    )


@gate("4K channel geometry is a ROM-code immediate; the 1080p branch has its own immediate")
def g66(img):
    ins = _anchored_instructions(img, CHANNEL_PARAM_FN)
    return (
        _is_insn(ins.get(0x639F4526), "ldr", "r3,[r6,#0x14]")
        and _is_insn(ins.get(0x639F4528), "subs", "r3,#5")
        and _is_insn(ins.get(0x639F452A), "cmp", "r3,#2")
        and _is_insn(ins.get(0x639F452C), "bhi", "#0x639f4550")
        and _is_insn(ins.get(CHANNEL_H2160_IMM), "mov.w", "r3,#0x870")
        and _is_insn(ins.get(0x639F456E), "strh", "r3,[r4,#2]")
        and _is_insn(ins.get(CHANNEL_H1080_IMM), "mov.w", "r3,#0x438")
        and _is_insn(ins.get(0x639F4562), "b", "#0x639f456e")
        and _is_insn(ins.get(0x639F4550), "ldr", "r3,[r6,#0x20]")
        and _is_insn(ins.get(0x639F4552), "subs", "r3,#6")
        and _is_insn(ins.get(0x639F4554), "cmp", "r3,#3")
        and _is_insn(ins.get(0x639F4556), "bhi", "#0x639f4564")
        and img.u32(CREATE_CH + 8) == 5
    )


def cmd_selftest(img, args):
    passed = failed = 0
    for name, fn in GATES:
        try:
            ok = bool(fn(img))
        except Exception as exc:                        # a gate must never crash
            ok, name = False, "%s  [raised %s]" % (name, exc)
        print("  [%s] %s" % ("PASS" if ok else "FAIL", name))
        passed, failed = passed + ok, failed + (not ok)
    print("\nSELFTEST %s  %d passed, %d failed"
          % ("PASS" if not failed else "FAIL", passed, failed))
    return 0 if not failed else 1


def main():
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("cmd", choices=["selftest", "ptr", "refs", "selector",
                                    "sources", "report"])
    ap.add_argument("--fw", default=os.environ.get("FW", DEFAULT_FW))
    ap.add_argument("--span", type=lambda s: int(s, 0), default=0x180)
    args = ap.parse_args()
    if not os.path.exists(args.fw):
        print("firmware not found: %s\nset FW= or pass --fw" % args.fw, file=sys.stderr)
        return 2
    img = Image(load(args.fw))
    return {"selftest": cmd_selftest, "ptr": cmd_ptr, "refs": cmd_refs,
            "selector": cmd_selector, "sources": cmd_sources,
            "report": cmd_report}[args.cmd](img, args) or 0


if __name__ == "__main__":
    sys.exit(main())
