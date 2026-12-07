#!/usr/bin/env python3
"""Wave 34 — the apply side of SET_MOVIE_FORMAT: the VD_Pre bridge, the state copy
graph, and a sixth addressing channel.

Wave 33 withdrew the `0x2044` notification route and left the live question: the AV
command module writes the movie format to `0x645ff774` and no other module reads those
fields, so how does the format reach the front end? This wave answers the structural
half of that and shows exactly why the field-liveness half cannot be answered with the
repo's current tools.

The bridge is `0x639526ac`, the SyncTask vertical-drive pre-handler (`SyncTask.cpp`,
log `VD_Pre S`). Once per vertical drive it snapshots the whole AV state record and
hands a pointer *descriptor* to a chain of subsystem appliers. Consumers therefore
reach the format fields as `desc[slot] + offset` -- a double indirection that none of
picmap / picxref / litmap / gotxref resolves. That is the sixth addressing channel in
this image, after Wave 23's GOT-indirect fifth.

Usage ($FW = verified av-cam.bin):
    python wave34.py selftest    # known-answer gates; run before trusting output
    python wave34.py copies      # the AV state record's copy graph
    python wave34.py vdpre       # the VD_Pre bridge, query record and applier chain
    python wave34.py liveness    # per-copy field liveness, and the bounded gap
"""
from __future__ import annotations

import json
import os
import struct
import sys
from pathlib import Path

BASE = 0x635C6000
R = Path(__file__).resolve().parents[1]

# --- the AV movie-format state record and its copies -------------------------------
AV_STATE      = 0x645ff774   # live record written by the AV command module (0x9dc bytes)
VD_SNAPSHOT   = 0x640e0998   # VD-synchronous snapshot (drainer memcpy, 0x9dc)
VD_COMMITTED  = 0x640e50b8   # previous/committed composite copy (copy_av_state)
CAPMGR_OBJ    = 0x6432f3cc   # CaptureManager object (GOT+0x3d84); its copy is at +0x40
CAPMGR_COPY   = 0x6432f40c
RECORD_LEN    = 0x9dc

# --- the plumbing -------------------------------------------------------------------
VD_PRE        = 0x639526ac   # SyncTask vertical-drive pre-handler ("VD_Pre S")
HS_MAI        = 0x63951780   # sibling high-speed sync handler ("HS0_Mai S" ...)
DRAINER       = 0x63be5770   # snapshot + completion-record transfer
POSTER        = 0x63be4c10   # deferred-completion poster (16 AV commands)
STAGING       = 0x645ff614   # {flag, u16, u32, fnptr} staging slot
INFLIGHT      = 0x64600154   # in-flight record the _COMP predicates poll
COMP_MOVFMT   = 0x63be40d8   # SET_MOVIE_FORMAT_COMP
COMP_SPOT     = 0x63be4074   # SET_SPOT_METER_FOCUS_COMP
COPY_AV_STATE = 0x63d43916   # composite copier (0x9dc + 0x50 + 0xce8 + blocks)
CAPMGR_COPIER = 0x638efdc0   # CaptureManager_FunctionIF.cpp copy site
DESC_BUILD    = 0x63d432a6   # descriptor builder (7 sub-builders)
DESC_SLOT0    = 0x63d43122   # the sub-builder that stores the state base at desc[0]
DESC_VD       = 0x64356310   # VD descriptor
DESC_HS       = 0x6435606c   # HS descriptor
MODE_PRED     = 0x6394cc48   # 9-entry tbb predicate over the query record
QUERY_PRED2   = 0x63d4300c   # the other query-record consumer
VD_OBJ        = 0x640e1a4c   # object whose byte0 high nibble selects the predicate row
DESC_CACHE    = 0x6420e0ec   # 0x637cabfc's 0xbc-byte descriptor cache
VTOTAL_GEN    = 0x63b74f28   # Path A VTOTAL generator (one caller: 0x63b652d0)

# VD_Pre's per-frame applier chain: each called as f(descriptor, stack_out, index)
APPLIERS = [0x63bd4b4c, 0x637cabfc, 0x63bd7da8, 0x63ae8c58,
            0x639ce21c, 0x63c02350, 0x6392f644, 0x63becef8]

