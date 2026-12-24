#!/usr/bin/env python3
"""Build and statically preflight the self-contained Port 6 status probe."""
from __future__ import annotations

import hashlib
import os
from pathlib import Path
import re
import shutil
import struct
import subprocess
import sys

from capstone import Cs, CS_ARCH_ARM, CS_MODE_THUMB, CS_MODE_LITTLE_ENDIAN

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
OUT = HERE / "build"
MOD = OUT / "WallB1Port6StatusProbe.mod"
ROOT_MOD = ROOT / "WallB1Port6StatusProbe.mod"
FW_DEFAULT = Path("/home/brennan/a7iii/fw_unpacked/firmware.tar_unpacked/"
                  "0700_part_image/dev/nflasha3_unpacked/av-cam.bin")
FW_BASE = 0x635C6000
FW_SIZE = 18_449_784
FW_SHA256 = "e1b0f84e8323005a34b43de6dd0083fca712d2c654f0d9716512e0a54631bbe7"
HOOK, HOOK_STOCK = 0x63A374D8, 0x815DF000
HOOK_BYTES = bytes.fromhex("00 f0 5d 81")
RESUME_CONTINUE, RESUME_PREFLIGHT0 = 0x63A374DC, 0x63A37796
WINDOW, WINDOW_SIZE = 0x64695F00, 0x280
WINDOW_END = WINDOW + WINDOW_SIZE - 1
HEADER_SIZE, SLOT_OFF, SLOT_COUNT, SLOT_WORDS = 0x24, 0x24, 1, 12
SLOT_SIZE = SLOT_WORDS * 4
SLOT_PAD = 4
TRAMP_OFF = SLOT_OFF + SLOT_COUNT * SLOT_SIZE + SLOT_PAD
TRAMP = WINDOW + TRAMP_OFF
TRAMP_CAP = WINDOW_SIZE - TRAMP_OFF - 0x20
TRAILING_SLACK = 0x20
MOD_NAME, SMOD_MAGIC = b"Wall B1 Port6 Status Probe", 0x444F4D53
ROUTE_F_YUV_WINDOW = (0x64696300, 0x64696500)
ZIG = Path.home() / ".local/bin/python-zig"
TOOLS = {"objcopy": "llvm-objcopy", "readelf": "llvm-readelf", "nm": "llvm-nm"}
CC_FLAGS = [
    "-target", "thumb-linux-gnueabi", "-mthumb", "-mcpu=cortex_a5",
    "-mfloat-abi=softfp", "-mfpu=vfpv4-d16", "-Os", "-fno-vectorize",
    "-fno-slp-vectorize", "-ffreestanding", "-fno-builtin", "-nostdlib",
    "-fno-stack-protector", "-fomit-frame-pointer", "-fstack-usage",
    "-Wall", "-Wextra", "-Werror", "-fpie", "-fvisibility=hidden",
]


def run(argv: list[str], *, env: dict[str, str] | None = None) -> str:
    cp = subprocess.run(argv, text=True, capture_output=True, env=env)
    if cp.returncode:
        if cp.stdout:
            print(cp.stdout, end="")
        if cp.stderr:
            print(cp.stderr, file=sys.stderr, end="")
        raise SystemExit(cp.returncode)
    return cp.stdout


def encode_bw(site: int, destination: int) -> int:
    delta = destination - (site + 4)
    if delta & 1 or not -(1 << 24) <= delta <= (1 << 24) - 2:
        raise SystemExit(f"B.W range/alignment failure: {site:#x}->{destination:#x}")
    bits = delta & 0x01FFFFFF
    sign, i1, i2 = (bits >> 24) & 1, (bits >> 23) & 1, (bits >> 22) & 1
    j1, j2 = (~(i1 ^ sign)) & 1, (~(i2 ^ sign)) & 1
    hi = 0xF000 | (sign << 10) | ((bits >> 12) & 0x3FF)
    lo = 0x9000 | (j1 << 13) | (j2 << 11) | ((bits >> 1) & 0x7FF)
    return hi | (lo << 16)


def fnv1a(data: bytes) -> int:
    value = 0x811C9DC5
    for byte in data:
        value = ((value ^ byte) * 0x01000193) & 0xFFFFFFFF
    return value


def symbols(path: Path) -> dict[str, int]:
    found: dict[str, int] = {}
    for line in run([TOOLS["nm"], "-n", str(path)]).splitlines():
        fields = line.split()
        if len(fields) >= 3 and re.fullmatch(r"[0-9a-fA-F]+", fields[0]):
            found[fields[-1]] = int(fields[0], 16)
    return found


