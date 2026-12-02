#!/usr/bin/env python3
"""Who references a PC-relative target, and at what struct offsets.

Wave 5 could not find the owner of the `SET_HSMOVIE_REC_TIME[%s]` / `CheckSetHSmovieRecTime`
strings because the mapped string-xref list cannot see PC-relative references, which is how this
image addresses all data (see FINDINGS "Wave 9"). This tool closes that gap: it resolves
`ldr rD,[pc,#imm]` + `add rD,pc` pairs per function and reports, for a chosen target address,
every function that forms it and every load/store offset applied to the register that holds it.

Usage ($FW = verified av-cam.bin):
    python picxref.py owners 0x63f8d2c2          # who references this address (e.g. a string)
    python picxref.py base 0x645ff774            # who forms this base, and at which offsets
    python picxref.py base 0x645ff774 --reads    # only loads (consumers), not stores
"""
import sys, json, os, struct, bisect
from collections import defaultdict

BASE = 0x635C6000
R = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")


def load():
    fw = os.environ.get("FW")
    if not fw or not os.path.exists(fw):
        sys.exit("set $FW to the verified av-cam.bin")
    return open(fw, "rb").read()


def hx(v):
    return "0x%08x" % v


def funcs_index():
    fl = json.load(open(os.path.join(R, "functions.json")))
    starts = sorted(int(f["va"], 16) for f in fl)
    byva = {int(f["va"], 16): f for f in fl}
    return fl, starts, byva


def analyse(img, f, want=None):
    """Resolve PC-relative targets in one function; report offsets applied to the holding reg.

    Returns list of dicts: {target, add_site, accesses:[{op,width,offset,site}]}.
    """
    from capstone import Cs, CS_ARCH_ARM, CS_MODE_THUMB, CS_MODE_LITTLE_ENDIAN
    from capstone.arm import ARM_OP_MEM, ARM_OP_REG
    md = Cs(CS_ARCH_ARM, CS_MODE_THUMB | CS_MODE_LITTLE_ENDIAN)
    md.detail = True
    va, sz = int(f["va"], 16), min(f.get("size") or 0, 8192)
    off = va - BASE
    if sz <= 0 or off < 0 or off + sz > len(img):
        return []
    pend, holds, out = {}, {}, []
    WIDTH = {"b": 1, "h": 2}
    for x in md.disasm(img[off:off + sz], va):
        m, ops = x.mnemonic.lower(), x.operands
        # Invalidate every register this instruction writes BEFORE interpreting it. Without this,
        # a tracked base survives its own redefinition (e.g. `ldr r2,[r0,#0x2c]` after r2 held the
        # PIC base) and later `[r2,#imm]` accesses are misattributed to that base. Wave 14 caught
        # exactly this at 0x63be243a; it is the same stale-fact bug that invalidated wave 11's N1.
        try:
            written = {md.reg_name(r) for r in x.regs_access()[1]}
        except Exception:
            written = set()
        keep = None
        if m.startswith("add") and ops and any(
                o.type == ARM_OP_REG and md.reg_name(o.reg) == "pc" for o in ops):
            keep = md.reg_name(ops[0].reg)          # the add-pc that establishes a base
        elif m in ("mov", "mov.w") and len(ops) == 2 and ops[1].type == ARM_OP_REG \
                and md.reg_name(ops[1].reg) in holds:
            keep = md.reg_name(ops[0].reg)          # a copy that propagates a base
        elif m.startswith("add") and len(ops) == 3 and ops[1].type == ARM_OP_REG \
                and md.reg_name(ops[1].reg) in holds:
            keep = md.reg_name(ops[0].reg)          # base + displacement into another register
        elif m.startswith("ldr") and len(ops) > 1 and ops[1].type == ARM_OP_MEM \
                and md.reg_name(ops[1].mem.base) == "pc":
            keep = md.reg_name(ops[0].reg)          # the literal load feeding an add-pc
        for w in written - ({keep} if keep else set()):
            holds.pop(w, None)
            pend.pop(w, None)
        # a call clobbers the AAPCS caller-saved registers
        if m.startswith(("bl", "blx")):
            for w in ("r0", "r1", "r2", "r3", "r12", "ip"):
                holds.pop(w, None)
                pend.pop(w, None)
        if m.startswith("ldr") and len(ops) > 1 and ops[1].type == ARM_OP_MEM \
                and md.reg_name(ops[1].mem.base) == "pc":
            t = ((x.address + 4) & ~3) + ops[1].mem.disp
            o2 = t - BASE
            if 0 <= o2 <= len(img) - 4:
                pend[md.reg_name(ops[0].reg)] = struct.unpack_from("<I", img, o2)[0]
            continue
        if m.startswith("add") and ops and len(ops) >= 2 \
                and any(o.type == ARM_OP_REG and md.reg_name(o.reg) == "pc" for o in ops):
            rd = md.reg_name(ops[0].reg)
            if rd in pend:
                tgt = (pend.pop(rd) + x.address + 4) & 0xFFFFFFFF
                rec = {"target": tgt, "add_site": x.address, "accesses": []}
                out.append(rec)
                holds[rd] = rec
            continue
        # a copy of the holding register keeps tracking it
        if m in ("mov", "mov.w") and len(ops) == 2 and ops[1].type == ARM_OP_REG:
            s, dst = md.reg_name(ops[1].reg), md.reg_name(ops[0].reg)
            if s in holds:
                holds[dst] = holds[s]
            continue
        if (m.startswith("ldr") or m.startswith("str")) and len(ops) > 1 \
                and ops[1].type == ARM_OP_MEM:
            b = md.reg_name(ops[1].mem.base)
            if b in holds:
                w = 4
                for k, v in WIDTH.items():
                    if m.startswith(("ldr" + k, "str" + k)):
                        w = v
                holds[b]["accesses"].append(
                    {"op": m, "width": w, "offset": ops[1].mem.disp, "site": x.address})
            # an add of the holding reg into another reg propagates with a displacement
        if m.startswith("add") and len(ops) == 3 and ops[1].type == ARM_OP_REG:
            s = md.reg_name(ops[1].reg)
            if s in holds:
                holds[md.reg_name(ops[0].reg)] = holds[s]
    return [r for r in out if want is None or r["target"] == want]


