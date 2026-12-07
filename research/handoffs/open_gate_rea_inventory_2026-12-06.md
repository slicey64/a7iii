# Open-gate REA workspace inventory and handoff — 2026-12-06

> **AUDITED AND PARTLY CORRECTED — see `research/deep_analysis/FINDINGS.md` §Wave 33 and
> `docs/01-open-gate.md` §Wave 33 (same day, later pass).** Read those before acting on this file.
> In short:
>
> - The open question this handoff ends on — "the registry owner and runtime dispatch are still
>   unresolved" — is **resolved**. Both `0x2000`-series tables are walked by `0x63bdf3ac`, a
>   property-change **notification pump**. `picmap.py` (Wave 9) resolves the references; the
>   Cortex-M diagnostic import could not, and neither could a stored-pointer search, because this
>   image is position independent and materialises no absolute data address.
> - **`0x2044` is a property-change notification ID, not a control event.** Its handler serialises a
>   cached byte for subscribers, and `0x6396a2dc` is a 223-caller publish primitive gated on a
>   subscriber bit. The route named here as "the strongest untraced route" is **withdrawn**; the
>   live lead is the deferred-completion queue `0x645ff614` and its drainer `0x63be5770`.
> - Three specific corrections: the command row starts at **`0x64739ca0`**, not `0x64739ca4` (it is
>   record 0 of `av_command_table`, mapped in Wave 6, with 16-byte rows — the `0` is Wave 6's flag
>   field); the registry has **30** missing IDs, not 17; and the handler's compare address is
>   `*(ctx+0x30) + 0x40`, a pointer load then a byte load, not a flat `ctx+0x70`.
> - Confirmed as written: the image hash, the 149-row span and ordering, the odd pointers, the
>   `0x2044` row and handler, the two aligned `0x2044` words, that `0x64739940` is an interior row,
>   and the size/sizeh table contents (its base is `0x63e48f94`, read from the handler's validator
>   `0x63bdf944`, not from the checker).
> - The REA startup-variable change requested at the end of this file is **not needed** for this
>   question; it was answered from the raw image with the repo's own tooling.

## Current result

The saved work is present under `/home/brennan/a7iii`; this pass found no saved `.gpr` project or REA Evidence JSON under `/tmp`. The most complete open-gate Ghidra project is already a combined project: it contains the original `av-cam.bin`, the image imported at base `0x635c6000`, and `libmpr.so`. Two smaller copies live under the unpacked firmware tree. Keep all copies until their databases can be compared in Ghidra; do not overwrite or delete them based on directory size alone.

REA 7.0.0 with Ghidra 12.2 is now working through the MCP connection. The current Codex timeout is 1,200 seconds and `REA_GHIDRA_STARTUP_TIMEOUT_MS=900000`; the user restarted the client after setup. The correct image opened in an ephemeral, source-immutable Ghidra program. The saved `.gpr` projects were not opened or modified.

REA verified the `SET_MOVIE_FORMAT` producer: function `0x63be4c70` posts event `0x2044` through `0x6396a2dc` with packed request fields when the compared format changes. In the default ARM import, Ghidra had `TMode=0` and no listing at `0x636fcfbc`. A diagnostic Cortex-M Thumb-only import decoded the local code at `0x636fcfbc` and its neighboring initializer at `0x636fd238`. That code is an `INT SYS HS` mode-state path which writes property key `0x2044` through a setter and uses a separate internal `0xc2` message. It is not established as the consumer of the movie-format event and is not linked to sensor geometry.

The final REA checkpoint contains 80 Evidence records and 0 tracked REA unknowns. The ephemeral Ghidra target was closed and the investigation reset after the checkpoint was saved. Research questions remain open as listed below; all saved `.gpr` copies remain untouched.

## Firmware inputs

| Input | Path | SHA-256 |
|---|---|---|
| A7 III firmware 4.04 camera image | `/home/brennan/a7iii/a7iii/fw_unpacked/firmware.tar_unpacked/0700_part_image/dev/nflasha3_unpacked/av-cam.bin` | `e1b0f84e8323005a34b43de6dd0083fca712d2c654f0d9716512e0a54631bbe7` |
| MPR library | `/home/brennan/a7iii/a7iii/fw_unpacked/firmware.tar_unpacked/0700_part_image/dev/nflasha15_unpacked/lib/libmpr.so` | `16b0260a33748838ba05fdb79e11392e7562052f79ed072123b1bf991bab966d` |

