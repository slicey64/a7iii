# Wave 123d — Option B cold-window scan (2026-12-15)

**PIPELINE (binding, HANDOFF.md §7a):** Claude does the thinking; Codex does the doing. This report records Codex's read-only static scans and disassembly. Experiment design, evidence judgement, and verification stay with Claude.

## Result

- **[Proven-from-firmware]** The scanned `av-cam.bin` matches the requested identity: base `0x635c6000`, size `18,449,784` bytes, SHA-256 `e1b0f84e8323005a34b43de6dd0083fca712d2c654f0d9716512e0a54631bbe7`. Evidence: `stat` and SHA-256 of the target image.
- **[Proven-from-firmware]** All complete 0x400 windows wholly within Option B's `0x64695000..0x64695eff` search interval are static-zero, inside `0x64045400..0x64696c00`, and within Thumb-2 `B.W` range of hook `0x63777828`. Evidence: byte-range checks and interval arithmetic in this scan.
- **[Inferred]** No 0x400 window in the requested band can meet criterion 3. The full GOT census has a largest pointer-free gap of only `0x17f` bytes (`0x646957c9..0x64695947`), smaller than 0x400; every 0x400 span therefore contains at least one GOT-held value. Evidence: full-image `gotxref.scan` below and the acceptance rule.
- **[Inferred]** The broader Track 1 interval `0x64694c00..0x64695eff` also has no 0x400 GOT-free gap: its largest gap between stored values is `0x3e1` bytes (`0x64694ddd..0x646951bd`), and that gap is itself crossed by the `memcpy` at `0x63bfe8fa`. Evidence: the complete GOT target list in Appendix A and the copy extent below.
- **[Proven-from-firmware]** Two independently traced writers cross the otherwise attractive windows: a resolved `memcpy` into `0x64694fd5..0x646951bc`, plus GOT-rooted copy/fill calls in `0x636bb510` into the `0x646954e8..0x64695b5b` neighborhood. Evidence: `recscan.py copies`, GOT slot values, and Thumb disassembly at `0x636bb624..0x636bb78a`.
- **[Inferred]** **No window is recommended or marked CLEAR.** The closest sparse candidate below still has three GOT targets, direct copy writes, and unresolved indexed PIC references. Do not use this scan as clearance for a build. Evidence: candidate table, full reference census, and the task's seven acceptance criteria.

## Full reference census

- **[Proven-from-firmware]** The full `gotxref.scan` covered 33,358 loader rows. In `0x64694c00..0x64695eff`, 444 rows from 136 GOT slots hold values in the interval; in the actual `0x64695000..0x64695eff` Option B band, 364 rows from 65 slots hold values there. A separate scan read image words only at 4-byte-aligned addresses. Evidence: `gotxref.scan` over `functions.json` and the pinned image.
- **[Proven-from-firmware]** The aligned-word cross-check found 745 image words whose values land in the broader `0x64694c00..0x64696bff` interval; per candidate it found 85 words/33 distinct values for `0x64695000..0x646953ff`, 35/22 for `0x64695400..0x646957ff`, 33/20 for the shifted `0x64695520..0x6469591f`, and 13/13 for `0x64695800..0x64695bff`. These are image-word hits, not an assertion that every word is a GOT slot. Evidence: aligned `<I` reads over every 4-byte offset in the image.
- **[Proven-from-firmware]** The full `picmap.scan` produced 111,335 PIC resolutions / 36,034 distinct targets; 133 resolutions (21 distinct targets) land in `0x64695000..0x64695eff`. Evidence: `picmap.scan` over all indexed functions.
- **[Proven-from-firmware]** The full `picxref.analyse` scan covered 112,059 functions and 117,986 formed-base records. Concrete byte accesses intersecting `0x64695000..0x64695eff` total 171 rows across 18 bases. Their bases and maximum known offsets are: `0x646951bd+0`, `0x646951d3+0`, `0x64695273+1`, `0x64695283+0`, `0x64695284+0`, `0x64695285+0`, `0x64695286+0`, `0x64695295+0`, `0x64695296+6`, `0x646952be+0`, `0x646952bf+0`, `0x646952c0+0`, `0x646952c1+0xb`, `0x646952ef+0`, `0x646952f0+0`, `0x646952f1+0x19`, `0x64695310+0`, and `0x64695311+2`. Evidence: full `picxref` scan with getter and argument-thunk handling.
- **[Proven-from-firmware]** Nine register-indexed PIC accesses have no statically bounded offset, using bases `0x646951d7` (3), `0x64695275` (1), `0x646952b0` (1), `0x646952c1` (3), and `0x646952f1` (1). Their functions include `0x63c04430`, `0x63c06248`, `0x63c06650`, `0x63c08f90`, `0x63c0944c`, `0x63c08724`, `0x63c0b420`, and `0x63c0a62c`. Evidence: `picxref.analyse` access rows with a register index and unresolved offset.
- **[Proven-from-firmware]** The last nearby bounded PIC object before `0x64695400` is base `0x64695311`, whose observed accesses end at `0x64695313`. The closest earlier larger object is base `0x64694ded`, whose observed envelope ends at `0x64694fd4`. Evidence: `picxref` access extents.
- **[Proven-from-firmware]** The registered test callback from Wave 123c fills `0x646961a0` with zero and `0x646963a0` with `0xde`, 0x200 bytes each; those destinations lie outside this Option B band. No same-callback 0x200-stride sibling destination was found inside `0x64695000..0x64695eff`. Evidence: `WAVE123C_REPORT.md`, callback disassembly, GOT census, and the writer sweep. This does not establish absence of unrelated or unresolved writers.

