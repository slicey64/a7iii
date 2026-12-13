#!/usr/bin/env python3
"""Unicorn verification of Run-1 OpenGateProbe.mod against real ILCE-7M3 4.04 binaries.

Stage A patches the 12 config_start_param_avc alignment words via /dev/mem and
leaves create_ch rows 37..42 stock. Stage B patches four libmpr.so words through
the process's r-x maps, with all-site precheck, page permissions, cacheflush,
readback, and rollback emulated.
"""
import pathlib
import struct
import sys

from unicorn import Uc, UC_ARCH_ARM, UC_MODE_ARM, UC_HOOK_INTR, UC_HOOK_MEM_WRITE
from unicorn.arm_const import (
    UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R4,
    UC_ARM_REG_R5, UC_ARM_REG_R7, UC_ARM_REG_SP, UC_ARM_REG_LR,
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

LIBMPR_BASE = 0xB6000000
LIBMPR_SIZE = 0x00C00000
LIBMPR_MAP_PATH = "/" + "x" * 300 + "/libmpr.so"
LIBMPR_SITES = [
    (0x35EA60, bytes.fromhex("5b4607f1"), bytes.fromhex("062307f1")),
    (0x35E64C, bytes.fromhex("04935b46"), bytes.fromhex("04930623")),
    (0x35E328, bytes.fromhex("04935b46"), bytes.fromhex("04930623")),
    (0x85D630, bytes.fromhex("0b601b3b"), bytes.fromhex("0b601a3b")),
]
LIBMPR_STOCK = tuple(site[1] for site in LIBMPR_SITES)
LIBMPR_TARGET = tuple(site[2] for site in LIBMPR_SITES)

# (VA, stock bytes, target bytes) in the exact order of BLK[] in the helper.
EXPECTED_BLOCKS = [
    (0x63E34EE8, bytes.fromhex("50460008"), bytes.fromhex("1e000008")),
    (0x63E34F4C, bytes.fromhex("50460008"), bytes.fromhex("1e000008")),
    (0x63E34FB0, bytes.fromhex("40380008"), bytes.fromhex("18000008")),
    (0x63E35014, bytes.fromhex("40380008"), bytes.fromhex("18000008")),
    (0x63E35078, bytes.fromhex("40380008"), bytes.fromhex("18000008")),
    (0x63E350DC, bytes.fromhex("40380008"), bytes.fromhex("18000008")),
    (0x63E34F28, bytes.fromhex("08000000"), bytes.fromhex("00000000")),
    (0x63E34F8C, bytes.fromhex("08000000"), bytes.fromhex("00000000")),
    (0x63E34FF0, bytes.fromhex("08000000"), bytes.fromhex("00000000")),
    (0x63E35054, bytes.fromhex("08000000"), bytes.fromhex("00000000")),
    (0x63E350B8, bytes.fromhex("08000000"), bytes.fromhex("00000000")),
    (0x63E3511C, bytes.fromhex("08000000"), bytes.fromhex("00000000")),
]
CREATE_CH = [0x63E38FB8, 0x63E38FE0, 0x63E39008,
             0x63E39030, 0x63E39058, 0x63E39080]
CREATE_CH_STOCK = bytes.fromhex("000f7008")
N_BLOCKS = len(EXPECTED_BLOCKS)
FULL_MASK = (1 << N_BLOCKS) - 1
LIBMPR_FULL_MASK = (1 << len(LIBMPR_SITES)) - 1

TRACE_DETOURS = [(0x85D574, 8), (0x35A48C, 8), (0x35EA08, 8), (0x35E5EC, 8)]


def load_mod(path):
    raw = path.read_bytes()
    magic, ver, _flags, _name, code_sz, _fnv, bss, on_off, off_off, hooks = \
        struct.unpack_from("<III32sIIIIII", raw, 0)
    assert magic == 0x444F4D53 and ver == 2 and hooks == 0 and bss == 0, "bad SMOD v2 header"
    assert 68 + code_sz <= len(raw), "truncated SMOD code"
    return raw[68:68 + code_sz], on_off, off_off


def assert_nonoverlap():
    for off, _stock, _target in LIBMPR_SITES:
        for detour, detour_len in TRACE_DETOURS:
            assert off + 4 <= detour or detour + detour_len <= off, (
                f"libmpr site [{off:#x},{off + 4:#x}) overlaps trace detour "
                f"[{detour:#x},{detour + detour_len:#x})")


def stock_libmpr_image():
    image = bytearray(LIBMPR_SIZE)
    for off, stock, _target in LIBMPR_SITES:
        image[off:off + 4] = stock
    return image


def lm():
    return {"base": LIBMPR_BASE, "image": stock_libmpr_image(),
            # Two disjoint RX mappings. Their pgoff values are nonzero and the
            # target offsets must be resolved from each mapping's own pgoff.
            "segments": [(0x35E000, 0x35F000), (0x85D000, 0x85E000)]}


def build_maps(libmpr, *, omit_segment=None):
    lines = [
        "00008000-01000000 r-xp 00000000 00:0c 10  /nflasha15_ext/bin/im.elf",
        "b6e00000-b6e10000 rw-p 00000000 00:00 0 ",
    ]
    if libmpr is not None:
        for pgoff, endoff in libmpr["segments"]:
            if (pgoff, endoff) == omit_segment:
                continue
            start = libmpr["base"] + pgoff
            end = libmpr["base"] + endoff
            lines.append(f"{start:08x}-{end:08x} r-xp {pgoff:08x} 00:0c 42  "
                         f"{LIBMPR_MAP_PATH}")
    return ("\n".join(lines) + "\n").encode()


def expected_avcam_on(base):
    e = bytearray(base)
    for va, _stock, target in EXPECTED_BLOCKS:
        off = (va - PHYS_DELTA) - AVCAM_PHYS
        e[off:off + 4] = target
    return e


def avcam_offset(va):
    return (va - PHYS_DELTA) - AVCAM_PHYS


def run_life(code, entry_off, on_arg, mem_img, *, libmpr=None,
             fail_open=False, fail_write_num=None, fail_mprotect_rwx_call=None,
             fail_cacheflush_call=None, corrupt_on_first_rx=None,
             omit_segment=None, corrupt_avcam_readback_write=None,
             g3c_after_nonzero=False):
    mu = Uc(UC_ARCH_ARM, UC_MODE_ARM)
    mu.mem_map(MOD_BASE, 0x10000)
    mu.mem_write(MOD_BASE, code)
    mu.mem_map(STACK_TOP - 0x10000, 0x10000)
    mu.mem_map(RET_SENTINEL, 0x1000)

    maps_bytes = build_maps(libmpr, omit_segment=omit_segment)
    maps_off = [0]
    if libmpr is not None:
        for pgoff, endoff in libmpr["segments"]:
            if (pgoff, endoff) == omit_segment:
                continue
            mu.mem_map(libmpr["base"] + pgoff, endoff - pgoff)
        for off, _stock, _target in LIBMPR_SITES:
            if any(pgoff <= off and off + 4 <= endoff
                   for pgoff, endoff in libmpr["segments"] if (pgoff, endoff) != omit_segment):
                mu.mem_write(libmpr["base"] + off, bytes(libmpr["image"][off:off + 4]))

    logs, avcam_writes, libmpr_writes = [], [], []
    mprotect_calls, cacheflush_calls = [], []
    wcount = [0]
    last_write_pa = [None]

    def read_cstr(addr):
        out = bytearray()
        while (b := mu.mem_read(addr, 1)[0]) != 0:
            out.append(b)
            addr += 1
        return out.decode("ascii", "replace")

    def hook_mem_write(_uc, _access, address, size, _value, _ud):
        if libmpr is None:
            return
        for off, _stock, _target in LIBMPR_SITES:
            va = libmpr["base"] + off
            if address < va + 4 and va < address + size:
                libmpr_writes.append((address, size))
                break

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
        elif nr == 3:  # read /proc/self/maps
            assert r0 == 12, f"unexpected read fd={r0}"
            chunk = maps_bytes[maps_off[0]:maps_off[0] + r2]
            mu.mem_write(r1, chunk)
            maps_off[0] += len(chunk)
            uc.reg_write(UC_ARM_REG_R0, len(chunk))
        elif nr == 4:  # log write
            assert r0 == 11, f"unexpected write fd={r0}"
            logs.append(bytes(uc.mem_read(r1, r2)).decode("ascii"))
            uc.reg_write(UC_ARM_REG_R0, r2)
        elif nr == 20:  # getpid
            uc.reg_write(UC_ARM_REG_R0, 1234)
        elif nr == 125:  # mprotect
            prot = r2
            mprotect_calls.append((r0, r1, prot))
            if prot == 7:
                rwx_num = sum(1 for _a, _n, p in mprotect_calls if p == 7)
                if fail_mprotect_rwx_call == rwx_num:
                    uc.reg_write(UC_ARM_REG_R0, (-5 & 0xFFFFFFFF))
                    return
            if prot == 5 and corrupt_on_first_rx is not None:
                rx_num = sum(1 for _a, _n, p in mprotect_calls if p == 5)
                if rx_num == 1:
                    off = corrupt_on_first_rx
                    mu.mem_write(libmpr["base"] + off, b"\xde\xad\xbe\xef")
            uc.reg_write(UC_ARM_REG_R0, 0)
        elif nr == 0xF0002:  # __ARM_NR_cacheflush
            cacheflush_calls.append((r0, r1))
            if fail_cacheflush_call == len(cacheflush_calls):
                uc.reg_write(UC_ARM_REG_R0, (-5 & 0xFFFFFFFF))
            else:
                uc.reg_write(UC_ARM_REG_R0, 0)
        elif nr == 180:  # pread64
            assert r0 == 10 and r5 == 0
            pa = r4
            off = pa - AVCAM_PHYS
            assert 0 <= off and off + r2 <= len(mem_img), f"pread OOB {pa:#x}"
            if g3c_after_nonzero and pa == G3C_PHYS and wcount[0] > 0:
                mu.mem_write(r1, b"\x01")
                uc.reg_write(UC_ARM_REG_R0, r2)
                return
            payload = bytearray(mem_img[off:off + r2])
            if (corrupt_avcam_readback_write == wcount[0]
                    and pa == last_write_pa[0] and r2 == 4):
                payload[0] ^= 0xFF
            mu.mem_write(r1, bytes(payload))
            uc.reg_write(UC_ARM_REG_R0, r2)
        elif nr == 181:  # pwrite64
            assert r0 == 10 and r5 == 0
            pa = r4
            for bpa in range(pa, pa + r2):
                assert bpa not in FORBIDDEN_PA, f"FORBIDDEN WRITE {bpa:#x}"
            wcount[0] += 1
            if fail_write_num is not None and wcount[0] == fail_write_num:
                uc.reg_write(UC_ARM_REG_R0, (-5 & 0xFFFFFFFF))
                return
            off = pa - AVCAM_PHYS
            val = bytes(mu.mem_read(r1, r2))
            mem_img[off:off + r2] = val
            avcam_writes.append((pa, val))
            last_write_pa[0] = pa
            uc.reg_write(UC_ARM_REG_R0, r2)
        else:
            raise AssertionError(f"unexpected syscall {nr:#x}")

    mu.hook_add(UC_HOOK_INTR, hook_intr)
    mu.hook_add(UC_HOOK_MEM_WRITE, hook_mem_write)
    mu.reg_write(UC_ARM_REG_SP, STACK_TOP - 0x100)
    mu.reg_write(UC_ARM_REG_LR, RET_SENTINEL | 1)
    mu.reg_write(UC_ARM_REG_R0, 0)
    mu.reg_write(UC_ARM_REG_R1, on_arg)
    mu.emu_start(MOD_BASE + entry_off, RET_SENTINEL)

    if libmpr is not None:
        for off, _stock, _target in LIBMPR_SITES:
            if any(pgoff <= off and off + 4 <= endoff
                   for pgoff, endoff in libmpr["segments"] if (pgoff, endoff) != omit_segment):
                libmpr["image"][off:off + 4] = bytes(mu.mem_read(libmpr["base"] + off, 4))
    ret = mu.reg_read(UC_ARM_REG_R0)
    if ret >= 0x80000000:
        ret -= 0x100000000
    return ret, "".join(logs), avcam_writes, libmpr_writes, mprotect_calls, cacheflush_calls


def stageb_words(libmpr):
    return tuple(bytes(libmpr["image"][off:off + 4]) for off, _s, _t in LIBMPR_SITES)


def main():
    assert_nonoverlap()
    code, on_off, off_off = load_mod(MOD_PATH)
    orig = AVCAM_PATH.read_bytes()
    libmpr_file = LIBMPR_PATH.read_bytes()
    assert len(libmpr_file) == 12_516_292, f"unexpected libmpr size {len(libmpr_file)}"
    assert orig[G3C_PHYS - AVCAM_PHYS] == 0x00, "G+0x3c not 0 in stock av-cam.bin"

    # 1. Match all Stage-A and Stage-B stock words to the extracted 4.04 files.
    for va, stock, _target in EXPECTED_BLOCKS:
        off = avcam_offset(va)
        assert orig[off:off + 4] == stock, f"av-cam stock mismatch {va:#x}"
    for off, stock, _target in LIBMPR_SITES:
        assert libmpr_file[off:off + 4] == stock, f"libmpr stock mismatch {off:#x}"
    print("[PASS] 1. All 12 Stage-A and 4 libmpr stock words match real 4.04 binaries")

    # 2. Exact Stage-A targets plus stock create_ch guard, and all four Stage-B writes.
    img = bytearray(orig)
    L = lm()
    ret, log, aw, lw, mp, cf = run_life(code, on_off, 1, img, libmpr=L)
    assert ret == 0 and "og_avcam_on 0000000c" in log and len(aw) == N_BLOCKS, (ret, log)
    assert "og_pre_on 00000000" in log and "og_libmpr_on 0000000f" in log, log
    assert img == expected_avcam_on(orig), "av-cam image wrong after ON"
    for va in CREATE_CH:
        off = avcam_offset(va)
        assert orig[off:off + 4] == CREATE_CH_STOCK
        assert img[off:off + 4] == CREATE_CH_STOCK, f"create_ch changed at {va:#x}"
    assert stageb_words(L) == LIBMPR_TARGET, "libmpr ON target words incorrect"
    assert len(lw) == 16, f"expected 16 scalar byte stores, got {len(lw)}"
    assert len([x for x in mp if x[2] == 7]) == 4
    assert len([x for x in mp if x[2] == 5]) == 4
    assert cf == [(LIBMPR_BASE + off, LIBMPR_BASE + off + 4) for off, _s, _t in LIBMPR_SITES]
    print("[PASS] 2. ON patches 12+4; six create_ch words stay stock; RWX/cacheflush/RX per site")

    # 3. Idempotent ON has full pre-mask and no av-cam or libmpr stores.
    ret, log, aw, lw, mp, cf = run_life(code, on_off, 1, img, libmpr=L)
    assert ret == 0 and len(aw) == 0 and len(lw) == 0 and not mp and not cf, (ret, log)
    assert f"og_pre_on {FULL_MASK:08x}" in log and "og_libmpr_on 00000000" in log
    assert f"og_pre_libmpr_on {LIBMPR_FULL_MASK:08x}" in log
    print("[PASS] 3. Second ON idempotent: pre-mask 00000fff, zero av-cam and libmpr writes")

    # 4. OFF returns all patched words to their exact stock bytes.
    ret, log, aw, lw, mp, cf = run_life(code, off_off, 0, img, libmpr=L)
    assert ret == 0 and "og_avcam_off 0000000c" in log and len(aw) == N_BLOCKS, (ret, log)
    assert img == orig and stageb_words(L) == LIBMPR_STOCK
    assert len(lw) == 16 and len(cf) == 4
    print("[PASS] 4. OFF restores all 12+4 words byte-identically")

    # 5. Second OFF is idempotent.
    ret, log, aw, lw, mp, cf = run_life(code, off_off, 0, img, libmpr=L)
    assert ret == 0 and not aw and not lw and not mp and not cf
    assert "og_pre_off 00000000" in log and "og_libmpr_off 00000000" in log
    print("[PASS] 5. Second OFF idempotent: zero av-cam and libmpr writes")

    # 6. G+0x3c guards ON and is never written; OFF remains allowed.
    img_g = bytearray(orig)
    img_g[G3C_PHYS - AVCAM_PHYS] = 0x01
    ret, log, aw, lw, _mp, _cf = run_life(code, on_off, 1, img_g, libmpr=lm())
    assert ret == -4 and "g3c_nonzero 00000001" in log and not aw and not lw
    ret, _log, aw, lw, _mp, _cf = run_life(code, off_off, 0, img_g, libmpr=lm())
    assert ret == 0 and not aw and not lw
    print("[PASS] 6. G+0x3c nonzero refuses ON and permits OFF")

    # 7. Bad LIRO is rejected before writes.
    img_bad = bytearray(orig)
    img_bad[4] ^= 0xFF
    ret, log, aw, lw, _mp, _cf = run_life(code, on_off, 1, img_bad, libmpr=lm())
    assert ret == -2 and "liro_bad" in log and not aw and not lw
    print("[PASS] 7. Bad LIRO header refused before writes")

    # 8. Unexpected Stage-A bytes are rejected before any av-cam write.
    img_u = bytearray(orig)
    img_u[avcam_offset(EXPECTED_BLOCKS[0][0])] = 0x99
    ret, log, aw, _lw, _mp, _cf = run_life(code, on_off, 1, img_u, libmpr=lm())
    assert ret == -6 and f"unexpected_blk {EXPECTED_BLOCKS[0][0]:08x}" in log and not aw
    print("[PASS] 8. Unexpected Stage-A word refused before writes")

    # 9. /dev/mem open failure is handled.
    ret, log, aw, _lw, _mp, _cf = run_life(code, on_off, 1, bytearray(orig), libmpr=lm(), fail_open=True)
    assert ret == -1 and "open_err" in log and not aw
    print("[PASS] 9. /dev/mem open failure handled")

    # 10. A partial Stage-A pwrite failure rolls all earlier Stage-A writes back.
    img_rb = bytearray(orig)
    ret, log, _aw, _lw, _mp, _cf = run_life(code, on_off, 1, img_rb, libmpr=lm(), fail_write_num=8)
    assert ret == -7 and "write_fail_rb 00000007" in log and img_rb == orig
    print("[PASS] 10. Partial Stage-A write failure fully rolls back")

    # 11. No libmpr mapping is a deferred Stage-B sentinel; Stage A still applies.
    img2 = bytearray(orig)
    ret, log, aw, lw, mp, cf = run_life(code, on_off, 1, img2, libmpr=None)
    assert ret == 1 and "libmpr_not_in_self 000004d2" in log
    assert "og_libmpr_on" not in log and img2 == expected_avcam_on(orig)
    assert len(aw) == N_BLOCKS and not lw and not mp and not cf
    print("[PASS] 11. Unmapped libmpr returns +1 after Stage A with no Stage-B write")

    # 12. Incomplete/split maps coverage refuses before dereferencing or writing.
    img3 = bytearray(orig)
    L3 = lm()
    ret, log, _aw, lw, mp, cf = run_life(code, on_off, 1, img3, libmpr=L3,
                                         omit_segment=L3["segments"][0])
    assert ret == -9 and "libmpr_maps_bad" in log and not lw and not mp and not cf
    print("[PASS] 12. Incomplete libmpr RX mapping refuses before Stage-B writes")

    # 13. Unexpected site #3 is found by the all-site precheck; sites #1/#2 stay stock.
    L4 = lm()
    bad_off = LIBMPR_SITES[2][0]
    L4["image"][bad_off:bad_off + 4] = b"\xde\xad\xbe\xef"
    img4 = bytearray(orig)
    ret, log, _aw, lw, mp, cf = run_life(code, on_off, 1, img4, libmpr=L4)
    assert ret == -9 and f"libmpr_unexpected {LIBMPR_BASE + bad_off:08x}" in log, (ret, log)
    assert not lw and not mp and not cf, "Stage-B precheck must precede every write/mprotect"
    assert stageb_words(L4)[:2] == LIBMPR_STOCK[:2], "site #1/#2 changed before site #3 refusal"
    print("[PASS] 13. Unexpected Stage-B site #3 refuses atomically; sites #1/#2 untouched")

    # 14. A readback mismatch after the first write restores that word with cacheflush/RX.
    L5 = lm()
    img5 = bytearray(orig)
    ret, log, _aw, lw, mp, cf = run_life(code, on_off, 1, img5, libmpr=L5,
                                          corrupt_on_first_rx=LIBMPR_SITES[0][0])
    assert ret == -9 and "libmpr_readback_fail" in log and "libmpr_rollback" in log
    assert stageb_words(L5) == LIBMPR_STOCK, "Stage-B readback failure did not restore stock"
    assert len(lw) == 8 and len(cf) == 2, (len(lw), cf)
    print("[PASS] 14. Stage-B readback failure restores changed word and flushes cache")

    # 15. A later cacheflush failure restores every site written up to that point.
    L6 = lm()
    img6 = bytearray(orig)
    ret, log, _aw, lw, mp, cf = run_life(code, on_off, 1, img6, libmpr=L6,
                                          fail_cacheflush_call=2)
    assert ret == -9 and "libmpr_cacheflush_err" in log and "libmpr_rollback" in log
    assert stageb_words(L6) == LIBMPR_STOCK, "Stage-B cacheflush failure did not restore stock"
    assert len(lw) == 16 and len(cf) == 4, (len(lw), cf)
    print("[PASS] 15. Later Stage-B failure rolls back prior/current sites and flushes caches")

    # 16. A later page-protection refusal rolls back the first three site writes.
    L7 = lm()
    img7 = bytearray(orig)
    ret, log, _aw, lw, mp, cf = run_life(code, on_off, 1, img7, libmpr=L7,
                                          fail_mprotect_rwx_call=4)
    assert ret == -9 and "libmpr_mprotect_err" in log and "libmpr_rollback" in log
    assert stageb_words(L7) == LIBMPR_STOCK, "later mprotect failure did not restore stock"
    assert len(lw) == 24 and len(cf) == 6, (len(lw), cf)
    print("[PASS] 16. Later Stage-B mprotect failure rolls back the first three sites")

    # 17. A Stage-A readback mismatch rolls back its write and all earlier writes.
    L8 = lm()
    img8 = bytearray(orig)
    ret, log, _aw, lw, _mp, _cf = run_life(
        code, on_off, 1, img8, libmpr=L8, corrupt_avcam_readback_write=4)
    assert ret == -7 and "write_fail_rb 00000003" in log and img8 == orig
    assert not lw, "Stage-B must not start after a Stage-A readback failure"
    print("[PASS] 17. Stage-A readback mismatch rolls back the full changed prefix")

    # 18. A changed post-write G+0x3c check also rolls back Stage A.
    L9 = lm()
    img9 = bytearray(orig)
    ret, log, _aw, lw, _mp, _cf = run_life(
        code, on_off, 1, img9, libmpr=L9, g3c_after_nonzero=True)
    assert ret == -8 and "g3c_after_bad 00000001" in log and img9 == orig
    assert not lw, "Stage-B must not start after the post-write guard refusal"
    print("[PASS] 18. Post-write G+0x3c refusal rolls back all Stage-A words")

    # 19. Structural assertion above checked every [off,off+4) against all detours.
    print("[PASS] 19. All four Stage-B ranges are disjoint from LibmprTrace.mod detours")
    print("\nALL 19 UNICORN CHECKS PASSED!")


if __name__ == "__main__":
    main()
