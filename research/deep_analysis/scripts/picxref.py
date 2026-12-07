#!/usr/bin/env python3
"""Who references a PC-relative target, and at what struct offsets.

Wave 5 could not find the owner of the `SET_HSMOVIE_REC_TIME[%s]` / `CheckSetHSmovieRecTime`
strings because the mapped string-xref list cannot see PC-relative references, which is how this
image addresses all data (see FINDINGS "Wave 9"). This tool closes that gap: it resolves
`ldr rD,[pc,#imm]` + `add rD,pc` pairs per function and reports, for a chosen target address,
every function that forms it and every load/store offset applied to the register that holds it.

Rewritten after the wave-15 independent audit, which found that the wave-14 "invalidate on write"
fix had introduced a read-HIDING bug: registers were killed before the access was recorded, so
every `ldr rD,[rD,#imm]` (same register as base and destination) was silently dropped. 17 real
accesses were missing, including the `+0x50` read at 0x63be50dc whose absence wave 14 cited to
withdraw a wave-12 conclusion. The per-instruction order is now fixed and explicit:

    1. record memory accesses, reading the PRE-instruction register state
    2. compute the new binding this instruction creates, also from the pre-state
    3. invalidate every register the instruction writes
    4. apply the new binding

That ordering removes the whole class of bug rather than the one instance: pre/post-indexed
writeback, `ldm` with the base in the register list, and same-register loads are all correct by
construction. Bases now carry an accumulated displacement, so `add rD,rS,#imm` no longer
misattributes later offsets, and `bl` to an auto-detected getter thunk binds its return value --
the channel that hid the real `+0x110` reader from every earlier wave.

Usage ($FW = verified av-cam.bin):
    python picxref.py selftest                   # known-answer gates; run before trusting output
    python picxref.py owners 0x63f8d2c2          # who references this address (e.g. a string)
    python picxref.py base 0x645ff774            # who forms this base, and at which offsets
    python picxref.py base 0x645ff774 --reads    # only loads (consumers), not stores
    python picxref.py getters                    # list detected PIC getter thunks
    python picxref.py thunks [base]              # list `add rD,pc; b.w` argument thunks
    python picxref.py base 0x645ff774 --cap 0x10000   # raise the per-function decode cap
    python picxref.py base 0x645ff774 --no-getters     # old behaviour, for comparison
"""
import sys, json, os, struct
from collections import defaultdict

BASE = 0x635C6000
R = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")

# access width by mnemonic stem (the part before any `.w`); everything else is a word
WIDTH = {"ldrb": 1, "strb": 1, "ldrsb": 1,
         "ldrh": 2, "strh": 2, "ldrsh": 2,
         "ldrd": 8, "strd": 8}

CALLER_SAVED = ("r0", "r1", "r2", "r3", "r12", "ip")

# Per-function decode cap. After Wave 16 P1 rebuilt functions.json with CFG extents, the largest
# function is 20,712 bytes (15 entries exceed 8,192). Default 0x10000 covers every function in the
# image; --cap remains available to override.
CAP = 0x10000


def load():
    fw = os.environ.get("FW")
    if not fw or not os.path.exists(fw):
        sys.exit("set $FW to the verified av-cam.bin")
    return open(fw, "rb").read()


def hx(v):
    return "0x%08x" % v


def md_thumb():
    from capstone import Cs, CS_ARCH_ARM, CS_MODE_THUMB, CS_MODE_LITTLE_ENDIAN
    md = Cs(CS_ARCH_ARM, CS_MODE_THUMB | CS_MODE_LITTLE_ENDIAN)
    md.detail = True
    return md


def funcs_index():
    """Function list, collapsing any overlapping +2/+4/+6 duplicate entries in functions.json.

    A genuine 2-byte `bx lr` stub or 4-byte `movs r0,#1; bx lr` stub followed immediately by
    another function at +2/+4 is NOT a duplicate; only collapse when the earlier entry's
    extent covers the later start (`size > d`).
    """
    fl = json.load(open(os.path.join(R, "functions.json")))
    byva = {}
    for f in fl:
        byva[int(f["va"], 16)] = f
    keep, dropped = [], 0
    for va in sorted(byva):
        if any(va - d in byva and byva[va - d].get("size", 0) > d for d in (2, 4, 6)):
            dropped += 1
            continue
        keep.append(byva[va])
    return keep, byva, dropped


