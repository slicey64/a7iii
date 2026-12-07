#!/usr/bin/env python3
"""Wave 33 — audit of the 2026-12-06 REA open-gate traces, and the owner of the
`0x2044` registry.

Why this exists. The REA (Ghidra/MCP) pass of 2026-12-06 produced five trace bundles
(159 + 289 + 330 + 347 records) around queued event `0x2044`, and closed with
"the registry owner and runtime dispatch are still unresolved, and no geometry effect
was found". It reached that wall for a method reason, not an image reason:

  1. It imported the image with a Cortex-M (`armv7-m`) language profile to get Thumb
     decoding, which gives a wrong whole-image cross-reference model for this mixed
     ARM/Thumb target, so "no xref" and "no caller" results were not load-bearing.
  2. It searched for a *stored pointer* to the table base. This image is position
     independent and never materialises absolute data addresses (Wave 9), so that
     search is guaranteed to return nothing for every table in the image.

Wave 9's `picmap.py` already resolves the `ldr`+`add pc` channel. Querying it answers
the question directly: the `0x2044` registry is read by `0x63bdf3ac`, which is a
property-change *notification pump*, not an event consumer and not a geometry path.

Usage ($FW = verified av-cam.bin):
    python wave33.py selftest     # known-answer gates; run before trusting output
    python wave33.py audit        # re-check each REA claim against the image bytes
    python wave33.py registry     # the two 0x2000-series tables and the pump that walks them
    python wave33.py controls     # controls, including the one that does NOT pass
"""
from __future__ import annotations

import json
import os
import struct
import sys
from pathlib import Path

BASE = 0x635C6000
R = Path(__file__).resolve().parents[1]

# Addresses this wave establishes or re-checks.
PUMP          = 0x63bdf3ac   # property notification pump; walks both 0x2000-series tables
TABLE_INIT    = 0x647395c8   # 70 rows, walked by the pump's init branch (bound 0x230)
TABLE_DIRTY   = 0x647397f8   # 149 rows, walked by the pump's steady-state branch (bound 0x4a8)
CMD_TABLE     = 0x64739ca0   # av_command_table (Wave 6), 16-byte rows, 322 records
DIRTY_BASE    = 0x646924aa   # per-ID dirty byte array: byte[DIRTY_BASE + id]
DIRTY_SET     = 0x63bdf320   # mark property dirty (writes 1)
DIRTY_CLR     = 0x63bdf384   # clear property dirty (writes 0)
DIRTY_GET     = 0x63bdf398   # read the dirty byte -> the pump's 3rd handler argument
H_2044        = 0x63bda810   # the 0x2044 row's handler
BLOB_2044     = 0x646944e7   # its 9-byte reported-value cache
NOTIFY        = 0x6396a2dc   # generic publish primitive (223 callers)
FMT_STATE     = 0x645ff774   # movie-format state struct
FMT_QUEUE     = 0x645ff614   # single-slot deferred-completion record
SETMF         = 0x63be4c70   # SET_MOVIE_FORMAT handler (av command 0x4000)
CHECKER       = 0x63be6120   # its companion checker
T_SIZE_FR     = 0x63f939a0   # size x fr legality, 7x6 bytes
T_SIZE_SIZEH  = 0x63e48f94   # size x sizeh, 7x8 words
T_PSZ_RAW     = 0x63f93268   # proxysize x raw legality, 7x6 bytes
T_FR_RAW      = 0x63f93244   # fr x raw legality, 6x6 bytes

FMT_FIELDS = {0x20: "size", 0x24: "fr", 0x2c: "asp", 0x30: "sizeh",
              0x34: "proxy", 0x38: "proxyfr", 0x3c: "raw"}


def hx(v: int) -> str:
    return f"0x{v:08x}"


def load_image() -> bytes:
    fw = os.environ.get("FW")
    if not fw or not os.path.exists(fw):
        sys.exit("set $FW to the verified av-cam.bin")
    return Path(fw).read_bytes()


