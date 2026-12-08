#!/usr/bin/env python3
"""Turn an m3og result text -- including a salvaged partial -- into the kit's mem_*.bin files.

WHY. The kit extracts each DUMP range to its own .bin only on a completed run. A run that stalls
in the reader now keeps its bytes (partial_answer.txt, FINDINGS Wave 42), and on 2026-12-07 the
first such salvage turned out to be far better than "most of a file": session
M3K2_20261207T153655Z_dump stalled 1024 bytes short of 352474, and all 53 of its ranges were
byte-complete except `image_page`, which is one of the three ranges that vary on their own
anyway. The closing `== done` line had arrived too. A dump like that is a usable instrument and
should not be thrown away for want of a parser.

This reads the `== mem <name> va <va> phys <phys> len <len>` blocks, checks each one's hex against
its declared length, and writes only the ranges that are complete -- naming them exactly as the
kit does, so `diff_dump.py` and `rt_table.py` work on the result unchanged.

    extract_result.py <session-dir>              extract in place, from partial_answer.txt
                                                 (or m3og_result.txt) in that folder
    extract_result.py <text-file> <out-dir>      extract one file somewhere
    extract_result.py --selftest                 parse a COMPLETE result and require every
                                                 extracted range to equal the kit's own .bin
"""
import re
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
PRIVATE = REPO / "windows" / "camera_private"
COMPLETE = "M3K2_20261207T152137Z_dump"      # a completed dump, with the kit's own mem_*.bin
SALVAGED = "M3K2_20261207T153655Z_dump"      # the first partial, 1024 bytes short
BLOCK = re.compile(r"== mem (\S+) va (0x[0-9a-fA-F]+) phys \S+ len (0x[0-9a-fA-F]+)\n(.*?)"
                   r"(?:== end|\Z)", re.S)
HEXLINE = re.compile(r"^0x[0-9a-fA-F]+ ([0-9a-fA-F]+)$")


def ranges(text):
    """{name: (va, declared_len, bytes)} for every block, complete or not."""
    out = {}
    for name, va, ln, body in BLOCK.findall(text):
        buf = bytearray()
        for line in body.splitlines():
            m = HEXLINE.match(line.strip())
            # A hole can land mid-line, leaving an odd number of nibbles. Such a line is not
            # usable as bytes, so it is dropped; the length check below then reports the range
            # short and it is not written. (Found by this tool's own negative control.)
            if m and len(m.group(1)) % 2 == 0:
                buf += bytes.fromhex(m.group(1))
        # image_page appears once per live page; keep the first, as the kit's own naming does
        out.setdefault(name, (int(va, 16), int(ln, 16), bytes(buf)))
    return out


def extract(text, out_dir: Path, write=True):
    """Write the complete ranges. Returns (written, skipped) as name lists."""
    written, skipped = [], []
    for name, (va, want, buf) in sorted(ranges(text).items()):
        if len(buf) != want:
            skipped.append((name, want, len(buf)))
            continue
        p = out_dir / f"mem_{name}_0x{va:08x}.bin"
        if write:
            p.write_bytes(buf)
        written.append(p.name)
    return written, skipped


def source_text(d: Path):
    for n in ("partial_answer.txt", "m3og_result.txt"):
        if (d / n).exists():
            return d / n
    return None


def selftest():
    res = []

    def gate(ok, what, detail=""):
        res.append(bool(ok))
        print(f"  [{'PASS' if ok else 'FAIL'}] {what}  {detail}")

    comp = PRIVATE / COMPLETE
    if not (comp / "m3og_result.txt").exists():
        print(f"the reference completed dump {COMPLETE} is not present")
        return 2

    # the control that matters: parsing a COMPLETE result must reproduce the kit's own files
    text = (comp / "m3og_result.txt").read_text(errors="replace")
    got = ranges(text)
    gate(len(got) >= 50, "the parser finds the ranges of a completed dump", f"{len(got)} blocks")
    mismatch, checked = [], 0
    for name, (va, want, buf) in got.items():
        p = comp / f"mem_{name}_0x{va:08x}.bin"
        if not p.exists():
            continue
        checked += 1
        if p.read_bytes() != buf:
            mismatch.append(name)
    gate(checked >= 50 and not mismatch,
         "every range it extracts equals the kit's own .bin, byte for byte",
         f"{checked} compared, {len(mismatch)} differ"
         + (f": {mismatch}" if mismatch else ""))
    gate(all(len(b) == w for _va, w, b in got.values()),
         "and every block's hex matches its declared length")

    # negative control: a truncated text must be reported short, not written out
    cut = text[:len(text) // 2]
    _w, skipped = extract(cut, comp, write=False)
    gate(bool(skipped), "negative control: a cut-off block is reported short, not extracted",
         f"{len(skipped)} short: {[s[0] for s in skipped][:3]}")

    # the real salvage, if it is here
    salv = PRIVATE / SALVAGED
    src = source_text(salv) if salv.exists() else None
    if src:
        sgot = ranges(src.read_text(errors="replace"))
        short = [n for n, (_va, w, b) in sgot.items() if len(b) != w]
        gate(len(sgot) >= 50, f"{SALVAGED} parses", f"{len(sgot)} blocks")
        gate(short == ["image_page"],
             "the 2026-12-07 salvage is complete in every range but image_page", str(short))
    print(f"\n{sum(res)} of {len(res)} gates passed")
    print("SELFTEST PASS" if all(res) else "SELFTEST FAIL")
    return 0 if all(res) else 1


def main(argv):
    if not argv or argv[0] in ("-h", "--help"):
        print(__doc__)
        return 0
    if argv[0] == "--selftest":
        return selftest()
    p = Path(argv[0])
    if not p.exists():
        print(f"not found: {p}")
        return 2
    if p.is_dir():
        src, out = source_text(p), p
        if not src:
            print(f"{p.name} holds neither partial_answer.txt nor m3og_result.txt")
            return 2
    else:
        src = p
        out = Path(argv[1]) if len(argv) > 1 else p.parent
    out.mkdir(parents=True, exist_ok=True)
    written, skipped = extract(src.read_text(errors="replace"), out)
    print(f"from {src.name} -> {out}")
    print(f"  wrote {len(written)} range(s)")
    for name, want, have in skipped:
        print(f"  SKIPPED {name}: {have} of {want} bytes arrived, so it is not written")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
