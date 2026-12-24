"""Offline Unicorn test of the SMOD v2 MenuTouchFull build (no camera).

Usage: python mods/menu_touch_full/test_mtf_v2_unicorn.py BUILD_DIR

Loads the packed mod the way Mod Loader v2 does (code at an mmap base, zeroed bss after it,
hook templates with the base fixup) at two different bases, then drives the patched firmware
prologues: forwarding with the state cleared, lifecycle ON/OFF, the press capture and the
release guards. Firmware callees are replaced by host stubs; menu handling beyond the early
guards is not exercised here (E0520/E0522 cover it on the camera with the v1 build).
"""
import struct
import sys
from pathlib import Path

import unicorn as uc
from unicorn import arm_const as A

B = Path(sys.argv[1])
mod = (B / "MenuTouchFull.mod").read_bytes()
syms = {}
for line in (B / "mtf.sym").read_text().splitlines():
    parts = line.split()
    if len(parts) == 3:
        syms[parts[2]] = int(parts[0], 16)

SMOD = 0x444F4D53
FIRST_HOOK = struct.unpack_from("<I", mod, 68)[0]
IS_A6400A = FIRST_HOOK == 0x0659AE98
IS_A7M3 = FIRST_HOOK == 0x068A6DD8
IS_A7C_203 = FIRST_HOOK == 0x06330040
if IS_A6400A:
    FW, HOOK_REL, HOOK_PRS, GET_POS, GET_SYSTEM, WGT_LOOKUP = 0x0659A000, 0x0659AE98, 0x0659AFA4, 0x0659A164, 0x06599E7C, 0x06574E1A
elif IS_A7M3:
    FW, HOOK_REL, HOOK_PRS, GET_POS, GET_SYSTEM, WGT_LOOKUP = 0x068A6000, 0x068A6DD8, 0x068A6EE4, 0x068A60A8, 0x068A5DC0, 0x0687C42E
elif IS_A7C_203:
    FW, HOOK_REL, HOOK_PRS, GET_POS, GET_SYSTEM, WGT_LOOKUP = 0x06330000, 0x06330040, 0x0633014C, 0x0632F30C, 0x0632F024, 0x063085EE
else:
    FW, HOOK_REL, HOOK_PRS, GET_POS, GET_SYSTEM, WGT_LOOKUP = 0x06309000, 0x06309D48, 0x06309E54, 0x06309018, 0x06308D30, 0x062E27DE
ORIG_REL = bytes.fromhex("2de9f04788b04ff014080122")
ORIG_PRS = bytes.fromhex("2de9f04788b04ff014090122")
PHYSICAL_SYSTEM = 0x956F0
STACK, STOP, MSG, LIVE_CB = 0x50000000, 0x5F000000, 0x52000000, 0x54000000
STATE_BYTES = 632


def check(cond, msg):
    if not cond:
        raise AssertionError(msg)
    print("  ok:", msg)


magic, ver, flags, name, code_size, fnv, bss, on_off, off_off, hook_count = struct.unpack_from("<III32s6I", mod)
check(magic == SMOD and ver == 2 and name.rstrip(b"\0") == b"Menu Touch Full", "SMOD v2 header, name 'Menu Touch Full'")
DIAG = "mtd_log" in syms
check(bss == STATE_BYTES + (32 if DIAG else 0) and syms["__smod_bss"] == code_size,
      f"bss {bss} B (state 632 + diag {32 if DIAG else 0}) starts at code end ({code_size:#x})")
check(on_off == off_off == (syms["mt_life"] | 1), "on/off lifecycle entries point at mt_life")
hooks = []
for i in range(hook_count):
    t, size, fix = struct.unpack_from("<IBB", mod, 68 + 40 * i)
    orig = mod[68 + 40 * i + 8:68 + 40 * i + 8 + size]
    tmpl = mod[68 + 40 * i + 24:68 + 40 * i + 24 + size]
    hooks.append((t, orig, tmpl, fix))
check([(h[0], h[1]) for h in hooks] == [(HOOK_REL, ORIG_REL), (HOOK_PRS, ORIG_PRS)],
      "hook targets and original bytes equal the verified v1 prologues")
