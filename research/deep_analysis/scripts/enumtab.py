#!/usr/bin/env python3
"""Decode Thumb-2 TBB/TBH jump tables and name their arms from PIC string stubs.

Added by the wave 25 audit so that the `stream_type` enum (A4) and the app
movie-file-format table (A7) are reproducible instead of hand-decoded.

A `tbb [pc,rN]` / `tbh [pc,rN,lsl #1]` table starts at the instruction address + 4.
Entry i is a byte (TBB) or halfword (TBH) and the arm is `table + 2*entry`. Many arms
in this image are three-instruction string stubs:

    ldr r0,[pc,#disp]   ; literal at ((A+4) & ~3) + disp
    add r0,pc           ; resolved = literal_value + (A+2) + 4
    bx  lr

which is how the enum printers return a name. Arms that are not that shape report no
name, so "this arm has no string" is distinguishable from "this arm names X".

Usage ($FW = verified av-cam.bin):
    python enumtab.py selftest
    python enumtab.py decode 0x639fd39c --kind tbb --count 0x16
    python enumtab.py decode 0x638db9cc --kind tbh --count 0xc --bias 2
"""
from __future__ import annotations

import argparse
import os
import struct
import sys

R = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(R, "scripts"))
sys.path.insert(0, R)

from picxref import BASE, load  # noqa: E402

CODE_LO, CODE_HI = 0x635C6000, 0x64000000


def _word(img: bytes, va: int) -> int | None:
    off = va - BASE
    if off < 0 or off + 4 > len(img):
        return None
    return struct.unpack_from("<I", img, off)[0]


def _cstr(img: bytes, va: int, cap: int = 96) -> str | None:
    off = va - BASE
    if off < 0 or off >= len(img):
        return None
    end = img.find(b"\x00", off, off + cap)
    if end < 0:
        return None
    raw = img[off:end]
    if not raw or not all(32 <= c < 127 for c in raw):
        return None
    return raw.decode("ascii")


def pic_string(img: bytes, arm: int) -> tuple[int, str] | None:
    """If `arm` is an `ldr r0,[pc,#d]; add r0,pc; bx lr` stub, resolve its string."""
    first, second, third = (_word(img, arm) or 0) & 0xFFFF, None, None
    second = (_word(img, arm + 2) or 0) & 0xFFFF
    third = (_word(img, arm + 4) or 0) & 0xFFFF
    # T1 LDR literal: 0100 1ttt dddddddd, Rt must be r0 -> 0x4800..0x48ff
    if not (0x4800 <= first <= 0x48FF):
        return None
    # ADD r0,pc is 0x4478; BX lr is 0x4770
    if second != 0x4478 or third != 0x4770:
        return None
    disp = (first & 0xFF) * 4
    lit_va = ((arm + 4) & ~3) + disp
    value = _word(img, lit_va)
    if value is None:
        return None
    resolved = (value + arm + 6) & 0xFFFFFFFF
    text = _cstr(img, resolved)
    if text is None:
        return None
    return resolved, text


def decode(img: bytes, tb_va: int, kind: str, count: int, bias: int = 0) -> list[dict]:
    """Decode `count`+1 arms. `bias` is added to the index to get the enum value."""
    table = tb_va + 4
    out = []
    for i in range(count + 1):
        off = table - BASE + (i * (1 if kind == "tbb" else 2))
        if kind == "tbb":
            entry = img[off]
        else:
            entry = struct.unpack_from("<H", img, off)[0]
        arm = table + 2 * entry
        hit = pic_string(img, arm)
        out.append({
            "value": i + bias,
            "entry": entry,
            "arm": arm,
            "string_va": hit[0] if hit else None,
            "name": hit[1] if hit else None,
        })
    return out


def cmd_decode(args) -> int:
    img = load()
    rows = decode(img, int(args.va, 0), args.kind, int(args.count, 0), int(args.bias, 0))
    print(f"{args.kind} @ {int(args.va, 0):#010x} table @ {int(args.va, 0) + 4:#010x} "
          f"arms={len(rows)} bias={int(args.bias, 0)}")
    for r in rows:
        name = r["name"] or "(no PIC string stub at this arm)"
        sva = f"{r['string_va']:#010x} " if r["string_va"] else ""
        print(f"  value {r['value']:#04x} ({r['value']:3d}) -> arm {r['arm']:#010x}  {sva}{name}")
    return 0


