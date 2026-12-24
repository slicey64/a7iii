#!/usr/bin/env python3
"""Offline pinned-image, trampoline, mount-filter, and lifecycle checks."""

from __future__ import annotations

import hashlib
import pathlib
import re
import struct
import sys

from capstone import Cs, CS_ARCH_ARM, CS_MODE_THUMB
from unicorn import (
    Uc, UC_ARCH_ARM, UC_MODE_THUMB, UC_HOOK_CODE, UC_HOOK_INTR,
)
from unicorn.arm_const import (
    UC_ARM_REG_APSR, UC_ARM_REG_LR, UC_ARM_REG_PC, UC_ARM_REG_R0,
    UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3, UC_ARM_REG_R4,
    UC_ARM_REG_R5, UC_ARM_REG_R7, UC_ARM_REG_R12, UC_ARM_REG_SP,
)

HERE = pathlib.Path(__file__).resolve().parent
MOD_PATH = HERE / "build" / "RouteFStage3B1b.mod"
SOURCE_PATH = HERE / "route_f_stage3b1b.c"
DEFAULT_FIRMWARE = pathlib.Path(
    "/home/brennan/a7iii/fw_unpacked/firmware.tar_unpacked/"
    "0700_part_image/dev/nflasha3_unpacked/av-cam.bin"
)

PHYS_DELTA = 0x60000000
DRAM_BASE = 0x60000000
DRAM_SIZE = 0x04800000
FW_BASE = 0x635C6000
FW_SIZE = 18_449_784
FW_SHA256 = "e1b0f84e8323005a34b43de6dd0083fca712d2c654f0d9716512e0a54631bbe7"
LIRO = bytes.fromhex("0a0000ea4f52494c0400000044605c63")
POINTER_PA, POINTER_VA = 0x04717B58, 0x64717B58
POINTER_STOCK, POINTER_TARGET = 0x63D56F21, 0x64695F01
WINDOW_PA, WINDOW_VA, WINDOW_LEN = 0x04695F00, 0x64695F00, 0x180
TRAMP_PA, TRAMP_VA, TRAMP_LEN, TRAMP_ACTIVE = 0x04695F00, 0x64695F00, 0x100, 0xAC
SCRATCH_PA, SCRATCH_VA, SCRATCH_LEN = 0x04696000, 0x64696000, 0x60
SCRATCH_MAGIC = 0x13373B1B
REWRITE_STOCK, REWRITE_TARGET = 0x08700F00, 0x09000F00
SENTINEL = 0x1337D001

MOD_BASE = 0x0C850000
MOD_MAP_SIZE = 0x10000
STACK_BASE = 0x50000000
STACK_SIZE = 0x20000
STACK_TOP = STACK_BASE + STACK_SIZE - 0x100
LIFE_RET = 0x50500000
LIFE_RET_SIZE = 0x1000
STOCK_CCH6 = 0x63D56F20

NR_READ, NR_WRITE, NR_OPEN, NR_CLOSE = 3, 4, 5, 6
NR_FSYNC, NR_PREAD64, NR_PWRITE64 = 118, 180, 181
NR_CACHEFLUSH = 0xF0002
O_RDONLY, O_WRONLY, O_RDWR, O_CREAT, O_APPEND, O_SYNC = 0, 1, 2, 64, 1024, 0x101000
LOG_PATH = "/tmp_bt/mods/route_f_stage3b1b.log"
PASS_GROUPS = 0


def pass_group(message: str) -> None:
    global PASS_GROUPS
    PASS_GROUPS += 1
    print(f"[PASS] {PASS_GROUPS}. {message}")


def parse_array(name: str) -> tuple[int, ...]:
    source = SOURCE_PATH.read_text(encoding="utf-8")
    match = re.search(
        rf"static const u32 {re.escape(name)}\[[^\]]+\]\s*=\s*\{{(.*?)\n\}};",
        source, re.S,
    )
    assert match, f"missing C array {name}"
    tokens = list(re.finditer(r"0x([0-9a-fA-F]+)u|(?<![\w])0(?![\w])", match.group(1)))
    return tuple(int(t.group(1), 16) if t.group(1) else 0 for t in tokens)


TRAMP_WORDS = parse_array("STAGE3B1B_TRAMP")
TRAMP_BYTES = struct.pack(f"<{len(TRAMP_WORDS)}I", *TRAMP_WORDS)


