#!/usr/bin/env python3
"""Diff every extracted range of two kit dump sessions.

The point of this tool is the noise floor. Two independent dumps of a stock camera
(M3K2_20261207T041816Z_dump and M3K2_20261207T043521Z_dump) agree byte for byte in 49 of their
52 ranges; only three vary on their own:

    sync_stamps      free-running timestamps
    cam_core_state   31 of 15616 bytes
    image_page       live pixel data

So outside those three, ANY difference is signal, not drift. In particular rt_t18, rt_t40 and
vt_bias_obj are perfectly stable between sessions, which is what makes a VTOTAL change readable.

Differences inside rt_t18/rt_t40 are reported by `rt_table.py` as (row, column) of the 47 x 52
mode table those ranges hold, because a byte offset on its own is not interpretable: the ten
offsets Wave 39 called "the VTOTAL slots" are one column (c2) of ten rows, and the live drive V
is a different column (c12/c13) of a different row.

    diff_dump.py <before-session> <after-session>
    diff_dump.py --selftest        check the tool against the two known stock dumps
"""
import re
import struct
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import rt_table  # noqa: E402  -- same directory

# Wave 56 added `staging`: it differs by a handful of scattered single bytes between dumps
# whenever the drive has run, at repeating offsets, in pairs with nothing else in common. It
# was being reported as signal in every diff. It is identical between the two reference stock
# dumps only because no drive activity separates them.
VOLATILE = ("sync_stamps", "cam_core_state", "image_page", "staging")
# deep_analysis FINDINGS Wave 55. enc_state_yc is not stock-comparable: it is all zero in the
# three dumps taken before the camera had configured an encoder (including the stock reference)
# and differs from stock by 37 to 41 bytes in the ten taken after, regardless of any write. A
# --diff against stock therefore reports it as "signal" in every post-recording session, which it
# is not. It is reported separately, with the reason, and it still shows real changes against
# another post-recording session. Its +0x58 word is a buffer POINTER, so it alone proves nothing.
ENCODER_STATE = ("enc_state_yc",)
# The live drive geometry, where m3og itself reads it: sgc1_param +0x38 and +0x3c, the two
# 32-bit words the kit prints as "cycle H x V". This is the measurement that matters most --
# it is the hardware's own H and V, independent of the rt_t18/rt_t40 mode tables -- so it is
# printed every run whether it moved or not.
SGC1_H, SGC1_V = 0x38, 0x3C
VTOTAL_SLOTS = (0x1A4, 0x1D8, 0x20C, 0x240, 0x274, 0x2A8, 0x2DC, 0x310, 0x378, 0x5B4)
REPO = Path(__file__).resolve().parents[1]
PRIVATE = REPO / "windows" / "camera_private"
STOCK_A, STOCK_B = "M3K2_20261207T041816Z_dump", "M3K2_20261207T043521Z_dump"


def label(name):
    """mem_rt_t18_0x641fece8.bin -> ('rt_t18', 0x641fece8)"""
    core = name[4:-4]
    va = core.rsplit("_0x", 1)
    return (va[0], int(va[1], 16)) if len(va) == 2 else (core, None)


def compare(a: Path, b: Path):
    rows = []
    for p in sorted(a.glob("mem_*.bin")):
        q = b / p.name
        if not q.exists():
            rows.append((label(p.name)[0], None, None, "only in the first session"))
            continue
        x, y = p.read_bytes(), q.read_bytes()
        nm, va = label(p.name)
        if len(x) != len(y):
            rows.append((nm, va, None, f"different lengths {len(x)} vs {len(y)}"))
            continue
        d = [i for i in range(len(x)) if x[i] != y[i]]
        if d:
            rows.append((nm, va, d, f"{len(d)} of {len(x)} bytes differ"))
    return rows


