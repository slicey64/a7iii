#!/usr/bin/env python3
"""Find the producer of a fixed-size record: sized copies, and field accesses by offset range.

Built for Wave 17 P3. The 10-bit depth byte the codec reads is `McAvcYcData+0x36` in a record
the copy-out helper `0x63c48faa` memcpy's out of `this+0x70`, where `this = P+8` and
`P = *(sfmc_enc_timing+0x10)`. `P` is not a PC-relative global -- it is `r4+0xa78` inside a
larger constructed object -- so `picxref.py` (which needs a resolvable base) and `litmap.py`
cannot reach it at all, and an offset-only store scan over 112,059 functions returns noise.

Two bounded, high-signal queries instead:

    copies <size>    every call to a known copy/fill routine with that exact byte count,
                     with the source and destination expressions recovered locally.
                     The record is 0xd0 bytes, so its bulk producer -- if it has one -- is
                     in this set. 0xd0 is a specific enough size to keep the set small.

    fields <lo> <hi> every load/store whose displacement falls in [lo,hi), restricted to a
                     --range of function VAs, reporting the base register. For the record
                     region this is `0x70..0x140` on a `this`-derived base inside the class
                     cluster. Use it to enumerate candidates, then slice each base with
                     ptrslice.py; this tool deliberately does NOT claim a base alias.

    rows <base> <stride>
                     a per-field map of an array indexed as `base + stride*i`. Needed because
                     the populator of 0x64356e58 forms the row pointer with
                     `mla rD,#0x3c,index,base` and then RE-BASES it (`add.w r3,r2,#0x30`;
                     `strh r0,[r3,#4]` is really row+0x34), so grepping for `[r2,#...]` sees
                     only part of the row and would support a false negative on any field.
                     This follows the row pointer through `mla`, `mov`, `add/sub rD,rS,#imm`
                     and stack spills, and reports every access by row offset.

Both decode along `trace_cfg_lite` spans from `functions.json` starts, per the project rule
that whole-image and windowed sweeps desynchronise (FINDINGS "Tooling").

What this tool does NOT do, stated so no negative is over-read: it tracks register provenance
only within one function (literal/PIC/MOVW-MOVT/`mov`/`add rD,rS,#imm`/stack spill of those).
A base or size arriving as an argument, through a global, or via an indirect call is reported
as unresolved, never as absent. `copies` only knows the copy routines in COPY_FNS.

Usage ($FW = verified av-cam.bin):
    python recscan.py selftest
    python recscan.py copies 0xd0
    python recscan.py fields 0x70 0x140 --range 0x63c48000 0x63c4a000
"""
import sys, os, json, struct, argparse
from collections import defaultdict

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from picxref import (BASE, WIDTH, CALLER_SAVED, CAP, load, hx, md_thumb,
                     funcs_index, stem)

# Copy / fill routines established by earlier waves, each with its argument shape.
# 0x63ad2a58: memcpy(dst=r0, src=r1, n=r2) -- Wave 2 identified it; Wave 8's correction
#             established that 0x63ad5840 is a *string* copy, so it is not listed here.
# 0x63ad313c: memset(dst=r0, c=r1, n=r2)   -- the fill called at 0x63c49b42.
COPY_FNS = {
    0x63ad2a58: ("memcpy", "r0", "r1", "r2"),
    0x63ad313c: ("memset", "r0", None, "r2"),
}


def spans_of(f, img, mv, md_lite, all_anchors):
    from structural_map import trace_cfg_lite, CODE_END
    va, sz = int(f["va"], 16), min(f.get("size") or 0, CAP)
    if sz <= 0 or va - BASE < 0 or va - BASE + sz > len(img):
        return va, []
    _, _, _, _, _, sp = trace_cfg_lite(md_lite, img, mv, va,
                                       min(CODE_END, va + sz), all_anchors)
    return va, sorted(sp or [(va, min(CODE_END, va + sz))])


class Vals:
    """Per-function register facts: integer constants and base expressions.

    `const[r]`  -> an integer known at this point.
    `expr[r]`   -> (text, root_reg, disp): a symbolic base plus accumulated displacement,
                   where root_reg is the entry register the expression is rooted in (or None
                   for a resolved absolute address).
    Order per instruction mirrors picxref's: read pre-state, compute the new binding from the
    pre-state, invalidate everything written, then apply. That ordering is what removed the
    read-hiding bug class in picxref (Wave 15 R2), so it is reused rather than reinvented.
    """

    def __init__(self):
        self.const, self.expr, self.spill, self.idx = {}, {}, {}, {}

    def kill(self, regs):
        for r in regs:
            self.const.pop(r, None)
            self.expr.pop(r, None)
            self.idx.pop(r, None)