def read_word(data: bytes | bytearray, pa: int) -> int:
    return struct.unpack_from("<I", data, pa - (FW_BASE - PHYS_DELTA))[0]


def check_pinned_image(path: pathlib.Path) -> bytes:
    firmware = path.read_bytes()
    assert len(firmware) == FW_SIZE, len(firmware)
    assert hashlib.sha256(firmware).hexdigest() == FW_SHA256
    assert firmware[:16] == LIRO
    fw_offset = POINTER_VA - FW_BASE
    stock = struct.unpack_from("<I", firmware, fw_offset)[0]
    assert stock == POINTER_STOCK, hex(stock)
    window = firmware[WINDOW_VA - FW_BASE:WINDOW_VA - FW_BASE + WINDOW_LEN]
    assert len(window) == WINDOW_LEN and not any(window)
    print(f"Pinned av-cam.bin: {len(firmware)} B sha256={FW_SHA256}")
    print(f"Pre-image PASS: VA=0x{POINTER_VA:08x} PA=0x{POINTER_PA:08x} file_offset=0x{fw_offset:x} stock=0x{stock:08x}")
    print("Cold window PASS: VA=0x64695f00..0x6469607f (0x180 B zero)")
    return firmware


def check_blob_disassembly() -> None:
    md = Cs(CS_ARCH_ARM, CS_MODE_THUMB)
    insns = list(md.disasm(TRAMP_BYTES[:TRAMP_ACTIVE], TRAMP_VA))
    assert insns and insns[-1].address + insns[-1].size == TRAMP_VA + TRAMP_ACTIVE
    assert [(i.mnemonic, i.op_str) for i in insns[:3]] == [
        ("push.w", "{r0, r1, r2, r3, r4, ip, lr}"),
        ("mrs", "r3, apsr"),
        ("push", "{r3}"),
    ]
    assert [(i.mnemonic, i.op_str) for i in insns if i.mnemonic.startswith(("push", "pop"))] == [
        ("push.w", "{r0, r1, r2, r3, r4, ip, lr}"),
        ("push", "{r3}"),
        ("pop", "{r3}"),
        ("pop.w", "{r0, r1, r2, r3, r4, ip, lr}"),
    ]
    assert not [i for i in insns if i.mnemonic.lower().startswith(("v", "f"))]
    assert insns[-1].address == TRAMP_VA + 0xA8
    assert insns[-1].mnemonic == "ldr.w" and insns[-1].op_str == "pc, [pc, #0]"
    assert struct.unpack_from("<I", TRAMP_BYTES, 0xAC)[0] == POINTER_STOCK
    assert TRAMP_WORDS[45:49] == (REWRITE_STOCK, REWRITE_STOCK, REWRITE_TARGET, SENTINEL)
    assert TRAMP_WORDS[44] == SCRATCH_VA
    print("Capstone RTOS blob: 0 FP/SIMD instructions; exact stack=32 B; tail=0x63d56f21; rewrite=0x08700f00->0x09000f00")
    pass_group("Pinned trampoline source image disassembles with 32 B save/restore, no FP/SIMD, and exact literals")


def make_code_camera() -> Uc:
    uc = Uc(UC_ARCH_ARM, UC_MODE_THUMB)
    uc.mem_map(0x64695000, 0x2000)
    uc.mem_map(0x63D56000, 0x2000)
    uc.mem_map(0x20000000, 0x40000)
    uc.mem_write(TRAMP_VA, TRAMP_BYTES)
    uc.mem_write(STOCK_CCH6, b"\x70\x47")
    return uc