def firmware_gate(path: Path) -> bytes:
    data = path.read_bytes()
    digest = hashlib.sha256(data).hexdigest()
    if (len(data), digest) != (FW_SIZE, FW_SHA256):
        raise SystemExit(f"firmware pin mismatch: {len(data)} B sha256={digest}")
    off = HOOK - FW_BASE
    actual = data[off:off + 4]
    if actual != HOOK_BYTES or struct.unpack("<I", actual)[0] != HOOK_STOCK:
        raise SystemExit(f"stock hook mismatch: {actual.hex(' ')}")
    md = Cs(CS_ARCH_ARM, CS_MODE_THUMB | CS_MODE_LITTLE_ENDIAN)
    md.detail = True
    original = data[off - 2:off + 4]
    dis = list(md.disasm(original, HOOK - 2))
    got = [(i.mnemonic.lower(), i.op_str.lower().replace(" ", "")) for i in dis]
    if len(dis) != 2 or dis[0].address != HOOK - 2 or \
            dis[0].mnemonic.lower() != "cmp" or \
            dis[0].op_str.lower().replace(" ", "") != "r0,#0" or \
            dis[1].mnemonic.lower() != "beq.w" or \
            (dis[1].operands[0].imm & ~1) != RESUME_PREFLIGHT0:
        raise SystemExit(f"unexpected stock hook disassembly: {got!r}")
    start = WINDOW - FW_BASE
    if any(data[start:start + WINDOW_SIZE]):
        raise SystemExit("scratch window is not zero-filled in pinned firmware")
    if not (WINDOW + WINDOW_SIZE <= ROUTE_F_YUV_WINDOW[0] or
            ROUTE_F_YUV_WINDOW[1] <= WINDOW):
        raise SystemExit("scratch overlaps RouteFYuvProbe window")
    if (WINDOW, WINDOW_END, HEADER_SIZE, SLOT_OFF, SLOT_WORDS, TRAMP_OFF,
            TRAMP_CAP) != (0x64695F00, 0x6469617F, 0x24, 0x24, 12, 0x58, 0x208):
        raise SystemExit("scratch layout constants changed unexpectedly")
    if HOOK & 3 or HOOK_STOCK != struct.unpack("<I", actual)[0]:
        raise SystemExit("aligned hook word contract failed")
    print(f"Firmware PASS: {len(data)} B sha256={digest}")
    print(f"Hook PASS: 0x{HOOK:08x} bytes={actual.hex(' ')}; beq.w "
          f"{RESUME_PREFLIGHT0:#010x}; r0=preflight_ret, r4=port, r5=slot; "
          "Z was set by cmp r0,#0 at hook-2")
    print(f"Scratch PASS: 0x{WINDOW:08x}..0x{WINDOW_END:08x} ({WINDOW_SIZE:#x} B); "
          "zero; runtime-proven by mutually exclusive WallB1ErrTrace")
    return data