def find_getters(img, fl, md):
    """Detect `ldr r0,[pc,#imm]; add r0,pc; bx lr` thunks: va -> target address.

    The audit found that 268 callers reach 0x645ff774 through 0x63be5844 alone, a channel this
    tool was wholly blind to because the base arrives as a return value rather than from an
    in-function `add pc`. Detecting the shape instead of hardcoding the two known thunks means
    any further ones are picked up automatically.

    This scans the raw image rather than functions.json, because these thunks are leaves with no
    `push {...,lr}` and so structural_map.py never recorded them -- the first version of this
    function iterated functions.json and found zero getters, including the one the audit named.
    Byte pattern, little-endian halfwords: 0x48xx (`ldr r0,[pc,#imm]`, T1, Rt=r0), 0x4478
    (`add r0,pc`), 0x4770 (`bx lr`). Every hit is confirmed by disassembly before it is accepted.
    """
    from capstone.arm import ARM_OP_MEM, ARM_OP_REG
    out = {}
    tail = b"\x78\x44\x70\x47"          # add r0,pc ; bx lr
    i = img.find(tail)
    while i != -1:
        va_ldr = BASE + i - 2
        if i >= 2 and (i - 2) % 2 == 0 and img[i - 1] == 0x48:
            ins = list(md.disasm(img[i - 2:i + 4], va_ldr))[:3]
            if len(ins) == 3:
                a, b, c = ins
                ok = (a.mnemonic.startswith("ldr") and len(a.operands) > 1
                      and a.operands[1].type == ARM_OP_MEM
                      and md.reg_name(a.operands[1].mem.base) == "pc"
                      and md.reg_name(a.operands[0].reg) == "r0"
                      and b.mnemonic.startswith("add")
                      and md.reg_name(b.operands[0].reg) == "r0"
                      and any(o.type == ARM_OP_REG and md.reg_name(o.reg) == "pc"
                              for o in b.operands)
                      and c.mnemonic == "bx" and c.operands
                      and md.reg_name(c.operands[0].reg) == "lr")
                if ok:
                    lit = ((a.address + 4) & ~3) + a.operands[1].mem.disp
                    o2 = lit - BASE
                    if 0 <= o2 <= len(img) - 4:
                        out[va_ldr] = (struct.unpack_from("<I", img, o2)[0]
                                       + b.address + 4) & 0xFFFFFFFF
        i = img.find(tail, i + 2)
    return out