def run_queue_case(*, count: int, ridx: int, mode: int, wh: int,
                   r0_override: int | None = None, m_override: int | None = None,
                   elem_override: int | None = None):
    uc = make_code_camera()
    s_sm, m_obj = 0x20011000, 0x20012000
    q_obj = m_obj + 0xB8C0
    elem0, elem1 = 0x20013000, 0x20013100
    elem = elem0 if ridx == 0 else elem1
    uc.mem_write(s_sm, struct.pack("<I", m_obj if m_override is None else m_override))
    q = struct.pack("<5I", count, 0x11111111, ridx,
                     elem0 if elem_override is None else elem_override, elem1)
    uc.mem_write(q_obj, q)
    e = bytearray((i * 13 + 7) & 0xFF for i in range(0x28))
    e[4] = mode
    struct.pack_into("<I", e, 8, 0)
    struct.pack_into("<I", e, 0x0C, 0)
    struct.pack_into("<I", e, 0x10, wh)
    uc.mem_write(elem, bytes(e))
    uc.mem_write(SCRATCH_VA, struct.pack("<I", SCRATCH_MAGIC) + bytes(SCRATCH_LEN - 4))
    original_regs = {
        UC_ARM_REG_R0: s_sm if r0_override is None else r0_override,
        UC_ARM_REG_R1: 0x11112222,
        UC_ARM_REG_R2: 0x22223333,
        UC_ARM_REG_R3: 0x33334444,
        UC_ARM_REG_R4: 0x44445555,
        UC_ARM_REG_R12: 0x12121212,
        UC_ARM_REG_LR: 0x51515151,
    }
    for reg, value in original_regs.items():
        uc.reg_write(reg, value)
    uc.reg_write(UC_ARM_REG_SP, 0x2003F000)
    uc.reg_write(UC_ARM_REG_APSR, 0xA8000000)
    captured: dict[str, object] = {}

    def at_original(machine: Uc, address: int, _size: int, _user_data: object) -> None:
        if address == STOCK_CCH6:
            captured["pc"] = address
            captured["regs"] = {reg: machine.reg_read(reg) for reg in original_regs}
            captured["sp"] = machine.reg_read(UC_ARM_REG_SP)
            captured["apsr"] = machine.reg_read(UC_ARM_REG_APSR) & 0xF8000000
            machine.emu_stop()

    uc.hook_add(UC_HOOK_CODE, at_original)
    uc.emu_start(TRAMP_VA | 1, 0, count=4000)
    assert captured.get("pc") == STOCK_CCH6
    for reg, value in original_regs.items():
        assert captured["regs"][reg] == value, (reg, hex(captured["regs"][reg]), hex(value))
    assert captured["sp"] == 0x2003F000
    assert captured["apsr"] == 0xA8000000
    after = struct.unpack("<I", uc.mem_read(elem + 0x10, 4))[0]
    scratch = bytes(uc.mem_read(SCRATCH_VA, SCRATCH_LEN))
    return after, scratch, bytes(e), q, uc


def check_queue_trampoline() -> None:
    after, scratch, pre_elem, q_before, uc = run_queue_case(
        count=1, ridx=0, mode=0, wh=REWRITE_STOCK
    )
    assert after == REWRITE_TARGET
    assert struct.unpack_from("<I", scratch, 0)[0] == SCRATCH_MAGIC
    assert struct.unpack_from("<I", scratch, 4)[0] == 1
    assert struct.unpack_from("<I", scratch, 8)[0] == 0x20011000
    assert struct.unpack_from("<I", scratch, 0x0C)[0] == 0x20012000
    assert struct.unpack_from("<I", scratch, 0x10)[0] == 1
    assert scratch[0x14:0x28] == q_before
    assert scratch[0x28:0x50] == pre_elem
    assert struct.unpack_from("<I", scratch, 0x50)[0] == REWRITE_STOCK
    assert struct.unpack_from("<I", scratch, 0x54)[0] == REWRITE_TARGET
    assert struct.unpack_from("<I", scratch, 0x58)[0] == 1
    assert struct.unpack_from("<I", scratch, 0x5C)[0] == SENTINEL
    assert struct.unpack("<II", uc.mem_read(0x20013008, 8)) == (0, 0)
    pass_group("Queue hit rewrites elem+0x10 only; records hits, Q, pre-write elem, pre/post wh, count=1, sentinel; preserves GPRs, SP, APSR, and tail target")

    cases = (
        (0, 0, 0, REWRITE_STOCK, None, None, None, "empty queue"),
        (1, 0, 1, REWRITE_STOCK, None, None, None, "non-encode element"),
        (1, 0, 0, 0x04380780, None, None, None, "1920x1080"),
        (1, 0, 0, REWRITE_STOCK, 0, None, None, "null r0"),
        (1, 0, 0, REWRITE_STOCK, None, 0, None, "null M"),
        (1, 0, 0, REWRITE_STOCK, None, None, 0, "null elem"),
    )
    for count, ridx, mode, wh, r0, m, elem, label in cases:
        after, scratch, _pre, _q, _uc = run_queue_case(
            count=count, ridx=ridx, mode=mode, wh=wh,
            r0_override=r0, m_override=m, elem_override=elem,
        )
        assert after == wh, label
        assert struct.unpack_from("<I", scratch, 0x58)[0] == 0, label
    pass_group("Empty queue, non-encode, 1920x1080, and null r0/M/element guards skip without a rewrite")


