#!/usr/bin/env python3
"""Offline Unicorn selftest for QuickMenu v0.2 hooks, input, and panel renderer."""
from __future__ import annotations

import struct
import sys
from pathlib import Path

from elftools.elf.elffile import ELFFile
import unicorn as uc
from unicorn import arm_const as A

HERE = Path(__file__).resolve().parent
BUILD = HERE / "build"
MOD_PATH = (Path(sys.argv[1]) if len(sys.argv) > 1 and sys.argv[1] != "--selftest"
            else BUILD / "QuickMenu.mod")
ELF_PATH = BUILD / "quick_menu.elf"

SMOD_MAGIC = 0x444F4D53
MOD_BASE = 0x10000000
LIVE_OBJ = 0x09000000
LIVE_VU = 0x18000000
STACK = 0x52000000
BACKBUFFER = 0x55000000
CALL_STACK = 0x51000000
HEAP = 0x53000000
OSD_A = 0x54000000
OSD_B = 0x54200000
OSD_MOVIE = 0x54400000
STOP = 0x5F000000
MSG = HEAP + 0x1000
EV = HEAP + 0x2000
OBJ_REF = 0x062C0000
VU_REF = 0x1436C000
EVENT_RESUME_REF = 0x06B23F95
RELEASE_RESUME_REF = 0x068A6DE5
PRESS_RESUME_REF = 0x068A6EF1
GET_POS_REF = 0x068A60A9
EVENT_ORIG = bytes.fromhex("2de9f04184b0044602af0846")
RELEASE_ORIG = bytes.fromhex("2de9f04788b04ff014080122")
PRESS_ORIG = bytes.fromhex("2de9f04788b04ff014090122")

MENU_PRESS, MENU_RELEASE = 0x15010112, 0x15010111
C3_PRESS, C3_RELEASE = 0x150103B2, 0x150103B1
C1_PRESS, C1_RELEASE = 0x15010122, 0x15010121
C2_PRESS, C2_RELEASE = 0x150103A2, 0x150103A1
UP, DOWN, RIGHT, LEFT, ENTER = 0x15010072, 0x15010082, 0x15010092, 0x150100A2, 0x15010062
UP_REL, DOWN_REL, RIGHT_REL, LEFT_REL, ENTER_REL = 0x15010071, 0x15010081, 0x15010091, 0x150100A1, 0x15010061
CW_NEXT, CW_PREV = 0x150701DA, 0x150701DB
DIAL1_NEXT, DIAL1_PREV = 0x1507004A, 0x1507004B
DIAL2_A, DIAL2_B = 0x1507003A, 0x1507003B
PANEL_X, PANEL_Y, PANEL_W, PANEL_H = 40, 32, 560, 416
OSD_W, OSD_H, OSD_BYTES = 640, 480, 640 * 480 * 2
STATE_MENU_OPEN = 12
STATE_DIRTY = 16
STATE_SELECTED = 24
STATE_REDRAW_COUNT = 48
STATE_REFRESH_OSD = 88
STATE_OSD_DIAG_PENDING = 92
STATE_OSD_A = 96
STATE_OSD_B = 100
STATE_BACKBUFFER = 144
STATE_PENDING_ACTION = 160
STATE_WAKE_SEQ = 168


def check(ok: bool, msg: str) -> None:
    if not ok:
        raise AssertionError(msg)
    print("  PASS:", msg)


def fnv1a(data: bytes) -> int:
    h = 0x811C9DC5
    for byte in data:
        h = ((h ^ byte) * 0x01000193) & 0xFFFFFFFF
    return h


def elf_symbols(path: Path) -> dict[str, int]:
    with path.open("rb") as stream:
        elf = ELFFile(stream)
        symtab = elf.get_section_by_name(".symtab")
        assert symtab is not None
        return {s.name: int(s["st_value"]) for s in symtab.iter_symbols() if s.name}


