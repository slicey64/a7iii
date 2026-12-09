#!/bin/bash
# Build the A7 III kit-2 helper libraries (m3og.c, one per level) and print their SHA-256.
# Pipeline: Claude does the thinking; Codex does the doing. Claude owns evidence judgement and verification.
#   bash build_m3og.sh            -> all pinned levels, including hook and hook_off (86/87)
# Target: 32-bit ARM (ARMv7-A, Cortex-A5 class, ARM state, soft-float calls, no unaligned access), the flags of the
# original A7S tools on the same platform family (A7s Claude tools/a7s_poke/build_and_test.sh), as a shared object with
# no imports and no libc. Needs zig (python -m ziglang, pinned 0.13.0).
# NO FP OR SIMD INSTRUCTIONS: the A7 III's own code is built for VFPv3-D16 without NEON (a7m3_map M3-F004) and whether
# its core has NEON is unknown. Plain -mcpu=cortex_a5 lets clang turn the copy loops into NEON (vld1/vst1 on d16-d31),
# which would be an undefined instruction there; "-neon-vfp2-vfp3-vfp4" removes every FP/SIMD instruction (emu_m3og.py
# checks the built files for any).
# -fno-ident (v13): the compiler's version text is left out of the .comment section (about 100 bytes that are never
# loaded); the dump library has to fit one upload packet of 65,520 bytes.
# -Os for the dump library (v14): at -O1 the compiler copies the print helpers into every place that uses them,
# and with seventeen tests the dump library would not fit one upload packet (it is about half the size at -Os).
# Levels 74-77 also use -Os for one consistent build profile; the tall ON/OFF libraries at -O1 exceed the
# same 65,520-byte packet limit. Levels 78-85 are read-only coverage steps and also use -Os. The established
# writing levels keep -O1, as every run so far.
set -e
H="$(cd "$(dirname "$0")" && pwd)"
if [ -n "${ZIG_PYTHON:-}" ]; then PY="$ZIG_PYTHON"
elif [ -x "$H/../../../../a7iv_map/work/venv_zig/Scripts/python.exe" ]; then PY="$H/../../../../a7iv_map/work/venv_zig/Scripts/python.exe"
else PY="python3"; fi
cd "$H"
LLVM_MC=${LLVM_MC:-llvm-mc}
LLVM_OBJCOPY=${LLVM_OBJCOPY:-llvm-objcopy}
HOOK_OBJ=$(mktemp "$H/.hook_trampoline.XXXXXX")
trap 'rm -f "$HOOK_OBJ"' EXIT
"$LLVM_MC" -triple=thumbv7-none-linux-gnueabi -mcpu=cortex-a5 -filetype=obj \
  hook_trampoline.S -o "$HOOK_OBJ"
"$LLVM_OBJCOPY" -O binary --only-section=.hook_trampoline "$HOOK_OBJ" hook_trampoline.bin

for pair in 1:dump 11:test1 21:test2 22:test3 23:test4 24:test5 25:test6 26:test7 27:test8 28:test9 29:test10 30:test11 51:test12 52:test13 53:test14 54:test15 55:test16 56:test17 57:test18 58:test19 59:test20 60:test21 61:test22 62:test23 63:test24 31:putback 41:norestart 42:nocheck 43:dfelog 44:vtbias 45:vtbias_off 46:vrow 47:vrow_off 48:vrow14 49:vrow14_off 64:vheight 65:vheight_off 66:ve19 67:ve19_off 68:ve22 69:ve22_off 70:ve19h 71:ve19h_off 72:ve19ht 73:ve19ht_off 74:ve19w27 75:ve19tall 76:ve19w27_off 77:ve19tall_off 78:tail_pre 79:liro_shm 80:liro_code 81:tail_post 82:sweep 83:tail_pre_2 84:tail_post_2 85:context 86:hook 87:hook_off 88:modeov4c 89:modeov13 90:modeov_off; do
  L="${pair%%:*}"; N="${pair##*:}"
  if [ "$L" = 1 ] || { [ "$L" -ge 74 ] && [ "$L" -le 85 ]; }; then OPT=-Os; else OPT=-O1; fi
  EXTRA_SRC=()
  if [ "$L" = 86 ] || [ "$L" = 87 ]; then EXTRA_SRC=(hook_trampoline_blob.S); fi
  "$PY" -m ziglang cc -target arm-linux-gnueabi -mcpu=cortex_a5-neon-vfp2-vfp3-vfp4 -marm -mno-unaligned-access \
    -std=gnu11 $OPT -Wall -Wextra -Werror -fPIC -shared -nostdlib -ffreestanding -fno-builtin -fno-stack-protector \
    -fno-asynchronous-unwind-tables -fno-unwind-tables -fvisibility=hidden -fomit-frame-pointer -fno-ident \
    -Wl,-soname,libJit.so -Wl,--no-undefined -Wl,-z,now -Wl,--build-id=none -Wl,-z,max-page-size=4096 -g0 -s \
    -DLEVEL=$L m3og.c "${EXTRA_SRC[@]}" -o "libJit_m3og_$N.so"
done
for f in libJit_m3og_dump.so libJit_m3og_test1.so libJit_m3og_test2.so libJit_m3og_test3.so libJit_m3og_test4.so libJit_m3og_test5.so libJit_m3og_test6.so libJit_m3og_test7.so libJit_m3og_test8.so libJit_m3og_test9.so libJit_m3og_test10.so libJit_m3og_test11.so libJit_m3og_test12.so libJit_m3og_test13.so libJit_m3og_test14.so libJit_m3og_test15.so libJit_m3og_test16.so libJit_m3og_test17.so libJit_m3og_test18.so libJit_m3og_test19.so libJit_m3og_test20.so libJit_m3og_test21.so libJit_m3og_test22.so libJit_m3og_test23.so libJit_m3og_test24.so libJit_m3og_putback.so libJit_m3og_norestart.so libJit_m3og_nocheck.so libJit_m3og_dfelog.so libJit_m3og_vtbias.so libJit_m3og_vtbias_off.so libJit_m3og_vrow.so libJit_m3og_vrow_off.so libJit_m3og_vrow14.so libJit_m3og_vrow14_off.so libJit_m3og_vheight.so libJit_m3og_vheight_off.so libJit_m3og_ve19.so libJit_m3og_ve19_off.so libJit_m3og_ve22.so libJit_m3og_ve22_off.so libJit_m3og_ve19h.so libJit_m3og_ve19h_off.so libJit_m3og_ve19ht.so libJit_m3og_ve19ht_off.so libJit_m3og_ve19w27.so libJit_m3og_ve19tall.so libJit_m3og_ve19w27_off.so libJit_m3og_ve19tall_off.so libJit_m3og_tail_pre.so libJit_m3og_liro_shm.so libJit_m3og_liro_code.so libJit_m3og_tail_post.so libJit_m3og_sweep.so libJit_m3og_tail_pre_2.so libJit_m3og_tail_post_2.so libJit_m3og_context.so libJit_m3og_hook.so libJit_m3og_hook_off.so libJit_m3og_modeov4c.so libJit_m3og_modeov13.so libJit_m3og_modeov_off.so; do
  if command -v sha256sum >/dev/null 2>&1; then s=$(sha256sum "$f" | cut -d' ' -f1); else s=$(shasum -a 256 "$f" | cut -d' ' -f1); fi
  echo "$s $(wc -c < "$f" | tr -d ' ') $f"
done
