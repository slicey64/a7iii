# Brief K — libmpr process enumeration (Experiment 1 from the 2026-12-09 post-camera-test handoff)

Target: answer, on silicon and read-only, **which Linux processes map `libmpr.so`, and what the
live bytes at our three patch sites are in each**. One cycle decides between the two standing
hypotheses for why the Option-1 probe applied cleanly in `im.elf` but left recorded 4K geometry
at 3840x2160.

Prior context: `research/handoffs/opengate_pickup_2026-12-09_after-first-camera-test.md`,
FINDINGS Waves 70-73, `OPENGATE_HANDOFF_REPLY7/9/13`, `open_gate_mod/`.
Tags below follow project convention: [Proven-from-binary] / [inferred] / [lead].

---

## 0. Why this experiment, restated precisely

The probe physically applied both stages in `im.elf` pid 163 (`og_avcam_on 00000012`,
`og_libmpr_on 07cab630`) and recording did not change. Two hypotheses:

1. **COW process isolation** — `libmpr.so` `.text` is MAP_PRIVATE; the in-process
   `mprotect`+write produced a private page in `im.elf` only. If `MprLibCore::EncOpen` runs in a
   different process, it still sees stock `0x3b1b600b` -> FileFormat 5 -> `st=4` -> Branch 3 ->
   3840x2160.
2. **The record path's FileFormat is not set by the traced function** at all.

The experiment distinguishes them by reading, per process, the live word at `libmpr+0x85d630`.
A process showing `0b601a3b` (patched) alongside others showing `0b601b3b` (stock) is hypothesis
1 proven. Only one process mapping libmpr anywhere, and it ours, pushes hard toward hypothesis 2.

**This gate was already prescribed and never executed:** `OPENGATE_HANDOFF_REPLY9.md` §4(a)
asked for `grep libmpr.so /proc/*/maps` — "every process that maps it (not just im.elf); each
needs its own COW patch". Reply 13 pre-planned the ptrace follow-up for exactly this outcome.

---

## 1. New offline findings that shape the experiment (verified this session)

All from the extracted firmware; re-verify before use.

- [Proven-from-binary] `libmpr.so` has exactly one `R E` PT_LOAD at `p_offset 0 / p_vaddr 0`
  (`FileSiz 0xbc9124`), so **file offset == VA** for every patch site, and a mapping's patch VA
  is `map_base + (site - pgoff)`. Stock word at `0x85d630` is `0b 60 1b 3b`. Confirmed.
- [Proven-from-binary] **No executable in the rootfs links libmpr at load time.** Transitive
  `DT_NEEDED` closure over all 326 ELF32 files in `nflasha15_ext` reaching `libmpr.so`: 14 files,
  **0 of them ET_EXEC**. libmpr therefore always arrives by `dlopen`.
- [Proven-from-binary] The closure is: `libmpr.so` <- `libmprctrl.so` <- `libObj.so`;
  also `libObj.so` -> `libmpr.so` directly; plus `libNetCommon.so`, `libIMDB.so` (string ref),
  and five service-mode `scenario/MPR_SCN_*.so` plugins.
- [Proven-from-binary] `libObj.so` is `DT_NEEDED` by **nothing**. Exactly two files carry it as a
  literal string, i.e. are the `dlopen` callers: **`bin/im.elf`** (string `/usr/lib/libObj.so`)
  and **`lib/libMWF.so`**. `libMWF.so` is in turn `DT_NEEDED` by ~30 `libInfra*`/`libNet*`/
  `libBizFw*` libraries — the application framework.
- [Proven-from-binary] `im.elf` is only 23 KB and links `libIMDB.so`, `libosal_uipc.so`,
  `libosal_utm.so`, `libSTMcmdexecute.so`. It is a thin host that `dlopen`s the object framework.
  This explains the observed runtime libmpr base `0x0744e000` (dlopen, not load-time).
- [Proven-from-binary] `MprLibCore::GetCodecInfoForCodecDrv` is a GLOBAL export of `libmpr.so`
  (`_ZN10MprLibCore23GetCodecInfoForCodecDrvEN3MPR11ContentTypeEPN8CodecDrv9CodecTypeEPNS2_10FileFormatE`,
  `0x85d575`) and **no other file in the rootfs references the symbol name** — it is called only
  from within libmpr, consistent with Wave 72's three internal callers.
