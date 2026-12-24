#!/usr/bin/env python3
"""SMOD/RLC1, PRH1 and callback-state selftest for GpuBlitTest (no hardware)."""
from __future__ import annotations

import hashlib
import struct
from pathlib import Path

from capstone import Cs, CS_ARCH_ARM, CS_MODE_THUMB, CS_MODE_LITTLE_ENDIAN
from capstone.arm import ARM_INS_VLDR, ARM_INS_VSTR
from elftools.elf.elffile import ELFFile
import unicorn as uc
from unicorn import arm_const as A

HERE = Path(__file__).resolve().parent
BUILD = HERE / "build"
MOD = BUILD / "GpuBlitTest.mod"
ELF = BUILD / "GpuBlitTest.elf"
LIB_SHA256 = "1117453a969c9dedeb9bf6b006514fd9c2644a79085590a797189df109d64d23"
LIB_OBJ = Path("/home/brennan/a7iii/nflasha15_ext/lib/libObj.so")
REF_BASE = 0x062C0000
LIBOBJ_RANGE = (0x062C0000, 0x075B0000)
STOP = 0x5F000000
STACK_BASE = 0x40000000
STACK_TOP = STACK_BASE + 0x10000
GE = 0x31000000
CANVAS = 0x32000000
PREV_PAGE = 0x33000000
HUB_PAGE = 0x34000000
MOD_BASE_1 = 0x50000000
MOD_BASE_2 = 0x51000000
PRH_MAGIC = 0x31485250
PRH_CODE_OFF = 0x40
PRH_SLOT_OFF = 8
PRH_CB_OFF = 0x22C
PRH_ENABLED_OFF = 0x231
SYS_OFF = 0x005E1078
POST_OFF = 0x005E1426
CANVAS_OFF = 0x0060DFB0
BEGIN_OFF = 0x006120E8
END_OFF = 0x0061211E
FILL_OFF = 0x00812344
SYS_FP = bytes.fromhex("03 4b 04 4a 7b 44 80 b5 00 af 9b 58 18 68 80 bd")
POST_FP = bytes.fromhex("90 f8 31 32 b0 b5 05 46 00 af 9b b1 d0 f8 2c 32")
FILL_FP = bytes.fromhex("2d e9 f0 41 82 b0 0d 46 02 af 04 46 90 f8 04 14")
API_OFFS = (SYS_OFF, POST_OFF, CANVAS_OFF, BEGIN_OFF, END_OFF, FILL_OFF)
API_REFS = (0x068A1079, 0x068A1427, 0x068CDFB1, 0x068D20E9, 0x068D211F, 0x06AD2345)


def check(ok: bool, message: str) -> None:
    if not ok:
        raise AssertionError(message)
    print("ok:", message)


def fnv1a(data: bytes) -> int:
    value = 0x811C9DC5
    for byte in data:
        value = ((value ^ byte) * 0x01000193) & 0xFFFFFFFF
    return value


def sym_value(elf: ELFFile, name: str) -> int:
    symtab = elf.get_section_by_name(".symtab")
    for sym in symtab.iter_symbols():
        if sym.name == name:
            return int(sym["st_value"])
    raise AssertionError(f"ELF symbol not found: {name}")