## Ranked candidate windows

`GOT` counts below are full-image loader rows / distinct slots / distinct stored target values inside each interval. The direct GOT-rooted calls matter because `recscan.py` documents that its symbolic base tracking does not resolve values arriving through a global.

| Rank | Candidate, inclusive | Static zero / range / `B.W` displacement | Full GOT and PIC result | Fill/copy and preceding extent | Verdict |
|---:|---|---|---|---|---|
| 1 | `0x64695520..0x6469591f` | **[Proven-from-firmware]** 0x400 zero bytes; mappable; `+0xf1dcf8` from hook. | **[Proven-from-firmware]** GOT: 101 loader rows, 3 slots/values: `0x64757b98→0x64695618` (8 loaders), `0x64757d48→0x64695698` (30), `0x647593a0→0x646957c8` (63). No bounded PIC access intersects this exact interval; unbounded indexed accesses from `0x646952c1` and `0x646952f1` remain. | **[Proven-from-firmware]** `0x636bb510` writes at `0x64695518` with `memcpy` length `0xff`, `0x64695618` with `memcpy` or `memset` length `0x80`, and `0x64695698` with `memcpy` or `memset` length `0x130`. The first spans into this window by `0xf7` bytes. The nearest preceding GOT target `0x64695518` therefore has a proven extent through `0x64695616`, crossing the candidate base. | **[Inferred] RESIDUAL RISK — reject.** Fails GOT, writer, and preceding-extent criteria. |
| 2 | `0x64695400..0x646957ff` | **[Proven-from-firmware]** 0x400 zero bytes; mappable; `+0xf1dbd8`. | **[Proven-from-firmware]** GOT: 105 rows, 5 slots/values: `0x64756320→0x646954e8` (3), `0x64756600→0x64695518` (1), `0x64757b98→0x64695618` (8), `0x64757d48→0x64695698` (30), `0x647593a0→0x646957c8` (63). No bounded PIC access lands in the interval; nearby unknown-index bases remain unbounded. | **[Proven-from-firmware]** A preceding GOT target `0x646953e8` is the destination of `memcpy` at `0x636bb766`, length `0xff`, ending at `0x646954e6` and overlapping this candidate by `0xe7` bytes. `0x636bb510` also stores `0x30` bytes through `0x646954e8`, copies `0xff` bytes to `0x64695518`, and copies/fills `0x80` bytes at `0x64695618` and `0x130` bytes at `0x64695698`. The nearest bounded PIC base `0x64695311` ends at `0x64695313`. | **[Inferred] RESIDUAL RISK — reject.** GOT references and confirmed writes enter the interval. |
| 3 | `0x64695800..0x64695bff` | **[Proven-from-firmware]** 0x400 zero bytes; mappable; `+0xf1dfd8`. | **[Proven-from-firmware]** GOT: 98 rows, 12 slots/values: `0x647599f0→0x64695948`, `0x6475a0c8→0x646959c8`, `0x6475a7b4→0x64695a08`, `0x6475b190→0x64695a14`, `0x6475b64c→0x64695b14`, `0x6475e2ac→0x64695b5c`, `0x647591f0→0x64695bdc`, `0x6475dbe8→0x64695bde`, `0x64754170→0x64695be0`, `0x64754710→0x64695be1`, `0x64755df0→0x64695be7`, `0x64756740→0x64695be8`. No bounded PIC access intersects; nearby unknown-index bases remain unbounded. | **[Proven-from-firmware]** `0x636bb510` copies or zero-fills `0x80` bytes at `0x64695948`, copies `0xff` bytes at `0x64695a14`, and zero-fills `0x48` bytes at `0x64695b14`. The nearest preceding GOT target `0x646957c8` has no proven maximum access extent. | **[Inferred] RESIDUAL RISK — reject.** GOT references and confirmed writes enter the interval. |
| 4 | `0x64695000..0x646953ff` | **[Proven-from-firmware]** 0x400 zero bytes; mappable; `+0xf1d7d8`. | **[Proven-from-firmware]** GOT: 104 rows, 33 slots/values. Concrete PIC accesses: 171 rows across 18 bases in the full band; these fall in this low window. The five unknown-index bases listed above add unbounded risk. | **[Proven-from-firmware]** `recscan.py` finds `memcpy` at `0x63bfe8fa`, function `0x63bfe8dc`, from `0x64694ded` to `0x64694fd5`, length `0x1e8`; destination ends at `0x646951bc`, overlapping this candidate by `0x1bd` bytes. `functions.json` caller chain is `0x639526ac→0x63dcae3e→0x63c02f44→0x63dc9eaa→0x63bfe8dc`; Movie/Menu reachability is unresolved. | **[Inferred] RESIDUAL RISK — reject.** GOT, PIC, and copy criteria fail. |

### Writer detail and tool limits

