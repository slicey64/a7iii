#!/usr/bin/env python3
"""Offline ILCE-7M3 FW 4.04 ModsUI SMOD/RLC1, Capstone, and hook-contract checks."""
from __future__ import annotations
import hashlib
import struct
from pathlib import Path
from elftools.elf.elffile import ELFFile
from capstone import Cs, CS_ARCH_ARM, CS_MODE_THUMB, CS_MODE_LITTLE_ENDIAN
from capstone.arm import ARM_INS_VLDR, ARM_INS_VSTR
import unicorn as uc
from unicorn import arm_const as A

HERE = Path(__file__).resolve().parent
MOD = HERE / "build/ModsUI.mod"
ELF = HERE / "build/ModsUI.elf"
SOURCE = HERE / "mods_ui.c"
LAYOUT = HERE / "mods_ui_layout.h"
SMOD_MAGIC = 0x444F4D53
REF_LIB_BASE = 0x062C0000
HOOK_OFF = 0x00883C7C
HOOK = REF_LIB_BASE + HOOK_OFF
ORIG = bytes.fromhex("b0b584b00d4604af1446096a")
BSS_SIZE = 2048
STACK = 0x50000000
STOP = 0x5F000000
SELF = 0x52000000
NODE = 0x52000100
EVT = 0x52000200
NODE_MAGIC = 0xCAFEBABE

KEY_CENTER_PRESS = 0x15010062
KEY_UP_BASE = 0x15010070
KEY_UP_PRESS = 0x15010072
KEY_UP_RELEASE = 0x15010071
KEY_DOWN_BASE = 0x15010080
KEY_DOWN_PRESS = 0x15010082
KEY_DOWN_RELEASE = 0x15010081
KEY_LEFT_BASE = 0x150100A0
KEY_LEFT_PRESS = 0x150100A2
KEY_LEFT_RELEASE = 0x150100A1
KEY_RIGHT_BASE = 0x15010090
KEY_RIGHT_PRESS = 0x15010092
KEY_MENU_BASE = 0x15010110
KEY_MENU_PRESS = 0x15010112
KEY_MENU_RELEASE = 0x15010111
KEY_MOVIE_PRESS = 0x15010052
KEY_SHUTTER_BASE = 0x15040010
KEY_MODEDIAL_BASE = 0x15070050
KEY_WHEEL_BASE = 0x150701D0
KEY_WHEEL_NEXT = 0x150701DA
KEY_DIAL1_BASE = 0x15070040
TP_CODE_MAIN = 0x11013001
TP_CODE_ALT = 0x06000001
FAKE_API = 0x52000400
# mui_state_t field offsets
OFF_ON = 0
OFF_UI_ACTIVE = 4
OFF_IN_SUBVIEW = 8
OFF_ESCAPE = 12
OFF_CLEAR_PENDING = 16
OFF_MENU_DOWN_MS = 20
OFF_THREAD_GEN = 24
OFF_EVT_HEAD = 28
OFF_EVT_TAIL = 32
OFF_DBG_HEAD = 36
OFF_DBG_TAIL = 40
OFF_CACHED_API = 44
OFF_THREAD_ALIVE = 48
OFF_DBG_LOGGED = 56
OFF_EVT0 = 80


def check(ok: bool, message: str) -> None:
    if not ok:
        raise AssertionError(message)
    print("ok:", message)


def fnv1a(data: bytes) -> int:
    value = 0x811C9DC5
    for byte in data:
        value = ((value ^ byte) * 0x01000193) & 0xFFFFFFFF
    return value


