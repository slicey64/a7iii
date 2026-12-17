PY="/home/brennan/a7iii-deep-analysis/research/deep_analysis/open_gate_mod/.venv/bin/python"
FW="/home/brennan/a7iii/fw_unpacked/firmware.tar_unpacked/0700_part_image/dev/nflasha3_unpacked/av-cam.bin"
MOD=$(find /home/brennan -name "*yuv_probe*.mod" -o -name "*YuvProbe*.mod" 2>/dev/null | head -n 1)

"$PY" -I - "$FW" "${MOD:-}" <<'PYEOF'
import struct, sys
from pathlib import Path
from capstone import Cs, CS_ARCH_ARM, CS_MODE_THUMB

BASE = 0x635c6000
fw = Path(sys.argv[1]).read_bytes()
md = Cs(CS_ARCH_ARM, CS_MODE_THUMB)

print("=== av-cam.bin around 0x63d5f030 (stock hook 0x63d5f031) ===")
for ins in md.disasm(fw[0x63d5f000 - BASE : 0x63d5f080 - BASE], 0x63d5f000):
    print(f"  0x{ins.address:08x}: {ins.mnemonic:<10s} {ins.op_str}")

mod_path = Path(sys.argv[2]) if len(sys.argv) > 2 and sys.argv[2] else None
if mod_path and mod_path.exists():
    blob = mod_path.read_bytes()
    print(f"\n=== {mod_path} ({len(blob)} bytes) ===")
    # Search for trampoline magic 0x59555650 ("PUVY") or done magic 0x1337a002
    for magic_name, pat in [("PUVY", struct.pack("<I", 0x59555650)), ("DONE", struct.pack("<I", 0x1337a002))]:
        idx = blob.find(pat)
        print(f"  {magic_name} offset: {hex(idx) if idx != -1 else 'not found'}")
    # Disassemble code-like sections/regions in .mod starting near offset 0x40..end
    for off in range(0x20, min(len(blob), 0x800), 0x40):
        chunk = blob[off : off + 0x40]
        insns = list(md.disasm(chunk, 0x64696380 + off))
        if any(i.mnemonic in ("push", "pop", "bl", "blx", "bx", "str", "ldr") for i in insns):
            print(f"  -- mod+0x{off:03x} (as VA 0x{0x64696380+off:08x}) --")
            for i in insns[:16]:
                print(f"    0x{i.address:08x}: {i.mnemonic:<10s} {i.op_str}")
else:
    print("\nNo *yuv_probe*.mod path found automatically.")
PYEOF