def source_gate() -> None:
    c = (HERE / "wall_b1_port6_status_probe.c").read_text()
    asm = (HERE / "wall_b1_port6_status_probe_trampoline.S").read_text()
    c_required = (
        '#define LOG_PATH "/tmp_bt/wall_b1_port6_status_probe.log"',
        "#define HOOK_VA 0x63a374d8u", "#define HOOK_STOCK 0x815df000u",
        "#define HOOK_RESUME_CONTINUE_VA 0x63a374dcu",
        "#define HOOK_RESUME_PREFLIGHT0_VA 0x63a37796u", "#define WINDOW_VA 0x64695f00u",
        "#define WINDOW_END 0x6469617fu", "#define WINDOW_SIZE 0x280u",
        "#define HEADER_SIZE 0x24u", "#define SLOT_OFF 0x24u", "#define SLOT_COUNT 1u",
        "#define SLOT_WORDS 12u", "#define SLOT_PAD 0x4u", "#define TRAMP_OFF 0x58u",
        "#define TRAMP_CAP (WINDOW_SIZE - TRAMP_OFF - 0x20u)",
        "#define TRAILING_SLACK 0x20u", '"dmb sy"', "sleep_50ms() < 0",
        "while (polls < 30u && stable_reads < 3u)",
        '"wall_b1_port6_status_probe precheck=PASS hook_stock scratch_zero"',
        '"wall_b1_port6_status_probe armed=PASS self_contained_trampoline"',
        '"wall_b1_port6_status_probe drain_ok=PASS"',
        '"wall_b1_port6_status_probe zero_window=SKIPPED_DRAIN_FAIL"',
        '"wall_b1_port6_status_probe total_entries"',
        '"wall_b1_port6_status_probe p6_entries"',
        '"wall_b1_port6_status_probe p6_preflight0"',
        '"wall_b1_port6_status_probe p6_null_slot"',
        '"wall_b1_port6_status_probe p6_zero_13c"',
        '"wall_b1_port6_status_probe p6_pass"',
        '"wall_b1_port6_status_probe reason"',
        '"wall_b1_port6_status_probe preflight_ret"',
        '"wall_b1_port6_status_probe port_mode_20"',
        '"wall_b1_port6_status_probe slot_field_13c"',
        '"wall_b1_port6_status_probe slot_state_174"',
        '"wall_b1_port6_status_probe flag_11c"',
        '"wall_b1_port6_status_probe flag_11d"',
        '"wall_b1_port6_status_probe port_word_8c"',
        '"wall_b1_port6_status_probe acq_proc_idx"',
        '"wall_b1_port6_status_probe acq_idx"',
        '"wall_b1_port6_status_probe proc_idx"',
        '*hook = site_branch;', '*hook = HOOK_STOCK;',
    )
    missing = [fragment for fragment in c_required if fragment not in c]
    if missing:
        raise SystemExit(f"C source contract missing {missing!r}")
    if c.count('sys_open("/dev/mem"') != 1 or \
            c.count("*hook = site_branch;") != 1 or \
            c.count("*hook = HOOK_STOCK;") != 1:
        raise SystemExit("lifecycle gate: one devmem open and one aligned store per hook path required")
    if "cacheflush" in c.lower() or "probe_pre" in c or "probe_post" in c:
        raise SystemExit("C lifecycle contains cacheflush or a forbidden trampoline callback")
    if c.count('__asm__ volatile("dmb sy" ::: "memory");') < 3:
        raise SystemExit("lifecycle gate: DMB missing after hook/window stores")
    off = c.split("static void wall_b1_port6_status_probe_off", 1)[1]
    if off.find("if (!drained)") < 0 or off.find("if (!drained)") > off.find("zero_window(words);"):
        raise SystemExit("OFF gate: scratch clear must follow successful bounded drain")
    if "words[0] != HEADER_MAGIC" not in off:
        raise SystemExit("OFF gate: scratch magic must guard cleanup")

    asm_code = re.sub(r"/\*.*?\*/|//[^\n]*", "", asm, flags=re.S)
    calls = [(m.group(1).lower(), m.group(2).lower()) for m in
             re.finditer(r"(?im)^\s*(blx?)\s+([a-z0-9]+)\b", asm_code)]
    if calls:
        raise SystemExit(f"trampoline call gate: external calls forbidden, got {calls}")
    if re.search(r"(?im)^\s*svc\b", asm_code):
        raise SystemExit("trampoline syscall gate: svc is forbidden")
    for fragment in (
        "push.w  {r0-r12, lr}", "pop.w   {r0-r12, lr}",
        "mrs     r12, APSR", "msr     APSR_nzcvqg, r12",
        "ldr     r10, [r8, #0]", "ldr     r11, [r8, #16]",
        "movw    r0, #0x1d88", "movt    r0, #0x6416",
        "cmp     r11, r0",
        "tst     r6, #3", "tst     r11, #3",
        "movw    r0, #0", "movt    r0, #0x6000",
        "movw    r0, #0xfed8", "movw    r0, #0xfe88", "movt    r0, #0x67ff",
        "ldr     r0, [r6, #0x13c]", "ldr     r0, [r6, #0x174]",
        "ldr     r0, [r11, #0x20]", "ldr     r0, [r11, #0x11c]",
        "ldr     r0, [r11, #0x8c]", "ldr     r0, [r11, #0x120]",
        "ldr     r0, [r11, #0x124]", "ldr     r0, [r11, #0x78]",
        "ldr     r1, [r11, #0x80]", "ldrex   r0, [r9, #32]",
        "cmp     r0, #0", "wall_b1_port6_status_tramp_tail_continue:",
        "wall_b1_port6_status_tramp_tail_preflight0:",
        "wall_b1_port6_status_tramp_literals:", ".ltorg",
    ):
        if fragment not in asm:
            raise SystemExit(f"trampoline source contract missing {fragment!r}")
    print("Source PASS: no trampoline calls; guarded early-exit snapshot; bounded OFF drain")
    print(f"Scratch layout PASS: header={HEADER_SIZE:#x}; slots={SLOT_COUNT}x{SLOT_SIZE:#x}; "
          f"trampoline_off={TRAMP_OFF:#x}; capacity={TRAMP_CAP:#x}; slack={TRAILING_SLACK:#x}")


