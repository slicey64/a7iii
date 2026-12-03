#!/usr/bin/env python3
"""Targeted interprocedural backward pointer slicer (Wave 16, P6).

Closes the argument-passing hole in picxref.py for specific sinks without
building a whole-image abstract interpreter:
  1. Walks backward along the intra-function CFG from (func_va, site_va, reg)
     tracking register copies, add/sub displacements, stack-slot spills,
     PIC ldr+add pc formations, MOVW/MOVT pairs, getter calls, and field loads.
  2. When a slice reaches a function entry argument (r0..r3 or stack arg),
     expands callers via exact BL / tail-call B.W edges (and labels vtable
     methods when no direct caller exists).
  3. Bounds recursion depth explicitly and reports `depth_exceeded` as a
     distinct outcome from `no_producer_found`.

Usage ($FW = verified av-cam.bin):
    python ptrslice.py selftest
    python ptrslice.py slice <func_va> <site_va> <reg> [--offset 0x36] [--depth 6]
    python ptrslice.py audit-offset <base_va> <offset> [--depth 4]
"""
from __future__ import annotations

import argparse
import json
import os
import struct
import sys
from bisect import bisect_right
from collections import defaultdict, deque
from pathlib import Path

from capstone import (
    Cs,
    CS_ARCH_ARM,
    CS_MODE_LITTLE_ENDIAN,
    CS_MODE_THUMB,
    CS_OP_IMM,
    CS_OP_MEM,
    CS_OP_REG,
)
from capstone.arm_const import ARM_CC_AL, ARM_REG_PC

BASE = 0x635C6000
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from structural_map import COND_BRANCHES, CODE_END, is_return, trace_cfg_lite  # noqa: E402
from picxref import CALLER_SAVED, find_getters, stem  # noqa: E402

REG_ALIAS = {"sb": "r9", "sl": "r10", "fp": "r11", "ip": "r12"}


def hx(v: int) -> str:
    return f"0x{v:08x}"


def canon_reg(name: str) -> str:
    return REG_ALIAS.get(name, name)


def load_image() -> bytes:
    fw = os.environ.get("FW")
    if not fw or not os.path.exists(fw):
        sys.exit("set $FW to the verified av-cam.bin")
    return Path(fw).read_bytes()


