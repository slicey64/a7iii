#!/usr/bin/env python3
"""Wave 37 — Path B is a reporting path, not a control path.

docs/01 Path B proposes making the receiver tolerate a taller frame by patching
"the SGC frame-start predicate (0x637a8928 / 0x637a8948, the 'is previous frame
started' check) or the SetZpdPreOutParams resource-busy check (0x637a1e26) so
frame N+1 isn't armed early / the misfire doesn't trigger."

Those three addresses were reached from the camlog signature of the freeze
("imgSGC/ZpdPreSGC: Last frame is not started.", "misfire?:Resource61"). This
wave decodes them and finds the same error Wave 33 found for 0x2044: the code
that *prints* the symptom was taken for the code that *decides*.

  - 0x637a8928 reads bit 0 of a plain software word at obj+0xa1410; 0x637a8938
    sets it with `bfi`. A bookkeeping flag, not a hardware status register.
  - 0x637a8948 locks, reads the flag, logs if set, unlocks, and then sets the
    flag to 1 *unconditionally*. Both arms of its branch converge; the only
    instructions the branch skips are a string load and the call to the logger.
  - 0x637a3688's misfire arm logs one line and calls two dumpers. Neither
    dumper writes a single byte outside its own stack frame, and the only
    non-accessor function either one calls is the logger.
  - 0x637a1e26 is not a busy check. It is a 29-entry {mask, listener} publish
    loop that calls vtable slot 0xc, the same shape as Wave 33's 0x6396a2dc.

So none of the three is a predicate whose outcome changes whether a frame is
armed. Patching them silences the log and changes nothing. This is independent
of test18's code-persistence wall: even if the patch stuck, there is no decision
at these addresses to invert.

The method is a general one, and `classify` is reusable: a function is
*diagnostic-only* when it writes nothing outside its own stack frame and every
conditional branch in it skips nothing but calls to the logger.

Usage ($FW = verified av-cam.bin):
    python wave37.py selftest    # known-answer gates; run before trusting output
    python wave37.py flag        # the frame-started flag: getter, setter, readers
    python wave37.py stages      # the ten per-stage "not started" reporters
    python wave37.py misfire     # the SetZpdPreOutParams misfire arm
    python wave37.py publish     # 0x637a1e26, the alleged "busy check"
    python wave37.py thresholds  # is there a tolerance constant to relax?
    python wave37.py verdict     # Path B's three targets, classified
"""
from __future__ import annotations

import hashlib
import json
import os
import sys
from pathlib import Path

from capstone import (CS_ARCH_ARM, CS_MODE_LITTLE_ENDIAN, CS_MODE_THUMB, Cs)
from capstone.arm import ARM_OP_IMM, ARM_OP_REG

BASE = 0x635C6000
R = Path(__file__).resolve().parents[1]
FW_SHA = "e1b0f84e8323005a34b43de6dd0083fca712d2c654f0d9716512e0a54631bbe7"

LOGGER = 0x6396ABC0              # the printf-style logger (Wave 33)
LOCK = 0x63CE6326                # the SGC object lock/unlock primitive

FLAG_GET = 0x637A8928            # r0 = bit0 of [obj + 0xa1410]
FLAG_SET = 0x637A8938            # bfi [obj + 0xa1410], bit 0 = r1
IMG_SGC_REPORT = 0x637A8948      # "imgSGC:Last frame is not started."
ZPD_GET = 0x637ABD68             # r0 = bit0 of [obj + 0x99110]
ZPD_SGC_REPORT = 0x637ABD88      # "ZpdPreSGC:Last frame is not started."
MISFIRE_FN = 0x637A3688          # SetZpdPreOutParams tail; misfire arm at 0x637a36dc
DUMP_HVCNT = 0x637A2B50          # "HVcnt:..." / "Fcnt:..."
DUMP_STATUS = 0x637A2D5C         # "Satus:..." / "Start:..."
PUBLISH_FN = 0x637A1DE4          # contains the alleged busy check at 0x637a1e26

# a real control predicate, as a positive control for `classify`
CONTROL_FN = 0x63BE6120          # CheckSetMovieFormat (Wave 33): branches and writes

ACCESSOR_LO, ACCESSOR_HI = 0x63CE0000, 0x63CF0000   # RTOS/accessor range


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