def parse_mod(raw: bytes) -> dict:
    magic, ver, flags, name, code_len, code_fnv, bss, on_off, off_off, hook_count = struct.unpack_from(
        "<III32s6I", raw, 0
    )
    check(len(raw) % 4 == 0, f"SMOD length aligned ({len(raw)} B)")
    check(magic == 0x444F4D53 and ver == 2, "SMOD v2 header")
    check(name.split(b"\0", 1)[0] == b"GPU Blit Test", "display name")
    check(flags & 4 and not (flags & 8), f"RLC1 set and AUTO_ON clear (flags={flags:#x})")
    check(hook_count == 0, "no patched hooks")
    check(bss == 64, "64-byte BSS")
    check(on_off and on_off == off_off and on_off & 1, "ON/OFF use the same Thumb lifecycle entry")
    code_start = 68
    code_end = code_start + code_len
    code = bytearray(raw[code_start:code_end])
    check(len(code) == code_len and code_len % 4 == 0, f"code length aligned ({code_len} B)")
    check(fnv1a(code) == code_fnv, "SMOD code FNV-1a")
    tail = raw[code_end:]
    check(tail[:4] == b"RLC1", "RLC1 trailer present")
    _, nlib, nrel = struct.unpack_from("<4sHH", tail, 0)
    pos = 8
    libs = []
    for _ in range(nlib):
        lo, hi, lib_name = struct.unpack_from("<II24s", tail, pos)
        libs.append((lo, hi, lib_name.split(b"\0", 1)[0].decode("ascii")))
        pos += 32
    relocs = []
    for _ in range(nrel):
        word = struct.unpack_from("<I", tail, pos)[0]
        relocs.append((word >> 24, word & 0xFFFFFF))
        pos += 4
    checksum = struct.unpack_from("<I", tail, pos)[0]
    check(fnv1a(tail[:pos]) == checksum, "RLC1 checksum")
    check(nlib == 1 and libs[0][2] == "libObj.so", "one libObj.so relocation library")
    check(nrel == len(API_REFS), f"six API table relocation words ({nrel})")
    for lib_idx, off in relocs:
        check(lib_idx < nlib and off + 4 <= code_len, f"RLC1 relocation bounds ({off:#x})")
        old = struct.unpack_from("<I", code, off)[0]
        lo, hi, name_s = libs[lib_idx]
        check(name_s == "libObj.so" and lo <= (old & ~1) < hi,
              f"RLC1 word {off:#x} points into libObj.so")
    api_values = [struct.unpack_from("<I", code, off)[0] for _, off in relocs]
    check(api_values == list(API_REFS), "RLC1 table contains the six exact FW 4.04 API targets")
    check(tail[pos + 4:] == b"", "RLC1 is the only trailer")
    return {"flags": flags, "code": code, "code_len": code_len, "bss": bss,
            "entry": on_off, "libs": libs, "relocs": relocs}


def capstone_checks(parsed: dict) -> tuple[int, int, int]:
    with ELF.open("rb") as f:
        elf = ELFFile(f)
        text = elf.get_section_by_name(".text")
        symtab = elf.get_section_by_name(".symtab")
        text_idx = next(i for i in range(elf.num_sections()) if elf.get_section(i).name == ".text")
        markers = sorted((int(s["st_value"]), s.name[:2]) for s in symtab.iter_symbols()
                         if s.name in ("$t", "$d") and s["st_shndx"] == text_idx)
        text_bytes = text.data()
        callback_off = sym_value(elf, "gpu_post_render_callback")
        callback_size = next(s["st_size"] for s in symtab.iter_symbols()
                             if s.name == "gpu_post_render_callback")
        body_off = sym_value(elf, "gpu_post_render_body")
        life_off = sym_value(elf, "gpu_life")
        blob_start = sym_value(elf, "prh_dispatcher_blob_start")
        blob_end = sym_value(elf, "prh_dispatcher_blob_end")
        copy_off = sym_value(elf, "prh_dispatcher_copy")

    md = Cs(CS_ARCH_ARM, CS_MODE_THUMB | CS_MODE_LITTLE_ENDIAN)
    ranges = []
    for i, (start, kind) in enumerate(markers):
        end = markers[i + 1][0] if i + 1 < len(markers) else len(text_bytes)
        if kind == "$t" and start < end:
            ranges.append((start, end))
    bad = []
    for start, end in ranges:
        for ins in md.disasm(text_bytes[start:end], start):
            if ins.mnemonic.startswith("v") or ins.id in (ARM_INS_VLDR, ARM_INS_VSTR):
                bad.append((ins.address, ins.mnemonic))
    check(bool(ranges) and not bad, "Capstone found no VFP/NEON in module Thumb ranges")

    blob = bytes(text_bytes[blob_start:blob_end])
    check(blob and len(blob) % 2 == 0, f"dispatcher blob is halfword-sized ({len(blob)} B)")
    insns = list(md.disasm(blob, blob_start))
    check(insns and insns[-1].mnemonic == "bx" and insns[-1].op_str == "lr",
          "dispatcher ends with BX LR")
    check(sum(1 for x in insns if x.mnemonic == "blx" and x.op_str == "r3") == 1,
          "dispatcher has one indirect callback call site")
    check(any(x.mnemonic == "movs" and x.op_str == "r6, #9" for x in insns),
          "dispatcher loop count is nine (prev_cb plus eight slots)")
    check(any(x.mnemonic == "msr" and "apsr_nzcvq" in x.op_str.lower() for x in insns),
          "dispatcher restores APSR flags")
    copy_start = copy_off & ~1
    copy_ins = list(md.disasm(text_bytes[copy_start:copy_start + 32], copy_start))
    check(any((x.mnemonic.startswith("adr") or x.mnemonic == "addw") and "pc" in x.op_str
              for x in copy_ins),
          "dispatcher copier uses PC-relative source")
    cb_start = callback_off & ~1
    cb_ins = list(md.disasm(text_bytes[cb_start:cb_start + callback_size], cb_start))
    cb_names = [x.mnemonic for x in cb_ins]
    check(cb_names[0] == "push" and "mrs" in cb_names and "bl" in cb_names and
          "msr" in cb_names and cb_names[-1] == "bx" and cb_ins[-1].op_str == "lr",
          "callback wrapper saves and restores APSR and returns through LR")
    check(callback_off & 1 and body_off & 1 and life_off & 1, "lifecycle and callback entries are Thumb")
    return callback_off, life_off, blob_end - blob_start


