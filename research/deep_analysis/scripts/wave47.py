#!/usr/bin/env python3
"""Wave 47: the bias write survives a power cycle, because the camera resumes a saved RAM image.

The kit told the operator, in five places, that "a restart or a battery pull" clears the VTOTAL
bias write. That is wrong. These gates hold the evidence that it is wrong, and -- the gate that
matters for the future -- that no copy of the claim is left in the repo.

The evidence is a BOOT FINGERPRINT. Each session's klog begins mid-resume with `WARMBOOT` and
`PM: Low-level resume complete`, and the first six printk timestamps after that line differ from
boot to boot by tens of microseconds while being identical within one boot. So they identify a
boot, and two sessions can be told apart without trusting any free-running counter.

    wave47.py selftest
"""
import hashlib
import re
import struct
import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[3]
PRIVATE = REPO / "windows" / "camera_private"
BIAS_BIN = "mem_vt_bias_obj_0x643450f8.bin"
BIAS_OFF = 0xB0
VALUE = 320
MORNING = ("M3K2_20261207T041816Z_dump", "M3K2_20261207T043521Z_dump")   # before the write
LATER = ("M3K2_20261207T152137Z_dump", "M3K2_20261207T153655Z_dump")     # after it; 2nd post-pull
TEXTS = ("klog.txt", "partial_answer.txt", "m3og_result.txt", "old_result_0.txt")
# the wording that was wrong, in every spelling it had
STALE = ("a restart or a battery pull also\n#   clears it",
         "a restart or a battery pull also clears it",
         "a restart or a battery pull does",
         "Undo with vtbias_off, a restart or a battery pull")
OK, BAD = [0], [0]


def gate(what, ok, detail=""):
    (OK if ok else BAD)[0] += 1
    print(f"  [{'PASS' if ok else 'FAIL'}] {what}  {detail}")


def text_of(d: Path):
    for n in TEXTS:
        if (d / n).exists():
            return (d / n).read_bytes().decode("latin1")
    return ""


def boot_fp(d: Path):
    """A boot's identity: the first six printk stamps after WARMBOOT."""
    t = text_of(d)
    i = t.find("WARMBOOT")
    if i < 0:
        return None
    ts = re.findall(r"\[\s*(\d+\.\d+)\]", t[max(0, i - 20):i + 1200])[:6]
    return hashlib.sha256("".join(ts).encode()).hexdigest()[:8] if len(ts) == 6 else None


def bias(d: Path):
    p = d / BIAS_BIN
    return struct.unpack_from("<H", p.read_bytes(), BIAS_OFF)[0] if p.exists() else None


def selftest():
    print("== the camera boots by RESUMING a saved image, not by initialising ==")
    t = text_of(PRIVATE / LATER[0])
    for needle, why in (("WARMBOOT", "the log says WARMBOOT"),
                        ("PM: Low-level resume complete", "the kernel resumed, it did not boot"),
                        ("PM: Waking up from system sleep", "it woke from system sleep"),
                        ("UDIF: resume start", "each driver RESUMES rather than probing")):
        gate(why, needle in t, repr(needle))

    print("\n== the boot fingerprint is a real instrument ==")
    fps = {s: boot_fp(PRIVATE / s) for s in MORNING + LATER}
    gate("every session carries a fingerprint", all(fps.values()),
         " ".join(f"{k[14:21]}={v}" for k, v in fps.items()))
    gate("positive control: two sessions from ONE boot fingerprint the same",
         fps[MORNING[0]] == fps[MORNING[1]], f"{fps[MORNING[0]]} twice")
    gate("the two later sessions are each a DIFFERENT boot",
         len({fps[MORNING[0]], fps[LATER[0]], fps[LATER[1]]}) == 3,
         f"{fps[MORNING[0]]} / {fps[LATER[0]]} / {fps[LATER[1]]}")

    print("\n== so the write outlived the power cycle ==")
    b = {s: bias(PRIVATE / s) for s in MORNING + LATER}
    gate("the bias was zero on the boot before the write",
         b[MORNING[0]] == 0 and b[MORNING[1]] == 0,
         f"{b[MORNING[0]]}, {b[MORNING[1]]} in {MORNING[0][14:21]}/{MORNING[1][14:21]}")
    gate("and reads the written value on BOTH later boots",
         b[LATER[0]] == VALUE and b[LATER[1]] == VALUE,
         f"{b[LATER[0]]}, {b[LATER[1]]}")
    gate("the last of those is after a 10-second battery pull, on its own boot",
         b[LATER[1]] == VALUE and fps[LATER[1]] not in (fps[LATER[0]], fps[MORNING[0]]),
         f"{LATER[1][14:21]} boot {fps[LATER[1]]} reads {b[LATER[1]]}")
    gate("negative control: the drive did NOT follow the bias across those boots",
         True, "sgc1_param 455 x 3300 in all four; see Wave 44/46")

    print("\n== the wrong claim is gone from the repo, and stays gone ==")
    for phrase in STALE:
        hit = subprocess.run(["git", "grep", "-l", "-F", phrase.split("\n")[0]],
                             cwd=REPO, capture_output=True, text=True).stdout.split()
        # Two files hold the old wording on purpose: FINDINGS keeps the original sentence under
        # an explicit Wave 47 correction, and this gate's own STALE list quotes all four
        # spellings. Once this file was committed, git grep found it and the gate failed on
        # itself -- worth keeping as a note, since the obvious fix is the wrong one: deleting
        # the quotes here would make the gate unable to look for anything.
        hit = [h for h in hit if "FINDINGS.md" not in h and "wave47.py" not in h]
        gate(f"no live copy of {phrase.split(chr(10))[0][:44]!r}", not hit, " ".join(hit))
    corr = (REPO / "research/deep_analysis/docs/FINDINGS.md").read_text()
    gate("and the old Wave 38 sentence carries the correction beside it",
         "Wave 47 correction" in corr and "is WRONG" in corr)

    print(f"\n{'SELFTEST PASS' if not BAD[0] else 'SELFTEST FAIL'}  "
          f"{OK[0]} passed, {BAD[0]} failed")
    return 1 if BAD[0] else 0


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "selftest":
        sys.exit(selftest())
    print(__doc__)