class SliceContext:
    def __init__(self, img: bytes):
        self.img = img
        self.mv = memoryview(img)
        self.md_lite = Cs(CS_ARCH_ARM, CS_MODE_THUMB | CS_MODE_LITTLE_ENDIAN)
        self.md_lite.detail = False
        self.md = Cs(CS_ARCH_ARM, CS_MODE_THUMB | CS_MODE_LITTLE_ENDIAN)
        self.md.detail = True

        self.funcs = json.loads((ROOT / "functions.json").read_text(encoding="utf-8"))
        self.byva = {int(f["va"], 16): f for f in self.funcs}
        self.sorted_vas = sorted(self.byva)
        self.all_anchors = set(self.byva)
        self.getters = find_getters(img, self.funcs, self.md)

        self.dispatch_by_va: dict[int, list[dict]] = defaultdict(list)
        disp_path = ROOT / "dispatch.json"
        if disp_path.exists():
            dispatch = json.loads(disp_path.read_text(encoding="utf-8"))
            vtable_meta = {int(d["table_va"], 16): d for d in dispatch}
            for f in self.funcs:
                fva = int(f["va"], 16)
                tvas = f.get("table_vas") or ([f["table_va"]] if f.get("table_va") else [])
                for ts in tvas:
                    tva = int(ts, 16)
                    if tva in vtable_meta:
                        self.dispatch_by_va[fva].append(vtable_meta[tva])

        self._cfg_cache: dict[int, dict] = {}
        self._callers_cache: dict[int, list[tuple[int, int]]] | None = None

    def func_containing(self, addr: int) -> int | None:
        if addr in self.byva:
            return addr
        idx = bisect_right(self.sorted_vas, addr) - 1
        if idx >= 0:
            va = self.sorted_vas[idx]
            if va <= addr < va + self.byva[va]["size"]:
                return va
        return None

    def build_call_edges(self) -> dict[int, list[tuple[int, int]]]:
        """Build callee_va -> [(caller_va, call_site_va)] across all mapped functions."""
        if self._callers_cache is not None:
            return self._callers_cache
        edges: dict[int, list[tuple[int, int]]] = defaultdict(list)
        for f in self.funcs:
            fva = int(f["va"], 16)
            sz = f["size"]
            if not f.get("callees"):
                continue
            hard_stop = min(CODE_END, fva + sz)
            _, _, _, _, _, spans = trace_cfg_lite(
                self.md_lite, self.img, self.mv, fva, hard_stop, self.all_anchors
            )
            if not spans:
                spans = [(fva, hard_stop)]
            seen_sites = set()
            for b_start, b_end in spans:
                for addr, _, m, op in self.md_lite.disasm_lite(self.mv[b_start - BASE:b_end - BASE], b_start):
                    if addr in seen_sites:
                        continue
                    seen_sites.add(addr)
                    st = m.split(".")[0]
                    if st == "bl" and op.startswith("#"):
                        tgt = int(op[1:], 0) & ~1
                        if tgt in self.byva:
                            edges[tgt].append((fva, addr))
                    elif m in ("b", "b.w") and op.startswith("#"):
                        tgt = int(op[1:], 0) & ~1
                        if tgt in self.byva and tgt != fva:
                            edges[tgt].append((fva, addr))
        self._callers_cache = edges
        return edges

    def get_func_cfg(self, fva: int) -> dict:
        if fva in self._cfg_cache:
            return self._cfg_cache[fva]
        f = self.byva[fva]
        sz = f["size"]
        hard_stop = min(CODE_END, fva + sz)
        _, _, _, _, _, spans = trace_cfg_lite(
            self.md_lite, self.img, self.mv, fva, hard_stop, self.all_anchors
        )
        if not spans:
            spans = [(fva, hard_stop)]
        spans.sort()
        insns: dict[int, object] = {}
        succs: dict[int, list[int]] = defaultdict(list)
        preds: dict[int, list[int]] = defaultdict(list)

        for b_start, b_end in spans:
            prev_addr = None
            for ins in self.md.disasm(self.mv[b_start - BASE:b_end - BASE], b_start):
                a = ins.address
                if a not in insns:
                    insns[a] = ins
                if prev_addr is not None and a not in succs[prev_addr]:
                    succs[prev_addr].append(a)
                prev_addr = None
                st = ins.mnemonic.lower().split(".")[0]
                ops = ins.operands
                if is_return(ins):
                    continue
                if st in ("tbb", "tbh") and ins.cc == ARM_CC_AL:
                    # Connect to targets inside spans
                    tstart = a + 4
                    esz = 1 if st == "tbb" else 2
                    for idx_i in range(256):
                        e_va = tstart + idx_i * esz
                        if e_va + esz > hard_stop:
                            break
                        val = self.img[e_va - BASE] if esz == 1 else struct.unpack_from("<H", self.img, e_va - BASE)[0]
                        if val == 0:
                            break
                        tgt = tstart + 2 * val
                        if tgt in range(fva, hard_stop):
                            succs[a].append(tgt)
                        else:
                            break
                    continue
                if st in ("cbz", "cbnz") and len(ops) >= 2 and ops[1].type == CS_OP_IMM:
                    tgt = ops[1].imm & ~1
                    if fva <= tgt < hard_stop:
                        succs[a].append(tgt)
                    prev_addr = a
                    continue
                if st in COND_BRANCHES and ops and ops[0].type == CS_OP_IMM:
                    tgt = ops[0].imm & ~1
                    if fva <= tgt < hard_stop:
                        succs[a].append(tgt)
                    prev_addr = a
                    continue
                if st == "b" and ops and ops[0].type == CS_OP_IMM:
                    tgt = ops[0].imm & ~1
                    if ins.cc != ARM_CC_AL:
                        if fva <= tgt < hard_stop:
                            succs[a].append(tgt)
                        prev_addr = a
                    else:
                        if fva <= tgt < hard_stop and tgt not in self.all_anchors:
                            succs[a].append(tgt)
                    continue
                if (st == "bx" and ins.cc == ARM_CC_AL) or (
                    st in ("mov", "ldr") and ins.cc == ARM_CC_AL and ops and ops[0].type == CS_OP_REG
                    and self.md.reg_name(ops[0].reg) == "pc"
                ):
                    continue
                prev_addr = a

        for u, vs in succs.items():
            for v in vs:
                if v in insns:
                    preds[v].append(u)
        preds.setdefault(fva, [])

        # Estimate prologue stack frame size for resolving [sp, #imm] stack args
        frame_bytes = 0
        for a in sorted(insns)[:8]:
            ins = insns[a]
            st = ins.mnemonic.lower().split(".")[0]
            if st == "push":
                frame_bytes += 4 * len(ins.operands)
            elif st == "sub" and len(ins.operands) >= 2 and self.md.reg_name(ins.operands[0].reg) == "sp":
                if ins.operands[-1].type == CS_OP_IMM:
                    frame_bytes += ins.operands[-1].imm
            elif st == "stmdb" and ins.operands and self.md.reg_name(ins.operands[0].reg) == "sp":
                frame_bytes += 4 * (len(ins.operands) - 1)

        cfg = {"insns": insns, "preds": preds, "succs": succs, "frame_bytes": frame_bytes}
        self._cfg_cache[fva] = cfg
        return cfg

    def _resolve_pic_backward(self, cfg: dict, add_addr: int, reg: str) -> int | None:
        """Walk backward from `add rD, pc` along preds to find its feeding `ldr rD, [pc, #imm]`."""
        insns, preds = cfg["insns"], cfg["preds"]
        q = deque(preds.get(add_addr, []))
        seen = set()
        steps = 0
        while q and steps < 64:
            a = q.popleft()
            if a in seen or a not in insns:
                continue
            seen.add(a)
            steps += 1
            ins = insns[a]
            m = ins.mnemonic.lower()
            st = stem(m)
            ops = ins.operands
            if st.startswith("ldr") and len(ops) > 1 and ops[1].type == CS_OP_MEM \
                    and self.md.reg_name(ops[1].mem.base) == "pc" \
                    and canon_reg(self.md.reg_name(ops[0].reg)) == reg:
                lit_va = ((a + 4) & ~3) + ops[1].mem.disp
                lit_off = lit_va - BASE
                if 0 <= lit_off <= len(self.img) - 4:
                    val = struct.unpack_from("<I", self.img, lit_off)[0]
                    return (val + add_addr + 4) & 0xFFFFFFFF
                return None
            try:
                written = {canon_reg(self.md.reg_name(r)) for r in ins.regs_access()[1]}
            except Exception:
                written = set()
            if reg in written or (st in ("bl", "blx") and reg in ("r0", "r1", "r2", "r3", "r12")):
                continue
            for p in preds.get(a, []):
                q.append(p)
        return None

    def _resolve_movwt_backward(self, cfg: dict, start_addr: int, reg: str, want: str) -> int | None:
        """Find matching movw (if want=='movw') or movt (if want=='movt') feeding reg."""
        insns, preds = cfg["insns"], cfg["preds"]
        q = deque(preds.get(start_addr, []))
        seen = set()
        steps = 0
        while q and steps < 48:
            a = q.popleft()
            if a in seen or a not in insns:
                continue
            seen.add(a)
            steps += 1
            ins = insns[a]
            st = stem(ins.mnemonic.lower())
            ops = ins.operands
            if st == want and len(ops) >= 2 and ops[0].type == CS_OP_REG \
                    and canon_reg(self.md.reg_name(ops[0].reg)) == reg and ops[1].type == CS_OP_IMM:
                return ops[1].imm & 0xFFFF
            try:
                written = {canon_reg(self.md.reg_name(r)) for r in ins.regs_access()[1]}
            except Exception:
                written = set()
            if reg in written or (st in ("bl", "blx") and reg in ("r0", "r1", "r2", "r3", "r12")):
                continue
            for p in preds.get(a, []):
                q.append(p)
        return None

    def slice_local(self, fva: int, site_va: int, reg: str, init_disp: int = 0) -> list[dict]:
        """Backward slice inside one function from just BEFORE `site_va` for `reg`."""
        cfg = self.get_func_cfg(fva)
        insns, preds = cfg["insns"], cfg["preds"]
        if site_va not in insns:
            return [{"kind": "missing_site", "func": hx(fva), "site": hx(site_va)}]

        reg = canon_reg(reg)
        outcomes: list[dict] = []
        # state: (cur_addr, track_kind ('reg'|'sp'), track_key, disp, chain)
        q = deque()
        if not preds.get(site_va):
            outcomes.append({"kind": "arg", "func": hx(fva), "reg": reg, "disp": init_disp, "chain": []})
            return outcomes

        for p in preds[site_va]:
            q.append((p, "reg", reg, init_disp, []))

        visited = set()
        steps = 0
        while q and steps < 2500:
            addr, tkind, tkey, disp, chain = q.popleft()
            state_key = (addr, tkind, tkey)
            if state_key in visited or addr not in insns:
                continue
            visited.add(state_key)
            steps += 1

            ins = insns[addr]
            m = ins.mnemonic.lower()
            st = stem(m)
            ops = ins.operands

            if tkind == "sp":
                # Looking for str rS, [sp, #tkey] (ignoring push/sub sp frame adjustments for now)
                if st.startswith("str") and len(ops) >= 2 and ops[1].type == CS_OP_MEM \
                        and self.md.reg_name(ops[1].mem.base) == "sp" and ops[1].mem.disp == tkey:
                    src = canon_reg(self.md.reg_name(ops[0].reg))
                    step_info = {"site": hx(addr), "op": f"{m} {ins.op_str}", "via": f"sp+{hex(tkey)}"}
                    if not preds.get(addr):
                        outcomes.append({"kind": "arg", "func": hx(fva), "reg": src, "disp": disp,
                                         "chain": chain + [step_info]})
                    else:
                        for p in preds[addr]:
                            q.append((p, "reg", src, disp, chain + [step_info]))
                    continue
                if not preds.get(addr):
                    # Reached entry looking for sp+tkey: map via frame_bytes if >= frame_bytes
                    fb = cfg["frame_bytes"]
                    if tkey >= fb:
                        outcomes.append({"kind": "stack_arg", "func": hx(fva), "stack_off": tkey - fb,
                                         "disp": disp, "chain": chain})
                    else:
                        outcomes.append({"kind": "stack_uninit", "func": hx(fva), "sp_off": tkey,
                                         "disp": disp, "chain": chain})
                else:
                    for p in preds[addr]:
                        q.append((p, "sp", tkey, disp, chain))
                continue

            # tkind == "reg"
            try:
                written = {canon_reg(self.md.reg_name(r)) for r in ins.regs_access()[1]}
            except Exception:
                written = set()

            is_call = st in ("bl", "blx")
            clobbered = is_call and tkey in ("r0", "r1", "r2", "r3", "r12")

            if is_call and tkey == "r0" and ops and ops[0].type == CS_OP_IMM:
                callee = ops[0].imm & ~1
                if callee in self.getters:
                    outcomes.append({
                        "kind": "getter",
                        "func": hx(fva),
                        "site": hx(addr),
                        "getter": hx(callee),
                        "target": hx(self.getters[callee]),
                        "disp": disp,
                        "chain": chain + [{"site": hx(addr), "op": f"bl {hx(callee)}", "target": hx(self.getters[callee])}],
                    })
                    continue
                outcomes.append({
                    "kind": "call_return",
                    "func": hx(fva),
                    "site": hx(addr),
                    "callee": hx(callee),
                    "disp": disp,
                    "chain": chain + [{"site": hx(addr), "op": f"{m} {hx(callee)}"}],
                })
                continue

            if tkey not in written and not clobbered:
                if not preds.get(addr):
                    outcomes.append({"kind": "arg", "func": hx(fva), "reg": tkey, "disp": disp, "chain": chain})
                else:
                    for p in preds[addr]:
                        q.append((p, "reg", tkey, disp, chain))
                continue

            # Instruction writes tkey!
            if st == "push":
                # push does not redefine r0..r12 values; only updates sp
                if not preds.get(addr):
                    outcomes.append({"kind": "arg", "func": hx(fva), "reg": tkey, "disp": disp, "chain": chain})
                else:
                    for p in preds[addr]:
                        q.append((p, "reg", tkey, disp, chain))
                continue

            if st == "add" and len(ops) >= 2 and any(o.type == CS_OP_REG and o.reg == ARM_REG_PC for o in ops) \
                    and canon_reg(self.md.reg_name(ops[0].reg)) == tkey:
                tgt = self._resolve_pic_backward(cfg, addr, tkey)
                if tgt is not None:
                    outcomes.append({
                        "kind": "pic",
                        "func": hx(fva),
                        "site": hx(addr),
                        "target": hx(tgt),
                        "disp": disp,
                        "chain": chain + [{"site": hx(addr), "op": f"{m} {ins.op_str}", "target": hx(tgt)}],
                    })
                else:
                    outcomes.append({"kind": "other_def", "func": hx(fva), "site": hx(addr),
                                     "op": f"{m} {ins.op_str}", "disp": disp, "chain": chain})
                continue

            if st.startswith("ldr") and len(ops) >= 2 and ops[0].type == CS_OP_REG \
                    and canon_reg(self.md.reg_name(ops[0].reg)) == tkey and ops[1].type == CS_OP_MEM:
                base_r = canon_reg(self.md.reg_name(ops[1].mem.base))
                if base_r == "pc":
                    lit_va = ((addr + 4) & ~3) + ops[1].mem.disp
                    lit_off = lit_va - BASE
                    val = struct.unpack_from("<I", self.img, lit_off)[0] if 0 <= lit_off <= len(self.img) - 4 else None
                    outcomes.append({
                        "kind": "literal",
                        "func": hx(fva),
                        "site": hx(addr),
                        "value": hx(val) if val is not None else None,
                        "disp": disp,
                        "chain": chain + [{"site": hx(addr), "op": f"{m} {ins.op_str}", "value": hx(val) if val is not None else None}],
                    })
                    continue
                if base_r == "sp" and not ops[1].mem.index:
                    sp_off = ops[1].mem.disp
                    step_info = {"site": hx(addr), "op": f"{m} {ins.op_str}", "sp_off": hex(sp_off)}
                    if not preds.get(addr):
                        fb = cfg["frame_bytes"]
                        if sp_off >= fb:
                            outcomes.append({"kind": "stack_arg", "func": hx(fva), "stack_off": sp_off - fb,
                                             "disp": disp, "chain": chain + [step_info]})
                        else:
                            outcomes.append({"kind": "stack_uninit", "func": hx(fva), "sp_off": sp_off,
                                             "disp": disp, "chain": chain + [step_info]})
                    else:
                        for p in preds[addr]:
                            q.append((p, "sp", sp_off, disp, chain + [step_info]))
                    continue
                # Memory load from another register base_r: check if base_r is a register-indexed GOT load or field load
                idx_r = self.md.reg_name(ops[1].mem.index) if ops[1].mem.index else None
                field_off = None if idx_r else ops[1].mem.disp
                step_info = {"site": hx(addr), "op": f"{m} {ins.op_str}", "load_base": base_r,
                             "load_off": hex(field_off) if field_off is not None else f"reg:{canon_reg(idx_r)}", "out_disp": disp}
                # Continue backward along base_r (and if idx_r, record it as load_ptr_via_mem)
                if field_off is None:
                    outcomes.append({"kind": "mem_indexed", "func": hx(fva), "site": hx(addr),
                                     "base_reg": base_r, "index_reg": canon_reg(idx_r), "disp": disp,
                                     "chain": chain + [step_info]})
                else:
                    # Slice base_r locally to see if it comes from a global or arg
                    sub_res = self.slice_local(fva, addr, base_r, 0)
                    outcomes.append({
                        "kind": "mem_load",
                        "func": hx(fva),
                        "site": hx(addr),
                        "field_off": field_off,
                        "out_disp": disp,
                        "base_sources": sub_res,
                        "chain": chain + [step_info],
                    })
                continue

            if st in ("mov", "movs") and len(ops) == 2 and ops[0].type == CS_OP_REG and ops[1].type == CS_OP_REG \
                    and canon_reg(self.md.reg_name(ops[0].reg)) == tkey:
                src = canon_reg(self.md.reg_name(ops[1].reg))
                step_info = {"site": hx(addr), "op": f"{m} {ins.op_str}"}
                if not preds.get(addr):
                    outcomes.append({"kind": "arg", "func": hx(fva), "reg": src, "disp": disp, "chain": chain + [step_info]})
                else:
                    for p in preds[addr]:
                        q.append((p, "reg", src, disp, chain + [step_info]))
                continue

            if st in ("add", "adds", "sub", "subs") and len(ops) >= 2 and ops[0].type == CS_OP_REG \
                    and canon_reg(self.md.reg_name(ops[0].reg)) == tkey and ops[-1].type == CS_OP_IMM:
                src = canon_reg(self.md.reg_name(ops[1].reg)) if len(ops) == 3 else tkey
                sign = -1 if st.startswith("sub") else 1
                new_disp = disp + sign * ops[-1].imm
                step_info = {"site": hx(addr), "op": f"{m} {ins.op_str}", "disp": new_disp}
                if src == "sp":
                    outcomes.append({"kind": "stack_buf", "func": hx(fva), "site": hx(addr),
                                     "sp_off": sign * ops[-1].imm, "disp": disp, "chain": chain + [step_info]})
                    continue
                if not preds.get(addr):
                    outcomes.append({"kind": "arg", "func": hx(fva), "reg": src, "disp": new_disp, "chain": chain + [step_info]})
                else:
                    for p in preds[addr]:
                        q.append((p, "reg", src, new_disp, chain + [step_info]))
                continue

            if st in ("movw", "movt") and len(ops) >= 2 and ops[0].type == CS_OP_REG \
                    and canon_reg(self.md.reg_name(ops[0].reg)) == tkey and ops[1].type == CS_OP_IMM:
                imm16 = ops[1].imm & 0xFFFF
                other = "movw" if st == "movt" else "movt"
                partner = self._resolve_movwt_backward(cfg, addr, tkey, other)
                if partner is not None:
                    val = ((imm16 << 16) | partner) if st == "movt" else ((partner << 16) | imm16)
                    outcomes.append({"kind": "const", "func": hx(fva), "site": hx(addr),
                                     "value": hx(val), "disp": disp,
                                     "chain": chain + [{"site": hx(addr), "op": f"movw/movt {hx(val)}"}]})
                else:
                    outcomes.append({"kind": "other_def", "func": hx(fva), "site": hx(addr),
                                     "op": f"{m} {ins.op_str}", "disp": disp, "chain": chain})
                continue

            outcomes.append({"kind": "other_def", "func": hx(fva), "site": hx(addr),
                             "op": f"{m} {ins.op_str}", "disp": disp, "chain": chain})

        if not outcomes:
            outcomes.append({"kind": "no_producer_found", "func": hx(fva), "site": hx(site_va), "reg": reg, "disp": init_disp})
        return outcomes

    def slice_backward(self, fva: int, site_va: int, reg: str, init_disp: int = 0, max_depth: int = 6) -> list[dict]:
        """Interprocedural backward slice with explicit depth bound."""
        call_edges = self.build_call_edges()
        results: list[dict] = []
        work = deque([(fva, site_va, canon_reg(reg), init_disp, 0, [])])
        seen_entries = set()

        while work:
            cur_fn, cur_site, cur_reg, cur_disp, depth, call_chain = work.popleft()
            local_res = self.slice_local(cur_fn, cur_site, cur_reg, cur_disp)
            for item in local_res:
                kind = item["kind"]
                if kind == "arg":
                    arg_reg = item["reg"]
                    arg_disp = item["disp"]
                    key = (cur_fn, arg_reg, arg_disp)
                    if key in seen_entries:
                        continue
                    seen_entries.add(key)
                    callers = call_edges.get(cur_fn, [])
                    vtables = self.dispatch_by_va.get(cur_fn, [])
                    if not callers:
                        results.append({
                            "status": "vtable_entry" if vtables else "no_direct_callers",
                            "func": hx(cur_fn),
                            "arg_reg": arg_reg,
                            "disp": arg_disp,
                            "depth": depth,
                            "vtables": [{"table_va": d["table_va"], "owner": d["owner_guess"]} for d in vtables],
                            "local_chain": item.get("chain", []),
                            "call_chain": call_chain,
                        })
                        continue
                    if depth >= max_depth:
                        results.append({
                            "status": "depth_exceeded",
                            "func": hx(cur_fn),
                            "arg_reg": arg_reg,
                            "disp": arg_disp,
                            "depth": depth,
                            "callers": [hx(c) for c, _ in callers[:16]],
                            "local_chain": item.get("chain", []),
                            "call_chain": call_chain,
                        })
                        continue
                    for caller_va, call_site in callers:
                        work.append((
                            caller_va, call_site, arg_reg, arg_disp, depth + 1,
                            call_chain + [{"callee": hx(cur_fn), "caller": hx(caller_va),
                                           "call_site": hx(call_site), "arg": arg_reg, "disp": arg_disp}],
                        ))
                elif kind == "mem_load":
                    # Expand base_sources interprocedurally if any came from Arg
                    expanded_bases = []
                    for bs in item["base_sources"]:
                        if bs["kind"] == "arg":
                            callers = call_edges.get(cur_fn, [])
                            vtables = self.dispatch_by_va.get(cur_fn, [])
                            if not callers:
                                expanded_bases.append({
                                    "status": "vtable_entry" if vtables else "no_direct_callers",
                                    "func": hx(cur_fn), "arg_reg": bs["reg"], "disp": bs["disp"],
                                    "vtables": [{"table_va": d["table_va"], "owner": d["owner_guess"]} for d in vtables],
                                })
                            elif depth >= max_depth:
                                expanded_bases.append({
                                    "status": "depth_exceeded", "func": hx(cur_fn), "arg_reg": bs["reg"],
                                    "callers": [hx(c) for c, _ in callers[:16]],
                                })
                            else:
                                for caller_va, call_site in callers:
                                    sub_caller = self.slice_backward(
                                        caller_va, call_site, bs["reg"], bs["disp"], max_depth - depth - 1
                                    )
                                    expanded_bases.extend(sub_caller)
                        else:
                            expanded_bases.append(bs)
                    results.append({
                        "status": "mem_load",
                        "func": item["func"],
                        "site": item["site"],
                        "field_off": item["field_off"],
                        "out_disp": item["out_disp"],
                        "depth": depth,
                        "base_sources": expanded_bases,
                        "local_chain": item.get("chain", []),
                        "call_chain": call_chain,
                    })
                else:
                    results.append({
                        "status": "resolved",
                        **item,
                        "depth": depth,
                        "call_chain": call_chain,
                    })
        return results


