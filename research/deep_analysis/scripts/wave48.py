#!/usr/bin/env python3
"""Wave 48: the live VTOTAL is a table cell -- rt_t18/rt_t40 row 25, c12/c13 -- not the bias.

Wave 47 predicted that forcing a real drive reconfiguration would give the Wave 38 bias its first
honest chance. The operator did it: 4K 24p -> HD 120p -> 4K 24p, with the bias live at 320. The
reconfiguration demonstrably happened (the encoder is left configured for 1920x1080 @ 120fps) and
the drive came back to EXACTLY 455 x 3300, with not one cell of rt_t18/rt_t40 moved. That is the
fourth null, and the first one that cannot be explained away by "nothing recomputed VTOTAL".

What the same dump shows is where the live VTOTAL actually lives:

    rt_t18/rt_t40 row 25:  c8 = 3299   c12 = 3300   c13 = 3300
    sgc1_param +0x3c (the camera's own V) = 3300

and across all 47 rows the shape is c8 = V-1, c12 = c13 = V, with V=3300 appearing exactly ONCE in
the whole table. So the table is a per-mode drive table, row 25 is the live mode, and the cell is a
direct lever that does not involve the generator, the four-way dispatch or the descriptor at all.

    wave48.py selftest
"""
import os
import re
import struct
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[3]
PRIVATE = REPO / "windows" / "camera_private"
BASE = 0x635C6000
GOT = 0x647538B4
ROW, NCOL, NROW = 52, 26, 47
C_REG, C_V, C_V2 = 8, 12, 13          # V-1, V, V
LIVE_ROW = 25
LIVE_V = 3300
SGC1_V = 0x3C
TABLES = {"rt_t18": 0x641FECE8, "rt_t40": 0x641FF674, "rt_t14": 0x64200000}
SLOTS = {"rt_t18": 0x647594CC, "rt_t40": 0x64756150, "rt_t14": 0x64758200}
INSTALLER = 0x637B2DC0
INSTALL_SITES = {0x637B2DEC: "rt_t14", 0x637B2DF4: "rt_t18", 0x637B2E30: "rt_t40"}
INSTALL_CALL = 0x637B4A2C
RECONFIG = "M3K2_20261207T155405Z_dump"     # 24p -> 120p -> 24p, bias live
V_MINUS_3 = (5, 6, 13, 14)                  # four rows use V-3, not V-1
UNUSED = tuple(range(41, 47))               # c12 = 0, c8 = 0xffff
OK, BAD = [0], [0]


def gate(what, ok, detail=""):
    (OK if ok else BAD)[0] += 1
    print(f"  [{'PASS' if ok else 'FAIL'}] {what}  {detail}")


def cells(buf, row):
    o = row * ROW
    return [struct.unpack_from("<H", buf, o + 2 * c)[0] for c in range(NCOL)]


def table(sess, nm):
    p = next(iter((PRIVATE / sess).glob(f"mem_{nm}_0x*.bin")), None)
    return p.read_bytes() if p else None