def scan_function(img, mv, f, md, md_lite, all_anchors, on_access=None, on_call=None,
                  on_store_value=None):
    va, spans = spans_of(f, img, mv, md_lite, all_anchors)
    if not spans:
        return
    span_end = va + min(f.get("size") or 0, CAP)
    from capstone.arm import ARM_OP_MEM, ARM_OP_REG, ARM_OP_IMM
    v = Vals()
    # entry state: the AAPCS argument registers are symbolic roots
    for r in ("r0", "r1", "r2", "r3"):
        v.expr[r] = (r + "@entry", r, 0)
    seen = set()
    for b0, b1 in spans:
        for x in md.disasm(mv[b0 - BASE:b1 - BASE], b0):
            if x.address in seen:
                continue
            seen.add(x.address)
            m, ops = x.mnemonic.lower(), x.operands
            st = stem(m)
            try:
                written = {md.reg_name(r) for r in x.regs_access()[1]}
            except Exception:
                written = set()

            # --- 1. accesses, against the pre-instruction state ---
            if on_access and (st.startswith("ldr") or st.startswith("str")) \
                    and len(ops) > 1 and ops[1].type == ARM_OP_MEM:
                b = md.reg_name(ops[1].mem.base)
                if not ops[1].mem.index:
                    base = v.expr.get(b)
                    on_access(va, x, m, WIDTH.get(st, 4), b,
                              ops[1].mem.disp, base)
                else:
                    # [rB, rI] where rI is a tracked multiple of the array stride is a
                    # row access at offset 0, not an unknown offset. The populator of
                    # 0x64356e58 writes the row's valid flag exactly this way
                    # (0x63955d0c: strb r0,[r3,r1], r1 = index*0x3c).
                    eb = v.expr.get(b)
                    ri = md.reg_name(ops[1].mem.index)
                    k = v.idx.get(ri)
                    if eb and eb[1] is None and k:
                        on_access(va, x, m, WIDTH.get(st, 4), b, ops[1].mem.disp,
                                  (f"{eb[0]}+{k:#x}*i", None, eb[2]))

            # --- 2. new binding from the pre-state ---
            nc = ne = nx = nret = None
            if st in ("mov", "movs", "movw") and len(ops) == 2:
                rd = md.reg_name(ops[0].reg)
                if ops[1].type == ARM_OP_IMM:
                    nc = (rd, ops[1].imm)
                elif ops[1].type == ARM_OP_REG:
                    s = md.reg_name(ops[1].reg)
                    if s in v.const:
                        nc = (rd, v.const[s])
                    elif s in v.expr:
                        ne = (rd, v.expr[s])
            elif st == "movt" and len(ops) == 2 and ops[1].type == ARM_OP_IMM:
                rd = md.reg_name(ops[0].reg)
                if rd in v.const:
                    nc = (rd, (v.const[rd] & 0xFFFF) | (ops[1].imm << 16))
            elif st.startswith("ldr") and len(ops) > 1 and ops[1].type == ARM_OP_MEM \
                    and md.reg_name(ops[1].mem.base) == "pc":
                t = ((x.address + 4) & ~3) + ops[1].mem.disp
                o = t - BASE
                if 0 <= o <= len(img) - 4:
                    nc = (md.reg_name(ops[0].reg), struct.unpack_from("<I", img, o)[0])
            elif st.startswith("add") and ops and len(ops) >= 2 \
                    and any(o.type == ARM_OP_REG and md.reg_name(o.reg) == "pc" for o in ops):
                rd = md.reg_name(ops[0].reg)
                if rd in v.const:
                    ne = (rd, (hx((v.const[rd] + x.address + 4) & 0xFFFFFFFF), None, 0))
            elif st in ("mul", "muls") and len(ops) in (2, 3):
                # `muls r1, r5, r1` with one side a constant k: r1 is now an unknown
                # index scaled by k. Tracked so `adds r2,base,r1` and `[base,r1]`
                # resolve to row accesses.
                rd = md.reg_name(ops[0].reg)
                regs = [md.reg_name(o.reg) for o in ops if o.type == ARM_OP_REG]
                ks = [v.const[r] for r in regs if r in v.const]
                if ks:
                    nx = (rd, ks[0])
            elif st in ("mla", "mls") and len(ops) == 4:
                # mla rD, rA, rB, rC  ->  rC + rA*rB. The populator of 0x64356e58 uses
                # `mla r2, #0x3c, index, base` to form &row[index]; without this the row
                # pointer is lost and every field write through it disappears.
                rd = md.reg_name(ops[0].reg)
                ra, rb, rc = (md.reg_name(ops[i].reg) for i in (1, 2, 3))
                acc = v.expr.get(rc)
                k = v.const.get(ra, v.const.get(rb))
                if acc and acc[1] is None and k and st == "mla":
                    ne = (rd, (f"{acc[0]}+{k:#x}*i", None, acc[2]))
            elif st in ("add", "adds") and len(ops) == 3 \
                    and ops[1].type == ARM_OP_REG and ops[2].type == ARM_OP_REG:
                # absolute base + stride-scaled index -> a row pointer
                rd = md.reg_name(ops[0].reg)
                ra, rb = md.reg_name(ops[1].reg), md.reg_name(ops[2].reg)
                for p, q in ((ra, rb), (rb, ra)):
                    ep, kq = v.expr.get(p), v.idx.get(q)
                    if ep and ep[1] is None and kq:
                        ne = (rd, (f"{ep[0]}+{kq:#x}*i", None, ep[2]))
                        break
            elif st in ("add", "adds", "sub", "subs") and len(ops) == 3 \
                    and ops[1].type == ARM_OP_REG and ops[2].type == ARM_OP_IMM:
                rd, s = md.reg_name(ops[0].reg), md.reg_name(ops[1].reg)
                sign = -1 if st.startswith("sub") else 1
                if s == "sp":
                    ne = (rd, ("sp", "sp", sign * ops[2].imm))
                elif s in v.expr:
                    t, root, d = v.expr[s]
                    ne = (rd, (t, root, d + sign * ops[2].imm))
                elif s in v.const:
                    nc = (rd, v.const[s] + sign * ops[2].imm)
            elif st in ("add", "adds", "sub", "subs") and len(ops) == 2 \
                    and ops[1].type == ARM_OP_IMM:
                rd = md.reg_name(ops[0].reg)
                sign = -1 if st.startswith("sub") else 1
                if rd in v.expr:
                    t, root, d = v.expr[rd]
                    ne = (rd, (t, root, d + sign * ops[1].imm))
                elif rd in v.const:
                    nc = (rd, v.const[rd] + sign * ops[1].imm)
            elif st.startswith("ldr") and len(ops) > 1 and ops[1].type == ARM_OP_MEM:
                # a field load becomes its own symbolic root: *(base+disp)
                rd = md.reg_name(ops[0].reg)
                b = md.reg_name(ops[1].mem.base)
                if b == "sp" and ops[1].mem.disp in v.spill:
                    ne = (rd, v.spill[ops[1].mem.disp])
                elif not ops[1].mem.index and b in v.expr:
                    t, _, d = v.expr[b]
                    # root "MEM", not None: a value loaded from memory is NOT a known
                    # absolute address. Marking it None made every field load look like a
                    # resolved address, which turned `stores --off 0x18` into 1,819 rows of
                    # noise and would have let an `mla` on a memory-rooted base be read as
                    # an access to this array.
                    ne = (rd, (f"*({t}+{d + ops[1].mem.disp:#x})", "MEM", 0))
            # stack spill of a tracked expression, so `str rX,[sp,#n]` survives a reload
            if st.startswith("str") and len(ops) > 1 and ops[1].type == ARM_OP_MEM \
                    and md.reg_name(ops[1].mem.base) == "sp" and not ops[1].mem.index \
                    and ops[0].type == ARM_OP_REG:
                s = md.reg_name(ops[0].reg)
                if s in v.expr:
                    v.spill[ops[1].mem.disp] = v.expr[s]
            # a resolved absolute address used as the STORED VALUE. picxref only ever sees a
            # resolved address used as a base, so `str <blob_base>, [desc,#0x18]` -- how a
            # descriptor gets told where its data lives -- is invisible to it.
            if on_store_value and st.startswith("str") and len(ops) > 1 \
                    and ops[0].type == ARM_OP_REG and ops[1].type == ARM_OP_MEM:
                sv = v.expr.get(md.reg_name(ops[0].reg))
                if sv and sv[1] is None:
                    on_store_value(va, x, m, sv, md.reg_name(ops[1].mem.base),
                                   None if ops[1].mem.index else ops[1].mem.disp,
                                   v.expr.get(md.reg_name(ops[1].mem.base)))

            # --- 3. invalidate ---
            v.kill(written)
            if st.startswith(("bl", "blx")):
                if on_call and ops and ops[0].type == ARM_OP_IMM:
                    on_call(va, x, ops[0].imm, v)
                v.kill(CALLER_SAVED)
                # A returned pointer is a base too. VDF::...::changeSSYCData gets the YC
                # record from `bl 0x63ca6390` and writes its comp byte through it; with no
                # root for r0 after a call, that whole function was invisible to `pair`,
                # and a sweep that misses a record's writer cannot support a negative about
                # a neighbouring field. Rooted per callee so distinct getters stay distinct.
                if ops and ops[0].type == ARM_OP_IMM:
                    nret = ("r0", (f"ret({hx(ops[0].imm)})", "RET", 0))
                else:
                    nret = None
            elif st in ("b", "b.w") and on_call and ops and ops[0].type == ARM_OP_IMM \
                    and not (va <= ops[0].imm < span_end):
                # A tail call is a call, but a `b.w` to an address inside this function's
                # own extent is a local jump. Reporting those as calls (the first version
                # did) buries the one real escape in seven false ones -- the same
                # over-broad reading that made picxref's thunk scan return 3,330 hits.
                on_call(va, x, ops[0].imm, v, tail=True)

            # --- 4. apply ---
            if ne:
                v.expr[ne[0]] = ne[1]
            if nc:
                v.const[nc[0]] = nc[1]
            if nx:
                v.idx[nx[0]] = nx[1]
            if nret:
                v.expr[nret[0]] = nret[1]