def parse_mod(raw: bytes) -> dict:
    head = struct.unpack_from("<III32s6I", raw)
    magic, ver, flags, name, code_len, code_fnv, bss, on_off, off_off, hook_count = head
    check(len(raw) % 4 == 0, f"SMOD file length aligned ({len(raw)} B)")
    check(magic == SMOD_MAGIC and ver == 2, "SMOD v2 header")
    check(name.split(b"\0", 1)[0] == b"Mods UI", "module name")
    check((flags & 4) and (flags & 8), f"RLC1 and AUTO_ON flags set (0x{flags:x})")
    check(bss == BSS_SIZE, "BSS allocation is 2048 B")
    check(on_off != 0 and on_off == off_off, "same lifecycle entry is used for ON/OFF")
    check(hook_count == 1, "one SendAttachEvent hook")
    hooks = []
    off = 68
    for _ in range(hook_count):
        target, orig_len, fix = struct.unpack_from("<IBB", raw, off)
        orig = raw[off + 8:off + 24]
        template = raw[off + 24:off + 40]
        hooks.append((target, orig_len, fix, orig, template))
        off += 40
    code = raw[off:off + code_len]
    check(len(code) == code_len and code_len % 4 == 0, f"code size aligned ({code_len} B)")
    check(fnv1a(code) == code_fnv, "code FNV-1a matches SMOD header")
    tail = raw[off + code_len:]
    check(tail[:4] == b"RLC1", "RLC1 trailer present")
    magic, nlib, nrel = struct.unpack_from("<4sHH", tail)
    check(magic == b"RLC1" and nlib == 1, "RLC1 contains one library")
    libs = []
    pos = 8
    for _ in range(nlib):
        lo, hi, nameb = struct.unpack_from("<II24s", tail, pos)
        libs.append((lo, hi, nameb.split(b"\0", 1)[0].decode("ascii")))
        pos += 32
    rels = []
    for _ in range(nrel):
        word = struct.unpack_from("<I", tail, pos)[0]
        rels.append((word >> 24, word & 0xFFFFFF))
        pos += 4
    expected_crc = struct.unpack_from("<I", tail, pos)[0]
    check(fnv1a(tail[:pos]) == expected_crc, "RLC1 FNV-1a checksum")
    check(libs[0][2] == "libObj.so" and libs[0][0] <= HOOK < libs[0][1], "RLC1 libObj range covers hook")
    for lib_idx, reloc_off in rels:
        check(lib_idx < nlib and reloc_off + 4 <= code_len, f"RLC1 relocation bounds: {reloc_off:#x}")
    return {"flags": flags, "code_len": code_len, "code": code, "bss": bss,
            "on_off": on_off, "hook": hooks[0], "libs": libs, "rels": rels}


def capstone_checks(parsed: dict) -> None:
    md = Cs(CS_ARCH_ARM, CS_MODE_THUMB | CS_MODE_LITTLE_ENDIAN)
    target, orig_len, fix, orig, template = parsed["hook"]
    check(target == HOOK and orig_len == len(ORIG) and orig[:orig_len] == ORIG,
          "hook target and exact original prologue")
    check(fix == 8, "A7 hook patch literal fixup offset is 8")
    patch_ins = list(md.disasm(template[:8], target))
    check(len(patch_ins) == 3 and patch_ins[0].mnemonic.startswith("ldr") and
          patch_ins[0].op_str.startswith("pc, [pc") and
          [x.mnemonic for x in patch_ins[1:]] == ["nop", "nop"],
          "Capstone decodes hook patch as ldr.w pc plus two nops")
    replay = list(md.disasm(parsed["code"][:16], 0))
    expected = ["push", "sub", "mov", "add", "mov", "ldr", "ldr"]
    check([x.mnemonic for x in replay[:6]] == expected[:6] and replay[6].mnemonic.startswith("ldr"),
          "Capstone decodes trampoline prologue replay and continuation branch")
    check(replay[-1].op_str.startswith("pc, [pc"), "trampoline exits through PC-relative Thumb literal")

    # Walk ELF mapping symbols and decode only Thumb code ranges, excluding literal pools and font data.
    with ELF.open("rb") as fp:
        elf = ELFFile(fp)
        text = elf.get_section_by_name(".text")
        symtab = elf.get_section_by_name(".symtab")
        text_idx = next(i for i in range(elf.num_sections()) if elf.get_section(i).name == ".text")
        markers = sorted((sym["st_value"], sym.name[:2]) for sym in symtab.iter_symbols()
                         if sym.name in ("$t", "$d") and sym["st_shndx"] == text_idx)
        text_bytes = text.data()
    ranges = []
    for i, (start, kind) in enumerate(markers):
        end = markers[i + 1][0] if i + 1 < len(markers) else len(text_bytes)
        if kind == "$t" and start < end:
            ranges.append((start, end))
    check(bool(ranges), "ELF has Thumb mapping-symbol ranges")
    bad = []
    for start, end in ranges:
        for ins in md.disasm(text_bytes[start:end], start):
            if ins.mnemonic.startswith("v") or ins.id in (ARM_INS_VLDR, ARM_INS_VSTR):
                bad.append((ins.address, ins.mnemonic, ins.op_str))
    check(not bad, "Capstone found no VFP/NEON instructions in Thumb ranges")


