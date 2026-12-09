#!/usr/bin/env python3
"""Offline Unicorn selftest for LibmprTrace.mod against stock libmpr.so bytes."""
import pathlib
import struct
import sys

from elftools.elf.elffile import ELFFile
from unicorn import (
    Uc, UC_ARCH_ARM, UC_MODE_ARM, UC_HOOK_INTR, UC_HOOK_CODE,
    UC_PROT_ALL, UC_PROT_READ, UC_PROT_EXEC,
)
from unicorn.arm_const import (
    UC_ARM_REG_LR, UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2,
    UC_ARM_REG_R3, UC_ARM_REG_R4, UC_ARM_REG_R5, UC_ARM_REG_R7,
    UC_ARM_REG_SP,
)

HERE = pathlib.Path(__file__).resolve().parent
MOD_PATH = HERE / "build" / "LibmprTrace.mod"
LIBMPR_CANDIDATES = (
    pathlib.Path("/home/brennan/a7iii/nflasha15_ext/lib/libmpr.so"),
    pathlib.Path("/home/brennan/a7iii/a7iii/nflasha15_ext/lib/libmpr.so"),
)

LIBMPR_BASE = 0x0744E000
MOD_BASE = 0x0C850000
BSS_BASE = 0x0C880000
ARENA_BASE = 0x20000000
DATA_BASE = 0x30000000
STACK_BASE = 0x50000000
STACK_SIZE = 0x20000
STACK_TOP = STACK_BASE + STACK_SIZE
RET_SENTINEL = 0x60000000
RW_PAGE = 0x11223000
RW_SENTINEL = 0x11223300
LOG_PATH = "/tmp_bt/mods/libmpr_trace.log"

HOOK_OFFSETS = (0x85D574, 0x35A48C, 0x3567BC, 0x5373D8)
STOCK_PROLOGUES = (
    bytes.fromhex("b0 f5 00 6f f8 b5 04 46"),
    bytes.fromhex("2d e9 f0 43 85 b0 00 af"),
    bytes.fromhex("b0 b5 82 b0 00 af 04 46"),
    bytes.fromhex("f0 b5 99 b0 b6 4b 04 46"),
)


def existing_libmpr():
    for path in LIBMPR_CANDIDATES:
        if path.is_file():
            return path
    raise AssertionError("stock libmpr.so is missing at both documented paths")


def read_stock_rx_segment(path):
    raw = path.read_bytes()
    with path.open("rb") as stream:
        elf = ELFFile(stream)
        segments = [segment for segment in elf.iter_segments()
                    if segment["p_type"] == "PT_LOAD"
                    and (segment["p_flags"] & 5) == 5
                    and segment["p_offset"] == 0]
    assert len(segments) == 1, f"expected one executable PT_LOAD at pgoff 0, got {len(segments)}"
    segment = segments[0]
    file_size = int(segment["p_filesz"])
    virtual = int(segment["p_vaddr"])
    assert virtual == 0, f"pgoff=0 RX segment has unexpected p_vaddr={virtual:#x}"
    assert file_size > max(HOOK_OFFSETS) + 8, "RX segment does not cover all trace hooks"
    image = raw[int(segment["p_offset"]):int(segment["p_offset"]) + file_size]
    assert len(image) == file_size
    for offset, expected in zip(HOOK_OFFSETS, STOCK_PROLOGUES):
        assert image[offset:offset + 8] == expected, \
            f"stock prologue mismatch at {offset:08x}: {image[offset:offset + 8].hex()}"
    return image, file_size


def load_module(path):
    raw = path.read_bytes()
    (magic, version, _flags, name, code_size, _fnv, bss_size,
     on_off, off_off, hooks) = struct.unpack_from("<III32sIIIIII", raw, 0)
    assert magic == 0x444F4D53 and version == 2, "not an SMOD v2 module"
    assert name.split(b"\0", 1)[0] == b"Libmpr Trace", f"wrong module name {name!r}"
    assert bss_size == 0 and hooks == 0, f"expected BSS=0/hooks=0, got {bss_size}/{hooks}"
    assert on_off == off_off, "ON and OFF must share libmpr_trace_life"
    assert len(raw) >= 68 + code_size, "truncated module code"
    return raw[68:68 + code_size], on_off