def find_arg_thunks(img, md, byva):
    """Detect `ldr rD,[pc,#imm]; add rD,pc; b[.w] CALLEE` argument tail-call thunks.

    These pass a PIC base as an ARGUMENT to another function instead of returning it, so the
    base is formed in neither of the two places this tool looks: the callee never executes an
    `add pc`, and the thunk's callers only see a void `bl`. `find_getters` cannot see them
    because it requires `bx lr`. ptrslice.py found the third `+0x110` writer through exactly
    this shape (0x63be5728 -> 0x63bea53c), and Wave 16 recorded the gap as a known, unfixed
    blind spot; this closes it.

    Scope note that must travel with any result: an access found this way holds on the thunk's
    call path. The callee may have other callers that pass a different pointer, so these rows
    are path-conditional and are tagged `via_thunk` rather than merged with base-forming rows.

    Scans raw bytes, like find_getters, because these thunks are 8-byte leaves. Candidate add
    sites come from the 13 `add rD,pc` encodings (T2: 0x4400 | DN<<7 | 15<<3 | Rdn, i.e. low
    byte 0x78+Rdn for r0-r7 and 0xF8+(Rdn&7) for r8-r12, high byte 0x44). Every candidate is
    confirmed by disassembling the three instructions.

    Three filters keep this to real argument passes. Without them the raw shape count is 3,330
    and almost all of it is noise:

    - **The register must be r0-r3.** AAPCS passes arguments there. A base left in r4-r12
      across a tail call is a callee-saved register, not an argument.
    - **The branch target must be an exact `functions.json` start.** The dominant raw hit is an
      in-function `b.w` that jumps forward over an inline literal pool -- e.g. 0x63be0e66
      forms the base and branches 12 bytes ahead to 0x63be0e72, which is not a function. Those
      sites are already counted through their own `add pc`, so admitting them would double-count.
    - **The thunk must sit outside the callee's extent**, so a backward jump inside one
      function is not read as a call into it.

    Returns (thunks, n_raw_shapes) where thunks maps thunk_va -> (reg, base_target, callee_va).
    """
    from capstone.arm import ARM_OP_MEM, ARM_OP_REG, ARM_OP_IMM
    sys.path.insert(0, R)
    from structural_map import CODE_END
    out, n_raw = {}, 0
    # r0-r3 only: AAPCS argument registers. 0x4478+Rdn is `add rD,pc` for r0-r7.
    pats = [bytes((0x78 + r, 0x44)) for r in range(4)]
    lo, hi = 0, CODE_END - BASE
    for pat in pats:
        i = img.find(pat, lo, hi)
        while i != -1:
            if i % 2 == 0:
                # the ldr is T1 (2 bytes) or T3 ldr.w (4 bytes); require it to END at the add
                for back in (2, 4):
                    if i < back:
                        continue
                    ins = list(md.disasm(img[i - back:i + 8], BASE + i - back))[:3]
                    if len(ins) != 3 or ins[1].address != BASE + i:
                        continue
                    a, b, c = ins
                    if not (a.mnemonic.lower().startswith("ldr") and len(a.operands) > 1
                            and a.operands[1].type == ARM_OP_MEM
                            and md.reg_name(a.operands[1].mem.base) == "pc"
                            and a.operands[0].type == ARM_OP_REG):
                        continue
                    rd = md.reg_name(a.operands[0].reg)
                    if not (b.mnemonic.lower().startswith("add") and b.operands
                            and md.reg_name(b.operands[0].reg) == rd
                            and any(o.type == ARM_OP_REG and md.reg_name(o.reg) == "pc"
                                    for o in b.operands)):
                        continue
                    # unconditional branch only: a conditional b<cc> is not a tail call
                    if c.mnemonic.lower() not in ("b", "b.w") or not c.operands \
                            or c.operands[0].type != ARM_OP_IMM:
                        continue
                    callee = c.operands[0].imm
                    if not (BASE <= callee < CODE_END):
                        continue
                    n_raw += 1
                    # must be a real call into a mapped function, from outside it
                    cf = byva.get(callee)
                    if cf is None:
                        break
                    csz = cf.get("size") or 0
                    if callee <= a.address < callee + csz:
                        break
                    lit = ((a.address + 4) & ~3) + a.operands[1].mem.disp
                    o2 = lit - BASE
                    if 0 <= o2 <= len(img) - 4:
                        tgt = (struct.unpack_from("<I", img, o2)[0]
                               + b.address + 4) & 0xFFFFFFFF
                        out[a.address] = (rd, tgt, callee)
                    break
            i = img.find(pat, i + 1, hi)
    return out, n_raw


def stem(m):
    return m.split(".")[0]