class Harness:
    def __init__(self, parsed: dict, mod_base: int, lib_delta: int):
        self.parsed = parsed
        self.mod_base = mod_base
        self.lib_delta = lib_delta
        self.resume_seen: list[dict] = []
        code = bytearray(parsed["code"])
        for lib_idx, off in parsed["rels"]:
            lo, hi, name = parsed["libs"][lib_idx]
            check(name == "libObj.so", "relocation library selector is libObj.so")
            old = struct.unpack_from("<I", code, off)[0]
            check(lo <= (old & ~1) < hi, f"relocated literal {old:#x} is inside reference libObj range")
            struct.pack_into("<I", code, off, (old + lib_delta) & 0xFFFFFFFF)
        hook, orig_len, fix, orig, template = parsed["hook"]
        self.lib_base = REF_LIB_BASE + lib_delta
        self.hook = hook + lib_delta
        self.resume = self.hook + orig_len
        size = (parsed["code_len"] + parsed["bss"] + 0xFFF) & ~0xFFF
        self.m = uc.Uc(uc.UC_ARCH_ARM, uc.UC_MODE_THUMB)
        self.m.mem_map(mod_base, size)
        self.m.mem_write(mod_base, bytes(code))
        patch = bytearray(template[:orig_len])
        # The packer's hook template stores the linked Thumb symbol offset, including bit 0.
        handler_off = struct.unpack_from("<I", template, fix)[0]
        struct.pack_into("<I", patch, fix, mod_base + handler_off)
        self.m.mem_map(self.hook & ~0xFFF, 0x1000)
        self.m.mem_write(self.hook, bytes(patch))
        # A fake original body immediately after the replayed A7 prologue returns to the hook caller.
        self.m.mem_write(self.resume, struct.pack("<HHH", 0xB004, 0x205A, 0xBDB0))
        self.m.mem_map(STACK - 0x4000, 0x8000)
        self.m.mem_map(0x52000000, 0x1000)
        self.m.mem_map(STOP & ~0xFFF, 0x1000)
        self.m.mem_write(NODE + 32, struct.pack("<I", NODE_MAGIC))
        self.io_syscalls = 0

        def on_intr(u, intno, _):
            if intno != 2:
                u.emu_stop()
                return
            nr = u.reg_read(A.UC_ARM_REG_R7)
            if nr == 263:  # clock_gettime
                ptr = u.reg_read(A.UC_ARM_REG_R1)
                u.mem_write(ptr, struct.pack("<ii", 3, 456_000_000))
                u.reg_write(A.UC_ARM_REG_R0, 0)
            elif nr == 192:  # mmap2: fake stack allocation for lifecycle start
                u.reg_write(A.UC_ARM_REG_R0, 0x53000000)
            elif nr == 120:  # clone: return in parent; don't start the worker in the harness
                u.reg_write(A.UC_ARM_REG_R0, 123)
            elif nr in (5, 4, 6):  # open / write / close
                self.io_syscalls += 1
                u.reg_write(A.UC_ARM_REG_R0, 7 if nr == 5 else (u.reg_read(A.UC_ARM_REG_R2) if nr == 4 else 0))
            else:
                u.reg_write(A.UC_ARM_REG_R0, 0)

        def on_resume(u, addr, _size, _):
            if addr == self.resume:
                self.resume_seen.append({"sp": u.reg_read(A.UC_ARM_REG_SP),
                    "r0": u.reg_read(A.UC_ARM_REG_R0), "r1": u.reg_read(A.UC_ARM_REG_R1),
                    "r2": u.reg_read(A.UC_ARM_REG_R2), "r3": u.reg_read(A.UC_ARM_REG_R3),
                    "r4": u.reg_read(A.UC_ARM_REG_R4), "r5": u.reg_read(A.UC_ARM_REG_R5),
                    "r6": u.reg_read(A.UC_ARM_REG_R6), "r7": u.reg_read(A.UC_ARM_REG_R7),
                    "r8": u.reg_read(A.UC_ARM_REG_R8), "r9": u.reg_read(A.UC_ARM_REG_R9),
                    "r10": u.reg_read(A.UC_ARM_REG_R10), "r11": u.reg_read(A.UC_ARM_REG_R11),
                    "r12": u.reg_read(A.UC_ARM_REG_R12), "lr": u.reg_read(A.UC_ARM_REG_LR),
                    "apsr": u.reg_read(A.UC_ARM_REG_APSR)})

        self.m.hook_add(uc.UC_HOOK_INTR, on_intr)
        self.m.hook_add(uc.UC_HOOK_CODE, on_resume, begin=self.resume, end=self.resume)

    @property
    def bss(self) -> int:
        return self.mod_base + self.parsed["code_len"]

    def state(self, on: int, ui_active: int, in_subview: int = 0, dbg_logged: int = 12,
              cached_api: int = FAKE_API) -> None:
        self.m.mem_write(self.bss, struct.pack("<20I",
            on, ui_active, in_subview, 0, 0, 0, 0, 0, 0, 0, 0, cached_api, 0, 0, dbg_logged,
            0, 0, 0, 0, 0))
        # Set fake MlUiApi.ui_active (offset +20 in MlUiApi) to match ui_active
        self.m.mem_write(FAKE_API, struct.pack("<6I", 0x31304955, 1, 1, 1, 0, ui_active))

    def call(self, event_code: int | None, xy: int = 0, status: int = 1, repeat: int = 0,
             *, event_ptr: int | None = None) -> None:
        if event_ptr is None:
            event_ptr = EVT
            if event_code is not None:
                self.m.mem_write(EVT, struct.pack("<6I", event_code, xy, status, 0, 0, repeat))
        self.m.reg_write(A.UC_ARM_REG_R0, SELF)
        self.m.reg_write(A.UC_ARM_REG_R1, NODE)
        self.m.reg_write(A.UC_ARM_REG_R2, event_ptr)
        self.m.reg_write(A.UC_ARM_REG_SP, STACK)
        self.m.reg_write(A.UC_ARM_REG_LR, STOP | 1)
        self.m.emu_start(self.hook | 1, STOP, count=500_000)

    def life(self, on: int) -> None:
        self.m.reg_write(A.UC_ARM_REG_R0, on)
        self.m.reg_write(A.UC_ARM_REG_SP, STACK)
        self.m.reg_write(A.UC_ARM_REG_LR, STOP | 1)
        self.m.emu_start(self.mod_base + self.parsed["on_off"], STOP, count=500_000)

    def u32(self, off: int) -> int:
        return struct.unpack_from("<I", self.m.mem_read(self.bss + off, 4))[0]

    def call_func(self, symbol_off: int, args: tuple[int, ...]) -> int:
        for i, value in enumerate(args[:4]):
            self.m.reg_write(getattr(A, f"UC_ARM_REG_R{i}"), value & 0xFFFFFFFF)
        if len(args) > 4:
            self.m.mem_write(STACK, struct.pack("<I", args[4] & 0xFFFFFFFF))
        self.m.reg_write(A.UC_ARM_REG_SP, STACK)
        self.m.reg_write(A.UC_ARM_REG_LR, STOP | 1)
        self.m.emu_start((self.mod_base + symbol_off) | 1, STOP, count=10_000)
        value = self.m.reg_read(A.UC_ARM_REG_R0)
        return value - 0x100000000 if value & 0x80000000 else value