class Harness:
    def __init__(self, parsed: dict, lib_delta: int, mismatch: str | None = None):
        self.parsed = parsed
        self.lib_delta = lib_delta
        self.lib_base = REF_BASE + lib_delta
        self.mismatch = mismatch
        self.uc = uc.Uc(uc.UC_ARCH_ARM, uc.UC_MODE_THUMB)
        self.uc.mem_map(STACK_BASE, 0x10000)
        self.uc.mem_map(GE, 0x1000)
        self.uc.mem_map(CANVAS, 0x1000)
        self.uc.mem_map(PREV_PAGE, 0x1000)
        self.uc.mem_map(HUB_PAGE, 0x1000)
        self.uc.mem_map(STOP & ~0xFFF, 0x1000)
        for off in (SYS_OFF, CANVAS_OFF, BEGIN_OFF, FILL_OFF):
            self.uc.mem_map((self.lib_base + off) & ~0xFFF, 0x1000)
        self.uc.mem_write(PREV_PAGE, bytes.fromhex("00200021022003217047"))
        self.uc.mem_write(GE + PRH_CB_OFF, struct.pack("<I", PREV_PAGE | 1))
        self.uc.mem_write(GE + PRH_ENABLED_OFF, b"\0")
        self.uc.mem_write(CANVAS + 0x404, b"\0")

        sys_addr = self.lib_base + SYS_OFF
        post_addr = self.lib_base + POST_OFF
        self.uc.mem_write(sys_addr, SYS_FP)
        self.uc.mem_write(post_addr, POST_FP)
        self.uc.mem_write(self.lib_base + FILL_OFF, FILL_FP)
        if mismatch == "sysget":
            self.uc.mem_write(sys_addr, bytes([SYS_FP[0] ^ 1]) + SYS_FP[1:])
        if mismatch == "postrender":
            self.uc.mem_write(post_addr, bytes([POST_FP[0] ^ 1]) + POST_FP[1:])

        code = bytearray(parsed["code"])
        for lib_idx, off in parsed["relocs"]:
            lo, hi, name = parsed["libs"][lib_idx]
            old = struct.unpack_from("<I", code, off)[0]
            check(name == "libObj.so" and lo <= (old & ~1) < hi,
                  f"base {lib_delta:#x}: reloc source is in libObj range")
            struct.pack_into("<I", code, off, (old + lib_delta) & 0xFFFFFFFF)
        self.code = bytes(code)
        self._map_module = self._map_module_impl
        self._map_module(MOD_BASE_1)
        self.callback_off = 0
        self.life_off = parsed["entry"]
        with ELF.open("rb") as f:
            elf = ELFFile(f)
            self.callback_off = sym_value(elf, "gpu_post_render_callback")
            self.blob_start_off = sym_value(elf, "prh_dispatcher_blob_start")
            self.blob_end_off = sym_value(elf, "prh_dispatcher_blob_end")

        self.canvas_null = False
        self.draw_calls: list[tuple[int, bytes, tuple[int, int, int, int]]] = []
        self.begin_calls = 0
        self.end_calls = 0
        self.prev_calls = 0
        self.sysget_calls = 0
        self.mmap_calls = 0
        self.nanosleeps: list[tuple[int, int]] = []
        self.affinity_sets: list[int] = []
        self.cacheflushes: list[tuple[int, int]] = []
        self.open_count = 0
        self.write_count = 0
        self.log_chunks: list[bytes] = []
        self.fd = 7
        self.stop_seen = False
        self.uc.hook_add(uc.UC_HOOK_INTR, self._on_svc)
        self.uc.hook_add(uc.UC_HOOK_CODE, self._on_code)

    def _map_module_impl(self, base: int) -> None:
        size = (self.parsed["code_len"] + self.parsed["bss"] + 0xFFF) & ~0xFFF
        self.uc.mem_map(base, size)
        self.uc.mem_write(base, self.code)

    def _read_cstr(self, ptr: int) -> str:
        out = bytearray()
        for i in range(256):
            b = self.uc.mem_read(ptr + i, 1)[0]
            if not b:
                break
            out.append(b)
        return out.decode("ascii", errors="replace")

    def _on_svc(self, m, intno, _):
        if intno != 2:
            raise AssertionError(f"unexpected Unicorn interrupt {intno}")
        nr = m.reg_read(A.UC_ARM_REG_R7)
        r0, r1, r2 = (m.reg_read(A.UC_ARM_REG_R0), m.reg_read(A.UC_ARM_REG_R1),
                      m.reg_read(A.UC_ARM_REG_R2))
        if nr == 192:  # mmap2 for the permanent RWX dispatcher page
            self.mmap_calls += 1
            check(r1 == 4096 and r2 == 7, "PRH1 allocates one 4 KiB RWX page")
            m.reg_write(A.UC_ARM_REG_R0, HUB_PAGE)
        elif nr == 91:  # munmap of a losing concurrent-install page
            m.reg_write(A.UC_ARM_REG_R0, 0)
        elif nr == 242:  # sched_getaffinity
            m.mem_write(r2, struct.pack("<I", 0xF))
            m.reg_write(A.UC_ARM_REG_R0, 0)
        elif nr == 241:  # sched_setaffinity
            self.affinity_sets.append(struct.unpack("<I", bytes(m.mem_read(r2, 4)))[0])
            m.reg_write(A.UC_ARM_REG_R0, 0)
        elif nr == 0x0F0002:  # ARM cacheflush local to each pinned CPU
            self.cacheflushes.append((r0, r1))
            m.reg_write(A.UC_ARM_REG_R0, 0)
        elif nr == 162:  # nanosleep
            sec, nsec = struct.unpack("<ii", bytes(m.mem_read(r0, 8)))
            self.nanosleeps.append((sec, nsec))
            m.reg_write(A.UC_ARM_REG_R0, 0)
        elif nr == 5:  # open
            path = self._read_cstr(r0)
            check(path == "/tmp_bt/mods/gpu_blit_test.log", "log writes target gpu_blit_test.log")
            self.open_count += 1
            m.reg_write(A.UC_ARM_REG_R0, self.fd)
        elif nr == 4:  # write
            self.write_count += 1
            self.log_chunks.append(bytes(m.mem_read(r1, r2)))
            m.reg_write(A.UC_ARM_REG_R0, r2)
        elif nr == 6:  # close
            m.reg_write(A.UC_ARM_REG_R0, 0)
        else:
            raise AssertionError(f"unexpected syscall {nr} r0={r0:#x}")

    def _return_api(self) -> None:
        self.uc.reg_write(A.UC_ARM_REG_PC, self.uc.reg_read(A.UC_ARM_REG_LR))

    def _on_code(self, m, address, _size, _):
        a = address & ~1
        if a == STOP:
            self.stop_seen = True
            m.emu_stop()
            return
        if a == PREV_PAGE:
            self.prev_calls += 1
            # A valid no-argument predecessor may clobber caller-saved state.
            self._return_api()
            return
        if a == self.lib_base + SYS_OFF:
            self.sysget_calls += 1
            m.reg_write(A.UC_ARM_REG_R0, GE)
            self._return_api()
            return
        if a == self.lib_base + CANVAS_OFF:
            m.reg_write(A.UC_ARM_REG_R0, 0 if self.canvas_null else CANVAS)
            self._return_api()
            return
        if a == self.lib_base + BEGIN_OFF:
            self.begin_calls += 1
            self._return_api()
            return
        if a == self.lib_base + END_OFF:
            self.end_calls += 1
            self._return_api()
            return
        if a == self.lib_base + FILL_OFF:
            r0, color_ptr, rect_ptr = (m.reg_read(A.UC_ARM_REG_R0), m.reg_read(A.UC_ARM_REG_R1),
                                       m.reg_read(A.UC_ARM_REG_R2))
            color = bytes(m.mem_read(color_ptr, 4))
            rect = struct.unpack("<hhhh", bytes(m.mem_read(rect_ptr, 8)))
            self.draw_calls.append((r0, color, rect))
            self._return_api()
            return

    def call_life(self, base: int, on: int) -> None:
        self.stop_seen = False
        self.uc.reg_write(A.UC_ARM_REG_SP, STACK_TOP)
        self.uc.reg_write(A.UC_ARM_REG_R0, on)
        self.uc.reg_write(A.UC_ARM_REG_LR, STOP | 1)
        self.uc.emu_start((base + self.life_off) | 1, STOP + 4,
                          timeout=3_000_000, count=200_000)
        check(self.stop_seen, f"lifecycle {'ON' if on else 'OFF'} returned")

    def run_dispatcher(self) -> tuple[list[int], int, int]:
        page_cb = struct.unpack("<I", bytes(self.uc.mem_read(GE + PRH_CB_OFF, 4)))[0]
        self.stop_seen = False
        initial = [0x11111111 + i * 0x01010101 for i in range(13)]
        regs = [A.UC_ARM_REG_R0, A.UC_ARM_REG_R1, A.UC_ARM_REG_R2, A.UC_ARM_REG_R3,
                A.UC_ARM_REG_R4, A.UC_ARM_REG_R5, A.UC_ARM_REG_R6, A.UC_ARM_REG_R7,
                A.UC_ARM_REG_R8, A.UC_ARM_REG_R9, A.UC_ARM_REG_R10, A.UC_ARM_REG_R11,
                A.UC_ARM_REG_R12]
        for reg, value in zip(regs, initial):
            self.uc.reg_write(reg, value)
        self.uc.reg_write(A.UC_ARM_REG_CPSR, 0xA8000030)  # NZCVQ set; Thumb state
        self.uc.reg_write(A.UC_ARM_REG_SP, STACK_TOP)
        self.uc.reg_write(A.UC_ARM_REG_LR, STOP | 1)
        apsr_before = self.uc.reg_read(A.UC_ARM_REG_CPSR) & 0xF8000000
        sp_before = self.uc.reg_read(A.UC_ARM_REG_SP)
        self.uc.emu_start(page_cb, STOP + 4, timeout=3_000_000, count=500_000)
        check(self.stop_seen, "dispatcher returned to the original LR")
        after = [self.uc.reg_read(reg) for reg in regs]
        check(after == initial, "dispatcher preserves r0-r12")
        check(self.uc.reg_read(A.UC_ARM_REG_LR) == (STOP | 1), "dispatcher preserves LR")
        check(self.uc.reg_read(A.UC_ARM_REG_SP) == sp_before, "dispatcher preserves SP")
        apsr_after = self.uc.reg_read(A.UC_ARM_REG_CPSR) & 0xF8000000
        check(apsr_after == apsr_before, "dispatcher preserves APSR NZCVQ")
        return after, apsr_before, sp_before

    def lines(self) -> list[str]:
        return b"".join(self.log_chunks).decode("ascii", errors="replace").splitlines()