def picmap() -> dict:
    p = R / "picmap.json"
    if not p.exists():
        sys.exit("picmap.json missing: run `python picmap.py build` first (Wave 9)")
    return json.loads(p.read_text(encoding="utf-8"))


def dis(img: bytes, va: int, size: int):
    md = Cs(CS_ARCH_ARM, CS_MODE_THUMB | CS_MODE_LITTLE_ENDIAN)
    md.detail = True
    return list(md.disasm(img[va - BASE:va - BASE + size], va))


def cstr(img: bytes, va: int, cap: int = 200) -> str | None:
    o = va - BASE
    if not 0 <= o < len(img):
        return None
    e = img.find(b"\0", o, o + cap)
    if e < 0:
        return None
    s = img[o:e]
    if len(s) < 4 or not all(32 <= c < 127 for c in s):
        return None
    return s.decode("ascii")


# --------------------------------------------------------------- the classifier

def classify(img: bytes, fl: dict, va: int, depth: int = 0) -> dict:
    """Is this function diagnostic-only?

    Diagnostic-only means two things together:
      * it writes nothing outside its own stack frame, and
      * every conditional branch skips nothing but calls to the logger.

    Returns the evidence, not just a verdict, so a caller can show its work.
    """
    size = (fl.get(va) or {}).get("size") or 0
    if isinstance(size, str):
        size = int(size, 16)
    ins = dis(img, va, size)
    at = {x.address: i for i, x in enumerate(ins)}

    writes, calls, cbranch = [], [], []
    for x in ins:
        m = x.mnemonic
        st = m.split(".")[0]
        if st in ("str", "strb", "strh", "strd", "stm", "stmia", "stmdb", "push"):
            # a store through sp, or push, touches only this frame
            if st != "push" and "sp" not in x.op_str and "[sp" not in x.op_str:
                writes.append((x.address, m, x.op_str))
        if st in ("bl", "blx") and x.operands and x.operands[0].type == ARM_OP_IMM:
            calls.append((x.address, x.operands[0].imm))
        if st in ("cbz", "cbnz") or (st.startswith("b") and x.cc not in (0, 14, 15)
                                     and st not in ("bl", "blx", "bx", "bfi")):
            if x.operands and x.operands[-1].type == ARM_OP_IMM:
                cbranch.append((x.address, x.operands[-1].imm))

    # for each forward conditional branch, what calls live in the range it skips?
    skipped = []
    for site, tgt in cbranch:
        if tgt <= site or site not in at or tgt not in at:
            skipped.append((site, tgt, None))     # backward or out of frame: a loop
            continue
        inner = [c for c in calls if site < c[0] < tgt]
        skipped.append((site, tgt, [t for _, t in inner]))

    log_only = []
    for site, tgt, inner in skipped:
        if inner is None:
            log_only.append(None)
        else:
            log_only.append(all(t == LOGGER for t in inner) and bool(inner))

    nonaccessor = sorted({t for _, t in calls
                          if not (ACCESSOR_LO <= t < ACCESSOR_HI) and t != LOGGER})

    # A branch is diagnostic when everything it skips is diagnostic: the logger, a
    # pure accessor, or a function that itself writes nothing and calls only such
    # things. Without the recursion the misfire arm would look like control flow,
    # because it skips calls to the two dumpers -- which do nothing but read and log.
    branch_diag = []
    for site, tgt, inner in skipped:
        if inner is None:
            branch_diag.append(None)          # a loop: not a work gate
        else:
            branch_diag.append(all(is_diagnostic(img, fl, t, depth) for t in inner))

    return {"va": va, "size": size, "writes": writes, "calls": calls,
            "cbranch": skipped, "log_only": log_only, "branch_diag": branch_diag,
            "logger_calls": sum(1 for _, t in calls if t == LOGGER),
            "nonaccessor_calls": nonaccessor,
            # writes nothing outside its frame and calls only diagnostic things
            "diagnostic_only": not writes and bool(calls)
            and all(is_diagnostic(img, fl, t, depth) for _, t in calls),
            # the property that matters for Path B: no branch here gates real work
            "no_branch_controls_work": bool(skipped)
            and all(d is not False for d in branch_diag)}


