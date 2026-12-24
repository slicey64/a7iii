#!/usr/bin/env python3
"""Unicorn selftest for NativeHudTest's compile-time stage gate."""
from __future__ import annotations

import hashlib
import struct
import sys
from pathlib import Path

from elftools.elf.elffile import ELFFile
import unicorn as uc
from unicorn import arm_const as A

HERE = Path(__file__).resolve().parent
BUILD = HERE / "build"
MOD_PATH = (Path(sys.argv[1]) if len(sys.argv) > 1 and sys.argv[1] != "--selftest"
            else BUILD / "NativeHudTest.mod")
ELF_PATH = BUILD / "native_hud_test.elf"
SMOD_MAGIC = 0x444F4D53
MOD_BASE = 0x10000000
LIB_BASE = 0x08000000
LIB_BYTES = 0x00900000
STACK = 0x50000000
HEAP = 0x30000000
WIDGET = HEAP + 0x2000
VTABLE = HEAP + 0x1000
BITMAP = 0x32000000
GFX_IMAGE = 0x32001000
LAYER = 0x33000000
WIDGET_SYSTEM = 0x33001000
STOP = 0x4FFF0000
NHT_MAGIC = 0x4E485454
WIDTH, HEIGHT = 640, 480
PIXEL_BYTES = WIDTH * HEIGHT * 2

PROLOGUES = {
    0x005F3BAC: bytes.fromhex("b1f1ff3f2de9f04385b00446"),
    0x005F3C8C: bytes.fromhex("f0b500f1480485b006462046"),
    0x005F3EA6: bytes.fromhex("b0b50a4600af00f17c010446"),
    0x005F6762: bytes.fromhex("b0b5044600af09b1fff705ff"),
    0x00611C32: bytes.fromhex("80b500afbde8804001f03fbb"),
    0x006132BC: bytes.fromhex("80b5012300af438480bdc069"),
    0x0081CF64: bytes.fromhex("b0b500af0446fff7efff30b1"),
    0x0081D13A: bytes.fromhex("b0b500af0446fff788ff30b1"),
    0x00611C40: bytes.fromhex("90b583b0044602af50b940f2"),
}


def check(condition: bool, message: str) -> None:
    if not condition:
        raise AssertionError(message)
    print("  PASS:", message)


def fnv1a(data: bytes) -> int:
    value = 0x811C9DC5
    for byte in data:
        value = ((value ^ byte) * 0x01000193) & 0xFFFFFFFF
    return value


def read_symbols(path: Path) -> dict[str, int]:
    with path.open("rb") as stream:
        elf = ELFFile(stream)
        section = elf.get_section_by_name(".symtab")
        assert section is not None
        return {sym.name: int(sym["st_value"]) for sym in section.iter_symbols() if sym.name}


def read_package(path: Path):
    raw = path.read_bytes()
    magic, version, flags, name, code_size, fnv, bss_size, on_off, off_off, hook_count = struct.unpack_from(
        "<III32sIIIIII", raw, 0
    )
    check(magic == SMOD_MAGIC and version == 2, "SMOD v2 header")
    check(name.split(b"\0", 1)[0] == b"Native HUD Test", "unique display name")
    check(len(raw) % 4 == 0, f"4-byte module alignment ({len(raw)} B)")
    check(flags == 0 and hook_count == 0, "RAM-only lifecycle module has no hooks or relocation trailer")
    check(bss_size == 64 and on_off != 0 and off_off == on_off, "64-byte BSS and ON/OFF lifecycle entry")
    code_off = 68
    code = raw[code_off:code_off + code_size]
    check(len(code) == code_size and fnv1a(code) == fnv, "code bounds and FNV-1a")
    check(not raw[code_off + code_size:], "no appended persistent/hook data")
    return raw, code, code_size, bss_size, on_off, off_off


