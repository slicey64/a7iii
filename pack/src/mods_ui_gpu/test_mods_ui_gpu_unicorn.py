#!/usr/bin/env python3
"""SMOD/RLC1, PRH1, SendAttachEvent and command-render selftest (offline only)."""
from __future__ import annotations

import hashlib
import struct
import sys
import zlib
from pathlib import Path

from capstone import Cs, CS_ARCH_ARM, CS_MODE_THUMB, CS_MODE_LITTLE_ENDIAN
from capstone.arm import ARM_INS_VLDR, ARM_INS_VSTR
from elftools.elf.elffile import ELFFile
import unicorn as uc
from unicorn import arm_const as A

HERE = Path(__file__).resolve().parent
BUILD = HERE / "build"
MOD = BUILD / "ModsUIGpu.mod"
ELF = BUILD / "ModsUIGpu.elf"
LIB_SHA256 = "1117453a969c9dedeb9bf6b006514fd9c2644a79085590a797189df109d64d23"
LIB_OBJ = Path("/home/brennan/a7iii/nflasha15_ext/lib/libObj.so")
REF_BASE = 0x062C0000
LIBOBJ_RANGE = (0x062C0000, 0x075B0000)
STOP = 0x5F000000
STACK_BASE = 0x40000000
STACK_TOP = STACK_BASE + 0x40000
GE = 0x31000000
CANVAS = 0x32000000
PREV_PAGE = 0x33000000
HUB_PAGE = 0x34000000
EVENT_PAGE = 0x35000000
PREVIEW_CMDS = 0x36000000
NODE_PAGE = 0x37000000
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
SEND_HOOK_OFF = 0x00883C7C
SEND_RESUME_OFF = SEND_HOOK_OFF + 12
SYS_FP = bytes.fromhex("03 4b 04 4a 7b 44 80 b5 00 af 9b 58 18 68 80 bd")
POST_FP = bytes.fromhex("90 f8 31 32 b0 b5 05 46 00 af 9b b1 d0 f8 2c 32")
FILL_FP = bytes.fromhex("2d e9 f0 41 82 b0 0d 46 02 af 04 46 90 f8 04 14")
API_OFFS = (SYS_OFF, POST_OFF, CANVAS_OFF, BEGIN_OFF, END_OFF, FILL_OFF, SEND_HOOK_OFF)
API_REFS = (0x06B43C89, 0x068A1079, 0x068A1427, 0x068CDFB1,
            0x068D20E9, 0x068D211F, 0x06AD2345)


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
    check(len(raw) % 4 == 0, f"SMOD size is four-byte aligned ({len(raw)} B)")
    check(magic == 0x444F4D53 and ver == 2, "SMOD v2 header")
    check(name.split(b"\0", 1)[0] == b"Mods UI GPU", "unique Tab 7 display name")
    check(flags & 4 and not (flags & 8), f"RLC1 set and AUTO_ON clear (flags={flags:#x})")
    check(hook_count == 1, "one SendAttachEvent hook")
    check(bss == 2048, "2048-byte SMOD BSS")
    check(on_off and on_off == off_off and on_off & 1, "ON/OFF use the same Thumb lifecycle entry")
    hook_off = 68
    target, patch_size, fixup_off = struct.unpack_from("<IBB", raw, hook_off)
    hook_original = raw[hook_off + 8:hook_off + 8 + 16]
    check(target == 0x06B43C7C and patch_size == 12, "A7 III SendAttachEvent hook address and 12-byte patch")
    check(hook_original[:12] == bytes.fromhex("b0 b5 84 b0 0d 46 04 af 14 46 09 6a"),
          "exact FW 4.04 hook bytes")
    check(fixup_off < patch_size - 3, "hook trampoline relocation fixup is inside its copy")
    code_start = 68 + hook_count * 40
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
    check(nrel == len(API_REFS), f"one hook trampoline plus six API relocation words ({nrel})")
    for lib_idx, off in relocs:
        check(lib_idx < nlib and off + 4 <= code_len, f"RLC1 relocation bounds ({off:#x})")
        old = struct.unpack_from("<I", code, off)[0]
        lo, hi, name_s = libs[lib_idx]
        check(name_s == "libObj.so" and lo <= (old & ~1) < hi,
              f"RLC1 word {off:#x} points into libObj.so")
    values = [struct.unpack_from("<I", code, off)[0] for _, off in relocs]
    check(values == list(API_REFS), "RLC1 table has exact A7 III input resume and GPU API targets")
    check(tail[pos + 4:] == b"", "RLC1 is the only trailer")
    return {"flags": flags, "code": code, "code_len": code_len, "bss": bss,
            "entry": on_off, "libs": libs, "relocs": relocs}