- [Proven-from-binary] `scenario/CAMERA_SCN_MOVIE_REC_START.so` links **only** `libosal_uipc.so`
  (+ libc family). The record-start scenario is a thin UIPC sender; the work happens in whichever
  process receives that message. So the record host is not identifiable from link data alone.
- [Proven-from-binary] Filesystem layout: `nflasha7` is the Linux root (`/bin`, `/etc`, `/lib`,
  `/tmp_bt`, `/usr`), `nflasha15` mounts at `/usr`. `/bin` holds `busybox` (433 KB), a real `ps`
  (73 KB), `vmstat`. `nflasha3` holds `av-cam.bin` + `vmlinux.bin` + `initrd.img`.
- [inferred] Because no ET_EXEC links libmpr and `libMWF.so` (the framework everything else
  depends on) is one of only two `dlopen` callers of `libObj.so`, **a second libmpr-hosting
  process is likely** — a framework/application host distinct from `im.elf`. That is hypothesis 1's
  mechanism, and it is what the enumeration must confirm or kill.
- [lead] Wave 71 / `LIBMPR_RESOLUTION_TRACE.md` states the libmpr->RTOS sender is unresolved.
  **That is superseded by Waves 72/73**, which name it (`0x35ea08` -> `0x35a48c` builds
  `McIf::PRM_AVSC_CMD`, `[r4+0x14] = FileFormat` at `0x35a4c2`, sent via **`0x3567bc`** — NOT
  `0x3707bc`, which is a debug-gated hex-dump printer; see FINDINGS.md Wave 75). Do not
  re-open that gap; do not treat the older file as current.

---

## 2. Phase 0 — the zero-code version. DO THIS FIRST.

[Proven-from-binary] `run_a7m3_ram_test.py --fetch-logs` is already a **generic arbitrary-path
file reader**: `JIRITSU_SET_FILE_PATH` (`0x400F`) with `b"\x00" + via + path + b"\x00"`, then
`JIRITSU_GET_FILE2` (`0x4011`) with args `b"\x00\xff\x00"`, where `via` is one of
`("../..", "/tmp/jiritsu/../..")`. Nothing restricts the path to `/tmp_bt`.

So `/proc/<pid>/maps` can very likely be pulled straight over USB with **no camera-side code at
all**: no mod, no build, no unicorn gate, no `/dev/mem`, nothing written.

**Status: IMPLEMENTED** — `scripts/fetch_camera_proc.py` (read-only), with an offline selftest
`scripts/test_fetch_camera_proc.py` (7/7 passing, no camera needed). It loads
`run_a7m3_ram_test.py` by path and reuses `enter_service_mode` / `jiritsu_cmd` unmodified, so the
untrusted mods repo is not edited. It issues **only** MOUNT, SET_FILE_PATH and GET_FILE2 — never
SET_FILE2, never FILE_DELETE2, no `/dev/mem`, no writes. Operator:

```
cd ~/Downloads/a7iii-mods-private-main/a7iii-mods-private-main
sudo .venv/bin/python ~/a7iii-deep-analysis/research/deep_analysis/scripts/fetch_camera_proc.py --probe-only
sudo .venv/bin/python ~/a7iii-deep-analysis/research/deep_analysis/scripts/fetch_camera_proc.py
```
Output lands in `research/deep_analysis/camera_proc/<timestamp>/`: raw `proc/<pid>.{comm,maps}`,
plus `proc_report.txt` / `.json` carrying the libmpr host table (base, pgoff, the three computed
patch VAs), the sibling-library flags, the yama value, the full pid/comm inventory, and the
verdict. Exit code 3 means the gate failed, i.e. go to Phase 1.

What it does, in order:

1. Probe gate: `/proc/version`, `/proc/uptime`, `/proc/loadavg`, `yama/ptrace_scope`,
   `/proc/1/comm`, `/proc/1/maps`. Pseudo-files report `st_size 0`; if `GET_FILE2` stats before
   reading it may return 0 bytes or an error status. **This is the only unknown in Phase 0** — if
   it returns real text the rest is a host-side loop, otherwise stop and build Phase 1. The gate
   also pins whichever `via` prefix works, halving the scan's round trips.
2. Bound the scan with `/proc/loadavg`'s last field (the last PID assigned), so a camera whose
   highest pid is ~300 costs ~300 round trips, not 4096. `--pid-max` is the fallback bound and
   `--pids 1-200,163` overrides for a fast re-run. Per pid: read `comm` first as the cheap
   existence test, and only then `maps`. Nonexistent pids cost one failed read each; 25
   consecutive *transport* errors abort the scan rather than hammer a dead link. Raw files are
   saved per pid, and an ETA is printed from the measured per-read latency before the loop.
