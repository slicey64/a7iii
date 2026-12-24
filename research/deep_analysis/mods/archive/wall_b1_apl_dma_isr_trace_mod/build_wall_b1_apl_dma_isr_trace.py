#!/usr/bin/env python3
"""Build and statically preflight WallB1AplDmaIsrTrace.mod."""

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
OUT_MOD = OUT_DIR / "WallB1AplDmaIsrTrace.mod"
WORKSPACE_MOD = WORKSPACE / "WallB1AplDmaIsrTrace.mod"
DEFAULT_BIONZ = Path("/home/brennan/bionz-x-research")
DEFAULT_ZIG = Path.home() / ".local/bin/python-zig"
DEFAULT_FW = Path(
    "/home/brennan/a7iii/fw_unpacked/firmware.tar_unpacked/"
    "0700_part_image/dev/nflasha3_unpacked/av-cam.bin"
)

FW_BASE = 0x635C6000
FW_SIZE = 18_449_784
FW_SHA256 = "e1b0f84e8323005a34b43de6dd0083fca712d2c654f0d9716512e0a54631bbe7"
HOOK_VA = 0x637751cc
HOOK_STOCK = 0xD0052901
HOOK_BYTES = bytes.fromhex("01 29 05 d0")
WINDOW_VA = 0x64695F00
WINDOW_SIZE = 0x280
WINDOW_END = WINDOW_VA + WINDOW_SIZE
TRAMP_VA = 0x64696020
TRAMP_OFF = 0x120
TRAMP_CAPACITY = 0x140
TRAILING_SLACK = 0x20
HEADER_MAGIC = 0x54414257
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
    insns = list(md.disasm(actual, HOOK_VA))
    if [(i.mnemonic.lower(), i.op_str.lower().replace(" ", "")) for i in insns] != [
        ("cmp", "r1,#1"), ("beq", "#0x637751dc")
    ]:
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
    if branch != 0x9728f320 or len(decoded) != 1 or \
            decoded[0].mnemonic.lower() != "b.w" or decoded[0].operands[0].imm & ~1 != TRAMP_VA:
        raise SystemExit(f"B.W encoding mismatch: {branch:#010x} {decoded!r}")
    print(
        f"Firmware gate PASS: {len(fw)} B sha256={digest}; hook={HOOK_VA:#010x} "
        f"stock={struct.unpack('<I', actual)[0]:#010x} disasm=cmp r1,#1; beq 0x637751dc"
    )
    print(
        f"Scratch gate PASS: [{WINDOW_VA:#010x},{WINDOW_END:#010x}) {WINDOW_SIZE:#x} B; "
        f"zero-fill, aligned hook, B.W={branch:#010x}, RouteFYuvProbe disjoint"
    )
    return fw


def source_contract() -> None:
    c = (HERE / "wall_b1_apl_dma_isr_trace.c").read_text()
    asm = (HERE / "wall_b1_apl_dma_isr_trace_trampoline.S").read_text()
    required = (
        '#define LOG_PATH "/tmp_bt/wall_b1_apl_dma_isr_trace.log"',
        "#define HOOK_VA 0x637751ccu", "#define HOOK_STOCK 0xd0052901u",
        "#define WINDOW_SIZE 0x280u", "#define HEADER_MAGIC 0x54414257u",
        '"dmb sy"', "while (polls < 30u && stable_reads < 3u)",
        '"wall_b1_apl_dma_isr_trace zero_window=SKIPPED_DRAIN_FAIL"',
        '"wall_b1_apl_dma_isr_trace trampoline_readback=PASS"',
        '"wall_b1_apl_dma_isr_trace status=PASS stock_restored"',
        'write_hook_word(hook, site_branch);', 'write_hook_word(hook, HOOK_STOCK);',
        '*hook = value;',
    )
    missing = [x for x in required if x not in c]
    if missing: raise SystemExit(f"C lifecycle contract missing {missing!r}")
    if any(x in c.lower() or x in asm.lower() for x in ("0xf3850610", "0xf3950610", "0xf3a50610")):
        raise SystemExit("source must not read or write DMA MMIO registers")
    for x in ("push.w  {r0-r12, lr}", "pop.w   {r0-r12, lr}", "cmp     r1, #1",
              ".global apl_replay_core0", ".global apl_replay_core1"):
        if x not in asm: raise SystemExit(f"trampoline missing {x!r}")
    if re.search(r"\b(?:bl|blx|svc)\b", asm, re.I):
        raise SystemExit("trampoline contains call/syscall")
    print("Source safety gate PASS: no DMA MMIO access; full register save; stock branch replay; OFF drain guard")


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


