#!/usr/bin/env python3
"""Offline Run-1 log decoder & §5/§6 verdict checker for step3a_dump.log, libmpr_trace.log, and ffprobe.

Usage:
    python3 -I -B research/deep_analysis/scripts/analyze_run1_logs.py --selftest
    python3 -I -B research/deep_analysis/scripts/analyze_run1_logs.py --dir research/deep_analysis/runs/camera_logs/<stamp>
    python3 -I -B research/deep_analysis/scripts/analyze_run1_logs.py \
        --step3a <step3a_dump.log> --trace <libmpr_trace.log> [--ffprobe <ffprobe.txt>]
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import re
import struct
import sys

# Expected MovieEncoderIf vtable thunk return offsets (Thumb bit set)
EXPECTED_VTABLE_CALLERS = {
    3: {0x005505B1},  # h3 (0x35ea08 EncOpen builder) <- thunk 0x5505b0
    4: {0x00550559},  # h4 (0x35e5ec EncStart builder) <- thunk 0x550558
}

HOOK_NAMES = {
    1: "h1 0x85d574 (PreProc)",
    2: "h2 0x35a48c (PRM_AVSC_CMD)",
    3: "h3 0x35ea08 (EncOpen builder entry)",
    4: "h4 0x35e5ec (EncStart builder entry)",
}


def _kv_tokens(line: str) -> dict[str, str]:
    out: dict[str, str] = {}
    for tok in line.split():
        if "=" in tok:
            k, v = tok.split("=", 1)
            out[k] = v
    return out


def parse_step3a_log(text: str) -> dict:
    timings_pass: list[dict[str, str]] = []
    timings_fail: list[dict[str, str]] = []
    stagea: dict[str, int] | None = None
    blk_diffs: list[dict[str, str]] = []
    rawblk_bytes: dict[int, int] = {}
    rawblk_errors: list[tuple[str, int]] = []
    rawblk_lines = 0
    done = False

    for raw_line in text.splitlines():
        line = raw_line.strip()
        if not line:
            continue
        if line.startswith("s3a_timing "):
            kv = _kv_tokens(line)
            if kv.get("sig") == "PASS":
                timings_pass.append(kv)
            else:
                timings_fail.append(kv)
        elif line.startswith("s3a_blk_diff "):
            blk_diffs.append(_kv_tokens(line))
        elif line.startswith("s3a_stagea "):
            m = re.search(
                r"patched=(\d+)/(\d+)\s+stock=(\d+)\s+other=(\d+)\s+rerr=(\d+)", line
            )
            if m:
                stagea = {
                    "patched": int(m.group(1)),
                    "total": int(m.group(2)),
                    "stock": int(m.group(3)),
                    "other": int(m.group(4)),
                    "rerr": int(m.group(5)),
                }
        elif line.startswith("rawblk "):
            rawblk_lines += 1
            parts = line.split()
            if len(parts) == 4 and parts[3] == "ERR":
                rawblk_errors.append((parts[1], int(parts[2], 16)))
            elif len(parts) == 7:
                va = int(parts[2], 16)
                words = [int(w, 16) for w in parts[3:7]]
                packed = struct.pack("<4I", *words)
                for i, b in enumerate(packed):
                    rawblk_bytes[va + i] = b
        elif line == "s3a_done":
            done = True

    def read_u8(va: int) -> int | None:
        return rawblk_bytes.get(va)

    def read_u16(va: int) -> int | None:
        if all((va + i) in rawblk_bytes for i in range(2)):
            return struct.unpack("<H", bytes(rawblk_bytes[va + i] for i in range(2)))[0]
        return None

    def read_u32(va: int) -> int | None:
        if all((va + i) in rawblk_bytes for i in range(4)):
            return struct.unpack("<I", bytes(rawblk_bytes[va + i] for i in range(4)))[0]
        return None

    desc = {
        "mirror_6433a354": read_u32(0x6433A354),
        "w1_6433a35e": read_u16(0x6433A35E),
        "h1_6433a360": read_u16(0x6433A360),
        "w2_6433a36a": read_u16(0x6433A36A),
        "h2_6433a36c": read_u16(0x6433A36C),
        "slot1_w_6433a378": read_u16(0x6433A378),
        "slot1_h_6433a37a": read_u16(0x6433A37A),
        "slot1_w1_6433a382": read_u16(0x6433A382),
        "slot1_h1_6433a384": read_u16(0x6433A384),
    }
    latch = {
        "flag_64688b25": read_u8(0x64688B25),
    }
    pintab = {
        "ee_04_64356e5c": read_u32(0x64356E5C),
        "rec_w18_64356eac": read_u16(0x64356EAC),
        "rec_h1a_64356eae": read_u16(0x64356EAE),
        "rec_w20_64356eb4": read_u16(0x64356EB4),
        "rec_h22_64356eb6": read_u16(0x64356EB6),
        "rec_w28_64356ebc": read_u16(0x64356EBC),
        "rec_h2a_64356ebe": read_u16(0x64356EBE),
        "latch_cnt_64356f54": read_u32(0x64356F54),
        "trio_64356f58": read_u32(0x64356F58),
        "trio_64356f5c": read_u32(0x64356F5C),
        "trio_64356f60": read_u32(0x64356F60),
    }
    return {
        "done": done,
        "timings_pass": timings_pass,
        "timings_fail_count": len(timings_fail),
        "stagea": stagea,
        "blk_diffs": blk_diffs,
        "rawblk_lines": rawblk_lines,
        "rawblk_errors": rawblk_errors,
        "desc": desc,
        "latch": latch,
        "pintab": pintab,
        "canary": {
            "magic_64695e00": read_u32(0x64695E00),
            "hits_64695e04": read_u32(0x64695E04),
            "r0_64695e08": read_u32(0x64695E08),
            "r1_64695e0c": read_u32(0x64695E0C),
            "lr_64695e10": read_u32(0x64695E10),
            "ff_64695e14": read_u32(0x64695E14),
            "p4_64695e18": read_u32(0x64695E18),
            "post_wh_64695e1c": read_u32(0x64695E1C),
        },
    }


def parse_libmpr_trace_log(text: str) -> dict:
    armed: list[str] = []
    unarmed: list[str] = []
    counts: list[dict[str, int]] = []
    events_by_seq: dict[int, dict[str, object]] = {}
    done = False

    for raw_line in text.splitlines():
        line = raw_line.strip()
        if not line:
            continue
        if line.startswith("lt_armed "):
            armed.append(line)
        elif line.startswith("lt_unarmed "):
            unarmed.append(line)
        elif line.startswith("lt_counts "):
            kv = _kv_tokens(line)
            counts.append({k: int(v) for k, v in kv.items()})
        elif line.startswith(("lt_sticky ", "lt_ring ")):
            kv = _kv_tokens(line)
            seq = int(kv["seq"])
            entry = {
                "seq": seq,
                "h": int(kv["h"]),
                "tid": int(kv["tid"]),
                "in": int(kv["in"]),
                "lr": int(kv["lr"], 16),
                "off": int(kv["off"], 16),
                "r0": int(kv["r0"], 16),
                "r1": int(kv["r1"], 16),
                "r2": int(kv["r2"], 16),
                "r3": int(kv["r3"], 16),
                "sp0": int(kv["sp0"], 16),
                "sp1": int(kv["sp1"], 16),
            }
            if "valid" in kv:
                entry["valid"] = int(kv["valid"])
                entry["u38"] = int(kv["u38"], 16)
                entry["u3a"] = int(kv["u3a"], 16)
            if "buf" in kv:
                entry["buf"] = kv["buf"]
            # Prefer lt_sticky if both exist for the same seq
            if seq not in events_by_seq or line.startswith("lt_sticky "):
                events_by_seq[seq] = entry
        elif line == "lt_done":
            done = True

    events = [events_by_seq[s] for s in sorted(events_by_seq)]
    by_hook: dict[int, list[dict[str, object]]] = {1: [], 2: [], 3: [], 4: []}
    for ev in events:
        by_hook.setdefault(int(ev["h"]), []).append(ev)

    return {
        "done": done,
        "armed": armed,
        "unarmed": unarmed,
        "counts": counts,
        "events": events,
        "by_hook": by_hook,
    }


def parse_ffprobe_text(text: str) -> dict[str, str] | None:
    if not text.strip():
        return None
    stripped = text.strip()
    if stripped.startswith("{"):
        data = json.loads(stripped)
        streams = data.get("streams", [])
        v = next((s for s in streams if s.get("codec_type") == "video"), None)
        if not v:
            return None
        return {
            "codec": str(v.get("codec_name", "?")),
            "profile": str(v.get("profile", "?")),
            "width": str(v.get("width", "?")),
            "height": str(v.get("height", "?")),
            "pix_fmt": str(v.get("pix_fmt", "?")),
            "r_frame_rate": str(v.get("r_frame_rate", "?")),
        }
    # Parse `-show_streams` INI output (first video stream)
    cur: dict[str, str] = {}
    in_stream = False
    for line in text.splitlines():
        s = line.strip()
        if s == "[STREAM]":
            cur = {}
            in_stream = True
        elif s == "[/STREAM]":
            if in_stream and cur.get("codec_type") == "video":
                return {
                    "codec": cur.get("codec_name", "?"),
                    "profile": cur.get("profile", "?"),
                    "width": cur.get("width", "?"),
                    "height": cur.get("height", "?"),
                    "pix_fmt": cur.get("pix_fmt", "?"),
                    "r_frame_rate": cur.get("r_frame_rate", "?"),
                }
            in_stream = False
        elif in_stream and "=" in s:
            k, v = s.split("=", 1)
            cur[k] = v
    return None


def evaluate_run1(
    step3a: dict | None,
    trace: dict | None,
    ffprobe: dict | None = None,
    stage2: bool = False,
) -> dict:
    checks: list[tuple[str, str, str]] = []

    if step3a is not None:
        c = step3a.get("canary") or {}
        is_stage2 = stage2 or c.get("magic_64695e00") == 0x1337C0DE
        sa = step3a["stagea"]
        if is_stage2:
            if sa and (sa["patched"], sa["total"], sa["stock"], sa["other"], sa["rerr"]) == (0, 18, 18, 0, 0):
                checks.append(("PASS", "Stage-A (ff=6 check)", "patched=0/18 stock=18 other=0 rerr=0 (stock ff=5 st=4)"))
            else:
                checks.append(("WARN", "Stage-A (ff=6 check)", f"unexpected Stage-A readback: {sa}"))
        else:
            if sa and (sa["patched"], sa["total"], sa["stock"], sa["other"], sa["rerr"]) == (12, 18, 6, 0, 0):
                checks.append(("PASS", "Stage-A", "patched=12/18 stock=6 other=0 rerr=0 (create_ch kept stock)"))
            elif sa and sa["patched"] == 18:
                checks.append(("FAIL", "Stage-A", "patched=18/18 — create_ch rows 37..42 were patched by mistake"))
            else:
                checks.append(("FAIL", "Stage-A", f"unexpected Stage-A readback: {sa}"))

        if is_stage2:
            ff5_hits = [t for t in step3a["timings_pass"] if t.get("ff") == "00000005"]
            s2_hits = [t for t in ff5_hits if t.get("w") == "3264" and t.get("h") == "2160"]
            if s2_hits:
                t0 = s2_hits[0]
                checks.append((
                    "PASS",
                    "Stage-2 Timing",
                    f"s3a_timing phys={t0.get('phys')} ff={t0.get('ff')} "
                    f"w={t0.get('w')} h={t0.get('h')} fps={t0.get('fps')}",
                ))
            else:
                seen = [(t.get("ff"), t.get("w"), t.get("h")) for t in step3a["timings_pass"]]
                checks.append(("FAIL", "Stage-2 Timing", f"no ff=5 w=3264 h=2160 in PASS timings (saw {seen})"))
        else:
            ff6_hits = [t for t in step3a["timings_pass"] if t.get("ff") == "00000006"]
            if ff6_hits:
                t0 = ff6_hits[0]
                checks.append((
                    "PASS",
                    "FileFormat=6",
                    f"s3a_timing phys={t0.get('phys')} ff={t0.get('ff')} "
                    f"f1f8={t0.get('f1f8')} f200={t0.get('f200')} w={t0.get('w')} h={t0.get('h')}",
                ))
            else:
                ffs = [t.get("ff") for t in step3a["timings_pass"]]
                checks.append(("FAIL", "FileFormat=6", f"no ff=00000006 in PASS timings (saw {ffs})"))

        if step3a["rawblk_lines"] in (35, 37) and not step3a["rawblk_errors"]:
            checks.append(("PASS", "RAWBLK", f"{step3a['rawblk_lines']} lines read cleanly"))
        else:
            checks.append(("WARN", "RAWBLK", f"lines={step3a['rawblk_lines']} errors={step3a['rawblk_errors']}"))

        d = step3a["desc"]
        w1, h1, w2, h2 = d["w1_6433a35e"], d["h1_6433a360"], d["w2_6433a36a"], d["h2_6433a36c"]
        s1w, s1h = d.get("slot1_w_6433a378"), d.get("slot1_h_6433a37a")
        if (w1, h1) == (3840, 2160):
            desc_verdict = "3840x2160 survived into standby -> pre-record RAM poke viable"
        elif (w1, h1) in {(2000, 1124), (0, 0)}:
            desc_verdict = f"{w1}x{h1} (standby overwrote descriptor -> resume 0x63941b5c/0x63949358 or Route F)"
        else:
            desc_verdict = f"{w1}x{h1} (pair2={w2}x{h2})"
        checks.append(("INFO", "Descriptor", f"slot0={w1}x{h1} slot1(REC)={s1w}x{s1h} ({desc_verdict})"))

        lf = step3a["latch"]["flag_64688b25"]
        ee04 = step3a["pintab"]["ee_04_64356e5c"]
        rec_w = step3a["pintab"]["rec_w18_64356eac"]
        rec_h = step3a["pintab"]["rec_h1a_64356eae"]
        cnt = step3a["pintab"]["latch_cnt_64356f54"]
        c = step3a.get("canary") or {}
        if c.get("magic_64695e00") is not None:
            if c["magic_64695e00"] == 0x1337C0DE:
                pw = c.get("post_wh_64695e1c") or 0
                pw_w, pw_h = pw & 0xFFFF, (pw >> 16) & 0xFFFF
                lvl = "PASS" if pw == 0x08700CC0 and (c.get("hits_64695e04") or 0) >= 1 else "FAIL"
                checks.append((lvl, "Route-F Stage2",
                               f"hits={c['hits_64695e04']} lr=0x{c['lr_64695e10']:08x} "
                               f"ff={c['ff_64695e14']} post_wh={pw_w}x{pw_h} (0x{pw:08x})"))
            elif c["magic_64695e00"] == 0x1337CAFE:
                checks.append(("PASS", "Route-F Canary",
                               f"XN=0! hits={c['hits_64695e04']} lr=0x{c['lr_64695e10']:08x} "
                               f"ff={c['ff_64695e14']} r0=0x{c['r0_64695e08']:08x} r1=0x{c['r1_64695e0c']:08x}"))
            else:
                checks.append(("INFO", "Route-F Canary",
                               f"magic=0x{c['magic_64695e00']:08x} hits={c['hits_64695e04']}"))
        if lf == 0:
            checks.append(("PASS", "MovieSplit clamp", f"0x64688b25=0 (not armed); ee+04={ee04} cnt={cnt}"))
        else:
            armed_reason = "802/811 match" if ee04 in {802, 811} else f"unexpected ee+04={ee04}"
            checks.append(("WARN", "MovieSplit clamp", f"0x64688b25={lf} ({armed_reason}); cnt={cnt}"))

        cmp_w, cmp_h = (s1w, s1h) if s1w is not None else (w1, h1)
        if rec_w is not None and cmp_w is not None:
            if (rec_w, rec_h) == (cmp_w, cmp_h):
                checks.append(("PASS", "PinTable cross-check", f"REC row1 {rec_w}x{rec_h} matches descriptor Slot 1"))
            else:
                checks.append(("WARN", "PinTable cross-check",
                               f"REC row1 {rec_w}x{rec_h} != descriptor Slot 1 {cmp_w}x{cmp_h}"))

    if trace is not None:
        unarmed_ok = any("restored=4" in u for u in trace["unarmed"]) and trace["done"]
        if unarmed_ok:
            checks.append(("PASS", "Trace lifecycle", "lt_unarmed restored=4 and lt_done present"))
        else:
            checks.append(("FAIL", "Trace lifecycle", "missing lt_unarmed restored=4 or lt_done (step 4a skipped?)"))

        for hook_num in (3, 4):
            hits = trace["by_hook"].get(hook_num, [])
            if not hits:
                checks.append(("FAIL", HOOK_NAMES[hook_num], "0 hits logged"))
                continue
            offs = sorted({int(e["off"]) for e in hits})
            expected = EXPECTED_VTABLE_CALLERS[hook_num]
            unexpected = [o for o in offs if o not in expected]
            off_str = ", ".join(f"0x{o:08x}" for o in offs)
            if unexpected:
                checks.append(("INFO", HOOK_NAMES[hook_num],
                               f"NEW CALLER(S) outside vtable map: {off_str} ({len(hits)} hits)"))
            else:
                checks.append(("PASS", HOOK_NAMES[hook_num],
                               f"vtable route confirmed: lr_off={off_str} ({len(hits)} hits)"))

        h2_hits = trace["by_hook"].get(2, [])
        h2_r3s = sorted({int(e["r3"]) for e in h2_hits})
        if h2_r3s:
            checks.append(("INFO", HOOK_NAMES[2],
                           f"r3 values seen: {[hex(x) for x in h2_r3s]} ({len(h2_hits)} hits)"))

    if ffprobe is not None:
        checks.append(("INFO", "ffprobe",
                       f"{ffprobe['width']}x{ffprobe['height']} {ffprobe['codec']} "
                       f"{ffprobe['profile']} {ffprobe['pix_fmt']} fps={ffprobe['r_frame_rate']}"))

    return {"checks": checks, "step3a": step3a, "trace": trace, "ffprobe": ffprobe}


def format_report(summary: dict) -> str:
    lines = ["=== Run-1 Analysis Report ==="]
    for level, label, detail in summary["checks"]:
        lines.append(f"[{level:4s}] {label:22s}: {detail}")
    return "\n".join(lines)


def selftest() -> int:
    # Build synthetic 35 rawblk lines with realistic 2-mod-4 aligned descriptor fields.
    desc = bytearray(0x100)
    struct.pack_into("<I", desc, 0x68, 0x11223344)       # +0x00 @0x6433a354
    struct.pack_into("<HH", desc, 0x72, 1024, 684)       # Slot 0 +0x0a @0x6433a35e
    struct.pack_into("<HH", desc, 0x8C, 3840, 2160)      # Slot 1 (REC) @0x6433a378
    struct.pack_into("<HH", desc, 0x96, 3840, 2160)      # Slot 1 +0x0a @0x6433a382

    latch = bytearray(0x10)
    latch[5] = 0x00                                      # 0x64688b25

    pintab = bytearray(0x120)
    struct.pack_into("<I", pintab, 0x04, 123)            # EE +0x04 @0x64356e5c
    struct.pack_into("<HH", pintab, 0x3C + 0x18, 3840, 2160)  # REC row 1 @0x64356eac
    struct.pack_into("<I", pintab, 0xFC, 7)              # 0x6395830c cnt @0x64356f54
    struct.pack_into("<3I", pintab, 0x100, 1, 2, 3)      # trio @0x64356f58..60

    canary = bytearray(0x20)
    struct.pack_into("<7I", canary, 0, 0x1337CAFE, 2, 0x64112233, 0x22001000, 0x636B1001, 5, 0x12345678)

    rawblk_lines = []
    for tag, va_base, buf in (
        ("desc", 0x6433A2EC, desc),
        ("latch", 0x64688B20, latch),
        ("pintab", 0x64356E58, pintab),
        ("canary", 0x64695E00, canary),
    ):
        for off in range(0, len(buf), 16):
            words = struct.unpack_from("<4I", buf, off)
            rawblk_lines.append(
                f"rawblk {tag:<6} {va_base + off:08x} " + " ".join(f"{w:08x}" for w in words)
            )
    assert len(rawblk_lines) == 37

    step3a_txt = "\n".join([
        "s3a_begin on=1",
        "s3a_timing src=scan phys=11769ce8 ff=00000006 f1f8=50 f200=50 w=3840 h=2160 fps=24 codec=06 src34=34 src48=48 w39c=00000000 w3a0=00000000 sig=PASS",
        "s3a_stagea patched=12/18 stock=6 other=0 rerr=0",
        *rawblk_lines,
        "s3a_done",
    ])
    trace_txt = "\n".join([
        "lt_begin on=1",
        "lt_armed base=0744e000 rx_end=08018000 arena=0e76b000 h=4",
        "lt_begin on=0",
        "lt_unarmed restored=4",
        "lt_counts seq=4 h1=0 h2=2 h3=1 h4=1 sticky=4 drops=0",
        "lt_sticky i=0 seq=1 h=3 tid=1135 in=1 lr=0799e5b1 off=005505b1 r0=22001000 r1=00000000 r2=00000005 r3=00000000 sp0=00000000 sp1=00000000 valid=1 u38=00000f00 u3a=00000870",
        "lt_sticky i=1 seq=2 h=2 tid=1135 in=1 lr=077aca73 off=0035ea73 r0=00000210 r1=00000000 r2=00000020 r3=00000006 sp0=0000005c sp1=22001000",
        "lt_sticky i=2 seq=3 h=4 tid=1135 in=1 lr=0799e559 off=00550559 r0=22001000 r1=00000000 r2=00000005 r3=00000000 sp0=00000000 sp1=00000000",
        "lt_sticky i=3 seq=4 h=2 tid=1135 in=1 lr=077ac657 off=0035e657 r0=00000210 r1=00000001 r2=00000020 r3=00000006 sp0=00000080 sp1=22002000",
        "lt_done",
    ])
    ffprobe_txt = (
        "[STREAM]\ncodec_type=video\ncodec_name=h264\nprofile=High\n"
        "width=3840\nheight=2160\npix_fmt=yuv420p\nr_frame_rate=24000/1001\n[/STREAM]\n"
    )

    s3a = parse_step3a_log(step3a_txt)
    tr = parse_libmpr_trace_log(trace_txt)
    ffp = parse_ffprobe_text(ffprobe_txt)
    res = evaluate_run1(s3a, tr, ffp)
    statuses = {(lbl, lvl) for lvl, lbl, _ in res["checks"]}
    assert ("Stage-A", "PASS") in statuses, res
    assert ("FileFormat=6", "PASS") in statuses, res
    assert ("RAWBLK", "PASS") in statuses, res
    assert ("MovieSplit clamp", "PASS") in statuses, res
    assert ("PinTable cross-check", "PASS") in statuses, res
    assert ("Trace lifecycle", "PASS") in statuses, res
    assert (HOOK_NAMES[3], "PASS") in statuses, res
    assert (HOOK_NAMES[4], "PASS") in statuses, res
    assert ("Route-F Canary", "PASS") in statuses, res
    assert s3a["desc"]["slot1_w_6433a378"] == 3840 and s3a["desc"]["slot1_h_6433a37a"] == 2160
    assert s3a["pintab"]["latch_cnt_64356f54"] == 7
    assert s3a["pintab"]["trio_64356f58"] == 1
    assert ffp and ffp["width"] == "3840" and ffp["height"] == "2160"

    # Also test unmapped caller detection + clamp armed detection
    bad_step3a = parse_step3a_log(
        step3a_txt.replace("patched=12/18 stock=6", "patched=18/18 stock=0")
    )
    bad_step3a["latch"]["flag_64688b25"] = 1
    bad_step3a["pintab"]["ee_04_64356e5c"] = 802
    bad_trace = parse_libmpr_trace_log(trace_txt.replace("off=005505b1", "off=00444445"))
    res_bad = evaluate_run1(bad_step3a, bad_trace)
    bad_map = {lbl: (lvl, msg) for lvl, lbl, msg in res_bad["checks"]}
    assert bad_map["Stage-A"][0] == "FAIL"
    assert bad_map["MovieSplit clamp"][0] == "WARN" and "802/811" in bad_map["MovieSplit clamp"][1]
    assert bad_map[HOOK_NAMES[3]][0] == "INFO" and "NEW CALLER" in bad_map[HOOK_NAMES[3]][1]

    # Also test Stage-2 (0x1337c0de, 3264x2160 on stock ff=5 st=4) decoding
    s2_canary = bytearray(0x20)
    struct.pack_into("<8I", s2_canary, 0, 0x1337C0DE, 1, 0x71769CE8, 0x22001000, 0x636B11D9, 5, 0x71769820, 0x08700CC0)
    struct.pack_into("<HH", desc, 0x8C, 3264, 2160)
    struct.pack_into("<HH", desc, 0x96, 3264, 2160)
    struct.pack_into("<HH", pintab, 0x3C + 0x18, 3264, 2160)
    s2_raw = []
    for tag, va_base, buf in (("desc", 0x6433A2EC, desc), ("latch", 0x64688B20, latch), ("pintab", 0x64356E58, pintab), ("canary", 0x64695E00, s2_canary)):
        for off in range(0, len(buf), 16):
            words = struct.unpack_from("<4I", buf, off)
            s2_raw.append(f"rawblk {tag:<6} {va_base + off:08x} " + " ".join(f"{w:08x}" for w in words))
    s2_txt = "\n".join([
        "s3a_begin on=1",
        "s3a_timing src=scan phys=11769ce8 ff=00000005 f1f8=20 f200=20 w=3264 h=2160 fps=24 codec=06 src34=34 src48=48 w39c=00000000 w3a0=00000000 sig=PASS",
        "s3a_stagea patched=0/18 stock=18 other=0 rerr=0",
        *s2_raw,
        "s3a_done",
    ])
    res_s2 = evaluate_run1(parse_step3a_log(s2_txt), None, parse_ffprobe_text(ffprobe_txt.replace("3840", "3264")), stage2=True)
    s2_map = {lbl: (lvl, msg) for lvl, lbl, msg in res_s2["checks"]}
    assert s2_map["Stage-A (ff=6 check)"][0] == "PASS", res_s2
    assert s2_map["Stage-2 Timing"][0] == "PASS", res_s2
    assert s2_map["Route-F Stage2"][0] == "PASS" and "3264x2160" in s2_map["Route-F Stage2"][1], res_s2

    print("[PASS] analyze_run1_logs selftest (35/37 rawblk 2-mod-4 decode, Run-1 & Stage-2 verdicts, unmapped caller)")
    return 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--selftest", action="store_true")
    ap.add_argument("--stage2", action="store_true", help="evaluate Stage-2 (3264x2160 on stock ff=5 st=4)")
    ap.add_argument("--dir", type=Path, help="directory containing step3a_dump.log / libmpr_trace.log")
    ap.add_argument("--step3a", type=Path)
    ap.add_argument("--trace", type=Path)
    ap.add_argument("--ffprobe", type=Path)
    args = ap.parse_args(argv)

    if args.selftest:
        return selftest()

    step3a_path = args.step3a or (args.dir / "step3a_dump.log" if args.dir else None)
    trace_path = args.trace or (args.dir / "libmpr_trace.log" if args.dir else None)
    ffprobe_path = args.ffprobe
    if ffprobe_path is None and args.dir:
        for cand in ("ffprobe.json", "ffprobe.txt"):
            if (args.dir / cand).is_file():
                ffprobe_path = args.dir / cand
                break

    s3a = parse_step3a_log(step3a_path.read_text(encoding="utf-8", errors="replace")) if step3a_path and step3a_path.is_file() else None
    tr = parse_libmpr_trace_log(trace_path.read_text(encoding="utf-8", errors="replace")) if trace_path and trace_path.is_file() else None
    ffp = parse_ffprobe_text(ffprobe_path.read_text(encoding="utf-8", errors="replace")) if ffprobe_path and ffprobe_path.is_file() else None

    if s3a is None and tr is None and ffp is None:
        ap.error("provide --dir or at least one of --step3a / --trace / --ffprobe (or --selftest)")

    print(format_report(evaluate_run1(s3a, tr, ffp, stage2=args.stage2)))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
