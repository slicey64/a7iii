# Wave 125a — static audit of manager wrappers, row-9 callers, and state writers

**PIPELINE (binding, HANDOFF.md §7a):** Claude does the thinking; Codex does the doing. This report records Codex's firmware disassembly and mechanical cross-reference results. Experiment design, evidence judgement, and verification stay with Claude. The same division applies to the trace entry below.

**[Inferred] Scope:** read-only static pass on A7 III FW 4.04. No module build, `MLV2.TAR` access, Unicorn run, camera operation, or commit. Evidence: commands run for this task.

## Image identity and hook entry

- **[Proven-from-firmware]** The input was `av-cam.bin`, base `0x635c6000`, size 18,449,784 bytes, SHA-256 `e1b0f84e8323005a34b43de6dd0083fca712d2c654f0d9716512e0a54631bbe7`. Evidence: SHA-256 and size of the supplied image.
- **[Proven-from-firmware]** `0x638e616c` is file offset `0x32016c`, is 4-byte aligned, and begins with the whole 4-byte Thumb instruction `push.w {r4,r5,r6,r7,r8,sb,sl,fp,lr}`; bytes `2d e9 f0 4f`, LE u32 `0x4ff0e92d`. Incoming `LR`, `r0`, `r1`, and `r2` are untouched before this instruction. Evidence: `functions.json` CFG span and Thumb disassembly.
- **[Proven-from-firmware]** A `B.W` from `0x638e616c` to trampoline `0x64696060` has displacement `+0x00cafef0` from `site+4`, within Thumb-2's ±16 MiB range. No direct CFG branch targets `site+2` (`0x638e616e`); the all-function aligned-word scan found no words equal to `0x638e616c..0x638e616f`. Evidence: all 112,059 `functions.json` anchors / 2,891,039 decoded instructions and aligned image-word scan.
- **[Inferred]** This is a mechanically hookable entry for a caller-argument trace: the trace can observe entry `LR/r0/r1/r2`, provided a trampoline reproduces the displaced push. The search found no exact PIC formation for the hook address, but computed indirect dispatch is not excluded. Evidence: instruction decode, branch-range calculation, and `picmap.py` scan.

## Wrapper reachability and the bypass

- **[Proven-from-firmware]** The direct CFG calls to `FUN_63930bc4` are at `0x638e61be` (wrapper `0x638e616c`), `0x638e626a` (wrapper `0x638e6214`), and the manager's self-calls at `0x6393161c` and `0x6393168c`. Both self-calls pass `r0=0x1a`. Evidence: full anchored CFG scan and disassembly.
- **[Proven-from-firmware]** `0x638e6214` is a second wrapper and bypasses `0x638e616c`. Its caller `0x6393b8e4` calls it at `0x6393ba64` with `r0=1` and `r1=uxtb(r6)`; `r6` is loaded from a sequence-derived getter result at `0x6393b90a`, and this path has no static range check. In the `r0=1` table at `0x646bc698`, aligned row 9 at file offset `0x10f67b8` is bytes `01 00 00 00 14 00 00 00` (status 1, selector `0x14`); aligned row 37 at `0x10f6b38` is `01 00 00 00 15 00 00 00` (status 1, selector `0x15`). Evidence: CFG disassembly, `gotxref.py`, and aligned row words.
- **[Inferred]** If the runtime index is 9 or 37, wrapper `0x638e6214` can reach the manager with selector `0x14` or `0x15` without passing through `0x638e616c`. Whether that sequence-derived byte takes either value at runtime is unknown. A trace installed only at `0x638e616c` is therefore incomplete for all statically possible `0x14/0x15` calls, though it covers the five specified row-9 call sites. Evidence: static wrapper arguments and row contents; no runtime capture in this pass.
- **[Proven-from-firmware]** Exact-target `gotxref.py` and PIC scans found no stored pointer / PC-relative formation for the queried manager, alternate wrapper, or hook entry; the `recscan.py` manager-row scan found no row-base accesses in its requested range. These are bounded negatives: the GOT-loaded table root is not resolved by that `recscan` row query, and computed indirect dispatch remains unknown. Evidence: `gotxref.py`, `picmap.py`, `picxref.py`, and `recscan.py` queries.

## Five `r1=9` callers

**[Proven-from-firmware]** The wrapper indexes a 0x20-byte row by `r1`, checks row byte `+0`, and passes row dword `+4` as the manager selector. The four calls with `r0=1` select table row 9 (`0x14`). Evidence: wrapper disassembly and aligned descriptor words.

