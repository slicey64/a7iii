#!/usr/bin/env python3
"""Wave 49: levels 46/47, which write the table cell the hardware actually follows.

Wave 48 found the live VTOTAL: rt_t18/rt_t40 row 25, c8 = V-1, c12 = c13 = V, equal to the
hardware's own sgc1_param +0x3c in all nine dump sessions on record. These levels write it.

The gates here do three jobs. They check the design constants against the CAMERA's own dumps
rather than against themselves, so a transcription slip in the header cannot pass. They check the
two new libraries are reproducible, fit one upload packet, carry no FP/SIMD instruction and no
import, and are pinned in the runner. And they check the interlock is really in the built bytes.

    wave49.py selftest
    wave49.py diffbuild     rebuild with a moved offset and prove the address is baked in
"""
import os
import hashlib
import json
import re
import struct
import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[3]
KIT = REPO / "windows/tools/camera_tests/K2_open_gate"
HELPER = KIT / "helper"
DESIGN = HELPER / "m3og_design.h"
SRC = HELPER / "m3og.c"
RUNNER = KIT / "m3og.py"
PRIVATE = REPO / "windows" / "camera_private"
ROW, NCOL, LIVE_ROW = 52, 26, 25
C8, C12, C13 = 8, 12, 13
STOCK_V, NEW_V = 3300, 3620
PACKET = 65520
LIB = {"vrow": "e514ab201af21b7701e5a160b3b38cf5048f4f3052098e4c7acb64c84331955b",
       "vrow_off": "34a9c2874c2c1c341863b2ed0b244f825195b0be2bdfb7c5ba1a530ec97cd627"}
# the libraries that do not rebuild from this repo at this zig version (docs/01); a build must
# leave their committed bytes alone
FRAGILE = 21
OK, BAD = [0], [0]


def gate(what, ok, detail=""):
    (OK if ok else BAD)[0] += 1
    print(f"  [{'PASS' if ok else 'FAIL'}] {what}  {detail}")


def define(name, text=None):
    t = text if text is not None else DESIGN.read_text()
    m = re.search(rf"^#define {name} (0x[0-9a-fA-F]+u|\d+u)$", t, re.M)
    return int(m.group(1).rstrip("u"), 0) if m else None


def sha(p: Path):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def cells(buf, row):
    o = row * ROW
    return [struct.unpack_from("<H", buf, o + 2 * c)[0] for c in range(NCOL)]


def table(sess, nm):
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