def elf_symbols() -> dict[str, int]:
    with ELF.open("rb") as fp:
        elf = ELFFile(fp)
        symtab = elf.get_section_by_name(".symtab")
        assert symtab is not None
        return {sym.name: int(sym["st_value"]) for sym in symtab.iter_symbols() if sym.name}


def test_native_source_contract() -> None:
    source = SOURCE.read_text(encoding="utf-8")
    layout = LAYOUT.read_text(encoding="utf-8")
    check("#define MUI_W 640" in layout and "#define MUI_H 480" in layout,
          "native canvas constants are 640x480")
    check("#define PW           MUI_W" in source and "#define W            MUI_W" in source,
          "logical and physical OSD widths are both native 640 px")
    check("p_s0" not in source and "src[x]" in source and "854" not in source,
          "squeeze map is removed and OSD pixels map 1:1")
    check("MUI_ROW_APPEARANCE" in source and "g->rows[g->row_count].kind = MUI_ROW_APPEARANCE" in source,
          "Appearance is a synthetic top-level row")
    clear_body = source.split("static void clear_osd_transparent", 1)[1].split("static void flush_to_osd", 1)[0]
    flush_body = source.split("static void flush_to_osd", 1)[1].split("static void set_toast", 1)[0]
    check("for (int y = CONTENT_Y0; y < H; y++)" in clear_body and
          "for (int y = CONTENT_Y0; y < H; y++)" in flush_body,
          "OSD clear and flush stay inside y=66..479")
    check("const uint32_t *src = &g->bb[y * W]" in flush_body and "uint32_t c = src[x]" in flush_body,
          "flush uses native x with no horizontal resampling")
    check("FULL_REPAINT_MS 250u" in source and "if (!st->ui_active || !st->on || st->escape || st->clear_pending) return;" in flush_body,
          "periodic repaint and per-scanline abort remain in source")
    check("tp_velocity_y" in source and "g->target_scroll_y = ns << 8;" in source,
          "touch drag tracks scroll and applies a clamped release glide")
    check("api->on_mods_tab =" not in source,
          "ModsUI never writes Sony tab state")
    check("a7_cfg_store" not in source,
          "optional CFG1 persistence is not wired; defaults remain RAM-local")


