#!/usr/bin/env python3
"""Decode rt_t18 / rt_t40 as the 47 x 52-byte mode table they actually are.

WHY THIS EXISTS. Wave 39 pinned ten byte offsets in `rt_t18` as "the VTOTAL slots", because ten
offsets held 3734 and nothing else did. Wave 40 run 3 then noticed that the live drive at dump
time was V3300, not 3734, and that 3300 sat at `+0x52c`/`+0x52e` -- so the ten offsets were some
other mode's entry and the measurement could not answer the question. This tool replaces the ten
offsets with the structure.

THE STRUCTURE. `rt_t18` (0x641fece8) and `rt_t40` (0x641ff674) are each exactly 2444 bytes, and
2444 = 47 x 52, with no remainder. Read as 47 rows of 26 little-endian halfwords from byte 0,
every repeating value lines up in a column:

    c1 c3 c5 c17 c20 c23   zero in all 47 rows
    c15 == c16 == 4096     in all 47 rows      (the generator's 0x1000 baseline)
    c22 == 513             in all 47 rows
    c12 == c13             in all 47 rows      <-- the drive V, duplicated
    c2                     the per-mode-group V: 2987, 3734, 3236, 3129, 9245, 7965, ...

The ten Wave-39 offsets are column **c2** of rows 8,9,10,11,12,13,14,15,17,28 -- one column of
ten rows, not ten independent slots. And the live frame the dump reports in its own transcript
("Last frame before USB: frame 41.708 ms (cycle 455 x 3300)") is **row 25, c12/c13 = 3300**,
whose c2 is 3236. So c2 and the drive V are different quantities, and the Wave 39 instrument was
reading the wrong one.

The two tables are the same shape and differ only in columns 6, 7, 21 and 25 (c6:c7 is a 32-bit
field), which is why both held 3734 at the same ten offsets.

WHAT THIS DOES NOT SETTLE. The generator `0x63b652d0` stores its computed VTOTAL into a
*caller-supplied* struct at `+0x72`/`+0x74` (and `+0x76`/`+0x78` in the common tail), not into
`rt_t18`: four halfwords in a struct whose fields run past `+0xe0`, so it is not a 52-byte row.
`rt_t18` is therefore downstream of the generator by at least one copy, and that copy is unproven.
A VTOTAL change showing up here is sufficient evidence the lever works; its absence is not
evidence the lever failed.

Usage:
    rt_table.py --selftest                     gate the structure against the stock dumps
    rt_table.py <session> [rt_t18|rt_t40]      print the table, rows and columns
    rt_table.py <before> <after>               only the (row, column) cells that changed
"""
import json
import re
import struct
import sys
from pathlib import Path

ROW = 52                    # bytes per row
NCOL = ROW // 2             # 26 halfword columns
NROW = 47                   # 2444 / 52, exactly
TBL_LEN = NROW * ROW        # 2444

# the ten offsets Wave 39 pinned, and what they really are
WAVE39_SLOTS = (0x1A4, 0x1D8, 0x20C, 0x240, 0x274, 0x2A8, 0x2DC, 0x310, 0x378, 0x5B4)
WAVE39_ROWS = (8, 9, 10, 11, 12, 13, 14, 15, 17, 28)
WAVE39_COL = 2

COL_BASE = 0                # the mode base constant (4758 for 24p/NTSC, per docs/01)
COL_V_MODE = 2              # per-mode-group V (3734 stock, the Wave 39 number) = c0 - 0x400
COL_SIBLING = 21            # the 3478 sibling = c0 - 0x500
COL_V_DRIVE = 12            # the drive V, duplicated in c13 -- 3300 on the live frame
ZERO_COLS = (1, 3, 5, 17, 20, 23)
CONST_COLS = {15: 4096, 16: 4096, 22: 513}
TABLE_DIFF_COLS = (6, 7, 21, 25)   # the only columns where rt_t18 and rt_t40 disagree

NOTES = {
    0: "mode base constant (4758 = 0x1296 for 24p/NTSC)",
    2: "V(mode group) = c0 - 0x400",
    6: "lo of a 32-bit field (differs t18/t40)",
    7: "hi of that field",
    8: "V(drive) - 1 or - 3",
    12: "V(drive)",
    13: "V(drive), copy",
    15: "4096",
    16: "4096",
    21: "c0 - 0x500 sibling (differs t18/t40)",
    22: "513",
}

REPO = Path(__file__).resolve().parents[1]
PRIVATE = REPO / "windows" / "camera_private"
STOCK_A, STOCK_B = "M3K2_20261207T041816Z_dump", "M3K2_20261207T043521Z_dump"


def find(session: Path, name="rt_t18"):
    return next(iter(session.glob(f"mem_{name}_0x*.bin")), None)