3. Host-side report: every pid whose `maps` contains `libmpr.so`, with base, perms, pgoff, and
   the computed patch VA `base + (0x85d630 - pgoff)`; plus flags for `libObj.so`, `libMWF.so`,
   `libmprctrl.so`; plus the full pid/comm inventory.
4. Limit, by construction: `/proc/<pid>/mem` is **not** usefully readable this way (it needs a
   seek to a high offset, and `GET_FILE2` reads from the start), so Phase 0 gives topology but
   **not** the per-process patch-site bytes. That differential needs Phase 1.

**Confound to state in the report, not to ignore:** `--fetch-logs` re-enters service mode
(0C02 -> 0336). Phase 0 therefore samples the process table *in service mode*, which may differ
from the table during normal operation and recording. Phase 0 can prove "more than one process
maps libmpr" (decisive for hypothesis 1) but cannot prove the negative. A single-process Phase 0
result must be confirmed by Phase 1 before hypothesis 1 is discarded.

Also worth one operator attempt, since the plumbing exists: `SenserPlatformBackend.interactiveShell`
(`pmca/platform/backend/senser.py`) drives `setTerminalEnable` + `readTerminal`/`writeTerminal`.
If that terminal comes up on 4.04, `ps` and `grep libmpr /proc/*/maps` answer everything
interactively. Untested on this body; try it before building anything.

---

## 3. Phase 1 — `LibmprEnum.mod` (build this if Phase 0 is blocked or shows one process)

### 3.1 Shape and rationale

A **separate** SMOD v2 toggle mod, not an extension of `OpenGateProbe.mod`:

- keeps the 12/12-validated `OpenGateProbe.mod` byte-frozen;
- it is **pure read-only** — never opens `/dev/mem`, never writes any memory, no `ptrace`, no
  `fork`, no `mprotect` — so review is trivial and the worst case is wasted syscalls;
- toggling it re-runs the snapshot on demand, so the operator can sample before the probe, after
  the probe, and after recording **without re-staging**. ON and OFF do the identical scan.

Build mirrors `build_open_gate_probe.py`: zig cc `thumb-linux-gnueabi`, `-mcpu=cortex_a5`, `-Os
-ffreestanding -nostdlib -fpie -fvisibility=hidden -Wall -Wextra -Werror`, `ld.lld` with
`mod_v2.ld`, then `pack_mod_v2 --name "Libmpr Enum" --on libmpr_enum_life --off libmpr_enum_life
--bss 0`. Must come out **0 hooks, 0 relocs**. SMOD v2 forbids `.bss`/`.data`: no static scratch,
stack locals only, no arrays of pointers (they generate forbidden ABS32 relocs) — inline string
literals only, exactly as `open_gate_probe.c` does.

### 3.2 Behaviour, per toggle

Entry `int libmpr_enum_life(void *bss, int on)`; `(void)bss;` and the same work for either value
of `on`. Log file `/tmp_bt/mods/libmpr_enum.log`, opened `O_WRONLY|O_CREAT|O_APPEND`, one open
per emitted line (same pattern as `log_line`).

1. Emit `lm_begin on=<0|1> self=<pid>` (`getpid`, NR 20).
2. Read `/proc/sys/kernel/yama/ptrace_scope`; emit `lm_yama <char>` or `lm_yama absent`. This is
   the **feasibility pre-check for the v2 ptrace path** — cheap, and it answers a question Reply 13
   had to assume.
3. For `pid = 1 .. 32768`:
   a. Build `/proc/<pid>/maps` with a stack decimal formatter; `open` O_RDONLY; on failure, next pid.
   b. Stream it in 256-byte chunks, reassembling lines into a 256-byte buffer (reuse
      `find_libmpr_self`'s loop verbatim; an overlong line may drop its tail — `start` and `pgoff`
      are the first two fields, so this is safe, but keep the existing "resume at next newline"
      behaviour).
   c. Per line: note whether it contains `libmpr.so`, `libObj.so`, `libMWF.so`, `libmprctrl.so`
      (one flag bit each, OR-ed across the file). For the **first** line containing both
      `libmpr.so` and `r-x`, record `base = hex32(line)` and `pgoff = hex32(field 2)`
      (skip 2 spaces, as `maps_line` already does). Also set a bit if any `libmpr.so` line has
      `w` in its perms — a writable private copy would be a smoking gun.
   d. Count total pids seen (maps opened) and total libmpr hits.
