#!/usr/bin/env python3
"""Comprehensive Unicorn ARMv7 verification of Pro422Bitrate.mod against real ILCE-7M3 4.04 av-cam.bin."""
import pathlib
import struct
import sys
from unicorn import Uc, UC_ARCH_ARM, UC_MODE_ARM, UC_MODE_THUMB, UC_HOOK_INTR
from unicorn.arm_const import (
    UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3,
    UC_ARM_REG_R4, UC_ARM_REG_R5, UC_ARM_REG_R7, UC_ARM_REG_SP, UC_ARM_REG_LR,
)

HERE = pathlib.Path(__file__).resolve().parent
MOD_PATH = HERE.parents[1] / "components" / "Pro422Bitrate.mod"
AVCAM_PATH = pathlib.Path("/Users/lovewaveph/Movies/Sony-A7III-10bit-Research/emulator/a7m3_inputs/av-cam.bin")

PHYS_DELTA = 0x60000000
AVCAM_PHYS = 0x035C6000
G3C_PHYS = 0x6433CCAC - PHYS_DELTA
FORBIDDEN_PA = {
    0x6433CCAC - PHYS_DELTA,
    0x635D6106 - PHYS_DELTA,
    0x63957D66 - PHYS_DELTA,
    0x63957FE2 - PHYS_DELTA,
}

MOD_BASE = 0x0C850000
STACK_TOP = 0x50400000
RET_SENTINEL = 0x50500000

EXPECTED_BLOCKS = [
    # 4K 24p 100M -> 150M 4:2:2
    (0x63e34209, bytes.fromhex("643301000507"), bytes.fromhex("7a3302010406")),
    (0x63e3421c, bytes.fromhex("68201700"),     bytes.fromhex("46c32300")),
    (0x63e34220, bytes.fromhex("07"),           bytes.fromhex("08")),
    (0x63e34228, bytes.fromhex("05"),           bytes.fromhex("06")),
    (0x63e38a94, bytes.fromhex("000101030507"), bytes.fromhex("010201030406")),
    # 4K 30p 100M -> 150M 4:2:2
    (0x63e34079, bytes.fromhex("643301000507"), bytes.fromhex("7a3302010406")),
    (0x63e3408c, bytes.fromhex("68201700"),     bytes.fromhex("46c32300")),
    (0x63e34090, bytes.fromhex("07"),           bytes.fromhex("08")),
    (0x63e34098, bytes.fromhex("05"),           bytes.fromhex("06")),
    (0x63e389f4, bytes.fromhex("000101030507"), bytes.fromhex("010201030406")),
    # HD 24p 50M -> 194M 4:2:2
    (0x63e345f1, bytes.fromhex("642901000507"), bytes.fromhex("7a2902010406")),
    (0x63e34604, bytes.fromhex("c1eb0b00"),     bytes.fromhex("d1402e00")),
    (0x63e34608, bytes.fromhex("06"),           bytes.fromhex("08")),
    (0x63e34610, bytes.fromhex("04"),           bytes.fromhex("06")),
    (0x63e38c24, bytes.fromhex("000101030507"), bytes.fromhex("010201030406")),
    # HD 30p 50M -> 194M 4:2:2
    (0x63e34529, bytes.fromhex("642901000507"), bytes.fromhex("7a2902010406")),
    (0x63e3453c, bytes.fromhex("c1eb0b00"),     bytes.fromhex("d1402e00")),
    (0x63e34540, bytes.fromhex("06"),           bytes.fromhex("08")),
    (0x63e34548, bytes.fromhex("04"),           bytes.fromhex("06")),
    (0x63e38bd4, bytes.fromhex("000101030507"), bytes.fromhex("010201030406")),
    # HD 60p 50M -> 194M 4:2:2
    (0x63e34461, bytes.fromhex("642a01000507"), bytes.fromhex("7a2a02010406")),
    (0x63e34474, bytes.fromhex("c1eb0b00"),     bytes.fromhex("d1402e00")),
    (0x63e34478, bytes.fromhex("06"),           bytes.fromhex("08")),
    (0x63e34480, bytes.fromhex("04"),           bytes.fromhex("06")),
    (0x63e38b84, bytes.fromhex("000101030507"), bytes.fromhex("010201030406")),
    # HD 120p 100M -> 200M 4:2:2
    (0x63e342d1, bytes.fromhex("643301000107"), bytes.fromhex("7a3302010006")),
    (0x63e342e4, bytes.fromhex("68201700"),     bytes.fromhex("08af2f00")),
    (0x63e342e8, bytes.fromhex("07"),           bytes.fromhex("08")),
    (0x63e342f0, bytes.fromhex("05"),           bytes.fromhex("06")),
    (0x63e38ae4, bytes.fromhex("000101020107"), bytes.fromhex("010201020006")),
]