def signed(value):
    value &= 0xFFFFFFFF
    return value - 0x100000000 if value & 0x80000000 else value


def align_page(value):
    return (value + 0xFFF) & ~0xFFF


class Harness:
    def __init__(self, code, entry, libmpr_image, rx_file_size, *, corrupt_hook3=False):
        self.uc = Uc(UC_ARCH_ARM, UC_MODE_ARM)
        self.entry = entry
        self.rx_end = LIBMPR_BASE + align_page(rx_file_size)
        self.map_bytes = (
            f"00008000-01000000 r-xp 00000000 00:0c 10 /nflasha15_ext/bin/im.elf\n"
            f"{LIBMPR_BASE:08x}-{self.rx_end:08x} r-xp 00000000 00:0c 42 "
            f"/nflasha15_ext/lib/libmpr.so\n"
            "b6e00000-b6e10000 rw-p 00000000 00:00 0\n"
        ).encode("ascii")
        self.map_offset = 0
        self.logs = bytearray()
        self.opens = []
        self.mprotects = []
        self.cacheflushes = []
        self.mmap_calls = []
        self.read_sizes = []
        self.fd_kind = {}
        self.live_pages = {}

        self.uc.mem_map(MOD_BASE, align_page(len(code)), UC_PROT_ALL)
        self.uc.mem_write(MOD_BASE, code)
        self.uc.mem_map(BSS_BASE, 0x1000, UC_PROT_ALL)
        self.uc.mem_write(BSS_BASE, b"\0" * 16)
        self.uc.mem_map(STACK_BASE, STACK_SIZE, UC_PROT_ALL)
        self.uc.mem_map(RET_SENTINEL, 0x1000, UC_PROT_ALL)
        self.uc.mem_map(DATA_BASE, 0x10000, UC_PROT_ALL)
        self.uc.mem_map(RW_PAGE, 0x1000, UC_PROT_ALL)
        self.uc.mem_write(RW_SENTINEL, b"\0")

        self.lib_size = align_page(rx_file_size)
        self.uc.mem_map(LIBMPR_BASE, self.lib_size, UC_PROT_ALL)
        self.uc.mem_write(LIBMPR_BASE, libmpr_image)
        # Hook 4's original literal points to this fixture word. It resolves to
        # an RW page containing the byte that controls the real conditional.
        self.uc.mem_write(LIBMPR_BASE + 0x5376B8, struct.pack("<I", RW_SENTINEL))
        if corrupt_hook3:
            self.uc.mem_write(LIBMPR_BASE + HOOK_OFFSETS[2] + 3,
                              bytes([libmpr_image[HOOK_OFFSETS[2] + 3] ^ 0x01]))
        self.original_hook3 = bytes(self.uc.mem_read(
            LIBMPR_BASE + HOOK_OFFSETS[2], 8))
        self.uc.mem_protect(LIBMPR_BASE, self.lib_size, UC_PROT_READ | UC_PROT_EXEC)

        self.uc.hook_add(UC_HOOK_INTR, self._on_interrupt)

    def read_cstr(self, address):
        out = bytearray()
        while True:
            value = self.uc.mem_read(address, 1)[0]
            if value == 0:
                return out.decode("ascii", "replace")
            out.append(value)
            address += 1

    def _on_interrupt(self, uc, intno, _user_data):
        assert intno == 2, f"unexpected ARM interrupt {intno}"
        nr = uc.reg_read(UC_ARM_REG_R7)
        r0 = uc.reg_read(UC_ARM_REG_R0)
        r1 = uc.reg_read(UC_ARM_REG_R1)
        r2 = uc.reg_read(UC_ARM_REG_R2)
        r3 = uc.reg_read(UC_ARM_REG_R3)
        r4 = uc.reg_read(UC_ARM_REG_R4)
        r5 = uc.reg_read(UC_ARM_REG_R5)

        if nr == 5:  # open
            path = self.read_cstr(r0)
            self.opens.append((path, r1, r2))
            if path == LOG_PATH:
                assert r1 == (1 | 64 | 1024) and r2 == 0o644, \
                    f"wrong trace-log open args: flags={r1:#x}, mode={r2:o}"
                self.fd_kind[11] = "log"
                uc.reg_write(UC_ARM_REG_R0, 11)
            elif path == "/proc/self/maps":
                assert r1 == 0 and r2 == 0, "maps must be opened read-only"
                self.map_offset = 0
                self.fd_kind[12] = "maps"
                uc.reg_write(UC_ARM_REG_R0, 12)
            else:
                raise AssertionError(f"unexpected open path: {path}")
        elif nr == 6:  # close
            assert r0 in self.fd_kind, f"close on unknown fd {r0}"
            del self.fd_kind[r0]
            uc.reg_write(UC_ARM_REG_R0, 0)
        elif nr == 3:  # read maps
            assert self.fd_kind.get(r0) == "maps", f"unexpected read fd={r0}"
            data = self.map_bytes[self.map_offset:self.map_offset + r2]
            uc.mem_write(r1, data)
            self.map_offset += len(data)
            self.read_sizes.append(len(data))
            uc.reg_write(UC_ARM_REG_R0, len(data))
        elif nr == 4:  # append log data
            assert self.fd_kind.get(r0) == "log", f"write to non-log fd {r0}"
            payload = bytes(uc.mem_read(r1, r2))
            assert payload.endswith(b"\n"), f"trace log write lacks newline: {payload!r}"
            self.logs.extend(payload)
            uc.reg_write(UC_ARM_REG_R0, r2)
        elif nr == 192:  # mmap2 arena
            args = (r0, r1, r2, r3, r4, r5)
            self.mmap_calls.append(args)
            assert args == (0, 0x8000, 7, 0x22, 0xFFFFFFFF, 0), \
                f"wrong mmap2 args: {args!r}"
            if ARENA_BASE not in self.live_pages:
                uc.mem_map(ARENA_BASE, 0x8000, UC_PROT_ALL)
                self.live_pages[ARENA_BASE] = 0x8000
            uc.reg_write(UC_ARM_REG_R0, ARENA_BASE)
        elif nr == 125:  # mprotect
            args = (r0, r1, r2)
            self.mprotects.append(args)
            assert r0 % 0x1000 == 0 and r1 > 0 and r1 % 0x1000 == 0, \
                f"unaligned mprotect range: {args!r}"
            uc.mem_protect(r0, r1, r2)
            uc.reg_write(UC_ARM_REG_R0, 0)
        elif nr == 0xF0002:  # ARM cacheflush
            self.cacheflushes.append((r0, r1, r2))
            uc.reg_write(UC_ARM_REG_R0, 0)
        elif nr == 224:  # gettid, the only runtime tracing syscall
            uc.reg_write(UC_ARM_REG_R0, 4242)
        else:
            raise AssertionError(f"unexpected syscall {nr:#x}")

    def call_life(self, on):
        uc = self.uc
        uc.reg_write(UC_ARM_REG_SP, STACK_TOP - 0x100)
        uc.reg_write(UC_ARM_REG_LR, RET_SENTINEL | 1)
        uc.reg_write(UC_ARM_REG_R0, on)
        uc.reg_write(UC_ARM_REG_R1, 0xDEADBEEF)
        uc.emu_start(MOD_BASE + self.entry, RET_SENTINEL, count=2_000_000)
        return signed(uc.reg_read(UC_ARM_REG_R0))

    def call_hook(self, offset, regs, stack_words=(0, 0), *, lr=None,
                  stop_at=None, observe_at=()):
        uc = self.uc
        sp = STACK_TOP - 0x800
        uc.mem_write(sp, struct.pack("<II", stack_words[0], stack_words[1]))
        uc.reg_write(UC_ARM_REG_SP, sp)
        uc.reg_write(UC_ARM_REG_LR, (LIBMPR_BASE + 0x1001) if lr is None else lr)
        for reg, value in zip((UC_ARM_REG_R0, UC_ARM_REG_R1,
                               UC_ARM_REG_R2, UC_ARM_REG_R3), regs):
            uc.reg_write(reg, value)

        observed = {}
        stopped = {"hit": False}

        def on_code(machine, address, _size, _data):
            if address in observe_at:
                observed[address] = machine.reg_read(UC_ARM_REG_R3)
            if stop_at is not None and address == stop_at:
                stopped["hit"] = True
                machine.emu_stop()

        hook = uc.hook_add(UC_HOOK_CODE, on_code)
        uc.emu_start((LIBMPR_BASE + offset) | 1, RET_SENTINEL, count=2_000_000)
        uc.hook_del(hook)
        return {
            "stopped": stopped["hit"],
            "observed": observed,
            "r0": uc.reg_read(UC_ARM_REG_R0),
            "r3": uc.reg_read(UC_ARM_REG_R3),
            "r4": uc.reg_read(UC_ARM_REG_R4),
            "sp": uc.reg_read(UC_ARM_REG_SP),
        }

    def lines(self):
        return self.logs.decode("ascii").splitlines()


