#!/usr/bin/env python3
"""Unicorn ARM-mode selftest for LibmprEnum.mod using fake procfs files."""
import pathlib
import struct
import sys

from unicorn import Uc, UC_ARCH_ARM, UC_MODE_ARM, UC_HOOK_INTR
from unicorn.arm_const import (
    UC_ARM_REG_LR,
    UC_ARM_REG_R0,
    UC_ARM_REG_R1,
    UC_ARM_REG_R2,
    UC_ARM_REG_R3,
    UC_ARM_REG_R4,
    UC_ARM_REG_R5,
    UC_ARM_REG_R7,
    UC_ARM_REG_SP,
)

HERE = pathlib.Path(__file__).resolve().parent
MOD_PATH = HERE / "build" / "LibmprEnum.mod"
LIBMPR_PATH = pathlib.Path(sys.argv[1] if len(sys.argv) > 1 else
                           "/home/brennan/a7iii/nflasha15_ext/lib/libmpr.so")

MOD_BASE = 0x0C850000
STACK_TOP = 0x50400000
RET_SENTINEL = 0x50500000
LOG_PATH = "/tmp_bt/mods/libmpr_enum.log"
YAMA_PATH = "/proc/sys/kernel/yama/ptrace_scope"
SITES = (0x85D630, 0x85D7D2, 0x85D7D8)
PATCHED_W0 = bytes.fromhex("0b601a3b")
FORBIDDEN_SYSCALLS = {181, 125, 26, 0xF0002}


class ProcFixture:
    def __init__(self, *, yama=None):
        self.maps = {}
        self.comms = {}
        self.mem_words = {}
        self.mem_open_errors = {}
        self.mem_read_errors = {}
        self.yama = yama

    def add_process(self, pid, comm, maps=b""):
        self.comms[pid] = (comm + "\n").encode("ascii")
        self.maps[pid] = maps

    def add_libmpr(self, pid, comm, base, pgoff, words, *, path="/nflasha15_ext/lib/libmpr.so",
                   long_path=False, with_obj=False, with_mwf=False,
                   writable_mapping=False, extra_lines=()):
        size = 0x900000
        lines = []
        if with_obj:
            lines.append(map_line(base + 0xA00000, 0x10000, "r-xp", 0,
                                  "/nflasha15_ext/lib/libObj.so"))
        if with_mwf:
            lines.append(map_line(base + 0xB00000, 0x10000, "r-xp", 0,
                                  "/nflasha15_ext/lib/libMWF.so"))
        libmpr_path = path
        if long_path:
            libmpr_path = "/" + ("x" * 300) + "/libmpr.so"
        lines.append(map_line(base, size, "r-xp", pgoff, libmpr_path))
        if writable_mapping:
            lines.append(map_line(base + size, 0x1000, "rw-p", 0x85D000,
                                  "/nflasha15_ext/lib/libmpr.so"))
        lines.extend(extra_lines)
        self.add_process(pid, comm, ("\n".join(lines) + "\n").encode("ascii"))
        for site, word in zip(SITES, words):
            va = base + (site - pgoff)
            self.mem_words.setdefault(pid, {})[va] = bytes(word)


def map_line(start, size, perms, pgoff, path):
    end = start + size
    return f"{start:08x}-{end:08x} {perms} {pgoff:08x} 00:0c 42 {path}"


def stock_words_from_real_file():
    raw = LIBMPR_PATH.read_bytes()
    words = tuple(raw[offset:offset + 4] for offset in SITES)
    assert all(len(word) == 4 for word in words), "libmpr.so is too short for the three sites"
    expected_hex = ("0b601b3b", "4ff47063", "4ff40763")
    actual_hex = tuple(word.hex() for word in words)
    assert actual_hex == expected_hex, f"stock bytes differ from brief: {actual_hex}"
    print("[PASS] Real libmpr.so confirms stock bytes at all three sites: " +
          " / ".join(actual_hex))
    return words


def load_mod(path):
    raw = path.read_bytes()
    magic, version, _flags, _name, code_size, _fnv, bss, on_off, _off_off, hooks = \
        struct.unpack_from("<III32sIIIIII", raw, 0)
    assert magic == 0x444F4D53 and version == 2, "bad SMOD v2 header"
    assert bss == 0 and hooks == 0, f"expected bss=0 and hooks=0, got {bss}, {hooks}"
    return raw[68:68 + code_size], on_off