The `libmpr.so` duplicate at `/home/brennan/a7iii/nflasha15_ext/lib/libmpr.so` has the same SHA-256. The camera image hash matches the one recorded in the FW 4.04 findings.

## Saved Ghidra projects

| Role | Project | Programs observed | Approx. database bytes |
|---|---|---|---:|
| Primary working copy | `/home/brennan/a7iii/ghidra_work/a7iii_opengate.gpr` | `av-cam.bin`, `av-cam with 0x635c6000 base`, `libmpr.so` | 2,788,574,892 |
| Firmware-tree copy | `/home/brennan/a7iii/fw_unpacked/firmware.tar_unpacked/0700_part_image/dev/nflasha3_unpacked/a7iii_opengate/a7iii_opengate.gpr` | Same three program names | 1,193,986,228 |
| Nested firmware-tree copy | `/home/brennan/a7iii/a7iii/fw_unpacked/firmware.tar_unpacked/0700_part_image/dev/nflasha3_unpacked/a7iii_opengate/a7iii_opengate.gpr` | Same three program names | 1,193,800,470 |

The primary copy has more database storage, including two large database block files for the rebased `av-cam` and two for `libmpr.so`; the smaller copies have fewer database files and a much smaller `libmpr.so` database. This makes the primary project the best starting point for continued work, but file sizes alone do not establish which annotations differ. The project state still records the original Mac location `/Users/brennanprice/a7iii/...`, consistent with this being migrated Mac work.

Other preserved projects include `/home/brennan/a7iii/a7iii/re/ghidra_proj/avcam.gpr` and `/home/brennan/a7iii/a7iii decomp.gpr`. They were left untouched and were not selected as the open-gate project. No `.gpr` file or saved REA Evidence JSON was found under `/tmp` during the inventory. Temporary REA work from the failed request did not produce a retained Evidence file.

Ghidra's actual install directory is one level inside the path supplied by the user:

```text
/home/brennan/ghidra_12.2_PUBLIC_20261016/ghidra_12.2_PUBLIC
```

REA's provider check reports Ghidra 12.2, `analyzeHeadless`, the native decompiler, and Java as healthy at that path.

## Open-gate state carried forward

- Test18 showed the K2 receiver-VTOTAL executable-code patch is restored after recording; that route remains blocked.
- The strongest untraced route remains `SET_MOVIE_FORMAT` (`0x63be4c70`) → packed event `0x2044` → event consumer → ExlHelper or sensor-mode selection → front-end geometry → `libmpr.so` encoder canvas. REA verified the producer side.
- The old `0x636fcfbc` candidate is an `INT SYS HS` mode-state routine under Thumb decoding, not a demonstrated event consumer. Its `0x2044` call writes a state key through a different setter path; a separate initializer at `0x636fd238` resets that key. No consumer-to-mode or mode-to-geometry chain is established.
- The film-look menu drawn on `fb0` is user-reported and its source file is not available yet. A preview overlay alone does not establish a readout, VTOTAL, or recording-geometry change.
- The Creative Style and JPEG/AIF work remains separate from movie sensor geometry.
- The A6400 3:2 result is simulation-only and its sensor-specific addresses do not transfer to the A7 III.

## REA evidence and next trace

The current raw-import API offered two usable analysis profiles for this target:

- `ARM:LE:32:v7`, the image's generic ARM import. This decoded the `SET_MOVIE_FORMAT` producer and helper but left `0x636fcfbc` unlisted with `TMode=0`.
- A diagnostic `armv7-m` import, based at `0x635c6000` and started at a selected Thumb entry. This set `TMode=1` and decoded the local SYS HS functions. It uses a Cortex-M language profile across the whole imported image and must not be treated as a correct mixed-mode cross-reference database for the camera.

The decoded SYS HS path is:

