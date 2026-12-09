# Codex Task — Build & Selftest `LibmprEnum.mod` (Brief K Phase 1)

Phase 0 (`--fetch-proc` over `JIRITSU_GET_FILE2`) was run on camera and confirmed blocked
(returns `0 B` for `/proc/*` pseudo-files, matching `libJiritsu.so` `__xstat` behavior).
Proceed directly to **Phase 1: `LibmprEnum.mod`**.

Read `research/deep_analysis/briefs/k_libmpr_process_enum.md` (§3 in full) and use
`research/deep_analysis/open_gate_mod/` (`open_gate_probe.c`, `build_open_gate_probe.py`,
`test_open_gate_probe_unicorn.py`, `README.md`) as the structural and toolchain template.

## Scope & Paths

Create `research/deep_analysis/libmpr_enum_mod/` containing:
1. `libmpr_enum.c`
2. `build_libmpr_enum.py`
3. `test_libmpr_enum_unicorn.py`
4. `README.md`
5. Built output `build/LibmprEnum.mod` (+ `build/libmpr_enum.o`, `build/libmpr_enum.elf`)

Use the existing Python venv at `research/deep_analysis/open_gate_mod/.venv/bin/python`
(it already has `ziglang`, `pyelftools`, and `unicorn` installed) and the SMOD v2
toolchain at `/home/brennan/bionz-x-research` (`tools/native_camera/mlv2/mod_v2.ld` and
`tools/research/pack_mod_v2.py`).

## Exact Requirements (from `briefs/k_libmpr_process_enum.md` §3 + review hardening)

1. **Read-only contract**:
   - NEVER open `/dev/mem`.
   - NEVER issue `pwrite64` (181), `mprotect` (125), `ptrace` (26), or `cacheflush` (0xf0002).
   - No `.bss` or `.data`; no pointer arrays (must pack with **0 hooks, 0 forbidden relocs**,
     `--name "Libmpr Enum" --on libmpr_enum_life --off libmpr_enum_life --bss 0`).
   - Keep stack usage strictly under 1 KiB and reuse stack buffers; document estimated
     peak stack usage in `README.md` (and verify via compiler/object stack frames if possible).

2. **Behaviour (`int libmpr_enum_life(void *bss, int on)`)**:
   - `(void)bss;`, identical scan for `on=1` and `on=0`, always return `0`.
   - Log to `/tmp_bt/mods/libmpr_enum.log` (`O_WRONLY|O_CREAT|O_APPEND`, `0644`), one `write`
     per line (same `open`/`write`/`close` pattern as `open_gate_probe.c`).
   - Step 1: `lm_begin on=<0|1> self=<pid>` (`NR_getpid = 20`).
   - Step 2: read `/proc/sys/kernel/yama/ptrace_scope`; emit `lm_yama <char>` (first non-NUL
     byte, e.g. `'0'`/`'1'`) or `lm_yama absent` if open/read fails.
   - Step 3: iterate `pid = 1 .. 32768`:
     - Open `/proc/<pid>/maps` (`O_RDONLY`); skip pid on failure.
     - Increment `scanned` for every pid whose `maps` opened (even if empty, e.g. kernel thread).
     - Stream in 256-byte chunks into a 256-byte line buffer (handle overlong lines safely
       without overflow, resuming at next `\n`; also process any trailing partial line at EOF).
     - Track per-pid flags across all lines:
       - `O` if `libObj.so` appears, `M` if `libMWF.so` appears, `C` if `libmprctrl.so` appears.
       - `W` if a `libmpr.so` line has `'w'` in its perms field (field 1, e.g. `rwxp`/`rw-p`).
     - Match `libmpr.so` `r-x` mapping (check `libmpr.so` cleanly so e.g. `libmprctrl.so` does
       not match, and verify perms field has `r-x`). Parse `start`, `end`, and `pgoff` (field 2).
       Require `pgoff <= 0x85d630u` and `(0x85d7d8u + 4u - pgoff) <= (end - start)` before
       recording `base = start`, `pgoff`.
   - Step 4: for each pid with a qualifying `libmpr.so` `r-x` mapping (note: to avoid emitting
     from a large stack array, you can either emit `lm` lines during the `1..32768` scan right
     before `lm_done`, or match §3.3 ordering by keeping `lm_ps` after `lm_done` — emitting `lm`
     lines as hits are found before `lm_done` keeps stack < 1 KiB and matches §3.3 exact order!):
     - Read `/proc/<pid>/comm` (up to 16 bytes, strip `\n`, NUL-terminate; fallback `?` if unreadable).
     - Open `/proc/<pid>/mem` (`O_RDONLY`). If open fails with `< 0` (`fd < 0`), emit
       `lm pid=<pid> memerr=<fd>` (signed decimal negative errno, e.g. `-1` or `-13`).
     - Otherwise `pread64` 4 bytes (`sc6(NR_pread64, fd, buf, 4, 0, va, 0)`) at
       `va = base + (S - pgoff)` for `S` in `{0x85d630u, 0x85d7d2u, 0x85d7d8u}`. If any
       `pread64` returns `!= 4` (negative errno `r < 0` or short read -> `-5`), close mem fd
       and emit `lm pid=<pid> memerr=<err>`.
     - On success, close mem fd and emit:
       `lm pid=<pid> comm=<name> base=<8hex> pgoff=<8hex> va=<8hex> w0=<8hex> w1=<8hex> w2=<8hex> f=<O|-><M|-><C|-><optional W>`
       where `va = base + (0x85d630u - pgoff)`, and `w0`/`w1`/`w2` are the 4 bytes in **ascending
       address order** (`%02x%02x%02x%02x` for bytes `[0],[1],[2],[3]`, matching `0b601b3b`).
   - Step 5: emit `lm_done scanned=<n> hits=<n>`.
   - Step 6: cap-limited process inventory: for the first `256` pids (`pid = 1 .. 32768`) with
     a readable `/proc/<pid>/comm`, emit `lm_ps <pid> <comm>`.