def capstone_checks(parsed: dict) -> dict[str, int]:
    with ELF.open("rb") as f:
        elf = ELFFile(f)
        text = elf.get_section_by_name(".text")
        symtab = elf.get_section_by_name(".symtab")
        text_idx = next(i for i in range(elf.num_sections()) if elf.get_section(i).name == ".text")
        markers = sorted((int(s["st_value"]), s.name[:2]) for s in symtab.iter_symbols()
                         if s.name in ("$t", "$d") and s["st_shndx"] == text_idx)
        text_bytes = text.data()
        names = ("gpu_post_render_callback", "gpu_post_render_body", "mui_life",
                 "mui_send_hook", "gpu_preview_build", "prh_dispatcher_blob_start",
                 "prh_dispatcher_blob_end", "prh_dispatcher_copy", "gpu_test_state_offsets")
        syms = {name: sym_value(elf, name) for name in names}
        syms["callback_size"] = next(int(s["st_size"]) for s in symtab.iter_symbols()
                                     if s.name == "gpu_post_render_callback")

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

    blob = bytes(text_bytes[syms["prh_dispatcher_blob_start"]:syms["prh_dispatcher_blob_end"]])
    check(blob and len(blob) % 2 == 0, f"dispatcher blob is halfword-sized ({len(blob)} B)")
    insns = list(md.disasm(blob, syms["prh_dispatcher_blob_start"]))
    check(insns and insns[-1].mnemonic == "bx" and insns[-1].op_str == "lr",
          "dispatcher ends with BX LR")
    check(sum(1 for x in insns if x.mnemonic == "blx" and x.op_str == "r3") == 1,
          "dispatcher has one indirect callback call site")
    check(any(x.mnemonic == "movs" and x.op_str == "r6, #9" for x in insns),
          "dispatcher chains previous callback and eight mod slots")
    check(any(x.mnemonic == "msr" and "apsr_nzcvq" in x.op_str.lower() for x in insns),
          "dispatcher restores APSR flags")

    cb_start = syms["gpu_post_render_callback"] & ~1
    cb_ins = list(md.disasm(text_bytes[cb_start:cb_start + syms["callback_size"]], cb_start))
    cb_names = [x.mnemonic for x in cb_ins]
    check(cb_names[0] == "push" and "mrs" in cb_names and "bl" in cb_names and
          "msr" in cb_names and cb_names[-1] == "bx" and cb_ins[-1].op_str == "lr",
          "postRender wrapper preserves r0-r12, LR, SP and APSR")
    for name in ("gpu_post_render_callback", "gpu_post_render_body", "mui_life",
                 "mui_send_hook", "gpu_preview_build"):
        check(syms[name] & 1, f"{name} entry is Thumb")
    return syms