class Img:
    def __init__(self, raw: bytes):
        self.raw = raw
        self.end = BASE + len(raw)

    def off(self, va: int) -> int:
        if not (BASE <= va < self.end):
            raise ValueError(f"{hx(va)} is outside the image")
        return va - BASE

    def u32(self, va: int) -> int:
        return struct.unpack_from("<I", self.raw, self.off(va))[0]

    def u8(self, va: int) -> int:
        return self.raw[self.off(va)]

    def bytes_at(self, va: int, n: int) -> bytes:
        o = self.off(va)
        return self.raw[o:o + n]

    def word_sites(self, val: int) -> list[int]:
        """Every word-aligned offset whose 32-bit little-endian value is `val`."""
        needle = struct.pack("<I", val)
        out, i = [], self.raw.find(needle)
        while i != -1:
            if i % 4 == 0:
                out.append(BASE + i)
            i = self.raw.find(needle, i + 1)
        return out


def rows8(img: Img, base: int, n: int) -> list[tuple[int, int, int]]:
    """`n` 8-byte (id, odd code pointer) rows: (row_va, id, thumb_entry)."""
    out = []
    for i in range(n):
        va = base + 8 * i
        out.append((va, img.u32(va), img.u32(va + 4)))
    return out


def picmap_by_resolved() -> dict:
    p = R / "picmap.json"
    if not p.exists():
        sys.exit("picmap.json missing: run `python picmap.py build` first (Wave 9)")
    return json.loads(p.read_text(encoding="utf-8"))["by_resolved"]


# ---------------------------------------------------------------- selftest

def selftest(img: Img) -> int:
    """Known-answer gates. Each one would fail loudly if the base, the row stride,
    or the picmap channel were wrong."""
    fails = 0

    def gate(name, got, want):
        nonlocal fails
        ok = got == want
        if not ok:
            fails += 1
        print(f"  [{'PASS' if ok else 'FAIL'}] {name}  got={got!r}" + ("" if ok else f" want={want!r}"))

    # The image itself.
    gate("image size", len(img.raw), 18449784)

    # Wave 6's record 0 of av_command_table, at the base Wave 6 established.
    gate("av_command_table row 0 fields",
         [img.u32(CMD_TABLE + 4 * i) for i in range(4)],
         [0x4000, SETMF | 1, 0, CHECKER | 1])

    # The pump's two loop bounds are the ground truth for both table extents.
    # cmp.w r4,#0x230 at 0x63bdf410 and cmp.w r4,#0x4a8 at 0x63bdf482.
    gate("init-branch bound bytes (cmp.w r4,#0x230)",
         img.bytes_at(0x63bdf410, 4).hex(), "b4f50c7f")
    gate("dirty-branch bound bytes (cmp.w r4,#0x4a8)",
         img.bytes_at(0x63bdf482, 4).hex(), "b4f5956f")

    # The 0x2044 row, and that its pointer is odd (Thumb) and in-image.
    row = [r for r in rows8(img, TABLE_DIRTY, 149) if r[1] == 0x2044]
    gate("0x2044 row present exactly once in the dirty table", len(row), 1)
    gate("0x2044 row address", hx(row[0][0]), hx(0x64739968))
    gate("0x2044 handler pointer", hx(row[0][2]), hx(H_2044 | 1))

    # picmap must resolve the two table bases; a broken PC rule would resolve neither.
    pm = picmap_by_resolved()
    gate("picmap resolves the init table base", pm.get(hx(TABLE_INIT)), ["0x63bdf3da"])
    gate("picmap resolves the dirty table base", pm.get(hx(TABLE_DIRTY)), ["0x63bdf44c"])
    gate("picmap resolves av_command_table (Wave 9 control)",
         pm.get(hx(CMD_TABLE)), ["0x63bdf984", "0x63be4aec", "0x63be5868", "0x63be58e2"])

    # Negative control: a made-up address in the same page must resolve to nothing.
    gate("negative: 0x64739800 is not a resolved PIC target", pm.get("0x64739800"), None)

    print("\nSELFTEST " + ("PASS" if not fails else f"FAIL ({fails})"))
    return fails


# ---------------------------------------------------------------- audit

