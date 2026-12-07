#!/usr/bin/env python3
"""Read the Wave 39 stage-1 answer out of a kit session folder.

The kit extracts every DUMP range to its own .bin, so this reads those directly
instead of re-parsing the dump text. Usage: decode_vt_bias.py <session-dir>
"""
import struct
import sys
from pathlib import Path

OBJ = 0x643450F8
FIELDS = (0xB0, 0xB2, 0xB4, 0xB6)
STOCK_VTOTAL = 3734
T18_STOCK = "01f58051"          # add.w r1, r1, #0x1000


def main() -> int:
    d = Path(sys.argv[1] if len(sys.argv) > 1 else ".")
    bin_ = d / f"mem_vt_bias_obj_{OBJ:#010x}.bin"
    if not bin_.exists():
        print(f"{bin_.name} not found in {d}")
        print("That session used a dump library predating the Wave 39 change;")
        print("rebuild it with `bash linux/vtotal_bias_test.sh --build` and run the dump again.")
        return 2
    b = bin_.read_bytes()
    print(f"vt_bias_obj: {len(b)} bytes live from {OBJ:#010x}\n")
    vals = {o: struct.unpack_from("<H", b, o)[0] for o in FIELDS}
    for o, v in vals.items():
        print(f"  +0x{o:02x} = {v:5}  (0x{v:04x})")
    nz = sum(1 for x in b if x)
    print(f"\n  nonzero bytes in the object: {nz}/{len(b)}")
    live = [f"+0x{o:02x}" for o, v in vals.items() if v]
    if not live:
        print("\n  ALL FOUR BIAS FIELDS ARE ZERO, live as in ROM.")
        if nz:
            print(f"  The object itself is NOT empty ({nz} nonzero bytes), so the subsystem that")
            print("  owns it is active -- these particular fields are dormant, not dead memory.")
        print("  => 0x63b74e18 skips its store. Nothing maintains the pair, so a RAM write")
        print("     to +0xb0 should not be fought. Stage 2 is worth running.")
    else:
        print(f"\n  NON-ZERO: {', '.join(live)}")
        print("  => something fills these fields. Find the writer before stage 2, and stage 2")
        print("     must preserve the live value.")

    for nm in ("rt_t18", "rt_t40"):
        f = next(iter(d.glob(f"mem_{nm}_0x*.bin")), None)
        if not f:
            print(f"\n{nm}: not in this session folder")
            continue
        bb = f.read_bytes()
        hits = [o for o in range(0, len(bb) - 1, 2)
                if struct.unpack_from("<H", bb, o)[0] == STOCK_VTOTAL]
        print(f"\n{nm}: {len(bb)} bytes; halfwords == {STOCK_VTOTAL} (stock VTOTAL): "
              f"{len(hits)}" + (f" at {[hex(o) for o in hits[:10]]}" if hits else ""))

    code = next(iter(d.glob("mem_vtotal_bias_0x*.bin")), None)
    if code:
        head = code.read_bytes()[:4].hex()
        print(f"\nlive code at the test18 site: {head} -> "
              + ("STOCK, unpatched" if head == T18_STOCK else f"NOT stock (expected {T18_STOCK})"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
