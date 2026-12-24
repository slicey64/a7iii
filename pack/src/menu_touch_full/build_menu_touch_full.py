#!/usr/bin/env python3
"""Build and pack MenuTouchFull.mod (SMOD v2) for Sony A7 III (ILCE-7M3 FW 4.04).

Source: upstream mods/menu_touch_full at 76e5cd2 (7M3 fix c642def), with the
live-touch callback (/tmp_bt/mods/.live_touch_cb) compiled out (MT_LIVE_TOUCH_CB undefined).
Mirrors upstream build_mtf_v2_macos.sh TARGET=ilce_7m3 (Homebrew clang + zig ld.lld).
"""
import json
import pathlib
import re
import shutil
import subprocess
import sys
from elftools.elf.elffile import ELFFile

HERE = pathlib.Path(__file__).resolve().parent
CUSTOM_ROOT = HERE.parents[1]
OUT_DIR = HERE / "build"
OUT_MOD = CUSTOM_ROOT / "components" / "MenuTouchFull.mod"

RE_PYTHON = "/Users/lovewaveph/Movies/Sony-A7III-10bit-Research/research/tools/re_venv/bin/python"
BIONZ_ROOT = pathlib.Path(
    "/Users/lovewaveph/.gemini/antigravity/brain/9ae097a2-c108-466b-8b59-cff87720e01c/scratch/bionz-x-research"
)
MOD_LD = BIONZ_ROOT / "tools/native_camera/mlv2/mod_v2.ld"
REF_LAYOUT = BIONZ_ROOT / "tools/native_camera/mlv2/reference_layout_ilce7m3.txt"
CLANG = "/opt/homebrew/opt/llvm/bin/clang"  # -mno-movt: firmware addresses go to literal pools so the loader can relocate them
OBJDUMP = "/opt/homebrew/opt/llvm/bin/llvm-objdump"

HOOKS = [
    "0x068a6dd8:2de9f04788b04ff014080122:mt_full_release",
    "0x068a6ee4:2de9f04788b04ff014090122:mt_full_press",
]

BAD_RELOCS = {2, 24, 25, 26, 27, 21, 22, 38}  # ABS32, GOTOFF32, GOTPC, GOT32, PLT32, GLOB_DAT, JUMP_SLOT, TARGET1
NEON_RE = re.compile(
    r"\t(vld[1-4]|vst[1-4]|vdup|vmov\.i|vorr|veor|vadd\.i)|[\s,{]q[0-9]+|[\s,{]d(1[6-9]|2[0-9]|3[01])\b"
)


def run(cmd, cwd=None):
    print("+", " ".join(str(c) for c in cmd))
    r = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True)
    if r.returncode != 0:
        print(r.stdout)
        print(r.stderr, file=sys.stderr)
        sys.exit(r.returncode)
    return r.stdout


def check_relocs(obj_path: pathlib.Path):
    with obj_path.open("rb") as f:
        elf = ELFFile(f)
        for sec in elf.iter_sections():
            if sec["sh_type"] == "SHT_REL":
                for rel in sec.iter_relocations():
                    if rel["r_info_type"] in BAD_RELOCS:
                        raise SystemExit(f"FAIL: forbidden relocation type {rel['r_info_type']} in {obj_path.name}")
    print(f"  Relocs OK: {obj_path.name}")


def write_syms(elf_path: pathlib.Path, sym_path: pathlib.Path):
    lines = []
    with elf_path.open("rb") as f:
        elf = ELFFile(f)
        st = elf.get_section_by_name(".symtab")
        for s in st.iter_symbols():
            if s.name:
                lines.append(f"{s['st_value']:08x} {s['st_info']['type']} {s.name}")
    sym_path.write_text("\n".join(lines) + "\n")


def main():
    if OUT_DIR.exists():
        shutil.rmtree(OUT_DIR)
    OUT_DIR.mkdir(parents=True)

    cc = [
        CLANG, "--target=thumbv7-linux-gnueabi",
        "-mthumb", "-mcpu=cortex-a5", "-mfloat-abi=softfp", "-mfpu=vfpv4-d16", "-mno-movt",
        "-Os", "-ffreestanding", "-fno-builtin", "-nostdlib",
        "-fno-stack-protector", "-fomit-frame-pointer",
        "-Wall", "-Wextra", "-Werror", "-fpie", "-fvisibility=hidden",
        "-DTARGET_ILCE7M3=1", "-mfpu=vfpv3-d16",
        f"-I{HERE}",
    ]
    obj_c = OUT_DIR / "mtf.o"
    obj_s = OUT_DIR / "mtf_tramp.o"
    elf_out = OUT_DIR / "mtf.elf"
    mod_out = OUT_DIR / "MenuTouchFull.mod"

    run(cc + ["-DMT_SMOD_V2", "-DMT_MAX_TABS=7u", "-DMT_DIAG", "-c", str(HERE / "menu_touch_full.c"), "-o", str(obj_c)])
    run(cc + ["-c", str(HERE / "menu_touch_full_trampoline.S"), "-o", str(obj_s)])
    check_relocs(obj_c)
    check_relocs(obj_s)

    run([RE_PYTHON, "-m", "ziglang", "ld.lld", "--build-id=none", "-T", str(MOD_LD),
         str(obj_c), str(obj_s), "-o", str(elf_out)])

    dis = run([OBJDUMP, "-d", str(elf_out)])
    (OUT_DIR / "mtf.dis").write_text(dis)
    if re.search(r"<(memcpy|memset|__aeabi_.*)>", dis):
        raise SystemExit("FAIL: unexpected runtime helper in mtf.elf")
    dis_plain = run([OBJDUMP, "-d", "--no-addresses", "--no-show-raw-insn", str(elf_out)])
    bad = [ln for ln in dis_plain.splitlines() if ".word" not in ln and NEON_RE.search(ln.split(":", 1)[-1])]
    if bad:
        raise SystemExit("FAIL: NEON instruction in mtf.elf:\n" + "\n".join(bad[:10]))
    if "live_touch" in dis or b".live_touch_cb" in elf_out.read_bytes():
        raise SystemExit("FAIL: live-touch callback not compiled out")
    write_syms(elf_out, OUT_DIR / "mtf.sym")

    cmd = [RE_PYTHON, "-m", "tools.research.pack_mod_v2", "--elf", str(elf_out),
           "--name", "Menu Touch Full", "--on", "mt_life", "--off", "mt_life", "--bss", "664"]
    for h in HOOKS:
        cmd += ["--hook", h]
    cmd += ["--reloc-layout", str(REF_LAYOUT), "--out", str(mod_out)]
    meta = json.loads(run(cmd, cwd=BIONZ_ROOT))
    (OUT_DIR / "pack.json").write_text(json.dumps(meta, indent=2))
    print(json.dumps(meta, indent=2))

    if "--no-install" not in sys.argv:
        shutil.copy2(mod_out, OUT_MOD)
        print(f"\nInstalled {OUT_MOD} ({OUT_MOD.stat().st_size} B)")


if __name__ == "__main__":
    main()