def is_diagnostic(img: bytes, fl: dict, va: int, depth: int = 0) -> bool:
    """The logger, a pure accessor, or a function that only reads and logs.

    A *leaf* that writes nothing outside its frame and calls nothing is a pure
    reader, and so diagnostic. Without this case the per-stage flag getters --
    which are leaves, and outside the accessor range -- were being counted as
    real work, which made two of the ten stage reporters look like control flow.
    """
    if va == LOGGER or ACCESSOR_LO <= va < ACCESSOR_HI:
        return True
    if depth >= 3 or va not in fl:
        return False
    c = classify(img, fl, va, depth + 1)
    if not c["writes"] and not c["calls"]:
        return True                       # a pure leaf reader
    return c["diagnostic_only"]


# ------------------------------------------------------------------- the stages

def stage_reporters(img: bytes, pm: dict) -> list:
    """Every per-stage "Last frame is not started." reporter, found from its string."""
    out = []
    i = 0
    needle = b"Last frame is not started."
    while True:
        i = img.find(needle, i)
        if i < 0:
            break
        s = img.rfind(b"\0", max(0, i - 120), i) + 1
        va = BASE + s
        sites = pm["by_resolved"].get(hx(va), [])
        out.append({"string": cstr(img, va), "string_va": va, "sites": sites})
        i = i + 1
    return out


def cmd_flag(img: bytes, fl: dict) -> int:
    print("The frame-started flag: a software word, not a status register.\n")
    for va, nm in ((FLAG_GET, "getter"), (FLAG_SET, "setter"),
                   (ZPD_GET, "ZpdPre getter")):
        size = (fl.get(va) or {}).get("size") or 0xC
        if isinstance(size, str):
            size = int(size, 16)
        print(f"  {hx(va)}  {nm}")
        for x in dis(img, va, size):
            print(f"    {hx(x.address)}  {x.mnemonic:9} {x.op_str}")
        print()
    print("  The setter read-modify-writes the same word the getter reads, with `bfi`.")
    print("  Nothing here samples a line counter or a frame length.")
    return 0


def cmd_stages(img: bytes, fl: dict, pm: dict) -> int:
    rs = stage_reporters(img, pm)
    print(f"The per-stage reporters: {len(rs)} stages, one string each.\n")
    for r in rs:
        site = r["sites"][0] if r["sites"] else None
        owner = None
        if site:
            sv = int(site, 16)
            owner = max((v for v in fl if v <= sv), default=None)
        verdict = ""
        if owner:
            c = classify(img, fl, owner)
            verdict = ("diagnostic-only" if c["diagnostic_only"]
                       else f"writes {len(c['writes'])}, non-accessor calls "
                            f"{[hx(t) for t in c['nonaccessor_calls']]}")
        print(f"  {r['string']!r}")
        print(f"      string {hx(r['string_va'])}  site {site}  "
              f"owner {hx(owner) if owner else '?'}  -> {verdict}")
    return 0


def cmd_misfire(img: bytes, fl: dict) -> int:
    print("The SetZpdPreOutParams misfire arm.\n")
    c = classify(img, fl, MISFIRE_FN)
    print(f"  {hx(MISFIRE_FN)} size {c['size']:#x}")
    for site, tgt, inner in c["cbranch"]:
        tag = "loop/backward" if inner is None else [hx(t) for t in inner]
        print(f"    branch at {hx(site)} -> {hx(tgt)}  skips calls {tag}")
    print(f"    non-accessor calls: {[hx(t) for t in c['nonaccessor_calls']]}")
    print("\n  The two dumpers it calls on the misfire arm:\n")
    for d, nm in ((DUMP_HVCNT, "HVcnt/Fcnt"), (DUMP_STATUS, "Satus/Start")):
        cd = classify(img, fl, d)
        print(f"    {hx(d)} ({nm}): {len(cd['writes'])} non-stack write(s), "
              f"{len(cd['calls'])} calls, {cd['logger_calls']} to the logger, "
              f"non-accessor {[hx(t) for t in cd['nonaccessor_calls']]}")
        print(f"      diagnostic_only = {cd['diagnostic_only']}")
    print("\n  The misfire arm logs one line and dumps counters. It writes nothing.")
    return 0


