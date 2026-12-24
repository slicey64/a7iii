#!/usr/bin/env python3
"""Build and statically preflight WallB1RcvIsrTrace.mod."""

from __future__ import annotations

import argparse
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
WORKSPACE = HERE.parent
OUT_DIR = HERE / "build"
OUT_MOD = OUT_DIR / "WallB1RcvIsrTrace.mod"
WORKSPACE_MOD = WORKSPACE / "WallB1RcvIsrTrace.mod"
DEFAULT_BIONZ = Path("/home/brennan/bionz-x-research")
DEFAULT_ZIG = Path.home() / ".local/bin/python-zig"
DEFAULT_FW = Path(
    "/home/brennan/a7iii/fw_unpacked/firmware.tar_unpacked/"
    "0700_part_image/dev/nflasha3_unpacked/av-cam.bin"
)

FW_BASE = 0x635C6000
FW_SIZE = 18_449_784
FW_SHA256 = "e1b0f84e8323005a34b43de6dd0083fca712d2c654f0d9716512e0a54631bbe7"
HOOK_VA = 0x63A374D8
HOOK_STOCK = 0x815DF000
HOOK_BYTES = bytes.fromhex("00 f0 5d 81")
WINDOW_VA = 0x64695F00
WINDOW_SIZE = 0x280
WINDOW_END = WINDOW_VA + WINDOW_SIZE
TRAMP_VA = 0x64696020
TRAMP_OFF = 0x120
TRAMP_CAPACITY = 0x140
TRAILING_SLACK = 0x20
HEADER_MAGIC = 0x54524257
ROUTE_YUV = (0x64696300, 0x64696500)
ZERO_FILL = (0x64045400, 0x64696C00)
CC_FLAGS = [
    "-target", "thumb-linux-gnueabi", "-mthumb", "-mcpu=cortex_a5",
    "-mfloat-abi=softfp", "-mfpu=vfpv4-d16", "-Os", "-fno-vectorize",
    "-fno-slp-vectorize", "-ffreestanding", "-fno-builtin", "-nostdlib",
    "-fno-stack-protector", "-fomit-frame-pointer", "-fstack-usage",
    "-Wall", "-Wextra", "-Werror", "-fpie", "-fvisibility=hidden",
]
BAD_RELOCS = {
    "R_ARM_ABS32", "R_ARM_GOTOFF32", "R_ARM_GOTPC", "R_ARM_GOT32",
    "R_ARM_PLT32", "R_ARM_GLOB_DAT", "R_ARM_JUMP_SLOT", "R_ARM_TARGET1",
}


def run(cmd: list[str], *, cwd: Path | None = None,
        env: dict[str, str] | None = None) -> str:
    result = subprocess.run(cmd, cwd=cwd, env=env, capture_output=True, text=True)
    if result.stdout:
        print(result.stdout, end="")
    if result.returncode:
        if result.stderr:
            print(result.stderr, file=sys.stderr, end="")
        raise SystemExit(result.returncode)
    if result.stderr:
        print(result.stderr, file=sys.stderr, end="")
    return result.stdout


def tool(name: str) -> str:
    found = shutil.which(name)
    if not found:
        raise SystemExit(f"required tool not found: {name}")
    return found


def encode_bw(site: int, destination: int) -> int:
    delta = destination - (site + 4)
    if delta & 1 or not -(1 << 24) <= delta <= (1 << 24) - 2:
        raise SystemExit("hook branch range/alignment failure")
    bits = delta & 0x01FFFFFF
    s, i1, i2 = (bits >> 24) & 1, (bits >> 23) & 1, (bits >> 22) & 1
    j1, j2 = (~(i1 ^ s)) & 1, (~(i2 ^ s)) & 1
    return (0xF000 | (s << 10) | ((bits >> 12) & 0x3FF)) | (
        (0x9000 | (j1 << 13) | (j2 << 11) | ((bits >> 1) & 0x7FF)) << 16
    )