def no_relocations(path: Path) -> None:
    output = run([TOOLS["readelf"], "--relocs", str(path)])
    if re.search(r"(?m)^\s*[0-9a-fA-F]+\s+[0-9a-fA-F]+\s+R_ARM_", output):
        raise SystemExit(f"relocation gate failed for {path.name}:\n{output}")
    print(f"Relocation PASS: {path.name} has zero relocations")


def empty_data_gate(elf: Path) -> None:
    output = run([TOOLS["readelf"], "--sections", "--wide", str(elf)])
    for line in output.splitlines():
        match = re.match(r"\s*\[\s*\d+\]\s+(\S+)\s+\S+\s+\S+\s+\S+\s+([0-9a-fA-F]+)", line)
        if match and match.group(1) in {".data", ".bss", ".got", ".got.plt"}:
            if int(match.group(2), 16):
                raise SystemExit(f"nonempty {match.group(1)} in final ELF")
    print("Data PASS: empty .data/.bss/.got")


def verify_output(firmware: bytes, code: bytes, image: bytes,
                  start: int, cont: int, preflight0: int, literals: int, life: int) -> None:
    hook_word = encode_bw(HOOK, TRAMP)
    md = Cs(CS_ARCH_ARM, CS_MODE_THUMB | CS_MODE_LITTLE_ENDIAN)
    md.detail = True
    hook = list(md.disasm(struct.pack("<I", hook_word), HOOK))
    if len(hook) != 1 or hook[0].mnemonic.lower() != "b.w" or \
            (hook[0].operands[0].imm & ~1) != TRAMP:
        raise SystemExit("hook B.W Capstone target mismatch")
    code_size = literals - start
    dis = list(md.disasm(image[:code_size], TRAMP))
    if sum(i.size for i in dis) != code_size:
        raise SystemExit("Capstone failed to decode all trampoline instructions")
    cont_va, preflight0_va = TRAMP + cont - start, TRAMP + preflight0 - start
    cont_insn = next((i for i in dis if i.address == cont_va), None)
    preflight0_insn = next((i for i in dis if i.address == preflight0_va), None)
    if cont_insn is None or cont_insn.mnemonic.lower() != "b.w" or \
            (cont_insn.operands[0].imm & ~1) != RESUME_CONTINUE:
        raise SystemExit(f"continue tail B.W mismatch: {cont_insn!r}")
    if preflight0_insn is None or preflight0_insn.mnemonic.lower() != "b.w" or \
            (preflight0_insn.operands[0].imm & ~1) != RESUME_PREFLIGHT0:
        raise SystemExit(f"preflight-zero tail B.W mismatch: {preflight0_insn!r}")
    full = {*(f"r{i}" for i in range(13)), "lr"}
    aliases = {"sb": "r9", "sl": "r10", "fp": "r11", "ip": "r12"}

    def regset(insn) -> set[str]:
        return {aliases.get(token.strip().lower(), token.strip().lower())
                for token in insn.op_str.strip("{} ").split(",")}

    pushes = [i for i in dis if i.mnemonic.lower() == "push.w" and regset(i) == full]
    pops = [i for i in dis if i.mnemonic.lower() == "pop.w" and regset(i) == full]
    if len(pushes) != 1 or len(pops) != 1:
        raise SystemExit(f"full-register save/restore mismatch push={len(pushes)} pop={len(pops)}")
    if sum(i.mnemonic.lower() == "mrs" and "apsr" in i.op_str.lower() for i in dis) != 1 or \
            sum(i.mnemonic.lower() == "msr" and "apsr_nzcvqg" in i.op_str.lower() for i in dis) != 1:
        raise SystemExit("APSR save/restore mismatch")
    call_ops = [(i.mnemonic.lower(), i.op_str.lower()) for i in dis
                if i.mnemonic.lower() in {"bl", "blx"}]
    if call_ops:
        raise SystemExit(f"trampoline has forbidden calls: {call_ops!r}")
    if sum(i.mnemonic.lower() == "ldrex" for i in dis) < 9 or \
            sum(i.mnemonic.lower() == "strex" for i in dis) < 9:
        raise SystemExit("atomic in-flight/six-counter/latch updates missing")
    if sum(i.mnemonic.lower() == "dmb" for i in dis) < 2:
        raise SystemExit("scratch publication barriers missing")

    literal_refs: set[int] = set()
    for insn in dis:
        if not insn.mnemonic.lower().startswith("ldr"):
            continue
        match = re.search(r"\[pc,\s*#?(0x[0-9a-f]+|[0-9]+)\]", insn.op_str, re.I)
        if match:
            address = ((insn.address + 4) & ~3) + int(match.group(1), 0)
            if not TRAMP <= address < TRAMP + len(image):
                raise SystemExit(f"literal escapes copied trampoline: {insn.address:#x}->{address:#x}")
            literal_refs.add(address)
    if any(address < TRAMP + literals - start for address in literal_refs):
        raise SystemExit("literal pool is not wholly after trampoline code")

    branch_ops = {"b", "beq", "bne", "bhi", "blo", "bhs", "bls", "bgt", "bge",
                  "blt", "ble", "bcs", "bcc", "bmi", "bpl", "bvs", "bvc", "cbz", "cbnz"}
    for insn in dis:
        if insn.mnemonic.lower().split(".", 1)[0] not in branch_ops:
            continue
        target = insn.operands[-1].imm & ~1
        if insn.address == cont_va:
            if target != RESUME_CONTINUE:
                raise SystemExit("continue branch escaped to wrong VA")
        elif insn.address == preflight0_va:
            if target != RESUME_PREFLIGHT0:
                raise SystemExit("preflight-zero branch escaped to wrong VA")
        elif not TRAMP <= target < TRAMP + code_size:
            raise SystemExit(f"trampoline internal branch escapes image: {insn.address:#x}->{target:#x}")
    if firmware[HOOK - FW_BASE:HOOK - FW_BASE + 4] != HOOK_BYTES:
        raise SystemExit("firmware hook bytes changed during build")
    if life & ~1 >= len(code):
        raise SystemExit("lifecycle entry outside SMOD code")

    print(f"Patch range {HOOK:#010x}..{HOOK + 4:#010x}: "
          f"{HOOK_BYTES.hex(' ')} -> {struct.pack('<I', hook_word).hex(' ')}")
    print(f"Capstone hook entry: {hook[0].address:#010x}: {hook[0].mnemonic} {hook[0].op_str}")
    print(f"Capstone trampoline: {len(dis)} instructions, {len(image)} B, no external calls; "
          f"preflight!=0 -> {RESUME_CONTINUE:#010x}, preflight==0 -> {RESUME_PREFLIGHT0:#010x}")
    print("Capstone ABI PASS: full register/SP frame and APSR restored; stock CMP/BEQ "
          "decision reproduced; internal branches and literals bounded")


