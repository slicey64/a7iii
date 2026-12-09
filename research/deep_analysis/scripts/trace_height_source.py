#!/usr/bin/env python3
"""Stage H static gates for the 4K24 channel height source.

This is a focused, read-only firmware trace. It intentionally does not create a
wave result or assert camera behavior. It gates the 4K24 row match, the three
geometry branches, the channel-record copy, and the separate yc_mode_table
record consumers.

Usage:
    FW=/path/to/av-cam.bin python3 -B research/deep_analysis/scripts/trace_height_source.py selftest
"""
from __future__ import annotations

import argparse
import hashlib
import os
import struct
import sys
from pathlib import Path

try:
    from capstone import CS_ARCH_ARM, CS_MODE_LITTLE_ENDIAN, CS_MODE_THUMB, Cs
except ImportError as exc:  # pragma: no cover - environment prerequisite
    raise SystemExit("Capstone is required for this firmware trace") from exc

BASE = 0x635C6000
EXPECTED_SHA256 = "e1b0f84e8323005a34b43de6dd0083fca712d2c654f0d9716512e0a54631bbe7"
EXPECTED_SIZE = 0x1198578
FW_DEFAULT = Path.home() / "a7iii/fw_unpacked/firmware.tar_unpacked/0700_part_image/dev/nflasha3_unpacked/av-cam.bin"

OPEN_FN = 0x639F45C4
OPEN_SIZE = 0x32A
GEOMETRY_FN = 0x639F44EC
GEOMETRY_SIZE = 0xC6
CREATE_CH = 0x63E389D8
CREATE_CH_STRIDE = 0x28
CREATE_CH_4K24 = CREATE_CH + 4 * CREATE_CH_STRIDE
ACTION_THUNK = 0x63D5E1A4
COPY_RECORD = 0x63D5895C
YC_MODE_TABLE = 0x6433A2EC
YC_MODE_GOT_SLOT = 0x64755058
GOT = 0x647538B4

GOOD = [0]
BAD = [0]


def gate(label: str, ok: bool, evidence: str = "") -> None:
    (GOOD if ok else BAD)[0] += 1
    print(f"  [{'PASS' if ok else 'FAIL'}] {label}" + (f"  {evidence}" if evidence else ""))


class Image:
    def __init__(self, path: Path):
        self.path = path
        self.data = path.read_bytes()
        self.end = BASE + len(self.data)
        self.md = Cs(CS_ARCH_ARM, CS_MODE_THUMB | CS_MODE_LITTLE_ENDIAN)
        self.md.detail = True

    def bytes(self, va: int, size: int) -> bytes:
        off = va - BASE
        if off < 0 or off + size > len(self.data):
            return b""
        return self.data[off:off + size]

    def u16(self, va: int) -> int:
        return struct.unpack("<H", self.bytes(va, 2))[0]

    def u32(self, va: int) -> int:
        return struct.unpack("<I", self.bytes(va, 4))[0]

    def insn(self, va: int):
        raw = self.bytes(va, 4)
        for ins in self.md.disasm(raw, va, count=1):
            if ins.address == va:
                return ins
        return None

    def expect(self, va: int, mnemonic: str, op_str: str | None = None) -> bool:
        ins = self.insn(va)
        if not ins or ins.mnemonic != mnemonic:
            return False
        return op_str is None or " ".join(ins.op_str.split()) == " ".join(op_str.split())

    def direct_target(self, va: int) -> int | None:
        ins = self.insn(va)
        if (not ins or not ins.operands
                or not (ins.mnemonic.startswith("b") or ins.mnemonic in ("cbz", "cbnz"))):
            return None
        op = ins.operands[-1]
        return op.imm if op.type == 2 else None  # ARM_OP_IMM


def _load_functions(path: Path) -> dict[int, dict]:
    import json
    data = json.loads(path.read_text())
    return {int(item["va"], 16): item for item in data}