def verify_firmware(path: Path) -> bytes:
    fw = path.read_bytes()
    digest = hashlib.sha256(fw).hexdigest()
    if len(fw) != FW_SIZE or digest != FW_SHA256:
        raise SystemExit(f"firmware identity mismatch: bytes={len(fw)} sha256={digest}")
    off = HOOK_VA - FW_BASE
    actual = fw[off:off + 4]
    if actual != HOOK_BYTES or struct.unpack("<I", actual)[0] != HOOK_STOCK:
        raise SystemExit(f"stock hook mismatch: {actual.hex()} / {struct.unpack('<I', actual)[0]:#x}")
    md = Cs(CS_ARCH_ARM, CS_MODE_THUMB | CS_MODE_LITTLE_ENDIAN)
    md.detail = True
    insns = list(md.disasm(actual, HOOK_VA))
    if len(insns) != 1 or insns[0].mnemonic.lower() != "beq.w" or \
            insns[0].operands[0].imm & ~1 != 0x63A37796:
        raise SystemExit(f"stock hook disassembly mismatch: {[(i.mnemonic, i.op_str) for i in insns]}")
    woff = WINDOW_VA - FW_BASE
    dirty = next((i for i, b in enumerate(fw[woff:woff + WINDOW_SIZE]) if b), None)
    if dirty is not None:
        raise SystemExit(f"scratch zero-fill mismatch at +{dirty:#x}")
    if not (ZERO_FILL[0] <= WINDOW_VA and WINDOW_END <= ZERO_FILL[1]):
        raise SystemExit("scratch window outside known firmware zero-fill interval")
    if not (WINDOW_END <= ROUTE_YUV[0] or ROUTE_YUV[1] <= WINDOW_VA):
        raise SystemExit("scratch window overlaps RouteFYuvProbe")
    if HOOK_VA & 3 or TRAMP_VA != WINDOW_VA + TRAMP_OFF or \
            TRAMP_OFF + TRAMP_CAPACITY + TRAILING_SLACK != WINDOW_SIZE:
        raise SystemExit("hook/window geometry mismatch")
    branch = encode_bw(HOOK_VA, TRAMP_VA)
    md = Cs(CS_ARCH_ARM, CS_MODE_THUMB | CS_MODE_LITTLE_ENDIAN)
    md.detail = True
    decoded = list(md.disasm(struct.pack("<I", branch), HOOK_VA))
    if len(decoded) != 1 or \
            decoded[0].mnemonic.lower() != "b.w" or decoded[0].operands[0].imm & ~1 != TRAMP_VA:
        raise SystemExit(f"B.W encoding mismatch: {branch:#010x} {decoded!r}")
    print(
        f"Firmware gate PASS: {len(fw)} B sha256={digest}; hook={HOOK_VA:#010x} "
        f"stock={struct.unpack('<I', actual)[0]:#010x} disasm=beq.w #0x63a37796"
    )
    print(
        f"Scratch gate PASS: [{WINDOW_VA:#010x},{WINDOW_END:#010x}) {WINDOW_SIZE:#x} B; "
        f"zero-fill, aligned hook, B.W={branch:#010x}, RouteFYuvProbe disjoint"
    )
    return fw