- **[Proven-from-firmware]** Reproduction command `FW=<pinned image> python3 -B research/deep_analysis/scripts/recscan.py copies 0x1e8 --range 0x63bfe8dc 0x63bfe8dd` reports the `0x64694fd5` destination above. A full known-`COPY_FNS` sweep found no other statically resolved `memcpy`/`memset` destination in the band.
- **[Proven-from-firmware]** A GOT-rooted disassembly audit found additional calls that this `recscan` sweep cannot resolve: `0x636bb752` loads `0x64695518` for `memcpy` at `0x636bb758` (`0xff` bytes); `0x636bb760` loads `0x646953e8` for `memcpy` at `0x636bb766` (`0xff` bytes); and earlier loads at `0x636bb58e`/`0x636bb598` provide destinations `0x64695698`/`0x64695618`, written for `0x130`/`0x80` bytes by either `memcpy` or `memset` paths. Later, `0x636bb76e` loads `0x64695a14` for a `0xff`-byte `memcpy`, and `0x636bb786..0x636bb78a` loads `0x64695b14` for a `0x48`-byte `memset`. Evidence: GOT slots `0x64755554`, `0x64756600`, `0x64757b98`, `0x64757d48`, `0x6475b190`, `0x6475b64c`, and Thumb disassembly of function `0x636bb510`.
- **[Proven-from-firmware]** The direct caller recorded for `0x636bb510` is `0x637283e8`; neither `functions.json` nor the bounded caller trace proves this path unreachable in Movie/Menu. Evidence: `functions.json` caller metadata and the call sites above.
- **[Inferred]** The `recscan` negative result cannot clear GOT-rooted writers: its documented provenance model leaves bases arriving through a global unresolved. The manually decoded writes above are sufficient to reject the affected windows without inferring callback reachability. Evidence: `scripts/recscan.py` module note and function `0x636bb510` disassembly.

## Out-of-band alternative and executability

- **[Inferred]** Track 3's coarse scan proposed `0x64653e00..0x646794ff` as a large zero / apparent-reference-free stretch. It is not a candidate cleared by this report: the preceding PIC base `0x64653d4c` has zero reported accesses, so it supplies no extent bound; full PIC-envelope, writer, and test-family audits were not completed for that stretch. Evidence: Track 3's report and `picxref.py base 0x64653d4c` result.
- **[Inferred]** The trampoline region is executable according to the supplied ground truth and prior probe layout at `0x64696414`; this scan does not prove executable permissions or runtime mapping for every address in the zero-fill range. Evidence: task ground truth and `WAVE121_REPORT.md` trampoline layout.
- **[Inferred]** Static scans cannot show whether any identified loader or writer runs during Movie 4K standby/REC/STOP or Menu navigation, what the unresolved indexed PIC accesses can reach, or whether any candidate remains zero at a future arm time. No live-camera conclusion follows from these scans. Evidence: unknown-offset accesses, unresolved callers, and read-only scope.

## Required offline gate suite

**[Inferred]** All 22 offline selftest commands completed with exit code 0; no gate failed. The run included every command in HANDOFF.md §6, plus `wave56.py`, `scripts/trace_rt_t14_selector.py`, and the static-tool/decoder selftests listed here. Evidence: captured subprocess results for this report.

| Gate | Result |
|---|---:|
| `wave40.py selftest` | PASS — 47/47 |
| `wave45.py selftest` | PASS — 26/26 |
| `wave47.py selftest` | PASS — 16/16 |
| `wave48.py selftest` | PASS — 34/34 |
| `wave49.py selftest` | PASS — 37/37 |
| `wave50.py selftest` | PASS — 33/33 |
| `wave51.py selftest` | PASS — 22/22 |
| `wave52.py selftest` | PASS — 29/29 |
| `wave53.py selftest` | PASS — 15/15 |
| `wave54.py selftest` | PASS — 35/35 |
| `wave55.py selftest` | PASS — 21/21 |
| `wave56.py selftest` | PASS — 35/35 |
| `linux/rt_table.py --selftest` | PASS — 37/37 |
| `linux/diff_dump.py --selftest` | PASS |
| `linux/extract_result.py --selftest` | PASS — 6/6 |
| `m3og.py --selftest` | PASS — 0 failed |
| `scripts/trace_rt_t14_selector.py selftest` | PASS — 66/66 |
| `scripts/decode_yuv_probe.py --selftest` | PASS |
| `scripts/picmap.py selftest` | PASS |
| `scripts/picxref.py selftest` | PASS |
| `scripts/gotxref.py selftest` | PASS — 6 gates |
| `scripts/recscan.py selftest` | PASS — 15/15 |

## Scope and stop point

- **[Inferred]** Nothing was built or armed; no camera was touched; no service mode, USB, or `sudo` was used; and no firmware, live memory, or `.text` was written. Only the requested research report and trace documentation were written. Evidence: this pass's commands and worktree review.
- **[Inferred]** No `waveNN.py` or `FINDINGS.md` section was added, and no commit was made. The next step is external review followed by a separate brief if the operator chooses another allocation candidate. Evidence: task scope and the files changed by this pass.

## Appendix A — complete GOT loader rows for the requested census band

**[Proven-from-firmware]** The following table records each GOT slot, its stored value, and every loader as `function@site`; it is the full `gotxref.scan` result for `0x64694c00..0x64695eff`. It contains 444 rows from 136 slot/value pairs.