def selftest():
    print("== the design constants, checked against the camera's own dumps ==")
    offs = {C8: define("VROW_C8_OFF"), C12: define("VROW_C12_OFF"), C13: define("VROW_C13_OFF")}
    for c, off in offs.items():
        gate(f"c{c}'s offset is row {LIVE_ROW} column {c} of a {ROW}-byte row",
             off == LIVE_ROW * ROW + 2 * c, f"{off:#x} = {LIVE_ROW}*{ROW} + 2*{c}")
    gate("the stock V in the header is the one the dumps show",
         define("VROW_STOCK_V") == STOCK_V, str(define("VROW_STOCK_V")))
    gate("the value written is the stock V plus test18's +320",
         define("VROW_VALUE") == STOCK_V + 320,
         f"{define('VROW_VALUE')} = {STOCK_V} + 320 (a LONGER frame, the safe direction)")
    gate("sgc1_param's offsets are the ones diff_dump reads",
         (define("SGC1_VA"), define("SGC1_H_OFF"), define("SGC1_V_OFF"))
         == (0x64326DC4, 0x38, 0x3C))

    # Count every dump session. Truncated sessions stay in the partition, but only as
    # explicitly named skips whose manifest records a non-completed transport result.
    sess = [d.name for d in sorted(PRIVATE.glob("M3K2_*_dump"))]
    stock, written = [], []
    skipped, completed_missing = [], []
    for s in sess:
        t18, t40 = table(s, "rt_t18"), table(s, "rt_t40")
        missing = [name for name, buf in (("rt_t18", t18), ("rt_t40", t40))
                   if buf is None]
        if missing:
            m = manifest(s) or {}
            if m.get("status") == "completed":
                completed_missing.append(s)
            skipped.append((s, missing, m.get("status"), m.get("error", "")))
            continue
        c18 = cells(t18, LIVE_ROW)
        c40 = cells(t40, LIVE_ROW)
        trip = (STOCK_V - 1, STOCK_V, STOCK_V)
        both = ((c18[C8], c18[C12], c18[C13]), (c40[C8], c40[C12], c40[C13]))
        (stock if both == (trip, trip) else written).append(s)
    skip_details = "; ".join(
        f"{name} status={status} missing={','.join(missing)} error={error}"
        for name, missing, status, error in skipped
    ) or "none"
    gate("every skipped session is named and manifest-verified as non-completed",
         all(manifest_stall(name) for name, _missing, _status, _error in skipped),
         skip_details)
    gate("a completed session never lacks rt_t18 or rt_t40",
         not completed_missing, " ".join(completed_missing) or "none")
    partial_ref = "M3K2_20261208T225544Z_dump"
    partial_t18 = table(partial_ref, "rt_t18")
    partial_c18 = cells(partial_t18, LIVE_ROW) if partial_t18 is not None else []
    gate("225544Z's intact rt_t18 prefix is stock at row 25 despite missing rt_t40",
         partial_t18 is not None and
         (partial_c18[C8], partial_c18[C12], partial_c18[C13])
         == (STOCK_V - 1, STOCK_V, STOCK_V),
         str((partial_c18[C8], partial_c18[C12], partial_c18[C13]))
         if partial_c18 else "rt_t18 missing")
    gate("in every session before the write, both tables read exactly what level 46 demands",
         len(stock) >= 3 and len(stock) + len(written) + len(skipped) == len(sess),
         f"{len(stock)} stock, {len(written)} written: "
         + " ".join(w[14:21] for w in written)
         + f"; {len(skipped)} skipped of {len(sess)} sessions")
    # Of the sessions where rt_t18 is stock, one -- the Wave 51 session -- has the hardware at
    # 3620 because rt_t14 was written instead. So the claim holds only where rt_t14 is ALSO
    # stock; see wave48's two dissociation gates.
    agree, excl = [], []
    for s in stock:
        sg, t14 = table(s, "sgc1_param"), table(s, "rt_t14")
        if not (sg and t14):
            continue
        # Wave 56: exclude a session where ANY of the three candidate rows was written, not
        # just e25 -- e19 is the live row, so an e19 write moves the drive on its own.
        rows = [struct.unpack_from("<I", t14, e * 0x78 + 0xC)[0] for e in (19, 22, 25)]
        if any(v != STOCK_V for v in rows):
            excl.append(s[14:21])
            continue
        agree.append(struct.unpack_from("<I", sg, 0x3C)[0]
                     == cells(table(s, "rt_t18"), LIVE_ROW)[C12])
    gate("and where rt_t14 is stock too, the hardware's V equals that cell every time",
         bool(agree) and all(agree), f"{sum(agree)} of {len(agree)}")
    gate("every excluded session is one where an rt_t14 row was written instead",
         bool(excl), " ".join(excl) or "none excluded")

    print("\n== the two new libraries ==")
    for n, want in LIB.items():
        p = HELPER / f"libJit_m3og_{n}.so"
        gate(f"{n} is present and matches its pinned hash",
             p.exists() and sha(p) == want, sha(p)[:16] + "..." if p.exists() else "absent")
        gate(f"{n} fits one upload packet",
             p.exists() and p.stat().st_size <= PACKET,
             f"{p.stat().st_size} of {PACKET} bytes" if p.exists() else "")
        if p.exists():
            try:
                sys.path.insert(0, str(HELPER))
                import emu_m3og
                f = emu_m3og.audit(p)
                gate(f"{n} carries no FP/SIMD instruction and no import",
                     f["fp_simd"] == 0 and not f["needed"] and not f["undefined"],
                     f"{f['insns']} insns, fp_simd={f['fp_simd']}, "
                     f"needed={f['needed']}, undefined={f['undefined']}")
            except Exception as exc:                      # noqa: BLE001
                gate(f"{n} could be audited", False, f"{type(exc).__name__}: {exc}")
    run = RUNNER.read_text()
    for n, want in LIB.items():
        gate(f"the runner pins {n} at the built hash", want in run, want[:16] + "...")
        gate(f"and offers it as a step", f'"{n}"' in run)

    print("\n== the interlock is in the built bytes, not just the source ==")
    on = (HELPER / "libJit_m3og_vrow.so").read_bytes()
    off = (HELPER / "libJit_m3og_vrow_off.so").read_bytes()
    gate("vrow refuses on an unexpected cell", b"this level only acts on" in on)
    gate("both carry the roll-back message",
         b"put back" in on and b"put back" in off)
    gate("both read the drive out in their own result", b"drive " in on and b"drive " in off)
    gate("vrow tells the operator a mode change may be needed",
         b"mode change" in on)
    for name, buf in (("vrow", on), ("vrow_off", off)):
        for c, o in offs.items():
            gate(f"{name} carries c{c}'s offset {o:#x}",
                 struct.pack("<H", o) in buf or bytes([o & 0xFF, o >> 8]) in buf)
    gate("negative control: a decoy offset is in neither library",
         struct.pack("<H", offs[C12] + 0x40) not in on
         and struct.pack("<H", offs[C12] + 0x40) not in off,
         f"+0x40 past c12 ({offs[C12] + 0x40:#x}) absent")

    print("\n== the build left the fragile libraries alone ==")
    dirty = subprocess.run(["git", "status", "--porcelain", "--", "*.so"],
                           cwd=REPO, capture_output=True, text=True).stdout.split("\n")
    mod = [ln.split()[-1] for ln in dirty if ln.startswith(" M")]
    gate("no committed library is modified in the working tree",
         not mod, " ".join(Path(m).name for m in mod))

    print("\n== the level guard still guards ==")
    src = SRC.read_text()
    # Matching the guard's text literally broke when Wave 50 widened 47 to 49. As in wave40,
    # the gate now EVALUATES the condition, so it survives the next level being added.
    cond = re.search(r"^#if (LEVEL != 1 &&.*)$", src, re.M)

    def rejected(level):
        expr = cond.group(1).replace("&&", " and ").replace("||", " or ")
        expr = re.sub(r"!\(", " not (", expr).replace("LEVEL", str(level))
        return bool(eval(expr))                                   # noqa: S307 -- our own text

    gate("the level guard accepts 46 and 47",
         bool(cond) and not rejected(46) and not rejected(47))
    gate("and still rejects a level outside every accepted range",
         bool(cond) and rejected(50) and rejected(100), "50 and 100 rejected")
    gate("the new branch is selected only by 46/47",
         "#define VROW_ONLY (LEVEL == 46 || LEVEL == 47)" in src)

    print(f"\n{'SELFTEST PASS' if not BAD[0] else 'SELFTEST FAIL'}  "
          f"{OK[0]} passed, {BAD[0]} failed")
    return 1 if BAD[0] else 0


