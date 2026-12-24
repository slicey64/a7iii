#!/usr/bin/env python3
"""Check the A7 III FW 4.04 libObj GPU anchors and observed call layouts."""
from __future__ import annotations

import hashlib
from io import BytesIO
from pathlib import Path

from capstone import Cs, CS_ARCH_ARM, CS_MODE_THUMB, CS_MODE_LITTLE_ENDIAN
from elftools.elf.elffile import ELFFile

LIB = Path("/home/brennan/a7iii/nflasha15_ext/lib/libObj.so")
LIB_SHA256 = "1117453a969c9dedeb9bf6b006514fd9c2644a79085590a797189df109d64d23"

ANCHORS = {
    "GraphicsEngine::sys_getInstance": (0x005E1078,
        "03 4b 04 4a 7b 44 80 b5 00 af 9b 58 18 68 80 bd"),
    "GraphicsEngine::postRender": (0x005E1426,
        "90 f8 31 32 b0 b5 05 46 00 af 9b b1 d0 f8 2c 32"),
    "ux_get_canvas": (0x0060DFB0,
        "02 48 80 b5 78 44 00 68 00 af 80 bd dc 53 ce 00"),
    "ux_set_scissor": (0x00611FB4,
        "2d e9 f0 47 86 b0 04 af 99 46 04 46 0d 46 90 46"),
    "ux_begin_scene": (0x006120E8,
        "90 b5 83 b0 04 46 00 af fb f7 5e ff 5c b1 22 78"),
    "ux_end_scene": (0x0061211E,
        "80 b5 00 af fb f7 45 ff 03 68 5b 69 98 47 80 bd"),
    "GraphicsContext3DOGL::fillRect": (0x00812344,
        "2d e9 f0 41 82 b0 0d 46 02 af 04 46 90 f8 04 14"),
    "addFullScreen candidate": (0x00829B4A,
        "b0 b5 84 b0 02 af 05 46 ff f7 ee fd 00 21 b5 f9"),
}


def fail(message: str) -> None:
    raise SystemExit("FAIL: " + message)