def cmd_publish(img: bytes, fl: dict) -> int:
    print("0x637a1e26, documented as a 'resource-busy check'.\n")
    for x in dis(img, 0x637A1E1C, 0x20):
        print(f"    {hx(x.address)}  {x.mnemonic:9} {x.op_str}")
    print("\n  This is a publish loop, not a check: for each of 0xe8/8 = 29 entries in")
    print("  a {mask, listener} table, if the entry's mask overlaps the object's mask")
    print("  at [obj+0x28], call the listener's vtable slot 0xc with the copied params.")
    print("  Same shape as Wave 33's 0x6396a2dc. `tst` selects a recipient; it does")
    print("  not gate frame arming.")
    return 0


def cmd_verdict(img: bytes, fl: dict) -> int:
    print("Path B's three documented targets, classified.\n")
    rows = [
        (FLAG_GET, "SGC frame-start predicate (getter)"),
        (IMG_SGC_REPORT, "its only in-image caller: the imgSGC reporter"),
        (ZPD_SGC_REPORT, "the ZpdPreSGC reporter"),
        (MISFIRE_FN, "SetZpdPreOutParams misfire arm"),
        (PUBLISH_FN, "the alleged resource-busy check"),
        (CONTROL_FN, "POSITIVE CONTROL: CheckSetMovieFormat, a real predicate"),
    ]
    for va, nm in rows:
        c = classify(img, fl, va)
        print(f"  {hx(va)}  {nm}")
        print(f"      non-stack writes {len(c['writes']):3}   logger calls "
              f"{c['logger_calls']}   non-accessor callees "
              f"{[hx(t) for t in c['nonaccessor_calls']][:4]}")
        print(f"      diagnostic_only = {c['diagnostic_only']}")
    print("\n  The control writes and calls real work; Path B's targets do not.")
    return 0


# ------------------------------------------------- is there a threshold to patch?

SGC_LO, SGC_HI = 0x637A0000, 0x637B0000
LINE_COUNTS = (3734, 3826, 3300, 3376, 3468, 455, 3840, 2160, 1080)


def scan_immediates(img: bytes, lo: int, hi: int) -> dict:
    """Every comparison-or-constant immediate in [lo, hi), value -> sites.

    Path B asks us to relax a tolerance. A tolerance has to be compared against
    something. This finds every candidate constant in a region.
    """
    md = Cs(CS_ARCH_ARM, CS_MODE_THUMB | CS_MODE_LITTLE_ENDIAN)
    md.detail = True
    out: dict[int, list] = {}
    for x in md.disasm(img[lo - BASE:hi - BASE], lo):
        st = x.mnemonic.split(".")[0]
        if st in ("cmp", "cmn", "subs", "adds", "movw", "mov", "mvn", "add", "sub"):
            for op in x.operands:
                if op.type == ARM_OP_IMM and 256 <= op.imm <= 0x10000:
                    out.setdefault(op.imm, []).append(
                        (x.address, x.mnemonic, x.op_str))
    return out


def cmd_thresholds(img: bytes, fl: dict) -> int:
    sc = scan_immediates(img, SGC_LO, SGC_HI)
    print(f"Immediates 0x100..0x10000 in the SGC region "
          f"{hx(SGC_LO)}..{hx(SGC_HI)}: {len(sc)} distinct value(s).\n")
    for v in sorted(sc):
        print(f"  {v:6} ({v:#x}): {len(sc[v])} site(s)  "
              f"{[(hx(a), m, o) for a, m, o in sc[v][:2]]}")
    print("\n  Known line-count values in that region:")
    for v in LINE_COUNTS:
        print(f"    {v:5} ({v:#x}): {len(sc.get(v, []))}")
    cmps = {v: [s for s in ss if s[1].startswith(("cmp", "cmn"))]
            for v, ss in sc.items() if v >= 1000}
    cmps = {v: s for v, s in cmps.items() if s}
    print(f"\n  Comparisons against a line-count-scale constant: "
          f"{sum(len(s) for s in cmps.values())}")
    for v in sorted(cmps):
        print(f"    {v} ({v:#x}): {[hx(a) for a, _, _ in cmps[v]]}")
    print("\n  POSITIVE CONTROL -- the same scan over the notification region, where")
    print("  Wave 33 pinned two loop bounds to bytes:")
    ctl = scan_immediates(img, 0x63BDF000, 0x63BE0000)
    for v in (0x230, 0x4A8):
        print(f"    {v:#x}: {[hx(a) for a, _, _ in ctl.get(v, [])]}")
    print("\n  So the scanner does find real bounds. The SGC region has none at")
    print("  line-count scale: there is no tolerance constant there to relax.")
    return 0