def source_contract() -> None:
    c = (HERE / "wall_b1_rcv_isr_trace.c").read_text().lower()
    asm = (HERE / "wall_b1_rcv_isr_trace_trampoline.S").read_text().lower()
    required = (
        '#define log_path "/tmp_bt/wall_b1_rcv_isr_trace.log"',
        "#define hook_va 0x63a374d8u", "#define hook_stock 0x815df000u",
        "#define window_va 0x64695f00u", "#define window_size 0x280u",
        "#define tramp_off 0x120u", "#define tramp_capacity 0x140u",
        "#define tramp_va (window_va + tramp_off)",
        "#define header_magic 0x54524257u",
        '"dmb sy"', "while (polls < 30u && stable_reads < 3u)",
        '"wall_b1_rcv_isr_trace precheck=pass stock_hook zero_0x280"',
        '"wall_b1_rcv_isr_trace armed=pass telemetry_only"',
        '"wall_b1_rcv_isr_trace off_before"',
        '"wall_b1_rcv_isr_trace off_hook_live_raw"',
        '"wall_b1_rcv_isr_trace drain_polls"',
        '"wall_b1_rcv_isr_trace drain_first"',
        '"wall_b1_rcv_isr_trace drain_final"',
        '"wall_b1_rcv_isr_trace zero_window=skipped_drain_fail"',
        '"wall_b1_rcv_isr_trace trampoline_readback=pass"',
        '"wall_b1_rcv_isr_trace unused_slack=pass"',
        '"wall_b1_rcv_isr_trace status=pass stock_restored"',
        '"wall_b1_rcv_isr_trace status=pass already_stock"',
        'write_hook_word(hook, site_branch);', 'write_hook_word(hook, hook_stock);',
        '*hook = value;',
    )
    missing = [item for item in required if item not in c]
    if missing:
        raise SystemExit(f"source safety contract missing {missing!r}")
    if c.count('*hook = value;') != 1 or c.count('write_hook_word(hook, site_branch);') != 1 or \
            c.count('write_hook_word(hook, hook_stock);') != 2:
        raise SystemExit("expected one shared aligned hook store and one ON/OFF call each (plus rollback)")
    if c.count('sys_open("/dev/mem"') != 1:
        raise SystemExit("expected one /dev/mem open helper")
    if "#define header_magic 0x54524257u" not in c:
        raise SystemExit("WBRT header magic missing")
    forbidden = ("0xf381", "0xf391")
    if any(token in c.lower() for token in forbidden):
        raise SystemExit("C source contains a forbidden MMIO/global address read")
    for fragment in (
        "push.w  {r0-r12, lr}", "pop.w   {r0-r12, lr}",
        "mrs     r8, apsr", "msr     apsr_nzcvq, r8",
        "cmp     r0, #0", "beq     .ltake_7796", "nop.w",
        "subw    r9, pc, #0x12c",
        "lsrs    r0, r4, #24", "lsls    r0, r4, #30", "adds    r0, r4, #0x120",
        "addw    r10, r9, #4", "subs    r0, #1",
        "ldrb    r0, [r4, #0x88]", "ldrb    r0, [r4, #0x8c]",
        "ldrh    r1, [r4, #0x80]", "ldr     r2, [r4, #0x20]",
        "ldr     r3, [r4, #0x11c]", "adds    r0, r4, #0x178",
        "ldrh    r5, [r4, #0x174]", "ldrh    r0, [r4, #0x13c]", "ldrex", "strex",
        "movw    r0, #0xf4f4",
        "movw    r0, #0x3a78",
    ):
        if fragment not in asm:
            raise SystemExit(f"trampoline source missing {fragment!r}")
    if re.search(r"\b(?:blx|svc)\b", asm, re.I):
        raise SystemExit("trampoline must not perform indirect calls or syscalls")
    if any(token in asm for token in forbidden):
        raise SystemExit("trampoline contains an MMIO address")
    print("Source safety gate PASS: guarded r4/r5 fields; fixed-RAM reads only; no MMIO")


def reloc_gate(readelf: str, path: Path, *, no_relocs: bool = False) -> None:
    result = subprocess.run([readelf, "--relocs", str(path)], capture_output=True, text=True)
    if result.returncode:
        raise SystemExit(result.stderr or result.stdout)
    if no_relocs and re.search(r"(?m)^\s*[0-9a-fA-F]+\s+[0-9a-fA-F]+\s+R_ARM_", result.stdout):
        raise SystemExit(f"relocations found in {path.name}:\n{result.stdout}")
    found = sorted(kind for kind in BAD_RELOCS if kind in result.stdout)
    if found:
        raise SystemExit(f"forbidden relocations in {path.name}: {found}")
    print(f"Relocation gate PASS: {path.name}" + (" (none)" if no_relocs else ""))