def load_mod(path: pathlib.Path):
    raw = path.read_bytes()
    magic, ver, flags, name_b, code_sz, fnv, bss_sz, on_off, off_off, hook_cnt = struct.unpack_from(
        "<III32sIIIIII", raw, 0
    )
    assert magic == 0x444F4D53 and ver == 2 and hook_cnt == 0
    code = raw[68 : 68 + code_sz]
    return code, on_off, off_off


def run_life(code, entry_off, on_arg, mem_img: bytearray, *, fail_open=False, fail_write_num=None):
    mu = Uc(UC_ARCH_ARM, UC_MODE_ARM)
    mu.mem_map(MOD_BASE, 0x10000)
    mu.mem_write(MOD_BASE, code)
    mu.mem_map(STACK_TOP - 0x10000, 0x10000)
    mu.mem_map(RET_SENTINEL, 0x1000)

    logs = []
    writes = []
    write_count = [0]

    def read_cstr(addr):
        out = bytearray()
        while True:
            b = mu.mem_read(addr, 1)[0]
            if b == 0:
                break
            out.append(b)
            addr += 1
        return out.decode("ascii", errors="replace")

    def hook_intr(uc, intno, user_data):
        assert intno == 2, f"Unexpected interrupt {intno}"
        nr = uc.reg_read(UC_ARM_REG_R7)
        r0 = uc.reg_read(UC_ARM_REG_R0)
        r1 = uc.reg_read(UC_ARM_REG_R1)
        r2 = uc.reg_read(UC_ARM_REG_R2)
        r4 = uc.reg_read(UC_ARM_REG_R4)
        r5 = uc.reg_read(UC_ARM_REG_R5)
        if nr == 5:  # open
            path = read_cstr(r0)
            if path == "/dev/mem":
                uc.reg_write(UC_ARM_REG_R0, (-13 & 0xFFFFFFFF) if fail_open else 10)
            elif path == "/tmp_bt/mods/pro_422_bitrate.log":
                uc.reg_write(UC_ARM_REG_R0, 11)
            else:
                raise AssertionError(f"Unexpected open path: {path}")
        elif nr == 6:  # close
            uc.reg_write(UC_ARM_REG_R0, 0)
        elif nr == 4:  # write
            if r0 == 11:
                logs.append(bytes(uc.mem_read(r1, r2)).decode("ascii"))
                uc.reg_write(UC_ARM_REG_R0, r2)
            else:
                raise AssertionError(f"Unexpected write fd={r0}")
        elif nr == 180:  # pread64
            assert r0 == 10 and r5 == 0
            pa = r4
            off = pa - AVCAM_PHYS
            assert 0 <= off and off + r2 <= len(mem_img), f"pread OOB pa={pa:#x}"
            uc.mem_write(r1, bytes(mem_img[off : off + r2]))
            uc.reg_write(UC_ARM_REG_R0, r2)
        elif nr == 181:  # pwrite64
            assert r0 == 10 and r5 == 0
            pa = r4
            for bpa in range(pa, pa + r2):
                assert bpa not in FORBIDDEN_PA, f"FORBIDDEN WRITE at PA {bpa:#x}!"
            write_count[0] += 1
            if fail_write_num is not None and write_count[0] == fail_write_num:
                uc.reg_write(UC_ARM_REG_R0, (-5 & 0xFFFFFFFF))
                return
            off = pa - AVCAM_PHYS
            assert 0 <= off and off + r2 <= len(mem_img), f"pwrite OOB pa={pa:#x}"
            val = bytes(uc.mem_read(r1, r2))
            mem_img[off : off + r2] = val
            writes.append((pa, val))
            uc.reg_write(UC_ARM_REG_R0, r2)
        else:
            raise AssertionError(f"Unexpected syscall {nr}")

    mu.hook_add(UC_HOOK_INTR, hook_intr)
    mu.reg_write(UC_ARM_REG_SP, STACK_TOP - 0x100)
    mu.reg_write(UC_ARM_REG_LR, RET_SENTINEL | 1)
    mu.reg_write(UC_ARM_REG_R0, 0)
    mu.reg_write(UC_ARM_REG_R1, on_arg)

    mu.emu_start(MOD_BASE + entry_off, RET_SENTINEL)
    ret = mu.reg_read(UC_ARM_REG_R0)
    if ret >= 0x80000000:
        ret -= 0x100000000
    return ret, "".join(logs), writes


