"""GOT-indirect reference resolver -- addressing channel 5 (Wave 23/24).

The project's handoff documents four ways this image reaches data: inline PIC
(`ldr` literal + `add pc`), MOVW/MOVT, getter thunks and argument thunks, plus
Wave 18's accessor-return roots. Wave 23 found a fifth that every existing tool
is blind to by construction:

    ldr  rB,[pc,#a]      ; literal = pc-relative offset of a PIC base
    ldr  rO,[pc,#b]      ; literal = a large slot displacement
    add  rB,pc           ; rB = the base (very often the GOT, 0x647538b4)
    ldr  rT,[rB,rO]      ; <-- loads a POINTER out of a slot of that base

The instruction that does the work carries no target address at all: the
address is base + displacement, and the displacement arrives in a register from
a literal pool. `picmap`/`picxref`/`litmap` resolve *targets*, so they see the
base and miss the slot; `recscan` has no root for the loaded value. Hence a
vtable installed this way looks completely unreferenced -- which is exactly
what happened to the `sfmc_enc_timing` vtable `0x646a8648` (0 PIC references
while 386 comparable vtables have them).

Register-offset form is the interesting one because Thumb-2 `ldr.w rT,[rN,#imm12]`
caps at 4095 and the GOT slots in use here run past that (`0x7628`). The plain
immediate form is tracked too, for completeness.

Usage ($FW = verified av-cam.bin):
    python gotxref.py selftest
    python gotxref.py scan [--base 0x647538b4] [--limit 40]
    python gotxref.py slot 0x6475aedc          # who loads this slot
    python gotxref.py resolves 0x646a8640      # which slot holds this pointer,
                                               # and who loads that slot
"""
import argparse
import collections
import json
import os
import struct
import sys

R = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(R, "scripts"))

from capstone.arm_const import ARM_OP_MEM, ARM_OP_REG, ARM_REG_PC  # noqa: E402

from picxref import BASE, load, hx, md_thumb  # noqa: E402

GOT = 0x647538B4
CODE_END = 0x63DCE15C
CAP = 0x8000


def _funcs():
    fl = json.load(open(os.path.join(R, "functions.json")))
    return {int(f["va"], 16): f for f in fl}


def _pool(img, site, disp):
    """Value of `ldr rD,[pc,#disp]` at `site`: PC is aligned DOWN to 4."""
    addr = ((site + 4) & ~3) + disp
    o = addr - BASE
    if o < 0 or o + 4 > len(img):
        return None
    return struct.unpack_from("<I", img, o)[0]


def scan(img, md, byva, want_base=None, want_slot=None):
    """Find loads of a slot of a PIC-resolved base.

    Returns rows: (func, site, base, disp, slot, kind, value_at_slot)
    """
    rows = []
    for va in sorted(byva):
        f = byva[va]
        sz = f.get("size") or 0
        if not sz or sz > CAP:
            continue
        off = va - BASE
        if off < 0 or off + sz > len(img):
            continue

        lit = {}   # reg -> literal value loaded from a pool
        pic = {}   # reg -> resolved PIC base
        try:
            inss = list(md.disasm(img[off:off + sz], va))
        except Exception:
            continue

        for ins in inss:
            m = ins.mnemonic.split(".")[0]
            ops = ins.operands
            new_lit = new_pic = None

            # ---- (1) record the access, from the PRE-instruction state ----
            if m == "ldr" and len(ops) == 2 and ops[1].type == ARM_OP_MEM:
                mm = ops[1].mem
                if mm.base in pic and mm.base != ARM_REG_PC:
                    base = pic[mm.base]
                    disp = None
                    kind = None
                    if mm.index != 0:
                        if mm.index in lit:
                            disp, kind = lit[mm.index], "reg-offset"
                    elif mm.disp:
                        disp, kind = mm.disp, "imm-offset"
                    if disp is not None:
                        slot = (base + disp) & 0xFFFFFFFF
                        val = None
                        so = slot - BASE
                        if 0 <= so + 4 <= len(img):
                            val, = struct.unpack_from("<I", img, so)
                        if (want_base is None or base == want_base) and \
                           (want_slot is None or slot == want_slot):
                            rows.append((va, ins.address, base, disp,
                                         slot, kind, val))

            # ---- (2) compute the new binding, from the PRE-state ----
            if m == "ldr" and len(ops) == 2 and ops[1].type == ARM_OP_MEM \
                    and ops[1].mem.base == ARM_REG_PC and ops[0].type == ARM_OP_REG:
                v = _pool(img, ins.address, ops[1].mem.disp)
                if v is not None:
                    new_lit = (ops[0].reg, v)
            elif m == "add" and ops and ops[0].type == ARM_OP_REG:
                # `add rD, pc` : Thumb T2 ADD(reg) with PC as the second operand
                pcsrc = any(o.type == ARM_OP_REG and o.reg == ARM_REG_PC
                            for o in ops[1:]) or (len(ops) == 1)
                if pcsrc and ops[0].reg in lit:
                    new_pic = (ops[0].reg,
                               (lit[ops[0].reg] + ins.address + 4) & 0xFFFFFFFF)
            elif m in ("mov", "movs") and len(ops) == 2 \
                    and ops[0].type == ARM_OP_REG and ops[1].type == ARM_OP_REG:
                if ops[1].reg in pic:
                    new_pic = (ops[0].reg, pic[ops[1].reg])
                elif ops[1].reg in lit:
                    new_lit = (ops[0].reg, lit[ops[1].reg])

            # ---- (3) invalidate every written register ----
            for r in ins.regs_access()[1]:
                lit.pop(r, None)
                pic.pop(r, None)

            # ---- (4) apply ----
            if new_lit:
                lit[new_lit[0]] = new_lit[1]
            if new_pic:
                pic[new_pic[0]] = new_pic[1]

    return rows