def show(e):
    if e is None:
        return "?"
    t, root, d = e
    return t if d == 0 else f"{t}{d:+#x}"


def iter_funcs(rng=None):
    from capstone import Cs, CS_ARCH_ARM, CS_MODE_THUMB, CS_MODE_LITTLE_ENDIAN
    img = load()
    md = md_thumb()
    md_lite = Cs(CS_ARCH_ARM, CS_MODE_THUMB | CS_MODE_LITTLE_ENDIAN)
    md_lite.detail = False
    fl, byva, dropped = funcs_index()
    mv = memoryview(img)
    all_anchors = set(byva)
    if rng:
        fl = [f for f in fl if rng[0] <= int(f["va"], 16) < rng[1]]
    return img, mv, md, md_lite, fl, byva, dropped, all_anchors


def cmd_copies(size, rng=None, quiet=False):
    img, mv, md, md_lite, fl, byva, dropped, anchors = iter_funcs(rng)
    hits = []

    def on_call(fva, x, target, v, tail=False):
        spec = COPY_FNS.get(target)
        if not spec:
            return
        name, dreg, sreg, nreg = spec
        if v.const.get(nreg) != size:
            return
        hits.append({"func": fva, "site": x.address, "callee": target, "name": name,
                     "dst": show(v.expr.get(dreg)), "src": show(v.expr.get(sreg)) if sreg else "-",
                     "tail": tail})

    for f in fl:
        scan_function(img, mv, f, md, md_lite, anchors, on_call=on_call)
    if not quiet:
        names = ", ".join(f"{hx(k)} {v[0]}" for k, v in COPY_FNS.items())
        print(f"calls to [{names}] with n == {size:#x}: {len(hits)}\n")
        for h in sorted(hits, key=lambda r: r["site"]):
            fn = byva.get(h["func"], {})
            print(f"  {hx(h['site'])} in {hx(h['func'])} "
                  f"({h['name']}{'  [tail]' if h['tail'] else ''}, "
                  f"name={fn.get('name')})")
            print(f"      dst = {h['dst']}")
            print(f"      src = {h['src']}")
    return hits