# request-record layout, relative to the 0x5c stack record VD_Pre builds
QUERY_RECORD = {0x04: "fr (state +0x24)", 0x10: "size (state +0x20)",
                0x14: "sizeh (state +0x30)", 0x1c: "asp (state +0x2c)",
                0x44: "state +0x114", 0x48: "state +0x118"}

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

    def bytes_at(self, va: int, n: int) -> str:
        o = va - BASE
        return self.raw[o:o + n].hex()

    def cstr(self, va: int, limit: int = 120) -> str | None:
        o = va - BASE
        if not (0 <= o < len(self.raw)):
            return None
        e = self.raw.find(b"\0", o, o + limit)
        if e < 0:
            return None
        s = self.raw[o:e]
        try:
            t = s.decode("ascii")
        except UnicodeDecodeError:
            return None
        return t if t and all(32 <= c < 127 for c in s) else None

    def word_sites(self, val: int) -> list[int]:
        needle = struct.pack("<I", val)
        out, i = [], self.raw.find(needle)
        while i != -1:
            if i % 4 == 0:
                out.append(BASE + i)
            i = self.raw.find(needle, i + 1)
        return out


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


# ---------------------------------------------------------------- selftest

def selftest(img: Img) -> int:
    fails = 0

    def gate(name, got, want):
        nonlocal fails
        ok = got == want
        if not ok:
            fails += 1
        print(f"  [{'PASS' if ok else 'FAIL'}] {name}  got={got!r}" + ("" if ok else f" want={want!r}"))

    gate("image size", len(img.raw), 18449784)

    # The three 0x9dc copy lengths, pinned to bytes (movw rD,#0x9dc).
    for va in (0x63be5784, 0x63d4391a, 0x638efdf0):
        gate(f"movw r2,#0x9dc at {hx(va)}", img.bytes_at(va, 4), "40f6dc12")

    # VD_Pre's identity, from its own log strings.
    gate("VD_Pre log string", img.cstr(0x63f20428), "VD_Pre S")
    gate("SyncTask source name present", img.cstr(0x63f1f8f0) is not None, True)

    # The query record and descriptor-cache lengths.
    gate("movs r2,#0x5c (query record)", img.bytes_at(0x63952f2a, 2), "5c22")
    gate("movs r2,#0xbc (descriptor cache)", img.bytes_at(0x637cac10, 2), "bc22")

    # desc[0] = state base, the store that creates the double indirection.
    gate("str r0,[r1] at 0x63d43132 (desc[0] = state base)",
         img.bytes_at(0x63d43132, 2), "0860")

    # The mode predicate's jump table.
    gate("tbb [pc,r3] in the mode predicate", img.bytes_at(0x6394cc52, 4), "dfe803f0")
    gate("its 9-entry tbb table", img.bytes_at(0x6394cc56, 9), "585858050f5858582f")

    fn = funcs()
    gate("drainer has exactly one caller, VD_Pre",
         fn[DRAINER]["callers"], [hx(VD_PRE)])
    gate("copy_av_state callers are VD_Pre and HS_Mai",
         sorted(fn[COPY_AV_STATE]["callers"]), sorted([hx(HS_MAI), hx(VD_PRE)]))
    gate("VTOTAL generator still has exactly one caller",
         fn[VTOTAL_GEN]["callers"], ["0x63b652d0"])

    pm = picmap()
    gate("picmap resolves the VD snapshot base", hx(VD_SNAPSHOT) in pm, True)
    gate("the committed copy is formed at only two sites",
         pm.get(hx(VD_COMMITTED)), ["0x63954bc2", "0x6395544e"])
    gate("the VD descriptor is formed only inside VD_Pre (7 sites)",
         len(pm.get(hx(DESC_VD), [])), 7)

    # Negative control: the VD object and the CaptureManager copy are never stored words.
    gate("negative: VD object is never a stored word", len(img.word_sites(VD_OBJ)), 0)
    gate("positive control: CaptureManager object is a stored word once",
         len(img.word_sites(CAPMGR_OBJ)), 1)

    print("\nSELFTEST " + ("PASS" if not fails else f"FAIL ({fails})"))
    return fails


