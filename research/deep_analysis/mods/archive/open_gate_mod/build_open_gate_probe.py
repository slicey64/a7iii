#!/usr/bin/env python3
"""Build and pack OpenGateProbe.mod (SMOD v2 toggle, 0 hooks, 0 relocs) for A7 III FW 4.04.

Mirrors build_pro_422_bitrate.py but with LOCAL toolchain paths. Needs:
  - a Python with the `ziglang` and `pyelftools` wheels installed (pass via --python
    or env OPENGATE_PY; defaults to this interpreter). On this box:
        python3 -m venv ~/.venv-mlv2 && ~/.venv-mlv2/bin/pip install ziglang pyelftools
  - the SMOD v2 linker script + packer from the local bionz-x-research tree.

Output: ./build/OpenGateProbe.mod (NOT copied into the Downloads mods archive — copy it
into an MLV2 pack yourself once it passes the selftest + /proc-topology gate).

Run:  python3 -I build_open_gate_probe.py --python ~/.venv-mlv2/bin/python
"""
import argparse, json, os, pathlib, shutil, subprocess, sys

HERE = pathlib.Path(__file__).resolve().parent
OUT_DIR = HERE / "build"

# Local SMOD v2 toolchain (user's own research tree). Override with --bionz if needed.
DEFAULT_BIONZ = pathlib.Path(os.path.expanduser("~/bionz-x-research"))

BAD_RELOCS = {2, 24, 25, 26, 27, 21, 22, 38}  # ABS32/GOTOFF32/GOTPC/GOT32/PLT32/GLOB_DAT/JUMP_SLOT/TARGET1


def run(cmd, cwd=None):
    print("+", " ".join(str(c) for c in cmd))
    r = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True)
    if r.returncode != 0:
        sys.stdout.write(r.stdout); sys.stderr.write(r.stderr); sys.exit(r.returncode)
    return r.stdout


def check_relocs(obj_path, py):
    # use pyelftools from the build interpreter
    code = (
        "import sys;from elftools.elf.elffile import ELFFile;"
        "bad={2,24,25,26,27,21,22,38};f=open(sys.argv[1],'rb');e=ELFFile(f);"
        "viol=[r['r_info_type'] for s in e.iter_sections() if s['sh_type']=='SHT_REL' "
        "for r in s.iter_relocations() if r['r_info_type'] in bad];"
        "secs={s.name:s.data_size for s in e.iter_sections()};"
        "empty={n:secs.get(n,0) for n in ('.bss','.data')};"
        "sys.exit('FORBIDDEN RELOCS %r'%viol if viol else "
        "('NONEMPTY .bss/.data %r'%empty if any(empty.values()) else 0))"
    )
    run([py, "-I", "-c", code, str(obj_path)])
    print(f"  Relocs OK (0 forbidden); .bss/.data empty: {obj_path.name}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--python", default=os.environ.get("OPENGATE_PY", sys.executable),
                    help="interpreter with ziglang + pyelftools")
    ap.add_argument("--bionz", type=pathlib.Path, default=DEFAULT_BIONZ)
    args = ap.parse_args()

    py = os.path.abspath(args.python)  # absolute but keep venv symlink (resolve() would point at system python)
    bionz = args.bionz.resolve()
    mod_ld = bionz / "tools/native_camera/mlv2/mod_v2.ld"
    for p in (mod_ld, bionz / "tools/research/pack_mod_v2.py"):
        if not p.exists():
            sys.exit(f"missing toolchain file: {p}  (pass --bionz)")

    if OUT_DIR.exists():
        shutil.rmtree(OUT_DIR)
    OUT_DIR.mkdir(parents=True)

    cc = [py, "-m", "ziglang", "cc",
          "-target", "thumb-linux-gnueabi",
          "-mthumb", "-mcpu=cortex_a5", "-mfloat-abi=softfp", "-mfpu=vfpv4-d16",
          "-Os", "-ffreestanding", "-fno-builtin", "-nostdlib",
          "-fno-stack-protector", "-fomit-frame-pointer",
          "-Wall", "-Wextra", "-Werror", "-fpie", "-fvisibility=hidden",
          "-fno-vectorize", "-fno-slp-vectorize",
          f"-I{HERE}"]

    obj = OUT_DIR / "open_gate_probe.o"
    elf = OUT_DIR / "open_gate_probe.elf"
    mod = OUT_DIR / "OpenGateProbe.mod"

    run(cc + ["-c", str(HERE / "open_gate_probe.c"), "-o", str(obj)])
    check_relocs(obj, py)

    run([py, "-m", "ziglang", "ld.lld", "--build-id=none", "-T", str(mod_ld),
         str(obj), "-o", str(elf)])
    check_relocs(elf, py)

    out = run([py, "-m", "tools.research.pack_mod_v2",
               "--elf", str(elf), "--name", "Open Gate Probe",
               "--on", "open_gate_life", "--off", "open_gate_life",
               "--bss", "0", "--out", str(mod)], cwd=bionz)
    meta = json.loads(out)
    print(json.dumps(meta, indent=2))
    assert meta.get("hooks", 0) == 0, f"expected 0 hooks, got {meta}"
    print(f"\nBuilt {mod} ({mod.stat().st_size} B)")
    print("NOTE: do not stage into a camera pack until the unicorn selftest + "
          "/proc topology check pass (see open_gate_probe.c header).")


if __name__ == "__main__":
    main()