def cmd_fields(lo, hi, rng=None, quiet=False):
    img, mv, md, md_lite, fl, byva, dropped, anchors = iter_funcs(rng)
    hits = []

    def on_access(fva, x, m, width, breg, disp, base):
        if breg == "sp" or not (lo <= disp < hi):
            return
        hits.append({"func": fva, "site": x.address, "op": m, "width": width,
                     "base": breg, "disp": disp, "expr": show(base)})

    for f in fl:
        scan_function(img, mv, f, md, md_lite, anchors, on_access=on_access)
    if not quiet:
        print(f"non-sp accesses with displacement in [{lo:#x},{hi:#x}): {len(hits)}"
              f"{'' if not rng else f' in {hx(rng[0])}..{hx(rng[1])}'}\n")
        byfn = defaultdict(list)
        for h in hits:
            byfn[h["func"]].append(h)
        for fva in sorted(byfn):
            fn = byva.get(fva, {})
            print(f"  {hx(fva)} (size {fn.get('size')}, name {fn.get('name')})")
            for h in sorted(byfn[fva], key=lambda r: r["site"]):
                kind = "read " if h["op"].startswith("ldr") else "write"
                print(f"      {kind} w{h['width']} +{h['disp']:#x}  at {hx(h['site'])}"
                      f"  ({h['op']} [{h['base']}])  base={h['expr']}")
    return hits