class Harness:
    def __init__(self, parsed: dict, syms: dict[str, int], lib_delta: int,
                 mismatch: str | None = None):
        self.parsed = parsed
        self.syms = syms
        self.lib_delta = lib_delta
        self.lib_base = REF_BASE + lib_delta
        self.mismatch = mismatch
        self.uc = uc.Uc(uc.UC_ARCH_ARM, uc.UC_MODE_THUMB)
        self.uc.mem_map(STACK_BASE, 0x40000)
        for addr, size in ((GE, 0x1000), (CANVAS, 0x1000), (PREV_PAGE, 0x1000),
                           (HUB_PAGE, 0x1000), (EVENT_PAGE, 0x1000),
                           (PREVIEW_CMDS, 0x40000), (NODE_PAGE, 0x1000), (STOP & ~0xFFF, 0x1000)):
            self.uc.mem_map(addr, size)
        pages = sorted({(self.lib_base + off) & ~0xFFF for off in API_OFFS})
        for page in pages:
            self.uc.mem_map(page, 0x1000)
        self.uc.mem_write(PREV_PAGE, bytes.fromhex("00200021022003217047"))
        self.uc.mem_write(GE + PRH_CB_OFF, struct.pack("<I", PREV_PAGE | 1))
        self.uc.mem_write(GE + PRH_ENABLED_OFF, b"\0")
        self.uc.mem_write(CANVAS + 0x404, b"\0")
        self.uc.mem_write(NODE_PAGE + 32, struct.pack("<I", EVENT_PAGE))
        self.send_resume = (self.lib_base + SEND_RESUME_OFF) & ~1
        self.uc.mem_write(self.lib_base + SYS_OFF, SYS_FP)
        self.uc.mem_write(self.lib_base + POST_OFF, POST_FP)
        self.uc.mem_write(self.lib_base + FILL_OFF, FILL_FP)
        if mismatch == "sysget":
            self.uc.mem_write(self.lib_base + SYS_OFF, bytes([SYS_FP[0] ^ 1]) + SYS_FP[1:])
        if mismatch == "postrender":
            self.uc.mem_write(self.lib_base + POST_OFF, bytes([POST_FP[0] ^ 1]) + POST_FP[1:])

        code = bytearray(parsed["code"])
        for lib_idx, off in parsed["relocs"]:
            lo, hi, name = parsed["libs"][lib_idx]
            old = struct.unpack_from("<I", code, off)[0]
            check(name == "libObj.so" and lo <= (old & ~1) < hi,
                  f"base {lib_delta:#x}: relocation source in libObj range")
            struct.pack_into("<I", code, off, (old + lib_delta) & 0xFFFFFFFF)
        self.code = bytes(code)
        self._map_module(MOD_BASE_1)
        self.module_base = MOD_BASE_1
        self.callback_off = syms["gpu_post_render_callback"]
        self.life_off = parsed["entry"]
        self.send_hook_off = syms["mui_send_hook"]
        self.preview_off = syms["gpu_preview_build"]
        self.blob_start_off = syms["prh_dispatcher_blob_start"]
        self.blob_end_off = syms["prh_dispatcher_blob_end"]
        offsets_ptr = MOD_BASE_1 + syms["gpu_test_state_offsets"]
        self.state_offsets = struct.unpack("<12I", bytes(self.uc.mem_read(offsets_ptr, 48)))
        self.canvas_null = False
        self.draw_calls: list[tuple[int, bytes, tuple[int, int, int, int]]] = []
        self.begin_calls = self.end_calls = self.prev_calls = self.sysget_calls = 0
        self.send_resume_calls = 0
        self.mmap_calls = self.hub_mmap_calls = 0
        self.nanosleeps: list[tuple[int, int]] = []
        self.affinity_sets: list[int] = []
        self.cacheflushes: list[tuple[int, int]] = []
        self.open_count = self.write_count = 0
        self.log_chunks: list[bytes] = []
        self.fd = 7
        self.stop_seen = False
        self.uc.hook_add(uc.UC_HOOK_INTR, self._on_svc)
        self.uc.hook_add(uc.UC_HOOK_CODE, self._on_code)

    def _map_module(self, base: int) -> None:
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
        if nr == 192:  # mmap2; PRH1 page and the reusable UI thread stack
            self.mmap_calls += 1
            if r1 == 4096 and r2 == 7:
                self.hub_mmap_calls += 1
                m.reg_write(A.UC_ARM_REG_R0, HUB_PAGE)
            elif r1 == 65536 and r2 == 3:
                m.reg_write(A.UC_ARM_REG_R0, STACK_BASE)
            else:
                raise AssertionError(f"unexpected mmap2 size/prot {r1:#x}/{r2:#x}")
        elif nr == 91:
            m.reg_write(A.UC_ARM_REG_R0, 0)
        elif nr == 242:
            m.mem_write(r2, struct.pack("<I", 0xF))
            m.reg_write(A.UC_ARM_REG_R0, 0)
        elif nr == 241:
            self.affinity_sets.append(struct.unpack("<I", bytes(m.mem_read(r2, 4)))[0])
            m.reg_write(A.UC_ARM_REG_R0, 0)
        elif nr == 0x0F0002:
            self.cacheflushes.append((r0, r1))
            m.reg_write(A.UC_ARM_REG_R0, 0)
        elif nr == 162:
            sec, nsec = struct.unpack("<ii", bytes(m.mem_read(r0, 8)))
            self.nanosleeps.append((sec, nsec))
            m.reg_write(A.UC_ARM_REG_R0, 0)
        elif nr == 263:  # clock_gettime for MENU state
            m.mem_write(r1, struct.pack("<ii", 0, 123_000_000))
            m.reg_write(A.UC_ARM_REG_R0, 0)
        elif nr == 5:
            path = self._read_cstr(r0)
            check(path == "/tmp_bt/mods/modsui_gpu.log", "only the registered GPU UI log path is opened")
            self.open_count += 1
            m.reg_write(A.UC_ARM_REG_R0, self.fd)
        elif nr == 4:
            self.write_count += 1
            self.log_chunks.append(bytes(m.mem_read(r1, r2)))
            m.reg_write(A.UC_ARM_REG_R0, r2)
        elif nr == 6:
            m.reg_write(A.UC_ARM_REG_R0, 0)
        elif nr == 120:  # clone; don't run the UI worker in this callback harness
            m.reg_write(A.UC_ARM_REG_R0, 1234)
        else:
            raise AssertionError(f"unexpected syscall {nr} r0={r0:#x}")

    def _return_api(self) -> None:
        self.uc.reg_write(A.UC_ARM_REG_PC, self.uc.reg_read(A.UC_ARM_REG_LR))

    def _on_code(self, m, address, _size, _):
        a = address & ~1
        if a == STOP:
            self.stop_seen = True
            m.emu_stop()
        elif a == PREV_PAGE:
            self.prev_calls += 1
            self._return_api()
        elif a == self.lib_base + SYS_OFF:
            self.sysget_calls += 1
            m.reg_write(A.UC_ARM_REG_R0, GE)
            self._return_api()
        elif a == self.lib_base + CANVAS_OFF:
            m.reg_write(A.UC_ARM_REG_R0, 0 if self.canvas_null else CANVAS)
            self._return_api()
        elif a == self.lib_base + BEGIN_OFF:
            self.begin_calls += 1
            self._return_api()
        elif a == self.lib_base + END_OFF:
            self.end_calls += 1
            self._return_api()
        elif a == self.lib_base + FILL_OFF:
            r0, color_ptr, rect_ptr = (m.reg_read(A.UC_ARM_REG_R0), m.reg_read(A.UC_ARM_REG_R1),
                                       m.reg_read(A.UC_ARM_REG_R2))
            color = bytes(m.mem_read(color_ptr, 4))
            rect = struct.unpack("<hhhh", bytes(m.mem_read(rect_ptr, 8)))
            self.draw_calls.append((r0, color, rect))
            self._return_api()
        elif a == self.send_resume:
            self.send_resume_calls += 1
            self._return_api()

    def state_base(self, base: int | None = None) -> int:
        return (self.module_base if base is None else base) + self.parsed["code_len"]

    def state_field(self, index: int, base: int | None = None) -> int:
        return self.state_base(base) + self.state_offsets[index]

    def write_state_u32(self, index: int, value: int, base: int | None = None) -> None:
        self.uc.mem_write(self.state_field(index, base), struct.pack("<I", value))

    def set_command_state(self, commands: list[tuple[bytes, tuple[int, int, int, int]]],
                          active: int = 1, base: int | None = None) -> None:
        b = self.module_base if base is None else base
        blob = b"".join(color + struct.pack("<hhhh", *rect) for color, rect in commands)
        self.uc.mem_write(PREVIEW_CMDS, blob or b"\0" * 12)
        self.write_state_u32(0, 1, b)
        self.write_state_u32(1, active, b)
        self.write_state_u32(2, 0, b)
        self.uc.mem_write(self.state_field(3, b), struct.pack("<I", PREVIEW_CMDS))
        self.uc.mem_write(self.state_field(4, b), struct.pack("<II", len(commands), 0))
        self.write_state_u32(5, 0, b)
        self.uc.mem_write(self.state_field(6, b), struct.pack("<II", 0, 0))

    def call_life(self, base: int, on: int) -> None:
        self.stop_seen = False
        self.module_base = base
        self.uc.reg_write(A.UC_ARM_REG_SP, STACK_TOP)
        self.uc.reg_write(A.UC_ARM_REG_R0, on)
        self.uc.reg_write(A.UC_ARM_REG_LR, STOP | 1)
        self.uc.emu_start((base + self.life_off) | 1, STOP + 4,
                          timeout=4_000_000, count=300_000)
        check(self.stop_seen, f"lifecycle {'ON' if on else 'OFF'} returned")

    def call_send(self, code: int, status: int, repeat: int = 0, xy: int = 0) -> None:
        event = struct.pack("<6I", code, xy, status, 0, 0, repeat)
        self.uc.mem_write(EVENT_PAGE, event)
        self.stop_seen = False
        self.uc.reg_write(A.UC_ARM_REG_SP, STACK_TOP)
        self.uc.reg_write(A.UC_ARM_REG_R0, 0x11110000)
        self.uc.reg_write(A.UC_ARM_REG_R1, NODE_PAGE)
        self.uc.reg_write(A.UC_ARM_REG_R2, EVENT_PAGE)
        self.uc.reg_write(A.UC_ARM_REG_LR, STOP | 1)
        try:
            self.uc.emu_start((self.module_base + self.send_hook_off) | 1, STOP + 4,
                              timeout=3_000_000, count=200_000)
        except uc.UcError as exc:
            raise AssertionError(f"input event fault at pc={self.uc.reg_read(A.UC_ARM_REG_PC):#x} "
                                 f"lr={self.uc.reg_read(A.UC_ARM_REG_LR):#x} "
                                 f"sp={self.uc.reg_read(A.UC_ARM_REG_SP):#x}: {exc}") from exc
        check(self.stop_seen, f"input event {code:#x}/{status:#x} returned")

    def call_preview(self, layout: int, theme: int, appearance: int) -> list[tuple[bytes, tuple[int, int, int, int]]]:
        self.stop_seen = False
        self.uc.reg_write(A.UC_ARM_REG_SP, STACK_TOP)
        self.uc.reg_write(A.UC_ARM_REG_R0, PREVIEW_CMDS)
        self.uc.reg_write(A.UC_ARM_REG_R1, layout)
        self.uc.reg_write(A.UC_ARM_REG_R2, theme)
        self.uc.reg_write(A.UC_ARM_REG_R3, appearance)
        self.uc.reg_write(A.UC_ARM_REG_LR, STOP | 1)
        self.uc.emu_start((self.module_base + self.preview_off) | 1, STOP + 4,
                          timeout=4_000_000, count=20_000_000)
        if not self.stop_seen:
            raise AssertionError(f"production preview did not return: pc={self.uc.reg_read(A.UC_ARM_REG_PC):#x} lr={self.uc.reg_read(A.UC_ARM_REG_LR):#x} sp={self.uc.reg_read(A.UC_ARM_REG_SP):#x}")
        check(True, "production renderer preview entry returned")
        count = self.uc.reg_read(A.UC_ARM_REG_R0)
        check(count != 0xFFFFFFFF and count <= 2048, f"preview command list bounded ({count} <= 2048)")
        raw = bytes(self.uc.mem_read(PREVIEW_CMDS, count * 12))
        commands = []
        for i in range(count):
            color = raw[i * 12:i * 12 + 4]
            rect = struct.unpack_from("<hhhh", raw, i * 12 + 4)
            x, y, w, h = rect
            if not (w > 0 and h > 0 and x >= 0 and x + w <= 640 and y >= 66 and y + h <= 480):
                raise AssertionError(f"command {i} outside bounds: {(x, y, w, h)}")
            commands.append((color, rect))
        return commands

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
        self.uc.reg_write(A.UC_ARM_REG_CPSR, 0xA8000030)
        self.uc.reg_write(A.UC_ARM_REG_SP, STACK_TOP)
        self.uc.reg_write(A.UC_ARM_REG_LR, STOP | 1)
        apsr_before = self.uc.reg_read(A.UC_ARM_REG_CPSR) & 0xF8000000
        sp_before = self.uc.reg_read(A.UC_ARM_REG_SP)
        self.uc.emu_start(page_cb, STOP + 4, timeout=4_000_000, count=800_000)
        check(self.stop_seen, "dispatcher returned through incoming LR")
        check([self.uc.reg_read(reg) for reg in regs] == initial, "postRender chain preserves r0-r12")
        check(self.uc.reg_read(A.UC_ARM_REG_LR) == (STOP | 1), "postRender chain preserves LR")
        check(self.uc.reg_read(A.UC_ARM_REG_SP) == sp_before, "postRender chain preserves SP")
        apsr_after = self.uc.reg_read(A.UC_ARM_REG_CPSR) & 0xF8000000
        check(apsr_after == apsr_before, "postRender chain preserves APSR NZCVQ")
        return initial, apsr_before, sp_before

    def lines(self) -> list[str]:
        return b"".join(self.log_chunks).decode("ascii", errors="replace").splitlines()