def main() -> int:
    firmware = firmware_gate(FW_DEFAULT)
    source_gate()
    for tool in TOOLS.values():
        if shutil.which(tool) is None:
            raise SystemExit(f"missing build tool: {tool}")
    if not ZIG.is_file():
        raise SystemExit(f"Zig CLI not found: {ZIG}")
    OUT.mkdir(parents=True, exist_ok=True)
    env = os.environ.copy()
    env["ZIG_GLOBAL_CACHE_DIR"] = "/home/brennan/.cache/zig-a7iii"
    env["ZIG_LOCAL_CACHE_DIR"] = str(OUT / ".zig-cache")
    c_obj, s_obj = OUT / "wall_b1_port6_status_probe.o", OUT / "wall_b1_port6_status_probe_trampoline.o"
    elf, text_path, linker = (OUT / "wall_b1_port6_status_probe.elf",
                              OUT / "wall_b1_port6_status_probe.text.bin",
                              OUT / "mod_v2.ld")
    linker.write_text('''OUTPUT_FORMAT("elf32-littlearm")
OUTPUT_ARCH(arm)
ENTRY(wall_b1_port6_status_probe_life)
SECTIONS {
  . = 0;
  .text : ALIGN(4) { KEEP(*(.text.lifecycle)) *(.text*) *(.rodata*) . = ALIGN(4); }
  .data : { *(.data*) *(.got*) }
  .bss : { *(.bss*) *(COMMON) }
  /DISCARD/ : { *(.ARM.exidx*) *(.ARM.extab*) *(.eh_frame*) *(.comment*) *(.note*) }
}
''')
    cc = [str(ZIG), "cc", *CC_FLAGS]
    run(cc + ["-c", str(HERE / "wall_b1_port6_status_probe.c"), "-o", str(c_obj)], env=env)
    run(cc + ["-c", str(HERE / "wall_b1_port6_status_probe_trampoline.S"), "-o", str(s_obj)], env=env)
    no_relocations(s_obj)
    run([str(ZIG), "ld.lld", "--build-id=none", "-T", str(linker),
         str(c_obj), str(s_obj), "-o", str(elf)], env=env)
    no_relocations(elf)
    empty_data_gate(elf)
    run([TOOLS["objcopy"], "--dump-section", f".text={text_path}", str(elf)])
    code = bytearray(text_path.read_bytes())
    sym = symbols(elf)
    required = {"wall_b1_port6_status_probe_life", "wall_b1_port6_status_tramp_start",
                "wall_b1_port6_status_tramp_tail_continue",
                "wall_b1_port6_status_tramp_tail_preflight0",
                "wall_b1_port6_status_tramp_literals",
                "wall_b1_port6_status_tramp_end"}
    if not required <= sym.keys():
        raise SystemExit(f"missing linked symbols: {sorted(required - sym.keys())}")
    start = sym["wall_b1_port6_status_tramp_start"] & ~1
    cont = sym["wall_b1_port6_status_tramp_tail_continue"] & ~1
    preflight0 = sym["wall_b1_port6_status_tramp_tail_preflight0"] & ~1
    literals = sym["wall_b1_port6_status_tramp_literals"] & ~1
    end = sym["wall_b1_port6_status_tramp_end"] & ~1
    life = sym["wall_b1_port6_status_probe_life"] | 1
    size = end - start
    if not (0 <= start < cont and cont + 4 <= preflight0 and
            preflight0 + 4 == literals <= end <= len(code)):
        raise SystemExit(f"invalid trampoline bounds {start:#x}/{cont:#x}/{preflight0:#x}/{literals:#x}/{end:#x}")
    if size & 3 or not size or size > TRAMP_CAP or WINDOW_SIZE - (TRAMP_OFF + size) < TRAILING_SLACK:
        raise SystemExit(f"trampoline size/alignment/slack failure: size={size:#x}")
    cont_word = encode_bw(TRAMP + cont - start, RESUME_CONTINUE)
    preflight0_word = encode_bw(TRAMP + preflight0 - start, RESUME_PREFLIGHT0)
    struct.pack_into("<I", code, cont, cont_word)
    struct.pack_into("<I", code, preflight0, preflight0_word)
    code.extend(b"\0" * ((-len(code)) & 3))
    text_path.write_bytes(code)
    run([TOOLS["objcopy"], "--update-section", f".text={text_path}", str(elf)])
    image = bytes(code[start:end])
    (OUT / "wall_b1_port6_status_probe_trampoline.bin").write_bytes(image)

    header = struct.pack("<III32s6I", SMOD_MAGIC, 2, 0, MOD_NAME.ljust(32, b"\0"),
                         len(code), fnv1a(code), 0, life, life, 0)
    MOD.write_bytes(header + code)
    ROOT_MOD.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(MOD, ROOT_MOD)
    raw = MOD.read_bytes()
    if len(raw) & 3 or len(raw) != 68 + len(code):
        raise SystemExit("SMOD alignment/size gate failed")
    magic, version, flags, name, code_size, checksum, bss, on, off, hooks = struct.unpack_from(
        "<III32s6I", raw)
    if (magic, version, flags, name.split(b"\0", 1)[0]) != \
            (SMOD_MAGIC, 2, 0, MOD_NAME) or code_size != len(code) or \
            checksum != fnv1a(code) or bss or on != off or hooks or not (on & 1):
        raise SystemExit("SMOD identity/FNV/lifecycle gate failed")
    verify_output(firmware, bytes(code), image, start, cont, preflight0, literals, life)
    slack = WINDOW_SIZE - TRAMP_OFF - size
    print(f"SMOD PASS: {len(raw)} B code={code_size} B FNV={checksum:#010x}; "
          f"alignment={len(raw) % 4} remainder")
    print(f"Scratch use PASS: header+slots={TRAMP_OFF:#x} B; trampoline={size:#x} B; "
          f"total={TRAMP_OFF + size:#x} B <= {WINDOW_SIZE:#x}; slack={slack:#x} B")
    print(f"Built {MOD}: {len(raw)} B sha256={hashlib.sha256(raw).hexdigest()}")
    print(f"Copied {ROOT_MOD}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