1. `0x636fcfbc` scans a mode table and, for a flagged match, calls the setter thunk at `0x63d6cf7e` with key `0x2044` and the table's value. On mode transitions the routine also updates state and posts message type `0xc2`. Its strings include `INT SYS HS`, `PreVfc`, `vfc_main`, and `Change Mode`.
2. `0x63d6cf7e` branches to `0x63d6c986`; that stub subtracts `0x0cc00000` and branches to `0x63a19a64`. The final setter writes the value through the adjusted pointer and a shared pointer. The calculated location for key `0x2044` is `0xf3402044`, outside the loaded image; its meaning is unknown.
3. The separate initializer at `0x636fd238` sets keys `0x204c` and `0x2050` to 1 and `0x2044` to 0 through the same thunk. This identifies a state key in the SYS HS subsystem but does not link it to the movie-format queue event.

Evidence files (all tied to the image SHA-256 above):

- [Final REA checkpoint — 80 records](open_gate_rea_final_checkpoint_2026-12-06.json)
- [Default ARM import bundle](open_gate_rea_evidence_2026-12-06.json)
- [Thumb diagnostic bundle](open_gate_rea_thumb_evidence_2026-12-06.json)
- [Seeded command/queue follow-up — 159 records](open_gate_rea_queue_trace_2026-12-06.json)
- [Latch and per-channel consumer follow-up — 289 records](open_gate_rea_latch_trace_2026-12-06.json)
- [Candidate `0x2044` handler follow-up — 330 records](open_gate_rea_2044_handler_trace_2026-12-06.json)
- [Expanded `0x2044` registry trace — 347 records](open_gate_rea_registry_trace_2026-12-06.json)

The checker was decoded by seeding its Thumb entry at `0x63be6120`, but the profile still applies
Cortex-M mode across the imported camera image. A separate per-channel table consumer is traced
below. The latch-byte reader and any geometry effect remain unresolved. The `0x2044` row is now
mapped inside a 149-entry candidate registry starting at `0x647397f8`, and its pointer targets
`0x63bda810`; this ID matches the event posted by `SET_MOVIE_FORMAT`. The registry owner and runtime
dispatch are still unresolved, and no geometry effect was found. The saved combined Ghidra project
can be opened read-only through REA to check its mixed-mode xrefs. Keep command ID `0x4000` distinct
from message ID `0x2044`.

## Follow-up REA: command table and checker — 2026-12-06

A raw-pointer search found `0x63be4c71` at `0x64739ca4`. The surrounding data row is
`0x4000, 0x63be4c71, 0, 0x63be6121`: this is consistent with a command table pairing
`SET_MOVIE_FORMAT` at `0x63be4c70` with a companion checker at `0x63be6120`. The row itself is
observed data; its command-table role is an inference from the aligned fields and code pointers.

The seeded checker at `0x63be6120` compares request bytes `+8`, `+9`, `+0xa`, and `+0xd`
(the format string labels these `size`, `fr`, `asp`, and `sizeh`) against stored fields at
`+0x20`, `+0x24`, `+0x2c`, and `+0x30`. If its second parameter is 1 and any field differs,
it calls `0x639254e0(0x4000)` then `0x639250b4`.

`0x639254e0` writes the two bytes `0x40, 0x00` at `0x64685c0d/e`. In this profile, each byte's
resolved references include its writer and a pointer field at `0x64705c4c/50`; those other
references are data, not a discovered reader function. The table containing those pointers has no
resolved code xrefs in this profile, so the command's dispatcher/consumer remains unknown.
`0x639250b4` conditionally copies 8-byte records for two channels from profile-selected tables and
calls `0x63968cec`; this local routine does not show sensor geometry or an MPR call.

The `size`/`sizeh` lookup is a sparse 7-by-8 table. Its rows (indexed by `size`) are
`[2,1,2,0,0,0,0,0]`, `[3,0,0,3,0,0,0,0]`, `[4,0,0,0,4,0,0,0]`,
`[5,0,0,0,0,5,0,0]`, `[6,0,0,0,0,0,6,0]`, `[7,0,0,0,0,0,0,7]`, and
`[5,0,0,0,0,5,0,0]`. Nonzero cells are accepted, and a zero `sizeh` selector is normalized
to the row's value. This table does not label codes as dimensions; the mapping from `asp` and
`sizeh` to physical image geometry is open.