| Call site (file offset; bytes) | Entry args | Local trigger / static interpretation |
|---|---|---|
| **[Proven-from-firmware]** `0x63941a0a` (`0x37ba0a`; `a4 f7 af fb`) in `0x63941720` | `r0=r6, r1=9, r2=r5` | Previous row-`0x16` call at `0x639419dc` must return nonzero; zero branches to `0x63941d66`. `r0` is dynamic, so this site is not statically assigned to `0x14` or `0x15`. |
| **[Proven-from-firmware]** `0x6394260a` (`0x37c60a`; `a3 f7 af fd`) in `0x63942428` | `r0=1, r1=9, r2=0` | Wrapper dispatches only if row-9 status byte is 1. The return is checked at `0x6394260e`; zero logs and exits. Static selector: `0x14`. |
| **[Proven-from-firmware]** `0x63943b04` (`0x37db04`; `a2 f7 32 fb`) in `0x63943864` | `r0=1, r1=9, r2=0` | Same row-status gate; return checked at `0x63943b08`, with zero logging and exit. Static selector: `0x14`. |
| **[Proven-from-firmware]** `0x63949a1a` (`0x383a1a`; `9c f7 a7 fb`) in `0x63949358` | `r0=fp=1, r1=9, r2=r5` | Follows successful row-`0x18` call at `0x639499ec`; zero branches to `0x6394a258`. Static selector: `0x14`. |
| **[Proven-from-firmware]** `0x63949bec` (`0x383bec`; `9c f7 be fa`) in `0x63949358` | `r0=fp=1, r1=9, r2=r5` | Follows successful row-`0x18` call at `0x63949bbe`; zero branches to `0x6394a258`. Static selector: `0x14`. |

- **[Proven-from-firmware]** The two row-9 calls in `0x63949358` both pass `r0=1` and therefore select `0x14`; they do not pair `0x14` with `0x15`. No immediate guard at the five sites reads `0x641f0830`, `0x64653a24`, `0x64653a78`, `0x641f097c`, or `0x641f0988`, or compares against 2160/2048/540/512. Evidence: the four caller CFG spans, wrapper disassembly, table rows, and pointer-loader CFGs.
- **[Inferred]** The runtime value entering the `r6` argument at `0x63941a0a`, the sequence byte feeding wrapper `0x638e6214`, and the runtime schedule reaching any call remain unknown. Evidence: unresolved indirect/upstream value flows in the audited CFGs.

## Writers to the selector, invalidation byte, and bank cursor

- **[Proven-from-firmware]** `0x641f082c` is selector0 and `0x641f0830` is selector1. `FUN_637769c8` initializes both to `-1`: stores at `0x637769fe` (offset `0x1b09fe`, `c6 f8 00 e0`) and `0x63776a0a` (`0x1b0a0a`, `c6 f8 04 e0`). `FUN_63776c18` clears the selected profile on teardown; its selector1 store is `0x63776db8` (`0x1b0db8`, `43 f8 24 20`). `FUN_6377839c` stores its incoming lookup ID by profile at `0x637783e8` (`0x1b23e8`, `46 f8 24 50`), so a lookup miss can actively write `-1` to selector1. Evidence: `picmap.py`, `picxref.py base 0x641f082c`, `gotxref.py`, and CFG disassembly.
- **[Proven-from-firmware]** `FUN_6377839c` has another explicit selector1=`-1` path: after a profile0-change check sees `0x64653a24 != 0` at `0x637783fe`, it clears the flag at `0x6377841a` (`0x1b241a`, `6c 70`) and writes selector1 at `0x6377841c` (`0x1b241c`, `73 60`). Thus `-1` is not written only by init or teardown. Evidence: CFG dataflow and `picxref.py` writer roots.
- **[Proven-from-firmware]** Writers to byte `0x64653a24` are initialization zero at `0x63776a0e` (`0x1b0a0e`, `6c 70`); profile-1 teardown zero at `0x63776da8` (`0x1b0da8`, `35 55`); `FUN_6377839c` clear at `0x6377841a`; and a status-derived 0/1 store at `0x63778436` (`0x1b2436`, `5a 70`). The latter two are byte stores through base `0x64653a23` plus 1. Evidence: `picxref.py`, `gotxref.py`, and CFG disassembly.
- **[Proven-from-firmware]** `0x641f097c` and `0x641f0988` are byte cursor fields at `+8` in per-profile rows based at `0x641f0974 + 0xc*i` (within `apl_bank_ext`, base `0x641f0960`). `FUN_63778838` resets the cursor at `0x63778862` (`0x1b2862`, `11 72`); `FUN_63778934` advances it at `0x63778948` (`0x1b2948`, `0c 72`) and wraps it to zero at `0x63778950` (`0x1b2950`, `0b 72`). The firmware uses `strb` here: the captured 0→1 values are byte cursor state, not width/height words. Evidence: `recscan.py` indexed-row analysis and disassembly.
- **[Inferred]** The 0→1 cursor observations fit the ordinary advance path; these stores have no 2048-specific comparison. Static code shows a lookup miss can write selector1=`-1`, but this pass cannot say which path ran during the supplied shrink clip or whether either value caused the observed behavior. No direct data/table repair is identified by this audit. Evidence: enumerated writers and absence of a shrink/geometry guard on the cursor stores; no runtime trace was made.
- **[Proven-from-firmware]** Nearby PIC roots `0x641f0834`, `0x64653a25`, and `0x64653a27` yielded no additional audited writes to selector1 or the invalidation byte; exact-target GOT queries found no stored pointer words for the checked roots. `recscan.py` was required to resolve the indexed `0x641f097c/0988` stores. These negatives remain bounded by the tools' base/provenance coverage. Evidence: `picmap.py`, `picxref.py`, `gotxref.py`, and `recscan.py` outputs.