def analyse(img, f, md, want=None, getters=None, md_lite=None, all_anchors=None,
            seed=None):
    """Resolve PC-relative targets in one function; report offsets applied to the holding reg.

    Walks CFG code spans (skipping inline literal pools and tbb/tbh jump tables) so disassembly
    never truncates mid-function on embedded data (e.g. 0x639526ac).

    `seed` is `(reg, base, thunk_va)`: enter the function with `reg` already holding `base`,
    for a callee reached by an argument thunk (see find_arg_thunks). Rows produced from a seed
    carry `via_thunk` and are path-conditional on that caller.
    """
    from capstone import Cs, CS_ARCH_ARM, CS_MODE_THUMB, CS_MODE_LITTLE_ENDIAN
    from capstone.arm import ARM_OP_MEM, ARM_OP_REG, ARM_OP_IMM
    sys.path.insert(0, R)
    from structural_map import trace_cfg_lite, CODE_END

    va, sz = int(f["va"], 16), min(f.get("size") or 0, CAP)
    off = va - BASE
    if sz <= 0 or off < 0 or off + sz > len(img):
        return []
    if md_lite is None:
        md_lite = Cs(CS_ARCH_ARM, CS_MODE_THUMB | CS_MODE_LITTLE_ENDIAN)
        md_lite.detail = False
    mv = memoryview(img)
    hard_stop = min(CODE_END, va + sz)
    _, _, _, _, _, spans = trace_cfg_lite(md_lite, img, mv, va, hard_stop, all_anchors or set())
    if not spans:
        spans = [(va, hard_stop)]
    spans.sort()

    # holds: reg -> (record, accumulated displacement);  pend: reg -> literal value
    pend, holds, out = {}, {}, []
    getters = getters or {}
    seen_addr = set()
    if seed:
        sreg, sbase, sthunk = seed
        rec = {"target": sbase, "add_site": sthunk, "via_thunk": sthunk, "accesses": []}
        out.append(rec)
        holds[sreg] = (rec, 0)

    def record(rec, disp, op, width, offset, site):
        rec["accesses"].append({"op": op, "width": width, "site": site,
                                "offset": None if offset is None else disp + offset})

    for b_start, b_end in spans:
        pend.clear()
        for x in md.disasm(mv[b_start - BASE:b_end - BASE], b_start):
            if x.address in seen_addr:
                continue
            seen_addr.add(x.address)
            m, ops = x.mnemonic.lower(), x.operands
            st = stem(m)
            try:
                written = {md.reg_name(r) for r in x.regs_access()[1]}
            except Exception:
                written = set()

            # ---- 1. record memory accesses against the PRE-instruction state ----
            if (st.startswith("ldr") or st.startswith("str")) and len(ops) > 1 \
                    and ops[1].type == ARM_OP_MEM:
                b = md.reg_name(ops[1].mem.base)
                if b in holds:
                    rec, disp = holds[b]
                    # a register-indexed access has no statically known field offset
                    idx = ops[1].mem.index
                    record(rec, disp, m, WIDTH.get(st, 4),
                           None if idx else ops[1].mem.disp, x.address)
                    if st in ("ldrd", "strd"):
                        record(rec, disp, m, 4,
                               None if idx else ops[1].mem.disp + 4, x.address)
            elif st in ("ldm", "ldmia", "ldmdb", "stm", "stmia", "stmdb") \
                    and ops and ops[0].type == ARM_OP_REG:
                # `ldm`/`stm` carry an explicit base in ops[0], then the register list.
                # `push`/`pop` are deliberately NOT handled here: they are sp-implicit and
                # capstone emits no base operand for them, so ops[0] is the first *listed*
                # register. Treating it as a base invented phantom accesses whenever a
                # tracked base happened to be restored by an epilogue -- e.g. `pop.w
                # {r4,...,pc}` at 0x6394e0cc, with r4 holding 0x640e0998+0x10b0, produced
                # writes at +0x10b0, +0x10b4, ... that no instruction performs.
                b = md.reg_name(ops[0].reg)
                if b in holds and b not in ("sp",):
                    rec, disp = holds[b]
                    for i in range(1, len(ops)):
                        record(rec, disp, m, 4, 4 * (i - 1), x.address)

            # ---- 2. compute the binding this instruction creates, from the pre-state ----
            new_hold = new_pend = None
            if st.startswith("ldr") and len(ops) > 1 and ops[1].type == ARM_OP_MEM \
                    and md.reg_name(ops[1].mem.base) == "pc":
                t = ((x.address + 4) & ~3) + ops[1].mem.disp
                o2 = t - BASE
                if 0 <= o2 <= len(img) - 4:
                    new_pend = (md.reg_name(ops[0].reg), struct.unpack_from("<I", img, o2)[0])
            elif st.startswith("add") and ops and len(ops) >= 2 \
                    and any(o.type == ARM_OP_REG and md.reg_name(o.reg) == "pc" for o in ops):
                rd = md.reg_name(ops[0].reg)
                if rd in pend:
                    tgt = (pend[rd] + x.address + 4) & 0xFFFFFFFF
                    rec = {"target": tgt, "add_site": x.address, "accesses": []}
                    out.append(rec)
                    new_hold = (rd, (rec, 0))
            elif st in ("mov", "movs") and len(ops) == 2 and ops[1].type == ARM_OP_REG:
                s = md.reg_name(ops[1].reg)
                if s in holds:
                    new_hold = (md.reg_name(ops[0].reg), holds[s])
            elif st in ("add", "adds", "sub", "subs") and len(ops) == 3 \
                    and ops[1].type == ARM_OP_REG and ops[2].type == ARM_OP_IMM:
                s = md.reg_name(ops[1].reg)
                if s in holds:
                    rec, disp = holds[s]
                    sign = -1 if st.startswith("sub") else 1
                    new_hold = (md.reg_name(ops[0].reg), (rec, disp + sign * ops[2].imm))
            elif st in ("add", "adds", "sub", "subs") and len(ops) == 2 \
                    and ops[1].type == ARM_OP_IMM:
                rd = md.reg_name(ops[0].reg)
                if rd in holds:
                    rec, disp = holds[rd]
                    sign = -1 if st.startswith("sub") else 1
                    new_hold = (rd, (rec, disp + sign * ops[1].imm))

            # ---- 3. invalidate every register this instruction writes ----
            for w in written:
                holds.pop(w, None)
                pend.pop(w, None)
            if st.startswith(("bl", "blx")):
                for w in CALLER_SAVED:
                    holds.pop(w, None)
                    pend.pop(w, None)
                # a getter thunk returns a PIC base in r0
                if ops and ops[0].type == ARM_OP_IMM and ops[0].imm in getters:
                    rec = {"target": getters[ops[0].imm], "add_site": x.address,
                           "via_getter": ops[0].imm, "accesses": []}
                    out.append(rec)
                    holds["r0"] = (rec, 0)

            # ---- 4. apply the new binding ----
            if new_hold:
                holds[new_hold[0]] = new_hold[1]
            if new_pend:
                pend[new_pend[0]] = new_pend[1]

    return [r for r in out if want is None or r["target"] == want]