Evidence IDs in the 159-record bundle: command row bytes
`ev_910ec9304a95afcbb59e6a7eb98bae045dba9e645e50664e6de6a5c294c86a3a`; checker dossier
`ev_59c9e4318df16250eb5fe183f81bb0a0206fdef74dbb8d9e1916c880005768c4`; command-latch outgoing
references `ev_9d108f01b1c89a6371ef06c9c5dd6a207b5004d2f1072acf942db85f03ae0287`; latch xrefs
`ev_5471ca9a4064823d9d3cee8bc51fe751388aeb5720dad81c4fddd6110bd91699` and
`ev_f63890afdd52dbefbe319e04f4e1aca98addec296143c751cba61493c2242cf9`; size/sizeh table
`ev_b7132afb65f87d6f6acee86934a2a2b280885869a27fa2f02fdd891a46acc378`.

No link from this command-table checker to the queued `0x2044` event consumer, a native 3:2
sensor mode, front-end geometry, ExlHelper, or `libmpr.so::EncOpen` is established.

## Follow-up REA: shared per-channel consumer — 2026-12-06

A second selected-entry import at `0x63925590` enabled REA decompilation of the table reader and
serializer. This remains the Cortex-M Thumb diagnostic profile, not a mixed-mode image model.
`0x639250b4` checks two channel flags and current profile selectors, selects 8-byte records, and
calls `0x63968cec`. That helper copies each record to `0x64688cbd + channel*8` only when the byte
at `0x64688cfd` is zero. The initialized pointer slot at `0x6475902c` contains `0x64688cbd`.

The xrefs to the shared buffer and pointer slot include `0x637bd660`, `0x637be404`, and
`0x63968cec`. `0x637be404` gathers the enabled 8-byte channel entries, calls `0x63cee6d6` to write
a 16-bit sum/complement, and passes the result to `0x637c57c4`. Its caller `0x637bd794` has log
strings naming `N6Camera6Imager18ZitZphDefectBufferE` and `BinLog0_B/E` / `BinLog1_B/E`. This
places the consumer in an imager/defect-buffer logging context; the string does not define the
record fields or establish a sensor readout change.

The checker's refresh therefore reaches a shared per-channel imager-related serialization table,
but this path still does not expose dimensions, connect to the `0x2044` event consumer, or reach
front-end geometry or MPR. The latch bytes `0x64685c0d/e` themselves still have no code reader in
the current xref profile.

Evidence IDs in the [289-record bundle](open_gate_rea_latch_trace_2026-12-06.json):
`0x639250b4` `ev_0198d78b0f9b4b8fdb433d788e3c5c05c44fd1633629547b74e6236b2f5d05b8`;
`0x63968cec` `ev_e209c058fc9bf72bc4ee3086aea6acb3e55b7c505b26a0f755b12ba909414234`;
`0x637be404` `ev_2a8e27f63ecb89df4eb3cf7676bf47bceeb9c6f9b7573f76c9299d67ac168aa6`;
`0x637bd794` `ev_597c284d81e0f2f46d4e29fdcaa9871f6b65d71ad295f94a8b4f7f054eb45aaf`;
buffer xrefs `ev_2631f9b687f9f63b459ef1f8791b9e4f49ddbe6fc3e3a11b98d74e2a38713757`;
pointer-slot xrefs `ev_3ce9013bc3450f7d469229c1928d79200307f32839ee74c3979ed1b558720b19`.

## Follow-up REA: candidate `0x2044` handler table — 2026-12-06

A complete search of initialized memory found `0x2044` at `0x637e2398` and `0x64739968`.
The occurrence at `0x64739968` belongs to a 128-byte run beginning at `0x64739940` that alternates
32-bit IDs with odd code pointers. The row `0x2044 -> 0x63bda811` points to Thumb entry
`0x63bda810`; neighboring IDs `0x2043`, `0x2045`, and `0x2046` point to `0x63bda7c4`,
`0x63bda84c`, and `0x63bda898`, respectively. This layout suggests an event/handler table, but no
owner or dispatcher was identified.

REA decompiled the handler from a selected Thumb entry. It compares an input byte at
`param1 + 0x30 + 0x40` against a byte at computed global address `0x646944ef`. When the third
argument is zero and those bytes differ, it updates the global byte, copies 9 bytes from
`0x646944e7` to the second argument via `0x63ad2a58`, and returns 9. The callee is a byte-copy
routine. The handler has no geometry or MPR call. The global's loaded window at `0x646944e0` is
zero-filled in the file; the runtime value is unknown.