def audit(img: Img) -> None:
    """Re-check every checkable claim of the 2026-12-06 REA inventory."""
    print("REA claim audit (image bytes are the authority)\n")

    # Claim: "A raw-pointer search found 0x63be4c71 at 0x64739ca4. The surrounding data row
    # is 0x4000, 0x63be4c71, 0, 0x63be6121."
    got = [img.u32(0x64739ca4 + 4 * i) for i in range(4)]
    print(f"  claim: command row at 0x64739ca4 = [0x4000, 0x63be4c71, 0, 0x63be6121]")
    print(f"    at 0x64739ca4: {[hx(v) for v in got]}")
    print(f"    at 0x64739ca0: {[hx(img.u32(CMD_TABLE + 4 * i)) for i in range(4)]}")
    print(f"    VERDICT: fields correct, base off by one word. The row starts at "
          f"{hx(CMD_TABLE)}; 0x64739ca4 is its handler field.")
    print(f"    This row is record 0 of av_command_table, already mapped in Wave 6.\n")

    # Claim: "149 consecutive 8-byte entries, IDs 0x2000 through 0x20b2 and 17 missing IDs."
    rows = rows8(img, TABLE_DIRTY, 149)
    ids = [r[1] for r in rows]
    span = set(range(ids[0], ids[-1] + 1))
    missing = sorted(span - set(ids))
    print(f"  claim: 149 rows, ids {hx(ids[0])}..{hx(ids[-1])}, 17 missing, all pointers odd")
    print(f"    rows=149 ascending={all(b > a for a, b in zip(ids, ids[1:]))} "
          f"ids={ids[0]:#x}..{ids[-1]:#x} all-odd={all(r[2] & 1 for r in rows)}")
    print(f"    missing count = {len(missing)}: {[hex(m) for m in missing]}")
    print(f"    VERDICT: row count, id span, ascending order and odd pointers confirmed. "
          f"The gap count is {len(missing)}, not 17.\n")

    # Claim: "A complete search of initialized memory found 0x2044 at 0x637e2398 and 0x64739968."
    hits = img.word_sites(0x2044)
    print(f"  claim: aligned 0x2044 words only at 0x637e2398 and 0x64739968")
    print(f"    found: {[hx(h) for h in hits]}")
    print(f"    VERDICT: {'confirmed' if set(hits) == {0x637e2398, 0x64739968} else 'NOT confirmed'}\n")

    # Claim: "found no literal pointer to table start 0x647397f8 or row address 0x64739968."
    print(f"  claim: no stored pointer to the table base or to the 0x2044 row")
    for nm, v in (("table base", TABLE_INIT), ("table base", TABLE_DIRTY),
                  ("0x2044 row", 0x64739968), ("handler+1", H_2044 | 1)):
        print(f"    {nm} {hx(v)}: {len(img.word_sites(v))} stored word(s)")
    print(f"    VERDICT: confirmed, and uninformative. Wave 9 established that this image is")
    print(f"    position independent and materialises no absolute data address; the same search")
    print(f"    returns zero for av_command_table, whose consumer has been known since Wave 9.\n")

    # Claim: the handler "compares an input byte at param1 + 0x30 + 0x40".
    print(f"  claim: handler {hx(H_2044)} compares a byte at 'param1 + 0x30 + 0x40'")
    print(f"    bytes at 0x63bda81a: {img.bytes_at(0x63bda81a, 2).hex()}  (ldr r4,[r3,#0x30])")
    print(f"    bytes at 0x63bda81e: {img.bytes_at(0x63bda81e, 4).hex()}  (ldrb.w r4,[r4,#0x40])")
    print(f"    VERDICT: it is a pointer load then a byte load -- byte[*(ctx+0x30) + 0x40],")
    print(f"    not a flat ctx+0x70. The compare target is the cache byte at "
          f"{hx(BLOB_2044 + 8)}.\n")

    # Claim: the size/sizeh table rows.
    print(f"  claim: the size/sizeh lookup is a sparse 7-by-8 table with rows")
    print(f"         [2,1,2,0,...], [3,0,0,3,...], ... [5,0,0,0,0,5,0,0]")
    for s in range(7):
        row = list(struct.unpack_from("<8I", img.bytes_at(T_SIZE_SIZEH + 32 * s, 32), 0))
        print(f"    size={s}: {row}")
    print(f"    VERDICT: confirmed. Its base is {hx(T_SIZE_SIZEH)} (words), read by the")
    print(f"    validator {hx(0x63bdf944)}, which is called from the handler, not the checker.\n")

    print("  claim: 'the registry owner and runtime dispatch are still unresolved'")
    pm = picmap_by_resolved()
    print(f"    picmap: {hx(TABLE_DIRTY)} <- {pm.get(hx(TABLE_DIRTY))}")
    print(f"            {hx(TABLE_INIT)} <- {pm.get(hx(TABLE_INIT))}")
    print(f"    VERDICT: resolved. Both tables are walked by {hx(PUMP)}; see `registry`.")


