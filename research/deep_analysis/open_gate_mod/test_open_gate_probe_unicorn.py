#!/usr/bin/env python3
"""Unicorn ARMv7 verification of OpenGateProbe.mod against real ILCE-7M3 4.04 binaries.

Stage A (18 av-cam .rodata words via /dev/mem) is fully emulated like the Pro422 test.
Stage B (the 1 libmpr.so .text word, in-process) is emulated with a fake /proc/self/maps
and a mapped libmpr page, exercising both the patched and the not-mapped paths.

Run (needs unicorn + the built mod):
    .venv/bin/pip install unicorn
    .venv/bin/python3 -I test_open_gate_probe_unicorn.py \
        [av-cam.bin] [libmpr.so]
Defaults point at the local firmware extraction.
"""
import os, pathlib, struct, sys
from unicorn import Uc, UC_ARCH_ARM, UC_MODE_ARM, UC_HOOK_INTR
from unicorn.arm_const import (
    UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R4, UC_ARM_REG_R5,
    UC_ARM_REG_R7, UC_ARM_REG_SP, UC_ARM_REG_LR,
)

HERE = pathlib.Path(__file__).resolve().parent
MOD_PATH = HERE / "build" / "OpenGateProbe.mod"
AVCAM_PATH = pathlib.Path(sys.argv[1] if len(sys.argv) > 1 else
    "/home/brennan/a7iii/fw_unpacked/firmware.tar_unpacked/0700_part_image/dev/nflasha3_unpacked/av-cam.bin")
LIBMPR_PATH = pathlib.Path(sys.argv[2] if len(sys.argv) > 2 else
    "/home/brennan/a7iii/nflasha15_ext/lib/libmpr.so")

PHYS_DELTA = 0x60000000
AVCAM_PHYS = 0x035C6000
G3C_PHYS = 0x6433CCAC - PHYS_DELTA
FORBIDDEN_PA = {0x6433CCAC - PHYS_DELTA, 0x635D6106 - PHYS_DELTA,
                0x63957D66 - PHYS_DELTA, 0x63957FE2 - PHYS_DELTA}

MOD_BASE = 0x0C850000
STACK_TOP = 0x50400000
RET_SENTINEL = 0x50500000

LIBMPR_OFF = 0x85D630
LIBMPR_STOCK = bytes.fromhex("0b601b3b")   # 0x3b1b600b
LIBMPR_TARGET = bytes.fromhex("0b601a3b")  # 0x3b1a600b
LIBMPR_BASE = 0xB6000000

CC = "c00c7008"  # create_ch target (W 3264, H 2160)
CF = "000f7008"  # create_ch stock
# 18 av-cam blocks (va, stock, target), in the exact order of BLK[] in the .c
EXPECTED_BLOCKS = [
    (0x63e38fb8, CF, CC), (0x63e38fe0, CF, CC), (0x63e39008, CF, CC),
    (0x63e39030, CF, CC), (0x63e39058, CF, CC), (0x63e39080, CF, CC),
    (0x63e34ee8, "50460008", "1e000008"), (0x63e34f4c, "50460008", "1e000008"),
    (0x63e34fb0, "40380008", "18000008"), (0x63e35014, "40380008", "18000008"),
    (0x63e35078, "40380008", "18000008"), (0x63e350dc, "40380008", "18000008"),
    (0x63e34f28, "08000000", "00000000"), (0x63e34f8c, "08000000", "00000000"),
    (0x63e34ff0, "08000000", "00000000"), (0x63e35054, "08000000", "00000000"),
    (0x63e350b8, "08000000", "00000000"), (0x63e3511c, "08000000", "00000000"),
]
N = len(EXPECTED_BLOCKS)                       # 18
FULL_MASK = (1 << N) - 1                        # 0x3ffff