def write_png(path: Path, commands: list[tuple[bytes, tuple[int, int, int, int]]]) -> None:
    width, height = 640, 480
    pixels = bytearray(width * height * 3)
    for color, (x, y, w, h) in commands:
        r, g, b, a = color
        inv = 255 - a
        for py in range(y, y + h):
            off = (py * width + x) * 3
            for _ in range(w):
                if a == 255:
                    pixels[off:off + 3] = bytes((r, g, b))
                elif a:
                    pixels[off] = (r * a + pixels[off] * inv + 127) // 255
                    pixels[off + 1] = (g * a + pixels[off + 1] * inv + 127) // 255
                    pixels[off + 2] = (b * a + pixels[off + 2] * inv + 127) // 255
                off += 3
    raw = b"".join(b"\0" + pixels[y * width * 3:(y + 1) * width * 3] for y in range(height))

    def chunk(kind: bytes, data: bytes) -> bytes:
        body = kind + data
        return struct.pack(">I", len(data)) + body + struct.pack(">I", zlib.crc32(body) & 0xFFFFFFFF)

    png = (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">2I5B", width, height, 8, 2, 0, 0, 0)) +
           chunk(b"IDAT", zlib.compress(raw, 9)) + chunk(b"IEND", b""))
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(png)


def verify_binary_pin() -> None:
    digest = hashlib.sha256(LIB_OBJ.read_bytes()).hexdigest()
    check(digest == LIB_SHA256, f"libObj.so SHA-256 {digest}")