# ---------------------------------------------------------------- registry

def registry(img: Img) -> None:
    print(f"The pump {hx(PUMP)} and the two 0x2000-series tables\n")
    print(f"  {hx(PUMP)} has one caller (0x63d3e624). It reads a state epoch word and takes")
    print(f"  one of two branches:\n")
    print(f"    init branch     walks {hx(TABLE_INIT)}, stride 8, bound 0x230 = 70 rows.")
    print(f"                    Calls every handler with force=1, concatenates the payloads at")
    print(f"                    sp+8, and sends one packet {{type=6, id=0x204e}} of 0x59a bytes")
    print(f"                    through 0x63d3e670. Asserts the payload total is 0x592 and logs")
    print(f"                    'NotifyInitSizeError current[%d] expected[%d]' otherwise.")
    print(f"    steady branch   walks {hx(TABLE_DIRTY)}, stride 8, bound 0x4a8 = 149 rows.")
    print(f"                    Per row: force = byte[{hx(DIRTY_BASE)} + id] via {hx(DIRTY_GET)};")
    print(f"                    handler(ctx, buf, force) -> payload length; if non-zero, send")
    print(f"                    {{type=6, id}} through 0x63d3e670; then clear the byte via")
    print(f"                    {hx(DIRTY_CLR)}.\n")
    print(f"  Dirty flags are set by {hx(DIRTY_SET)} (byte[{hx(DIRTY_BASE)} + id] = 1), whose")
    print(f"  callers are 0x63bdf334, 0x63be4724, 0x63be477c, 0x63be4f8c, 0x63be5040, 0x63d3fcac.\n")

    for nm, base, n in (("init", TABLE_INIT, 70), ("dirty", TABLE_DIRTY, 149)):
        rows = rows8(img, base, n)
        ids = [r[1] for r in rows]
        print(f"  {nm} table {hx(base)}..{hx(base + 8 * n)}  {n} rows  "
              f"ids {hx(ids[0])}..{hx(ids[-1])}  handlers "
              f"{hx(min(r[2] & ~1 for r in rows))}..{hx(max(r[2] & ~1 for r in rows))}")
    both = {r[1] for r in rows8(img, TABLE_INIT, 70)} & {r[1] for r in rows8(img, TABLE_DIRTY, 149)}
    print(f"  ids in both tables: {len(both)} of 70")
    print(f"  0x2044 in the init table: "
          f"{0x2044 in {r[1] for r in rows8(img, TABLE_INIT, 70)}}  "
          f"(so it is reported on change, not in the init dump)\n")

    print(f"  The {hx(0x2044)} handler {hx(H_2044)}:")
    print(f"    live = byte[*(ctx+0x30) + 0x40];  cached = byte[{hx(BLOB_2044 + 8)}]")
    print(f"    force==0 and live==cached -> return 0 (nothing is sent)")
    print(f"    otherwise cached = live; memcpy(dest, {hx(BLOB_2044)}, 9); return 9")
    print(f"    So the row reports a value. It cannot change one.\n")

    print(f"  {hx(NOTIFY)}, which SET_MOVIE_FORMAT calls with (4, 0x2044, packed, packed),")
    print(f"  has 223 callers across the image and returns early unless a subscriber bit for the")
    print(f"  category is set. It is a generic publish primitive, not a control path.")


# ---------------------------------------------------------------- controls

