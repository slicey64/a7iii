#!/usr/bin/env python3
"""Decode a port_reg_dump m3og_result.txt (arm or collect) offline.

Port word layout (writer 0x639d92c8, restore decoder 0x63a97996):
  [2:0] mode (restore reads [3:0])  [6:4] fmt  [7] flag  [15:8] stride/32
  [27:16] u12  [29:28] f4  [30] f2  [31] f5
Known modes: 4 = AIC compressed, 6 = uncompressed 8-bit 4:2:2. Anything else is flagged NEW.
McAvcYcData rows (0x3c each): canvas +0x18/+0x1a, comp +0x2f, depth +0x36.
Usage: decode_ports.py m3og_result.txt [more files...]
"""
import re
import struct
import sys

KNOWN = {4: "AIC compressed", 6: "uncompressed 8-bit 4:2:2"}
REC_BASE = {"port_rec0": (0, 0x64365580), "port_rec1": (1, 0x64365f40),
            "port_rec2": (2, 0x643672c0), "port_rec3": (3, 0x64366900)}
# encoder-feeding AIC units (dispatcher 0x637760ec): instance 0 / instance 1
AIC_UNITS = {0x52: "AIC0 a", 0x53: "AIC0 b", 0x54: "AIC0 c", 0x78: "AIC0 d", 0x79: "AIC0 e", 0x7a: "AIC0 f",
             0x55: "AIC1 a", 0x56: "AIC1 b", 0x57: "AIC1 c", 0x7b: "AIC1 d", 0x7c: "AIC1 e", 0x7d: "AIC1 f"}
# units restored from the shadow table 0x6439d87c (restore 0x63a97980)
SHADOW_UNITS = set(range(0x5e, 0x6b)) | set(range(0x84, 0x91))


def sections(path):
    snap, tag, buf, out = "?", None, bytearray(), []
    for line in open(path, errors="replace"):
        if line.startswith("#### snapshot"):
            snap = line.split("snapshot", 1)[1].strip()
            continue
        m = re.match(r"== (\w+) va=0x([0-9a-f]+)", line)
        if m:
            if tag: out.append((snap, tag, base, bytes(buf)))
            tag, base, buf = m[1], int(m[2], 16), bytearray()
            continue
        m = re.match(r"\s+\+0x[0-9a-f]+: ((?:[0-9a-f]{2} ?)+)", line)
        if m and tag:
            buf += bytes.fromhex(m[1].replace(" ", ""))
        elif tag and not line.startswith("  "):
            out.append((snap, tag, base, bytes(buf))); tag = None
    if tag: out.append((snap, tag, base, bytes(buf)))
    return out


def decode_word(w):
    return dict(mode=w & 0xf, fmt=(w >> 4) & 7, flag=(w >> 7) & 1, stride=((w >> 8) & 0xff) * 32,
                u12=(w >> 16) & 0xfff, f4=(w >> 28) & 3, f2=(w >> 30) & 1, f5=w >> 31)


def merge(secs):
    """Join chunked sections that share (snapshot, tag)."""
    out = {}
    for snap, tag, base, data in secs:
        if tag.startswith("port_rec"):
            key = (snap, tag)
            b0 = REC_BASE[tag][1]
            buf = out.setdefault(key, bytearray(0x9c0))
            buf[base - b0:base - b0 + len(data)] = data
        else:
            out[(snap, tag, base)] = data
    return out


def decode_records(snap, recs):
    rows = []
    for (s, tag), buf in recs.items():
        if s != snap:
            continue
        sub = REC_BASE[tag][0]
        for unit in range(len(buf) // 16):
            r = buf[unit * 16:(unit + 1) * 16]
            if not any(r):
                continue
            state = struct.unpack_from("<I", r, 0)[0]
            mode, fmt, b30, b2928, b31 = r[4], r[5], r[6], r[7], r[8]
            u12, stride = struct.unpack_from("<HH", r, 0xa)
            rows.append((unit, sub, state, mode, fmt, b30, b2928, b31, u12, stride, r[0xe]))
    rows.sort()
    print(f"  per-unit port records ({len(rows)} non-empty):")
    for unit, sub, state, mode, fmt, b30, b2928, b31, u12, stride, flag in rows:
        who = AIC_UNITS.get(unit, "shadow-table unit" if unit in SHADOW_UNITS else "")
        note = KNOWN.get(mode, "NEW mode")
        print(f"    unit {unit:#04x} sub {sub} state={state} mode={mode} fmt={fmt} stride={stride} u12={u12} "
              f"b28={b2928} b30={b30} b31={b31} flag={flag}  [{note}] {who}")
    return rows


def main(paths):
    modes_seen = {}
    for path in paths:
        print(f"### {path}")
        secs = sections(path)
        recs = {k: v for k, v in merge(secs).items() if len(k) == 2}
        for snap in dict.fromkeys(sn for sn, *_ in secs):
            if any(k[0] == snap for k in recs):
                print(f"-- {snap}")
                for row in decode_records(snap, recs):
                    modes_seen.setdefault(("rec", row[3], row[4]), set()).add(snap)
        for snap, tag, base, data in secs:
            if tag.startswith("port_rec"):
                continue
            print(f"-- {snap} {tag} @ {base:#x} ({len(data)} bytes)")
            if tag == "port_shadow":
                for off in range(0, len(data) - 3, 4):
                    w = struct.unpack_from("<I", data, off)[0]
                    if not w:
                        continue
                    d = decode_word(w)
                    m3 = d["mode"] & 7
                    note = KNOWN.get(m3, "NEW mode")
                    print(f"  {base + off:#010x} {w:#010x} mode={d['mode']} fmt={d['fmt']} flag={d['flag']} "
                          f"stride={d['stride']} u12={d['u12']} f4={d['f4']} f2={d['f2']} f5={d['f5']}  [{note}]")
                    modes_seen.setdefault((d["mode"], d["fmt"]), set()).add(snap)
            elif tag == "mcavc_yc":
                for i in range(len(data) // 0x3c):
                    r = data[i * 0x3c:(i + 1) * 0x3c]
                    cx, cy = struct.unpack_from("<HH", r, 0x18)
                    print(f"  pin {i}: canvas {cx}x{cy} comp={r[0x2f]} depth={r[0x36]}")
    print("\n### (mode, fmt) pairs seen in non-zero words (not every word is a port word: check the address)")
    for k in sorted(modes_seen, key=str):
        if k[0] == "rec":
            print(f"  [records] mode={k[1]} fmt={k[2]}: {', '.join(sorted(modes_seen[k]))}  {KNOWN.get(k[1], 'NEW')}")
        else:
            print(f"  [shadow]  mode={k[0]} fmt={k[1]}: {', '.join(sorted(modes_seen[k]))}  {KNOWN.get(k[0] & 7, 'NEW')}")


if __name__ == "__main__":
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    main(sys.argv[1:])