class Machine:
    def __init__(self, code: bytes, code_size: int, bss_size: int, symbols: dict[str, int],
                 *, bad_guard: int | None = None):
        self.code_size = code_size
        self.bss_size = bss_size
        self.symbols = symbols
        self.logs: list[bytes] = []
        self.log_buffers = {4: bytearray()}
        self.fsyncs: list[int] = []
        self.open_paths: list[tuple[bytes, int]] = []
        self.syscalls: dict[int, int] = {}
        self.proc_data: dict[int, bytes] = {}
        self.proc_pos: dict[int, int] = {}
        self.native_calls: list[tuple[int, tuple[int, ...]]] = []
        self.create_image_args: tuple[int, int, int] | None = None
        self.active_values: list[int] = []
        self.unlock_count = 0
        self.lock_count = 0
        self.slot23_count = 0
        self.invalidate_count = 0
        self.dirty_calls: list[int] = []
        self.expected_prologues = dict(PROLOGUES)
        if bad_guard is not None:
            altered = bytearray(self.expected_prologues[bad_guard])
            altered[0] ^= 0x01
            self.expected_prologues[bad_guard] = bytes(altered)

        self.m = uc.Uc(uc.UC_ARCH_ARM, uc.UC_MODE_THUMB)
        self.m.reg_write(A.UC_ARM_REG_C1_C0_2, 0xF << 20)
        self.m.reg_write(A.UC_ARM_REG_FPEXC, 0x40000000)
        self.m.mem_map(MOD_BASE, 0x10000)
        self.m.mem_write(MOD_BASE, code)
        self.m.mem_map(LIB_BASE, LIB_BYTES)
        self.m.mem_map(STACK, 0x20000)
        self.m.mem_map(HEAP, 0x10000)
        self.m.mem_map(STOP, 0x1000)
        for va, prologue in self.expected_prologues.items():
            self.m.mem_write(LIB_BASE + va, prologue)
        self.m.mem_write(VTABLE + 23 * 4, struct.pack("<I", LIB_BASE + 0x005F3EA7))
        self.maps_data = (
            f"{LIB_BASE:08x}-{LIB_BASE + LIB_BYTES:08x} r-xp 00000000 00:00 7 "
            "/home/fw/libObj.so\n"
        ).encode("ascii")
        self.state = MOD_BASE + symbols["__smod_bss"]
        check(self.state + bss_size <= MOD_BASE + 0x10000, "BSS address lies in mapped module region")
        self._install_api_hooks()
        self.m.hook_add(uc.UC_HOOK_CODE, self._code_hook)
        self.m.hook_add(uc.UC_HOOK_INTR, self._intr_hook)
        self.m.hook_add(uc.UC_HOOK_MEM_UNMAPPED, self._unmapped)

    def _unmapped(self, m, _access, address, _size, _value, _):
        raise AssertionError(f"Unicorn unmapped access at {address:#x}, PC={m.reg_read(A.UC_ARM_REG_PC):#x}")

    def _install_api_hooks(self) -> None:
        def hook(offset: int, callback):
            self.api_hooks[LIB_BASE + (offset & ~1)] = callback

        self.api_hooks: dict[int, object] = {}
        hook(0x005E5DC1, self._constant(WIDGET_SYSTEM))
        hook(0x005E7AE1, self._constant(0))
        hook(0x005E5FD9, self._constant(LAYER))
        hook(0x005E41BF, self._set_active)
        hook(0x0060D6B1, self._constant(0xA7D40401))
        hook(0x00145F8D, self._cache_ctor)
        hook(0x00145ADD, self._void_call)
        hook(0x005E259D, self._widget_layer)
        hook(0x005E24ED, self._widget_pos)
        hook(0x005E2AB9, self._widget_size)
        hook(0x0082071B, self._param_ctor)
        hook(0x005DF609, self._create_image)
        hook(0x0081CF65, self._constant(GFX_IMAGE))
        hook(0x0081D13B, self._constant(0x12345678))
        hook(0x00611C41, self._constant(BITMAP))
        hook(0x0064F9F9, self._lock_bits)
        hook(0x0064FB23, self._row_pixels)
        hook(0x0064FA09, self._unlock_bits)
        hook(0x005F3BAD, self._void_call)
        hook(0x005F3C8D, self._void_call)
        hook(0x005F3EA7, self._slot23)
        hook(0x005F6763, self._invalidate)
        hook(0x00611C33, self._dirty_call)
        hook(0x006132BD, self._dirty_call)

    def _ret(self, m, value: int = 0) -> None:
        m.reg_write(A.UC_ARM_REG_R0, value & 0xFFFFFFFF)
        m.reg_write(A.UC_ARM_REG_PC, m.reg_read(A.UC_ARM_REG_LR))

    def _constant(self, value: int):
        def callback(m, _args):
            self._ret(m, value)
        return callback

    def _args(self, m) -> tuple[int, ...]:
        return tuple(m.reg_read(reg) for reg in
                     (A.UC_ARM_REG_R0, A.UC_ARM_REG_R1, A.UC_ARM_REG_R2, A.UC_ARM_REG_R3))

    def _record(self, m, address: int) -> tuple[int, ...]:
        args = self._args(m)
        self.native_calls.append((address - LIB_BASE, args))
        return args

    def _set_active(self, m, _args):
        args = self._record(m, m.reg_read(A.UC_ARM_REG_PC) & ~1)
        self.active_values.append(args[1])
        self._ret(m, 0)

    def _cache_ctor(self, m, _args):
        args = self._record(m, m.reg_read(A.UC_ARM_REG_PC) & ~1)
        self.m.mem_write(args[0] + 0x164, struct.pack("<I", VTABLE))
        self._ret(m, 0)

    def _void_call(self, m, _args):
        self._record(m, m.reg_read(A.UC_ARM_REG_PC) & ~1)
        self._ret(m, 0)

    def _widget_layer(self, m, _args):
        args = self._record(m, m.reg_read(A.UC_ARM_REG_PC) & ~1)
        check(struct.unpack("<I", bytes(m.mem_read(args[1], 4)))[0] == 0xA7D40401,
              "widget attached to dedicated layer ID")
        self._ret(m)

    def _widget_pos(self, m, _args):
        args = self._record(m, m.reg_read(A.UC_ARM_REG_PC) & ~1)
        check(bytes(m.mem_read(args[1], 8)) == bytes(8), "widget positioned at origin")
        self._ret(m)

    def _widget_size(self, m, _args):
        args = self._record(m, m.reg_read(A.UC_ARM_REG_PC) & ~1)
        check(args[1] == 0x44200000 and args[2] == 0x43F00000, "widget size is 640x480")
        self._ret(m)

    def _param_ctor(self, m, _args):
        args = self._record(m, m.reg_read(A.UC_ARM_REG_PC) & ~1)
        param, width, height, fmt = args
        self.create_image_args = (width & 0xFFFF, height & 0xFFFF, fmt)
        for offset, value, size in ((0, width, 2), (8, width, 2), (2, height, 2),
                                    (10, height, 2), (4, fmt, 4)):
            m.mem_write(param + offset, int(value).to_bytes(size, "little"))
        self._ret(m)

    def _create_image(self, m, _args):
        args = self._record(m, m.reg_read(A.UC_ARM_REG_PC) & ~1)
        self._ret(m, 1)

    def _lock_bits(self, m, _args):
        args = self._record(m, m.reg_read(A.UC_ARM_REG_PC) & ~1)
        check(args[1] == 0xFFFFFFFF, "bitmap lock requests default plane (-1)")
        m.mem_write(args[2], struct.pack("<I", PIXELS))
        self.lock_count += 1
        self._ret(m, 0)

    def _row_pixels(self, m, _args):
        args = self._record(m, m.reg_read(A.UC_ARM_REG_PC) & ~1)
        m.mem_write(args[1], struct.pack("<H", WIDTH))
        self._ret(m, 0)

    def _unlock_bits(self, m, _args):
        self._record(m, m.reg_read(A.UC_ARM_REG_PC) & ~1)
        self.unlock_count += 1
        self._ret(m, 0)

    def _slot23(self, m, _args):
        self._record(m, m.reg_read(A.UC_ARM_REG_PC) & ~1)
        self.slot23_count += 1
        self._ret(m, 0)

    def _invalidate(self, m, _args):
        self._record(m, m.reg_read(A.UC_ARM_REG_PC) & ~1)
        self.invalidate_count += 1
        self._ret(m, 0)

    def _dirty_call(self, m, _args):
        self._record(m, m.reg_read(A.UC_ARM_REG_PC) & ~1)
        self.dirty_calls.append(m.reg_read(A.UC_ARM_REG_PC) & ~1)
        self._ret(m, 0)

    def _code_hook(self, m, address: int, _size: int, _):
        if address == STOP:
            m.emu_stop()
            return
        callback = self.api_hooks.get(address)
        if callback is not None:
            callback(m, self._args(m))

    def _intr_hook(self, m, _intno: int, _):
        nr = m.reg_read(A.UC_ARM_REG_R7)
        self.syscalls[nr] = self.syscalls.get(nr, 0) + 1
        if nr == 5:  # open
            path_ptr = m.reg_read(A.UC_ARM_REG_R0)
            path = bytes(m.mem_read(path_ptr, 128)).split(b"\0", 1)[0]
            flags = m.reg_read(A.UC_ARM_REG_R1)
            self.open_paths.append((path, flags))
            if path == b"/proc/self/maps":
                check(flags == 0, "maps file opened read-only")
                self.proc_data[3] = self.maps_data
                self.proc_pos[3] = 0
                m.reg_write(A.UC_ARM_REG_R0, 3)
            elif path == b"/tmp_bt/native_hud_test.log":
                check(flags == 0x441, "diagnostic log opened create+append")
                m.reg_write(A.UC_ARM_REG_R0, 4)
            else:
                raise AssertionError(f"unexpected open path {path!r}")
        elif nr == 3:  # read
            fd, out, limit = (m.reg_read(reg) for reg in
                              (A.UC_ARM_REG_R0, A.UC_ARM_REG_R1, A.UC_ARM_REG_R2))
            check(fd in self.proc_data, "proc maps read uses expected descriptor")
            data = self.proc_data[fd]
            pos = self.proc_pos[fd]
            chunk = data[pos:pos + limit]
            self.proc_pos[fd] = pos + len(chunk)
            if chunk:
                m.mem_write(out, chunk)
            m.reg_write(A.UC_ARM_REG_R0, len(chunk))
        elif nr == 4:  # write
            fd, ptr, length = (m.reg_read(reg) for reg in
                               (A.UC_ARM_REG_R0, A.UC_ARM_REG_R1, A.UC_ARM_REG_R2))
            check(fd in self.log_buffers, "status lines written to a configured trace sink")
            payload = bytes(m.mem_read(ptr, length))
            self.logs.append(payload)
            self.log_buffers[fd].extend(payload)
            m.reg_write(A.UC_ARM_REG_R0, length)
        elif nr == 118:  # fsync
            fd = m.reg_read(A.UC_ARM_REG_R0)
            check(fd in self.log_buffers, "fsync targets a configured trace sink")
            self.fsyncs.append(fd)
            m.reg_write(A.UC_ARM_REG_R0, 0)
        elif nr == 6:  # close
            fd = m.reg_read(A.UC_ARM_REG_R0)
            self.proc_data.pop(fd, None)
            self.proc_pos.pop(fd, None)
            m.reg_write(A.UC_ARM_REG_R0, 0)
        elif nr == 192:  # mmap2 anonymous page for GEN_CacheInsImg
            args = tuple(m.reg_read(reg) for reg in
                         (A.UC_ARM_REG_R0, A.UC_ARM_REG_R1, A.UC_ARM_REG_R2,
                          A.UC_ARM_REG_R3, A.UC_ARM_REG_R4, A.UC_ARM_REG_R5))
            check(args == (0, 0x1000, 3, 0x22, 0xFFFFFFFF, 0), "widget allocation is one anonymous RAM page")
            m.reg_write(A.UC_ARM_REG_R0, WIDGET)
        else:
            raise AssertionError(f"unexpected syscall {nr}")

    def call_lifecycle(self, entry: int, on: int) -> None:
        before_sp = STACK + 0x1F000
        self.m.reg_write(A.UC_ARM_REG_SP, before_sp)
        self.m.reg_write(A.UC_ARM_REG_LR, STOP | 1)
        self.m.reg_write(A.UC_ARM_REG_R0, on)
        start = MOD_BASE + (entry & ~1) | 1
        try:
            self.m.emu_start(start, STOP + 2, count=2_000_000)
        except uc.UcError as exc:
            regs = [self.m.reg_read(reg) for reg in
                    (A.UC_ARM_REG_R0, A.UC_ARM_REG_R1, A.UC_ARM_REG_R2,
                     A.UC_ARM_REG_R3, A.UC_ARM_REG_SP, A.UC_ARM_REG_PC)]
            raise AssertionError(f"Unicorn failed in nht_life(on={on}): {exc}; regs={list(map(hex, regs))}") from exc
        check(self.m.reg_read(A.UC_ARM_REG_SP) == before_sp, f"nht_life({on}) restores SP")

    def log_text(self) -> str:
        return b"".join(self.logs).decode("ascii", errors="replace")