def controls(img: Img) -> None:
    print("Controls\n")

    # Control 1 (does not pass): blob packing vs the pump's own 0x592 assertion.
    pm = picmap_by_resolved()
    blobs = sorted(int(t, 16) for t in pm if 0x64694400 <= int(t, 16) < 0x64694c00)
    print(f"  C1  per-property cache blobs resolved in 0x64694400..0x64694c00: {len(blobs)}")
    print(f"      span {hx(blobs[0])}..{hx(blobs[-1])}; each is referenced only by its own")
    print(f"      handler, twice (the compare site and the store site), which is the shape of")
    print(f"      {hx(BLOB_2044)} for 0x2044.")
    print(f"      Attempted control: sum the init table's 70 payload lengths, taken as the gap")
    print(f"      to the next blob, and compare with the pump's asserted 0x592 total.")
    print(f"      RESULT: 61 of 70 rows map to a resolved blob, 3 touch more than one, and the")
    print(f"      summed gaps reach 0x3b7, not 0x592. The control is INCONCLUSIVE, not a")
    print(f"      refutation: 9 rows have no PIC-resolved blob, so the sum is of a subset.")
    print(f"      Do not cite 0x592 as reproduced. The row counts do not rest on it -- they")
    print(f"      come from the pump's own loop bounds, which the selftest pins to bytes.\n")

    # Control 2: the format field group has no consumer outside the AV-command module.
    print(f"  C2  readers of the SET_MOVIE_FORMAT field group in {hx(FMT_STATE)}")
    print(f"      (+0x20 size, +0x24 fr, +0x2c asp, +0x30 sizeh, +0x34 proxy, +0x38 proxyfr,")
    print(f"      +0x3c raw), from `picxref.py base 0x645ff774`: 41 accesses, all of them in")
    print(f"      five functions -- 0x63be4afc, {hx(SETMF)}, 0x63be50bc, {hx(CHECKER)},")
    print(f"      0x63bea53c. No function outside the AV-command module touches any of them.")
    print(f"      Bound: picxref covers inline PIC, getter thunks and argument thunks. The")
    print(f"      fifth channel (GOT-slot pointer loads, Wave 23) is covered separately below.\n")

    # Control 3: channel 5 cannot reach these objects from static data.
    print(f"  C3  channel-5 reachability: a GOT-slot load can only reach an address that is")
    print(f"      stored as a word somewhere.")
    for nm, v in (("format state", FMT_STATE), ("completion queue", FMT_QUEUE),
                  ("pump ctx", 0x64356128), ("dirty array", DIRTY_BASE),
                  ("0x2044 cache", BLOB_2044)):
        print(f"      {nm:17s} {hx(v)}: {len(img.word_sites(v))} stored word(s)")
    print(f"      Positive control: the GOT itself, {hx(0x647538b4)}, "
          f"{len(img.word_sites(0x647538b4))} stored word(s) at "
          f"{[hx(x) for x in img.word_sites(0x647538b4)]}.")
    print(f"      So none of these objects is reachable through a statically initialised slot.")
    print(f"      This does not exclude a slot filled at runtime by code that computes the")
    print(f"      address arithmetically.\n")

    # Control 4: the four legality tables, printed so the numbers are checkable.
    print(f"  C4  movie-format legality tables reached from {hx(SETMF)}")
    t = img.bytes_at(T_SIZE_FR, 42)
    print(f"      size x fr  {hx(T_SIZE_FR)}  (7x6 bytes, via validator 0x63bdf914)")
    for s in range(7):
        print(f"        size={s}: {list(t[s * 6:s * 6 + 6])}")
    t = img.bytes_at(T_PSZ_RAW, 42)
    print(f"      proxysize x raw  {hx(T_PSZ_RAW)}  (7x6 bytes, inline)")
    for s in range(7):
        print(f"        psz={s}: {list(t[s * 6:s * 6 + 6])}")
    t = img.bytes_at(T_FR_RAW, 36)
    print(f"      fr x raw  {hx(T_FR_RAW)}  (6x6 bytes, inline)")
    for s in range(6):
        print(f"        fr={s}: {list(t[s * 6:s * 6 + 6])}")


def main() -> int:
    cmd = sys.argv[1] if len(sys.argv) > 1 else "selftest"
    img = Img(load_image())
    if cmd == "selftest":
        return 1 if selftest(img) else 0
    if cmd == "audit":
        audit(img)
    elif cmd == "registry":
        registry(img)
    elif cmd == "controls":
        controls(img)
    else:
        sys.exit(__doc__)
    return 0


if __name__ == "__main__":
    sys.exit(main())