def load_mod(path):
    raw = path.read_bytes()
    magic, ver, _flags, _name, code_sz, _fnv, _bss, on_off, off_off, hooks = \
        struct.unpack_from("<III32sIIIIII", raw, 0)
    assert magic == 0x444F4D53 and ver == 2 and hooks == 0, "bad SMOD v2 header"
    return raw[68:68 + code_sz], on_off, off_off


def build_maps(with_libmpr):
    lines = [
        "00008000-01000000 r-xp 00000000 00:0c 10  /nflasha15_ext/bin/im.elf",
        "b6e00000-b6e10000 rw-p 00000000 00:00 0 ",
    ]
    if with_libmpr:
        end = LIBMPR_BASE + 0xC00000
        lines.append(f"{LIBMPR_BASE:08x}-{end:08x} r-xp 00000000 00:0c 42  "
                     "/nflasha15_ext/lib/libmpr.so")
    return ("\n".join(lines) + "\n").encode()


def run_life(code, entry_off, on_arg, mem_img, *, libmpr=None,
             fail_open=False, fail_write_num=None):
    mu = Uc(UC_ARCH_ARM, UC_MODE_ARM)
    mu.mem_map(MOD_BASE, 0x10000)
    mu.mem_write(MOD_BASE, code)
    mu.mem_map(STACK_TOP - 0x10000, 0x10000)
    mu.mem_map(RET_SENTINEL, 0x1000)

    maps_bytes = build_maps(libmpr is not None)
    maps_off = [0]
    vaddr = None
    if libmpr is not None:
        vaddr = libmpr["base"] + LIBMPR_OFF
        page = vaddr & ~0xFFF
        mu.mem_map(page, 0x1000)
        mu.mem_write(vaddr, bytes(libmpr["word"]))

    logs, writes, wcount = [], [], [0]

    def read_cstr(addr):
        out = bytearray()
        while (b := mu.mem_read(addr, 1)[0]) != 0:
            out.append(b); addr += 1
        return out.decode("ascii", "replace")

    def hook_intr(uc, intno, _ud):
        assert intno == 2
        nr = uc.reg_read(UC_ARM_REG_R7)
        r0, r1, r2 = (uc.reg_read(r) for r in (UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2))
        r4, r5 = uc.reg_read(UC_ARM_REG_R4), uc.reg_read(UC_ARM_REG_R5)
        if nr == 5:  # open
            path = read_cstr(r0)
            if path == "/dev/mem":
                uc.reg_write(UC_ARM_REG_R0, (-13 & 0xFFFFFFFF) if fail_open else 10)
            elif path == "/tmp_bt/mods/open_gate_probe.log":
                uc.reg_write(UC_ARM_REG_R0, 11)
            elif path == "/proc/self/maps":
                maps_off[0] = 0
                uc.reg_write(UC_ARM_REG_R0, 12)
            else:
                raise AssertionError(f"unexpected open: {path}")
        elif nr == 6:  # close
            uc.reg_write(UC_ARM_REG_R0, 0)
        elif nr == 3:  # read (only /proc/self/maps)
            assert r0 == 12, f"unexpected read fd={r0}"
            chunk = maps_bytes[maps_off[0]:maps_off[0] + r2]
            mu.mem_write(r1, chunk); maps_off[0] += len(chunk)
            uc.reg_write(UC_ARM_REG_R0, len(chunk))
        elif nr == 4:  # write (log)
            assert r0 == 11, f"unexpected write fd={r0}"
            logs.append(bytes(uc.mem_read(r1, r2)).decode("ascii"))
            uc.reg_write(UC_ARM_REG_R0, r2)
        elif nr == 20:  # getpid
            uc.reg_write(UC_ARM_REG_R0, 1234)
        elif nr == 125:  # mprotect
            uc.reg_write(UC_ARM_REG_R0, 0)
        elif nr == 0xF0002:  # cacheflush
            uc.reg_write(UC_ARM_REG_R0, 0)
        elif nr == 180:  # pread64
            assert r0 == 10 and r5 == 0
            off = r4 - AVCAM_PHYS
            assert 0 <= off and off + r2 <= len(mem_img), f"pread OOB {r4:#x}"
            mu.mem_write(r1, bytes(mem_img[off:off + r2]))
            uc.reg_write(UC_ARM_REG_R0, r2)
        elif nr == 181:  # pwrite64
            assert r0 == 10 and r5 == 0
            pa = r4
            for bpa in range(pa, pa + r2):
                assert bpa not in FORBIDDEN_PA, f"FORBIDDEN WRITE {bpa:#x}"
            wcount[0] += 1
            if fail_write_num is not None and wcount[0] == fail_write_num:
                uc.reg_write(UC_ARM_REG_R0, (-5 & 0xFFFFFFFF)); return
            off = pa - AVCAM_PHYS
            val = bytes(mu.mem_read(r1, r2))
            mem_img[off:off + r2] = val
            writes.append((pa, val))
            uc.reg_write(UC_ARM_REG_R0, r2)
        else:
            raise AssertionError(f"unexpected syscall {nr}")

    mu.hook_add(UC_HOOK_INTR, hook_intr)
    mu.reg_write(UC_ARM_REG_SP, STACK_TOP - 0x100)
    mu.reg_write(UC_ARM_REG_LR, RET_SENTINEL | 1)
    mu.reg_write(UC_ARM_REG_R0, 0)
    mu.reg_write(UC_ARM_REG_R1, on_arg)
    mu.emu_start(MOD_BASE + entry_off, RET_SENTINEL)

    if vaddr is not None:
        libmpr["word"][:] = bytes(mu.mem_read(vaddr, 4))
    ret = mu.reg_read(UC_ARM_REG_R0)
    if ret >= 0x80000000:
        ret -= 0x100000000
    return ret, "".join(logs), writes