def parse_fields(line):
    return dict(token.split("=", 1) for token in line.split() if "=" in token)


def main():
    lib_path = existing_libmpr()
    libmpr_image, rx_file_size = read_stock_rx_segment(lib_path)
    code, entry = load_module(MOD_PATH)
    assert (LIBMPR_BASE + max(HOOK_OFFSETS) + 8) <= \
        (LIBMPR_BASE + align_page(rx_file_size)), "mapped RX segment misses a hook site"
    print(f"[PASS] Loaded real RX PT_LOAD pgoff=0 p_filesz={rx_file_size:#x} from {lib_path}")

    h = Harness(code, entry, libmpr_image, rx_file_size)
    assert bytes(h.uc.mem_read(LIBMPR_BASE, 16)) == libmpr_image[:16]
    assert bytes(h.uc.mem_read(LIBMPR_BASE + HOOK_OFFSETS[0], 8)) == STOCK_PROLOGUES[0]

    # 1. Arm, prove the maps read and every RWX -> RX patch transition.
    assert h.call_life(1) == 0
    assert len(h.mmap_calls) == 1
    assert h.read_sizes and sum(h.read_sizes) == len(h.map_bytes), h.read_sizes
    assert len(h.mprotects) == 8, h.mprotects
    for index, offset in enumerate(HOOK_OFFSETS):
        target = LIBMPR_BASE + offset
        assert h.mprotects[index * 2:(index + 1) * 2] == [
            (target & ~0xFFF, 0x1000, 7), (target & ~0xFFF, 0x1000, 5)
        ]
        patch = bytes(h.uc.mem_read(target, 8))
        assert patch[:4] == bytes.fromhex("df f8 00 f0"), (index, patch.hex())
        trampoline = struct.unpack_from("<I", patch, 4)[0]
        assert trampoline == (ARENA_BASE + index * 128) | 1, (index, hex(trampoline))
        assert bytes(h.uc.mem_read(trampoline & ~1, 4)) == bytes.fromhex("2d e9 0f 50")
    assert len(h.cacheflushes) == 5, h.cacheflushes
    assert h.cacheflushes[0] == (ARENA_BASE, ARENA_BASE + 4 * 128, 0)
    assert h.cacheflushes[1:] == [
        (LIBMPR_BASE + offset, LIBMPR_BASE + offset + 8, 0)
        for offset in HOOK_OFFSETS
    ]
    assert all(args[2] == 0 for args in h.cacheflushes)
    assert any(line.startswith(f"lt_armed base={LIBMPR_BASE:08x} rx_end={h.rx_end:08x} ")
               for line in h.lines())
    print("[PASS] ON read maps, mmap2 arena, cacheflush, and installed four 8-byte detours")

    # A second ON must not remap, read maps, or alter a hook.
    reads_before = len(h.read_sizes)
    protects_before = len(h.mprotects)
    assert h.call_life(1) == 0
    assert len(h.mmap_calls) == 1 and len(h.read_sizes) == reads_before
    assert len(h.mprotects) == protects_before
    assert "lt_already_armed" in h.lines()
    print("[PASS] Repeated ON is idempotent")

    # Hook 1: CMP flags must survive the dispatcher. Run each branch to return.
    out_codec, out_format = DATA_BASE + 0x100, DATA_BASE + 0x104
    for content, branch, expected_format in (
        (0x800, LIBMPR_BASE + 0x85D646, 6),
        (0x100, LIBMPR_BASE + 0x85D62E, 5),
    ):
        h.uc.mem_write(out_codec, b"\0" * 4)
        h.uc.mem_write(out_format, b"\0" * 4)
        seen = set()

        def observe_h1(machine, address, _size, _data):
            if address in (LIBMPR_BASE + 0x85D646, LIBMPR_BASE + 0x85D62E):
                seen.add(address)

        hook = h.uc.hook_add(UC_HOOK_CODE, observe_h1)
        result = h.call_hook(0x85D574, (content, out_codec, out_format, 0),
                             lr=RET_SENTINEL | 1)
        h.uc.hook_del(hook)
        assert branch in seen, (content, seen)
        assert result["r0"] == 1, result
        assert struct.unpack("<I", bytes(h.uc.mem_read(out_codec, 4)))[0] == 0x20
        assert struct.unpack("<I", bytes(h.uc.mem_read(out_format, 4)))[0] == expected_format
    print("[PASS] Hook 1 ran both real branches; displaced CMP flags remained valid")

    # Hook 2: entry stack arguments are sampled before its real prologue.
    cmd_buf = DATA_BASE + 0x1000
    h.uc.mem_write(cmd_buf, b"\0" * 0x40)
    hook2 = h.call_hook(0x35A48C, (0x210, 0, 0x20, 5),
                        stack_words=(0x5C, cmd_buf),
                        stop_at=LIBMPR_BASE + 0x35A4AA)
    assert hook2["stopped"] and hook2["r4"] == cmd_buf, hook2
    print("[PASS] Hook 2 executed its real prologue and loaded PRM_AVSC_CMD from [sp+4]")

    # Hook 3: the McIf sender copies the exact 0x24-byte command before its PLT call.
    msg_buf = DATA_BASE + 0x2000
    synthetic = bytearray(range(0x24))
    synthetic[0x14] = 5
    struct.pack_into("<I", synthetic, 0x1C, 0x210)
    h.uc.mem_write(msg_buf, bytes(synthetic))
    hook3 = h.call_hook(0x3567BC, (msg_buf, 0, 0, 0),
                        stop_at=LIBMPR_BASE + 0x3567CC)
    assert hook3["stopped"], hook3
    print("[PASS] Hook 3 captured the 32-byte McIf command before the real PLT call")

    # Hook 4: the relocated literal must dereference base+0x5376b8 to the
    # expected sentinel pointer, then the real code must take both branches.
    h.uc.mem_write(RW_SENTINEL, b"\0")
    hook4_zero = h.call_hook(
        0x5373D8, (DATA_BASE + 0x3000, DATA_BASE + 0x4000, 0, 0),
        stop_at=LIBMPR_BASE + 0x537646,
        observe_at=(LIBMPR_BASE + 0x5373E4,),
    )
    assert hook4_zero["stopped"] and \
        hook4_zero["observed"].get(LIBMPR_BASE + 0x5373E4) == RW_SENTINEL, hook4_zero
    assert hook4_zero["r3"] == 0
    h.uc.mem_write(RW_SENTINEL, b"\x01")
    hook4_nonzero = h.call_hook(
        0x5373D8, (DATA_BASE + 0x3000, DATA_BASE + 0x4000, 0, 0),
        stop_at=LIBMPR_BASE + 0x5373EC,
        observe_at=(LIBMPR_BASE + 0x5373E4,),
    )
    assert hook4_nonzero["stopped"] and \
        hook4_nonzero["observed"].get(LIBMPR_BASE + 0x5373E4) == RW_SENTINEL, hook4_nonzero
    assert hook4_nonzero["r3"] == 1
    print("[PASS] Hook 4 relocated the literal through [base+0x5376b8] and took both branches")

    # An LR outside the RX mapping must be tagged out-of-library.
    external_lr = 0x05001235
    external = h.call_hook(0x35A48C, (0x210, 0, 0x20, 5),
                           stack_words=(0x5C, cmd_buf), lr=external_lr,
                           stop_at=LIBMPR_BASE + 0x35A4AA)
    assert external["stopped"]
    print("[PASS] External LR call executed through Hook 2")

    # Wrap the ring with 200 non-sticky Hook 2 entries.
    for _ in range(200):
        result = h.call_hook(0x35A48C, (0x230, 0, 0x20, 0x43),
                             stack_words=(0x5C, cmd_buf),
                             stop_at=LIBMPR_BASE + 0x35A4AA)
        assert result["stopped"]

    # 2. OFF restores stock before the lifecycle reads and emits capture data.
    mprotects_before_off = len(h.mprotects)
    assert h.call_life(0) == 0
    assert len(h.mprotects) == mprotects_before_off + 8
    for offset, expected in zip(HOOK_OFFSETS, STOCK_PROLOGUES):
        assert bytes(h.uc.mem_read(LIBMPR_BASE + offset, 8)) == expected, \
            f"OFF restore mismatch at {offset:08x}"
    lines = h.lines()
    assert "lt_unarmed restored=4" in lines
    assert lines[-1] == "lt_done"
    counts = parse_fields(next(line for line in lines if line.startswith("lt_counts ")))
    assert counts == {
        "seq": "207", "h1": "2", "h2": "202", "h3": "1", "h4": "2",
        "sticky": "7", "drops": "0",
    }, counts

    sticky_lines = [line for line in lines if line.startswith("lt_sticky ")]
    sticky_fields = [parse_fields(line) for line in sticky_lines]
    assert len(sticky_lines) == 7, len(sticky_lines)
    assert sum(field["h"] == "1" for field in sticky_fields) == 2
    assert sum(field["h"] == "2" for field in sticky_fields) == 2
    assert sum(field["h"] == "3" for field in sticky_fields) == 1
    assert sum(field["h"] == "4" for field in sticky_fields) == 2
    h2_ff5 = next(field for field in sticky_fields
                  if field["h"] == "2" and field["r0"] == "00000210"
                  and field["r3"] == "00000005" and field["lr"] != f"{external_lr:08x}")
    assert h2_ff5["sp0"] == "0000005c" and h2_ff5["sp1"] == f"{cmd_buf:08x}", h2_ff5
    assert h2_ff5["tid"] == "4242" and h2_ff5["in"] == "1"
    assert int(h2_ff5["off"], 16) == int(h2_ff5["lr"], 16) - LIBMPR_BASE
    h3_entry = next(field for field in sticky_fields if field["h"] == "3")
    assert h3_entry["buf"] == synthetic[:32].hex(), h3_entry
    external_entry = next(field for field in sticky_fields if field["lr"] == f"{external_lr:08x}")
    assert external_entry["in"] == "0" and external_entry["off"] == "ffffffff"

    ring_lines = [line for line in lines if line.startswith("lt_ring ")]
    ring_fields = [parse_fields(line) for line in ring_lines]
    assert len(ring_lines) == 128, len(ring_lines)
    assert [int(field["seq"]) for field in ring_fields] == list(range(80, 208))
    assert all(field["h"] == "2" and field["r0"] == "00000230"
               and field["r3"] == "00000043" for field in ring_fields)
    print("[PASS] OFF restored all 8-byte prologues; sticky calls survived 200 hits and ring held latest 128")

    # A second OFF is harmless and performs no mprotect or additional reads.
    protects_before = len(h.mprotects)
    assert h.call_life(0) == 0
    assert len(h.mprotects) == protects_before
    assert "lt_not_armed" in h.lines()
    print("[PASS] Repeated OFF is idempotent")

    # 3. A single corrupted prologue is refused before mmap2/mprotect/patching.
    mismatch = Harness(code, entry, libmpr_image, rx_file_size, corrupt_hook3=True)
    before = [bytes(mismatch.uc.mem_read(LIBMPR_BASE + off, 8)) for off in HOOK_OFFSETS]
    assert mismatch.call_life(1) == -2
    after = [bytes(mismatch.uc.mem_read(LIBMPR_BASE + off, 8)) for off in HOOK_OFFSETS]
    assert after == before
    assert mismatch.mprotects == [] and mismatch.mmap_calls == []
    assert any(line.startswith("lt_bad_bytes idx=2 off=003567bc ") for line in mismatch.lines())
    print("[PASS] Prologue mismatch returned -2 before mmap2, mprotect, or target writes")

    print("PASS: LibmprTrace Unicorn selftest")


if __name__ == "__main__":
    main()