def test_layout_math(h: Harness, symbols: dict[str, int], delta: int) -> None:
    nav = symbols["mui_test_nav_step"]
    grid_hit = symbols["mui_test_grid_hit"]
    list_hit = symbols["mui_test_list_hit"]
    max_scroll = symbols["mui_test_max_scroll"]
    cycle = symbols["mui_test_cycle_appearance"]

    check(h.call_func(nav, (1, 8, 0, 1, 1)) == 3,
          f"delta {delta:#x}: grid DOWN advances by two in the same column")
    check(h.call_func(nav, (6, 8, 0, 1, 1)) == 7,
          f"delta {delta:#x}: grid edge clamps to the final synthetic Appearance row")
    check(h.call_func(nav, (1, 8, 0, 0, 1)) == 2,
          f"delta {delta:#x}: grid wheel advances sequentially by one")
    check(h.call_func(nav, (1, 8, 1, 1, 1)) == 2,
          f"delta {delta:#x}: list UP/DOWN advances sequentially by one")
    check(h.call_func(max_scroll, (18, 0)) == 396 and h.call_func(max_scroll, (18, 1)) == 576,
          f"delta {delta:#x}: grid and list overflow scroll ranges match their geometry")
    check(h.call_func(max_scroll, (4, 0)) == 0 and h.call_func(max_scroll, (6, 1)) == 0,
          f"delta {delta:#x}: small grids and lists do not scroll")

    check(h.call_func(grid_hit, (18, 114, 0, 8)) == 0 and
          h.call_func(grid_hit, (326, 114, 0, 8)) == 1,
          f"delta {delta:#x}: grid touch maps both columns to their row indices")
    check(h.call_func(grid_hit, (314, 120, 0, 8)) == -1 and
          h.call_func(grid_hit, (18, 190, 0, 8)) == -1,
          f"delta {delta:#x}: grid touch rejects column and row gaps")
    check(h.call_func(grid_hit, (18, 114, 80, 8)) == 2 and
          h.call_func(grid_hit, (17, 114, 0, 8)) == -1 and
          h.call_func(grid_hit, (18, 66, 0, 8)) == -1,
          f"delta {delta:#x}: grid touch scroll and y=66 boundary are valid")
    check(h.call_func(list_hit, (18, 114, 0, 8)) == 0 and
          h.call_func(list_hit, (18, 164, 0, 8)) == 1,
          f"delta {delta:#x}: list touch maps vertical rows")
    check(h.call_func(list_hit, (18, 160, 0, 8)) == -1 and
          h.call_func(list_hit, (622, 120, 0, 8)) == -1 and
          h.call_func(list_hit, (18, 114, 80, 8)) == 1,
          f"delta {delta:#x}: list touch rejects gaps/right edge and tracks scroll")

    check(h.call_func(cycle, (0, 0, 1)) == 1 and h.call_func(cycle, (0, 1, -1)) == 0,
          f"delta {delta:#x}: Appearance toggles Grid/List")
    check(h.call_func(cycle, (1, 0, -1)) == 2 and h.call_func(cycle, (1, 2, 1)) == 0 and
          h.call_func(cycle, (1, 1, 1)) == 2,
          f"delta {delta:#x}: Appearance theme cycles Amber/Red/Cyan with wrap")