def main():
    code, on_off, off_off = load_mod(MOD_PATH)
    orig = AVCAM_PATH.read_bytes()
    assert len(orig) > (G3C_PHYS - AVCAM_PHYS)
    assert orig[G3C_PHYS - AVCAM_PHYS] == 0x00, "G+0x3c is not 0 in stock av-cam.bin"

    # 1. Verify all 30 stock bytes match real 4.04 av-cam.bin
    for va, stk, _tgt in EXPECTED_BLOCKS:
        off = (va - PHYS_DELTA) - AVCAM_PHYS
        assert orig[off : off + len(stk)] == stk, f"Stock mismatch at {va:#x}"
    print("[PASS] 1. All 30 blocks match real 4.04 av-cam.bin stock bytes")

    # 2. ON writes exact 30 blocks (108 bytes), nothing else
    img = bytearray(orig)
    ret, log, writes = run_life(code, on_off, 1, img)
    assert ret == 0 and "p422_on 0000001e" in log, f"ON failed: ret={ret}, log={log!r}"
    assert "p422_pre_on 00000000" in log and log.index("p422_pre_on") < log.index("p422_on "), log
    assert len(writes) == 30
    expected_img = bytearray(orig)
    for va, _stk, tgt in EXPECTED_BLOCKS:
        off = (va - PHYS_DELTA) - AVCAM_PHYS
        expected_img[off : off + len(tgt)] = tgt
    assert img == expected_img, "Patched image differs from expected!"
    print("[PASS] 2. ON patches exact 30 blocks (108 B), zero unintended changes")

    # 3. ON again is idempotent (0 writes)
    ret, log, writes = run_life(code, on_off, 1, img)
    assert ret == 0 and "p422_on 00000000" in log and len(writes) == 0
    assert "p422_pre_on 3fffffff" in log, log  # = what a surviving warm OFF/ON would report
    print("[PASS] 3. Second ON is idempotent (0 writes), pre-state 3fffffff")

    # 4. OFF restores byte-identical stock
    ret, log, writes = run_life(code, off_off, 0, img)
    assert ret == 0 and "p422_off 0000001e" in log and len(writes) == 30
    assert "p422_pre_off 3fffffff" in log, log
    assert img == orig, "OFF did not restore exact stock image!"
    print("[PASS] 4. OFF restores byte-for-byte identical 4.04 stock")

    # 5. Second OFF is idempotent (0 writes)
    ret, log, writes = run_life(code, off_off, 0, img)
    assert ret == 0 and "p422_off 00000000" in log and len(writes) == 0
    assert "p422_pre_off 00000000" in log, log
    print("[PASS] 5. Second OFF is idempotent (0 writes), pre-state 00000000")

    # 6. Refusal on G+0x3c != 0 (ON refused; OFF still allowed)
    img_g = bytearray(orig)
    img_g[G3C_PHYS - AVCAM_PHYS] = 0x01
    ret, log, writes = run_life(code, on_off, 1, img_g)
    assert ret == -4 and "g3c_nonzero 00000001" in log and len(writes) == 0
    ret, log, writes = run_life(code, off_off, 0, img_g)
    assert ret == 0 and len(writes) == 0
    assert "p422_pre" not in run_life(code, on_off, 1, img_g)[1]  # refused before the block scan: no state line
    print("[PASS] 6. G+0x3c != 0 refuses ON (0 writes) and allows OFF")

    # 7. Refusal on bad LIRO header
    img_bad = bytearray(orig)
    img_bad[4] ^= 0xFF
    ret, log, writes = run_life(code, on_off, 1, img_bad)
    assert ret == -2 and "liro_bad" in log and len(writes) == 0
    print("[PASS] 7. Bad LIRO header refused (0 writes)")

    # 8. Refusal on unexpected block byte
    img_u = bytearray(orig)
    img_u[(0x63e34079 - PHYS_DELTA) - AVCAM_PHYS] = 0x99
    ret, log, writes = run_life(code, on_off, 1, img_u)
    assert ret == -6 and "unexpected_blk 63e34079" in log and len(writes) == 0
    print("[PASS] 8. Unexpected block byte refused (0 writes)")

    # 9. Refusal on /dev/mem open error
    ret, log, writes = run_life(code, on_off, 1, bytearray(orig), fail_open=True)
    assert ret == -1 and "open_err" in log and len(writes) == 0
    print("[PASS] 9. /dev/mem open error handled cleanly")

    # 10. Rollback on partial write failure (fail on write #13)
    img_rb = bytearray(orig)
    ret, log, writes = run_life(code, on_off, 1, img_rb, fail_write_num=13)
    assert ret == -7 and "write_fail_rb 0000000c" in log
    assert img_rb == orig, "Rollback did not restore exact stock image!"
    print("[PASS] 10. Partial write failure rolls back all 12 prior blocks cleanly")

    # 11. Read-only pre-state on a half-patched image (blocks 0..9 target): mask 000003ff, only those reported,
    #     the check itself writes nothing (ON then fills the other 20).
    img_h = bytearray(orig)
    for va, _stk, tgt in EXPECTED_BLOCKS[:10]:
        off = (va - PHYS_DELTA) - AVCAM_PHYS
        img_h[off : off + len(tgt)] = tgt
    ret, log, writes = run_life(code, on_off, 1, img_h)
    assert ret == 0 and "p422_pre_on 000003ff" in log and "p422_on 00000014" in log and len(writes) == 20, log
    print("[PASS] 11. Pre-state mask reports a half-patched table (000003ff), then ON writes the other 20")

    print("\nALL 11 UNICORN CHECKS PASSED!")


if __name__ == "__main__":
    main()