code = mod[68 + 40 * hook_count:68 + 40 * hook_count + code_size]
tail = mod[68 + 40 * hook_count + code_size:]
if flags & 4:   # SMOD_V2_FLAG_RELOC: relocation table after the code (camera layout: bias 0)
    check(tail[:4] == b"RLC1" and len(code) == code_size, f"code then a {len(tail)} B relocation table")
else:
    check(len(code) == code_size and not tail, "file ends with the code")


class Loaded:
    def __init__(self, base, system):
        self.base = base
        self.calls = []
        self.pos = (100, 200)
        self.system = system
        self.live_cb_bytes = None
        self.live_cb_pos = 0
        self.cb_ret = 0
        self.log = []
        m = self.m = uc.Uc(uc.UC_ARCH_ARM, uc.UC_MODE_THUMB)
        m.mem_map(base, (code_size + bss + 0x1FFF) & ~0xFFF)
        m.mem_write(base, code)
        m.mem_write(base + code_size + bss, b"\xa5" * 64)          # sentinel after the bss
        m.mem_map(GET_SYSTEM & ~0xFFF, 0x1000)
        m.mem_map(WGT_LOOKUP & ~0xFFF, 0x1000)
        m.mem_map(FW, 0x1000)
        # Firmware continuation after each replayed prologue: check the replayed registers, then
        # add sp,#0x20; movs r0,#0x5a (rel) / #0x6b (prs); pop.w {r4-r10,pc}
        for target, orig in ((HOOK_REL, ORIG_REL), (HOOK_PRS, ORIG_PRS)):
            m.mem_write(target, orig)
            ret = 0x5A if target == HOOK_REL else 0x6B
            m.mem_write(target + 12, bytes([0x08, 0xB0, ret, 0x20, 0xBD, 0xE8, 0xF0, 0x87]))
        for target, orig, tmpl, fix in hooks:          # what the core writes at ON
            patch = bytearray(tmpl)
            if fix != 0xFF:
                struct.pack_into("<I", patch, fix, struct.unpack_from("<I", patch, fix)[0] + base)
            m.mem_write(target, bytes(patch))
        m.mem_map(STACK - 0x10000, 0x10000)
        m.mem_map(STOP, 0x1000)
        m.mem_map(MSG, 0x1000)
        m.mem_map(LIVE_CB, 0x1000)
        m.mem_write(LIVE_CB, b"\x70\x47")  # bx lr
        m.hook_add(uc.UC_HOOK_CODE, self.code)
        m.hook_add(uc.UC_HOOK_INTR, self.intr)
        m.hook_add(uc.UC_HOOK_MEM_UNMAPPED, self.unmapped)

    def unmapped(self, m, access, addr, size, value, _):
        raise AssertionError(f"unmapped access {addr:#x} at pc {m.reg_read(A.UC_ARM_REG_PC):#x}")

    def intr(self, m, intno, _):
        n = m.reg_read(A.UC_ARM_REG_R7)
        if n == 224:
            m.reg_write(A.UC_ARM_REG_R0, 777)
        elif n == 5:  # SYS_open
            ptr = m.reg_read(A.UC_ARM_REG_R0)
            path = bytes(m.mem_read(ptr, 64)).split(b"\0", 1)[0]
            if self.live_cb_bytes is not None and path == b"/tmp_bt/mods/.live_touch_cb":
                self.live_cb_pos = 0
                m.reg_write(A.UC_ARM_REG_R0, 42)
            elif path == b"/tmp_bt/mods/menu_touch_full.log":
                assert m.reg_read(A.UC_ARM_REG_R1) == 0x441, "log opened O_WRONLY|O_CREAT|O_APPEND"
                m.reg_write(A.UC_ARM_REG_R0, 43)
            else:
                m.reg_write(A.UC_ARM_REG_R0, 0xFFFFFFFE)  # -ENOENT
        elif n == 3:  # SYS_read
            fd, buf, count = (m.reg_read(r) for r in (A.UC_ARM_REG_R0, A.UC_ARM_REG_R1, A.UC_ARM_REG_R2))
            if fd == 42 and self.live_cb_bytes is not None:
                chunk = self.live_cb_bytes[self.live_cb_pos:self.live_cb_pos + count]
                m.mem_write(buf, chunk)
                self.live_cb_pos += len(chunk)
                m.reg_write(A.UC_ARM_REG_R0, len(chunk))
            else:
                m.reg_write(A.UC_ARM_REG_R0, 0xFFFFFFF7)  # -EBADF
        elif n == 4:  # SYS_write
            fd, buf, count = (m.reg_read(r) for r in (A.UC_ARM_REG_R0, A.UC_ARM_REG_R1, A.UC_ARM_REG_R2))
            assert fd == 43, "write only to the diag log"
            self.log.append(bytes(m.mem_read(buf, count)).decode())
            m.reg_write(A.UC_ARM_REG_R0, count)
        elif n == 6:  # SYS_close
            m.reg_write(A.UC_ARM_REG_R0, 0)
        else:
            raise AssertionError(f"unexpected syscall {n}")

    def code(self, m, pc, size, _):
        if pc == STOP:
            m.emu_stop()
        elif pc in (HOOK_REL + 12, HOOK_PRS + 12):
            want_r8 = pc == HOOK_REL + 12
            r8, r9, r2 = (m.reg_read(r) for r in (A.UC_ARM_REG_R8, A.UC_ARM_REG_R9, A.UC_ARM_REG_R2))
            ok = r2 == 1 and ((r8 == 0x14) if want_r8 else (r9 == 0x14))
            self.calls.append(("orig_rel" if want_r8 else "orig_prs", ok))
        elif pc == GET_SYSTEM:
            m.reg_write(A.UC_ARM_REG_R0, self.system)
            m.reg_write(A.UC_ARM_REG_PC, m.reg_read(A.UC_ARM_REG_LR))
        elif pc == GET_POS:
            r0, r1, r2, r3 = (m.reg_read(r) for r in (A.UC_ARM_REG_R0, A.UC_ARM_REG_R1, A.UC_ARM_REG_R2, A.UC_ARM_REG_R3))
            self.calls.append(("get_pos", r0, r1))
            m.mem_write(r2, struct.pack("<h", self.pos[0]))
            m.mem_write(r3, struct.pack("<h", self.pos[1]))
            m.reg_write(A.UC_ARM_REG_PC, m.reg_read(A.UC_ARM_REG_LR))
        elif pc == WGT_LOOKUP:
            err_ptr = m.reg_read(A.UC_ARM_REG_R3)
            m.mem_write(err_ptr, struct.pack("<I", 1))
            m.reg_write(A.UC_ARM_REG_R0, 0)
            m.reg_write(A.UC_ARM_REG_PC, m.reg_read(A.UC_ARM_REG_LR))
        elif pc == LIVE_CB:
            act, px, py, rx = (m.reg_read(r) for r in (A.UC_ARM_REG_R0, A.UC_ARM_REG_R1, A.UC_ARM_REG_R2, A.UC_ARM_REG_R3))
            sp = m.reg_read(A.UC_ARM_REG_SP)
            ry = struct.unpack("<i", bytes(m.mem_read(sp, 4)))[0]
            def s16(v):
                return v - 0x100000000 if v >= 0x80000000 else v
            self.calls.append(("live_cb", act, s16(px), s16(py), s16(rx), ry))
            m.reg_write(A.UC_ARM_REG_R0, self.cb_ret)
            m.reg_write(A.UC_ARM_REG_PC, m.reg_read(A.UC_ARM_REG_LR))
        elif FW <= pc < FW + 0x1000 and not (HOOK_REL <= pc < HOOK_REL + 20 or HOOK_PRS <= pc < HOOK_PRS + 20):
            raise AssertionError(f"unexpected firmware call {pc:#x}")
        elif pc >= 0x06000000 and not (FW <= pc < FW + 0x1000) and not (self.base <= pc < self.base + code_size):
            raise AssertionError(f"unexpected call outside the stubs {pc:#x}")

    def run(self, entry, *args):
        m = self.m
        for reg, v in zip((A.UC_ARM_REG_R0, A.UC_ARM_REG_R1), args):
            m.reg_write(reg, v)
        sp = STACK - 0x100
        m.reg_write(A.UC_ARM_REG_SP, sp)
        m.reg_write(A.UC_ARM_REG_LR, STOP | 1)
        for r in (A.UC_ARM_REG_R4, A.UC_ARM_REG_R10):
            m.reg_write(r, 0x1234)
        m.emu_start(entry | 1, STOP, count=200000)
        assert m.reg_read(A.UC_ARM_REG_SP) == sp, "stack balanced"
        assert m.reg_read(A.UC_ARM_REG_R4) == 0x1234 and m.reg_read(A.UC_ARM_REG_R10) == 0x1234, "callee-saved kept"
        return m.reg_read(A.UC_ARM_REG_R0)

    def state(self):
        raw = bytes(self.m.mem_read(self.base + code_size, STATE_BYTES))
        f = struct.unpack_from("<14I", raw)
        keys = ("magic", "version", "enabled", "count", "inflight", "capacity", "last_action", "last_target",
                "last_x", "last_y", "last_err", "press_x", "press_y", "press_valid")
        return dict(zip(keys, f)), raw

    def message(self, mouse):
        self.m.mem_write(MSG, bytes(0x14) + bytes([mouse]) + bytes(11))
        return MSG