def test_trampoline_register_contract(parsed: dict) -> None:
    h = Harness(parsed, mod_base=0x40000000, lib_delta=0)
    initial = {"r0": 0x11111111, "r1": NODE, "r2": EVT, "r3": 0x33333333,
               "r4": 0x44444444, "r5": 0x55555555, "r6": 0x66666666,
               "r7": 0x77777777, "r8": 0x88888888, "r9": 0x99999999,
               "r10": 0xAAAAAAAA, "r11": 0xBBBBBBBB, "r12": 0xCCCCCCCC}
    for reg, value in initial.items():
        h.m.reg_write(getattr(A, "UC_ARM_REG_" + reg.upper()), value)
    h.m.reg_write(A.UC_ARM_REG_SP, STACK)
    h.m.reg_write(A.UC_ARM_REG_LR, STOP | 1)
    h.m.reg_write(A.UC_ARM_REG_APSR, 0xA0000000)
    h.m.emu_start(h.mod_base | 1, STOP, count=1000)
    frame = h.resume_seen[-1]
    for reg in ("r0", "r2", "r3", "r6", "r8", "r9", "r10", "r11", "r12", "lr"):
        check(frame[reg] == (STOP | 1 if reg == "lr" else initial[reg]),
              f"direct trampoline preserves {reg} up to the continuation")
    check(frame["r1"] == NODE_MAGIC and frame["r4"] == EVT and frame["r5"] == NODE,
          "direct trampoline replays r1/r4/r5 effects from the exact prologue")
    check(frame["r7"] == STACK - 16 and frame["sp"] == STACK - 32,
          "direct trampoline has the expected r7 and SP at continuation")
    check((frame["apsr"] & 0xF0000000) == 0xA0000000,
          "direct trampoline leaves APSR flags unchanged before original body")
    check(h.m.reg_read(A.UC_ARM_REG_SP) == STACK and h.m.reg_read(A.UC_ARM_REG_R4) == initial["r4"] and
          h.m.reg_read(A.UC_ARM_REG_R5) == initial["r5"] and h.m.reg_read(A.UC_ARM_REG_R7) == initial["r7"],
          "simulated original epilogue restores callee-saved registers and SP")