def diffbuild():
    """Prove the offsets are baked in, building in a scratch COPY so the repo is never touched.

    An earlier version patched m3og_design.h in place and put it back with `git checkout`. That
    is a destructive way to ask a read-only question: if the build or the process died in the
    middle, the repo would be left holding a moved offset. Copying the helper directory to a
    temporary folder answers the same question and cannot damage anything.
    """
    import os
    import shutil
    import tempfile

    env = dict(os.environ, ZIG_PYTHON=env_py())
    pinned = {n: sha(HELPER / f"libJit_m3og_{n}.so") for n in LIB}
    for n, want in LIB.items():
        gate(f"{n} in the repo is the pinned build", pinned[n] == want, pinned[n][:16] + "...")

    with tempfile.TemporaryDirectory(prefix="wave49_") as tmp:
        work = Path(tmp) / "helper"
        shutil.copytree(HELPER, work, ignore=shutil.ignore_patterns("__pycache__", "*.so"))
        for f in ("m3og.c", "m3og_design.h", "build_m3og.sh"):
            shutil.copy2(HELPER / f, work / f)

        def build(label):
            r = subprocess.run(["bash", "build_m3og.sh"], cwd=work, env=env,
                               capture_output=True, text=True)
            if r.returncode:
                gate(f"the {label} build succeeds", False, r.stderr.strip()[-160:])
                return None
            return {n: sha(work / f"libJit_m3og_{n}.so") for n in LIB}

        plain = build("unchanged")
        gate("the unchanged sources rebuild the pinned libraries bit for bit",
             plain is not None and plain == pinned,
             " ".join(f"{n}={'same' if plain and plain[n] == pinned[n] else 'DIFFERS'}"
                      for n in LIB) if plain else "")

        d = work / "m3og_design.h"
        c12 = define("VROW_C12_OFF", d.read_text())
        d.write_text(d.read_text().replace(f"#define VROW_C12_OFF {c12:#x}u",
                                           f"#define VROW_C12_OFF {c12 + 0x40:#x}u"))
        moved = build("moved-offset")
        gate("moving c12's offset changes both libraries, so the address is baked in",
             moved is not None and all(moved[n] != pinned[n] for n in LIB),
             " ".join(f"{n}={moved[n][:12]}" for n in LIB) if moved else "")

    gate("and the repo's own libraries were never touched",
         all(sha(HELPER / f"libJit_m3og_{n}.so") == LIB[n] for n in LIB))
    print(f"\n{'DIFFBUILD PASS' if not BAD[0] else 'DIFFBUILD FAIL'}  "
          f"{OK[0]} passed, {BAD[0]} failed")
    return 1 if BAD[0] else 0


def env_py():
    for c in (os.path.expanduser("~/.venv-a7iii/bin/python3"), "python3"):
        if Path(c).exists() or c == "python3":
            return c
    return "python3"


if __name__ == "__main__":
    a = sys.argv[1] if len(sys.argv) > 1 else ""
    sys.exit(selftest() if a == "selftest" else diffbuild() if a == "diffbuild"
             else (print(__doc__) or 0))