# The three tables the wave 25 audit relied on.
STREAM_TYPE_A = (0x639FD39C, "tbb", 0x16, 0)   # printer A, cmp r0,#0x16
STREAM_TYPE_B = (0x639FDA50, "tbb", 0x10, 0)   # printer B, cmp r0,#0x10
APP_MOVIE_FMT = (0x638DB9CC, "tbh", 0x0C, 2)   # init_cam_SetCamParam_Common.cpp, index = input-2


def cmd_selftest(_args) -> int:
    img = load()
    a = {r["value"]: r["name"] for r in decode(img, *STREAM_TYPE_A)}
    b = {r["value"]: r["name"] for r in decode(img, *STREAM_TYPE_B)}
    app = decode(img, *APP_MOVIE_FMT)

    gates: list[tuple[str, bool, str]] = []
    gates.append(("printer A decodes 23 arms", len(a) == 23, f"{len(a)} arms"))
    gates.append(("A4: stream_type 5 is XAVC_MXF_L",
                  a.get(5) == "XAVC_MXF_L", repr(a.get(5))))
    gates.append(("A4: stream_type 14 is HEVC_MP4",
                  a.get(14) == "HEVC_MP4", repr(a.get(14))))
    gates.append(("A4: 6 and 0xf are NOT those names",
                  a.get(6) == "MPEG2_HD422_MXF" and a.get(15) == "MPEG2_HD_MP4",
                  f"6={a.get(6)!r} 15={a.get(15)!r}"))
    # Printer B is a narrower variant: it knows 0..15 and its value 16 is the UNKNOWN
    # terminator, where printer A continues to 21 and terminates at 22. So the agreement
    # claim is "identical on 0..15", not "identical on every shared value".
    agree = all(a[v] == b[v] for v in range(16))
    gates.append(("A4: both printers are identical on stream_type 0..15",
                  agree, f"agree={agree}"))
    gates.append(("A4: printer B terminates at 16=UNKNOWN, printer A at 22=UNKNOWN",
                  b.get(16) == "UNKNOWN" and a.get(22) == "UNKNOWN"
                  and a.get(16) == "STREAMING_AVC_FF",
                  f"B[16]={b.get(16)!r} A[16]={a.get(16)!r} A[22]={a.get(22)!r}"))
    # A7: the app table's 5/6/8 arms are the single default/assert arm, and it is not a
    # string stub -- so this is a real "no name" result, not a decode failure.
    bad = {r["value"]: r["arm"] for r in app if r["value"] in (5, 6, 8)}
    gates.append(("A7: app inputs 5, 6, 8 share one arm 0x638dbbd0",
                  set(bad.values()) == {0x638DBBD0}, f"{ {hex(k): hex(v) for k, v in bad.items()} }"))
    gates.append(("A7: that arm is not a PIC string stub",
                  pic_string(img, 0x638DBBD0) is None, "no stub"))
    # R14: a control that can fail. A bogus table address must not produce the names.
    bogus = decode(img, 0x639FD39C + 0x40, "tbb", 4, 0)
    gates.append(("R14 negative: a shifted table does not reproduce the enum",
                  not any(r["name"] == "XAVC_MXF_L" for r in bogus),
                  f"{sum(1 for r in bogus if r['name'])} named arms"))

    ok = True
    print("enumtab selftest")
    for label, passed, detail in gates:
        print(f"  [{'PASS' if passed else 'FAIL'}] {label}  {detail}")
        ok &= passed
    print("\nSELFTEST PASS" if ok else "\nSELFTEST FAIL")
    return 0 if ok else 1


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    sub = ap.add_subparsers(dest="cmd", required=True)
    d = sub.add_parser("decode")
    d.add_argument("va")
    d.add_argument("--kind", choices=("tbb", "tbh"), default="tbb")
    d.add_argument("--count", default="0x10")
    d.add_argument("--bias", default="0")
    d.set_defaults(func=cmd_decode)
    st = sub.add_parser("selftest")
    st.set_defaults(func=cmd_selftest)
    args = ap.parse_args()
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