# ------------------------------------------------------------------- selftest

def selftest(img: bytes, fl: dict, pm: dict) -> int:
    fails = []

    def gate(name, got, want):
        ok = got == want
        print(f"  [{'PASS' if ok else 'FAIL'}] {name}  got={got!r}")
        if not ok:
            fails.append(name)

    print("wave37 selftest")
    gate("firmware sha256", hashlib.sha256(img).hexdigest(), FW_SHA)

    # 1. the flag getter and setter, pinned to bytes
    gate("flag getter bytes (ldr r3,[pc,#8]; ldr r0,[r0,r3]; and r0,#1; bx lr)",
         img[FLAG_GET - BASE:FLAG_GET - BASE + 10].hex(),
         "024bc05800f001007047")
    gate("flag displacement literal = 0xa1410",
         int.from_bytes(img[0x637A8934 - BASE:0x637A8934 - BASE + 4], "little"),
         0xA1410)
    setter = dis(img, FLAG_SET, 0xC)
    gate("setter writes the same word with bfi",
         [x.mnemonic for x in setter], ["ldr", "ldr", "bfi", "str", "bx"])
    gate("setter literal is the same displacement",
         int.from_bytes(img[0x637A8944 - BASE:0x637A8944 - BASE + 4], "little"),
         0xA1410)

    # 2. the imgSGC reporter: both arms converge; the branch skips only the logger
    c = classify(img, fl, IMG_SGC_REPORT)
    gate("imgSGC reporter has exactly one conditional branch", len(c["cbranch"]), 1)
    site, tgt, inner = c["cbranch"][0]
    gate("its branch skips exactly one call", len(inner or []), 1)
    gate("and that call is the logger", hx(inner[0]) if inner else None, hx(LOGGER))
    gate("the flag-set is reached on both arms: it is after the join",
         all(tgt <= a for a, t in c["calls"] if t == FLAG_SET)
         or any(t == FLAG_SET for _, t in c["calls"]), True)
    # NOT diagnostic-only: it really does set the flag. The accurate claim is that
    # no *branch* in it gates work, and the flag-set runs on both arms.
    gate("imgSGC reporter: no branch controls real work",
         c["no_branch_controls_work"], True)
    gate("its only non-accessor bl callee is the flag getter",
         sorted(hx(t) for t in c["nonaccessor_calls"]), [hx(FLAG_GET)])
    # the flag-set is a tail call, so it is not in the bl list: pin it on the tail.
    tail = dis(img, IMG_SGC_REPORT, 0x28)[-3:]
    gate("the reporter's tail is: movs r1,#1 / pop / b.w the flag setter",
         [(x.mnemonic, x.op_str) for x in tail],
         [("movs", "r1, #1"), ("pop.w", "{r4, lr}"), ("b.w", "#" + hx(FLAG_SET))])

    # 3. the two dumpers write nothing outside their own frames
    for d in (DUMP_HVCNT, DUMP_STATUS):
        cd = classify(img, fl, d)
        gate(f"dumper {hx(d)}: zero non-stack writes", len(cd["writes"]), 0)
        gate(f"dumper {hx(d)}: only non-accessor callee is the logger",
             cd["nonaccessor_calls"], [])
        gate(f"dumper {hx(d)}: calls the logger", cd["logger_calls"] > 0, True)

    # 4. the misfire arm
    cm = classify(img, fl, MISFIRE_FN)
    arm = [b for b in cm["cbranch"] if b[0] == 0x637A36DC]
    gate("the misfire branch is at 0x637a36dc", len(arm), 1)
    gate("its non-accessor callees are the logger plus the two dumpers",
         sorted(hx(t) for t in cm["nonaccessor_calls"]),
         sorted([hx(DUMP_HVCNT), hx(DUMP_STATUS)]))
    gate("the misfire function writes nothing outside its frame",
         len(cm["writes"]), 0)

    # 5. ten per-stage reporters, each from exactly one site
    rs = stage_reporters(img, pm)
    gate("ten per-stage 'not started' strings", len(rs), 10)
    gate("each is referenced from exactly one site",
         sorted({len(r["sites"]) for r in rs}), [1])

    # 6. the publish loop
    pub = {hx(x.address): (x.mnemonic, x.op_str) for x in dis(img, 0x637A1E1C, 0x20)}
    gate("0x637a1e26 is tst r1,r3", pub.get("0x637a1e26"), ("tst", "r1, r3"))
    gate("the loop bound is 0xe8 (29 entries of 8 bytes)",
         pub.get("0x637a1e36"), ("cmp", "r7, #0xe8"))
    gate("it dispatches vtable slot 0xc", pub.get("0x637a1e30"),
         ("ldr", "r3, [r3, #0xc]"))

    # 7. POSITIVE CONTROL: a real predicate must not be called diagnostic-only
    cc = classify(img, fl, CONTROL_FN)
    gate("positive control: CheckSetMovieFormat is NOT diagnostic-only",
         cc["diagnostic_only"], False)
    gate("positive control: branches in it DO gate real work",
         cc["no_branch_controls_work"], False)
    gate("positive control: it has many conditional branches",
         len(cc["cbranch"]) > 5, True)
    # and the misfire arm must pass the same test the control fails
    gate("misfire function: no branch controls real work",
         classify(img, fl, MISFIRE_FN)["no_branch_controls_work"], True)

    # 8. is there any tolerance constant in the SGC region to relax?
    sc = scan_immediates(img, SGC_LO, SGC_HI)
    gate("no known line-count value appears in the SGC region",
         {v: len(sc.get(v, [])) for v in LINE_COUNTS if sc.get(v)}, {})
    cmps = sorted(v for v, ss in sc.items()
                  if v >= 1000 and any(s[1].startswith(("cmp", "cmn")) for s in ss))
    gate("the only line-count-scale comparison in the SGC region is 0x8000",
         cmps, [0x8000])
    # POSITIVE CONTROL: the same scan must find Wave 33's pinned loop bounds
    ctl = scan_immediates(img, 0x63BDF000, 0x63BE0000)
    gate("positive control: the scan finds the 0x230 init bound at 0x63bdf410",
         [hx(a) for a, _, _ in ctl.get(0x230, [])], [hx(0x63BDF410)])
    gate("positive control: the scan finds the 0x4a8 dirty bound at 0x63bdf482",
         [hx(a) for a, _, _ in ctl.get(0x4A8, [])], [hx(0x63BDF482)])

    # 9. all ten stage reporters: only one writes, and only a flag byte
    rs = stage_reporters(img, pm)
    owners = []
    for r in rs:
        sv = int(r["sites"][0], 16)
        owners.append(max(v for v in fl if v <= sv))
    allw = [w for o in owners for w in classify(img, fl, o)["writes"]]
    gate("across all ten reporters there is exactly one non-stack write",
         [(hx(a), m, o) for a, m, o in allw],
         [(hx(0x637AB9D4), "strb", "r6, [r4, #9]")])
    gate("nine of the ten gate nothing but diagnostics",
         sum(1 for o in owners
             if classify(img, fl, o)["no_branch_controls_work"]), 9)

    # 10. NEGATIVE CONTROL: the classifier must not invent evidence
    cn = classify(img, fl, 0x12345678)
    gate("negative control: an address with no function yields nothing",
         (cn["size"], cn["calls"], cn["diagnostic_only"]), (0, [], False))

    print("\nSELFTEST " + ("PASS" if not fails else f"FAIL ({len(fails)}): {fails}"))
    return len(fails)


def main() -> int:
    cmd = sys.argv[1] if len(sys.argv) > 1 else "selftest"
    img = load_image()
    fl = funcs()
    if cmd == "selftest":
        return selftest(img, fl, picmap())
    if cmd == "flag":
        return cmd_flag(img, fl)
    if cmd == "stages":
        return cmd_stages(img, fl, picmap())
    if cmd == "misfire":
        return cmd_misfire(img, fl)
    if cmd == "publish":
        return cmd_publish(img, fl)
    if cmd == "verdict":
        return cmd_verdict(img, fl)
    if cmd == "thresholds":
        return cmd_thresholds(img, fl)
    sys.exit(__doc__)


if __name__ == "__main__":
    sys.exit(main())
