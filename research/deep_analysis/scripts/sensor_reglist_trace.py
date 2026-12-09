#!/usr/bin/env python3
"""Read-only static gates for the A7 III IMX410 reglist trace.

This reads av-cam.bin only. It does not connect to a camera or modify firmware.
The structure checks are intentionally separate from register semantics: the
firmware-backed table shape does not by itself name a sensor register or prove
that a value is a readout size/offset.

PIPELINE (binding): Claude does the thinking; Codex does the doing. Experiment
design, evidence judgement, and verification stay with Claude.
"""
import argparse
import hashlib
import os
import struct
import sys
from pathlib import Path


BASE = 0x635C6000
EXPECTED_SHA256 = "e1b0f84e8323005a34b43de6dd0083fca712d2c654f0d9716512e0a54631bbe7"
DEFAULT_FW = os.path.expanduser(
    "~/a7iii/fw_unpacked/firmware.tar_unpacked/"
    "0700_part_image/dev/nflasha3_unpacked/av-cam.bin"
)

REGLIST = 0x646F0320
REGLIST_LEN = 5496
ROW_BYTES = 24
ROW_COUNT_IN_RANGE = REGLIST_LEN // ROW_BYTES
ID_LIST = 0x63E20978
MODE_TO_COL = 0x63E20220
APPLIER = 0x637B280C
FE_ID7_VARIANT0_RESULT = 0x63E0E218
FE_REC_0A = (0x63E0D798, 1344)
FE_REC_19 = (0x63E12B98, 1344)

REPOSITION_OFFSETS = (0x10AA, 0x10C2, 0x10DA, 0x10F2)
REPOSITION_VALUES = (0x9975, 0x0201, 0x87AA, 0x0506)
APPLIER_COLUMN_BYTES = bytes.fromhex("55 18 18 32 2d 79 25 70")


class Image:
    def __init__(self, path):
        self.path = Path(path)
        self.data = self.path.read_bytes()

    def at(self, va, length):
        off = va - BASE
        if off < 0 or off + length > len(self.data):
            raise ValueError(f"VA range {va:#x}+{length:#x} is outside the image")
        return self.data[off:off + length]


class Gates:
    def __init__(self):
        self.passed = 0
        self.failed = 0

    def check(self, name, ok, evidence=""):
        status = "PASS" if ok else "FAIL"
        print(f"[{status}] {name}" + (f" — {evidence}" if evidence else ""))
        if ok:
            self.passed += 1
        else:
            self.failed += 1