def selftest(path: Path) -> int:
    img = Image(path)
    root = Path(__file__).resolve().parents[1]
    funcs_path = root / "functions.json"
    functions = _load_functions(funcs_path) if funcs_path.exists() else {}
    digest = hashlib.sha256(img.data).hexdigest()

    print("== pinned immutable image and anchored function spans ==")
    gate("av-cam.bin size and SHA-256 match the supplied pin",
         len(img.data) == EXPECTED_SIZE and digest == EXPECTED_SHA256,
         f"size={len(img.data):#x} sha256={digest}")
    gate("the action_open_command span is indexed and within the 0x10000 cap",
         OPEN_FN in functions and functions[OPEN_FN].get("size") == OPEN_SIZE
         and OPEN_SIZE <= 0x10000,
         f"span={OPEN_FN:#x}+{functions.get(OPEN_FN, {}).get('size')}")
    gate("the channel geometry helper is indexed and its anchored span is 0xc6 bytes",
         GEOMETRY_FN in functions and functions[GEOMETRY_FN].get("size") == GEOMETRY_SIZE
         and GEOMETRY_SIZE <= 0x10000,
         f"span={GEOMETRY_FN:#x}+{functions.get(GEOMETRY_FN, {}).get('size')}")

    print("\n== positive control: the matched 4K24 create_ch row ==")
    row = CREATE_CH_4K24
    values = {
        "selector@+0": img.u32(row),
        "mode@+8": img.u32(row + 8),
        "flag_A@+0xc": img.u32(row + 0xC),
        "width@+0x18": img.u16(row + 0x18),
        "height@+0x1a": img.u16(row + 0x1A),
    }
    expected = {"selector@+0": 4, "mode@+8": 5, "flag_A@+0xc": 0,
                "width@+0x18": 3840, "height@+0x1a": 2160}
    gate("create_ch row 4 has the 4K24 positive-control tuple",
         values == expected, str(values))
    gate("the open matcher compares row +0/+8/+0xc/+0x18/+0x1a to open_param +0x14/+0x20/+0x1c/+8/+0xa",
         all((img.expect(a, m, o) for a, m, o in (
             (0x639F4690, "ldr", "r1, [r6]"),
             (0x639F4692, "ldr", "r3, [r5, #0x14]"),
             (0x639F4698, "ldr", "r1, [r6, #8]"),
             (0x639F469A, "ldr", "r3, [r5, #0x20]"),
             (0x639F46A0, "ldr", "r1, [r6, #0xc]"),
             (0x639F46A2, "ldr", "r3, [r5, #0x1c]"),
             (0x639F46B0, "ldrh", "r1, [r6, #0x18]"),
             (0x639F46B2, "ldrh", "r3, [r5, #8]"),
             (0x639F46B8, "ldrh", "r1, [r6, #0x1a]"),
             (0x639F46BA, "ldrh", "r3, [r5, #0xa]")))),
         "anchored matcher at 0x639f4690–0x639f46bc")
    gate("the matched-row path calls FUN_639f44ec with open_param, row index, and stack output record",
         img.expect(0x639F46F6, "mov", "r1, r5")
         and img.expect(0x639F46F8, "mov", "r2, r8")
         and img.expect(0x639F46FA, "add", "r3, sp, #0x18")
         and img.expect(0x639F46FC, "mov", "r0, r4")
         and img.direct_target(0x639F46FE) == GEOMETRY_FN,
         "call site 0x639f46fe")
    gate("the indexed action entry is a tail-call thunk and leaves open_param in r1",
         img.expect(ACTION_THUNK, "ldr", "r0, [r0]")
         and img.direct_target(ACTION_THUNK + 2) == OPEN_FN,
         "0x63d5e1a4 loads the object through r0 then branches to action_open_command; upstream field stores are outside this thunk")
    gate("the helper maps its second/third/fourth arguments to r6/r5/r4",
         img.expect(0x639F44F2, "mov", "r6, r1")
         and img.expect(0x639F44F4, "mov", "r5, r2")
         and img.expect(0x639F44F6, "mov", "r4, r3"),
         "r6=open_param; r5=row index; r4=output record")

    print("\n== R15 positive control and geometry dispatch ==")
    gate("selector branch first chooses PATH 1/1b only for open_param+0x14 in 5..7",
         img.expect(0x639F4526, "ldr", "r3, [r6, #0x14]")
         and img.expect(0x639F4528, "subs", "r3, #5")
         and img.expect(0x639F452A, "cmp", "r3, #2")
         and img.direct_target(0x639F452C) == 0x639F4550,
         "row 4 supplies 4, so unsigned underflow takes the non-table branch")
    gate("PATH 1 flag A is read from open_param+0x1c and selects raw/doubled table height",
         img.expect(0x639F4540, "ldr", "r3, [r6, #0x1c]")
         and img.expect(0x639F4542, "cbnz", "r3, #0x639f4548")
         and img.expect(0x639F4544, "ldrh", "r3, [r2, #2]")
         and img.expect(0x639F4548, "ldrh", "r3, [r2, #2]")
         and img.expect(0x639F454A, "lsls", "r3, r3, #1")
         and values["flag_A@+0xc"] == 0,
         "4K24 open_param+0x1c = create_ch row 4 +0xc = 0")
    gate("the row-table height source is create_ch row[index]+0x1a in ROM",
         img.expect(0x639F452E, "ldr", "r3, [pc, #0x8c]")
         and img.expect(0x639F4530, "movs", "r2, #0x28")
         and img.expect(0x639F4532, "add", "r3, pc")
         and img.expect(0x639F4534, "mla", "r3, r2, r5, r3")
         and img.expect(0x639F4538, "add.w", "r2, r3, #0x18")
         and img.expect(0x639F4544, "ldrh", "r3, [r2, #2]")
         and (struct.unpack("<I", img.bytes(0x639F45BC, 4))[0] + 0x639F4536) == CREATE_CH
         and CREATE_CH_4K24 + 0x1A == 0x63E38A92
         and img.u16(0x63E38A92) == 2160,
         "if selected for another row, [r2+2] resolves to create_ch[index]+0x1a (ROM)")
    gate("PATH 2 is mode 6..9 and supplies 1920x1080 immediates",
         img.expect(0x639F4550, "ldr", "r3, [r6, #0x20]")
         and img.expect(0x639F4552, "subs", "r3, #6")
         and img.expect(0x639F4554, "cmp", "r3, #3")
         and img.direct_target(0x639F4556) == 0x639F4564
         and img.expect(0x639F4558, "mov.w", "r3, #0x780")
         and img.expect(0x639F455E, "mov.w", "r3, #0x438"),
         "mode values 6,7,8,9 take PATH 2")
    gate("4K24 mode selector 5 routes to PATH 3 and writes 0x870 at 0x639f456a",
         values["mode@+8"] == 5
         and img.expect(0x639F4550, "ldr", "r3, [r6, #0x20]")
         and img.expect(0x639F4552, "subs", "r3, #6")
         and img.expect(0x639F4554, "cmp", "r3, #3")
         and img.direct_target(0x639F4556) == 0x639F4564
         and img.expect(0x639F4564, "mov.w", "r3, #0xf00")
         and img.expect(0x639F4568, "strh", "r3, [r4]")
         and img.expect(0x639F456A, "mov.w", "r3, #0x870")
         and img.expect(0x639F456E, "strh", "r3, [r4, #2]"),
         "open_param+0x20=5; subtract-6 underflows; BHI selects 3840x2160")
    gate("the 4K height source instruction bytes are the pinned ROM immediate",
         img.bytes(0x639F456A, 4) == bytes.fromhex("4ff40763"),
         f"VA=0x639f456a PA=0x39f456a bytes={img.bytes(0x639F456A, 4).hex()}")

    print("\n== the record is copied into channel setup RAM ==")
    gate("the action copies the 16-byte stack record to its channel object",
         img.expect(0x639F4842, "add.w", "r5, r4, #0xe800")
         and img.expect(0x639F4848, "add.w", "r5, r5, #0x174")
         and img.expect(0x639F484C, "mov", "r0, r5")
         and img.direct_target(0x639F484E) == COPY_RECORD,
         "destination object = action this +0xe974")
    gate("FUN_63d5895c copies 0x10 bytes to destination+0x10",
         img.expect(COPY_RECORD, "push", "{r3, lr}")
         and img.expect(COPY_RECORD + 2, "adds", "r0, #0x10")
         and img.expect(COPY_RECORD + 4, "movs", "r2, #0x10")
         and img.direct_target(COPY_RECORD + 6) == 0x63AD2A58,
         "height halfword is copied to the runtime object at this+0xe986")
    gate("the copied channel object is passed into FUN_639db6d4",
         img.expect(0x639F4856, "mov", "r2, r5")
         and img.direct_target(0x639F4860) == 0x639DB6D4,
         "dynamic object base; the final downstream encoder read is not a fixed VA here")

    print("\n== yc_mode_table consumers and path separation ==")
    gate("the GOT slot used by the table consumers contains yc_mode_table",
         img.u32(YC_MODE_GOT_SLOT) == YC_MODE_TABLE
         and (YC_MODE_GOT_SLOT - GOT) == 0x17A4,
         f"GOT {YC_MODE_GOT_SLOT:#x} -> {img.u32(YC_MODE_GOT_SLOT):#x}")
    gate("FUN_639345d8 resolves that slot and passes table+0x8c to the record copier",
         img.expect(0x639345E2, "ldr.w", "r6, [pc, #0x9bc]")
         and img.expect(0x639345E6, "add", "r6, pc")
         and img.expect(0x63934B28, "ldr.w", "r3, [pc, #0x47c]")
         and img.expect(0x63934B2C, "ldr", "r1, [r6, r3]")
         and img.expect(0x63934B2E, "adds", "r1, #0x8c")
         and ((0x63934B28 + 4) & ~3) + 0x47C == 0x63934FA8
         and img.u32(0x63934FA8) == 0x17A4
         and (GOT + img.u32(0x63934FA8)) == YC_MODE_GOT_SLOT
         and img.direct_target(0x63934B30) == 0x63D41680,
         "CFG path has a TBB; the selected state arm passes table+0x8c")
    gate("the copier reads +0x8e as half of a word and +0x98 in the +0x96 dword",
         img.expect(0x63D416D8, "ldr", "r3, [r5]")
         and img.expect(0x63D416DA, "str.w", "r3, [r4, #0x168]")
         and img.expect(0x63D416BA, "add.w", "r1, r1, #0xa")
         and img.expect(0x63D416C2, "add.w", "r0, r0, #0x14e")
         and img.direct_target(0x63D416C6) == 0x63AD2A58
         and YC_MODE_TABLE + 0x8C + 2 == 0x6433A37A
         and YC_MODE_TABLE + 0x96 + 2 == 0x6433A384,
         "+0x8e is in the +0x8c word; +0x98 is upper half of the copied +0x96 pair")
    gate("FUN_6394c0d0 also copies the +0x96 pair, under a separate selector arm",
         img.expect(0x6394C1DC, "ldr.w", "r1, [r8, r3]")
         and img.expect(0x6394C1E0, "adds", "r1, #0x96")
         and img.direct_target(0x6394C1E2) == 0x63AD2A58,
         "consumer writes the pair to param_2+0x58")
    gate("the separate table-copy functions are outside the anchored 4K24 open-command span",
         not (OPEN_FN <= 0x639345D8 < OPEN_FN + OPEN_SIZE)
         and not (OPEN_FN <= 0x6394C0D0 < OPEN_FN + OPEN_SIZE),
         "direct caller/callback inventories remain bounded; computed callbacks may be absent")
    gate("yc_mode_table candidate halfwords are zero in the immutable image and therefore runtime-filled BSS",
         img.u16(0x6433A37A) == 0 and img.u16(0x6433A384) == 0,
         "this checks the firmware file image only; camera dumps separately show 2160 at runtime")
    action = functions.get(OPEN_FN, {})
    mode_copy = functions.get(0x639345D8, {})
    shs_copy = functions.get(0x6394C0D0, {})
    addr = lambda value: f"0x{value:x}"
    gate("the indexed direct-call inventory links channel open to its queue wrapper but not to the two table-copy entries",
         addr(GEOMETRY_FN) in action.get("callees", [])
         and addr(COPY_RECORD) in action.get("callees", [])
         and addr(0x639DB6D4) in action.get("callees", [])
         and mode_copy.get("callers", []) == []
         and shs_copy.get("callers", []) == ["0x639526ac"],
         "functions.json resolved callers: FUN_639345d8=[]; FUN_6394c0d0=[0x639526ac]; indirect callbacks are not ruled out")

    print(f"\nSELFTEST {'PASS' if not BAD[0] else 'FAIL'} — {GOOD[0]} passed, {BAD[0]} failed")
    return 0 if not BAD[0] else 1


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("command", choices=("selftest",))
    parser.add_argument("--fw", type=Path)
    args = parser.parse_args()
    fw = args.fw or Path(os.environ.get("FW", FW_DEFAULT))
    if not fw.is_file():
        sys.exit(f"set FW to av-cam.bin (not found: {fw})")
    return selftest(fw)


if __name__ == "__main__":
    raise SystemExit(main())