# ---------------------------------------------------------------- copies

def copies(img: Img) -> None:
    print(f"The AV movie-format state record is {RECORD_LEN:#x} bytes. It is copied, not shared.\n")
    print(f"  live        {hx(AV_STATE)}   written by the AV command module (Wave 33)")
    print(f"    |")
    print(f"    | memcpy {RECORD_LEN:#x}, in the drainer {hx(DRAINER)} (one caller: VD_Pre)")
    print(f"    v")
    print(f"  snapshot    {hx(VD_SNAPSHOT)}   taken once per vertical drive")
    print(f"    |")
    print(f"    | {hx(COPY_AV_STATE)}, a composite copier: {RECORD_LEN:#x} bytes, then +0x9c0 (0x50),")
    print(f"    |   +0x2700 (0xce8), and +0x3380 / +0x3400 blocks -- so the record is only the")
    print(f"    |   first region of a much larger composite state object")
    print(f"    v")
    print(f"  committed   {hx(VD_COMMITTED)}   previous-frame copy; also built by HS_Mai {hx(HS_MAI)}")
    print()
    print(f"  CaptureManager   {hx(CAPMGR_COPY)}  (= {hx(CAPMGR_OBJ)} + 0x40)")
    print(f"    written by {hx(CAPMGR_COPIER)} in CaptureManager_FunctionIF.cpp, memcpy {RECORD_LEN:#x}.")
    print(f"    The object is reached only through GOT+0x3d84 (channel 5): 15 loaders, all in its")
    print(f"    own accessor family {hx(0x638efc7c)}..{hx(0x638f0114)}. Those accessors read the")
    print(f"    copy at one offset only -- state +0xd0, as [obj+0x110] -- plus their own flag")
    print(f"    block at +0xa1c..+0xa26. {hx(CAPMGR_COPY)} is never a stored word.\n")
    print(f"  This is why Wave 33's picxref sweep found no cross-module reader of the format")
    print(f"  fields at {hx(AV_STATE)}: downstream code reads a copy at a different base.")


# ---------------------------------------------------------------- vdpre

def vdpre(img: Img) -> None:
    fn = funcs()
    print(f"The bridge: {hx(VD_PRE)}, the SyncTask vertical-drive pre-handler.\n")
    print(f"  Size {fn[VD_PRE]['size']:#x}, zero direct callers (a task entry), {len(fn[VD_PRE]['callees'])} callees.")
    print(f"  Its own strings: 'VD_Pre S', 'VD_Pre S_OF',")
    print(f"  'VD_Pre: start delayed %dV => %dV %dus', 'SyncTask.cpp'.\n")

    print(f"  1. Snapshot. At {hx(0x63952c42)} it calls the drainer with r0 = {hx(VD_SNAPSHOT)},")
    print(f"     which memcpys {RECORD_LEN:#x} bytes out of {hx(AV_STATE)} under lock 0x17 and, in the")
    print(f"     same critical section, moves any pending completion record from {hx(STAGING)}")
    print(f"     to {hx(INFLIGHT)}.\n")

    print(f"  2. Query record. At {hx(0x63952f26)} it zeroes a 0x5c-byte stack record and fills it")
    print(f"     from the snapshot:")
    for off in sorted(QUERY_RECORD):
        print(f"       record +{off:#04x}  <-  {QUERY_RECORD[off]}")
    print(f"     It is consumed by exactly two predicates and stored nowhere:")
    print(f"       {hx(QUERY_PRED2)}  reads +0x38, +0x10 (size), +0x04 (fr), +0x48")
    print(f"       {hx(MODE_PRED)}  reads +0x10 (size), +0x04 (fr), +0x44;")
    print(f"                   a 9-entry tbb on byte[{hx(VD_OBJ)}] >> 4 selects the row")
    print(f"     Neither reads +0x1c (asp).\n")

    print(f"  3. Descriptor. {hx(DESC_BUILD)} and its 7 sub-builders fill {hx(DESC_VD)} with")
    print(f"     pointers into the composite state's regions. {hx(DESC_SLOT0)} stores the state")
    print(f"     base itself at desc[0], so the format record is reached as desc[0] + offset.")
    print(f"     The HS path builds the same shape at {hx(DESC_HS)}.\n")

    print(f"  4. Applier chain. VD_Pre then calls, each as f(descriptor, stack_out, index):")
    for a in APPLIERS:
        f = fn.get(a, {})
        print(f"       {hx(a)}  size {f.get('size', 0):#x}  callers {len(f.get('callers', []))}")
    print(f"     Each is a thin wrapper that caches the descriptor and works through its slots;")
    print(f"     {hx(0x637cabfc)} memcpys 0xbc bytes of it to {hx(DESC_CACHE)} and then")
    print(f"     dereferences slots (e.g. [{hx(DESC_CACHE)}+0x24] is a pointer, not a value).\n")

    print(f"  Separation from the receiver-timing path: a forward call-graph walk from VD_Pre")
    print(f"  reaches 2,341 functions within depth 6 and does NOT reach the Path A VTOTAL")
    print(f"  generator {hx(VTOTAL_GEN)}, whose only caller remains {hx(0x63b652d0)} -- the")
    print(f"  function test18 patched. The AV format path and the receiver-timing path are")
    print(f"  distinct subsystems.")


