# The `config_start_param_avc` bitrate table — complete map (2026-12-01)

Reverse-engineered the full AVC movie-mode parameter table in `av-cam` (FW 4.04). This is the
table the 4K-100M→200M boost (`bitrate4k_test`, clip **C0171 = 193 Mbps clean**) patched; this
doc maps **every** record so future bitrate/profile work is a lookup, not a re-hunt.

Tooling note: xt-forge's native RE runtime (disasm/xrefs) is gated behind its hub MCP, which was
offline this session, so all of this was done with the capstone venv + a struct reader (same path
that produced the earlier results). Scripts: `research/bitrate_table/{map_bitrate_table,full_map,decode_record}.py`
(each takes the firmware path hardcoded at the top; run with the capstone venv's python).

## Table location & layout

- **Extent:** `0x63e34054 .. 0x63e35a1b` — **66 records**, fixed stride **`0x64`** (100 bytes).
- Reached via a computed base pointer (no clean PC-relative literal to `0x63e34054`), indexed by
  the resolution/fps/profile the UI selects.

Decoded record fields (little-endian; `*` = verified against known modes, others inferred):

| off  | meaning | notes |
|------|---------|-------|
| +0x00 | record type tag | always `4` |
| +0x04\* | **resolution** `(height<<16)\|width` | `0x08700f00`=3840×2160, `0x04380780`=1920×1080, `0x02d00500`=1280×720, `0x021c0780`=1920×540 |
| +0x14 | mode id | 2,4,5,6,11,12,13,14,15,17 |
| +0x20\* | frame-rate code | low byte = fps (0x1e=30, 0x18=24, 0x3c=60, 0x78=120, 0xf0=240…); upper bytes carry S&Q/region flags |
| +0x24\* | **H.264 profile/level** | byte1 = `profile_idc` (`0x64`=100 High, `0x7a`=122 **High 4:2:2**); byte2 = `level_idc` (`0x33`=5.1, `0x2a`=4.2, `0x29`=4.1, `0x28`=4.0) |
| +0x38\* | **target bitrate** (avg) | `Mbps = raw / 15625` |
| +0x3c | target RC/scale word | 6 or 7 |
| +0x40\* | **peak bitrate** (max) | `Mbps = raw * 8192 / 1e6` |
| +0x44 | peak scale word | 4 or 5 |
| +0x48 | CPB / HRD buffer | unit not pinned down; scales with peak |

Anchor that fixes the scales: the 4K-100M row reads target `0x00172068`→**97.0**, peak
`0x00002fae`→**100.0**. (`bitrate4k_test` raised these to `0x002E40D1`/`0x00005F5D` = 194/200.)

## Complete mode map (grouped; 66 records)

| resolution | profile | level | target Mbps | peak Mbps | # records |
|-----------|---------|------:|------------:|----------:|----------:|
| 3840×2160 | High | 5.1 | 97 | 100 | 6 |
| 3840×2160 | High | 5.1 | 57 | 120 | 6 |
| 1920×1080 | High | 5.1 | 97 | 100 | 2 |
| 1920×1080 | High | 5.1 | 57 | 120 | 2 |
| 1920×1080 | High | 4.2/4.1 | 50 | 120 | 7 |
| 1920×1080 | **High 4:2:2** | 4.2/4.1 | 47 | 100 | 7 |
| 1920×1080 | High | 4.1 | 39 | 80 | 1 |
| 1920×1080 | **High 4:2:2** | 4.2/4.1 | 33 | 70 | 5 |
| 1920×1080 | High | 4.2/4.1 | 24.5 | 104 | 7 |
| 1920×1080 | High | 4.1 | 20.5 | 104 | 1 |
| 1920×1080 | High | 4.0 | 15.5 | 128 | 4 |
| 1920×1080 | High | 4.0 | 12 | 102 | 1 |
| 1920×1080 | **High 4:2:2** | 4.1 | 3 | 100 | 3 |
| 1920×540  | **High 4:2:2** | 4.1 | 47 / 33 / 3 | 100/70/100 | 6 |
| 1280×720  | High | 5.1 | 97 / 57 / 50 | 100/120/120 | 6 |
| 1280×720  | **High 4:2:2** | 4.1 | 47 | 100 | 2 |

(The `1920×540` and `3` Mbps rows are the interlaced / proxy sub-modes. The repeated 4K rows are
the 29.97/25/23.98 fps + region variants the `bitrate4k_test` kit patches as six addresses.)

## Findings that matter for future work

1. **4K tops out at 100M natively** (97/100, High@L5.1). There is **no stock 4K row above 100M**
   — a higher-bitrate 4K is a *value edit* of the existing 97/100 rows (what C0171 did), not a new
   mode. L5.1 High has ~300 Mbps VCL headroom, so ~200 Mbps is safe; that matches C0171.

2. **The level_idc does NOT clamp bitrate.** Stock 1080p High@**L4.2** rows already ship
   **peak = 120 Mbps**, far above L4.2's nominal ~62 Mbps MaxBR. The encoder writes whatever the
   table says. This is the firmware-side confirmation of the "no range check on the record path"
   we saw empirically with C0171 — bitrate is table-driven, bounded by **hardware throughput**, not
   by a software level/MaxBR check. → **HD bitrate boost is reachable** the same way as 4K: edit the
   target/peak words of the chosen 1080p rows (e.g. the 50M rows at idx 10–14/22–23). This is the
   `HD bitrate 50→100M` "quick port" flagged in [08-mod-portability-triage](08-mod-portability-triage.md).

3. **Stock firmware already carries High 4:2:2 (profile_idc 122) encoder records** (the 47/33/3
   Mbps rows). Independent corroboration that IMOLA supports 4:2:2 natively — the capability our
   `hd_comp0` 4:2:2 chroma patch relies on is present in Sony's own tables, not something we forced
   the encoder to do. (The stock 4:2:2 rows are low-bitrate/proxy; our mod is about routing the
   *high-bitrate 4K/1080p* paths through 4:2:2, not inventing 4:2:2.)

## Does NOT change the 10-bit verdict

Profile 122 = High **4:2:2 8-bit**. Still no 10-bit source anywhere (see
[06-real-10bit](06-real-10bit.md)); profile_idc 122 is 8-bit 4:2:2, profile 110/244 (High 10 /
High 4:2:2 Intra 10) do **not** appear in this table. Consistent with the 8-bit producer.

## Practical next patch (if desired): HD 50M → 100M

Mirror `bitrate4k_test` on the 1080p-50M rows. Row bases (target@+0x38, peak@+0x40, cpb@+0x48):

```
idx10 0x63e3443c  idx11 0x63e344a0  idx12 0x63e34504  idx13 0x63e34568  idx14 0x63e345cc
idx22 0x63e348ec  idx23 0x63e34950
```

Stock: target `0x000bebc1` (50.0), peak `0x00003937` (120.0). Peak headroom already exists (120);
raising just the **target** toward ~100 is the conservative edit. Same RAM-only `/dev/mem`
transport, same verify/putback scaffold as the 4K kit.