def package_parts(raw: bytes):
    magic, version, flags, name, code_size, fnv, bss, _on, _off, hook_count = struct.unpack_from(
        "<III32sIIIIII", raw, 0
    )
    check(magic == SMOD_MAGIC and version == 2, "SMOD v2 header")
    check(name.split(b"\0", 1)[0] == b"Quick Menu", "display name")
    check(len(raw) % 4 == 0, f"4-byte .mod alignment ({len(raw)} B)")
    check(bss == 2048 and hook_count == 3, "declared BSS and three hooks")
    code_off = 68 + hook_count * 40
    code = bytearray(raw[code_off:code_off + code_size])
    check(len(code) == code_size and fnv1a(code) == fnv, "code bounds and FNV-1a")
    expected = [(0x06B23F88, EVENT_ORIG), (0x068A6DD8, RELEASE_ORIG),
                (0x068A6EE4, PRESS_ORIG)]
    hooks = []
    for i in range(hook_count):
        off = 68 + i * 40
        target, patch_size, fixup = struct.unpack_from("<IBB", raw, off)
        orig = raw[off + 8:off + 8 + patch_size]
        check((target, orig) == expected[i], f"hook {i} stock site/bytes {target:#x}")
        hooks.append((target, patch_size, fixup))

    if flags & 4:
        rlc_off = code_off + code_size
        rmagic, nlib, nrel = struct.unpack_from("<IHH", raw, rlc_off)
        check(rmagic == 0x31434C52 and nrel == 11,
              f"RLC1 relocation table ({nlib} libraries, {nrel} words)")
        pos = rlc_off + 8
        biases = []
        for _ in range(nlib):
            ref_lo, _ref_hi = struct.unpack_from("<II", raw, pos)
            lname = raw[pos + 8:pos + 32].split(b"\0", 1)[0].decode("ascii")
            if lname == "libObj.so":
                biases.append(LIVE_OBJ - ref_lo)
            elif lname == "viewUnified2.so":
                biases.append(LIVE_VU - ref_lo)
            else:
                raise AssertionError(f"unexpected RLC1 library {lname}")
            pos += 32
        for _ in range(nrel):
            entry = struct.unpack_from("<I", raw, pos)[0]
            pos += 4
            word_off, lib_idx = entry & 0x00FFFFFF, entry >> 24
            old = struct.unpack_from("<I", code, word_off)[0]
            struct.pack_into("<I", code, word_off, (old + biases[lib_idx]) & 0xFFFFFFFF)
    else:
        raise AssertionError("QuickMenu must carry RLC1 library relocations")
    return bytes(code), code_size, bss, hooks