def verify_binary_pin() -> None:
    digest = hashlib.sha256(LIB_OBJ.read_bytes()).hexdigest()
    check(digest == LIB_SHA256, f"libObj.so SHA-256 {digest}")


def one_base_test(parsed: dict, delta: int) -> None:
    print(f"=== libObj load-base delta {delta:#x} ===")
    for mismatch in ("sysget", "postrender"):
        h = Harness(parsed, delta, mismatch)
        h.call_life(MOD_BASE_1, 1)
        check(h.mmap_calls == 0, f"{mismatch} fingerprint mismatch prevents hub install")
        check(struct.unpack("<I", bytes(h.uc.mem_read(GE + PRH_CB_OFF, 4)))[0] == (PREV_PAGE | 1),
              f"{mismatch} fingerprint mismatch leaves Sony callback unchanged")
        check(struct.unpack("<I", bytes(h.uc.mem_read(HUB_PAGE, 4)))[0] == 0,
              f"{mismatch} fingerprint mismatch leaves hub page unused")

    h = Harness(parsed, delta)
    h.call_life(MOD_BASE_1, 1)
    callback1 = (MOD_BASE_1 + h.callback_off) & 0xFFFFFFFF
    dispatcher = struct.unpack("<I", bytes(h.uc.mem_read(GE + PRH_CB_OFF, 4)))[0]
    check(dispatcher == (HUB_PAGE + PRH_CODE_OFF + 1), "PRH1 dispatcher linked at ge+0x22c")
    check(struct.unpack("<I", bytes(h.uc.mem_read(HUB_PAGE, 4)))[0] == PRH_MAGIC, "PRH1 magic")
    check(struct.unpack("<I", bytes(h.uc.mem_read(HUB_PAGE + 4, 4)))[0] == (PREV_PAGE | 1),
          "PRH1 saves previous Sony callback")
    check(struct.unpack("<I", bytes(h.uc.mem_read(HUB_PAGE + PRH_SLOT_OFF + 6 * 4, 4)))[0] == callback1,
          "GpuBlitTest owns slot 6")
    check(h.uc.mem_read(GE + PRH_ENABLED_OFF, 1) == b"\x01", "postRender enable byte set")
    check(h.mmap_calls == 1, "one permanent hub allocation")
    check(sorted(h.affinity_sets[:4]) == [1, 2, 4, 8], "SMP flush pins all four Cortex-A5 CPUs")
    check(len(h.cacheflushes) >= 4, "cacheflush executed on each schedulable CPU")
    check(h.cacheflushes and h.cacheflushes[0][0] == HUB_PAGE + PRH_CODE_OFF,
          "SMP cacheflush covers the emitted dispatcher")
    check(any("base " in x for x in h.lines()) and any("guards 00000003" in x for x in h.lines()),
          "ON logs base and successful fingerprint guards")
    check(any("hub_ok 00000001" in x for x in h.lines()), "ON logs hub_ok")
    check(any("tex_ok 00000000" in x for x in h.lines()), "texture probe records fillRect-only blocker")

    copied = bytes(h.uc.mem_read(HUB_PAGE + PRH_CODE_OFF, h.blob_end_off - h.blob_start_off))
    with ELF.open("rb") as f:
        elf = ELFFile(f)
        source = bytes(elf.get_section_by_name(".text").data()[h.blob_start_off:h.blob_end_off])
    check(copied == source, "hub contains the exact position-independent dispatcher blob")

    h.uc.mem_write(CANVAS + 0x404, b"\0")
    io_before = h.open_count
    h.run_dispatcher()
    check(h.prev_calls == 1, "previous callback chained before module callback")
    check(h.begin_calls == 1 and h.end_calls == 1, "in_scene=0 opens and closes one Sony scene")
    check(len(h.draw_calls) == 4, "in_scene=0 draws four fillRect marker edges")
    check(all(x[0] == CANVAS for x in h.draw_calls), "fillRect receives the current canvas")
    check(all(x[1] == bytes((255, 32, 224, 255)) for x in h.draw_calls), "CColor byte order and values")
    check([x[2] for x in h.draw_calls] == [(8, 70, 24, 2), (8, 88, 24, 2),
                                          (8, 72, 2, 16), (30, 72, 2, 16)],
          "Rect16 signed x/y/w/h layout and marker coordinates")
    check(h.open_count == io_before + 1, "only first rendered frame writes a frame checkpoint")

    h.uc.mem_write(CANVAS + 0x404, b"\x01")
    old_draws, old_begin, old_end, io_before = len(h.draw_calls), h.begin_calls, h.end_calls, h.open_count
    h.run_dispatcher()
    check(len(h.draw_calls) == old_draws + 4, "in_scene=1 still draws four marker edges")
    check(h.begin_calls == old_begin and h.end_calls == old_end,
          "in_scene=1 leaves Sony's existing scene open")
    check(h.open_count == io_before, "no callback file I/O on later frames")

    h.canvas_null = True
    old_draws, old_begin, old_end = len(h.draw_calls), h.begin_calls, h.end_calls
    h.run_dispatcher()
    check(len(h.draw_calls) == old_draws and h.begin_calls == old_begin and h.end_calls == old_end,
          "NULL canvas returns without scene or draw calls")

    h.call_life(MOD_BASE_1, 0)
    slot6 = struct.unpack("<I", bytes(h.uc.mem_read(HUB_PAGE + PRH_SLOT_OFF + 6 * 4, 4)))[0]
    after_ge = struct.unpack("<I", bytes(h.uc.mem_read(GE + PRH_CB_OFF, 4)))[0]
    check(slot6 == 0, "OFF clears only slot 6")
    check(after_ge == dispatcher, "OFF leaves ge+0x22c dispatcher linked")
    check(h.uc.mem_read(GE + PRH_ENABLED_OFF, 1) == b"\x01", "OFF leaves Sony enable byte intact")
    check(h.nanosleeps[-1] == (0, 20_000_000), "OFF drains in-flight rendering for 20 ms")
    check(any("off_ok 00000001" in x for x in h.lines()), "OFF logs successful slot-only unregister")
    check(any("frames 00000003" in x for x in h.lines()), "OFF logs total callback frame count")

    h._map_module(MOD_BASE_2)
    h.call_life(MOD_BASE_2, 1)
    callback2 = (MOD_BASE_2 + h.callback_off) & 0xFFFFFFFF
    slot6 = struct.unpack("<I", bytes(h.uc.mem_read(HUB_PAGE + PRH_SLOT_OFF + 6 * 4, 4)))[0]
    check(h.mmap_calls == 1, "OFF to ON reuses the permanent hub page")
    check(slot6 == callback2, "OFF to ON registers the reloaded module code in slot 6")
    check(struct.unpack("<I", bytes(h.uc.mem_read(GE + PRH_CB_OFF, 4)))[0] == dispatcher,
          "OFF to ON does not replace or clear the dispatcher")
    draws_before_reload = len(h.draw_calls)
    h.canvas_null = False
    h.uc.mem_write(CANVAS + 0x404, b"\0")
    h.run_dispatcher()
    check(len(h.draw_calls) == draws_before_reload + 4 and h.prev_calls >= 4,
          "reloaded slot callback is dispatched")
    h.call_life(MOD_BASE_2, 0)
    check(struct.unpack("<I", bytes(h.uc.mem_read(HUB_PAGE + PRH_SLOT_OFF + 6 * 4, 4)))[0] == 0,
          "reloaded module also unregisters its slot cleanly")


def main() -> int:
    verify_binary_pin()
    parsed = parse_mod(MOD.read_bytes())
    callback, life, _ = capstone_checks(parsed)
    check(life == parsed["entry"], "ELF and SMOD lifecycle offsets agree")
    check(callback & 1, "callback code pointer carries Thumb bit")
    for delta in (0, 0x01000000):
        one_base_test(parsed, delta)
    print("PASS: GpuBlitTest offline two-base Unicorn/PRH1 selftest")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