for base, system in ((0x40000000, PHYSICAL_SYSTEM), (0x48123000, 0x28AC8)):
    print(f"Load base {base:#x}")
    L = Loaded(base, system)
    patched = bytes(L.m.mem_read(HOOK_REL, 12))
    check(patched[:8] == bytes.fromhex("dff804f000bf00bf") and
          struct.unpack("<I", patched[8:])[0] == base + (syms["mt_full_release"] | 1),
          "release hook jumps to base + mt_full_release")
    check(struct.unpack("<I", bytes(L.m.mem_read(HOOK_PRS + 8, 4)))[0] == base + (syms["mt_full_press"] | 1),
          "press hook jumps to base + mt_full_press")
    st, raw = L.state()
    check(raw == bytes(STATE_BYTES), "state is zero before ON")
    L.calls.clear()
    check(L.run(HOOK_REL, system, L.message(0)) == 0x5A and L.calls == [("orig_rel", True)],
          "before ON: release forwards to the original with the replayed prologue and returns its result")
    check(L.run(HOOK_PRS, system, L.message(0)) == 0x6B and L.calls[-1] == ("orig_prs", True),
          "before ON: press forwards likewise")
    check(L.state()[1] == bytes(STATE_BYTES), "forwarding does not touch the state")

    L.run(base + on_off, 1)
    st, raw = L.state()
    check(st["magic"] == 0x4D544632 and st["version"] == 2 and st["enabled"] == 2 and st["capacity"] == 16
          and st["inflight"] == 0, "on(): MTF2 state published (version 2, enabled 2, capacity 16)")
    check(bytes(L.m.mem_read(base + code_size + bss, 64)) == b"\xa5" * 64, "nothing written past the bss")

    L.calls.clear()
    check(L.run(HOOK_PRS, system, L.message(1)) == 0x6B, "press with the menu system returns the original result")
    st, _ = L.state()
    check(L.calls == [("orig_prs", True), ("get_pos", system, 1)] and
          (st["press_x"], st["press_y"], st["press_valid"], st["inflight"]) == (100, 200, 1, 0),
          "press: original first, then position captured (100, 200)")

    L.calls.clear()
    foreign = PHYSICAL_SYSTEM if system != PHYSICAL_SYSTEM else 0x28AC8
    check(L.run(HOOK_REL, foreign, L.message(1)) == 0x5A and L.calls == [("orig_rel", True)],
          "release for another system object only forwards")
    check(L.state()[0]["press_valid"] == 1, "foreign release keeps the pending press")

    L.system = 0
    L.calls.clear()
    check(L.run(HOOK_REL, system, L.message(1)) == 0x5A and L.calls == [("orig_rel", True)],
          "unavailable singleton: release only forwards")
    L.system = system
    L.run(HOOK_REL, system, L.message(7))
    check(L.state()[0]["last_err"] == 99 and L.state()[0]["inflight"] == 0, "release with mouse index >= 4 is rejected (last_err 99)")

    L.pos = (32767, 32767)
    L.calls.clear()
    check(L.run(HOOK_REL, system, L.message(2)) == 0x5A, "release with an invalid position returns the original result")
    st, _ = L.state()
    check(L.calls == [("orig_rel", True), ("get_pos", system, 2)] and st["press_valid"] == 0 and st["count"] == 0
          and st["inflight"] == 0, "invalid position: press consumed, no action recorded, no menu lookup")

    L.run(base + off_off, 0)
    st, _ = L.state()
    check(st["magic"] == 0 and st["enabled"] == 0, "off(): magic and enabled cleared")
    L.calls.clear()
    L.pos = (10, 20)
    check(L.run(HOOK_PRS, system, L.message(1)) == 0x6B and L.calls == [("orig_prs", True)],
          "after OFF a thread still entering the hook only forwards")

    # Pre-forward Live View touch dispatch (Phase 2C): suppress Touch-AF when .live_touch_cb consumes
    L.run(base + on_off, 1)
    hdr = struct.pack("<II", 0x4C565443, LIVE_CB | 1)  # "LVTC"
    fnv_cb = 2166136261
    for b_val in hdr:
        fnv_cb = ((fnv_cb ^ b_val) * 16777619) & 0xFFFFFFFF
    L.live_cb_bytes = hdr + struct.pack("<I", fnv_cb)
    L.cb_ret = 1
    L.pos = (320, 400)
    L.calls.clear()
    # This pack compiles the live-touch callback out (MT_LIVE_TOUCH_CB undefined): a valid
    # .live_touch_cb record must be ignored and the press/release go to Sony's handlers as usual.
    check(L.run(HOOK_PRS, system, L.message(1)) == 0x6B and ("orig_prs", True) in L.calls
          and not any(c[0] == "live_cb" for c in L.calls),
          "live-touch callback compiled out: press forwards, callback never called")
    st, _ = L.state()
    check(st["press_valid"] == 1, "live-touch compiled out: normal press capture (press_valid 1)")
    check(b".live_touch_cb" not in mod, "no .live_touch_cb path in the packed mod")
    L.run(base + off_off, 0)

    if DIAG:
        lines = [l.split() for l in "".join(L.log).splitlines()]
        tags = [l[0] for l in lines]
        print("    log:", " | ".join(" ".join(l) for l in lines))
        check(all(len(l) == 3 and len(l[1]) == 8 and len(l[2]) == 8 for l in lines), f"diag log well-formed ({len(lines)} lines)")
        check(tags.count("on") >= 2 and tags.count("off") >= 2 and tags.count("cnt") >= 2, "diag: on/off/cnt logged per lifecycle")
        check(["prs", f"{system:08x}", f"{system:08x}"] in lines, "diag: press logs system == primary")
        check(any(l[0] == "rel" and l[1] == f"{system:08x}" for l in lines), "diag: release logged with system")
        check(["st", "00000100", "7fff7fff"] in lines and ["st", "00000101", "7fff7fff"] in lines,
              "diag: invalid position logged as stage 0x100 (entry) then 0x101 (exit)")
        check(any(l[0] == "rel" and l[1] == "00028ac8" for l in lines) and lines[2][2] == "00010000",
              "diag: foreign-system release logged with its system and mouse 1")
        offs = [l for l in lines if l[0] == "off"]
        check(int(offs[0][1], 16) >> 16 >= 1 and int(offs[0][1], 16) & 0xffff >= 1, "diag: off summary counts press and release calls")
        dg = struct.unpack_from("<8I", bytes(L.m.mem_read(base + code_size + STATE_BYTES, 32)))
        check(dg[0] == 0 and dg[1] <= 400, "diag: magic cleared at OFF, line cap respected")
        # line cap: 500 presses never exceed 400 lines, and the OFF summary still fits
        L.log.clear()
        L.run(base + on_off, 1)
        L.pos = (10, 20)
        for _ in range(250):
            L.run(HOOK_PRS, system, L.message(1))
            L.run(HOOK_REL, system, L.message(1))
        L.run(base + off_off, 0)
        lines = [l.split() for l in "".join(L.log).splitlines()]
        check(len(lines) <= 402 and lines[-2][0] == "off" and lines[-1][0] == "cnt"
              and int(lines[-2][1], 16) == (250 << 16) | 250, f"diag: capped at {len(lines)} lines, summary 250/250 kept")

print("ALL MTF v2 CHECKS PASSED")