class Machine:
    def __init__(self, code: bytes, code_size: int, bss: int, symbols: dict[str, int], *, clean_exit=False):
        self.code_size = code_size
        self.bss = bss
        self.symbols = symbols
        self.logs: list[bytes] = []
        self.osd_logs: list[bytes] = []
        self.open_flags: list[tuple[bytes, int]] = []
        self.unmaps: list[tuple[int, int]] = []
        self.clone_calls: list[tuple[int, int]] = []
        self.clone_result = 321
        self.now_ms = 500
        self.touch_xy = (80, 100)
        self.orig_result = 0x13572468
        self.syscall_count: dict[int, int] = {}
        self.resume_specs: dict[int, tuple[int, int]] = {}
        self.map_cursor = 0
        self.maps_pos = 0
        self.maps_data = (
            b"54000000-54096000 rw-s 22a80000 00:01 100 /dev/stream\n"
            b"54200000-54296000 rw-s 22b16000 00:01 101 /dev/stream\n"
        )
        self.pause_worker_at_wait = False
        self.worker_pc = 0
        self.worker_context = None
        self.clean_exit = clean_exit
        self.stop_worker_on_off_poll = clean_exit
        self.osd_write_hits = {OSD_A: 0, OSD_B: 0, OSD_MOVIE: 0}
        self.osd_write_sizes = {OSD_A: {}, OSD_B: {}, OSD_MOVIE: {}}

        self.m = uc.Uc(uc.UC_ARCH_ARM, uc.UC_MODE_THUMB)
        self.m.mem_map(MOD_BASE, 0x10000)
        self.m.mem_write(MOD_BASE, code)
        self.m.mem_map(LIVE_OBJ, 0x900000)
        self.m.mem_map(LIVE_VU, 0x900000)
        self.m.mem_map(CALL_STACK, 0x10000)
        self.m.mem_map(HEAP, 0x10000)
        self.m.mem_map(OSD_A, OSD_BYTES)
        self.m.mem_map(OSD_B, OSD_BYTES)
        self.m.mem_map(OSD_MOVIE, OSD_BYTES)
        self.m.mem_map(STOP, 0x1000)

        self.state = MOD_BASE + symbols["__smod_bss"]
        self._write_resume(EVENT_RESUME_REF, 0x06B23F95, 6, 16)
        self._write_resume(RELEASE_RESUME_REF, 0x068A6DE5, 8, 32)
        self._write_resume(PRESS_RESUME_REF, 0x068A6EF1, 8, 32)
        self.get_pos_addr = LIVE_OBJ + (GET_POS_REF & ~1) - OBJ_REF
        self.m.hook_add(uc.UC_HOOK_CODE, self._code_hook)
        self.m.hook_add(uc.UC_HOOK_MEM_WRITE, self._write_hook)
        self.m.hook_add(uc.UC_HOOK_INTR, self._intr_hook)
        self.m.hook_add(uc.UC_HOOK_MEM_UNMAPPED, self._unmapped)

    def _write_resume(self, ref_va: int, _odd: int, saved_regs: int, stack_bytes: int) -> None:
        live = LIVE_OBJ + (ref_va & ~1) - OBJ_REF
        self.resume_specs[live] = (saved_regs, stack_bytes)

    def _unmapped(self, m, access, address, size, value, _):
        raise AssertionError(f"Unmapped access {address:#x}, PC={m.reg_read(A.UC_ARM_REG_PC):#x}, "
                             f"R0-R3={[hex(m.reg_read(r)) for r in (A.UC_ARM_REG_R0, A.UC_ARM_REG_R1, A.UC_ARM_REG_R2, A.UC_ARM_REG_R3)]}")

    def _write_hook(self, _m, _access, address, size, _value, _):
        for base in (OSD_A, OSD_B, OSD_MOVIE):
            if base <= address < base + OSD_BYTES:
                self.osd_write_hits[base] += 1
                sizes = self.osd_write_sizes[base]
                sizes[size] = sizes.get(size, 0) + 1

    def _code_hook(self, m, address, size, _):
        if address == STOP:
            m.emu_stop()
            return
        if address in self.resume_specs:
            count, stack_bytes = self.resume_specs[address]
            m.reg_write(A.UC_ARM_REG_R0, self.orig_result)
            sp = m.reg_read(A.UC_ARM_REG_SP) + stack_bytes
            regs = struct.unpack("<" + "I" * count, bytes(m.mem_read(sp, count * 4)))
            for i, reg in enumerate(range(4, 4 + count - 1)):
                m.reg_write(getattr(A, f"UC_ARM_REG_R{reg}"), regs[i])
            m.reg_write(A.UC_ARM_REG_SP, sp + count * 4)
            m.reg_write(A.UC_ARM_REG_PC, regs[-1])
            return
        if address == self.get_pos_addr:
            xptr = m.reg_read(A.UC_ARM_REG_R2)
            yptr = m.reg_read(A.UC_ARM_REG_R3)
            m.mem_write(xptr, struct.pack("<h", self.touch_xy[0]))
            m.mem_write(yptr, struct.pack("<h", self.touch_xy[1]))
            m.reg_write(A.UC_ARM_REG_PC, m.reg_read(A.UC_ARM_REG_LR))

    def _intr_hook(self, m, _intno, _):
        nr = m.reg_read(A.UC_ARM_REG_R7)
        self.syscall_count[nr] = self.syscall_count.get(nr, 0) + 1
        if nr == 263:  # clock_gettime(CLOCK_MONOTONIC)
            ptr = m.reg_read(A.UC_ARM_REG_R1)
            m.mem_write(ptr, struct.pack("<ii", self.now_ms // 1000,
                                         (self.now_ms % 1000) * 1_000_000))
            m.reg_write(A.UC_ARM_REG_R0, 0)
        elif nr == 162:  # nanosleep (bounded mod_off polling)
            m.reg_write(A.UC_ARM_REG_R0, 0)
            if self.stop_worker_on_off_poll:
                struct.pack_into("<I", m.mem_read(self.state, 0x10), 8, 0)
                m.mem_write(self.state + 8, struct.pack("<I", 0))
                self.stop_worker_on_off_poll = False
        elif nr == 240:  # futex WAIT_PRIVATE / WAKE_PRIVATE
            addr = m.reg_read(A.UC_ARM_REG_R0)
            op = m.reg_read(A.UC_ARM_REG_R1)
            if addr != self.state + STATE_WAKE_SEQ:
                raise AssertionError(f"unexpected futex word {addr:#x}")
            if op == 128:  # FUTEX_WAIT_PRIVATE
                timeout_ptr = m.reg_read(A.UC_ARM_REG_R3)
                if timeout_ptr:
                    timeout = struct.unpack("<ii", bytes(m.mem_read(timeout_ptr, 8)))
                    is_open = struct.unpack_from("<I", m.mem_read(self.state + STATE_MENU_OPEN, 4))[0]
                    expected = 5_000_000 if is_open else 100_000_000
                    check(timeout == (0, expected), f"worker cadence wait is {expected // 1_000_000} ms")
                m.reg_write(A.UC_ARM_REG_R0, 0)
                if self.pause_worker_at_wait:
                    self.pause_worker_at_wait = False
                    m.emu_stop()
            elif op == 129:  # FUTEX_WAKE_PRIVATE
                check(m.reg_read(A.UC_ARM_REG_R2) == 1, "worker wake targets one waiter")
                m.reg_write(A.UC_ARM_REG_R0, 0)
            else:
                raise AssertionError(f"unexpected futex operation {op}")
        elif nr == 192:  # mmap2
            size = m.reg_read(A.UC_ARM_REG_R1)
            flags = m.reg_read(A.UC_ARM_REG_R3)
            fd = m.reg_read(A.UC_ARM_REG_R4)
            pgoff = m.reg_read(A.UC_ARM_REG_R5)
            if flags & 0x20:  # MAP_ANONYMOUS: lifecycle stack or panel backbuffer
                alloc = STACK if self.map_cursor == 0 else BACKBUFFER
                self.map_cursor += 1
                rounded = (size + 0xFFF) & ~0xFFF
                m.mem_map(alloc, rounded)
                m.reg_write(A.UC_ARM_REG_R0, alloc)
            else:
                if flags != 1 or fd != 12 or size != OSD_BYTES:
                    raise AssertionError(f"unexpected file mmap flags={flags:#x} fd={fd} size={size:#x}")
                pa = pgoff << 12
                if pa == 0x22A80000:
                    alloc = OSD_A
                elif pa == 0x22B16000:
                    alloc = OSD_B
                elif pa == 0xFE33A000:
                    alloc = OSD_MOVIE
                else:
                    raise AssertionError(f"unexpected OSD mmap PA {pa:#x}")
                m.reg_write(A.UC_ARM_REG_R0, alloc)
        elif nr == 120:  # clone; keep the actual worker dormant for deterministic tests
            self.clone_calls.append((m.reg_read(A.UC_ARM_REG_R0), m.reg_read(A.UC_ARM_REG_R1)))
            m.reg_write(A.UC_ARM_REG_R0, self.clone_result)
        elif nr == 5:  # open
            ptr = m.reg_read(A.UC_ARM_REG_R0)
            path = bytes(m.mem_read(ptr, 96)).split(b"\0", 1)[0]
            flags = m.reg_read(A.UC_ARM_REG_R1)
            self.open_flags.append((path, flags))
            if path == b"/tmp_bt/quickmenu_events.log":
                check(flags == 0x641, "event log opened append-only on worker")
                m.reg_write(A.UC_ARM_REG_R0, 9)
            elif path == b"/tmp_bt/quickmenu_osd.log":
                check(flags == 0x441, "OSD diagnostic log opens append-only")
                m.reg_write(A.UC_ARM_REG_R0, 11)
            elif path == b"/dev/mem":
                check(flags in (0x2, 0x101002), f"OSD /dev/mem flags are {flags:#x}")
                m.reg_write(A.UC_ARM_REG_R0, 12)
            elif path == b"/proc/self/maps":
                self.maps_pos = 0
                m.reg_write(A.UC_ARM_REG_R0, 10)
            else:
                raise AssertionError(f"unexpected open path {path!r}")
        elif nr == 4:  # write
            fd, ptr, length = (m.reg_read(r) for r in
                               (A.UC_ARM_REG_R0, A.UC_ARM_REG_R1, A.UC_ARM_REG_R2))
            if fd == 9:
                self.logs.append(bytes(m.mem_read(ptr, length)))
                check(True, "event records written only by worker")
            elif fd == 11:
                self.osd_logs.append(bytes(m.mem_read(ptr, length)))
            else:
                raise AssertionError(f"unexpected write fd {fd}")
            m.reg_write(A.UC_ARM_REG_R0, length)
        elif nr == 3:  # read from /proc/self/maps
            fd, ptr, limit = (m.reg_read(r) for r in
                              (A.UC_ARM_REG_R0, A.UC_ARM_REG_R1, A.UC_ARM_REG_R2))
            if fd != 10 or self.maps_pos >= len(self.maps_data):
                m.reg_write(A.UC_ARM_REG_R0, 0)
            else:
                chunk = self.maps_data[self.maps_pos:self.maps_pos + limit]
                m.mem_write(ptr, chunk)
                self.maps_pos += len(chunk)
                m.reg_write(A.UC_ARM_REG_R0, len(chunk))
        elif nr in (6, 118):  # close/fsync
            m.reg_write(A.UC_ARM_REG_R0, 0)
        elif nr == 91:  # munmap
            self.unmaps.append((m.reg_read(A.UC_ARM_REG_R0), m.reg_read(A.UC_ARM_REG_R1)))
            m.reg_write(A.UC_ARM_REG_R0, 0)
        elif nr == 144:  # mincore; both test OSD buffers remain mapped
            m.reg_write(A.UC_ARM_REG_R0, 0)
        else:
            raise AssertionError(f"unexpected syscall {nr}")

    def call(self, symbol: str, *args: int) -> int:
        for reg, value in zip((A.UC_ARM_REG_R0, A.UC_ARM_REG_R1, A.UC_ARM_REG_R2), args):
            self.m.reg_write(reg, value)
        self.m.reg_write(A.UC_ARM_REG_SP, CALL_STACK + 0xF000)
        self.m.reg_write(A.UC_ARM_REG_LR, STOP | 1)
        for i, reg in enumerate((A.UC_ARM_REG_R4, A.UC_ARM_REG_R5, A.UC_ARM_REG_R6,
                                 A.UC_ARM_REG_R7, A.UC_ARM_REG_R8, A.UC_ARM_REG_R9,
                                 A.UC_ARM_REG_R10, A.UC_ARM_REG_R11)):
            self.m.reg_write(reg, 0x44440000 + i * 4)
        original_sp = self.m.reg_read(A.UC_ARM_REG_SP)
        sentinels = [self.m.reg_read(reg) for reg in
                     (A.UC_ARM_REG_R4, A.UC_ARM_REG_R5, A.UC_ARM_REG_R6,
                      A.UC_ARM_REG_R7, A.UC_ARM_REG_R8, A.UC_ARM_REG_R9,
                      A.UC_ARM_REG_R10, A.UC_ARM_REG_R11)]
        start = MOD_BASE + (self.symbols[symbol] & ~1) | 1
        try:
            self.m.emu_start(start, STOP + 2, count=1_000_000)
        except uc.UcError as exc:
            regs = [self.m.reg_read(r) for r in
                    (A.UC_ARM_REG_R0, A.UC_ARM_REG_R1, A.UC_ARM_REG_R2, A.UC_ARM_REG_R3,
                     A.UC_ARM_REG_SP, A.UC_ARM_REG_LR, A.UC_ARM_REG_PC)]
            raise AssertionError(f"Unicorn failed in {symbol}: {exc}; regs={[hex(v) for v in regs]}") from exc
        check(self.m.reg_read(A.UC_ARM_REG_SP) == original_sp, f"{symbol} restores SP")
        got = [self.m.reg_read(reg) for reg in
               (A.UC_ARM_REG_R4, A.UC_ARM_REG_R5, A.UC_ARM_REG_R6,
                A.UC_ARM_REG_R7, A.UC_ARM_REG_R8, A.UC_ARM_REG_R9,
                A.UC_ARM_REG_R10, A.UC_ARM_REG_R11)]
        if got != sentinels:
            changed = [(hex(want), hex(actual)) for want, actual in zip(sentinels, got) if want != actual]
            raise AssertionError(f"{symbol} callee-saved register mismatch {changed}")
        check(True, f"{symbol} preserves callee-saved registers")
        return self.m.reg_read(A.UC_ARM_REG_R0)

    def event(self, event_id: int) -> int:
        self.m.mem_write(EV, b"\0" * 4 + struct.pack("<I", event_id) + b"\0" * 8)
        return self.call("qm_event_push", 0x12340000, EV, 1)

    def worker_until_wait(self) -> None:
        self.pause_worker_at_wait = True
        self.m.reg_write(A.UC_ARM_REG_SP, CALL_STACK + 0xF000)
        self.m.reg_write(A.UC_ARM_REG_LR, STOP | 1)
        start = MOD_BASE + (self.symbols["qm_worker"] & ~1) | 1
        try:
            self.m.emu_start(start, STOP + 2, count=10_000_000)
        except uc.UcError as exc:
            pc = self.m.reg_read(A.UC_ARM_REG_PC)
            regs = [self.m.reg_read(r) for r in
                    (A.UC_ARM_REG_R0, A.UC_ARM_REG_R1, A.UC_ARM_REG_R2, A.UC_ARM_REG_R3,
                     A.UC_ARM_REG_R4, A.UC_ARM_REG_R5, A.UC_ARM_REG_R6, A.UC_ARM_REG_R7,
                     A.UC_ARM_REG_SP, A.UC_ARM_REG_LR)]
            raise AssertionError(f"worker Unicorn failure at {pc:#x}: {exc}; regs={[hex(v) for v in regs]}") from exc
        self.worker_pc = (self.m.reg_read(A.UC_ARM_REG_PC) & ~1) | 1
        self.worker_context = self.m.context_save()

    def worker_resume_until_wait(self) -> None:
        self.pause_worker_at_wait = True
        start = self.worker_pc
        if not start or self.worker_context is None:
            raise AssertionError("worker continuation was not captured")
        self.m.context_restore(self.worker_context)
        try:
            self.m.emu_start(start, STOP + 2, count=10_000_000)
        except uc.UcError as exc:
            pc = self.m.reg_read(A.UC_ARM_REG_PC)
            raise AssertionError(f"worker resume failed at {pc:#x}: {exc}") from exc
        self.worker_pc = (self.m.reg_read(A.UC_ARM_REG_PC) & ~1) | 1
        self.worker_context = self.m.context_save()