def run_selftest() -> None:
    raw, code, code_size, bss_size, on_off, off_off = read_package(MOD_PATH)
    check(hashlib.sha256(raw).hexdigest() == hashlib.sha256(BUILD.joinpath("NativeHudTest.mod").read_bytes()).hexdigest(),
          "selected module matches just-built artifact")
    symbols = read_symbols(ELF_PATH)
    check((symbols["nht_life"] & ~1) == (on_off & ~1), "SMOD lifecycle points to nht_life")

    source = (HERE / "native_hud_test.c").read_text(encoding="utf-8")
    check("#define NHT_STOP_STAGE 1" in source,
          "source default compile-time gate is Stage 1")

    m = Machine(code, code_size, bss_size, symbols)
    m.call_lifecycle(on_off, 1)
    log = m.log_text()
    check("prologue_guards=PASS" in log and "stage1_ok=1\n" in log,
          "runtime guards and Stage 1 setup complete")
    check(f"libObj_base=0x{LIB_BASE:08x}" in log, "libObj load bias resolved from /proc/self/maps")
    check("layer_ptr=0x33000000" in log and "widget_ptr=0x30002000" in log,
          "Stage 1 creates the layer and maps the widget")
    check(m.active_values == [0], "Stage 1 leaves the layer inactive")
    expected_native_calls = [0x005E41BE, 0x00145F8C, 0x005E259C,
                             0x005E24EC, 0x005E2AB8, 0x00145ADC]
    check([address for address, _ in m.native_calls] == expected_native_calls,
          "Stage 1 calls only set_active(0), cache constructor, and widget setup methods")
    check(m.create_image_args is None and m.lock_count == 0 and m.unlock_count == 0 and
          m.slot23_count == 0 and m.invalidate_count == 0 and not m.dirty_calls,
          "Stage 1 stops before createImage, bitmap lock, commit, and activation")
    check(m.syscalls.get(120, 0) == 0 and m.syscalls.get(162, 0) == 0,
          "no background thread, polling, or sleep syscall")
    expected_checkpoint_counts = {
        "step=01_base": 1,
        "step=02_guards": 1,
        "step=03_ws": 1,
        "step=04_layer": 1,
        "step=05_ctor": 1,
        "pre_ws_get": 1,
        "pre_id_gen": 1,
        "pre_get_layer": 1,
        "pre_create_layer": 1,
        "pre_set_active0": 1,
        "pre_mmap": 1,
        "pre_cache_ctor": 1,
        "pre_widget_attach": 4,
        "stage1_ok=1": 1,
    }
    expected_checkpoint_total = sum(expected_checkpoint_counts.values())
    sink_text = bytes(m.log_buffers[4]).decode("ascii", errors="replace")
    check(all(sink_text.count(marker) >= count
              for marker, count in expected_checkpoint_counts.items()),
          "Stage 1 pre-call checkpoints are present in the temporary log")
    check(m.fsyncs.count(4) >= expected_checkpoint_total,
          "the temporary log is fsynced at every Stage 1 checkpoint")
    check({path for path, _ in m.open_paths} ==
          {b"/proc/self/maps", b"/tmp_bt/native_hud_test.log"},
          "Stage 1 uses only /tmp_bt/native_hud_test.log and /proc/self/maps")

    state_words = struct.unpack("<8I", bytes(m.m.mem_read(m.state, 32)))
    check(state_words[0] == NHT_MAGIC and state_words[1] == 0 and state_words[3] == WIDGET,
          "persistent BSS records the inactive Stage 1 widget and magic")

    m.call_lifecycle(off_off, 0)
    off_log = m.log_text()
    check(m.active_values == [0, 0], "OFF keeps the Stage 1 layer inactive")
    check("layer_deactivated=1" in off_log, "OFF status appended to native HUD log")
    check(m.syscalls.get(120, 0) == 0 and m.syscalls.get(162, 0) == 0,
          "OFF remains synchronous with no worker or polling")

    bad = Machine(code, code_size, bss_size, symbols, bad_guard=0x005F3EA6)
    bad.call_lifecycle(on_off, 1)
    bad_log = bad.log_text()
    check("prologue_guards=FAIL" in bad_log and "status=abort" in bad_log,
          "mismatched A7 prologue aborts cleanly with a diagnostic")
    check(not bad.native_calls and not bad.active_values,
          "guard failure occurs before any native API call or layer activation")
    print("SELFTEST PASS: Stage 1 layer/widget setup, pre-call checkpoints, no image/commit calls, OFF, and guard-abort paths")


def main() -> int:
    if len(sys.argv) > 1 and sys.argv[-1] == "--selftest":
        run_selftest()
        return 0
    raw, code, code_size, bss_size, on_off, off_off = read_package(MOD_PATH)
    print(f"SMOD PASS: {len(raw)} B, code={code_size} B, BSS={bss_size} B, ON/OFF={on_off:#x}/{off_off:#x}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