def lm(word=LIBMPR_STOCK):
    return {"base": LIBMPR_BASE, "word": bytearray(word)}


def main():
    code, on_off, off_off = load_mod(MOD_PATH)
    orig = AVCAM_PATH.read_bytes()
    libmpr_file = LIBMPR_PATH.read_bytes()
    assert orig[G3C_PHYS - AVCAM_PHYS] == 0x00, "G+0x3c not 0 in stock av-cam.bin"

    # 1. stock match (av-cam 18 blocks + libmpr word) vs real binaries
    for va, stk, _t in EXPECTED_BLOCKS:
        off = (va - PHYS_DELTA) - AVCAM_PHYS
        assert orig[off:off + len(stk) // 2] == bytes.fromhex(stk), f"stock mismatch {va:#x}"
    assert libmpr_file[LIBMPR_OFF:LIBMPR_OFF + 4] == LIBMPR_STOCK, "libmpr stock mismatch"
    print("[PASS] 1. 18 av-cam blocks + libmpr word match real 4.04 binaries")

    def expected_on(base):
        e = bytearray(base)
        for va, _s, t in EXPECTED_BLOCKS:
            off = (va - PHYS_DELTA) - AVCAM_PHYS
            e[off:off + len(t) // 2] = bytes.fromhex(t)
        return e

    # 2. ON: 18 av-cam writes + libmpr patched
    img = bytearray(orig); L = lm()
    ret, log, writes = run_life(code, on_off, 1, img, libmpr=L)
    assert ret == 0 and "og_avcam_on 00000012" in log and len(writes) == N, (ret, log)
    assert "og_pre_on 00000000" in log and "og_libmpr_on" in log, log
    assert img == expected_on(orig), "av-cam image wrong after ON"
    assert bytes(L["word"]) == LIBMPR_TARGET, "libmpr not patched"
    print("[PASS] 2. ON writes 18 av-cam words + patches libmpr, zero stray changes")

    # 3. ON idempotent
    ret, log, writes = run_life(code, on_off, 1, img, libmpr=L)
    assert ret == 0 and len(writes) == 0 and f"og_pre_on {FULL_MASK:08x}" in log, (ret, log)
    assert bytes(L["word"]) == LIBMPR_TARGET
    print(f"[PASS] 3. Second ON idempotent (0 writes), pre-mask {FULL_MASK:08x}")

    # 4. OFF restores av-cam + libmpr exactly
    ret, log, writes = run_life(code, off_off, 0, img, libmpr=L)
    assert ret == 0 and "og_avcam_off 00000012" in log and len(writes) == N, (ret, log)
    assert img == orig and bytes(L["word"]) == LIBMPR_STOCK, "OFF did not restore stock"
    print("[PASS] 4. OFF restores av-cam + libmpr byte-identical stock")

    # 5. second OFF idempotent
    ret, log, writes = run_life(code, off_off, 0, img, libmpr=L)
    assert ret == 0 and len(writes) == 0 and "og_pre_off 00000000" in log
    print("[PASS] 5. Second OFF idempotent (0 writes)")

    # 6. G+0x3c != 0 refuses ON, allows OFF
    img_g = bytearray(orig); img_g[G3C_PHYS - AVCAM_PHYS] = 0x01
    ret, log, w = run_life(code, on_off, 1, img_g, libmpr=lm())
    assert ret == -4 and "g3c_nonzero 00000001" in log and len(w) == 0
    ret, _, w = run_life(code, off_off, 0, img_g, libmpr=lm())
    assert ret == 0 and len(w) == 0
    print("[PASS] 6. G+0x3c != 0 refuses ON, allows OFF")

    # 7. bad LIRO
    img_bad = bytearray(orig); img_bad[4] ^= 0xFF
    ret, log, w = run_life(code, on_off, 1, img_bad, libmpr=lm())
    assert ret == -2 and "liro_bad" in log and len(w) == 0
    print("[PASS] 7. Bad LIRO header refused")

    # 8. unexpected block byte
    img_u = bytearray(orig); img_u[(0x63e38fb8 - PHYS_DELTA) - AVCAM_PHYS] = 0x99
    ret, log, w = run_life(code, on_off, 1, img_u, libmpr=lm())
    assert ret == -6 and "unexpected_blk 63e38fb8" in log and len(w) == 0
    print("[PASS] 8. Unexpected block byte refused")

    # 9. /dev/mem open error
    ret, log, w = run_life(code, on_off, 1, bytearray(orig), libmpr=lm(), fail_open=True)
    assert ret == -1 and "open_err" in log and len(w) == 0
    print("[PASS] 9. /dev/mem open error handled")

    # 10. rollback on partial write (fail write #10 -> block idx 9)
    img_rb = bytearray(orig)
    ret, log, w = run_life(code, on_off, 1, img_rb, libmpr=lm(), fail_write_num=10)
    assert ret == -7 and "write_fail_rb 00000009" in log and img_rb == orig, (ret, log)
    print("[PASS] 10. Partial write failure rolls back av-cam cleanly")

    # 11. Stage B: libmpr not mapped here -> safe sentinel (av-cam applied, libmpr deferred)
    img2 = bytearray(orig)
    ret, log, w = run_life(code, on_off, 1, img2, libmpr=None)
    assert ret == 1 and "libmpr_not_in_self" in log and "og_libmpr_on" not in log
    assert img2 == expected_on(orig), "av-cam should still apply in deferred case"
    print("[PASS] 11. libmpr not in process -> sentinel +1, av-cam applied, no blind write")

    # 12. Stage B: libmpr word neither stock nor target -> refuse
    ret, log, w = run_life(code, on_off, 1, bytearray(orig), libmpr=lm(b"\xde\xad\xbe\xef"))
    assert ret == -9 and "libmpr_unexpected" in log, (ret, log)
    print("[PASS] 12. libmpr unexpected bytes refused (ret -9)")

    print("\nALL 12 UNICORN CHECKS PASSED!")


if __name__ == "__main__":
    main()