# ---------------------------------------------------------------- liveness

def liveness(img: Img) -> None:
    print("Field liveness of the movie-format fields, per materialised copy.\n")
    print("  Measured with `picxref.py base <addr>` (its own SELFTEST PASS, 13 gates), which")
    print("  covers inline PIC, getter thunks and argument thunks.\n")
    rows = [
        (hx(AV_STATE),     "674 instances / 2032 accesses / 739 offsets",
         "asp read 3x: 0x63be4b3e, 0x63be4ca6, 0x63be615e -- all inside the AV command module"),
        (hx(VD_SNAPSHOT),  "254 instances / 756 accesses / 234 offsets",
         "asp read 1x: 0x63952f50, the marshalling read into the 0x5c query record"),
        (hx(VD_COMMITTED), "2 instances / 0 field accesses",
         "never field-accessed; only a wholesale copy source/dest and the descriptor base"),
        (hx(CAPMGR_COPY),  "GOT-only; invisible to picxref",
         "its accessor family reads the copy at state +0xd0 only"),
    ]
    for base, cover, verdict in rows:
        print(f"  {base}")
        print(f"      coverage: {cover}")
        print(f"      asp:      {verdict}")
    print()
    print("  So no copy of the record has a field consumer for asp outside the command module's")
    print("  own change-compare and checker, plus the one marshalling read. The same is true of")
    print("  size and sizeh downstream.\n")
    print("  THE GAP, stated plainly. This is NOT a finding that asp is dead. The two")
    print("  well-covered bases are the live record and the snapshot, both read by the AV/sync")
    print("  modules. Every subsystem downstream of VD_Pre receives a *descriptor* and reads")
    print("  desc[slot] + offset, a double indirection that none of picmap, picxref, litmap,")
    print("  gotxref or recscan resolves. That is a sixth addressing channel in this image,")
    print("  after Wave 23's GOT-indirect fifth, and it hides every downstream field consumer")
    print("  equally -- size, fr, asp and sizeh alike. A zero result for asp through these")
    print("  tools therefore carries the same weight as a zero result for fr, which certainly")
    print("  does have consumers.\n")
    print("  The question is now crisp and bounded: does any consumer of the descriptors")
    print(f"  {hx(DESC_VD)} (VD) or {hx(DESC_HS)} (HS) load slot 0 and then read +0x2c?")
    print("  Answering it needs a forward interprocedural tracker for descriptor slots.")
    print("  ptrslice.py does the backward direction only.")


def main() -> int:
    cmd = sys.argv[1] if len(sys.argv) > 1 else "selftest"
    img = Img(load_image())
    if cmd == "selftest":
        return 1 if selftest(img) else 0
    if cmd == "copies":
        copies(img)
    elif cmd == "vdpre":
        vdpre(img)
    elif cmd == "liveness":
        liveness(img)
    else:
        sys.exit(__doc__)
    return 0


if __name__ == "__main__":
    sys.exit(main())