def cmd_rows(base, stride, rng=None, quiet=False):
    """Per-row-offset access map for an array addressed as base + stride*i."""
    img, mv, md, md_lite, fl, byva, dropped, anchors = iter_funcs(rng)
    want = f"{hx(base)}+{stride:#x}*i"
    hits, calls = [], []

    def on_access(fva, x, m, width, breg, disp, b):
        if b is None or b[0] != want:
            return
        hits.append({"func": fva, "site": x.address, "op": m, "width": width,
                     "off": b[2] + disp})

    def on_call(fva, x, target, v, tail=False):
        # A row pointer handed to a callee escapes this scan: the callee can write any
        # byte of the row, including ones no direct access touches. 0x63d8cdb8 copies a
        # whole 0x3c row into its r1, so a call like that would fill the row completely.
        # Report every such escape so no "never touched" byte is read as a negative.
        for r in ("r0", "r1", "r2", "r3"):
            e = v.expr.get(r)
            if e and e[0] == want:
                calls.append({"func": fva, "site": x.address, "callee": target,
                              "reg": r, "disp": e[2], "tail": tail})

    for f in fl:
        scan_function(img, mv, f, md, md_lite, anchors,
                      on_access=on_access, on_call=on_call)
    if not quiet:
        fns = sorted({h["func"] for h in hits})
        print(f"array {hx(base)} stride {stride:#x}: {len(hits)} access(es) "
              f"in {len(fns)} function(s) {[hx(f) for f in fns]}\n")
        cover = {}
        for h in sorted(hits, key=lambda r: (r["off"], r["site"])):
            kind = "read " if h["op"].startswith("ldr") else "write"
            print(f"  +{h['off']:#05x} {kind} w{h['width']}  at {hx(h['site'])}"
                  f"  in {hx(h['func'])}  ({h['op']})")
            for b in range(h["off"], h["off"] + h["width"]):
                cover.setdefault(b, set()).add(kind.strip())
        print(f"\nrow pointer passed to a call ({len(calls)} site(s)) -- the callee may "
              f"write any byte, so these bound every negative below:")
        for c in sorted(calls, key=lambda r: r["site"]):
            print(f"  {hx(c['site'])} in {hx(c['func'])}: {c['reg']} = row+{c['disp']:#x}"
                  f"  ->  {hx(c['callee'])}{'  [tail]' if c['tail'] else ''}")
        print(f"\nbyte coverage over [0,{stride:#x}):")
        miss = [b for b in range(stride) if b not in cover]
        wr = sorted(b for b, k in cover.items() if "write" in k)
        print(f"  written bytes : {[hex(b) for b in wr]}")
        print(f"  never touched : {[hex(b) for b in miss if b < stride]}")
    return hits, calls