def cmd_owners(val):
    img = load()
    fl, starts, byva = funcs_index()
    v = int(val, 0)
    hits = []
    for f in fl:
        for r in analyse(img, f, want=v):
            hits.append((int(f["va"], 16), r["add_site"]))
    print(f"target {hx(v)}: referenced by {len(hits)} site(s)")
    for fn, site in hits:
        f = byva[fn]
        print(f"  function {hx(fn)} (size {f.get('size')}, name {f.get('name')}) at {hx(site)}")
        if f.get("summary"):
            print(f"      {f['summary']}")


def cmd_base(val, reads_only=False):
    img = load()
    fl, starts, byva = funcs_index()
    v = int(val, 0)
    rows = []
    for f in fl:
        for r in analyse(img, f, want=v):
            acc = [a for a in r["accesses"]
                   if not reads_only or a["op"].startswith("ldr")]
            if acc or not reads_only:
                rows.append((int(f["va"], 16), r["add_site"], acc))
    print(f"base {hx(v)}: formed in {len(rows)} function instance(s)"
          f"{' (loads only)' if reads_only else ''}\n")
    off_use = defaultdict(list)
    for fn, site, acc in rows:
        f = byva[fn]
        if acc:
            print(f"  {hx(fn)} name={f.get('name')} summary={(f.get('summary') or '')[:60]}")
        for a in acc:
            kind = "read " if a["op"].startswith("ldr") else "write"
            print(f"      {kind} w{a['width']} +{hex(a['offset'])}  at {hx(a['site'])}  ({a['op']})")
            off_use[a["offset"]].append((kind.strip(), hx(fn)))
    print("\noffset summary (offset -> readers/writers):")
    for o in sorted(off_use):
        ks = off_use[o]
        rd = sum(1 for k, _ in ks if k == "read")
        wr = len(ks) - rd
        print(f"  +{hex(o):>8}  reads {rd}  writes {wr}   {sorted({f for _, f in ks})[:6]}")


if __name__ == "__main__":
    if len(sys.argv) < 3:
        sys.exit(__doc__)
    c, a = sys.argv[1], sys.argv[2]
    if c == "owners":
        cmd_owners(a)
    elif c == "base":
        cmd_base(a, "--reads" in sys.argv)
    else:
        sys.exit(__doc__)