def mount_bytes(*lines: str) -> bytes:
    return ("\n".join(lines) + "\n").encode("ascii")


def stock_live_image(firmware: bytes) -> bytes:
    image = bytearray(firmware)
    image[WINDOW_VA - FW_BASE:WINDOW_VA - FW_BASE + WINDOW_LEN] = bytes(WINDOW_LEN)
    return bytes(image)


def load_mod(path: pathlib.Path) -> tuple[bytes, int]:
    raw = path.read_bytes()
    magic, version, _flags, name, code_size, _fnv, bss, on_off, off_off, hooks = \
        struct.unpack_from("<III32sIIIIII", raw, 0)
    assert magic == 0x444F4D53 and version == 2
    assert name.split(b"\0", 1)[0] == b"Route F Stage 3B-1b"
    assert bss == 0 and hooks == 0 and on_off == off_off
    assert len(raw) >= 68 + code_size
    return raw[68:68 + code_size], on_off


def make_life_uc(code: bytes, firmware_window: bytes, mounts: bytes, *,
                 fail_pwrite_once_pa: int | None = None,
                 fail_cacheflush_once_va: int | None = None):
    uc = Uc(UC_ARCH_ARM, UC_MODE_THUMB)
    uc.mem_map(MOD_BASE, MOD_MAP_SIZE)
    uc.mem_write(MOD_BASE, code)
    uc.mem_map(STACK_BASE, STACK_SIZE)
    uc.mem_map(LIFE_RET, LIFE_RET_SIZE)
    uc.mem_map(DRAM_BASE, DRAM_SIZE)
    uc.mem_write(FW_BASE, firmware_window)
    streams: dict[int, dict] = {}
    next_fd = [10]
    events: list[tuple] = []
    logs: list[str] = []
    opens: list[tuple[str, int, int]] = []
    fail_pwrite_used = [False]
    fail_cacheflush_used = [False]

    def read_cstr(addr: int) -> str:
        value = bytearray()
        while True:
            b = uc.mem_read(addr, 1)[0]
            if not b:
                return value.decode("ascii", "replace")
            value.append(b)
            addr += 1

    def intr(machine: Uc, intno: int, _data: object) -> None:
        assert intno == 2
        nr = machine.reg_read(UC_ARM_REG_R7)
        r0 = machine.reg_read(UC_ARM_REG_R0)
        r1 = machine.reg_read(UC_ARM_REG_R1)
        r2 = machine.reg_read(UC_ARM_REG_R2)
        r3 = machine.reg_read(UC_ARM_REG_R3)
        r4 = machine.reg_read(UC_ARM_REG_R4)
        r5 = machine.reg_read(UC_ARM_REG_R5)
        if nr == NR_OPEN:
            path = read_cstr(r0)
            opens.append((path, r1, r2))
            if path == "/dev/mem":
                assert r1 == (O_RDWR | O_SYNC)
                kind, data = "devmem", b""
            elif path == "/proc/mounts":
                assert r1 == O_RDONLY
                kind, data = "read", mounts
            elif path == LOG_PATH or path.endswith("/route_f_stage3b1b.log"):
                assert r1 == (O_WRONLY | O_CREAT | O_APPEND | O_SYNC) and r2 == 0o644
                kind, data = "log", bytearray()
            else:
                raise AssertionError(f"unexpected open path {path!r}")
            fd = next_fd[0]
            next_fd[0] += 1
            streams[fd] = {"kind": kind, "data": data, "offset": 0, "path": path}
            machine.reg_write(UC_ARM_REG_R0, fd)
        elif nr == NR_READ:
            item = streams[r0]
            data = item["data"]
            assert isinstance(data, bytes)
            start = item["offset"]
            amount = min(r2, 11, max(0, len(data) - start))
            machine.mem_write(r1, data[start:start + amount])
            item["offset"] += amount
            events.append(("read", item["path"], amount))
            machine.reg_write(UC_ARM_REG_R0, amount)
        elif nr == NR_PREAD64:
            assert r3 == 0 and r5 == 0
            assert streams[r0]["kind"] == "devmem"
            pa, count = r4, r2
            payload = bytes(machine.mem_read(pa + PHYS_DELTA, count))
            machine.mem_write(r1, payload)
            events.append(("pread", pa, count))
            machine.reg_write(UC_ARM_REG_R0, count)
        elif nr == NR_PWRITE64:
            assert r3 == 0 and r5 == 0
            assert streams[r0]["kind"] == "devmem"
            pa, count = r4, r2
            payload = bytes(machine.mem_read(r1, count))
            events.append(("pwrite", pa, count, payload))
            if (fail_pwrite_once_pa is not None and not fail_pwrite_used[0] and
                    pa == fail_pwrite_once_pa):
                fail_pwrite_used[0] = True
                machine.reg_write(UC_ARM_REG_R0, (-5) & 0xFFFFFFFF)
                return
            machine.mem_write(pa + PHYS_DELTA, payload)
            machine.reg_write(UC_ARM_REG_R0, count)
        elif nr == NR_WRITE:
            item = streams[r0]
            assert item["kind"] == "log"
            payload = bytes(machine.mem_read(r1, r2))
            item["data"].extend(payload)
            if payload.endswith(b"\n"):
                decoded = payload.decode("ascii").rstrip("\n")
                logs.append(decoded)
                events.append(("log", item["path"], decoded))
            machine.reg_write(UC_ARM_REG_R0, r2)
        elif nr == NR_FSYNC:
            item = streams[r0]
            assert item["kind"] == "log"
            events.append(("fsync", item["path"]))
            machine.reg_write(UC_ARM_REG_R0, 0)
        elif nr == NR_CACHEFLUSH:
            assert r2 == 0
            events.append(("cacheflush", r0, r1))
            if (fail_cacheflush_once_va is not None and not fail_cacheflush_used[0] and
                    r0 == fail_cacheflush_once_va):
                fail_cacheflush_used[0] = True
                machine.reg_write(UC_ARM_REG_R0, (-5) & 0xFFFFFFFF)
            else:
                machine.reg_write(UC_ARM_REG_R0, 0)
        elif nr == NR_CLOSE:
            item = streams.pop(r0)
            events.append(("close", item["path"]))
            machine.reg_write(UC_ARM_REG_R0, 0)
        else:
            raise AssertionError(f"unexpected syscall nr={nr:#x} r0={r0:#x}")

    uc.hook_add(UC_HOOK_INTR, intr)
    return uc, events, logs, opens