def cmd_stores(off=None, rng=None, quiet=False, value=None):
    """Sites where a resolved absolute address is STORED into an object field.

    This is how a descriptor learns where its data is: `0x63d8d204` reads a blob base from
    `desc+0x18`, and nothing in picxref's model can see that assignment, because picxref only
    tracks a resolved address while it is used as a BASE. Filter by destination offset
    (`--off 0x18`) or by the stored value (`--value 0x64356e58`).
    """
    img, mv, md, md_lite, fl, byva, dropped, anchors = iter_funcs(rng)
    hits = []

    def on_store_value(fva, x, m, sv, breg, disp, dexpr):
        if off is not None and disp != off:
            return
        if value is not None and sv[0] != hx(value):
            return
        hits.append({"func": fva, "site": x.address, "op": m, "val": show(sv),
                     "dreg": breg, "disp": disp, "dexpr": show(dexpr)})

    for f in fl:
        scan_function(img, mv, f, md, md_lite, anchors, on_store_value=on_store_value)
    if not quiet:
        sel = "" if off is None else f" at destination offset {off:#x}"
        print(f"resolved-address stores{sel}: {len(hits)}\n")
        for h in sorted(hits, key=lambda r: r["site"]):
            fn = byva.get(h["func"], {})
            d = "?" if h["disp"] is None else f"{h['disp']:#x}"
            print(f"  {hx(h['site'])} in {hx(h['func'])} (name {fn.get('name')})")
            print(f"      {h['val']}  ->  [{h['dexpr']} ({h['dreg']}) +{d}]  ({h['op']})")
    return hits


def cmd_pair(oa, ob, rng=None, quiet=False, exact=False):
    """Bases where BOTH offsets are accessed -- a shape test for one record type.

    Wave 2 ran the offset-only version of this (105 functions with `strb [reg,#0x36]`,
    39 also storing at `+0x2f`) and correctly refused to draw a conclusion, because an
    offset with no base identity proves nothing. With base expressions tracked, requiring
    both offsets on the SAME base is a usable signature for a McAvcYcData-shaped record:
    the codec reads comp at +0x2f and depth at +0x36 of one 0x3c-byte row.

    Bases are per-function symbolic roots, so this does not claim two functions' `r0@entry`
    are the same object. It answers a narrower question: does any single base in this image
    carry both fields, and if so is the +0x36 one ever written.
    """
    img, mv, md, md_lite, fl, byva, dropped, anchors = iter_funcs(rng)
    per = defaultdict(lambda: defaultdict(list))

    def on_access(fva, x, m, width, breg, disp, b):
        if b is None:
            return
        key = (fva, b[0])
        lo, hi = b[2] + disp, b[2] + disp + width
        for o in (oa, ob):
            # default: any access OVERLAPPING the byte counts, because a word store at
            # +0x34 clobbers +0x36 just as surely as a byte store at +0x36 -- that is the
            # test a clobber negative needs. --exact instead requires a width-1 access at
            # exactly the offset, which is the record-SHAPE test: the codec reads comp and
            # depth with two `ldrb`, so a same-shaped record does the same.
            if (lo == o and width == 1) if exact else (lo <= o < hi):
                per[key][o].append((x.address, m, width))

    for f in fl:
        scan_function(img, mv, f, md, md_lite, anchors, on_access=on_access)
    both = {k: v for k, v in per.items() if oa in v and ob in v}
    if not quiet:
        print(f"bases touching BOTH +{oa:#x} and +{ob:#x}: {len(both)} "
              f"(of {len(per)} touching either)\n")
        for (fva, expr), v in sorted(both.items()):
            fn = byva.get(fva, {})
            print(f"  {hx(fva)} base={expr} (name {fn.get('name')})")
            for o in (oa, ob):
                for site, m, w in v[o]:
                    kind = "read " if m.startswith("ldr") else "write"
                    print(f"      +{o:#05x} {kind} w{w} at {hx(site)} ({m})")
        nwrite = sum(1 for v in both.values()
                     if any(not m.startswith("ldr") for _, m, _ in v[ob]))
        print(f"\nof those, bases with a WRITE at +{ob:#x}: {nwrite}")
    return both