def main(argv):
    if argv and argv[0] == "--selftest":
        a, b = PRIVATE / STOCK_A, PRIVATE / STOCK_B
        if not (a.exists() and b.exists()):
            print("the two reference stock dumps are not both present")
            return 2
        rows = compare(a, b)
        names = sorted(r[0] for r in rows)
        # Was an equality against the whole volatile set. `staging` only moves when the drive
        # has run, and nothing separates the two reference dumps, so the durable claim is that
        # everything which differs is volatile -- and that at least the original three do.
        ok = set(names) <= set(VOLATILE) and len(names) >= 3
        print(f"  [{'PASS' if ok else 'FAIL'}] two stock dumps differ only in volatile "
              f"ranges, and in at least three of them  got {names}")
        stable = [n for n in ("rt_t18", "rt_t40", "vt_bias_obj") if n not in names]
        ok2 = len(stable) == 3
        print(f"  [{'PASS' if ok2 else 'FAIL'}] rt_t18, rt_t40 and vt_bias_obj are stable "
              f"between stock dumps  {stable}")
        ok3 = rt_table.selftest(quiet=True) == 0
        good = ok and ok2 and ok3
        print("\n" + ("SELFTEST PASS" if good else "SELFTEST FAIL"))
        return 0 if good else 1

    if len(argv) != 2:
        print(__doc__)
        return 2
    a, b = Path(argv[0]), Path(argv[1])
    for d in (a, b):
        if not d.exists():
            print(f"not found: {d}")
            return 2
    if a.resolve() == b.resolve():
        print(f"both arguments are the same session ({a.name}).")
        print("There is nothing to compare: take a dump AFTER the write and the recording.")
        return 2
    print(f"before : {a.name}\nafter  : {b.name}\n")
    rows = compare(a, b)
    real = [r for r in rows if r[0] not in VOLATILE + ENCODER_STATE]
    drift = [r for r in rows if r[0] in VOLATILE]
    encs = [r for r in rows if r[0] in ENCODER_STATE]

    if not real:
        print("NO CHANGE in any range outside the three that vary on their own.")
        print("Given the measured noise floor, the write had no effect any dump range can see.")
    else:
        print(f"{len(real)} range(s) changed outside the known-volatile set — this is signal:\n")
        for nm, va, d, why in real:
            print(f"  {nm} ({va:#010x})" if va else f"  {nm}")
            print(f"    {why}")
            if d:
                for off in d[:12]:
                    print(f"      +0x{off:04x}")
    if encs:
        print("\ndepends on whether an encoder was configured since boot, NOT on any write:")
        for nm, _va, d, why in encs:
            print(f"  {nm:<18} {why}")
            if nm == "enc_state_yc" and d and set(o & ~3 for o in d) == {0x58}:
                print("    all of it is in the +0x58 buffer POINTER -- this is not signal.")
            elif nm == "enc_state_yc":
                print("    Wave 55: all-zero before the first recording of a boot, ~38 bytes")
                print("    different after. Compare two post-recording sessions, not stock.")
    if drift:
        print("\nranges that vary on their own (expected, not signal):")
        for nm, _va, _d, why in drift:
            print(f"  {nm:<18} {why}")

    # Wave 55: a restart rebuilds rt_t14 from firmware, silently undoing a table write, and it
    # cost a whole run to notice. The uptime makes it visible: if it FELL, the camera rebooted.
    print("\ndid the camera restart between these two dumps? (Wave 55)")
    ups = []
    for s_ in (a, b):
        k = s_ / "klog.txt"
        st = re.findall(r"\[\s*(\d+\.\d+)\]", k.read_text(errors="replace")) if k.exists() else []
        ups.append(float(st[-1]) if st else None)
    if None in ups:
        # Wave 56: when a dump stalls it loses its klog, which is exactly when a null result
        # most needs checking. refresh_state +0x14/+0x48 are an (n, n+1) pair that climbs with
        # drive activity inside a boot and resets at boot, and they survive a stall.
        acts = []
        for s_ in (a, b):
            q = next(iter(s_.glob("mem_refresh_state_0x*.bin")), None)
            raw = q.read_bytes() if q else None
            acts.append(struct.unpack_from("<H", raw, 0x14)[0]
                        if raw and len(raw) >= 0x4A else None)
        if None in acts:
            print("  cannot tell: no klog.txt with timestamps, and no refresh_state either.")
        elif acts[1] < acts[0]:
            print(f"  PROBABLY YES -- no klog, but the refresh_state counter FELL "
                  f"{acts[0]} -> {acts[1]}.")
            print("  That marks a boot, so any TABLE write before it was rebuilt away.")
            print("  (16-bit, so a wrap would look the same; check the values are not near 65535.)")
        else:
            print(f"  PROBABLY NO -- no klog, but the refresh_state counter rose "
                  f"{acts[0]} -> {acts[1]} (+{acts[1] - acts[0]}), so same boot.")
            print(f"  The drive also ran between the dumps, by {acts[1] - acts[0]} counts, so a")
            print("  null result here is a real null and not an unlatched write.")
    elif ups[1] < ups[0]:
        print(f"  YES -- uptime fell {ups[0]:.0f} s -> {ups[1]:.0f} s.")
        print("  The installer rebuilt rt_t18/rt_t40/rt_t14 at boot, so any TABLE write before")
        print("  the restart is gone. A .bss write such as the bias halfword survives.")
    else:
        print(f"  no: uptime rose {ups[0]:.0f} s -> {ups[1]:.0f} s, so this is one boot.")

    # the live drive geometry first: it is the most direct quantity any dump carries
    print("\nthe live drive geometry (sgc1_param +0x38/+0x3c, the camera's own H x V):")
    geo = []
    for s_ in (a, b):
        q = next(iter(s_.glob("mem_sgc1_param_0x*.bin")), None)
        if not q:
            print(f"  {s_.name}: sgc1_param is not in this session")
            geo.append(None)
            continue
        raw = q.read_bytes()
        hv = (struct.unpack_from("<I", raw, SGC1_H)[0], struct.unpack_from("<I", raw, SGC1_V)[0])
        geo.append(hv)
        print(f"  {s_.name}: H{hv[0]} x V{hv[1]}")
    if None not in geo:
        if geo[0] == geo[1]:
            print(f"  UNCHANGED: V is still {geo[1][1]}.")
        else:
            print(f"  CHANGED: V {geo[0][1]} -> {geo[1][1]} ({geo[1][1] - geo[0][1]:+d}), "
                  f"H {geo[0][0]} -> {geo[1][0]} ({geo[1][0] - geo[0][0]:+d}).")

    # WAS A MODE CHANGE MADE? This is the confound that cost the 2026-12-07 162213Z run: the
    # row-25 write had landed, but the operator dumped 76 s later without re-entering a mode, so
    # the drive could not have followed yet and the run could not answer the question. The kit
    # already records the encoder's geometry; printing it here makes the omission visible.
    print("\nwhat the encoder was configured for (from each session's transcript):")
    enc = []
    for s_ in (a, b):
        tx = s_ / "transcript.jsonl"
        hits = sorted(set(re.findall(r"\d+x\d+ @ \d+fps",
                                     tx.read_text(errors="replace")))) if tx.exists() else []
        enc.append(hits)
        print(f"  {s_.name}: " + (", ".join(hits) if hits else "not reported"))
    if all(enc) and enc[0] == enc[1]:
        print("  SAME in both: no mode change is evident between these two sessions.")
        print("  A write that needs a reconfiguration to take effect has not been given one yet.")
    elif all(enc):
        print("  DIFFERENT: the camera was reconfigured between these two sessions.")

    # the mode tables, by row and column, whether or not anything changed
    print("\nthe rt_t18/rt_t40 mode tables, cell by cell:")
    rt_table.diff(a, b)

    # the ten Wave 39 offsets as well, since earlier runs are recorded in those terms.
    # They are column c2 of ten rows; the live drive V is c12/c13. See rt_table.py.
    print("\nthe ten Wave 39 offsets (c2 of rows 8-15, 17, 28) for continuity with earlier runs:")
    for nm in ("rt_t18", "rt_t40"):
        pa = next(iter(a.glob(f"mem_{nm}_0x*.bin")), None)
        pb = next(iter(b.glob(f"mem_{nm}_0x*.bin")), None)
        if not (pa and pb):
            print(f"  {nm}: missing from one session")
            continue
        x, y = pa.read_bytes(), pb.read_bytes()
        bef = [struct.unpack_from("<H", x, o)[0] for o in VTOTAL_SLOTS]
        aft = [struct.unpack_from("<H", y, o)[0] for o in VTOTAL_SLOTS]
        print(f"  {nm} before {bef}")
        print(f"  {nm} after  {aft}")
        if bef != aft:
            print(f"  {nm} DELTA  {[q - p for p, q in zip(bef, aft)]}")

    for s in (a, b):
        hv = rt_table.live_frame(s)
        print(f"  {s.name}: last frame before USB "
              + (f"H{hv[0]} x V{hv[1]}" if hv else "not reported in the transcript"))
    for nm, lbl in (("vt_bias_obj", "bias halfword"),):
        pa = next(iter(a.glob(f"mem_{nm}_0x*.bin")), None)
        pb = next(iter(b.glob(f"mem_{nm}_0x*.bin")), None)
        if pa and pb:
            print(f"\n{lbl}: {struct.unpack_from('<H', pa.read_bytes(), 0xB0)[0]}"
                  f" -> {struct.unpack_from('<H', pb.read_bytes(), 0xB0)[0]}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