def decode(raw: bytes, base=0, row=ROW):
    """[row][col] halfwords. base/row are arguments so the selftest can disprove them."""
    n = (len(raw) - base) // row
    return [[struct.unpack_from("<H", raw, base + r * row + 2 * c)[0]
             for c in range(row // 2)] for r in range(n)]


def live_frame(session: Path):
    """The H x V the dump's own transcript reports for the last frame before USB."""
    t = session / "transcript.jsonl"
    if not t.exists():
        return None
    for line in t.read_text(errors="replace").splitlines():
        if "cycle " not in line:
            continue
        try:
            text = str(json.loads(line).get("text", ""))
        except ValueError:
            continue
        m = re.search(r"cycle (\d+) x (\d+)", text)
        if m:
            return int(m.group(1)), int(m.group(2))
    return None


def locate(rows, value, col=None):
    return [(r, c) for r, line in enumerate(rows) for c, v in enumerate(line)
            if v == value and (col is None or c == col)]


def show(session: Path, name):
    p = find(session, name)
    if not p:
        print(f"{name} is not in {session.name}")
        return 2
    raw = p.read_bytes()
    if len(raw) != TBL_LEN:
        print(f"{name} is {len(raw)} bytes, not {TBL_LEN}: not this shape, refusing to decode")
        return 2
    rows = decode(raw)
    hv = live_frame(session)
    print(f"{session.name}  {name}  {len(raw)} bytes = {NROW} rows x {ROW}")
    if hv:
        print(f"the dump's own last frame: H{hv[0]} x V{hv[1]}", end="")
        at = locate(rows, hv[1])
        print(f"   -> V{hv[1]} is at {', '.join(f'r{r} c{c}' for r, c in at)}" if at
              else f"   -> V{hv[1]} appears nowhere in {name}")
    print()
    print("     " + " ".join(f"c{c:<4}" for c in range(NCOL)))
    for r, line in enumerate(rows):
        mark = " *" if hv and hv[1] in line else "  "
        print(f"r{r:<2}{mark}" + " ".join(f"{v:5}" for v in line))
    print("\ncolumns: " + ", ".join(f"c{c}={n}" for c, n in sorted(NOTES.items())))
    print(f"the Wave 39 'ten VTOTAL slots' are c{WAVE39_COL} of rows "
          f"{', '.join(str(r) for r in WAVE39_ROWS)}")
    return 0


def diff(a: Path, b: Path):
    rc = 0
    for name in ("rt_t18", "rt_t40"):
        pa, pb = find(a, name), find(b, name)
        if not (pa and pb):
            print(f"{name}: missing from one session")
            rc = 2
            continue
        x, y = pa.read_bytes(), pb.read_bytes()
        if len(x) != len(y) or len(x) != TBL_LEN:
            print(f"{name}: lengths {len(x)} and {len(y)}; expected {TBL_LEN} -- not decoding")
            rc = 2
            continue
        ra, rb = decode(x), decode(y)
        cells = [(r, c, ra[r][c], rb[r][c]) for r in range(NROW) for c in range(NCOL)
                 if ra[r][c] != rb[r][c]]
        if not cells:
            print(f"{name}: no cell changed, in any of the {NROW} rows.")
            continue
        print(f"{name}: {len(cells)} cell(s) changed")
        for r, c, u, v in cells:
            note = f"   [{NOTES[c]}]" if c in NOTES else ""
            print(f"  r{r:<3} c{c:<3} (+0x{r * ROW + 2 * c:04x})  {u:6} -> {v:6}"
                  f"  delta {v - u:+d}{note}")
    return rc


def selftest(quiet=False):
    """quiet=True reports only the one-line verdict, for callers with their own gate list."""
    a, b = PRIVATE / STOCK_A, PRIVATE / STOCK_B
    res = []

    def gate(ok, what, detail=""):
        res.append(bool(ok))
        if not quiet:
            print(f"  [{'PASS' if ok else 'FAIL'}] {what}  {detail}")

    if not (a.exists() and b.exists()):
        print("the two reference stock dumps are not both present")
        return 2

    tables = {}
    for s in (a, b):
        for nm in ("rt_t18", "rt_t40"):
            p = find(s, nm)
            gate(p is not None and p.stat().st_size == TBL_LEN,
                 f"{s.name[5:18]} {nm} is {TBL_LEN} bytes = {NROW} x {ROW}",
                 f"{p.stat().st_size if p else 'missing'}")
            if p:
                tables[(s.name, nm)] = decode(p.read_bytes())

    rows = tables[(b.name, "rt_t18")]

    # the Wave 39 offsets are one column of ten rows
    mapped = [(o // ROW, (o % ROW) // 2) for o in WAVE39_SLOTS]
    gate(mapped == [(r, WAVE39_COL) for r in WAVE39_ROWS],
         f"the ten Wave 39 offsets are c{WAVE39_COL} of rows {WAVE39_ROWS}", str(mapped))
    gate(all(rows[r][WAVE39_COL] == 3734 for r in WAVE39_ROWS),
         "and all ten read 3734 in the stock table")

    # the structural invariants, in every row of every table of both sessions
    for key, t in sorted(tables.items()):
        tag = f"{key[0][5:18]} {key[1]}"
        gate(len(t) == NROW, f"{tag} decodes to {NROW} rows", str(len(t)))
        gate(all(r[COL_V_DRIVE] == r[COL_V_DRIVE + 1] for r in t),
             f"{tag} c{COL_V_DRIVE} == c{COL_V_DRIVE + 1} in all rows")
        gate(all(r[c] == 0 for r in t for c in ZERO_COLS),
             f"{tag} c{','.join(map(str, ZERO_COLS))} are zero in all rows")
        gate(all(r[c] == v for r in t for c, v in CONST_COLS.items()),
             f"{tag} " + ", ".join(f"c{c}=={v}" for c, v in CONST_COLS.items())
             + " in all rows")

    # the two tables differ in four columns and no others
    t18, t40 = tables[(b.name, "rt_t18")], tables[(b.name, "rt_t40")]
    cols = sorted({c for r in range(NROW) for c in range(NCOL) if t18[r][c] != t40[r][c]})
    gate(tuple(cols) == TABLE_DIFF_COLS,
         f"rt_t18 and rt_t40 differ only in c{TABLE_DIFF_COLS}", str(cols))

    # the control that matters: the live frame's V is in c12/c13, NOT in c2
    for s in (a, b):
        hv = live_frame(s)
        gate(hv == (455, 3300), f"{s.name[5:18]} transcript reports the last frame", str(hv))
        if not hv:
            continue
        t = tables[(s.name, "rt_t18")]
        gate(locate(t, hv[1]) == [(25, COL_V_DRIVE), (25, COL_V_DRIVE + 1)],
             f"V{hv[1]} is at r25 c{COL_V_DRIVE}/c{COL_V_DRIVE + 1} and nowhere else",
             str(locate(t, hv[1])))
        gate(not locate(t, hv[1], col=WAVE39_COL),
             f"V{hv[1]} is NOT in c{WAVE39_COL} in any row -- so the Wave 39 column is a "
             f"different quantity")
        gate(t[25][WAVE39_COL] == 3236,
             f"the recorded mode's row 25 has c{WAVE39_COL} = 3236, not {hv[1]}",
             str(t[25][WAVE39_COL]))

    # the columns reproduce docs/01's code-derived arithmetic: base 4758, -0x400, -0x500
    base_rows = [r for r in range(NROW) if rows[r][COL_BASE] == 4758]
    gate(len(base_rows) == 8, "eight rows carry the 24p/NTSC base constant 4758 in c0",
         str(base_rows))
    gate(base_rows and all(rows[r][COL_V_MODE] == 4758 - 0x400 for r in base_rows),
         "in every one of them c2 == 4758 - 0x400 == 3734  (docs/01's derivation)")
    gate(base_rows and all(rows[r][COL_SIBLING] == 4758 - 0x500 for r in base_rows),
         "and c21 == 4758 - 0x500 == 3478  (docs/01's sibling)")

    # negative controls: the alignment and the stride are not arbitrary
    raw = find(b, "rt_t18").read_bytes()
    shifted = decode(raw, base=2)
    gate(not all(r[COL_V_DRIVE] == r[COL_V_DRIVE + 1] for r in shifted[:46]),
         "negative control: shifting the row base by 2 bytes breaks c12 == c13")
    for bad in (50, 54):
        t = decode(raw, row=bad)
        ok = len(raw) % bad != 0 or not all(
            r[COL_V_DRIVE] == r[COL_V_DRIVE + 1] for r in t)
        gate(ok, f"negative control: a {bad}-byte row does not hold the invariants")

    if quiet:
        print(f"  [{'PASS' if all(res) else 'FAIL'}] rt_table.py structure gates: "
              f"{sum(res)} of {len(res)} passed")
    else:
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
    if len(argv) >= 2 and Path(argv[1]).exists() and Path(argv[1]).is_dir():
        q = Path(argv[1])
        if p.resolve() == q.resolve():
            print("both arguments are the same session; nothing to compare.")
            return 2
        print(f"before : {p.name}\nafter  : {q.name}\n")
        return diff(p, q)
    return show(p, argv[1] if len(argv) >= 2 else "rt_t18")


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