def cmd_selftest():
    """Known-answer gates, each hand-disassembled from the image in this session.

    Gate 1/2 pin the copy-out helper the whole P3 question hangs on; gate 3 pins the memset
    that zeroes the record; gate 4 is a negative control on an absurd size; gate 5 checks that
    an argument-rooted base is reported symbolically rather than silently resolved.
    """
    fails = []

    def gate(name, ok, detail=""):
        print(f"  [{'PASS' if ok else 'FAIL'}] {name}{'  ' + detail if detail else ''}")
        if not ok:
            fails.append(name)

    print("recscan selftest")
    # Hand-verified bytes:
    #   0x63c48fbc  d0 22        movs r2, #0xd0
    #   0x63c48fbe  03 f1 70 01  add.w r1, r3, #0x70     ; r3 = r0@entry (mov r3,r0 @0x63c48fb0)
    #   0x63c48fc2  89 f6 4a ed  blx  #0x63ad2a58        ; memcpy(dst=r1@entry, src=this+0x70)
    cp = cmd_copies(0xD0, rng=(0x63C48000, 0x63C4A000), quiet=True)
    c1 = [h for h in cp if h["site"] == 0x63C48FC2]
    gate("0x63c48fc2 is a 0xd0 memcpy", len(c1) == 1, str(len(c1)))
    if c1:
        gate("its src is this+0x70 (r0@entry+0x70)", c1[0]["src"] == "r0@entry+0x70",
             c1[0]["src"])
        gate("its dst is the r1 argument", c1[0]["dst"] == "r1@entry", c1[0]["dst"])
    else:
        fails.append("src/dst of 0x63c48fc2")
    #   0x63c49b1a  04 f1 70 00  add.w r0, r4, #0x70     ; r4 = r0@entry
    #   0x63c49b3e  d0 22        movs r2, #0xd0
    #   0x63c49b42  89 f6 fc ea  blx  #0x63ad313c        ; memset(this+0x70, 0, 0xd0)
    c2 = [h for h in cp if h["site"] == 0x63C49B42]
    gate("0x63c49b42 is a 0xd0 memset of this+0x70",
         len(c2) == 1 and c2[0]["dst"] == "r0@entry+0x70",
         c2[0]["dst"] if c2 else "absent")
    # negative control: no copy in the image uses this size
    gate("negative: no 0x7f3d1-byte copy exists", cmd_copies(0x7F3D1, quiet=True) == [])
    # field scan must find the two gate reads of the copy-out helper, on an entry-rooted base
    fs = cmd_fields(0x70, 0x141, rng=(0x63C48FAA, 0x63C48FD0), quiet=True)
    g70 = [h for h in fs if h["site"] == 0x63C48FAA]
    gb0 = [h for h in fs if h["site"] == 0x63C48FB4]
    gate("field scan finds the +0x70 gate read (w1) on r0@entry",
         len(g70) == 1 and g70[0]["width"] == 1 and g70[0]["expr"] == "r0@entry",
         str(g70))
    gate("field scan finds the +0xb0 gate read (w1) on r0@entry",
         len(gb0) == 1 and gb0[0]["width"] == 1 and gb0[0]["expr"] == "r0@entry",
         str(gb0))
    # row tracking through `mla` and a re-base. Hand-verified bytes in 0x63955c24:
    #   0x63955e9c  df f8 44 24  ldr.w r2,[pc,#0x444]  ; pool 0x639562e4 = 0x00a00fb2
    #   0x63955ea2  7a 44        add r2, pc            ; 0xa00fb2 + 0x63955ea6 = 0x64356e58
    #   0x63955ea4  00 fb 05 22  mla r2, r0, r5, r2    ; r0 = 0x3c  -> &row[r5]
    #   0x63955ea8  82 f8 2f 30  strb.w r3, [r2, #0x2f]
    # and the re-base this gate exists to catch:
    #   0x63955ef6  02 f1 30 03  add.w r3, r2, #0x30
    #   0x63955efa  98 80        strh  r0, [r3, #4]    ; row+0x34, NOT r3+4
    rw, rc = cmd_rows(0x64356E58, 0x3C, rng=(0x63955C24, 0x63955C25), quiet=True)
    gate("row write +0x2f found at 0x63955ea8 (w1)",
         any(h["site"] == 0x63955EA8 and h["off"] == 0x2F and h["width"] == 1
             for h in rw))
    gate("re-based row write +0x34 found at 0x63955efa (w2)",
         any(h["site"] == 0x63955EFA and h["off"] == 0x34 and h["width"] == 2
             for h in rw),
         "the add.w r3,r2,#0x30 re-base")
    # the muls/adds and register-indexed forms the same populator uses for the low fields:
    #   0x63955d04  3c 21  movs r1, #0x3c
    #   0x63955d06  69 43  muls r1, r5, r1         ; r1 = index*0x3c
    #   0x63955d08  7b 44  add  r3, pc             ; r3 = 0x64356e58
    #   0x63955d0a  5a 18  adds r2, r3, r1         ; r2 = &row[index]
    #   0x63955d0c  58 54  strb r0, [r3, r1]       ; row+0x0, the valid flag
    #   0x63955d20  d3 60  str  r3, [r2, #0xc]     ; row+0xc
    gate("register-indexed row write +0x0 found at 0x63955d0c (w1)",
         any(h["site"] == 0x63955D0C and h["off"] == 0 and h["width"] == 1
             for h in rw),
         "strb r0,[r3,r1]")
    gate("muls/adds row write +0xc found at 0x63955d20 (w4)",
         any(h["site"] == 0x63955D20 and h["off"] == 0xC and h["width"] == 4
             for h in rw),
         "adds r2,r3,r1 then str [r2,#0xc]")
    gate("negative: stride 0x3d finds nothing (the stride is load-bearing)",
         cmd_rows(0x64356E58, 0x3D, rng=(0x63955C24, 0x63955C25), quiet=True)[0] == [])
    # `pair` positive control: the codec sink itself reads both fields off one base.
    #   0x63689904  91 f8 2f 30  ldrb.w r3, [r1, #0x2f]
    #   0x63689918  91 f8 36 30  ldrb.w r3, [r1, #0x36]
    # call-return roots. Hand-verified in VDF::VdfInputCmdUpdateYuvPin::changeSSYCData:
    #   0x63739a78  bl     #0x63ca6390        ; payload(acc, id 0) -> the YC record
    #   0x63739a7e  mov    r4, r0
    #   0x63739aa6  strb.w r3, [r4, #0x2f]    ; the comp byte
    cs = cmd_fields(0x2F, 0x30, rng=(0x63739A58, 0x63739A59), quiet=True)
    gate("call-return base: 0x63739aa6 writes +0x2f on ret(0x63ca6390)",
         any(h["site"] == 0x63739AA6 and h["expr"] == "ret(0x63ca6390)" for h in cs),
         str([(hx(h["site"]), h["expr"]) for h in cs]))
    gate("negative: changeSSYCData writes nothing at +0x36",
         cmd_fields(0x36, 0x37, rng=(0x63739A58, 0x63739A59), quiet=True) == [])
    pb = cmd_pair(0x2F, 0x36, rng=(0x636898D0, 0x636898D1), quiet=True)
    k = [v for (fv, e), v in pb.items() if fv == 0x636898D0 and e == "r1@entry"]
    gate("pair control: codec 0x636898d0 reads +0x2f and +0x36 on r1@entry",
         len(k) == 1
         and any(s == 0x63689904 for s, _, _ in k[0][0x2F])
         and any(s == 0x63689918 for s, _, _ in k[0][0x36]),
         str(k))

    print(f"\n{'SELFTEST PASS' if not fails else 'SELFTEST FAIL: ' + ', '.join(fails)}")
    return 1 if fails else 0


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("selftest")
    c = sub.add_parser("copies")
    c.add_argument("size")
    c.add_argument("--range", nargs=2, default=None)
    g = sub.add_parser("fields")
    g.add_argument("lo")
    g.add_argument("hi")
    g.add_argument("--range", nargs=2, default=None)
    w = sub.add_parser("rows")
    w.add_argument("base")
    w.add_argument("stride")
    w.add_argument("--range", nargs=2, default=None)
    sv = sub.add_parser("stores")
    sv.add_argument("--off", default=None)
    sv.add_argument("--value", default=None)
    sv.add_argument("--range", nargs=2, default=None)
    pr = sub.add_parser("pair")
    pr.add_argument("offa")
    pr.add_argument("offb")
    pr.add_argument("--range", nargs=2, default=None)
    pr.add_argument("--exact", action="store_true")
    a = ap.parse_args()
    rng = tuple(int(x, 0) for x in a.range) if getattr(a, "range", None) else None
    if a.cmd == "selftest":
        sys.exit(cmd_selftest())
    elif a.cmd == "copies":
        cmd_copies(int(a.size, 0), rng)
    elif a.cmd == "fields":
        cmd_fields(int(a.lo, 0), int(a.hi, 0), rng)
    elif a.cmd == "rows":
        cmd_rows(int(a.base, 0), int(a.stride, 0), rng)
    elif a.cmd == "stores":
        cmd_stores(int(a.off, 0) if a.off else None, rng,
                   value=int(a.value, 0) if a.value else None)
    elif a.cmd == "pair":
        cmd_pair(int(a.offa, 0), int(a.offb, 0), rng, exact=a.exact)


if __name__ == "__main__":
    main()