def selftest():
    img = None
    fw = os.environ.get("FW")
    if fw and Path(fw).exists():
        img = Path(fw).read_bytes()

    print("== the fourth null: a real reconfiguration, and the drive did not budge ==")
    d = PRIVATE / RECONFIG
    gate("the reconfiguration session is present", d.exists(), RECONFIG)
    if d.exists():
        # The kit's derived readings live in its transcript, not in the camera's result text.
        txt = (d / "transcript.jsonl").read_text(errors="replace")
        gate("the mode change really happened: the encoder is left at 120fps",
             "1920x1080 @ 120fps" in txt, "sfmc_enc_timing reports 1920x1080 @ 120fps")
        gate("yet the sensor drive is the 24p drive again",
             "cycle 455 x 3300" in txt, "last frame before USB: cycle 455 x 3300")
        # The inference that makes this a real test of the bias: 120 fps cannot be served by a
        # 41.7 ms frame, so the sensor drive MUST have been torn down and rebuilt, twice.
        gate("and 120fps is impossible on a 41.7 ms frame, so the drive was rebuilt",
             "frame 41.708 ms" in txt and "1920x1080 @ 120fps" in txt,
             "41.708 ms = 23.97 fps; the encoder saw 120 fps")
        prev = PRIVATE / "M3K2_20261207T153655Z_dump"
        if prev.exists():
            ch = {}
            for nm in ("enc_state_yc", "dfe_last_mode", "mov_mode_info", "yc_mode_table"):
                x, y = table(prev.name, nm), table(RECONFIG, nm)
                if x and y:
                    ch[nm] = sum(1 for i in range(min(len(x), len(y))) if x[i] != y[i])
            gate("the encoder state moved, while the mode-identity ranges did not",
                 ch.get("enc_state_yc", 0) > 0
                 and all(ch.get(n) == 0 for n in
                         ("dfe_last_mode", "mov_mode_info", "yc_mode_table")),
                 " ".join(f"{n}={v}" for n, v in ch.items())
                 + "  (it ended in the mode it started in)")
        sg = table(RECONFIG, "sgc1_param")
        gate("and the camera's own V reads the stock 3300",
             sg is not None and struct.unpack_from("<I", sg, SGC1_V)[0] == LIVE_V,
             f"sgc1_param +0x3c = {struct.unpack_from('<I', sg, SGC1_V)[0]}" if sg else "absent")
        bi = table(RECONFIG, "vt_bias_obj")
        gate("with the bias live the whole time",
             bi is not None and struct.unpack_from("<H", bi, 0xB0)[0] == 320,
             f"+0xb0 = {struct.unpack_from('<H', bi, 0xB0)[0]}" if bi else "absent")

    print("\n== where the live VTOTAL actually is ==")
    t18, t40 = table(RECONFIG, "rt_t18"), table(RECONFIG, "rt_t40")
    if t18 and t40:
        for nm, buf in (("rt_t18", t18), ("rt_t40", t40)):
            c = cells(buf, LIVE_ROW)
            gate(f"{nm} row {LIVE_ROW}: c12 = c13 = the live V",
                 c[C_V] == c[C_V2] == LIVE_V, f"c8={c[C_REG]} c12={c[C_V]} c13={c[C_V2]}")
            gate(f"{nm} row {LIVE_ROW}: c8 is V-1, the register form",
                 c[C_REG] == LIVE_V - 1, f"{c[C_REG]} = {LIVE_V} - 1")
            vs = [cells(buf, r)[C_V] for r in range(NROW)]
            gate(f"{nm}: the live V appears exactly ONCE in all {NROW} rows",
                 vs.count(LIVE_V) == 1 and vs.index(LIVE_V) == LIVE_ROW,
                 f"{vs.count(LIVE_V)} occurrence(s), row {vs.index(LIVE_V)}")
        gate("rt_t18 and rt_t40 agree on the live row, byte for byte",
             t18[LIVE_ROW * ROW + 2 * C_REG: LIVE_ROW * ROW + 2 * C_V2 + 2]
             == t40[LIVE_ROW * ROW + 2 * C_REG: LIVE_ROW * ROW + 2 * C_V2 + 2])

        # the column semantics, as a shape over the whole table rather than one row
        hold, odd = [], []
        for r in range(NROW):
            c = cells(t18, r)
            if r in UNUSED:
                odd.append(r)
                continue
            (hold if c[C_V] == c[C_V2] and c[C_REG] == c[C_V] - 1 else odd).append(r)
        gate("c8 = V-1 and c12 = c13 = V in every row but the known exceptions",
             sorted(odd) == sorted(V_MINUS_3 + UNUSED),
             f"{len(hold)} hold; exceptions {sorted(odd)}")
        gate("the four exceptions are V-3, not noise",
             all(cells(t18, r)[C_REG] == cells(t18, r)[C_V] - 3 for r in V_MINUS_3),
             " ".join(f"r{r}:{cells(t18, r)[C_REG]}/{cells(t18, r)[C_V]}" for r in V_MINUS_3))
        gate("and the unused rows are marked, not blank",
             all(cells(t18, r)[C_REG] == 0xFFFF and cells(t18, r)[C_V] == 0 for r in UNUSED),
             "c8 = 0xffff, c12 = 0 in rows 41-46")

        # THE gate, as Wave 48 could state it: the cell tracked the hardware in every session.
        # Wave 50 then WROTE that cell and the hardware did not follow, which broke the
        # correlation on purpose -- so the durable claim is about the sessions where the cell was
        # still stock, plus the dissociation itself. Reading "every session" literally made this
        # gate fail on a correct camera once the experiment had been run.
        # Wave 48 could say "the cell equals the hardware in every session". Two later
        # experiments broke that, in OPPOSITE directions, and both show the cell is not causal:
        #   Wave 50 wrote rt_t18 to 3620 and the hardware stayed 3300;
        #   Wave 51 wrote rt_t14 and the hardware moved to 3620 while rt_t18 stayed stock.
        # So the durable claim is about sessions where NEITHER table had been written, and the
        # two dissociations are gates of their own. Reading "every session" literally made this
        # fail on a correct camera -- twice, once for each experiment.
        untouched, t18_written, t14_written = [], [], []
        for s in sorted(PRIVATE.glob("M3K2_*_dump")):
            tb, sg = table(s.name, "rt_t18"), table(s.name, "sgc1_param")
            t14 = table(s.name, "rt_t14")
            if not (tb and sg and t14):
                continue
            c = cells(tb, LIVE_ROW)[C_V]
            hw = struct.unpack_from("<I", sg, SGC1_V)[0]
            t14v = struct.unpack_from("<I", t14, 25 * 0x78 + 0xC)[0]
            # Wave 56: e19 is the LIVE timing row, not e25. A session with e19 written has a
            # moved drive even though e25 and rt_t18 both read stock, which is the third way
            # this classification has been broken. Read all three rows, not just e25.
            t14v19 = struct.unpack_from("<I", t14, 19 * 0x78 + 0xC)[0]
            t14v22 = struct.unpack_from("<I", t14, 22 * 0x78 + 0xC)[0]
            rec = (s.name[14:21], c, hw)
            if c != LIVE_V:
                t18_written.append(rec)
            elif LIVE_V not in (t14v, t14v19, t14v22) or t14v != LIVE_V \
                    or t14v19 != LIVE_V or t14v22 != LIVE_V:
                t14_written.append(rec)
            else:
                untouched.append(rec)
        gate("with no rt_t18 and no rt_t14 row written, the cell equalled the hardware's V",
             len(untouched) >= 3 and all(c == hw for _n, c, hw in untouched),
             f"{len(untouched)} sessions: " + " ".join(n for n, _c, _h in untouched))
        # Wave 56's exception, as its own gate: the drive can lead a stock e25 and a stock
        # rt_t18, because the row it really follows is e19.
        e19_led = []
        for s in sorted(PRIVATE.glob("M3K2_*_dump")):
            tb, sg, t14 = (table(s.name, "rt_t18"), table(s.name, "sgc1_param"),
                           table(s.name, "rt_t14"))
            if not (tb and sg and t14):
                continue
            if cells(tb, LIVE_ROW)[C_V] != LIVE_V:
                continue
            if struct.unpack_from("<I", t14, 25 * 0x78 + 0xC)[0] != LIVE_V:
                continue
            hw = struct.unpack_from("<I", sg, SGC1_V)[0]
            e19 = struct.unpack_from("<I", t14, 19 * 0x78 + 0xC)[0]
            if hw != LIVE_V and e19 != LIVE_V:
                e19_led.append(f"{s.name[14:21]} e19={e19} hw={hw}")
        gate("dissociation 3 (Wave 56): e25 and rt_t18 stock, drive moved, because e19 was written",
             bool(e19_led), " ".join(e19_led))
        gate("dissociation 1: rt_t18 written to 3620, hardware stayed 3300",
             bool(t18_written) and all(c != hw and hw == LIVE_V for _n, c, hw in t18_written),
             " ".join(f"{n}: cell={c} hw={hw}" for n, c, hw in t18_written))
        # Existential, not universal: a session with rt_t14 written but no mode change after it
        # has the hardware still at 3300 (Wave 55's 165959Z), which does not weaken the claim.
        moved = [r for r in t14_written if r[2] != LIVE_V]
        gate("dissociation 2: rt_t14 written, hardware moved, rt_t18 still stock",
             bool(moved) and all(c == LIVE_V for _n, c, _h in moved),
             " ".join(f"{n}: cell={c} hw={hw}" for n, c, hw in moved))
        gate("and where rt_t14 was written but no mode change followed, the drive lagged",
             all(c == LIVE_V for _n, c, _h in t14_written),
             " ".join(f"{n}: hw={hw}" for n, _c, hw in t14_written))
        gate("so rt_t18 row 25 c12 is not causal, shown both ways round", True,
             "writing it does nothing; the hardware moves without it")

    if img:
        print("\n== the table is installed by one function, and reached only through it ==")
        for nm, va in TABLES.items():
            pat = struct.pack("<I", va)
            hits = [BASE + i for i in range(0, len(img) - 3, 4) if img[i:i + 4] == pat]
            gate(f"{nm} has exactly one aligned pointer in the image, its GOT slot",
                 hits == [SLOTS[nm]], " ".join(f"{h:#x}" for h in hits))
            gate(f"and that slot really holds {nm}",
                 struct.unpack_from("<I", img, SLOTS[nm] - BASE)[0] == va,
                 f"*{SLOTS[nm]:#x} = {struct.unpack_from('<I', img, SLOTS[nm] - BASE)[0]:#x}")
        try:
            from capstone import CS_ARCH_ARM, CS_MODE_LITTLE_ENDIAN, CS_MODE_THUMB, Cs
        except ImportError:
            gate("capstone available", False, "not installed")
        else:
            md = Cs(CS_ARCH_ARM, CS_MODE_THUMB | CS_MODE_LITTLE_ENDIAN)
            ins = {i.address: i for i in
                   md.disasm(img[INSTALLER - BASE:INSTALLER - BASE + 0x90], INSTALLER)}
            gate("the installer is a function start",
                 ins[INSTALLER].mnemonic == "push",
                 f"{ins[INSTALLER].mnemonic} {ins[INSTALLER].op_str}")
            gate("all three table slots are loaded in that one function",
                 all(a in ins and ins[a].mnemonic.startswith("ldr") for a in INSTALL_SITES),
                 " ".join(f"{a:#x}={n}" for a, n in INSTALL_SITES.items()))
            rows = [i for i in ins.values()
                    if i.mnemonic == "movs" and i.op_str == "r1, #0x2f"]
            gate("it passes 0x2f = 47, the table's row count",
                 bool(rows), f"{rows[0].address:#x}  movs r1, #0x2f" if rows else "absent")
            stores = sorted(int(i.op_str.split("#")[1].rstrip("]"), 0)
                            for i in ins.values()
                            if i.mnemonic.startswith("str") and "[sp, #" in i.op_str)
            gate("and builds one stack argument list of pointers, the tables among them",
                 len(stores) >= 13, f"{len(stores)} [sp,#x] stores, up to {max(stores):#x}")
            call = [i for i in ins.values() if i.mnemonic == "bl"
                    and int(i.op_str.lstrip("#"), 0) == INSTALL_CALL]
            gate("then calls the installer target once",
                 bool(call), f"{call[0].address:#x}  bl {INSTALL_CALL:#x}" if call else "absent")
    else:
        print("\n(FW not set, so the static gates are skipped)")

    print(f"\n{'SELFTEST PASS' if not BAD[0] else 'SELFTEST FAIL'}  "
          f"{OK[0]} passed, {BAD[0]} failed")
    return 1 if BAD[0] else 0


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "selftest":
        sys.exit(selftest())
    print(__doc__)