def data_gate(readelf: str, elf: Path) -> None:
    output = run([readelf, "-S", "--wide", str(elf)])
    for line in output.splitlines():
        m = re.match(r"\s*\[\s*\d+\]\s+(\S+)\s+\S+\s+\S+\s+\S+\s+([0-9a-fA-F]+)", line)
        if m and m.group(1) in {".data", ".bss", ".got", ".got.plt"} and int(m.group(2), 16):
            raise SystemExit(f"unexpected {m.group(1)} payload: {int(m.group(2),16):#x}")
    print("Data gate PASS: .data/.bss/GOT empty")


def symbols(nm: str, elf: Path) -> dict[str, int]:
    out = run([nm, "-n", str(elf)])
    found = {}
    for line in out.splitlines():
        fields = line.split()
        if len(fields) >= 3 and re.fullmatch(r"[0-9a-fA-F]+", fields[0]):
            found[fields[-1]] = int(fields[0], 16)
    return found


def inspect_trampoline(objcopy: str, nm: str, elf: Path) -> bytes:
    raw_path = OUT_DIR / "wall_b1_rcv_isr_trace.text.bin"
    run([objcopy, "--dump-section", f".text={raw_path}", str(elf)])
    text = bytearray(raw_path.read_bytes())
    syms = symbols(nm, elf)
    start_name, end_name = "wall_b1_rcv_isr_tramp_start", "wall_b1_rcv_isr_tramp_end"
    if start_name not in syms or end_name not in syms:
        raise SystemExit("trampoline bounds symbols are missing")
    start, end = syms[start_name] & ~1, syms[end_name] & ~1
    if not 0 <= start < end <= len(text):
        raise SystemExit(f"invalid trampoline bounds {start:#x}..{end:#x} / .text {len(text):#x}")
    branch_symbols = ("wall_b1_rcv_fallthrough_branch", "wall_b1_rcv_take_branch")
    if any(name not in syms for name in branch_symbols):
        raise SystemExit("tail branch patch symbols are missing")
    fall_off, take_off = [((syms[name] & ~1) - start) for name in branch_symbols]
    fall_word = encode_bw(TRAMP_VA + fall_off, 0x63A374DC)
    take_word = encode_bw(TRAMP_VA + take_off, 0x63A37796)
    text[start + fall_off:start + fall_off + 4] = struct.pack("<I", fall_word)
    text[start + take_off:start + take_off + 4] = struct.pack("<I", take_word)
    raw_path.write_bytes(text)
    image = text[start:end]
    if len(image) > TRAMP_CAPACITY or len(image) & 3 or \
            WINDOW_SIZE - (TRAMP_OFF + len(image)) < TRAILING_SLACK:
        raise SystemExit(f"trampoline size/slack invalid: {len(image):#x}")
    md = Cs(CS_ARCH_ARM, CS_MODE_THUMB | CS_MODE_LITTLE_ENDIAN)
    md.detail = True
    insns = list(md.disasm(image, TRAMP_VA))
    if sum(i.size for i in insns) != len(image):
        raise SystemExit("trampoline disassembly did not cover all bytes")
    instruction_at = {insn.address: insn for insn in insns}
    replay = [instruction_at.get(TRAMP_VA + fall_off - 4),
              instruction_at.get(TRAMP_VA + fall_off - 2),
              instruction_at.get(TRAMP_VA + fall_off),
              instruction_at.get(TRAMP_VA + take_off)]
    if any(insn is None for insn in replay) or \
            replay[0].mnemonic.lower() != "cmp" or \
            replay[0].op_str.lower().replace(" ", "") != "r0,#0" or \
            replay[1].mnemonic.lower() != "beq" or \
            replay[1].operands[0].imm & ~1 != TRAMP_VA + take_off or \
            replay[2].mnemonic.lower() != "b.w" or \
            replay[2].operands[0].imm & ~1 != 0x63A374DC or \
            replay[3].mnemonic.lower() != "b.w" or \
            replay[3].operands[0].imm & ~1 != 0x63A37796:
        raise SystemExit(f"PC-relative cmp/beq/b.w replay mismatch: {replay!r}")
    for i in insns:
        if i.mnemonic.lower().split(".", 1)[0] in {"bl", "blx"}:
            if i.mnemonic.lower().split(".", 1)[0] != "bl" or \
                    not TRAMP_VA <= (i.operands[0].imm & ~1) < TRAMP_VA + len(image):
                raise SystemExit(f"trampoline has non-local call at {i.address:#x}: {i.op_str}")
        if i.mnemonic.lower() == "svc":
            raise SystemExit("trampoline contains syscall")
    aliases = {"sb": "r9", "sl": "r10", "fp": "r11", "ip": "r12"}
    memory_accesses = []
    for i in insns:
        for op in i.operands:
            if op.type == 3:  # ARM_OP_MEM
                base = aliases.get(i.reg_name(op.mem.base).lower(), i.reg_name(op.mem.base).lower())
                off = op.mem.disp
                memory_accesses.append((i.address, i.mnemonic, base, off))
                if base not in {"r0", "r4", "r5", "r9", "r10", "r11", "r12", "sp"}:
                    raise SystemExit(f"unexpected memory base {base} at {i.address:#x}: {i.op_str}")
    allowed_store_bases = {"r7", "r9", "r10", "r11", "r12", "sp"}
    for i in insns:
        if i.mnemonic.lower().startswith(("str", "stm", "strea")):
            for op in i.operands:
                if op.type == 3:
                    base = aliases.get(i.reg_name(op.mem.base).lower(), i.reg_name(op.mem.base).lower())
                    if base not in allowed_store_bases:
                        raise SystemExit(f"write outside scratch/stack at {i.address:#x}: {i.op_str}")
    if not any(base == "r4" and off == 0x88 for _, _, base, off in memory_accesses) or \
            not any(base == "r4" and off == 0x174 for _, _, base, off in memory_accesses):
        raise SystemExit("guarded RCV object/descriptor reads are incomplete")
    if sum(i.mnemonic.lower() == "ldrex" for i in insns) < 3 or \
            sum(i.mnemonic.lower() == "strex" for i in insns) < 3:
        raise SystemExit("expected shared atomic total/counter/latch/ring increments")
    if sum(i.mnemonic.lower().startswith("stm") for i in insns) != 2:
        raise SystemExit("expected latch and rolling-ring tuple stores")
    branch = encode_bw(HOOK_VA, TRAMP_VA)
    decoded = list(md.disasm(struct.pack("<I", branch), HOOK_VA))
    if len(decoded) != 1 or decoded[0].mnemonic.lower() != "b.w" or \
            decoded[0].operands[0].imm & ~1 != TRAMP_VA:
        raise SystemExit("site B.W does not target trampoline")
    out = OUT_DIR / "wall_b1_rcv_isr_trace_trampoline.bin"
    out.write_bytes(image)
    print(
        f"Trampoline gate PASS: {len(image)} B; CMP/BEQ.W replay to stock targets; "
        f"r4/r5 guarded; zero slack={WINDOW_SIZE-TRAMP_OFF-len(image):#x} B"
    )
    return image