def cmd_scan(args):
    img, md, byva = load(), md_thumb(), _funcs()
    base = int(args.base, 0) if args.base else None
    rows = scan(img, md, byva, want_base=base)
    print("slot loads through a PIC-resolved base: %d" % len(rows))
    bybase = collections.Counter(r[2] for r in rows)
    print("\ntop bases:")
    for b, n in bybase.most_common(8):
        tag = "  <== GOT" if b == GOT else ""
        print("   %s : %d load(s)%s" % (hx(b), n, tag))
    byslot = collections.Counter(r[4] for r in rows)
    print("\ndistinct slots: %d" % len(byslot))
    for slot, n in byslot.most_common(args.limit):
        val = next(r[6] for r in rows if r[4] == slot)
        print("   slot %s (base+%#x) loaded %dx -> holds %s"
              % (hx(slot), slot - GOT if slot > GOT else 0, n,
                 hx(val) if val is not None else "?"))


def cmd_slot(args):
    img, md, byva = load(), md_thumb(), _funcs()
    want = int(args.va, 0)
    rows = scan(img, md, byva, want_slot=want)
    print("loads of slot %s: %d" % (hx(want), len(rows)))
    for fv, site, b, d, slot, kind, val in rows:
        f = byva[fv]
        nm = f.get("name") or ""
        hint = (f.get("class_hints") or [""])[0]
        print("   func %s site %s  base %s + %#x  (%s)  holds %s  %s %s"
              % (hx(fv), hx(site), hx(b), d, kind,
                 hx(val) if val is not None else "?", nm, hint))


def cmd_resolves(args):
    """Which slot holds a pointer to VA, and who loads that slot."""
    img, md, byva = load(), md_thumb(), _funcs()
    want = int(args.va, 0)
    cands = []
    for d in (0, 1):
        pat = struct.pack("<I", want | d)
        o = img.find(pat)
        while o != -1:
            cands.append(BASE + o)
            o = img.find(pat, o + 1)
    print("words in the image equal to %s: %d" % (hx(want), len(cands)))
    rows = scan(img, md, byva)
    byslot = collections.defaultdict(list)
    for r in rows:
        byslot[r[4]].append(r)
    for slot in cands:
        ld = byslot.get(slot, [])
        print("\n  candidate slot %s (GOT%+#x) -- %d loader(s)"
              % (hx(slot), slot - GOT, len(ld)))
        for fv, site, b, dd, s, kind, val in ld:
            f = byva[fv]
            print("     func %s site %s base %s + %#x (%s)  %s %s"
                  % (hx(fv), hx(site), hx(b), dd, kind,
                     f.get("name") or "", (f.get("class_hints") or [""])[0]))


def cmd_selftest(args):
    img, md, byva = load(), md_thumb(), _funcs()
    print("gotxref selftest")
    gates = []

    # Gate 1-3: the hand-verified control site, disassembled in Wave 23.
    #   0x635e3c6e  ldr r3,[pc,#0x10]   ; literal 0x0116fc3e
    #   0x635e3c70  ldr r2,[pc,#0x10]   ; literal 0x00006964
    #   0x635e3c72  add r3,pc           ; 0x0116fc3e + 0x635e3c76 = 0x647538b4 (GOT)
    #   0x635e3c74  ldr r3,[r3,r2]      ; slot = GOT + 0x6964 = 0x6475a218
    rows = scan(img, md, byva, want_slot=0x6475A218)
    hit = [r for r in rows if r[1] == 0x635E3C74]
    gates.append(("control site 0x635e3c74 found", bool(hit), hit[:1]))
    gates.append(("its base resolves to the GOT 0x647538b4",
                  bool(hit) and hit[0][2] == GOT,
                  hx(hit[0][2]) if hit else None))
    gates.append(("its displacement is 0x6964 via reg-offset",
                  bool(hit) and hit[0][3] == 0x6964 and hit[0][5] == "reg-offset",
                  (hex(hit[0][3]), hit[0][5]) if hit else None))

    # Gate 4: literal-pool reader must align PC down to 4.
    v = _pool(img, 0x635E3C70, 0x10)
    gates.append(("pool read at 0x635e3c70 = 0x6964", v == 0x6964, hex(v or 0)))

    # Gate 5: negative -- an invented slot must have no loaders.
    gates.append(("negative: slot 0x6475dead has no loaders",
                  len(scan(img, md, byva, want_slot=0x6475DEAD)) == 0, None))

    # Gate 6: the GOT must be the dominant base (sanity on the whole scan).
    allrows = scan(img, md, byva)
    cnt = collections.Counter(r[2] for r in allrows)
    top = cnt.most_common(1)[0] if cnt else (None, 0)
    gates.append(("GOT is the most-loaded base", top[0] == GOT,
                  "%s x%d of %d rows" % (hx(top[0]) if top[0] else "-",
                                         top[1], len(allrows))))

    ok = True
    for name, passed, extra in gates:
        print("  [%s] %s  %s" % ("PASS" if passed else "FAIL", name,
                                 extra if extra is not None else ""))
        ok &= bool(passed)
    print("\nSELFTEST %s" % ("PASS" if ok else "FAIL"))
    return 0 if ok else 1


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("selftest")
    s = sub.add_parser("scan")
    s.add_argument("--base")
    s.add_argument("--limit", type=int, default=40)
    s = sub.add_parser("slot")
    s.add_argument("va")
    s = sub.add_parser("resolves")
    s.add_argument("va")
    a = ap.parse_args()
    return {"selftest": cmd_selftest, "scan": cmd_scan,
            "slot": cmd_slot, "resolves": cmd_resolves}[a.cmd](a)


if __name__ == "__main__":
    sys.exit(main() or 0)