def setup(want_getters=True):
    img = load()
    md = md_thumb()
    fl, byva, dropped = funcs_index()
    getters = find_getters(img, fl, md) if want_getters else {}
    thunks, n_raw = find_arg_thunks(img, md, byva) if want_getters else ({}, 0)
    return img, md, fl, byva, dropped, getters, thunks, n_raw


def cmd_getters():
    img, md, fl, byva, dropped, getters, thunks, n_raw = setup()
    print(f"{len(getters)} PIC getter thunk(s) detected "
          f"({dropped} duplicate function entries collapsed):")
    for va in sorted(getters):
        print(f"  {hx(va)} -> {hx(getters[va])}")


def cmd_thunks(val=None):
    """List `ldr rD,[pc]; add rD,pc; b.w callee` argument thunks, optionally for one base."""
    img, md, fl, byva, dropped, getters, thunks, n_raw = setup()
    v = int(val, 0) if val else None
    sel = {k: t for k, t in thunks.items() if v is None or t[1] == v}
    print(f"{len(thunks)} PIC argument thunk(s) kept of {n_raw} raw "
          f"`add r0-r3,pc; b` shapes"
          + (f"; {len(sel)} form {hx(v)}" if v is not None else "") + ":")
    for va in sorted(sel):
        reg, tgt, callee = sel[va]
        known = "" if callee in byva else "   [callee not an exact functions.json start]"
        print(f"  {hx(va)}  {reg} = {hx(tgt)}  ->  b.w {hx(callee)}{known}")