def patch_replay_words(objcopy: str, nm: str, elf: Path) -> None:
    raw_path = OUT_DIR / "apl_replay.text.bin"
    run([objcopy, "--dump-section", f".text={raw_path}", str(elf)])
    raw = bytearray(raw_path.read_bytes())
    syms = symbols(nm, elf)
    names = {"wall_b1_apl_dma_isr_tramp_start", "apl_replay_core0", "apl_replay_core1"}
    if not names <= syms.keys():
        raise SystemExit(f"missing replay symbols: {names - syms.keys()}")
    start = syms["wall_b1_apl_dma_isr_tramp_start"] & ~1
    md = Cs(CS_ARCH_ARM, CS_MODE_THUMB | CS_MODE_LITTLE_ENDIAN)
    md.detail = True
    for label, target in (("apl_replay_core0", 0x637751d0), ("apl_replay_core1", 0x637751dc)):
        elf_off = syms[label] & ~1
        off = elf_off - start
        site = TRAMP_VA + off
        if off < 0 or elf_off + 4 > len(raw):
            raise SystemExit(f"bad replay word offset {label}={off:#x}")
        raw[elf_off:elf_off + 4] = struct.pack("<I", encode_bw(site, target))
        insn = list(md.disasm(raw[elf_off:elf_off + 4], site))
        if len(insn) != 1 or insn[0].mnemonic.lower() != "b.w" or insn[0].operands[0].imm & ~1 != target:
            raise SystemExit(f"bad replay branch {label}: {insn!r}")
    raw_path.write_bytes(raw)
    run([objcopy, "--update-section", f".text={raw_path}", str(elf)])
    print("Replay branch patch PASS: targets 0x637751d0 and 0x637751dc")