def test_two_bases(parsed: dict) -> None:
    symbols = elf_symbols()
    for name in ("mui_test_nav_step", "mui_test_grid_hit", "mui_test_list_hit",
                 "mui_test_max_scroll", "mui_test_cycle_appearance"):
        check(name in symbols, f"ELF retains geometry test helper {name}")
    for i, delta in enumerate((0, 0x00100000)):
        h = Harness(parsed, mod_base=0x40000000 + i * 0x02000000, lib_delta=delta)
        test_layout_math(h, symbols, delta)
        hook, orig_len, fix, _, tmpl = parsed["hook"]
        patch_target = struct.unpack_from("<I", h.m.mem_read(h.hook + fix, 4))[0]
        linked = struct.unpack_from("<I", tmpl, fix)[0]
        check(patch_target == h.mod_base + linked, f"delta {delta:#x}: hook patch resolves into module")
        code_literal = struct.unpack_from("<I", h.m.mem_read(h.mod_base + 0x10, 4))[0]
        check(code_literal == 0x06B43C89 + delta, f"delta {delta:#x}: trampoline RLC1 literal relocated to {code_literal:#x}")

        # Forwarding path runs the exact original prologue, then a fake original body.
        h.state(on=1, ui_active=0)
        h.call(KEY_DOWN_PRESS)
        check(len(h.resume_seen) == 1, f"delta {delta:#x}: inactive event forwarded to original continuation")
        frame = h.resume_seen[-1]
        check(frame["r1"] == NODE_MAGIC and frame["r4"] == EVT and frame["r5"] == NODE,
              f"delta {delta:#x}: original prologue replay set documented arguments")
        check(frame["sp"] == STACK - 32 and frame["r7"] == STACK - 16,
              f"delta {delta:#x}: prologue stack frame matches 16-byte push plus 16-byte local frame")
        check(frame["r0"] == SELF and frame["r2"] == EVT, f"delta {delta:#x}: prologue preserves r0/r2")

        # Key press is queued and swallowed; release is swallowed without a queue entry.
        h.io_syscalls = 0
        h.state(on=1, ui_active=1, dbg_logged=0)
        before = len(h.resume_seen)
        h.call(KEY_DOWN_PRESS, status=1, repeat=2)
        check(len(h.resume_seen) == before and h.u32(OFF_EVT_HEAD) == 1, f"delta {delta:#x}: A7 suffixed DOWN press swallowed and queued")
        check(h.io_syscalls == 0, f"delta {delta:#x}: zero file I/O syscalls inside SendAttachEvent hook")
        check(h.u32(OFF_DBG_HEAD) == 1, f"delta {delta:#x}: debug event buffered lock-free for worker thread")
        queued = struct.unpack("<IihhHH", h.m.mem_read(h.bss + OFF_EVT0, 16))
        check(queued[0] == KEY_DOWN_PRESS and queued[1] == 1 and queued[4] == 2,
              f"delta {delta:#x}: queued A7 key payload retained ({queued})")
        h.state(on=1, ui_active=1)
        h.call(KEY_DOWN_RELEASE, status=0)
        check(len(h.resume_seen) == before and h.u32(OFF_EVT_HEAD) == 0, f"delta {delta:#x}: A7 DOWN release swallowed")

        # Base-code InfraInput events (0x...0 + status) work too!
        h.state(on=1, ui_active=1)
        before = len(h.resume_seen)
        h.call(KEY_DOWN_BASE, status=1, repeat=0)
        check(len(h.resume_seen) == before and h.u32(OFF_EVT_HEAD) == 1,
              f"delta {delta:#x}: A7 base DOWN press (status=1) swallowed and queued")
        h.state(on=1, ui_active=1)
        h.call(KEY_DOWN_BASE, status=0, repeat=0)
        check(len(h.resume_seen) == before and h.u32(OFF_EVT_HEAD) == 0,
              f"delta {delta:#x}: A7 base DOWN release (status=0) swallowed")

        # Control wheel & dial (both base+signed-status and suffixed +a/+b).
        for wcode, wst in ((KEY_WHEEL_BASE, 1), (KEY_WHEEL_BASE, -1 & 0xFFFFFFFF), (KEY_WHEEL_NEXT, 0), (KEY_DIAL1_BASE, 1)):
            h.state(on=1, ui_active=1)
            before = len(h.resume_seen)
            h.call(wcode, status=wst)
            check(len(h.resume_seen) == before and h.u32(OFF_EVT_HEAD) == 1,
                  f"delta {delta:#x}: dial/wheel {wcode:#x} st={wst:#x} swallowed and queued")

        # Content-area touch is queued; Sony's top bar touch is forwarded.
        h.state(on=1, ui_active=1)
        h.call(TP_CODE_MAIN, xy=(320 << 16) | 200, status=1)
        queued = struct.unpack("<IihhHH", h.m.mem_read(h.bss + OFF_EVT0, 16))
        check(queued[0] == TP_CODE_MAIN and queued[2] == 320 and queued[3] == 200,
              f"delta {delta:#x}: A7-observed touch ID content event swallowed")
        h.state(on=1, ui_active=1)
        before = len(h.resume_seen)
        h.call(TP_CODE_ALT, xy=(320 << 16) | 30, status=1)
        check(len(h.resume_seen) == before + 1 and h.u32(OFF_EVT_HEAD) == 0,
              f"delta {delta:#x}: top-tab touch passes to Sony")

        # Left/right pass at top level (both base and suffixed) and are swallowed in a submenu.
        for lcode in (KEY_LEFT_BASE, KEY_LEFT_PRESS):
            h.state(on=1, ui_active=1, in_subview=0)
            before = len(h.resume_seen)
            h.call(lcode, status=1)
            check(len(h.resume_seen) == before + 1, f"delta {delta:#x}: top-level LEFT {lcode:#x} passes to Sony")
            h.state(on=1, ui_active=1, in_subview=1)
            before = len(h.resume_seen)
            h.call(lcode, status=1)
            check(len(h.resume_seen) == before and h.u32(OFF_EVT_HEAD) == 1,
                  f"delta {delta:#x}: submenu LEFT {lcode:#x} is swallowed")

        # Both suffixed and base MENU press synchronously clear st->ui_active & api->ui_active, set clear_pending, and forward.
        for mpress, mrel in ((KEY_MENU_PRESS, KEY_MENU_RELEASE), (KEY_MENU_BASE, KEY_MENU_BASE)):
            h.state(on=1, ui_active=1, in_subview=1)
            before = len(h.resume_seen)
            h.call(mpress, status=1)
            api_ui = struct.unpack_from("<I", h.m.mem_read(FAKE_API + 20, 4))[0]
            check(len(h.resume_seen) == before + 1 and h.u32(OFF_UI_ACTIVE) == 0 and
                  h.u32(OFF_CLEAR_PENDING) == 1 and api_ui == 0 and h.u32(OFF_MENU_DOWN_MS) == 3457,
                  f"delta {delta:#x}: MENU {mpress:#x} yields synchronously, clears api->ui_active, flags OSD clear")
            h.state(on=1, ui_active=0)
            h.call(mrel, status=0)
            check(h.u32(OFF_MENU_DOWN_MS) == 0, f"delta {delta:#x}: MENU release {mrel:#x} clears hold timer")

        # Rapid MENU spam cycle stays clean and never faults.
        h.io_syscalls = 0
        h.state(on=1, ui_active=1)
        before = len(h.resume_seen)
        for _ in range(10):
            h.call(KEY_MENU_BASE, status=1)
            h.call(KEY_MENU_BASE, status=0)
        check(len(h.resume_seen) == before + 20 and h.u32(OFF_UI_ACTIVE) == 0 and h.io_syscalls == 0,
              f"delta {delta:#x}: 10x rapid MENU spam forwarded cleanly with zero I/O")

        for ecode, est in ((KEY_MOVIE_PRESS, 1), (KEY_SHUTTER_BASE, 1), (KEY_MODEDIAL_BASE, 3)):
            h.state(on=1, ui_active=1)
            before = len(h.resume_seen)
            h.call(ecode, status=est)
            api_ui = struct.unpack_from("<I", h.m.mem_read(FAKE_API + 20, 4))[0]
            check(len(h.resume_seen) == before + 1 and h.u32(OFF_UI_ACTIVE) == 0 and
                  h.u32(OFF_CLEAR_PENDING) == 1 and api_ui == 0,
                  f"delta {delta:#x}: exit key {ecode:#x} yields synchronously and flags OSD clear")

        # Null event does not get read by the hook; invalid non-null data is not inspected while inactive.
        h.state(on=1, ui_active=1)
        before = len(h.resume_seen)
        h.call(None, event_ptr=0)
        check(len(h.resume_seen) == before + 1, f"delta {delta:#x}: NULL event is forwarded without hook dereference")
        h.state(on=0, ui_active=0)
        before = len(h.resume_seen)
        h.call(None, event_ptr=0xDEAD0000)
        check(len(h.resume_seen) == before + 1, f"delta {delta:#x}: inactive path forwards opaque bad event pointer untouched")

        # Exercise lifecycle state transitions with a mocked parent-side clone; no worker thread runs.
        h.state(on=0, ui_active=1, in_subview=1)
        h.m.mem_write(h.bss + OFF_ESCAPE, struct.pack("<I", 1))
        h.life(1)
        check(h.u32(OFF_ON) == 1 and h.u32(OFF_ESCAPE) == 0 and h.u32(OFF_THREAD_GEN) == 1,
              f"delta {delta:#x}: ON clears escape, sets on, and increments generation")
        h.m.mem_write(h.bss + OFF_UI_ACTIVE, struct.pack("<II", 1, 1))
        h.life(0)
        api_ui = struct.unpack_from("<I", h.m.mem_read(FAKE_API + 20, 4))[0]
        check(h.u32(OFF_ON) == 0 and h.u32(OFF_UI_ACTIVE) == 0 and h.u32(OFF_IN_SUBVIEW) == 0 and
              h.u32(OFF_CLEAR_PENDING) == 1 and api_ui == 0,
              f"delta {delta:#x}: OFF clears on, ui_active, subview, api->ui_active, and flags OSD clear")


def main() -> None:
    raw = MOD.read_bytes()
    print("ModsUI SHA-256:", hashlib.sha256(raw).hexdigest())
    parsed = parse_mod(raw)
    test_native_source_contract()
    capstone_checks(parsed)
    check(parsed["hook"][0] == HOOK, "A7 III SendAttachEvent code address (Thumb bit cleared)")
    check((HOOK | 1) == 0x06B43C7D, "A7 III SendAttachEvent Thumb target")
    check(parsed["rels"] == [(0, 0x10)], "only the trampoline continuation literal is RLC1-relocated")
    test_trampoline_register_contract(parsed)
    test_two_bases(parsed)
    print("ALL LOCAL MODSUI CHECKS PASS (2 libObj bases; offline Unicorn only)")

if __name__ == "__main__":
    main()