3. **Selftest (`test_libmpr_enum_unicorn.py`)**:
   - Mirror `open_gate_mod/test_open_gate_probe_unicorn.py` (ARM mode, `UC_HOOK_INTR`, fake
     procfs dict, verify stock bytes against `/home/brennan/a7iii/nflasha15_ext/lib/libmpr.so`).
   - Implement ALL 10 required cases from `briefs/k_libmpr_process_enum.md` §3.5, including:
     1. Read-only invariant across every case (`0` calls to `pwrite64`/181, `mprotect`/125,
        `ptrace`/26, `cacheflush`/0xf0002, and `/dev/mem` never opened).
     2. Single libmpr process (self) -> 1 hit, `w0=0b601b3b`, `w1=4ff47063`, `w2=4ff40763`.
     3. Three libmpr processes (one patched `0b601a3b`, two stock) -> `hits=3`, pinned exact log lines.
     4. Nonzero `pgoff` on one mapping -> `va = base + (site - pgoff)` verified.
     5. `/proc/<pid>/mem` open or read returns `-EPERM` (`-1`) and `-EACCES` (`-13`) ->
        `memerr=-1` / `memerr=-13`, scan continues, no crash.
     6. No libmpr anywhere -> `hits=0`, `lm_done` emitted.
     7. Overlong maps line (>256 chars, long path) -> no overflow, mapping still parsed.
     8. `yama/ptrace_scope` present (`"1\n"`) and absent -> both `lm_yama 1` and `lm_yama absent`.
     9. Pid with empty `maps` (kernel thread) -> counted in `scanned`, not a hit.
     10. Flags: process mapping `libMWF.so` only is not a hit (`lm_ps` shows it); process with
         `libObj.so + libMWF.so` and writable libmpr mapping gets `f=OM-W`.

## Standing Rules & Exclusions

- Do NOT modify `research/deep_analysis/open_gate_mod/`, `FINDINGS.md`, or anything outside
  `research/deep_analysis/libmpr_enum_mod/`.
- Do NOT touch camera, USB, `sudo`, or `~/Downloads/a7iii-mods-private-main`.
- Do NOT run legacy `av-cam.bin` Python wave gates (`wave40..wave56`) — this task is purely
  standalone Linux userspace C + SMOD v2 build + Unicorn selftest.
- Run:
  1. `open_gate_mod/.venv/bin/python -I research/deep_analysis/libmpr_enum_mod/build_libmpr_enum.py --python research/deep_analysis/open_gate_mod/.venv/bin/python`
  2. `open_gate_mod/.venv/bin/python -I research/deep_analysis/libmpr_enum_mod/test_libmpr_enum_unicorn.py`
  3. `open_gate_mod/.venv/bin/python -I research/deep_analysis/open_gate_mod/test_open_gate_probe_unicorn.py` (regression check)
- Report the built `.mod` size, `pack_mod_v2` JSON metadata (confirming `hooks == 0`),
  estimated stack frame size, and all selftest outputs.