| GOT slot | Stored value | Loaders (`function@site`) |
|---|---|---|
| `0x64756ee4` | `0x64694c35` | 0x63bf0194@0x63bf0412 |
| `0x6475bf7c` | `0x64694c36` | 0x63bf0194@0x63bf03a8 |
| `0x64759934` | `0x64694c37` | 0x63bef27c@0x63bef3aa |
| `0x6475bbd8` | `0x64694c39` | 0x63bf0194@0x63bf0388 |
| `0x6475457c` | `0x64694c3a` | 0x63bef7e0@0x63befc52 |
| `0x64755308` | `0x64694c3b` | 0x63bef27c@0x63bef3d2 |
| `0x6475a2e8` | `0x64694c3d` | 0x63bf0194@0x63bf0402 |
| `0x64754dd0` | `0x64694c41` | 0x63bf0194@0x63bf0444 |
| `0x6475848c` | `0x64694c42` | 0x63beecb8@0x63beecf0 |
| `0x647556a8` | `0x64694c47` | 0x63beecb8@0x63beeccc |
| `0x64753fc8` | `0x64694c48` | 0x63beef48@0x63beef96 |
| `0x647593f0` | `0x64694c4e` | 0x63beecb8@0x63beecfa |
| `0x64754234` | `0x64694c4f` | 0x63bf0194@0x63bf03f0 |
| `0x6475d58c` | `0x64694c53` | 0x63beef48@0x63beefa0 |
| `0x6475aa60` | `0x64694c57` | 0x63bf0194@0x63bf0430 |
| `0x64754f0c` | `0x64694c59` | 0x63bf0194@0x63bf0476 |
| `0x6475e11c` | `0x64694c5a` | 0x63bf0194@0x63bf037e |
| `0x647539d8` | `0x64694c5e` | 0x63bf0194@0x63bf0394 |
| `0x64754048` | `0x64694c61` | 0x63bf0194@0x63bf039e |
| `0x6475aea0` | `0x64694c62` | 0x63bf0194@0x63bf03de |
| `0x6475d7d4` | `0x64694c64` | 0x63bef27c@0x63bef462 |
| `0x64759b1c` | `0x64694c65` | 0x63beecb8@0x63beecc2 |
| `0x647539ac` | `0x64694c68` | 0x63bef27c@0x63bef33c |
| `0x647539f0` | `0x64694c6a` | 0x63bf0194@0x63bf03cc |
| `0x6475e218` | `0x64694c6c` | 0x63bf0194@0x63bf0456 |
| `0x64756fb4` | `0x64694c6e` | 0x63befce8@0x63befd62 |
| `0x6475e138` | `0x64694c6f` | 0x63bf09e8@0x63bf09f6 |
| `0x6475bda4` | `0x64694c70` | 0x63bf0a54@0x63bf0a6a |
| `0x647595b0` | `0x64694c71` | 0x63bf09e8@0x63bf09ee |
| `0x6475c470` | `0x64694c72` | 0x63bf0a54@0x63bf0a62 |
| `0x64754224` | `0x64694c73` | 0x63bf09e8@0x63bf0a26 |
| `0x64757014` | `0x64694c74` | 0x63bf0a54@0x63bf0a5a |
| `0x64756104` | `0x64694c75` | 0x63bf09e8@0x63bf0a1e |
| `0x6475a1dc` | `0x64694c76` | 0x63bf0a54@0x63bf0a92 |
| `0x647559fc` | `0x64694c77` | 0x63bf09e8@0x63bf0a16 |
| `0x6475a2cc` | `0x64694c78` | 0x63bf0a54@0x63bf0a8a |
| `0x64759adc` | `0x64694c79` | 0x63bf09e8@0x63bf0a0e |
| `0x64759ef0` | `0x64694c7a` | 0x63bf0a54@0x63bf0a82 |
| `0x647569ec` | `0x64694c7b` | 0x63bf0a54@0x63bf0a7a |
| `0x64755cb8` | `0x64694c7c` | 0x63bf09e8@0x63bf0a06 |
| `0x64755b70` | `0x64694c7d` | 0x63bf09e8@0x63bf09fe |
| `0x64759cac` | `0x64694c7e` | 0x63bf0a54@0x63bf0a72 |
| `0x647593d8` | `0x64694caa` | 0x63bf1e44@0x63bf1e90 |
| `0x64756594` | `0x64694cab` | 0x63bf4ef4@0x63bf4f7e |
| `0x6475cf00` | `0x64694cac` | 0x63bf1e44@0x63bf1ef0 |
| `0x647543a4` | `0x64694cad` | 0x63bf35c4@0x63bf35d2 |
| `0x6475a4a0` | `0x64694cae` | 0x63bf1e44@0x63bf1eb8 |
| `0x6475dbe4` | `0x64694caf` | 0x63bf35c4@0x63bf3618 |
| `0x64757370` | `0x64694cb0` | 0x63bf1e44@0x63bf1ea2 |
| `0x647595f8` | `0x64694cb1` | 0x63bf35c4@0x63bf35f6 |
| `0x6475abfc` | `0x64694cb5` | 0x63bf3828@0x63bf383a |
| `0x6475a378` | `0x64694cbf` | 0x63bf6614@0x63bf6b7e |
| `0x64756164` | `0x64694cc1` | 0x63bf6614@0x63bf6b74 |
| `0x64753da8` | `0x64694cc2` | 0x63bf6614@0x63bf6b9c |
| `0x64754ab8` | `0x64694cc4` | 0x63bf6614@0x63bf6bc0 |
| `0x64758354` | `0x64694cc6` | 0x63bf6614@0x63bf6b42 |
| `0x64755304` | `0x64694cc7` | 0x63bf6614@0x63bf6b4c |
| `0x6475840c` | `0x64694cc8` | 0x63bf6614@0x63bf6ba6 |
| `0x6475a964` | `0x64694cc9` | 0x63bf6614@0x63bf6bb0 |
| `0x64757ca0` | `0x64694cca` | 0x63bf6614@0x63bf6bba |
| `0x6475cac4` | `0x64694ccb` | 0x63bf6614@0x63bf6b6a |
| `0x64755c90` | `0x64694ccc` | 0x63bf6614@0x63bf6b56 |
| `0x6475dae4` | `0x64694cce` | 0x63bf6614@0x63bf6b60 |
| `0x6475e16c` | `0x64694ccf` | 0x63bf6614@0x63bf6b92 |
| `0x6475d4f8` | `0x64694cd0` | 0x63bf6614@0x63bf6b88 |
| `0x64756570` | `0x64694dd3` | 0x63bfac24@0x63bfac32, 0x63bfafec@0x63bfb010, 0x63bfafec@0x63bfb112 |
| `0x647562f0` | `0x64694dd7` | 0x635e21f8@0x635e222a, 0x63bfae9c@0x63bfaed0, 0x63bfafec@0x63bfaff6, 0x63bfb26c@0x63bfb276 |
| `0x6475dcbc` | `0x64694dd8` | 0x635e21f8@0x635e2236 |
| `0x64753c64` | `0x64694dd9` | 0x635e21f8@0x635e2242, 0x63bfafec@0x63bfb0a6, 0x63bfafec@0x63bfb132, 0x63bfafec@0x63bfb1b8, 0x63bfb26c@0x63bfb2e2 |
| `0x6475a1ac` | `0x64694ddb` | 0x63bf7ad8@0x63bf7ade |
| `0x64758384` | `0x64694ddc` | 0x63bfbc90@0x63bfbdb4 |
| `0x647562d8` | `0x646951be` | 0x63bfdad4@0x63bfdb12, 0x63c00428@0x63c0097c |
| `0x6475cec0` | `0x646951bf` | 0x63bfdad4@0x63bfdafa, 0x63c00428@0x63c0099a |
| `0x6475b2fc` | `0x646951c0` | 0x63bfdad4@0x63bfdb0a, 0x63c00428@0x63c00946 |
| `0x6475b81c` | `0x646951c1` | 0x63bfdad4@0x63bfdae2, 0x63c00428@0x63c0095a |
| `0x64755478` | `0x646951c2` | 0x63bfd7d4@0x63bfd7e6, 0x63bfdad4@0x63bfdb02, 0x63bfdbec@0x63bfdc26, 0x63c00428@0x63c00922 |
| `0x64755134` | `0x646951c3` | 0x63bfd81c@0x63bfd83c |
| `0x64754d30` | `0x646951cf` | 0x63bfdad4@0x63bfdaf2, 0x63c00428@0x63c00952 |
| `0x64753c60` | `0x646951d0` | 0x63bfd7d4@0x63bfd7ee, 0x63bfdb90@0x63bfdbca, 0x63c00428@0x63c00916 |
| `0x64759a68` | `0x646951d1` | 0x63bfd7d4@0x63bfd7de, 0x63bfdad4@0x63bfdaea, 0x63bfdbec@0x63bfdc0a, 0x63c00428@0x63c0092e |
| `0x64757f78` | `0x646951d2` | 0x63bfdad4@0x63bfdada, 0x63c00428@0x63c0093a |
| `0x6475731c` | `0x646951d4` | 0x63c04430@0x63c0443c |
| `0x6475b8d0` | `0x646951d5` | 0x63c04408@0x63c0440e, 0x63c060f0@0x63c060fa |
| `0x6475460c` | `0x646951d6` | 0x63c044cc@0x63c044e6, 0x63c060b8@0x63c060c2 |
| `0x6475794c` | `0x64695287` | 0x63c0aac8@0x63c0ab1c, 0x63c0ab50@0x63c0abfc, 0x63c0ad1c@0x63c0ad2a |
| `0x6475bb9c` | `0x64695289` | 0x63c08108@0x63c0811c, 0x63c08724@0x63c0873a, 0x63c09040@0x63c09054, 0x63c093b0@0x63c093b6, 0x63c0aa34@0x63c0aa3c |
| `0x6475a208` | `0x646952cf` | 0x63c07f70@0x63c07f78, 0x63c07fb8@0x63c07fc0, 0x63c08108@0x63c08112, 0x63c08404@0x63c08412, 0x63c08460@0x63c08470, 0x63c084f0@0x63c08500, 0x63c08608@0x63c08616, 0x63c08724@0x63c08b70, 0x63c08c84@0x63c08cb0, 0x63c09140@0x63c09182, 0x63c0a1dc@0x63c0a248, 0x63c0a3b8@0x63c0a468, 0x63c0a62c@0x63c0a664, 0x63c0a62c@0x63c0a68a, 0x63c0a62c@0x63c0a69e, 0x63c0a62c@0x63c0a7d4, 0x63c0b43c@0x63c0b442, 0x63c0b470@0x63c0b47a, 0x63c0b4ac@0x63c0b4b2, 0x63c0b530@0x63c0b540, 0x63c0b59c@0x63c0b5d0, 0x63c0b694@0x63c0b69a, 0x63c0b6ac@0x63c0b6b2 |
| `0x64757118` | `0x6469530b` | 0x63c08108@0x63c08126, 0x63c08724@0x63c0875e, 0x63c09040@0x63c0911a |
| `0x647582ec` | `0x6469530f` | 0x63c08108@0x63c08148, 0x63c08724@0x63c08738, 0x63c09140@0x63c09198 |
| `0x64759c2c` | `0x64695314` | 0x63c03ec4@0x63c03f14 |
| `0x6475730c` | `0x64695315` | 0x63c07e38@0x63c07e44, 0x63c07e80@0x63c07e8c |
| `0x647592d8` | `0x64695316` | 0x63c0c148@0x63c0c154 |
| `0x64757c28` | `0x64695317` | 0x63c07f70@0x63c07f7a |
| `0x64755988` | `0x64695318` | 0x63c07fb8@0x63c07fc2 |
| `0x6475cda4` | `0x64695319` | 0x63c06ea8@0x63c06eb8 |
| `0x64755d0c` | `0x6469531a` | 0x63c0a02c@0x63c0a052 |
| `0x6475c6d8` | `0x6469531b` | 0x63c0416c@0x63c041f8 |
| `0x6475835c` | `0x6469531c` | 0x63c0a17c@0x63c0a1a2 |
| `0x6475dab4` | `0x6469531d` | 0x63c03d94@0x63c03d9c, 0x63c03e4c@0x63c03e52 |
| `0x64757114` | `0x6469532d` | 0x63c03ec4@0x63c03f22, 0x63c040c4@0x63c0412e, 0x63c0416c@0x63c041d0, 0x63c07320@0x63c0734a, 0x63c0837c@0x63c08394, 0x63c084f0@0x63c085b6, 0x63c09140@0x63c092c0, 0x63c0bbe8@0x63c0bbf8, 0x63c0bc44@0x63c0bc54, 0x63c0bc70@0x63c0bc7e, 0x63c0bc98@0x63c0bca8 |
| `0x647541e4` | `0x64695335` | 0x635e2c28@0x635e2c72, 0x635e2ea0@0x635e2ec4 |
| `0x647543e4` | `0x64695338` | 0x636ba798@0x636ba7fa, 0x636ba870@0x636ba8e0, 0x636bada4@0x636bae9e, 0x636bb510@0x636bb6dc, 0x636bf6e4@0x636bf9b0, 0x636bfacc@0x636bfaec, 0x636c01b8@0x636c01e0, 0x636c1224@0x636c1246, 0x636c478c@0x636c49c2 |
| `0x6475527c` | `0x646953b8` | 0x636bada4@0x636bae2c, 0x636bb510@0x636bb602, 0x636bb510@0x636bb6a0 |
| `0x64755554` | `0x646953e8` | 0x636bb510@0x636bb760 |
| `0x64756320` | `0x646954e8` | 0x636bada4@0x636bae42, 0x636bb510@0x636bb624, 0x636bb510@0x636bb6ac |
| `0x64756600` | `0x64695518` | 0x636bb510@0x636bb752 |
| `0x64757b98` | `0x64695618` | 0x636ba114@0x636ba12a, 0x636ba188@0x636ba1ae, 0x636ba33c@0x636ba43c, 0x636ba4dc@0x636ba55e, 0x636ba69c@0x636ba702, 0x636ba9e0@0x636baa62, 0x636bada4@0x636badfa, 0x636bb510@0x636bb598 |
| `0x64757d48` | `0x64695698` | 0x636b7b6c@0x636b7b72, 0x636b7ba4@0x636b7baa, 0x636b7bec@0x636b7bf2, 0x636b7c24@0x636b7c2a, 0x636b7d8c@0x636b7da0, 0x636b7fc4@0x636b8080, 0x636ba114@0x636ba120, 0x636ba16c@0x636ba172, 0x636ba33c@0x636ba36e, 0x636ba4dc@0x636ba50c, 0x636ba69c@0x636ba6bc, 0x636ba9e0@0x636baa10, 0x636baba0@0x636baba8, 0x636bada4@0x636badc8, 0x636bafc0@0x636bafc6, 0x636bb510@0x636bb58e, 0x636bd010@0x636bd022, 0x636bf37c@0x636bf38c, 0x636bf578@0x636bf580, 0x636bfb24@0x636bfb2e, 0x636c0d38@0x636c0d70, 0x636c0f48@0x636c0f8a, 0x636c12fc@0x636c130c, 0x636c18ec@0x636c191c, 0x636c1a60@0x636c1a9a, 0x636c2774@0x636c27a8, 0x636c3248@0x636c3270, 0x636c3d54@0x636c3d9c, 0x636c3d54@0x636c44da, 0x636c478c@0x636c47a2 |
| `0x647593a0` | `0x646957c8` | 0x636b7b88@0x636b7b8e, 0x636b7bd0@0x636b7bd6, 0x636b7c08@0x636b7c0e, 0x636b7c40@0x636b7c46, 0x636b7c5c@0x636b7c72, 0x636b7fc4@0x636b809e, 0x636ba77c@0x636ba782, 0x636ba798@0x636ba7b8, 0x636ba870@0x636ba89e, 0x636baba0@0x636babee, 0x636bada4@0x636badba, 0x636baf30@0x636baf36, 0x636bb510@0x636bb6d0, 0x636bbbf0@0x636bbc4c, 0x636bbbf0@0x636bbc7a, 0x636bbbf0@0x636bbcb2, 0x636bd168@0x636bd182, 0x636bd1d4@0x636bd1ee, 0x636bd25c@0x636bd26c, 0x636bd324@0x636bd340, 0x636bd38c@0x636bd398, 0x636bd3c8@0x636bd3ce, 0x636bd528@0x636bd530, 0x636bd55c@0x636bd562, 0x636bd5a0@0x636bd5a6, 0x636bd5e4@0x636bd61e, 0x636bd5e4@0x636bd648, 0x636bd6b8@0x636bd6c0, 0x636bd7ac@0x636bd7b4, 0x636bda1c@0x636bda30, 0x636bda94@0x636bdaa8, 0x636bf05c@0x636bf072, 0x636bf5fc@0x636bf626, 0x636bf6e4@0x636bf742, 0x636bf6e4@0x636bf83a, 0x636bfb24@0x636bfbb2, 0x636bfe10@0x636bfe1a, 0x636c01b8@0x636c01ec, 0x636c0288@0x636c02a0, 0x636c0fb4@0x636c0fe4, 0x636c1160@0x636c1176, 0x636c1224@0x636c122e, 0x636c149c@0x636c14b0, 0x636c15d4@0x636c15e8, 0x636c1754@0x636c1768, 0x636c2478@0x636c24cc, 0x636c2874@0x636c287c, 0x636c2958@0x636c2960, 0x636c2994@0x636c299e, 0x636c29e4@0x636c29ec, 0x636c2a20@0x636c2a28, 0x636c2a5c@0x636c2a64, 0x636c2a98@0x636c2aa0, 0x636c2ad4@0x636c2adc, 0x636c2b10@0x636c2b18, 0x636c2b4c@0x636c2b5a, 0x636c2de8@0x636c2df8, 0x636c2e88@0x636c2e8e, 0x636c2fb8@0x636c2fcc, 0x636c3248@0x636c3866, 0x636c3cec@0x636c3d08, 0x636c3d54@0x636c3d7c, 0x636c478c@0x636c48f8 |
| `0x647599f0` | `0x64695948` | 0x636bada4@0x636bae88, 0x636bb510@0x636bb6d6 |
| `0x6475a0c8` | `0x646959c8` | 0x636bb510@0x636bb7ca, 0x636bc5ac@0x636bc5c2, 0x636bc9a4@0x636bc9bc, 0x636bc9a4@0x636bc9fe, 0x636bc9a4@0x636bca6a, 0x636bc9a4@0x636bcace, 0x636bc9a4@0x636bcb24, 0x636bc9a4@0x636bcb4a, 0x636bc9a4@0x636bcb6c, 0x636bc9a4@0x636bcb98, 0x636bc9a4@0x636bcbd2, 0x636bc9a4@0x636bcbfc, 0x636bcc24@0x636bcc2e |
| `0x6475a7b4` | `0x64695a08` | 0x636b7fc4@0x636b80c0, 0x636be488@0x636be4b4, 0x636bedb0@0x636bedce |
| `0x6475b190` | `0x64695a14` | 0x636bb510@0x636bb76e |
| `0x6475b64c` | `0x64695b14` | 0x636b7e54@0x636b7eb0, 0x636b7f10@0x636b7f74, 0x636bb510@0x636bb786, 0x636bc5ac@0x636bc5d6, 0x636bc5ac@0x636bc600, 0x636bc5ac@0x636bc72e, 0x636bc5ac@0x636bc75c, 0x636bc5ac@0x636bc82a, 0x636bc5ac@0x636bc8c4, 0x636bc5ac@0x636bc8de, 0x636bc5ac@0x636bc900, 0x636bc5ac@0x636bc92e, 0x636bc5ac@0x636bc950, 0x636bc5ac@0x636bc976, 0x636bcc70@0x636bcc82, 0x636bd010@0x636bd026, 0x636bd168@0x636bd178, 0x636bd1d4@0x636bd1e4, 0x636bd25c@0x636bd264, 0x636bd324@0x636bd336, 0x636bd528@0x636bd53a, 0x636bd998@0x636bd9b0, 0x636be488@0x636be490, 0x636be540@0x636be54a, 0x636bedb0@0x636bedb8, 0x636befe8@0x636beff2, 0x636bf05c@0x636bf064, 0x636bf37c@0x636bf4aa, 0x636bf37c@0x636bf4e4, 0x636bf5fc@0x636bf624, 0x636c01b8@0x636c020c, 0x636c0d38@0x636c0d78, 0x636c0d38@0x636c0eb2, 0x636c0f48@0x636c0f72, 0x636c188c@0x636c1894, 0x636c22e0@0x636c2306, 0x636c2478@0x636c24de, 0x636c2478@0x636c2524, 0x636c2478@0x636c256a, 0x636c2478@0x636c25b0, 0x636c2478@0x636c25f6, 0x636c2478@0x636c263c, 0x636c2478@0x636c2682, 0x636c2478@0x636c26c8, 0x636c2fb8@0x636c2fc2, 0x636c3248@0x636c35fe, 0x636c3248@0x636c3668, 0x636c3248@0x636c36f2, 0x636c3248@0x636c37b2, 0x636c3248@0x636c3808, 0x636c3cec@0x636c3cf4, 0x636c478c@0x636c4798, 0x636c4c8c@0x636c4cc8, 0x636c4c8c@0x636c4d20, 0x636c4c8c@0x636c4de4, 0x636c4e60@0x636c4e6c, 0x636c4ef8@0x636c4f2c |
| `0x6475e2ac` | `0x64695b5c` | 0x636bada4@0x636bade4, 0x636bb510@0x636bb592 |
| `0x647591f0` | `0x64695bdc` | 0x636bbbf0@0x636bbc88, 0x636bfe10@0x636bfe24 |
| `0x6475dbe8` | `0x64695bde` | 0x636bbbf0@0x636bbcc0, 0x636bfe10@0x636bfe2a |
| `0x64754170` | `0x64695be0` | 0x636bbbf0@0x636bbc54, 0x636bc1ac@0x636bc1ee, 0x636bfe10@0x636bfede |
| `0x64754710` | `0x64695be1` | 0x636bb510@0x636bb572, 0x636bc5ac@0x636bc5ba, 0x636bd998@0x636bd99e, 0x636c4c8c@0x636c4c9a, 0x636c4e38@0x636c4e44, 0x636c4e60@0x636c4e76, 0x636c4ef8@0x636c4f08 |
| `0x64755df0` | `0x64695be7` | 0x636bbd34@0x636bbe90, 0x636be488@0x636be4f8, 0x636bedb0@0x636bedee |
| `0x64756740` | `0x64695be8` | 0x636bada4@0x636bae5e, 0x636bb510@0x636bb644, 0x636bb510@0x636bb6b8 |
| `0x64756bf0` | `0x64695c00` | 0x636b7b04@0x636b7b28, 0x636bb510@0x636bb59e, 0x636bd010@0x636bd01a, 0x636bd0fc@0x636bd106, 0x636c3248@0x636c335e, 0x636c3d54@0x636c40c4, 0x636c478c@0x636c4804, 0x636c4c8c@0x636c4c94 |
| `0x64757b50` | `0x64695c09` | 0x636c3d54@0x636c4488, 0x636c478c@0x636c48de |
| `0x6475aa24` | `0x64695c0b` | 0x636bb510@0x636bb6e2, 0x636c3248@0x636c3880 |
| `0x6475db3c` | `0x64695c10` | 0x636bada4@0x636bae68, 0x636bb510@0x636bb652, 0x636bb510@0x636bb6c4 |
| `0x6475db8c` | `0x64695c28` | 0x636b8d64@0x636b8d92, 0x636b9790@0x636b980e, 0x636b9834@0x636b9886, 0x636b98ac@0x636b98fe, 0x636b9924@0x636b9984, 0x636b99f4@0x636b9a06, 0x636b99f4@0x636b9a28, 0x636b99f4@0x636b9a44, 0x636b9a90@0x636b9aa0, 0x636b9a90@0x636b9ab2, 0x636b9a90@0x636b9ad8, 0x636b9d98@0x636b9dac |
| `0x64759328` | `0x64695c40` | 0x636fe80c@0x636fe8e0, 0x636ff5c8@0x636ff688 |
| `0x64753a88` | `0x64695c48` | 0x639fc968@0x639fc98c |
| `0x647541b4` | `0x64695c4c` | 0x639fc968@0x639fc97e |
| `0x647555ac` | `0x64695c50` | 0x639fc968@0x639fc99c |
| `0x647577bc` | `0x64695c54` | 0x639fc8f0@0x639fc902, 0x639fc968@0x639fc994, 0x639fcaa4@0x639fcaba, 0x639fcaf8@0x639fcafe, 0x639fcba8@0x639fcbcc, 0x639fcba8@0x639fcbd8, 0x639fcba8@0x639fcbe4, 0x639fcba8@0x639fcbf0, 0x639fcc30@0x639fcc42, 0x639fcc80@0x639fcc96, 0x639fccd4@0x639fccec |
| `0x6475a48c` | `0x64695c58` | 0x639fc968@0x639fc974, 0x639fc9ec@0x639fc9f2, 0x639fca04@0x639fca0a, 0x639fca20@0x639fca26, 0x639fca38@0x639fca3e, 0x639fca54@0x639fca5a, 0x639fca70@0x639fca80 |
| `0x6475c764` | `0x64695c5c` | 0x639fc968@0x639fc984 |
| `0x6475debc` | `0x64695c60` | 0x639fc968@0x639fc9a2 |
| `0x6475797c` | `0x64695c64` | 0x63a215bc@0x63a215cc, 0x63a278e4@0x63a27a32, 0x63a27dcc@0x63a28030, 0x63a280d8@0x63a28182 |
| `0x64754c24` | `0x64695d9c` | 0x63a7a1bc@0x63a7a242 |