def cmd_owners(val):
    from capstone import Cs, CS_ARCH_ARM, CS_MODE_THUMB, CS_MODE_LITTLE_ENDIAN
    img, md, fl, byva, dropped, getters, thunks, n_raw = setup()
    md_lite = Cs(CS_ARCH_ARM, CS_MODE_THUMB | CS_MODE_LITTLE_ENDIAN)
    md_lite.detail = False
    all_anchors = set(byva)
    v = int(val, 0)
    hits = []
    for f in fl:
        for r in analyse(img, f, md, want=v, getters=getters, md_lite=md_lite, all_anchors=all_anchors):
            hits.append((int(f["va"], 16), r["add_site"], r.get("via_getter")))
    print(f"target {hx(v)}: referenced by {len(hits)} site(s)")
    for fn, site, via in hits:
        f = byva[fn]
        tag = f" via getter {hx(via)}" if via else ""
        print(f"  function {hx(fn)} (size {f.get('size')}, name {f.get('name')}) "
              f"at {hx(site)}{tag}")
        if f.get("summary"):
            print(f"      {f['summary']}")


def cmd_base(val, reads_only=False, no_getters=False):
    from capstone import Cs, CS_ARCH_ARM, CS_MODE_THUMB, CS_MODE_LITTLE_ENDIAN
    img, md, fl, byva, dropped, getters, thunks, n_raw = setup(not no_getters)
    md_lite = Cs(CS_ARCH_ARM, CS_MODE_THUMB | CS_MODE_LITTLE_ENDIAN)
    md_lite.detail = False
    all_anchors = set(byva)
    v = int(val, 0)
    rows = []
    for f in fl:
        for r in analyse(img, f, md, want=v, getters=getters, md_lite=md_lite, all_anchors=all_anchors):
            acc = [a for a in r["accesses"] if not reads_only or a["op"].startswith("ldr")]
            rows.append((int(f["va"], 16), r["add_site"], r.get("via_getter"), None, acc))
    # argument thunks: the base arrives in the callee as a parameter, so neither the callee
    # (no `add pc`) nor the thunk's callers show it. Path-conditional on this caller.
    sel = sorted(k for k, t in thunks.items() if t[1] == v)
    unmapped = []
    for tva in sel:
        reg, _, callee = thunks[tva]
        f = byva.get(callee)
        if f is None:
            unmapped.append((tva, callee))
            continue
        for r in analyse(img, f, md, want=v, getters=getters, md_lite=md_lite,
                         all_anchors=all_anchors, seed=(reg, v, tva)):
            acc = [a for a in r["accesses"] if not reads_only or a["op"].startswith("ldr")]
            rows.append((callee, r["add_site"], r.get("via_getter"),
                         r.get("via_thunk"), acc))
    nacc = sum(len(a) for *_, a in rows)
    print(f"base {hx(v)}: formed in {len(rows)} instance(s), {nacc} access(es)"
          f"{' (loads only)' if reads_only else ''}; "
          f"{len(getters)} getter(s), {len(thunks)} arg thunk(s) of {n_raw} raw shapes "
          f"({len(sel)} for this base), {dropped} dup entries collapsed\n")
    for tva, callee in unmapped:
        print(f"  [warn] arg thunk {hx(tva)} -> {hx(callee)} is not an exact "
              f"functions.json start; its accesses are NOT counted")
    off_use = defaultdict(list)
    for fn, site, via, thk, acc in rows:
        f = byva[fn]
        if acc:
            tag = f" [via getter {hx(via)}]" if via else ""
            if thk:
                tag = f" [via arg thunk {hx(thk)}, path-conditional]"
            print(f"  {hx(fn)} name={f.get('name')}{tag} "
                  f"summary={(f.get('summary') or '')[:60]}")
        for a in acc:
            kind = "read " if a["op"].startswith("ldr") else "write"
            o = "?" if a["offset"] is None else hex(a["offset"])
            print(f"      {kind} w{a['width']} +{o}  at {hx(a['site'])}  ({a['op']})")
            off_use[a["offset"]].append((kind.strip(), hx(fn),
                                         "g" if via else ("t" if thk else "")))
    print("\noffset summary (offset -> readers/writers; 'g' = via getter, "
          "'t' = via arg thunk):")
    for o in sorted(off_use, key=lambda k: (k is None, k)):
        ks = off_use[o]
        rd = sum(1 for k, _, _ in ks if k == "read")
        g = sum(1 for _, _, c in ks if c == "g")
        t = sum(1 for _, _, c in ks if c == "t")
        label = "?" if o is None else hex(o)
        print(f"  +{label:>8}  reads {rd}  writes {len(ks) - rd}  g{g} t{t}   "
              f"{sorted({f for _, f, _ in ks})[:6]}")