def stack_gate() -> None:
    reports = list(OUT_DIR.glob("*.su"))
    if not reports:
        print("Stack usage gate SKIP: compiler emitted no .su")
        return
    frames = []
    for line in max(reports, key=lambda p: p.stat().st_mtime_ns).read_text().splitlines():
        fields = line.rsplit("\t", 2)
        if len(fields) == 3:
            try:
                frames.append((fields[0], int(fields[1]), fields[2]))
            except ValueError:
                pass
    if not frames or any(kind != "static" for _, _, kind in frames) or max(x[1] for x in frames) > 1024:
        raise SystemExit(f"stack usage gate failed: {frames!r}")
    print(f"Stack usage gate PASS: max frame={max(x[1] for x in frames)} B")


def module_gate(path: Path) -> None:
    raw = path.read_bytes()
    if len(raw) < 68:
        raise SystemExit("SMOD header is truncated")
    magic, version, flags, name, code_size, checksum, bss, on, off, hooks = \
        struct.unpack_from("<III32s6I", raw)
    code = raw[68:]
    h = 0x811C9DC5
    for b in code:
        h = ((h ^ b) * 0x01000193) & 0xFFFFFFFF
    if (magic, version, flags, name.split(b"\0", 1)[0]) != (
        0x444F4D53, 2, 0, b"Wall B1 RCV ISR Trace"
    ) or code_size != len(code) or h != checksum or bss or hooks or on != off or \
            not on & 1 or (on & ~1) >= code_size:
        raise SystemExit("SMOD identity/code/checksum/BSS/lifecycle/hooks gate failed")
    print(f"SMOD gate PASS: {len(raw)} B code={code_size} B BSS=0 hooks=0 FNV={checksum:#010x}")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--bionz", type=Path, default=DEFAULT_BIONZ)
    ap.add_argument("--zig", type=Path, default=DEFAULT_ZIG)
    ap.add_argument("--firmware", type=Path, default=DEFAULT_FW)
    ap.add_argument("--readelf", default="llvm-readelf")
    ap.add_argument("--objcopy", default="llvm-objcopy")
    ap.add_argument("--nm", default="llvm-nm")
    args = ap.parse_args()
    verify_firmware(args.firmware)
    source_contract()
    zig = args.zig.expanduser()
    linker = args.bionz / "tools/native_camera/mlv2/mod_v2.ld"
    if not zig.is_file() or not linker.is_file() or not (args.bionz / "tools/research/pack_mod_v2.py").is_file():
        raise SystemExit("Zig or SMOD linker/packer missing")
    readelf, objcopy, nm = tool(args.readelf), tool(args.objcopy), tool(args.nm)
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    env = os.environ.copy()
    env["ZIG_GLOBAL_CACHE_DIR"] = "/tmp/wall_b1_rcv_isr_trace_zig_global"
    env["ZIG_LOCAL_CACHE_DIR"] = str(OUT_DIR / ".zig-cache")
    cc = [str(zig), "cc", *CC_FLAGS]
    c_obj = OUT_DIR / "wall_b1_rcv_isr_trace.o"
    s_obj = OUT_DIR / "wall_b1_rcv_isr_trace_trampoline.o"
    elf = OUT_DIR / "wall_b1_rcv_isr_trace.elf"
    patched_elf = OUT_DIR / "wall_b1_rcv_isr_trace_patched.elf"
    patched_text = OUT_DIR / "wall_b1_rcv_isr_trace.text.bin"
    run(cc + ["-c", str(HERE / "wall_b1_rcv_isr_trace.c"), "-o", str(c_obj)], env=env)
    run(cc + ["-c", str(HERE / "wall_b1_rcv_isr_trace_trampoline.S"), "-o", str(s_obj)], env=env)
    reloc_gate(readelf, c_obj)
    reloc_gate(readelf, s_obj, no_relocs=True)
    run([str(zig), "ld.lld", "--build-id=none", "-T", str(linker), str(c_obj), str(s_obj), "-o", str(elf)], env=env)
    reloc_gate(readelf, elf)
    data_gate(readelf, elf)
    stack_gate()
    inspect_trampoline(objcopy, nm, elf)
    run([objcopy, "--update-section", f".text={patched_text}", str(elf), str(patched_elf)])
    reloc_gate(readelf, patched_elf)
    run([
        sys.executable, "-B", "-m", "tools.research.pack_mod_v2",
        "--elf", str(patched_elf), "--name", "Wall B1 RCV ISR Trace",
        "--on", "wall_b1_rcv_isr_trace_life", "--off", "wall_b1_rcv_isr_trace_life",
        "--bss", "0", "--out", str(OUT_MOD),
    ], cwd=args.bionz)
    module_gate(OUT_MOD)
    shutil.copy2(OUT_MOD, WORKSPACE_MOD)
    digest = hashlib.sha256(OUT_MOD.read_bytes()).hexdigest()
    print(f"Built {OUT_MOD}: {OUT_MOD.stat().st_size} B sha256={digest}")
    print(f"Copied to {WORKSPACE_MOD}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