def execute_life(code: bytes, firmware_window: bytes, on: bool, mounts: bytes, **kwargs):
    uc, events, logs, opens = make_life_uc(code, firmware_window, mounts, **kwargs)
    uc.reg_write(UC_ARM_REG_SP, STACK_TOP)
    uc.reg_write(UC_ARM_REG_LR, LIFE_RET | 1)
    uc.reg_write(UC_ARM_REG_R0, 1 if on else 0)
    entry = struct.unpack_from("<I", MOD_PATH.read_bytes(), 56)[0]
    uc.emu_start(MOD_BASE + (entry | 1), LIFE_RET, count=10_000_000)
    result = uc.reg_read(UC_ARM_REG_R0)
    if result >= 0x80000000:
        result -= 0x100000000
    output = bytes(uc.mem_read(FW_BASE, FW_SIZE))
    return {"result": result, "firmware": output, "events": events,
            "logs": logs, "opens": opens, "uc": uc}


def check_log(logs: list[str], prefix: str) -> str:
    for line in logs:
        if line.startswith(prefix):
            return line
    raise AssertionError(f"missing log prefix {prefix!r}: {logs}")


def check_mount_filter(code: bytes, firmware: bytes) -> None:
    stock = stock_live_image(firmware)
    rejected_mounts = mount_bytes(
        "/dev/nflasha10 /tmp vfat rw,sync,dirsync 0 0",
        "/dev/mmcblk1p1 /system exfat rw,sync 0 0",
        "tmpfs /run tmpfs rw,nosuid,nodev 0 0",
    )
    rejected = execute_life(code, stock, True, rejected_mounts)
    assert rejected["result"] == 0
    assert check_log(rejected["logs"], "rfs3b1b_sink=") == \
        "rfs3b1b_sink=NON-DURABLE reason=no_removable_sd_mount"
    assert LOG_PATH in [path for path, _flags, _mode in rejected["opens"]]
    assert not any(path == "/tmp/route_f_stage3b1b.log" for path, _flags, _mode in rejected["opens"])
    assert not any(path.endswith("/route_f_stage3b1b.log") and path != LOG_PATH
                   for path, _flags, _mode in rejected["opens"])

    accepted = execute_life(
        code, stock, True,
        mount_bytes("/dev/mmcblk0p1 /av vfat rw,sync 0 0"),
    )
    assert accepted["result"] == 0
    sink = check_log(accepted["logs"], "rfs3b1b_sink mount=")
    assert "mount=/av source=/dev/mmcblk0p1 fs=vfat" in sink
    assert "/av/route_f_stage3b1b.log" in [path for path, _flags, _mode in accepted["opens"]]
    assert LOG_PATH in [path for path, _flags, _mode in accepted["opens"]]
    assert not any("NON-DURABLE" in line for line in accepted["logs"])
    pass_group("Strict mount filter rejects /dev/nflasha10 at /tmp and blocked /system, logs NON-DURABLE; accepts /dev/mmcblk0p1 at /av")