def preview_set(h: Harness) -> dict[str, int]:
    variants = (("grid_amber", 0, 0, 0), ("list_cyan", 1, 2, 0),
                ("appearance_red", 0, 1, 1))
    counts = {}
    for name, layout, theme, appearance in variants:
        commands = h.call_preview(layout, theme, appearance)
        count = len(commands)
        counts[name] = count
        write_png(BUILD / "previews" / f"{name}.png", commands)
        print(f"preview {name}: commands={count} path=build/previews/{name}.png")
    check(counts["grid_amber"] <= 1500, f"full grid worst-case is within 1,500 calls ({counts['grid_amber']})")
    return counts


def one_base_test(parsed: dict, syms: dict[str, int], delta: int) -> None:
    print(f"=== libObj load-base delta {delta:#x} ===")
    for mismatch in ("sysget", "postrender"):
        h = Harness(parsed, syms, delta, mismatch)
        h.call_life(MOD_BASE_1, 1)
        check(h.hub_mmap_calls == 0, f"{mismatch} fingerprint mismatch prevents hub install")
        check(struct.unpack("<I", bytes(h.uc.mem_read(GE + PRH_CB_OFF, 4)))[0] == (PREV_PAGE | 1),
              f"{mismatch} mismatch leaves Sony callback unchanged")

    h = Harness(parsed, syms, delta)
    h.call_life(MOD_BASE_1, 1)
    callback1 = (MOD_BASE_1 + h.callback_off) & 0xFFFFFFFF
    dispatcher = struct.unpack("<I", bytes(h.uc.mem_read(GE + PRH_CB_OFF, 4)))[0]
    check(dispatcher == HUB_PAGE + PRH_CODE_OFF + 1, "PRH1 dispatcher linked at ge+0x22c")
    check(struct.unpack("<I", bytes(h.uc.mem_read(HUB_PAGE, 4)))[0] == PRH_MAGIC, "PRH1 magic")
    check(struct.unpack("<I", bytes(h.uc.mem_read(HUB_PAGE + 4, 4)))[0] == (PREV_PAGE | 1),
          "PRH1 saves previous callback")
    slot6 = struct.unpack("<I", bytes(h.uc.mem_read(HUB_PAGE + PRH_SLOT_OFF + 6 * 4, 4)))[0]
    check(slot6 == callback1, "ModsUIGpu owns slot 6")
    check(h.uc.mem_read(GE + PRH_ENABLED_OFF, 1) == b"\x01", "postRender enable byte set")
    check(h.hub_mmap_calls == 1 and h.mmap_calls == 2, "one PRH page plus one reusable UI stack allocation")
    check(sorted(h.affinity_sets[:4]) == [1, 2, 4, 8], "SMP cacheflush pins all four Cortex-A5 CPUs")
    check(len(h.cacheflushes) >= 4 and h.cacheflushes[0][0] == HUB_PAGE + PRH_CODE_OFF,
          "SMP cacheflush covers emitted dispatcher")
    check(any("base " in line for line in h.lines()) and
          any("guards 00000003" in line for line in h.lines()), "ON logs runtime base and guards")
    check(any("hub_ok 00000001" in line for line in h.lines()), "ON logs hub_ok")

    copied = bytes(h.uc.mem_read(HUB_PAGE + PRH_CODE_OFF, h.blob_end_off - h.blob_start_off))
    with ELF.open("rb") as f:
        source = bytes(ELFFile(f).get_section_by_name(".text").data()[h.blob_start_off:h.blob_end_off])
    check(copied == source, "hub contains exact self-contained dispatcher blob")

    if delta == 0:
        counts = preview_set(h)
        print(f"worst-case full Grid command count: {counts['grid_amber']}")

    sample = [(bytes((0xEE, 0x20, 0xE0, 0xFF)), (8, 70, 24, 2)),
              (bytes((0x11, 0x99, 0x22, 0xFF)), (40, 88, 12, 6))]
    h.set_command_state(sample)
    h.uc.mem_write(CANVAS + 0x404, b"\0")
    io_before = (h.open_count, h.write_count)
    h.run_dispatcher()
    check(h.prev_calls == 1, "previous postRender callback is chained")
    check(h.begin_calls == 1 and h.end_calls == 1, "in_scene=0 begins and ends one scene")
    check(len(h.draw_calls) == 2, "postRender replays the published command list")
    check(all(item[0] == CANVAS for item in h.draw_calls), "fillRect receives current canvas")
    check([item[1] for item in h.draw_calls] == [sample[0][0], sample[1][0]], "CColor byte order preserved")
    check([item[2] for item in h.draw_calls] == [sample[0][1], sample[1][1]], "Rect16 command layout preserved")
    check((h.open_count, h.write_count) == io_before, "postRender callback performs zero file I/O")
    check(struct.unpack("<II", bytes(h.uc.mem_read(h.state_field(6), 8))) == (0, 0),
          "readers pin is released after callback")

    h.uc.mem_write(CANVAS + 0x404, b"\x01")
    old_draws, old_begin, old_end = len(h.draw_calls), h.begin_calls, h.end_calls
    h.run_dispatcher()
    check(len(h.draw_calls) == old_draws + 2, "in_scene=1 replays commands")
    check(h.begin_calls == old_begin and h.end_calls == old_end, "in_scene=1 leaves Sony scene open")

    h.canvas_null = True
    old_draws, old_begin, old_end = len(h.draw_calls), h.begin_calls, h.end_calls
    h.run_dispatcher()
    check(len(h.draw_calls) == old_draws and h.begin_calls == old_begin and h.end_calls == old_end,
          "NULL canvas returns without drawing")
    h.canvas_null = False

    h.write_state_u32(1, 0)
    old_draws = len(h.draw_calls)
    h.run_dispatcher()
    check(len(h.draw_calls) == old_draws, "inactive UI returns immediately with no residual overlay draw")
    h.write_state_u32(1, 1)
    h.write_state_u32(2, 1)
    h.run_dispatcher()
    check(len(h.draw_calls) == old_draws, "escape state returns without rendering")
    h.write_state_u32(2, 0)

    # Base code/status, suffixed press, and control-wheel status 0x18 all enter the lock-free queue.
    h.write_state_u32(2, 0)
    h.call_send(0x15010080, 1)
    h.call_send(0x15010082, 0)
    h.call_send(0x150701D0, 0x18)
    evt_head = struct.unpack("<I", bytes(h.uc.mem_read(h.state_field(8), 4)))[0]
    check(evt_head == 3, "base, suffixed, and Control Wheel events enqueue")
    event_addr = h.state_field(11)
    first = struct.unpack("<Ii hhHH", bytes(h.uc.mem_read(event_addr, 16)))
    check(first[0] == 0x15010080 and first[1] == 1, "base DOWN event keeps code/status")
    wheel = struct.unpack("<Ii hhHH", bytes(h.uc.mem_read(event_addr + 2 * 16, 16)))
    check(wheel[0] == 0x150701D0 and wheel[1] == 0x18, "Control Wheel status 0x18 preserved")
    for i in range(10): h.call_send(0x15010070, 1, repeat=i)
    evt_head2 = struct.unpack("<I", bytes(h.uc.mem_read(h.state_field(8), 4)))[0]
    check(evt_head2 == 13, "ten-event input spam queues without drops")

    io_before = (h.open_count, h.write_count)
    h.call_send(0x15010112, 0)  # suffixed MENU press
    check(h.uc.mem_read(h.state_field(1), 4) == b"\0\0\0\0", "MENU yield clears ui_active synchronously")
    check(h.uc.mem_read(h.state_field(10), 4) == b"\1\0\0\0", "MENU yield sets clear_pending")
    check(h.send_resume_calls == 1, "MENU event is passed to original Sony input handler")
    check((h.open_count, h.write_count) == io_before, "input hook performs zero file I/O")

    h.call_life(MOD_BASE_1, 0)
    slot6 = struct.unpack("<I", bytes(h.uc.mem_read(HUB_PAGE + PRH_SLOT_OFF + 6 * 4, 4)))[0]
    check(slot6 == 0, "OFF clears only slot 6")
    check(struct.unpack("<I", bytes(h.uc.mem_read(GE + PRH_CB_OFF, 4)))[0] == dispatcher,
          "OFF leaves ge+0x22c dispatcher linked")
    check(h.uc.mem_read(GE + PRH_ENABLED_OFF, 1) == b"\x01", "OFF leaves Sony enable byte intact")
    check(h.nanosleeps[-1] == (0, 20_000_000), "OFF drains render callback for 20 ms")
    check(any("off_ok 00000001" in line for line in h.lines()), "OFF logs successful slot unregister")

    h._map_module(MOD_BASE_2)
    h.call_life(MOD_BASE_2, 1)
    callback2 = (MOD_BASE_2 + h.callback_off) & 0xFFFFFFFF
    slot6 = struct.unpack("<I", bytes(h.uc.mem_read(HUB_PAGE + PRH_SLOT_OFF + 6 * 4, 4)))[0]
    check(h.hub_mmap_calls == 1 and slot6 == callback2, "reload reuses PRH and registers new module base")
    h.set_command_state(sample, base=MOD_BASE_2)
    draws_before = len(h.draw_calls)
    h.run_dispatcher()
    check(len(h.draw_calls) == draws_before + 2, "reloaded module callback draws from the new base")
    h.call_life(MOD_BASE_2, 0)
    check(struct.unpack("<I", bytes(h.uc.mem_read(HUB_PAGE + PRH_SLOT_OFF + 6 * 4, 4)))[0] == 0,
          "reloaded module unregisters its own slot")


def main() -> int:
    if "--selftest" not in sys.argv:
        raise SystemExit("usage: test_mods_ui_gpu_unicorn.py --selftest")
    verify_binary_pin()
    parsed = parse_mod(MOD.read_bytes())
    syms = capstone_checks(parsed)
    check(syms["mui_life"] == parsed["entry"], "ELF and SMOD lifecycle entries agree")
    for delta in (0, 0x01000000):
        one_base_test(parsed, syms, delta)
    print("PASS: ModsUIGpu offline two-base Unicorn/PRH1/input/render selftest")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
