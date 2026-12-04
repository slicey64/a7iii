#!/bin/bash
# Build K3_slog3_ext helper libraries (check, apply, putback), verify no FP/SIMD/imports, and print SHA-256.
set -euo pipefail
H="$(cd "$(dirname "$0")" && pwd)"
PY="${ZIG_PYTHON:-/home/brennan/.venv-a7iii/bin/python3}"
cd "$H"

for pair in 0:check 1:apply 2:putback; do
  M="${pair%%:*}"
  N="${pair##*:}"
  "$PY" -I -m ziglang cc -target arm-linux-gnueabi -mcpu=cortex_a5-neon-vfp2-vfp4 -marm -mno-unaligned-access \
    -std=gnu11 -O1 -Wall -Wextra -Werror -fPIC -shared -nostdlib -ffreestanding -fno-builtin -fno-stack-protector \
    -fno-asynchronous-unwind-tables -fno-unwind-tables -fvisibility=hidden -fomit-frame-pointer -fno-ident \
    -Wl,-soname,libJit.so -Wl,--no-undefined -Wl,-z,now -Wl,--build-id=none -Wl,-z,max-page-size=4096 -g0 -s \
    -DMODE="$M" slog3_ext.c -o "libJit_slog3_${N}.so"
done

"$PY" -I - <<'PY'
import hashlib, pathlib
from elftools.elf.elffile import ELFFile
from capstone import Cs, CS_ARCH_ARM, CS_MODE_ARM
import capstone.arm as ca

BAD_GROUPS = {getattr(ca, n) for n in ("ARM_GRP_VFP2", "ARM_GRP_VFP3", "ARM_GRP_VFP4", "ARM_GRP_NEON") if hasattr(ca, n)}

H = pathlib.Path(".")
md = Cs(CS_ARCH_ARM, CS_MODE_ARM)
md.detail = True

for name in ("check", "apply", "putback"):
    p = H / f"libJit_slog3_{name}.so"
    data = p.read_bytes()
    assert 0 < len(data) <= 65520, f"{p.name} too large: {len(data)}"
    with p.open("rb") as f:
        ef = ELFFile(f)
        dynsym = ef.get_section_by_name(".dynsym")
        if dynsym:
            undef = [sym.name for sym in dynsym.iter_symbols() if sym["st_shndx"] == "SHN_UNDEF" and sym.name]
            assert not undef, f"{p.name} has undefined imports: {undef}"
        assert ef.get_section_by_name(".init_array") is not None, f"{p.name} missing .init_array"
        text = ef.get_section_by_name(".text")
        code = text.data()
        base = text["sh_addr"]
        for ins in md.disasm(code, base):
            if any(g in BAD_GROUPS for g in ins.groups):
                raise AssertionError(f"{p.name} uses VFP/NEON at 0x{ins.address:x}: {ins.mnemonic} {ins.op_str}")
    sha = hashlib.sha256(data).hexdigest()
    print(f"{sha} {len(data):6d} {p.name}")
PY