def read_cstr(uc, addr):
    return bytes(uc.mem_read(addr, 64)).split(b"\0", 1)[0].decode("ascii")


def proc_path(path):
    parts = path.split("/")
    if len(parts) == 4 and parts[1] == "proc" and parts[2].isdigit():
        return int(parts[2]), parts[3]
    return None, None


def run_life(code, entry_off, on_arg, fixture):
    uc = Uc(UC_ARCH_ARM, UC_MODE_ARM)
    uc.mem_map(MOD_BASE, 0x10000)
    uc.mem_write(MOD_BASE, code)
    uc.mem_map(STACK_TOP - 0x10000, 0x10000)
    uc.mem_map(RET_SENTINEL, 0x1000)

    next_fd = [100]
    fd_table = {}
    logs = bytearray()
    writes = []
    opens = []
    reads = 0
    preads = 0
    closes = 0
    forbidden = []
    devmem_opens = []
    nonlog_writes = []

    def open_file(uc_, path, flags, mode):
        opens.append((path, flags, mode))
        if path == "/dev/mem":
            devmem_opens.append(path)
            return -13
        if path == LOG_PATH:
            if flags != (1 | 64 | 1024) or mode != 0o644:
                raise AssertionError(f"wrong log open flags/mode: {flags}, {mode:o}")
            kind, data = "log", None
        elif path == YAMA_PATH:
            if fixture.yama is None:
                return -2
            kind, data = "file", fixture.yama
        else:
            pid, leaf = proc_path(path)
            if pid is None:
                return -2
            if leaf == "maps" and pid in fixture.maps:
                kind, data = "file", fixture.maps[pid]
            elif leaf == "comm" and pid in fixture.comms:
                kind, data = "file", fixture.comms[pid]
            elif leaf == "mem":
                if pid in fixture.mem_open_errors:
                    return fixture.mem_open_errors[pid]
                kind, data = "mem", pid
            else:
                return -2
        fd = next_fd[0]
        next_fd[0] += 1
        fd_table[fd] = {"kind": kind, "data": data, "offset": 0}
        return fd

    def hook_intr(uc_, intno, _user_data):
        nonlocal reads, preads, closes
        assert intno == 2, f"unexpected ARM interrupt {intno}"
        nr = uc_.reg_read(UC_ARM_REG_R7)
        r0 = uc_.reg_read(UC_ARM_REG_R0)
        r1 = uc_.reg_read(UC_ARM_REG_R1)
        r2 = uc_.reg_read(UC_ARM_REG_R2)
        r3 = uc_.reg_read(UC_ARM_REG_R3)
        r4 = uc_.reg_read(UC_ARM_REG_R4)
        r5 = uc_.reg_read(UC_ARM_REG_R5)

        if nr in FORBIDDEN_SYSCALLS:
            forbidden.append(nr)
            uc_.reg_write(UC_ARM_REG_R0, (-1) & 0xFFFFFFFF)
        elif nr == 5:  # open
            path = read_cstr(uc_, r0)
            result = open_file(uc_, path, r1, r2)
            uc_.reg_write(UC_ARM_REG_R0, result & 0xFFFFFFFF)
        elif nr == 6:  # close
            closes += 1
            assert r0 in fd_table, f"close on unknown fd {r0}"
            fd_table[r0]["closed"] = True
            uc_.reg_write(UC_ARM_REG_R0, 0)
        elif nr == 3:  # read
            reads += 1
            assert r0 in fd_table, f"read on unknown fd {r0}"
            entry = fd_table[r0]
            assert entry["kind"] == "file", f"read on unexpected fd kind {entry['kind']}"
            data = entry["data"]
            start = entry["offset"]
            chunk = data[start:start + r2]
            if chunk:
                uc_.mem_write(r1, chunk)
            entry["offset"] += len(chunk)
            uc_.reg_write(UC_ARM_REG_R0, len(chunk))
        elif nr == 4:  # write: the only permitted write is the log line
            assert r0 in fd_table and fd_table[r0]["kind"] == "log", \
                f"write on non-log fd {r0}"
            payload = bytes(uc_.mem_read(r1, r2))
            writes.append((r0, payload))
            logs.extend(payload)
            uc_.reg_write(UC_ARM_REG_R0, r2)
        elif nr == 20:  # getpid
            uc_.reg_write(UC_ARM_REG_R0, 163)
        elif nr == 180:  # pread64
            preads += 1
            assert r0 in fd_table and fd_table[r0]["kind"] == "mem", \
                f"pread64 on unexpected fd {r0}"
            assert r2 == 4 and r3 == 0 and r5 == 0, \
                f"unexpected pread64 shape n={r2} pad={r3} high={r5}"
            pid = fd_table[r0]["data"]
            if pid in fixture.mem_read_errors:
                uc_.reg_write(UC_ARM_REG_R0, fixture.mem_read_errors[pid] & 0xFFFFFFFF)
                return
            word = fixture.mem_words.get(pid, {}).get(r4)
            if word is None:
                uc_.reg_write(UC_ARM_REG_R0, (-5) & 0xFFFFFFFF)
            else:
                uc_.mem_write(r1, word)
                uc_.reg_write(UC_ARM_REG_R0, len(word))
        else:
            raise AssertionError(f"unexpected syscall {nr}")

    uc.hook_add(UC_HOOK_INTR, hook_intr)
    uc.reg_write(UC_ARM_REG_SP, STACK_TOP - 0x100)
    uc.reg_write(UC_ARM_REG_LR, RET_SENTINEL | 1)
    uc.reg_write(UC_ARM_REG_R0, 0)
    uc.reg_write(UC_ARM_REG_R1, on_arg)
    uc.emu_start(MOD_BASE + entry_off, RET_SENTINEL)

    result = uc.reg_read(UC_ARM_REG_R0)
    if result >= 0x80000000:
        result -= 0x100000000
    log_text = logs.decode("ascii")
    log_lines = log_text.splitlines(keepends=True)
    assert result == 0, f"lifecycle returned {result}"
    assert forbidden == [], f"forbidden syscalls issued: {forbidden}"
    assert devmem_opens == [], f"/dev/mem opened: {devmem_opens}"
    assert nonlog_writes == [], f"non-log writes: {nonlog_writes}"
    assert len(writes) == len(log_lines), "expected exactly one write syscall per emitted line"
    assert all(payload.endswith(b"\n") and payload.count(b"\n") == 1 for _, payload in writes), \
        "each write must contain exactly one complete log line"
    return {
        "log": log_text,
        "forbidden": forbidden,
        "devmem_opens": devmem_opens,
        "reads": reads,
        "preads": preads,
        "closes": closes,
        "opens": opens,
    }