def main() -> int:
    if not LIB.is_file():
        fail(f"pinned A7 III libObj.so missing: {LIB}")
    data = LIB.read_bytes()
    digest = hashlib.sha256(data).hexdigest()
    if digest != LIB_SHA256:
        fail(f"libObj.so SHA-256 {digest} != {LIB_SHA256}")
    for name, (offset, expected_hex) in ANCHORS.items():
        expected = bytes.fromhex(expected_hex)
        actual = data[offset:offset + 16]
        if actual != expected:
            fail(f"{name} at +{offset:#x}: {actual.hex(' ')} != {expected.hex(' ')}")
        print(f"OK: {name} +{offset:#x} {actual.hex(' ')}")

    md = Cs(CS_ARCH_ARM, CS_MODE_THUMB | CS_MODE_LITTLE_ENDIAN)
    elf = ELFFile(BytesIO(data))

    def file_offset_for_vma(vma: int) -> int:
        for segment in elf.iter_segments():
            if segment.header.p_type != "PT_LOAD":
                continue
            lo = int(segment.header.p_vaddr)
            hi = lo + int(segment.header.p_filesz)
            if lo <= vma < hi:
                return int(segment.header.p_offset) + (vma - lo)
        fail(f"VMA is not backed by file bytes: {vma:#x}")
        raise AssertionError("unreachable")

    def vma_for_file_offset(file_offset: int) -> int:
        for segment in elf.iter_segments():
            if segment.header.p_type != "PT_LOAD":
                continue
            lo = int(segment.header.p_offset)
            hi = lo + int(segment.header.p_filesz)
            if lo <= file_offset < hi:
                return int(segment.header.p_vaddr) + (file_offset - lo)
        fail(f"file offset is not in a load segment: {file_offset:#x}")
        raise AssertionError("unreachable")

    def instructions(offset: int, size: int) -> dict[int, tuple[str, str]]:
        return {i.address: (i.mnemonic, i.op_str)
                for i in md.disasm(data[offset:offset + size], offset)}

    post = instructions(0x005E1426, 0x40)
    for address, expected in {
        0x005E1426: ("ldrb.w", "r3, [r0, #0x231]"),
        0x005E1432: ("ldr.w", "r3, [r0, #0x22c]"),
        0x005E1444: ("ldr.w", "r3, [r5, #0x22c]"),
        0x005E1448: ("blx", "r3"),
    }.items():
        if post.get(address) != expected:
            fail(f"postRender instruction at {address:#x}: {post.get(address)} != {expected}")
    print("OK: postRender reads +0x231 and loads/calls +0x22c twice")

    fill = instructions(0x00812344, 0x50)
    for address, expected in {
        0x0081234A: ("mov", "r5, r1"),
        0x0081234E: ("mov", "r4, r0"),
        0x00812350: ("ldrb.w", "r1, [r0, #0x404]"),
        0x00812354: ("mov", "r8, r2"),
        0x00812356: ("ands", "r1, r1, #1"),
        0x0081235A: ("bne", "#0x812372"),
        0x0081237E: ("str.w", "r8, [sp]"),
        0x0081238A: ("mov", "r3, r5"),
        0x0081238C: ("bl", "#0x80ad58"),
    }.items():
        if fill.get(address) != expected:
            fail(f"fillRect instruction at {address:#x}: {fill.get(address)} != {expected}")
    print("OK: fillRect uses r0=this/canvas, r1=color, r2=rect and gates on canvas +0x404 bit 0")

    helper = instructions(0x0080AD58, 0x200)
    color_reads = {
        0x0080ADD2: ("ldrb", "r3, [r6]"),
        0x0080ADDE: ("ldrb", "r3, [r6, #1]"),
        0x0080ADEC: ("ldrb", "r3, [r6, #2]"),
        0x0080ADF2: ("ldrb", "r3, [r6, #3]"),
    }
    rect_reads = {
        0x0080AE42: ("ldrsh.w", "r3, [r8]"),
        0x0080AE48: ("ldrsh.w", "r2, [r8, #4]"),
        0x0080AE52: ("ldrsh.w", "r2, [r8, #6]"),
        0x0080AE5A: ("ldrsh.w", "r3, [r8, #2]"),
    }
    for label, rows in (("CColor byte reads", color_reads), ("Rect16 signed-halfword reads", rect_reads)):
        for address, expected in rows.items():
            if helper.get(address) != expected:
                fail(f"{label} at {address:#x}: {helper.get(address)} != {expected}")
        print(f"OK: {label}")

    callers_a = instructions(0x005E1320, 0x24)
    callers_b = instructions(0x005E8490, 0x38)
    if callers_a.get(0x005E1334) != ("bl", "#0x829b4a"):
        fail(f"first addFullScreen candidate caller: {callers_a.get(0x005E1334)}")
    if callers_a.get(0x005E133A) != ("strb.w", "r3, [r4, #0x224]"):
        fail(f"first caller post-call field write: {callers_a.get(0x005E133A)}")
    if callers_b.get(0x005E84B4) != ("bl", "#0x829b4a"):
        fail(f"second addFullScreen candidate caller: {callers_b.get(0x005E84B4)}")
    print("OK: addFullScreen candidate has two callers; one writes ge+0x224 after the call")

    # Resolve RTTI and vtable bytes through ELF load segments. The RTTI object
    # for GraphicsContext3DOGL points at its mangled name, and the primary
    # address point follows the standard offset-to-top/typeinfo pair.
    typeinfo_vma = 0x0125363C
    typeinfo_file_off = file_offset_for_vma(typeinfo_vma)
    if typeinfo_file_off != 0x0124B63C:
        fail(f"GraphicsContext3DOGL RTTI file offset: {typeinfo_file_off:#x}")
    typeinfo_name_ptr = int.from_bytes(data[typeinfo_file_off + 4:typeinfo_file_off + 8], "little")
    if typeinfo_name_ptr != 0x00EF4E62:
        fail(f"GraphicsContext3DOGL RTTI name pointer: {typeinfo_name_ptr:#x}")
    name_file_off = file_offset_for_vma(typeinfo_name_ptr)
    rtti_name = b"N6gemini20GraphicsContext3DOGLE\x00"
    if data[name_file_off:name_file_off + len(rtti_name)] != rtti_name:
        fail("GraphicsContext3DOGL RTTI name bytes differ")

    rel_dyn = elf.get_section_by_name(".rel.dyn")
    dynsym = elf.get_section_by_name(".dynsym")
    typeinfo_vptr_reloc = None
    if rel_dyn is not None and dynsym is not None:
        for rel in rel_dyn.iter_relocations():
            if int(rel["r_offset"]) == typeinfo_vma:
                typeinfo_vptr_reloc = rel
                break
    if (typeinfo_vptr_reloc is None or int(typeinfo_vptr_reloc["r_info_type"]) != 2
            or dynsym.get_symbol(int(typeinfo_vptr_reloc["r_info_sym"])).name
            != "_ZTVN10__cxxabiv120__si_class_type_infoE"):
        fail("GraphicsContext3DOGL RTTI vptr is not the expected __si_class_type_info relocation")
    if int.from_bytes(data[typeinfo_file_off:typeinfo_file_off + 4], "little") != 8:
        fail("GraphicsContext3DOGL RTTI vptr relocation addend is not 8")

    vtable_file_off = file_offset_for_vma(0x01253650)
    if vtable_file_off != 0x0124B650:
        fail(f"GraphicsContext3DOGL vtable file offset: {vtable_file_off:#x}")
    header_file_off = vtable_file_off - 8
    header_offset_to_top = int.from_bytes(data[header_file_off:header_file_off + 4], "little")
    header_typeinfo = int.from_bytes(data[header_file_off + 4:header_file_off + 8], "little")
    if header_offset_to_top != 0 or header_typeinfo != typeinfo_vma:
        fail(f"GraphicsContext3DOGL vtable header: offset={header_offset_to_top:#x}, typeinfo={header_typeinfo:#x}")
    fill_slot_file_off = vtable_file_off + 0x7C
    fill_slot = int.from_bytes(data[fill_slot_file_off:fill_slot_file_off + 4], "little")
    if fill_slot != 0x00812345:
        fail(f"GraphicsContext3DOGL vtable fillRect slot: {fill_slot:#x}")
    print("OK: GraphicsContext3DOGL RTTI/name and vtable header; address-point slot +0x7c -> 0x00812345")

    for offset, name in {
        0x127F740: b"glTexImage2D",
        0x127F830: b"glTexSubImage2D",
        0x127EB10: b"glDrawArrays",
        0x127EB40: b"glDrawElements",
        0x1280490: b"eglSwapBuffers",
    }.items():
        if data[offset:offset + len(name)] != name:
            fail(f"embedded GLES/EGL name at file offset {offset:#x}")
        print(f"OK: embedded name {name.decode()} at file +{offset:#x} / VMA +{vma_for_file_offset(offset):#x}")

    print("NOTE: addFullScreen candidate is fingerprinted; no redraw-safe contract is asserted")
    print("NOTE: no textured draw ABI, GLES dispatch table, pixel format, or GL state contract is asserted")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