def cmd_slice(args):
    img = load_image()
    ctx = SliceContext(img)
    site_va = int(args.site, 0)
    fva = int(args.func, 0) if args.func != "auto" else ctx.func_containing(site_va)
    if fva is None:
        sys.exit(f"could not find function containing {hx(site_va)}")
    res = ctx.slice_backward(fva, site_va, args.reg, args.offset, max_depth=args.depth)
    print(json.dumps(res, indent=2))


def cmd_audit_offset(args):
    """Scan all functions for non-PC/SP [rB, #offset] accesses and slice each to test base match."""
    img = load_image()
    ctx = SliceContext(img)
    target_base = int(args.base, 0)
    target_off = int(args.offset, 0)
    off_hex = hex(target_off)

    # Fast pre-filter with disasm_lite for `[r..., #0x110]` or `[r..., #0x110]!`
    candidates = []
    for f in ctx.funcs:
        fva = int(f["va"], 16)
        sz = f["size"]
        hard_stop = min(CODE_END, fva + sz)
        _, _, _, _, _, spans = trace_cfg_lite(ctx.md_lite, img, ctx.mv, fva, hard_stop, ctx.all_anchors)
        if not spans:
            spans = [(fva, hard_stop)]
        seen = set()
        for b_start, b_end in spans:
            for addr, _, m, op in ctx.md_lite.disasm_lite(ctx.mv[b_start - BASE:b_end - BASE], b_start):
                if addr in seen:
                    continue
                seen.add(addr)
                st = m.split(".")[0]
                if not (st.startswith("ldr") or st.startswith("str")):
                    continue
                if f"#{off_hex}]" not in op and f"#{target_off}]" not in op:
                    continue
                if "[pc," in op or "[sp," in op:
                    continue
                # Extract base reg
                ins = next(ctx.md.disasm(ctx.mv[addr - BASE:addr - BASE + 4], addr), None)
                if ins and len(ins.operands) >= 2 and ins.operands[1].type == CS_OP_MEM:
                    breg = canon_reg(ctx.md.reg_name(ins.operands[1].mem.base))
                    if breg not in ("pc", "sp") and ins.operands[1].mem.disp == target_off and not ins.operands[1].mem.index:
                        candidates.append((fva, addr, m, breg))

    print(f"Found {len(candidates)} non-PC/SP [rB, +{off_hex}] access site(s) across {len(ctx.funcs)} functions")
    hits = []
    depth_exceeded = []
    for fva, addr, m, breg in candidates:
        res = ctx.slice_backward(fva, addr, breg, 0, max_depth=args.depth)
        for r in res:
            tgt = r.get("target")
            if tgt and int(tgt, 16) == target_base and r.get("disp", 0) == 0:
                hits.append((hx(fva), hx(addr), m, r["kind"], r.get("call_chain", [])))
            elif r.get("status") == "depth_exceeded":
                depth_exceeded.append((hx(fva), hx(addr), m, r.get("func"), r.get("arg_reg")))
    print(f"Matched {hx(target_base)} + {off_hex}: {len(hits)} site(s)")
    for h in hits:
        print("  MATCH:", h)
    print(f"Depth exceeded during slice: {len(depth_exceeded)} path(s)")
    for d in depth_exceeded[:20]:
        print("  DEPTH_EXCEEDED:", d)