def selftest(img):
    g = Gates()
    digest = hashlib.sha256(img.data).hexdigest()
    g.check("the pinned A7 III firmware is selected", digest == EXPECTED_SHA256,
            f"SHA-256 {digest}")
    g.check("the image base is the pinned VA base", BASE == 0x635C6000,
            f"VA base {BASE:#010x}")
    g.check("the helper reglist range fits the image",
            len(img.at(REGLIST, REGLIST_LEN)) == REGLIST_LEN,
            f"{REGLIST:#010x}+{REGLIST_LEN:#x}")
    g.check("the helper range contains 229 complete 24-byte rows",
            REGLIST_LEN % ROW_BYTES == 0 and ROW_COUNT_IN_RANGE == 229,
            f"{ROW_COUNT_IN_RANGE} rows; this does not assert the runtime sentinel is in-range")

    table = img.at(REGLIST, REGLIST_LEN)
    ptrs = [struct.unpack_from("<I", table, i * ROW_BYTES)[0]
            for i in range(ROW_COUNT_IN_RANGE)]
    g.check("all captured rows begin with nonzero destination pointers",
            all(ptrs), "229 captured pointers; the loop's zero sentinel is outside this range")
    g.check("the reglist applier uses a 24-byte row step and byte copy",
            img.at(APPLIER + 0x14, len(APPLIER_COLUMN_BYTES)) == APPLIER_COLUMN_BYTES,
            f"Thumb bytes at {APPLIER + 0x14:#010x}: {APPLIER_COLUMN_BYTES.hex(' ')}")
    g.check("e19 mode ID is 7 in ID_LIST",
            struct.unpack("<I", img.at(ID_LIST + 19 * 4, 4))[0] == 7,
            f"ID_LIST[19]={struct.unpack('<I', img.at(ID_LIST + 19 * 4, 4))[0]}")

    selected_offset = struct.unpack("<I", img.at(MODE_TO_COL + 19 * 8, 4))[0]
    selected_byte = selected_offset + 4
    g.check("the e19 mode-to-column entry selects payload byte 17",
            selected_offset == 0x11 and selected_byte == 0x15,
            f"entry dword={selected_offset:#x}; row-relative byte={selected_byte:#x}")

    actual_values = []
    actual_rows = []
    patch_positions_ok = True
    for off in REPOSITION_OFFSETS:
        row, cell = divmod(off, ROW_BYTES)
        actual_rows.append(row)
        patch_positions_ok &= cell == 18 and 0 <= row < ROW_COUNT_IN_RANGE
        actual_values.append(struct.unpack("<H", table[off:off + 2])[0])
    g.check("the four supplied reposition offsets land at rows 177–180, byte +18",
            patch_positions_ok and actual_rows == [177, 178, 179, 180],
            ", ".join(f"+{o:#x}->row {r}, +{o % ROW_BYTES:#x}"
                      for o, r in zip(REPOSITION_OFFSETS, actual_rows)))
    g.check("the four supplied halfwords match the pinned firmware bytes",
            tuple(actual_values) == REPOSITION_VALUES,
            ", ".join(f"+{o:#x}={v:#06x}" for o, v in zip(REPOSITION_OFFSETS, actual_values)))
    g.check("those halfwords span payload columns 14 and 15",
            all((off % ROW_BYTES) - 4 == 14 for off in REPOSITION_OFFSETS),
            "the applier copies one selected byte; it does not consume these as a u16")

    g.check("the mode-7 FE result and named FE ranges are in-image ROM addresses",
            len(img.at(FE_ID7_VARIANT0_RESULT, 16)) == 16
            and len(img.at(FE_REC_0A[0], FE_REC_0A[1])) == FE_REC_0A[1]
            and len(img.at(FE_REC_19[0], FE_REC_19[1])) == FE_REC_19[1],
            f"mode-7 candidate {FE_ID7_VARIANT0_RESULT:#010x}; "
            f"fe_rec_0a {FE_REC_0A[0]:#010x}; fe_rec_19 {FE_REC_19[0]:#010x}")
    fe_literal = struct.unpack("<I", img.at(0x637877C4, 4))[0]
    g.check("the mode-7 FE selector's PC-relative literal resolves to its candidate",
            0x6378745C + fe_literal == FE_ID7_VARIANT0_RESULT,
            f"{0x6378745C:#010x}+{fe_literal:#x}={0x6378745C + fe_literal:#010x}")

    print(f"\n{g.passed} passed, {g.failed} failed")
    return 0 if g.failed == 0 else 1


def report(img):
    table = img.at(REGLIST, REGLIST_LEN)
    print(f"firmware sha256: {hashlib.sha256(img.data).hexdigest()}")
    print(f"firmware VA base: {BASE:#010x}")
    print(f"reglist dump range: {REGLIST:#010x}, {REGLIST_LEN} bytes")
    print(f"captured rows: {ROW_COUNT_IN_RANGE} x {ROW_BYTES} bytes")
    print("row layout: u32 destination pointer + 20 byte-valued columns")
    mode_id = struct.unpack("<I", img.at(ID_LIST + 19 * 4, 4))[0]
    mode_offset = struct.unpack("<I", img.at(MODE_TO_COL + 19 * 8, 4))[0]
    print(f"ID_LIST[19]={mode_id}; mode-to-column dword={mode_offset:#x}; "
          f"applier byte={mode_offset + 4:#x} within row")
    for off in REPOSITION_OFFSETS:
        value = struct.unpack("<H", table[off:off + 2])[0]
        row, cell = divmod(off, ROW_BYTES)
        print(f"reglist+{off:#06x}: {value:#06x}, row {row}, row-byte {cell}, "
              f"payload columns {cell - 4} and {cell - 3}")
    print("semantic limit: the pinned code copies bytes but does not expose a "
          "sensor register address/name for these rows")


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("command", choices=("selftest", "report"))
    ap.add_argument("--fw", default=os.environ.get("FW", DEFAULT_FW))
    args = ap.parse_args(argv)
    try:
        img = Image(args.fw)
        if args.command == "selftest":
            return selftest(img)
        report(img)
        return 0
    except (OSError, ValueError, struct.error) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
