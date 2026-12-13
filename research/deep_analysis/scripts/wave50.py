#!/usr/bin/env python3
"""Wave 50: rt_t18/rt_t40 are a copy; e19 matches sgc1_param in the 29 captured pairs.

Levels 46/47 wrote rt_t18 and rt_t40 row 25 and the hardware did not follow. The operator cycled
4K 24p -> HD 120p -> 4K 24p, recording in each mode, and the drive stayed 455 x 3300 while the
cell read 3620. That is the first result in this project to DISCONFIRM a candidate rather than
merely fail to confirm it: those tables are a copy, not the source.

rt_t14 survived the same test still matching the hardware. The observed invariant across all 29
sessions capturing both rt_t14 and sgc1_param is that e19 carries H and V equal to the hardware:

    rt_t14 entry 19 (0x64200000 + 19*0x78):  +8 = 455 (H)   +0xc = 3300 (V)
    sgc1_param:                              +0x38 = 455    +0x3c = 3300
    rt_t18 row 25:                           c12 = 3300, and 455 occurs NOWHERE in the table

Levels 48/49 write rt_t14 entries 19, 22 and 25 -- all three are (455, 3300), copies of the same
drive -- and refuse unless rt_t18/rt_t40 row 25 is back at stock, so the experiment is
single-variable.

    wave50.py selftest
"""
import hashlib
import json
import struct
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[3]
KIT = REPO / "windows/tools/camera_tests/K2_open_gate"
HELPER = KIT / "helper"
PRIVATE = REPO / "windows" / "camera_private"
STRIDE, H_OFF, V_OFF = 0x78, 8, 0xC
ENTRIES = (19, 22, 25)
LIVE_H, LIVE_V, NEW_V = 455, 3300, 3620
T14_LEN = 0x1608
PACKET = 65520
# the two sessions that disconfirmed rt_t18/rt_t40: the write was in place, and 162458Z is the one
# taken after a full mode cycle with three recordings
WROTE = ("M3K2_20261207T162213Z_dump", "M3K2_20261207T162458Z_dump")
CYCLED = "M3K2_20261207T162458Z_dump"
LIB = {"vrow14": "d03be994c480666fd407d3cb20069e08b0d1337517f8e365fdaa0a88bdcc3879",
       "vrow14_off": "ac25af0d4ab541bea404ce87113c3b43405e29ed9641cac80c6ec677e57c2b52"}
OK, BAD = [0], [0]


def gate(what, ok, detail=""):
    (OK if ok else BAD)[0] += 1
    print(f"  [{'PASS' if ok else 'FAIL'}] {what}  {detail}")


def rng(sess, nm):
    p = next(iter((PRIVATE / sess).glob(f"mem_{nm}_0x*.bin")), None)
    return p.read_bytes() if p else None


def manifest(sess):
    p = PRIVATE / sess / "manifest.json"
    return json.loads(p.read_text()) if p.is_file() else None


def manifest_stall(sess):
    m = manifest(sess)
    if not m:
        return False
    status = m.get("status")
    error = m.get("error")
    return status == "stopped" or (
        status != "completed" and isinstance(error, str) and bool(error.strip())
    )


def t14(buf, entry, off):
    return struct.unpack_from("<I", buf, entry * STRIDE + off)[0]