def assert_contains(result, *lines):
    for line in lines:
        assert line in result["log"].splitlines(), f"missing log line: {line}\n{result['log']}"


def main():
    code, on_off = load_mod(MOD_PATH)
    stock = stock_words_from_real_file()
    patched = (PATCHED_W0, stock[1], stock[2])

    # Case 2: one self process; also exercises yama absent.
    one = ProcFixture()
    one.add_libmpr(163, "im.elf", 0x0744E000, 0, stock)
    r1 = run_life(code, on_off, 1, one)
    assert_contains(r1,
                    "lm_begin on=1 self=163",
                    "lm_yama absent",
                    "lm pid=163 comm=im.elf base=0744e000 pgoff=00000000 "
                    "va=07cab630 w0=0b601b3b w1=4ff47063 w2=4ff40763 f=---",
                    "lm_done scanned=1 hits=1",
                    "lm_ps 163 im.elf")
    print("[PASS] 2. One libmpr process: stock words and computed VA are correct")

    # Case 3: exact line ordering and text with patched + two stock processes.
    three = ProcFixture()
    three.add_libmpr(101, "worker", 0x0744E000, 0, stock)
    three.add_libmpr(163, "im.elf", 0x08000000, 0, patched)
    three.add_libmpr(211, "recorder", 0x09000000, 0, stock)
    r2 = run_life(code, on_off, 1, three)
    expected = (
        "lm_begin on=1 self=163\n"
        "lm_yama absent\n"
        "lm pid=101 comm=worker base=0744e000 pgoff=00000000 va=07cab630 "
        "w0=0b601b3b w1=4ff47063 w2=4ff40763 f=---\n"
        "lm pid=163 comm=im.elf base=08000000 pgoff=00000000 va=0885d630 "
        "w0=0b601a3b w1=4ff47063 w2=4ff40763 f=---\n"
        "lm pid=211 comm=recorder base=09000000 pgoff=00000000 va=0985d630 "
        "w0=0b601b3b w1=4ff47063 w2=4ff40763 f=---\n"
        "lm_done scanned=3 hits=3\n"
        "lm_ps 101 worker\n"
        "lm_ps 163 im.elf\n"
        "lm_ps 211 recorder\n"
    )
    assert r2["log"] == expected, f"three-process log mismatch:\n{r2['log']}"
    print("[PASS] 3. Three libmpr processes: patched/stock words and exact log pinned")

    # Case 4 + 7: nonzero pgoff and a >256-byte path whose token is beyond the line buffer.
    longmap = ProcFixture(yama=b"1\n")
    nonzero_pgoff = 0x1000
    longmap.add_libmpr(163, "longmap", 0x12000000, nonzero_pgoff, stock,
                       long_path=True)
    longmap.maps[163] = longmap.maps[163].rstrip(b"\n")
    r3 = run_life(code, on_off, 0, longmap)
    expected_va = 0x12000000 + (SITES[0] - nonzero_pgoff)
    assert_contains(r3,
                    "lm_begin on=0 self=163",
                    "lm_yama 1",
                    f"lm pid=163 comm=longmap base=12000000 pgoff=00001000 "
                    f"va={expected_va:08x} w0=0b601b3b w1=4ff47063 "
                    "w2=4ff40763 f=---",
                    "lm_done scanned=1 hits=1")
    assert len(longmap.maps[163].splitlines()[0]) > 256, "fixture line is not overlong"
    print("[PASS] 4. Nonzero pgoff computes VA as base + site - pgoff")
    print("[PASS] 7. Overlong maps line is safely consumed and its trailing libmpr path is found")

    # Case 5: EPERM at open, EACCES at read, then a later process still succeeds.
    errors = ProcFixture()
    errors.add_libmpr(101, "openerr", 0x0744E000, 0, stock)
    errors.mem_open_errors[101] = -1
    errors.add_libmpr(163, "readerr", 0x08000000, 0, stock)
    errors.mem_read_errors[163] = -13
    errors.add_libmpr(211, "aftererr", 0x09000000, 0, stock)
    r4 = run_life(code, on_off, 1, errors)
    assert_contains(r4, "lm pid=101 memerr=-1", "lm pid=163 memerr=-13",
                    "lm pid=211 comm=aftererr base=09000000 pgoff=00000000 "
                    "va=0985d630 w0=0b601b3b w1=4ff47063 w2=4ff40763 f=---",
                    "lm_done scanned=3 hits=3")
    print("[PASS] 5. mem open/read errors emit signed errno and scanning continues")

    # Cases 6, 8 (present), 9, 10's MWF-only half: no libmpr anywhere.
    empty_and_mwf = ProcFixture(yama=b"1\n")
    empty_and_mwf.add_process(7, "kthread", b"")
    empty_and_mwf.add_process(8, "mwf-host",
        (map_line(0x15000000, 0x10000, "r-xp", 0,
                  "/nflasha15_ext/lib/libMWF.so") + "\n").encode("ascii"))
    r5 = run_life(code, on_off, 1, empty_and_mwf)
    assert_contains(r5, "lm_yama 1", "lm_done scanned=2 hits=0", "lm_ps 8 mwf-host")
    assert not any(line.startswith("lm pid=") for line in r5["log"].splitlines())
    print("[PASS] 6. No libmpr mappings still emits lm_done with hits=0")
    print("[PASS] 8. yama present logs the first non-NUL byte")
    print("[PASS] 9. Empty maps counts as scanned and is not a hit")
    print("[PASS] 10a. libMWF-only process is inventory-visible but not a libmpr hit")

    # Case 10's flags half: O + M, executable mapping plus writable libmpr mapping.
    flags = ProcFixture()
    flags.add_libmpr(163, "flagged", 0x16000000, 0, stock,
                     with_obj=True, with_mwf=True, writable_mapping=True)
    r6 = run_life(code, on_off, 1, flags)
    assert_contains(r6,
                    "lm pid=163 comm=flagged base=16000000 pgoff=00000000 "
                    "va=1685d630 w0=0b601b3b w1=4ff47063 w2=4ff40763 f=OM-W",
                    "lm_done scanned=1 hits=1")
    print("[PASS] 10b. libObj + libMWF + writable libmpr produces f=OM-W")

    print("[PASS] 1. Read-only invariant asserted in every emulation: zero pwrite64/mprotect/ptrace/cacheflush and no /dev/mem open")
    print("\nALL 10 LIBMPR ENUM UNICORN CHECKS PASSED!")


if __name__ == "__main__":
    main()
