#!/bin/bash
# Builds the RAM-only ENCODER-ONLY 1080p 50M avc422 (High 4:2:2 10-bit) apply/putback helpers.
set -euo pipefail
here="$(cd "$(dirname "$0")" && pwd)"
python=""
for c in "${M3OG_ZIG_PY:-}" "$(command -v python3 || true)"; do
  [[ -n "$c" && -x "$c" ]] || continue
  if "$c" -c 'import ziglang' >/dev/null 2>&1; then python="$c"; break; fi
done
[[ -n "$python" ]] || { echo "need python with ziglang==0.13.0; set M3OG_ZIG_PY" >&2; exit 1; }
ver="$("$python" -m ziglang version)"; [[ "$ver" == 0.13.0 ]] || echo "warn: zig $ver not 0.13.0" >&2
cflags=(-target arm-linux-gnueabi -mcpu=cortex_a5-neon-vfp2-vfp3-vfp4 -marm -mno-unaligned-access
  -std=gnu11 -Os -Wall -Wextra -Werror -fPIC -shared -nostdlib -ffreestanding -fno-builtin
  -fno-stack-protector -fno-asynchronous-unwind-tables -fno-unwind-tables -fvisibility=hidden
  -fomit-frame-pointer -fident -Wl,-soname,libJit.so -Wl,--no-undefined -Wl,-z,now
  -Wl,--build-id=none -Wl,-z,max-page-size=4096 -g0 -s)
"$python" -m ziglang cc "${cflags[@]}" -DMODE_APPLY=1 "$here/m3bitrate4k.c" -o "$here/libJit_bitrate4k_apply.so"
"$python" -m ziglang cc "${cflags[@]}" -DMODE_APPLY=0 "$here/m3bitrate4k.c" -o "$here/libJit_bitrate4k_putback.so"
shasum -a 256 "$here/libJit_bitrate4k_apply.so" "$here/libJit_bitrate4k_putback.so"
