# Stage E — two read-only dump ranges, then the I-cache question that blocks `--hook`

**Two jobs, deliberately in this order. Do job 1 completely and leave it
working before you start job 2, because job 1 is cheap and time-critical and
job 2 may turn out to be deep.** One build at the end covers both, so the hash
re-pinning happens once.

**No camera. No commits.** The operator is away from the kit; nothing here is
run on hardware by you or by them until Claude reviews it.

---

# Job 1 — add two read-only dump ranges (cheap, do this first)

## Why

Wave 60 (`scripts/wave60.py`, 34 gates) shows `FUN_63ced432` builds one block
from **seven** context tables at one index, and that `sgc1_param`'s layout
matches it at **five of seven offsets, three of them uniquely selecting row 19**
across 22 sessions. Two offsets remain untestable and only because we do not
dump their source tables:

| Output offset | Context field | Live base | Stride | Length |
|---|---|---|---:|---:|
| `+0x0fc` | `+0x24` | `0x63e4e79c` | `0x34` | `0x34` |
| `+0x130` | `+0x28` | `0x63e22724` | `0x12` | `0x12` |

Both hold values **constant across all 22 sessions** but appearing **nowhere in
`av-cam.bin`**, so their live content is runtime-built — exactly like `rt_t14`.
Adding them takes the layout evidence to **seven of seven** on the next
read-only session.

Precedent and naming: the DUMP list already carries `rt_t10`/`t14`/`t18`/`t1c`/
`t40`/`t44`, named by the context field offset. Name these **`rt_t24`** and
**`rt_t28`** to match.

## What to do

- Add both ranges to `DUMP` in
  `windows/tools/camera_tests/K2_open_gate/helper/m3og_design.h`, sized for all
  **47 rows**: `rt_t24` = `0x63e4e79c`, `47 * 0x34 = 0x9ac` bytes; `rt_t28` =
  `0x63e22724`, `47 * 0x12 = 0x342` bytes. **Check both against the image
  first** — confirm the extents do not run past the end of real data or overlap
  a neighbouring known table, and say what you checked. If either extent looks
  unsafe, dump only row 19's slice and say why.
- Bump `N_DUMP` on **both** sides of the `#if LEVEL == 1` conditional if the
  ranges apply to both.
- Rebuild the helper, **re-pin every changed SHA-256** in `m3og.py`'s `STEPS`,
  and keep `m3og.py --selftest` green. This is where this task has gone wrong
  before, twice.
- These are **read-only** ranges. They add no write level and no new risk.

## Verified facts — do not re-derive

- Context object `0x641fec38`, fields: `+0x10 = 0x64201608` (`rt_t10`),
  `+0x14 = 0x64200000` (`rt_t14`), `+0x18 = 0x641fece8` (`rt_t18`),
  `+0x1c = 0x6460bb60` (`rt_t1c`), `+0x20 = 0x63e1fef8`,
  `+0x24 = 0x63e4e79c`, `+0x28 = 0x63e22724`, `+0x40 = 0x641ff674` (`rt_t40`),
  `+0x44 = 0x6460b80a` (`rt_t44`); bound 47 at `+0x04`; ID list `0x63e20978` at
  `+0x08`. Read live from `M3K2_20261208T025348Z_context`.
- `sgc1_param` is `0x64326dc4`, `0x144` bytes.

---

# Job 2 — the I-cache question, which blocks `--hook`

## Why this is blocking

Stage C wrote its own operator note in `linux/vtotal_bias_stage2.sh`:

> *"the helper writes executable bytes through /dev/mem pread/pwrite but has no
> explicit instruction-cache synchronization. Treat `--hook` as blocked until
> Claude reviews that platform path."*

That was the right call. The logger writes a 396-byte interposer to
`0x648672e0` and then repoints `0x646bb260` at it. On a Cortex-A5 with split
I/D caches, the written bytes can sit in the D-cache while the instruction fetch
still sees stale lines — so the core may execute garbage at the moment the
redirect goes live. On a sensor-drive path that faults inside the camera core
rather than returning a wrong number. **The operator has one camera.**

The offline Unicorn harness cannot model any of this and does not claim to.

## Questions, in priority order

1. **How does the film-sim pack handle this?** It performs the same class of
   write — code into the LIRO tail through `/dev/mem` — and reportedly works on
   this firmware, which is the single most relevant precedent we have. Find
   what it does between writing code and activating the redirect: a cache
   maintenance call, a syscall, a deliberate delay, a different mapping, or
   nothing at all. If it does nothing and works, say so plainly and explain what
   that implies. `HOOK_MECHANISM.md` and `PROVENANCE.json` record where the pack
   material lives.
2. **Is the LIRO tail mapped cacheable at all?** If that memory is device or
   non-cacheable from the camera core's view, the concern largely evaporates.
   Look for the MMU/MPU table setup in `av-cam.bin` and determine the attributes
   for `0x6481b300`–`0x648c5ffd`. If you cannot locate the tables, say so rather
   than guessing — an unresolved answer here is a legitimate result.
   Suggestive but **not** decisive prior evidence: Wave 59 found the window is
   not byte-stable (~5% flicker, all `0xAA`-family) across a restart. Do not
   over-read that; flicker is consistent with live DRAM used as scratch, not
   specifically with a cache attribute.
3. **Which side's caches actually matter?** The write comes from the Linux side
   via `/dev/mem`; the execution happens on the camera core. Establish whether
   these are separate cores with separate caches and what, if anything, makes a
   write visible across that boundary. This determines whether cache maintenance
   on the Linux side would even help.
4. **If a fix is needed, what is the minimal safe one?** Options to assess, with
   a recommendation: cache maintenance from the helper; writing the code and
   letting time/eviction pass before the redirect; choosing a non-cacheable
   window; or concluding it cannot be made safe from `/dev/mem` alone. If a
   helper change is needed, implement it in `m3og.c`, build it in the same build
   as job 1, and re-pin.

## The honest stop, and it matters more than usual here

If you cannot establish the cache behaviour with evidence, **say so and
recommend `--hook` stay blocked.** Do not reason from "the pack probably does
something similar" to a green light. A confident-sounding but unevidenced
clearance here is the most expensive mistake available in this project — it ends
with a faulted camera core on the operator's only body. An honest "unresolved,
stay blocked" is a complete and successful answer to job 2.

Do **not** change the `--hook` blocking note in `vtotal_bias_stage2.sh` to say
it is cleared. Claude reviews your evidence and decides that; you supply the
evidence.

---

## Output

`research/deep_analysis/ICACHE_AND_DUMP_RANGES.md`, every claim tagged
`[Proven-from-firmware]` or `[Inferred]` with its evidence, containing:

1. **Job 1:** the two ranges added, the extent checks you ran, the rebuilt
   hashes, and confirmation `m3og.py --selftest` is green.
2. **Job 2:** findings per question, ending with a section titled exactly
   `## Verdict on --hook` giving one of:
   - `SAFE AS BUILT` — with the evidence that makes it so
   - `NEEDS FIX` — with the fix implemented and built
   - `UNRESOLVED — STAY BLOCKED` — with what evidence would settle it

Run the FULL section-6 gate suite including `wave56`–`wave60`,
`trace_rt_t14_selector.py`, `hook_harness.py` and `m3og.py --selftest`, and
report every result. Do not commit.
