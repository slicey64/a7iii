#!/usr/bin/env python3
"""Artifact metrics for A7III movie clips (1080p and 4K).

Measures the signature used in DEEPSEEK_REVIEW_2.md:
  - lag-64 autocorrelation of the luma column-mean profile (Ylag64)
  - correlation of adjacent 64-column mean segments (64seg)
  - pixelwise U/V correlation (U-V), which is ~+1 for the green-cast artifact
  - unique luma values and U/V means
  - a detiling sanity check on the Y plane (TVx ratio; ~1.0 means the 64-px
    structure is coded data, not a permutation of scene pixels)

Usage:
  python3 -I clip_artifact_metrics.py CLIP [CLIP ...] [--time 2.0]

Requires: ffmpeg/ffprobe on PATH, numpy. Reads only; writes nothing.
"""
import json
import subprocess
import sys

import numpy as np

W, H = 1920, 1080


def probe(path):
    out = subprocess.run(
        ["ffprobe", "-v", "error", "-select_streams", "v:0",
         "-show_entries", "stream=pix_fmt,width,height", "-of", "json", path],
        capture_output=True, text=True, check=True).stdout
    st = json.loads(out)["streams"][0]
    return st.get("pix_fmt", ""), int(st.get("width", W)), int(st.get("height", H))


def raw_frame(path, t, pix_fmt, w, h):
    raw = subprocess.run(
        ["ffmpeg", "-v", "error", "-ss", str(t), "-i", path, "-frames:v", "1",
         "-f", "rawvideo", "-pix_fmt", pix_fmt, "-"],
        capture_output=True, check=True).stdout
    return raw


def planes(path, t):
    pix_fmt, w, h = probe(path)
    raw = raw_frame(path, t, pix_fmt, w, h)
    cw = w // 2
    if pix_fmt == "yuv422p10le":
        dt, b = "<u2", 2
        yl, cl = w * h * b, cw * h * b
        Y = np.frombuffer(raw[:yl], dtype=dt).reshape(h, w).astype(float)
        U = np.frombuffer(raw[yl:yl + cl], dtype=dt).reshape(h, cw).astype(float)
        V = np.frombuffer(raw[yl + cl:yl + 2 * cl], dtype=dt).reshape(h, cw).astype(float)
    elif pix_fmt == "yuv422p":
        yl, cl = w * h, cw * h
        Y = np.frombuffer(raw[:yl], dtype=np.uint8).reshape(h, w).astype(float)
        U = np.frombuffer(raw[yl:yl + cl], dtype=np.uint8).reshape(h, cw).astype(float)
        V = np.frombuffer(raw[yl + cl:yl + 2 * cl], dtype=np.uint8).reshape(h, cw).astype(float)
    elif pix_fmt == "yuv420p":
        cw2, ch2 = w // 2, h // 2
        yl, cl = w * h, cw2 * ch2
        Y = np.frombuffer(raw[:yl], dtype=np.uint8).reshape(h, w).astype(float)
        U = np.frombuffer(raw[yl:yl + cl], dtype=np.uint8).reshape(ch2, cw2).astype(float)
        V = np.frombuffer(raw[yl + cl:yl + 2 * cl], dtype=np.uint8).reshape(ch2, cw2).astype(float)
    else:
        raise SystemExit(f"{path}: unsupported pix_fmt {pix_fmt!r}")
    return pix_fmt, w, h, Y, U, V


def lag64(profile):
    p = profile - profile.mean()
    d = float((p * p).sum())
    return float((p[:-64] * p[64:]).sum() / d) if d else 0.0


def seg64(Y):
    p = Y.mean(axis=0)
    segs = [p[i * 64:(i + 1) * 64] for i in range(len(p) // 64)][:3]
    a, b = segs[1], segs[2]
    a = a - a.mean()
    b = b - b.mean()
    d = float(np.sqrt((a * a).sum() * (b * b).sum()))
    return float((a * b).sum() / d) if d else 0.0


def tvx(a):
    return float(np.abs(np.diff(a, axis=1)).mean())


def detile_tiles(buf, w, h, tw, th):
    ntx, ntfull = w // tw, h // th
    hlast = h - ntfull * th
    out = np.empty((h, w))
    pos = 0
    for ty in range(ntfull + 1):
        thh = th if ty < ntfull else hlast
        for tx in range(ntx):
            tile = buf[pos:pos + tw * thh].reshape(thh, tw)
            pos += tw * thh
            out[ty * th:ty * th + thh, tx * tw:(tx + 1) * tw] = tile
    return out


def main(argv):
    t = 2.0
    if "--time" in argv:
        i = argv.index("--time")
        t = float(argv[i + 1])
        argv = argv[:i] + argv[i + 2:]
    clips = argv[1:]
    if not clips:
        raise SystemExit(__doc__)
    print(f"{'clip':<28} {'pix_fmt':<12} {'Ylag64':>7} {'64seg':>7} "
          f"{'U-V':>7} {'Yuniq':>6} {'Umean':>7} {'Vmean':>7} {'TVx ratio':>9}")
    for path in clips:
        pix_fmt, w, h, Y, U, V = planes(path, t)
        uv = float(np.corrcoef(U.ravel(), V.ravel())[0, 1])
        det = detile_tiles(Y.ravel(), w, h, 64, 64)
        ratio = tvx(det) / tvx(Y) if tvx(Y) else 0.0
        name = path.rsplit("/", 1)[-1]
        print(f"{name:<28} {pix_fmt:<12} {lag64(Y.mean(axis=0)):7.3f} {seg64(Y):7.3f} "
              f"{uv:7.3f} {len(np.unique(Y)):6d} {U.mean():7.1f} {V.mean():7.1f} {ratio:9.3f}")
    print("\nInterpretation: patched artifact => Ylag64 high, 64seg ~0.99, U-V ~+1,\n"
          "U/V mean below neutral, TVx ratio ~1.0. Stock => U-V negative, 64seg negative.\n"
          "TVx ratio ~1.0 means the 64-px structure is coded data, not a tile permutation.")


if __name__ == "__main__":
    main(sys.argv)