Ghidra resolves no direct caller for `0x63bda810` and no references to the table in this profile;
the neighboring handler pointers were not created as functions in the selected-entry import. Thus
the row-to-handler data is observed, while its event-dispatch role and connection to the queued
`SET_MOVIE_FORMAT` event remain inferences. No route from this candidate to ExlHelper, sensor
readout, front-end geometry, or MPR has been established. Evidence IDs in the
[330-record handler trace bundle](open_gate_rea_2044_handler_trace_2026-12-06.json): complete search
`ev_7cfc75d6fbc1027674d91a900a3f6eec6b5cb57fdd336348f50f06c5dc9c84af`, table bytes
`ev_f22a72f8ff9016ccc2c6df10d3f08774aaa2b19e311452ac08c5bfdc3f843dca`, focused row bytes
`ev_00e3a79387e3d577efee8c8874452c3fff254e4eddc4a63bcf801e1cc18652dd`, handler dossier
`ev_86f95a35923de19a52bc92067a4b8105c51ae78538a9727a5c0222e3cd2fcfe8`, pseudocode view
`ev_8c2aecd6cf05ba2f19821cb07bda7b89ab7cccd2ed8d1cdf3c3f9acc07e9b19d`, copy-routine dossier
`ev_49ca97b9cd0af6763429fc5c1aed056a5e25719d25df5feac470688ade253af8`, and no-caller observation
`ev_36da2bbb9969f92d9d96b9f8b54a7f0b76859c2ed545f8470387582172e4f8f2`.

## Follow-up REA: expanded `0x2044` registry — 2026-12-06

The initial 128-byte read from `0x64739940` was only an interior slice; `0x64739940` is row
`0x203f`. A focused read from `0x647397f8` covers 1,192 bytes and 149 consecutive 8-byte entries,
with IDs increasing from `0x2000` through `0x20b2` and 17 missing IDs. All 149 pointer values are
odd. The row at `0x64739968` pairs ID `0x2044` with pointer `0x63bda811` (Thumb entry
`0x63bda810`), between rows `0x2043 -> 0x63bda7c5` and `0x2045 -> 0x63bda84d`.

The `SET_MOVIE_FORMAT` producer's event ID matches the registry row. A complete initialized-memory
scan found the literal handler pointer only at `0x6473996c`, but found no literal pointer to table
start `0x647397f8` or row address `0x64739968`. The selected-entry profile resolves no table xref or
direct caller for `0x63bda810`. These results favor a handler-registry interpretation without
proving which runtime dispatcher uses it. The handler still performs only a byte comparison/update
and a 9-byte copy; no path to movie geometry, ExlHelper, sensor readout, or MPR is shown. The other
`0x2044` hit at `0x637e2398` remains unclassified: it has no containing function or resolved xref
in this profile.

The next REA step is to set startup variables for the existing primary project and reconnect:
`REA_GHIDRA_PROJECT_PATH=/home/brennan/a7iii/ghidra_work/a7iii_opengate.gpr` and
`REA_GHIDRA_PROGRAM_NAME="av-cam with 0x635c6000 base"`. REA's guidance says it opens an owned,
fingerprint-bound read-only copy. The current sandbox marks `/home/brennan/.codex/config.toml`
read-only, so those variables were not added here; user-side config edit and MCP restart are needed
before REA can use that project.

Evidence is in [the expanded registry bundle](open_gate_rea_registry_trace_2026-12-06.json):
149-row bytes `ev_c4b65e5ed63f26028435c049b7effd2ee1a1172986e749e313f009fab43bb2ac`, expanded bytes
`ev_087fec99d2bf416d77ceea3f1a998b58206b4c2be9c0b209b641bb11bd0e7e2e`, absent base pointer
`ev_fe9d31023efc042493ffc62636f2718265cd96c9b89ef3721abf2644d5e39171`, unique handler-pointer
match `ev_a49b9c8c32d5bc2b0aca4eba2d9f25737c9746ea77bdb303423267d352c501ee`, and absent row pointer
`ev_cf82de21fb8d3de59f4d013ab1a6eee71714f0db82b27f200979a60147963127`.