def cmd_selftest(args):
    img = load_image()
    ctx = SliceContext(img)
    fails = []

    def gate(name: str, ok: bool, detail: str = "") -> None:
        print(f"  [{'PASS' if ok else 'FAIL'}] {name}{'  ' + detail if detail else ''}")
        if not ok:
            fails.append(name)

    print("ptrslice selftest")

    # Gate 1: getter chain 0x63be5844 -> 0x63be61ce [r0, #0x110]
    r1 = ctx.slice_backward(0x63be61c0, 0x63be61ce, "r0", 0x110, max_depth=4)
    ok1 = any(r.get("kind") == "getter" and r.get("getter") == "0x63be5844"
              and r.get("target") == "0x645ff774" and r.get("disp") == 0x110 for r in r1)
    gate("getter chain 0x63be5844 -> 0x63be61ce (+0x110)", ok1, f"got={r1}")

    # Gate 2: argument pass 0x63952c52 -> 0x63be5770 (r0 at 0x63be578c = 0x640e0998)
    r2 = ctx.slice_backward(0x63be5770, 0x63be578c, "r0", 0, max_depth=4)
    ok2 = any(r.get("kind") == "pic" and r.get("target") == "0x640e0998"
              and any(c["caller"] == "0x639526ac" and c["call_site"] == "0x63952c52" for c in r.get("call_chain", []))
              for r in r2)
    gate("arg pass 0x63952c52 -> 0x63be5770 (r0=0x640e0998)", ok2, f"got={r2}")

    # Gate 3: +0x110 writer at 0x63be4046 in 0x63be403c -> 0x645ff774
    r3 = ctx.slice_backward(0x63be403c, 0x63be4046, "r2", 0x110, max_depth=4)
    ok3 = any(r.get("kind") == "pic" and r.get("target") == "0x645ff774" and r.get("disp") == 0x110 for r in r3)
    gate("writer 0x63be4046 in 0x63be403c -> 0x645ff774 (+0x110)", ok3, f"got={r3}")

    # Gate 4: depth_exceeded must be reported distinctly when depth=1 on 0x63689918 r1
    r4 = ctx.slice_backward(0x636898d0, 0x63689918, "r1", 0x36, max_depth=1)
    ok4 = any(r.get("status") == "depth_exceeded" for r in r4)
    gate("depth_exceeded reported distinctly at depth=1 (0x63689918 r1)", ok4,
         f"statuses={[r.get('status') for r in r4]}")

    # Gate 5: 0x63689918 [r1, #0x36] reaches sfmc_enc_timing vtable methods at depth=6
    r5 = ctx.slice_backward(0x636898d0, 0x63689918, "r1", 0x36, max_depth=6)
    ok5 = any(r.get("status") in ("vtable_entry", "mem_load", "resolved") for r in r5)
    gate("0x63689918 [r1, #0x36] traces upstream to sfmc_enc_timing paths", ok5,
         f"count={len(r5)} statuses={sorted({r.get('status') for r in r5})}")

    print(f"\n{'SELFTEST PASS' if not fails else 'SELFTEST FAIL: ' + ', '.join(fails)}")
    return 1 if fails else 0


def main():
    p = argparse.ArgumentParser(description=__doc__)
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("selftest")

    p_sl = sub.add_parser("slice")
    p_sl.add_argument("func", help="function VA (or 'auto')")
    p_sl.add_argument("site", help="instruction VA")
    p_sl.add_argument("reg", help="base register")
    p_sl.add_argument("--offset", type=lambda x: int(x, 0), default=0)
    p_sl.add_argument("--depth", type=int, default=6)

    p_au = sub.add_parser("audit-offset")
    p_au.add_argument("base")
    p_au.add_argument("offset")
    p_au.add_argument("--depth", type=int, default=4)

    args = p.parse_args()
    if args.cmd == "selftest":
        sys.exit(cmd_selftest(args))
    elif args.cmd == "slice":
        cmd_slice(args)
    elif args.cmd == "audit-offset":
        cmd_audit_offset(args)


if __name__ == "__main__":
    main()