## Gate suite

**[Inferred]** All HANDOFF §6 commands were run with `FW` set, plus the requested Wave 56, selector trace, decoder, and static-tool selftests. Evidence: captured command outputs.

| Gate | Result |
|---|---|
| `wave40.py` | **[Inferred] PASS 47/47** |
| `wave45.py` | **[Inferred] PASS 26/26** |
| `wave47.py` | **[Inferred] PASS 16/16** |
| `wave48.py` | **[Inferred] PASS 34/34** |
| `wave49.py` | **[Inferred] PASS 37/37** |
| `wave50.py` | **[Inferred] PASS 33/33** |
| `wave51.py` | **[Inferred] PASS 22/22** |
| `wave52.py` | **[Inferred] PASS 29/29** |
| `wave53.py` | **[Inferred] PASS 15/15** |
| `wave54.py` | **[Inferred] PASS 35/35** |
| `wave55.py` | **[Inferred] PASS 21/21** |
| `wave56.py` | **[Inferred] PASS 35/35** |
| `linux/rt_table.py` | **[Inferred] PASS 37/37** |
| `linux/diff_dump.py` | **[Inferred] PASS**; also reported 37/37 `rt_table` structure checks |
| `linux/extract_result.py` | **[Inferred] PASS 6/6** |
| `m3og.py --selftest` | **[Inferred] PASS; 0 failed** |
| `trace_rt_t14_selector.py selftest` | **[Inferred] PASS 66/66** |
| `decode_yuv_probe.py --selftest` | **[Inferred] PASS** |
| `picmap.py selftest` | **[Inferred] PASS** (tool prints PASS without enumerating a gate count) |
| `picxref.py selftest` | **[Inferred] PASS** |
| `gotxref.py selftest` | **[Inferred] PASS** |
| `recscan.py selftest` | **[Inferred] PASS 15 checks** |

- **[Inferred]** One initial selector-trace invocation used unsupported `--selftest` and exited 2 with usage output; the documented `selftest` subcommand was then run and passed 66/66. No assertion gate remained red. Evidence: both command outputs.

## Outcome and limits

- **[Inferred]** A trace at `0x638e616c` has a clean aligned entry site and captures the five known `r1=9` calls, but it does not cover the static `0x638e6214` bypass that can select either `0x14` or `0x15`. Whether a Wave 125b trace should be broadened or retargeted is an experiment-design decision for Claude under HANDOFF §7a; this pass does not authorize or build a module.
- **[Inferred]** Static writers show selector1=`-1` may be a lookup-miss result and `0x641f097c/0988` are normal profile cursor bytes. They do not determine cause versus symptom for the Wave 124 shrink clip. Runtime lookup inputs, the transient invalidation branch, and exact cursor update timing remain unobserved.
- **[Inferred]** Nothing was built, armed, or touched on the camera; service mode, USB, `sudo`, and firmware writes were not used; no commit was made. This pass cannot show which dynamic lookup path fired under 2048 shrink or what runtime selector byte reached wrapper `0x638e6214`. Evidence: read-only static commands and gate runs only.
