#!/bin/bash
# Builds the RAM-only 1080p comp=0 + pool 0x2d9 + 50M avc422 apply/putback helpers.
set -euo pipefail
here="$(cd "$(dirname "$0")" && pwd)"
root="$(cd "$here/../../.." && pwd)"
if [[ -x "$root/research/tools/.venv/bin/python" ]]; then
  python="$root/research/tools/.venv/bin/python"
else
  python="$(command -v python3)"
fi

cflags=(
  -target arm-linux-gnueabi -mcpu=cortex_a5-neon-vfp2-vfp3-vfp4 -marm -mno-unaligned-access
  -std=gnu11 -Os -Wall -Wextra -Werror -fPIC -shared -nostdlib -ffreestanding -fno-builtin
  -fno-stack-protector -fno-asynchronous-unwind-tables -fno-unwind-tables -fvisibility=hidden
  -fomit-frame-pointer -fident -Wl,-soname,libJit.so -Wl,--no-undefined -Wl,-z,now
  -Wl,--build-id=none -Wl,-z,max-page-size=4096 -g0 -s
)

"$python" -m ziglang cc "${cflags[@]}" -DMODE_APPLY=1 "$here/m3hd_comp0_imola_apl0.c" -o "$here/libJit_hd_comp0_imola_apl0_apply.so"
"$python" -m ziglang cc "${cflags[@]}" -DMODE_APPLY=0 "$here/m3hd_comp0_imola_apl0.c" -o "$here/libJit_hd_comp0_imola_apl0_putback.so"

shasum -a 256 "$here/libJit_hd_comp0_imola_apl0_apply.so" "$here/libJit_hd_comp0_imola_apl0_putback.so"