4. For each pid with a libmpr `r-x` mapping:
   a. Read `/proc/<pid>/comm` (<=16 bytes, strip the newline).
   b. `open("/proc/<pid>/mem", O_RDONLY)` and, for **each of the three sites**
      `S = {0x85d630, 0x85d7d2, 0x85d7d8}`, `pread64` 4 bytes at offset `base + (S - pgoff)`.
      ARM EABI: `sc6(NR_pread64, fd, buf, 4, 0, va, 0)` — r3 is the alignment pad, offset low in
      r4, high in r5; identical to the existing `pread_all` call shape.
      Reading `/proc/<pid>/mem` is read-only, needs no attach, and does **not** stop the target.
      It is permission-checked like ptrace-attach, so a failure here is itself the answer to
      whether v2's ptrace can work.
   c. Emit one line (see format below).
5. Emit `lm_done scanned=<n> hits=<n>`.
6. Separately, cap-limited process inventory: for the first 256 pids that have a readable
   `/proc/<pid>/comm`, emit `lm_ps <pid> <comm>`. The Linux process list cannot be derived from
   the firmware (no ET_EXEC links the framework), so this inventory is the other half of the
   answer and is nearly free.

Return 0 always; this mod has no failure mode worth reporting through the return value.

### 3.3 Log line format — fix it exactly, the test asserts on it

```
lm_begin on=1 self=163
lm_yama absent
lm pid=163 comm=im.elf base=0744e000 pgoff=00000000 va=07cab630 w0=0b601a3b w1=4ff47063 w2=4ff40763 f=OM-
lm pid=211 comm=<name> base=<8hex> pgoff=<8hex> va=<8hex> w0=0b601b3b w1=4ff47063 w2=4ff40763 f=-M-
lm pid=211 memerr=-1
lm_done scanned=57 hits=2
lm_ps 1 init
```