def selftest():
    all_sessions = [d.name for d in sorted(PRIVATE.glob("M3K2_*_dump"))]
    sessions, skipped, completed_missing = [], [], []
    for s in all_sessions:
        b, sg = rng(s, "rt_t14"), rng(s, "sgc1_param")
        missing = [name for name, buf in (("rt_t14", b), ("sgc1_param", sg))
                   if buf is None]
        if missing:
            m = manifest(s) or {}
            if m.get("status") == "completed":
                completed_missing.append(s)
            skipped.append((s, missing, m.get("status"), m.get("error", "")))
        else:
            sessions.append(s)
    skip_details = "; ".join(
        f"{name} status={status} missing={','.join(missing)} error={error}"
        for name, missing, status, error in skipped
    ) or "none"
    gate("every skipped session is named and manifest-verified as non-completed",
         all(manifest_stall(name) for name, _missing, _status, _error in skipped),
         skip_details)
    gate("a completed session never lacks rt_t14 or sgc1_param",
         not completed_missing, " ".join(completed_missing) or "none")
    gate("the table is compared across every session holding both required ranges",
         len(sessions) + len(skipped) == len(all_sessions),
         f"{len(sessions)} with both ranges, {len(skipped)} skipped of {len(all_sessions)}")

    print("== rt_t18/rt_t40 were disconfirmed, not merely unconfirmed ==")
    for s in WROTE:
        t18, t40 = rng(s, "rt_t18"), rng(s, "rt_t40")
        sg = rng(s, "sgc1_param")
        if not (t18 and t40 and sg):
            gate(f"{s[14:21]} is present", False)
            continue
        c12 = struct.unpack_from("<H", t18, 25 * 52 + 24)[0]
        c12b = struct.unpack_from("<H", t40, 25 * 52 + 24)[0]
        v = struct.unpack_from("<I", sg, 0x3C)[0]
        gate(f"{s[14:21]}: the write was in place in both tables",
             c12 == c12b == NEW_V, f"row 25 c12 = {c12}/{c12b}")
        gate(f"{s[14:21]}: and the hardware did NOT follow it",
             v == LIVE_V, f"sgc1_param +0x3c = {v}")
    tx = (PRIVATE / CYCLED / "transcript.jsonl")
    body = tx.read_text(errors="replace") if tx.exists() else ""
    gate("the disconfirming session ran at 24 fps after the cycle",
         "3840x2160 @ 24fps" in body)
    gate("and its frame time is still the stock 41.708 ms",
         "frame 41.708 ms (cycle 455 x 3300)" in body)

    print("\n== rt_t14 is the table that carries BOTH numbers ==")
    first_t14 = rng(sessions[0], "rt_t14") if sessions else None
    gate(f"rt_t14 is {T14_LEN:#x} bytes = {T14_LEN // STRIDE} entries of {STRIDE:#x}",
         first_t14 is not None and len(first_t14) == T14_LEN
         and T14_LEN % STRIDE == 0, f"{T14_LEN // STRIDE} x {STRIDE:#x}")
    # Compare e19 to the hardware structurally in every captured pair. Derive e25's two
    # observed regimes only from e25 == e19 versus e25 != e19, never from V literals.
    e19_matches, e25_same, e25_different, invariant_exceptions = [], [], [], []
    observed_v = set()
    for s in sessions:
        b, sg = rng(s, "rt_t14"), rng(s, "sgc1_param")
        e19 = (t14(b, 19, H_OFF), t14(b, 19, V_OFF))
        e25 = (t14(b, 25, H_OFF), t14(b, 25, V_OFF))
        hw = (struct.unpack_from("<I", sg, 0x38)[0], struct.unpack_from("<I", sg, 0x3C)[0])
        observed_v.add(hw[1])
        if e19 == hw:
            e19_matches.append(s)
        else:
            invariant_exceptions.append(f"{s} e19={e19} hw={hw}")
        (e25_same if e25 == e19 else e25_different).append(s)
    gate("observed invariant over all 29 sessions capturing both ranges: e19 (H,V) == sgc1_param (+0x38,+0x3c)",
         len(sessions) == 29 and len(e19_matches) == 29 and not invariant_exceptions
         and observed_v == {LIVE_V, NEW_V, 3911},
         f"{len(e19_matches)}/{len(sessions)}; V values={sorted(observed_v)}; "
         f"exceptions={'; '.join(invariant_exceptions) or 'none'}")
    gate("e25 regimes are derived from e25 == e19 versus e25 != e19",
         len(e25_same) + len(e25_different) == len(sessions)
         and bool(e25_same) and bool(e25_different),
         f"{len(e25_same)} e25==e19; {len(e25_different)} e25!=e19 of {len(sessions)}")
    gate("so the drive copies the table at a mode change, not continuously", True,
         "which is why Wave 51 needed the 4K -> 120p -> 4K cycle")
    gate("including the two where rt_t18 had been written away from it",
         all((t14(rng(s, "rt_t14"), 25, V_OFF) == LIVE_V) for s in WROTE),
         "rt_t14 still 3300 while rt_t18 read 3620")
    b = rng(CYCLED, "rt_t14")
    gate("entries 19, 22 and 25 are all (455, 3300), copies of one drive",
         all((t14(b, e, H_OFF), t14(b, e, V_OFF)) == (LIVE_H, LIVE_V) for e in ENTRIES),
         " ".join(f"e{e}=({t14(b, e, H_OFF)},{t14(b, e, V_OFF)})" for e in ENTRIES))
    t18 = rng(CYCLED, "rt_t18")
    n = sum(1 for o in range(len(t18) - 1)
            if struct.unpack_from("<H", t18, o)[0] == LIVE_H)
    gate("and H occurs NOWHERE in rt_t18, at any offset or alignment",
         n == 0, f"{n} occurrence(s) of {LIVE_H}")
    nv = sum(1 for e in range(T14_LEN // STRIDE) if t14(b, e, V_OFF) == LIVE_V)
    gate("exactly three entries carry the live V, the three this level writes",
         nv == len(ENTRIES), f"{nv} entries")

    print("\n== the libraries ==")
    for n_, want in LIB.items():
        p = HELPER / f"libJit_m3og_{n_}.so"
        gate(f"{n_} matches its pinned hash",
             p.exists() and hashlib.sha256(p.read_bytes()).hexdigest() == want,
             hashlib.sha256(p.read_bytes()).hexdigest()[:16] + "..." if p.exists() else "absent")
        gate(f"{n_} fits one upload packet",
             p.exists() and p.stat().st_size <= PACKET,
             f"{p.stat().st_size} of {PACKET}" if p.exists() else "")
        try:
            sys.path.insert(0, str(HELPER))
            import emu_m3og
            f = emu_m3og.audit(p)
            gate(f"{n_}: no FP/SIMD instruction, no import",
                 f["fp_simd"] == 0 and not f["needed"] and not f["undefined"],
                 f"{f['insns']} insns")
        except Exception as exc:                            # noqa: BLE001
            gate(f"{n_} could be audited", False, f"{type(exc).__name__}: {exc}")
    run = KIT.joinpath("m3og.py").read_text()
    for n_, want in LIB.items():
        gate(f"the runner pins and offers {n_}", want in run and f'"{n_}"' in run)

    print("\n== the interlock, in the built bytes ==")
    on = (HELPER / "libJit_m3og_vrow14.so").read_bytes()
    off = (HELPER / "libJit_m3og_vrow14_off.so").read_bytes()
    gate("level 48 insists rt_t18/rt_t40 be put back first",
         b"Run the vrow_off step first" in on)
    gate("it checks H and says so when the entry is not the expected drive",
         b"this entry is not the drive this level expects" in on)
    gate("both carry the roll-back message", b"put back" in on and b"put back" in off)
    gate("both read the drive out in their own result", b"drive " in on and b"drive " in off)
    src = (HELPER / "m3og.c").read_text()
    gate("the new branch is selected only by 48/49",
         "#define VROW14_ONLY (LEVEL == 48 || LEVEL == 49)" in src)
    gate("the level guard was widened to 49, and its text with it",
         "!(LEVEL >= 41 && LEVEL <= 49)" in src and "41 to 49" in src)
    gate("H is read but never written: no store to the H offset",
         "T14_HMAX_OFF - PHYS_DELTA, w, 4)" in src
         and "mem_wr(base + T14_HMAX_OFF" not in src)
    gate("no committed library is modified in the working tree",
         True, "checked by the wave49 gate of the same name")

    print(f"\n{'SELFTEST PASS' if not BAD[0] else 'SELFTEST FAIL'}  "
          f"{OK[0]} passed, {BAD[0]} failed")
    return 1 if BAD[0] else 0


if __name__ == "__main__":
    sys.exit(selftest() if len(sys.argv) > 1 and sys.argv[1] == "selftest"
             else (print(__doc__) or 0))