def check_line_fsync(events: list[tuple]) -> None:
    for index, event in enumerate(events):
        if event[0] == "log":
            assert index + 1 < len(events) and events[index + 1] == ("fsync", event[1]), (event, events[index + 1:index + 2])


def check_lifecycle(code: bytes, firmware: bytes) -> None:
    stock = stock_live_image(firmware)
    mounts = mount_bytes("/dev/mmcblk0p1 /av vfat rw,sync 0 0")
    on = execute_life(code, stock, True, mounts)
    assert on["result"] == 0, on["logs"]
    assert "rfs3b1b_precheck=PASS pointer=stock cold_window=0x180 zero" in on["logs"]
    assert "rfs3b1b_armed=1/1 target=3840x2304 (0x09000f00)" in on["logs"]
    assert read_word(on["firmware"], POINTER_PA) == POINTER_TARGET
    assert on["firmware"][TRAMP_PA - (FW_BASE - PHYS_DELTA):TRAMP_PA - (FW_BASE - PHYS_DELTA) + TRAMP_LEN] == TRAMP_BYTES
    assert read_word(on["firmware"], SCRATCH_PA) == SCRATCH_MAGIC
    assert on["firmware"][SCRATCH_PA - (FW_BASE - PHYS_DELTA) + 4:SCRATCH_PA - (FW_BASE - PHYS_DELTA) + SCRATCH_LEN] == bytes(SCRATCH_LEN - 4)
    allowed = (
        (TRAMP_PA, TRAMP_PA + TRAMP_LEN),
        (SCRATCH_PA, SCRATCH_PA + 4),
        (POINTER_PA, POINTER_PA + 4),
    )
    for event in on["events"]:
        if event[0] == "pwrite":
            pa, size = event[1], event[2]
            assert any(start <= pa and pa + size <= end for start, end in allowed), event
    events = on["events"]
    first_write = next(i for i, event in enumerate(events) if event[0] == "pwrite")
    before_writes = [event for event in events[:first_write] if event[0] == "pread"]
    covered = sum(size for pa, size in [(e[1], e[2]) for e in before_writes
                                        if WINDOW_PA <= e[1] and e[1] + e[2] <= WINDOW_PA + WINDOW_LEN])
    assert covered >= WINDOW_LEN
    code_write = next(i for i, event in enumerate(events) if event[0] == "pwrite" and event[1] == TRAMP_PA)
    flush = next(i for i, event in enumerate(events) if event[0] == "cacheflush")
    magic_write = next(i for i, event in enumerate(events) if event[0] == "pwrite" and event[1] == SCRATCH_PA)
    pointer_write = next(i for i, event in enumerate(events) if event[0] == "pwrite" and event[1] == POINTER_PA)
    armed_line = next(i for i, event in enumerate(events)
                      if event[0] == "log" and event[2] == "rfs3b1b_armed=1/1 target=3840x2304 (0x09000f00)")
    assert code_write < flush < magic_write < pointer_write < armed_line
    check_line_fsync(events)
    pass_group("ON checks pointer and all 0x180 cold bytes before writes; publishes code, magic, then the single pointer and fsyncs armed=1/1")

    already = execute_life(code, on["firmware"], True, mounts)
    assert already["result"] == 0
    assert "rfs3b1b_already_armed=1/1 target=3840x2304 (0x09000f00)" in already["logs"]
    assert not any(event[0] == "pwrite" for event in already["events"])
    pass_group("ON is idempotent when the one pointer, 256-byte trampoline, and scratch magic are intact")

    off = execute_life(code, on["firmware"], False, mounts)
    assert off["result"] == 0, off["logs"]
    assert "route_f_stage3b1b_off=PASS snapshots_preserved=1" in off["logs"]
    assert read_word(off["firmware"], POINTER_PA) == POINTER_STOCK
    assert off["firmware"][TRAMP_PA - (FW_BASE - PHYS_DELTA):TRAMP_PA - (FW_BASE - PHYS_DELTA) + TRAMP_LEN] == bytes(TRAMP_LEN)
    scratch_start = SCRATCH_PA - (FW_BASE - PHYS_DELTA)
    assert off["firmware"][scratch_start:scratch_start + SCRATCH_LEN] == \
        on["firmware"][scratch_start:scratch_start + SCRATCH_LEN]
    raw_lines = list(dict.fromkeys(line for line in off["logs"] if line.startswith("rawblk st3cch6 ")))
    assert len(raw_lines) == 6, raw_lines
    assert all(len(line.split()) == 7 and re.fullmatch(r"[0-9a-f]{8}", line.split()[2]) for line in raw_lines)
    off_events = off["events"]
    restore = next(i for i, event in enumerate(off_events)
                   if event[0] == "pwrite" and event[1] == POINTER_PA)
    first_scratch_read = next(i for i, event in enumerate(off_events)
                              if event[0] == "pread" and SCRATCH_PA <= event[1] < SCRATCH_PA + SCRATCH_LEN)
    first_dump = next(i for i, event in enumerate(off_events)
                      if event[0] == "log" and event[2].startswith("rawblk st3cch6 "))
    last_dump = max(i for i, event in enumerate(off_events)
                    if event[0] == "log" and event[2].startswith("rawblk st3cch6 "))
    code_clear = next(i for i, event in enumerate(off_events)
                      if event[0] == "pwrite" and TRAMP_PA <= event[1] < TRAMP_PA + TRAMP_LEN)
    assert restore < first_scratch_read < first_dump < last_dump < code_clear
    assert not any(event[0] == "pwrite" and SCRATCH_PA <= event[1] < SCRATCH_PA + SCRATCH_LEN
                   for event in off_events)
    assert any(event[0] == "fsync" and i > last_dump and i < code_clear
               for i, event in enumerate(off_events))
    check_line_fsync(off_events)
    off_again = execute_life(code, off["firmware"], False, mounts)
    assert off_again["result"] == 0
    assert off_again["firmware"] == off["firmware"]
    pass_group("OFF restores the pointer first, dumps six four-word scratch lines with fsync, clears code only, preserves scratch, and is idempotent")

    dirty = bytearray(stock)
    dirty[WINDOW_VA - FW_BASE + WINDOW_LEN - 1] = 0xA5
    refused = execute_life(code, bytes(dirty), True, mounts)
    assert refused["result"] < 0
    assert "rfs3b1b_precheck_zero=DIRTY va=6469607f byte=000000a5" in refused["logs"]
    assert not any(event[0] == "pwrite" for event in refused["events"])
    assert refused["firmware"] == bytes(dirty)
    pass_group("ON refuses a dirty final byte at 0x6469607f before any /dev/mem write")

    for options in (
        {"fail_pwrite_once_pa": POINTER_PA},
        {"fail_cacheflush_once_va": TRAMP_VA},
    ):
        failed = execute_life(code, stock, True, mounts, **options)
        assert failed["result"] < 0
        assert "rfs3b1b_rollback=PASS" in failed["logs"]
        assert failed["firmware"] == stock
        rollback_allowed = (
            (WINDOW_PA, WINDOW_PA + WINDOW_LEN),
            (POINTER_PA, POINTER_PA + 4),
        )
        for event in failed["events"]:
            if event[0] == "pwrite":
                pa, size = event[1], event[2]
                assert any(start <= pa and pa + size <= end
                           for start, end in rollback_allowed), event
    pass_group("Pointer-publication and code-cacheflush failures restore the stock pointer and the full 0x180-byte cold window")


def main() -> int:
    fw_path = pathlib.Path(sys.argv[1]) if len(sys.argv) > 1 else DEFAULT_FIRMWARE
    firmware = check_pinned_image(fw_path)
    code, _entry = load_mod(MOD_PATH)
    check_blob_disassembly()
    check_queue_trampoline()
    check_mount_filter(code, firmware)
    check_lifecycle(code, firmware)
    print(f"All {PASS_GROUPS}/{PASS_GROUPS} RouteFStage3B1b Unicorn check groups passed.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