- `w0/w1/w2` are the four bytes at `0x85d630` / `0x85d7d2` / `0x85d7d8` printed **in ascending
  address order**, two hex digits each — matching the existing test's `LIBMPR_STOCK =
  "0b601b3b"` convention, so no endianness ambiguity. Stock: `w0=0b601b3b`, `w1=4ff47063`,
  `w2=4ff40763`. Patched `w0` is `0b601a3b`.
- `memerr=<negative errno>` replaces the `w*` fields when `/proc/<pid>/mem` cannot be opened or
  read; emit it *with* the pid so a permission failure is still attributable.
- `f=` is three slots, `O`/`M`/`C` present or `-`: `libObj.so`, `libMWF.so`, `libmprctrl.so`.
  Append `W` if any libmpr mapping was writable.
- All numbers that are addresses are 8 hex digits; pids and counts are decimal.

### 3.4 Budget and review points

- Stack: `chunk[256] + line[256] + path[32] + out[192]` plus frames — keep the total under 1 KiB
  and reuse buffers; the existing probe already sits near 600 B, so note the figure in the PR.
- Cost: ~33k `open` calls at a few microseconds each, plus a few hundred `read`s per live
  process. Expect well under a second. If it proves slow, switch the pid source to
  `getdents64` on `/proc` (ARM EABI NR 217; `linux_dirent64` on 32-bit ARM is
  `u64 d_ino; s64 d_off; u16 d_reclen; u8 d_type; char d_name[]`, name at offset 19) — but prefer
  brute force, which has no struct-ABI risk.
- Log volume: expect under 300 lines (<10 KB).
- Add `/tmp_bt/mods/libmpr_enum.log` to `FETCH_LOG_PATHS` in `run_a7m3_ram_test.py`.

### 3.5 Selftest — `test_libmpr_enum_unicorn.py`, mirroring the existing harness

Same Unicorn scaffold as `test_open_gate_probe_unicorn.py` (ARM mode, `UC_HOOK_INTR`, path-routed
`open`). Fake a procfs: a dict of path -> bytes, with `open` returning distinct fds and `read`/
`pread64` served from it. Required cases:

1. **Read-only invariant (the important one):** across every case, assert the mod issues **zero**
   `pwrite64` (181), `mprotect` (125), `ptrace` (26), `cacheflush` (0xf0002) syscalls, and never
   opens `/dev/mem`. This is the whole safety argument; assert it mechanically.
2. Single libmpr process (self) -> 1 hit, `w0` stock, correct `va`.
3. Three libmpr processes, one patched (`0b601a3b`) and two stock -> 3 hits, correct per-pid
   words, `hits=3`. Pin the exact expected log text.
4. Nonzero `pgoff` on one mapping -> `va = base + (site - pgoff)` verified.
5. `/proc/<pid>/mem` open or read returns `-EPERM` -> `memerr=-1`, scan continues, no crash.
6. No libmpr anywhere -> `hits=0`, still emits `lm_done`.
7. Overlong maps line (>256 chars, long path) -> no overflow, mapping still parsed.
8. `yama/ptrace_scope` present (`"1\n"`) and absent -> both log forms.
9. A pid whose `maps` exists but is empty (kernel thread) -> counted in `scanned`, not a hit.
10. Flags: a process mapping `libMWF.so` but not libmpr is **not** a hit but still appears in
    `lm_ps`.

Run it against the real `libmpr.so` for the stock-byte expectations (`0x85d630/0x85d7d2/0x85d7d8`),
the way the existing test asserts against real binaries — do not hardcode bytes the file can confirm.

---

## 4. Operator procedure (Phase 1)

Agents do not run camera, USB or sudo. Hand over:

```
cd ~/Downloads/a7iii-mods-private-main/a7iii-mods-private-main
cp .../open_gate_mod/build/OpenGateProbe.mod components/
cp .../libmpr_enum_mod/build/LibmprEnum.mod components/
python3 build_custom_pack.py
sudo .venv/bin/python run_a7m3_ram_test.py --run --yes
```
Then, on the camera:
1. MENU -> Tab7 MODS: **Libmpr Enum** OFF then ON   -> snapshot 1 (clean baseline)
2. **Open Gate Probe** ON                            -> applies Stage A + Stage B
3. **Libmpr Enum** OFF then ON                       -> snapshot 2 (the differential)
4. Record a 4K24p XAVC-S clip, stop
5. **Libmpr Enum** OFF then ON                       -> snapshot 3 (catches record-time processes)
6. `sudo .venv/bin/python run_a7m3_ram_test.py --fetch-logs`
7. Battery pull ~10-15 s to revert (RAM only)
8. `ffprobe -v error -select_streams v:0 -show_entries stream=width,height -of default=noprint_wrappers=1 <clip>.MP4`

## 5. Decision tree on the result

- **Snapshot 2 shows >=2 pids mapping libmpr, ours `w0=0b601a3b` and others `0b601b3b`** ->
  hypothesis 1 **confirmed**. Go to v2: patch `0x85d630` in every listed pid. Codex lane
  (freestanding ptrace, per Reply 13: `ptrace`=26, `wait4`=114, ATTACH=16, PEEKDATA=2,
  POKEDATA=5, DETACH=17; PEEKDATA returns the word via the 4th arg pointer, POKEDATA takes the
  value in the 4th arg; `0x85d630` is 4-aligned). The enum log names the exact pids and bases, so
  v2 does not have to guess. Risk acknowledged: ATTACH briefly freezes the target; RAM-only,
  battery pull recovers.
- **Snapshot 2 shows only our own pid, snapshot 3 shows a new pid** -> the record host is spawned
  per record. v2 must patch at record time, or the lever must move; report before building.
- **Snapshots 2 and 3 both show only our own pid** -> no other process hosts libmpr; COW
  isolation cannot be the explanation -> hypothesis **2**. Next step is the dynamic trace
  (handoff experiment 3): confirm `GetCodecInfoForCodecDrv` is called per-record and in which
  process, and whether `PRM_AVSC_CMD+0x14` carries 5 at the av-cam side. Do not jump to Route F
  before that.
- **Our own pid shows `w0=0b601b3b` in snapshot 2 despite `og_libmpr_on`** -> Stage B's write did
  not persist or targeted a different mapping. Re-examine Stage B before anything else.
- **`memerr=` on other pids** -> cross-process reads are refused; v2's ptrace plan needs
  rethinking (check `lm_yama`) before a line of it is written.

## 6. Rules (unchanged, do not break)

RAM-only, never flash. Never write `0x635d6106` / `0x63957d66` / `0x63957fe2`. `G+0x3c`
(`0x6433ccac`) read-only. This mod writes nothing at all. Operator runs the camera; agents do not
run camera/USB/sudo. The mods repo in `~/Downloads` is an untrusted archive: read-only, run
python with `-I` from a neutral cwd. Claude plans and verifies, codex builds the freestanding C,
operator runs hardware. Verify every claim here against the firmware before it becomes a finding.