def cmd_selftest():
    """Known-answer gates. Every one is a site hand-disassembled from the image bytes.

    Gate 3 is the regression the audit found: before the rewrite this read was silently dropped
    because r3 is both base and destination, and wave 14 cited its absence to withdraw a
    conclusion. A zero result from this tool means nothing unless this test passes.
    """
    img, md, fl, byva, dropped, getters, thunks, n_raw = setup()
    S = 0x645ff774
    fails = []

    def fn(va):
        return byva[va]

    def accesses(func_va, target=S, seed=None):
        res = []
        for r in analyse(img, fn(func_va), md, want=target, getters=getters, seed=seed):
            for a in r["accesses"]:
                res.append((a["site"], a["offset"], a["op"], a["width"], r.get("via_getter")))
        return res

    def gate(name, ok, detail=""):
        print(f"  [{'PASS' if ok else 'FAIL'}] {name}{'  ' + detail if detail else ''}")
        if not ok:
            fails.append(name)

    print("picxref selftest")
    # 1. the PIC arithmetic itself, recomputed by hand digit by digit:
    #    literal 0xa1b730 at 0x63be4040 (add site 0x63be4040, pc+4 = 0x63be4044)
    #    0x4044 + 0xb730 = 0xf774 ; 0x63be + 0xa1 = 0x645f  ->  0x645ff774
    r = analyse(img, fn(0x63be403c), md, want=S, getters=getters)
    gate("0x63be403c forms 0x645ff774", bool(r),
         hx(r[0]["add_site"]) if r else "no formation")
    # 2. the hsrec_time write
    a2 = accesses(0x63be403c)
    gate("0x63be4046 writes +0x110",
         any(s == 0x63be4046 and o == 0x110 and p.startswith("str") for s, o, p, _, _ in a2))
    # 3. REGRESSION: ldr rD,[rD,#imm] must be recorded (0x63be50dc: ldr r3,[r3,#0x50])
    a3 = accesses(0x63be50bc)
    gate("0x63be50dc reads +0x50 (same-register load)",
         any(s == 0x63be50dc and o == 0x50 for s, o, _, _, _ in a3))
    gate("0x63be512a reads +0x34 (same-register load)",
         any(s == 0x63be512a and o == 0x34 for s, o, _, _, _ in a3))
    gate("0x63be50c6 reads +0x48 (distinct-register load, must not regress)",
         any(s == 0x63be50c6 and o == 0x48 for s, o, _, _, _ in a3))
    # 4. getter detection and the reader it uncovers
    gate("getter 0x63be5844 -> 0x645ff774", getters.get(0x63be5844) == S,
         hx(getters.get(0x63be5844, 0)))
    a4 = accesses(0x63be61c0)
    gate("0x63be61ce reads +0x110 via getter",
         any(s == 0x63be61ce and o == 0x110 and v == 0x63be5844 for s, o, _, _, v in a4))
    # 5. width: ldrsb must be 1, not 4 (0x63be0a02: ldrsb.w r1,[r3,#0x2eb])
    a5 = accesses(0x63be09b4)
    w5 = [w for s, _, _, w, _ in a5 if s == 0x63be0a02]
    gate("0x63be0a02 ldrsb width 1", w5 == [1], str(w5))
    # 6. ldm: 0x63be450a add.w r1,r4,#0x228 ; 0x63be4514 ldm r1,{r1,r2,r3}
    a6 = accesses(0x63be44c8)
    o6 = sorted(o for s, o, _, _, _ in a6 if s == 0x63be4514)
    # 6b. negative control for the push/pop defect: the epilogue `pop.w {r4,...,pc}` at
    # 0x6394e0cc restores r4, which held 0x640e0998+0x10b0. It must contribute no rows.
    a6b = accesses(0x6394db1e, target=0x640e0998)
    pop_rows = [a for a in a6b if a[0] == 0x6394e0cc]
    gate("negative: pop.w at 0x6394e0cc yields no phantom accesses",
         pop_rows == [], f"{len(pop_rows)} row(s) at that site")
    # and the real accesses in the same function must survive the fix
    gate("control: that function still reports its genuine accesses",
         len(a6b) > 20, f"{len(a6b)} accesses")
    gate("0x63be4514 ldm reads +0x228/+0x22c/+0x230",
         o6 == [0x228, 0x22c, 0x230], str([hex(x) for x in o6]))
    # 7. no overlapping +2/+4/+6 duplicate entries (late push anchors collapsed cleanly)
    gate("no overlapping +2/+4/+6 duplicates (0x63be58a2/0x63be50be absent)",
         dropped == 0 and 0x63be58a2 not in byva and 0x63be50be not in byva,
         f"{dropped} overlapping dropped")
    # 8. REGRESSION, Wave 16's recorded blind spot: the tail-call argument thunk.
    #    Hand-verified bytes:
    #      0x63be5728  01 48        ldr r0,[pc,#4]   ; pool 0x63be5730 = 0x00a1a046
    #      0x63be572a  78 44        add r0,pc        ; 0xa1a046 + 0x63be572e = 0x645ff774
    #      0x63be572c  04 f0 06 bf  b.w 0x63bea53c   ; tail call, NOT bx lr
    #      0x63bea5c6  c0 f8 10 51  str.w r5,[r0,#0x110]
    #    find_getters must NOT claim it (it has no `bx lr`), find_arg_thunks must.
    gate("arg thunk 0x63be5728 -> r0=0x645ff774, b.w 0x63bea53c",
         thunks.get(0x63be5728) == ("r0", S, 0x63bea53c),
         str(thunks.get(0x63be5728)))
    gate("0x63be5728 is not misreported as a bx-lr getter",
         0x63be5728 not in getters)
    a8 = accesses(0x63bea53c, seed=("r0", S, 0x63be5728))
    gate("0x63bea5c6 writes +0x110 via arg thunk",
         any(s == 0x63bea5c6 and o == 0x110 and p.startswith("str")
             for s, o, p, _, _ in a8),
         f"{len(a8)} accesses on the seeded path")
    # the seeded callee must also propagate through `mov r4, r0` at 0x63bea540
    gate("seeded base propagates through mov r4,r0 (0x63bea550 writes +0x28)",
         any(s == 0x63bea550 and o == 0x28 for s, o, _, _, _ in a8))
    # 9. negative control: a seed for a different base must not be reported under S
    gate("negative: seeding 0x12345678 yields no 0x645ff774 rows",
         analyse(img, fn(0x63bea53c), md, want=S, getters=getters,
                 seed=("r0", 0x12345678, 0x63be5728)) == [])

    print(f"\n{'SELFTEST PASS' if not fails else 'SELFTEST FAIL: ' + ', '.join(fails)}")
    return 1 if fails else 0


if __name__ == "__main__":
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    if "--cap" in sys.argv:
        CAP = int(sys.argv[sys.argv.index("--cap") + 1], 0)
    c = sys.argv[1]
    if c == "selftest":
        sys.exit(cmd_selftest())
    elif c == "getters":
        cmd_getters()
    elif c == "thunks":
        cmd_thunks(sys.argv[2] if len(sys.argv) > 2 else None)
    elif len(sys.argv) < 3:
        sys.exit(__doc__)
    elif c == "owners":
        cmd_owners(sys.argv[2])
    elif c == "base":
        cmd_base(sys.argv[2], "--reads" in sys.argv, "--no-getters" in sys.argv)
    else:
        sys.exit(__doc__)