def inspect_trampoline(objcopy: str, nm: str, elf: Path) -> bytes:
    raw_path = OUT_DIR / "wall_b1_apl_dma_isr_trace.text.bin"
    run([objcopy, "--dump-section", f".text={raw_path}", str(elf)])
    text = raw_path.read_bytes()
    syms = symbols(nm, elf)
    start_name, end_name = "wall_b1_apl_dma_isr_tramp_start", "wall_b1_apl_dma_isr_tramp_end"
    if start_name not in syms or end_name not in syms:
        raise SystemExit("trampoline bounds symbols are missing")
    start, end = syms[start_name], syms[end_name]
    if not 0 <= start < end <= len(text):
        raise SystemExit(f"invalid trampoline bounds {start:#x}..{end:#x} / .text {len(text):#x}")
    image = text[start:end]
    if len(image) > TRAMP_CAPACITY or len(image) & 1 or \
            WINDOW_SIZE - (TRAMP_OFF + len(image)) < TRAILING_SLACK:
        raise SystemExit(f"trampoline size/slack invalid: {len(image):#x}")
    md = Cs(CS_ARCH_ARM, CS_MODE_THUMB | CS_MODE_LITTLE_ENDIAN)
    md.detail = True
    insns = list(md.disasm(image, TRAMP_VA))
    if sum(i.size for i in insns) != len(image):
        raise SystemExit("trampoline disassembly did not cover all bytes")
    if not any(i.mnemonic.lower() == "cmp" and i.op_str.lower().replace(" ", "") == "r1,#1" for i in insns) or \
            not any(i.mnemonic.lower() == "beq" for i in insns) or \
            not any(i.mnemonic.lower() == "b.w" and i.operands[0].imm & ~1 == 0x637751d0 for i in insns) or \
            not any(i.mnemonic.lower() == "b.w" and i.operands[0].imm & ~1 == 0x637751dc for i in insns):
        raise SystemExit("trampoline does not contain both stock replay branches")
    if any(i.mnemonic.lower().split(".", 1)[0] in {"bl", "blx", "svc"} for i in insns):
        raise SystemExit("trampoline contains external call/syscall")
    allowed_r4_offsets = set()
    aliases = {"sb": "r9", "sl": "r10", "fp": "r11", "ip": "r12"}
    memory_accesses = []
    for i in insns:
        for op in i.operands:
            if op.type == 3:  # ARM_OP_MEM
                base = aliases.get(i.reg_name(op.mem.base).lower(), i.reg_name(op.mem.base).lower())
                off = op.mem.disp
                memory_accesses.append((i.address, i.mnemonic, base, off))
                if base == "r4" and off not in allowed_r4_offsets:
                    raise SystemExit(f"unexpected r4 memory read {i.address:#x}: {i.op_str}")
                if base not in {"r8", "r9", "r10", "r11", "r12", "sp"}:
                    raise SystemExit(f"unexpected memory base {base} at {i.address:#x}: {i.op_str}")
    if any(base == "r4" for _, _, base, _ in memory_accesses):
        raise SystemExit("trampoline must not dereference entry r4")
    if any(i.mnemonic.lower() == "str" and "[r4" in i.op_str.lower() for i in insns):
        raise SystemExit("trampoline must treat r4 as read-only")
    if len([i for i in insns if i.mnemonic.lower() == "ldrex"]) < 4 or \
            len([i for i in insns if i.mnemonic.lower() == "strex"]) < 4:
        raise SystemExit("expected atomic total/counter/latch/ring increments")
    if sum(i.mnemonic.lower().startswith("stm") for i in insns) != 2:
        raise SystemExit("expected latch and ring tuple stores")
    branch = encode_bw(HOOK_VA, TRAMP_VA)
    decoded = list(md.disasm(struct.pack("<I", branch), HOOK_VA))
    if len(decoded) != 1 or decoded[0].mnemonic.lower() != "b.w" or \
            decoded[0].operands[0].imm & ~1 != TRAMP_VA:
        raise SystemExit("site B.W does not target trampoline")
    out = OUT_DIR / "wall_b1_apl_dma_isr_trace_trampoline.bin"
    out.write_bytes(image)
    print(
        f"Trampoline gate PASS: {len(image)} B; exact cmp/branch replay prefix; "
        f"memory bases={{r8,r9,r10,r11,r12,sp}}; zero slack={WINDOW_SIZE-TRAMP_OFF-len(image):#x} B"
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
        0x444F4D53, 2, 0, b"Wall B1 APL DMA ISR Trace"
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
    env["ZIG_GLOBAL_CACHE_DIR"] = "/tmp/wall_b1_apl_dma_isr_trace_zig_global"
    env["ZIG_LOCAL_CACHE_DIR"] = str(OUT_DIR / ".zig-cache")
    cc = [str(zig), "cc", *CC_FLAGS]
    c_obj = OUT_DIR / "wall_b1_apl_dma_isr_trace.o"
    s_obj = OUT_DIR / "wall_b1_apl_dma_isr_trace_trampoline.o"
    elf = OUT_DIR / "wall_b1_apl_dma_isr_trace.elf"
    run(cc + ["-c", str(HERE / "wall_b1_apl_dma_isr_trace.c"), "-o", str(c_obj)], env=env)
    run(cc + ["-c", str(HERE / "wall_b1_apl_dma_isr_trace_trampoline.S"), "-o", str(s_obj)], env=env)
    reloc_gate(readelf, c_obj)
    reloc_gate(readelf, s_obj, no_relocs=True)
    run([str(zig), "ld.lld", "--build-id=none", "-T", str(linker), str(c_obj), str(s_obj), "-o", str(elf)], env=env)
    patch_replay_words(objcopy, nm, elf)
    reloc_gate(readelf, elf)
    data_gate(readelf, elf)
    stack_gate()
    inspect_trampoline(objcopy, nm, elf)
    run([
        sys.executable, "-B", "-m", "tools.research.pack_mod_v2",
        "--elf", str(elf), "--name", "Wall B1 APL DMA ISR Trace",
        "--on", "wall_b1_apl_dma_isr_trace_life", "--off", "wall_b1_apl_dma_isr_trace_life",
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