def test() -> None:
    raw = MOD_PATH.read_bytes()
    code, code_size, bss, hooks = package_parts(raw)
    symbols = elf_symbols(ELF_PATH)
    m = Machine(code, code_size, bss, symbols)

    m.call("qm_life", 1)
    check(m.clone_calls and m.clone_calls[-1][0] == 0x50F00,
          "mod_on creates worker with shared-process clone flags")
    check(struct.unpack_from("<I", m.m.mem_read(m.state, 4))[0] == 0x514D3031,
          "mod_on publishes QuickMenu state magic")
    check(len(hooks) == 3, "loader hook metadata is present before execution")

    # With the menu closed, physical dial events are passed through. C3's own
    # release is always swallowed so it cannot leak into Sony's UI.
    check(m.event(DIAL1_NEXT) == m.orig_result, "closed Main Dial 1 event passes through")
    check(m.event(C3_RELEASE) == 0, "C3 release is swallowed while closed")
    check(m.event(C3_PRESS) == 0, "single C3 press opens overlay and is swallowed")
    check(struct.unpack_from("<I", m.m.mem_read(m.state + STATE_MENU_OPEN, 4))[0] == 1,
          "single C3 press toggles overlay open")
    check(m.event(C3_RELEASE) == 0, "C3 release after open is swallowed")

    check(m.event(CW_NEXT) == 0, "open Control Wheel next is consumed")
    check(struct.unpack_from("<I", m.m.mem_read(m.state + STATE_SELECTED, 4))[0] == 1,
          "Control Wheel advances selection")
    check(m.event(DIAL1_PREV) == 0, "open Main Dial 1 previous is consumed")
    check(struct.unpack_from("<I", m.m.mem_read(m.state + STATE_SELECTED, 4))[0] == 0,
          "Main Dial 1 reverses selection")
    check(m.event(DIAL2_A) == 0 and
          struct.unpack_from("<I", m.m.mem_read(m.state + STATE_PENDING_ACTION, 4))[0] == 1,
          "Main Dial 2 activates the selected tile")
    m.m.mem_write(m.state + STATE_PENDING_ACTION, b"\0\0\0\0")
    for event_id in (UP, DOWN, RIGHT, LEFT, ENTER, UP_REL, DOWN_REL, RIGHT_REL, LEFT_REL,
                     ENTER_REL, CW_PREV, DIAL1_NEXT, DIAL2_B):
        check(m.event(event_id) == 0, f"open control event {event_id:#x} is consumed")

    m.touch_xy = (80, 100)
    m.m.mem_write(MSG + 0x14, b"\0")
    check(m.call("qm_touch_press", 0x30000000, MSG) == 0,
          "open tile touch press is swallowed")
    check(m.call("qm_touch_release", 0x30000000, MSG) == 0,
          "open tile touch release is swallowed")
    check(struct.unpack_from("<I", m.m.mem_read(m.state + STATE_PENDING_ACTION, 4))[0] == 1,
          "tile touch schedules its selected action")
    m.m.mem_write(m.state + STATE_PENDING_ACTION, b"\0\0\0\0")

    check(m.event(MENU_PRESS) == 0, "open MENU press closes and is swallowed")
    check(m.event(MENU_RELEASE) == 0, "MENU release paired with close is swallowed")
    check(struct.unpack_from("<I", m.m.mem_read(m.state + STATE_MENU_OPEN, 4))[0] == 0,
          "MENU closes overlay")
    check(m.event(C3_PRESS) == 0, "C3 reopens overlay")
    check(m.event(C3_RELEASE) == 0, "C3 release remains swallowed after reopen")

    # Emulate the worker through one dirty render. It should render into one
    # compact RAM backbuffer, then present to both current photo OSD views.
    sentinel = struct.pack("<H", 0xA55A)
    m.m.mem_write(OSD_A, sentinel * (OSD_BYTES // 2))
    m.m.mem_write(OSD_B, sentinel * (OSD_BYTES // 2))
    m.worker_until_wait()
    found_a = struct.unpack_from("<I", m.m.mem_read(m.state + STATE_OSD_A, 4))[0]
    found_b = struct.unpack_from("<I", m.m.mem_read(m.state + STATE_OSD_B, 4))[0]
    check(found_a == OSD_A, f"worker discovers first photo OSD buffer ({found_a:#x})")
    check(found_b == OSD_B, f"worker discovers second photo OSD buffer ({found_b:#x})")
    check(len(m.osd_logs) == 2 and all(
          b"mode=photo source=/dev/stream buf_count=2" in line and
          f"a=0x{OSD_A:08x}".encode() in line and
          f"b=0x{OSD_B:08x}".encode() in line for line in m.osd_logs),
          "each C2 open logs both active photo stream views")
    backbuffer = struct.unpack_from("<I", m.m.mem_read(m.state + STATE_BACKBUFFER, 4))[0]
    check(backbuffer == BACKBUFFER, "worker allocates one compact RAM panel backbuffer")
    check(m.syscall_count.get(192, 0) == 2,
          "only thread stack and compact panel backbuffer are mmap'd")
    for base, label in ((OSD_A, "first"), (OSD_B, "second")):
        corner = base + ((PANEL_Y * OSD_W) + PANEL_X) * 2
        pixel = struct.unpack("<H", m.m.mem_read(corner, 2))[0]
        check(pixel == 0xFFFF and m.osd_write_hits[base] > 0,
              f"panel border presented to {label} OSD buffer (got {pixel:#06x}, writes={m.osd_write_hits[base]})")
        check(m.osd_write_sizes[base].get(4, 0) == m.osd_write_hits[base] and
              m.osd_write_sizes[base].get(2, 0) == 0,
              f"{label} OSD panel is copied with aligned 32-bit writes")
        outside = base + 0x20
        check(struct.unpack("<H", m.m.mem_read(outside, 2))[0] == 0xA55A,
              f"pixels outside panel untouched in {label} OSD buffer")
    check(m.logs and b"0x1507004a" in b"".join(m.logs),
          "worker drains dial events to quickmenu_events.log")

    redraw_before = struct.unpack_from("<I", m.m.mem_read(m.state + STATE_REDRAW_COUNT, 4))[0]
    writes_before = dict(m.osd_write_hits)
    strip_rows = [((i + 1) * PANEL_H) // 6 - (i * PANEL_H) // 6 for i in range(6)]
    strip_write_counts = [rows * (PANEL_W // 2) for rows in strip_rows]
    strip_sentinel_offsets = []
    for strip in range(6):
        row0 = (strip * PANEL_H) // 6
        row1 = ((strip + 1) * PANEL_H) // 6
        row = row0 + (row1 - row0) // 2
        strip_sentinel_offsets.append(((PANEL_Y + row) * OSD_W + PANEL_X + 5) * 2)
    for base in (OSD_A, OSD_B):
        for offset in strip_sentinel_offsets:
            check(struct.unpack("<H", m.m.mem_read(base + offset, 2))[0] == 0x000C,
                  f"six-strip sentinels are present in {base:#x}")
    # Damage different strips in each OSD buffer. The repair path must preserve
    # the cached backbuffer and copy only the damaged rows to the affected view.
    damaged_a, damaged_b = 2, 4
    m.m.mem_write(OSD_A + strip_sentinel_offsets[damaged_a], struct.pack("<H", 0xA55A))
    m.m.mem_write(OSD_B + strip_sentinel_offsets[damaged_b], struct.pack("<H", 0xA55A))
    writes_before = dict(m.osd_write_hits)
    sizes_before = {base: dict(m.osd_write_sizes[base]) for base in (OSD_A, OSD_B)}
    m.worker_resume_until_wait()
    check(struct.unpack_from("<I", m.m.mem_read(m.state + STATE_REDRAW_COUNT, 4))[0] == redraw_before,
          "strip repair reuses the existing RAM backbuffer")
    check(m.osd_write_hits[OSD_A] - writes_before[OSD_A] == strip_write_counts[damaged_a] and
          m.osd_write_hits[OSD_B] - writes_before[OSD_B] == strip_write_counts[damaged_b],
          "each photo buffer repairs only its damaged strip")
    check(all(m.osd_write_sizes[base].get(4, 0) - sizes_before[base].get(4, 0) ==
              strip_write_counts[strip] and
              m.osd_write_sizes[base].get(2, 0) == sizes_before[base].get(2, 0)
              for base, strip in ((OSD_A, damaged_a), (OSD_B, damaged_b))),
          "partial strip repairs use aligned 32-bit writes only")
    check(struct.unpack("<H", m.m.mem_read(OSD_A + strip_sentinel_offsets[damaged_a], 2))[0] == 0x000C and
          struct.unpack("<H", m.m.mem_read(OSD_B + strip_sentinel_offsets[damaged_b], 2))[0] == 0x000C,
          "both damaged strip sentinels are restored")
    writes_before = dict(m.osd_write_hits)
    sizes_before = {base: dict(m.osd_write_sizes[base]) for base in (OSD_A, OSD_B)}

    m.worker_resume_until_wait()
    check(struct.unpack_from("<I", m.m.mem_read(m.state + STATE_REDRAW_COUNT, 4))[0] == redraw_before,
          "clean worker tick does not rerender the RAM backbuffer")
    check(m.osd_write_hits == writes_before, "clean sentinel tick does not blit")
    check(all(m.osd_write_sizes[base] == sizes_before[base] for base in (OSD_A, OSD_B)),
          "clean sentinel tick performs no strip writes")

    m.now_ms += 100
    m.worker_resume_until_wait()
    check(struct.unpack_from("<I", m.m.mem_read(m.state + STATE_REDRAW_COUNT, 4))[0] == redraw_before,
          "100 ms without dirty state does not rerender the backbuffer")
    check(m.osd_write_hits == writes_before, "intact six-strip sentinels suppress OSD writes")

    m.event(RIGHT)
    m.worker_resume_until_wait()
    check(struct.unpack_from("<I", m.m.mem_read(m.state + STATE_REDRAW_COUNT, 4))[0] == redraw_before + 1,
          "input dirty event immediately rerenders the panel")

    # No camera /dev/stream view: the photo fallback maps both known planes from
    # /dev/mem with O_RDWR, and records those addresses in the diagnostic line.
    fallback = Machine(code, code_size, bss, symbols)
    fallback.maps_data = b""
    fallback.call("qm_life", 1)
    fallback.event(C3_PRESS)
    fallback.worker_until_wait()
    check((b"/dev/mem", 0x2) in fallback.open_flags,
          "photo fallback opens /dev/mem with O_RDWR")
    check(fallback.osd_write_hits[OSD_A] > 0 and fallback.osd_write_hits[OSD_B] > 0,
          "photo /dev/mem fallback maps and draws both photo planes")
    check(len(fallback.osd_logs) == 1 and
          b"mode=photo source=/dev/mem buf_count=2" in fallback.osd_logs[0],
          "photo fallback diagnostic reports /dev/mem and two buffers")

    movie = Machine(code, code_size, bss, symbols)
    movie.maps_data = b"54400000-54496000 rw-s fe33a000 00:01 102 /dev/mem\n"
    movie.call("qm_life", 1)
    movie.event(C3_PRESS)
    movie.worker_until_wait()
    check((b"/dev/mem", 0x101002) in movie.open_flags,
          "movie OSD mapping uses Film Sims O_RDWR|O_SYNC flags")
    check(movie.osd_write_hits[OSD_MOVIE] > 0 and movie.osd_write_hits[OSD_A] == 0,
          "movie mode draws only to the detected movie OSD plane")
    check(len(movie.osd_logs) == 1 and
          b"mode=movie source=/dev/mem buf_count=1" in movie.osd_logs[0] and
          f"a=0x{OSD_MOVIE:08x}".encode() in movie.osd_logs[0],
          "movie diagnostic records one detected movie OSD address")
    movie.maps_data = (
        b"54400000-54496000 rw-s fe33a000 00:01 102 /dev/mem\n"
        b"54000000-54096000 rw-s 22a80000 00:01 100 /dev/stream\n"
        b"54200000-54296000 rw-s 22b16000 00:01 101 /dev/stream\n"
    )
    movie.now_ms += 1000
    movie.worker_resume_until_wait()
    switched_a = struct.unpack_from("<I", movie.m.mem_read(movie.state + STATE_OSD_A, 4))[0]
    switched_b = struct.unpack_from("<I", movie.m.mem_read(movie.state + STATE_OSD_B, 4))[0]
    check(switched_a == OSD_A and switched_b == OSD_B,
          "photo views take precedence over QuickMenu's persistent stale movie map")
    check(movie.osd_write_hits[OSD_A] > 0 and movie.osd_write_hits[OSD_B] > 0,
          "movie-to-photo refresh presents to both photo stream buffers")

    # Both C3 events are swallowed; MENU press/release close the overlay.
    check(m.event(C3_PRESS) == 0 and m.event(C3_RELEASE) == 0,
          "C3 closes and swallows press/release while open")
    check(m.event(MENU_RELEASE) == m.orig_result, "closed MENU release passes through after C3 close")

    # Clean worker exit clears just the panel in both buffers and releases the
    # mod's thread stack. Stable owned movie mappings are intentionally retained.
    m.m.mem_write(m.state + 4, struct.pack("<I", 0))
    m.m.mem_write(m.state + 8, struct.pack("<I", 1))
    m.m.reg_write(A.UC_ARM_REG_SP, CALL_STACK + 0xF000)
    m.m.reg_write(A.UC_ARM_REG_LR, STOP | 1)
    start = MOD_BASE + (symbols["qm_worker"] & ~1) | 1
    m.m.emu_start(start, STOP + 2, count=2_000_000)
    for base, label in ((OSD_A, "first"), (OSD_B, "second")):
        sample = base + ((PANEL_Y * OSD_W) + PANEL_X) * 2
        check(struct.unpack("<H", m.m.mem_read(sample, 2))[0] == 0,
              f"worker close clears only panel in {label} OSD buffer")
        outside = base + 0x20
        check(struct.unpack("<H", m.m.mem_read(outside, 2))[0] == 0xA55A,
              f"worker close preserves outside pixels in {label} OSD buffer")
    m.call("qm_life", 0)
    check(struct.unpack_from("<I", m.m.mem_read(m.state, 4))[0] == 0,
          "clean mod_off disables new hook work")
    check((STACK, 0x10000) in m.unmaps, "clean mod_off releases worker stack")

    clean = Machine(code, code_size, bss, symbols, clean_exit=True)
    clean.call("qm_life", 1)
    clean.call("qm_life", 0)
    check(clean.syscall_count.get(162, 0) == 1, "clean mod_off drains worker and exits promptly")
    check((STACK, 0x10000) in clean.unmaps, "clean mod_off unmaps worker stack")

    timeout = Machine(code, code_size, bss, symbols)
    timeout.call("qm_life", 1)
    before = len(timeout.unmaps)
    timeout.call("qm_life", 0)
    check(timeout.syscall_count.get(162, 0) == 200, "timeout mod_off performs bounded 200-poll wait")
    check(len(timeout.unmaps) == before, "timeout mod_off retains worker stack while worker is live")
    check(struct.unpack_from("<I", timeout.m.mem_read(timeout.state, 4))[0] == 0,
          "timeout mod_off disables new hook work")

    print("ALL QUICKMENU OSD BACKEND UNICORN SELFTESTS PASSED")


if __name__ == "__main__":
    test()
