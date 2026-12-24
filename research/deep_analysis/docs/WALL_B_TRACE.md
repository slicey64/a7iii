# Wall B trace — A7 III firmware 4.04

## Scope and evidence

Firmware evidence below is from the pinned `av-cam.bin` (base `0x635c6000`,
18,449,784 bytes, SHA-256
`e1b0f84e8323005a34b43de6dd0083fca712d2c654f0d9716512e0a54631bbe7`). Static
instruction decoding used `functions.json` CFG spans. Camera clip facts and
the reported bottom-row wrap are operator-supplied. Earlier logs are in
`camera_logs/20261213_114219/`; the newer `route_f_yuv_probe_2.log` and
`route_f_yuv_probe_3.log` were not included in this checkout.

## Wall A is working

The combined camera logs show all three changes armed and restored:

- VCD gate: `0x2c420811 -> 0x2c4208a1`, bind verified, then stock gate restored.
- `create_ch`: one `0x08700f00 -> 0x09000f00` rewrite; OFF reports PASS.
- Start-event word: one `0x08700f00 -> 0x09000f00` rewrite; OFF restores stock
  hook `0x63d5ea6d`, with scratch zero.

The operator reports C0251–C0255 at 3840x2304, High@L5.1, with clean
ON/OFF/restore logs for VcdPatch2304, RouteFStage3B1b, RouteFStage3B2, and
RouteFYuvProbe. The supplied `ffprobe` for C0252 reads 132 frames, 5.5055 s,
and 103,768,923 bit/s; the latest operator summary gives roughly 104.8–107.0
Mb/s across the five clips. The operator reports that output rows 2160–2303
wrap into the adjacent YUV ring. This establishes the encoded size, while the
descriptors below remain at 2160 lines.

## Encoder picture-info address

The verified dispatch and encoder path is:

```text
table[136] 0x64718df4 -> 0x63d5f031
  -> 0x63d5f030 -> 0x63d5f02c -> 0x63d5e20a
  -> ldr r0,[r0] -> 0x639f7dd0 -> BL 0x639f7144
```

`0x639f7144` contains the `encode_picture_loop()` / `enc_a_picture()` strings.
At `0x639f7148` it sets `r5 = object + 0x10`. In its loop, `r5` is passed to
`0x63d5c0a0`; that helper adds `0x760` then `0x0c`, and the caller at
`0x639f739a` loads `[result+0x0c]`. So the array pointer is
`[object + 0x10 + 0x778]`, equivalently `[object + 0x788]`. The loop's next
`mla` uses the `0xb3c` record stride and its selected index.

The `0x63d5c0f6` routine is a separate record-copy helper (indexed direct
callers: `0x63d5c7e0`, `0x63d5c824`). It also reads a `0xb3c`-stride record,
copies `0x288` bytes from record `+0x654`, and obtains a 12-byte value from
`+0x72c`. That copy path should not be conflated with the loop's
`0x63d5c0a0` getter. The CFG span for `0x639f7144` shows the loop loading
selected-record words `+0x178` and `+0x174` at `0x639f73b2/73b6`. It passes
them to `0x63d61140`, which adds the values and masks off the top byte. Their
meaning is unresolved; current evidence does not establish that they are Y/UV
pointers.

### Probe log diagnosis

The 11:42 log captured incoming `r0=0x640ebee8`, `*r0=0x64134790`, and
`0x71772ed8`, then said `picture_info_dump_skipped_invalid_base`. The address
is aligned and lies in DMM VA range `0x71000000..0x72000000`. With the
`VA-0x60000000` mapping it is PA `0x11772ed8`, inside DMM PA range
`0x11000000..0x12000000`.

The camera log predates the current source: the log is 11:42, while the source
that added the DMM range guard is timestamped 11:49; the `.mod` in the
workspace was still the 2026-12-12 build. The failure therefore identifies a
stale range guard, not a wrong picture-info pointer. The operator later reports
that `route_f_yuv_probe_2.log` confirmed base `0x71772ed8` / PA `0x11772ed8`,
with active indices 0–6 (`flag438=1`, `slot533=0`, `+0x178=2`) and row 7 zero.
The newer `route_f_yuv_probe_3.log` report supersedes that activity pattern:
all eight rows were active. Neither newer raw log is in this checkout. The
current source reads `[object+0x788]` directly and accepts DMM addresses. It
hooks the proven command-table boundary and calls the stock thunk; it does not
patch RTOS text. It also does not directly capture the loop's internal
selected index. The supplied third-run summary reports `0x08700f00` at row
offsets `+0x18`, `+0x1c`, `+0x24`, and `+0x2c`, `0x2d9` at `+0x08`, `2` at
`+0x14`, `YcCompress=1` at `+0x33`, `StripWidth=64` at `+0x38`, and
`CamFreqCharH=101` at `+0x3c`. It reports no DMM VA-like frame pointers or
Y/UV strides in `+0x00..+0x17f`. These values are operator-reported; the raw
third-run log is not present in this checkout.

## `picture_info` row +0x04 is `McAvcYcData`

The `0x3c` bytes at row `+0x04..+0x3f` match
`C_DataflowInfra_Entry_ImageSizeInfo` byte-for-byte. The payload starts at
`C_DataflowInfra_Entry_ImageSizeInfo+0x14`; field names below come from
exported setter/getter symbols in `dataflowInfraFramework.so` (`.dynsym`),
with accessor bodies confirming widths and offsets. The corresponding
firmware setters that were found are `.text`; the library accessors are also
`.text`. Setters for `YcBitDepth` and `CamFreqCharH` were absent from
`av-cam.bin`. The outer `u32` at `picture_info+0x00` is `valid=1`; the
`McAvcYcData` payload starts at `+0x04`.

| Row offset | Field(s) | Reported value / note |
|---|---|---|
| `+0x04` | `ImageAttach` (`u8`) | value not included in the supplied summary |
| `+0x05..+0x07` | reserved/unnamed | layout inference |
| `+0x08` | `UnitType` (`u32`) | `0x02d9` |
| `+0x0c` | `UnitHandle` (`u16`) | per-row DMM handle |
| `+0x0e..+0x0f` | reserved/unnamed | layout inference |
| `+0x10` | `UnitDataOffset` (`u32`) | — |
| `+0x14..+0x17` | `ExposureTime`, `ExposePicDelay`, `ScenarioEnd`, `Mirror` (`u8` each) | first byte `2` |
| `+0x18` | `RecordSizeX/Y` (`u16` pair) | `3840x2160` packed `0x08700f00` |
| `+0x1c` | `CanvasSizeX/Y` (`u16` pair) | `3840x2160` packed `0x08700f00` |
| `+0x20..+0x23` | `ValidOffsetX/Y` (`u16` pair) | — |
| `+0x24` | `ValidSizeX/Y` (`u16` pair) | `3840x2160` packed `0x08700f00` |
| `+0x28..+0x2b` | `TargetOffsetX/Y` (`u16` pair) | — |
| `+0x2c` | `TargetSizeX/Y` (`u16` pair) | `3840x2160` packed `0x08700f00` |
| `+0x30` / `+0x31` / `+0x32` / `+0x33` | `DataSite` / `IibNumber` / `Aspect` / `YcCompress` (`u8`) | `YcCompress=1` |
| `+0x34` / `+0x35` / `+0x36` / `+0x37` | `DataTransfer` / `DataPlacement` / `DataContent` / `DataScan` (`u8`) | — |
| `+0x38` | `StripWidth` (`u16`) | `64` |
| `+0x3a` | `YcBitDepth` (`u8`) | `0` |
| `+0x3b` | reserved/unnamed | layout inference |
| `+0x3c` | `CamFreqCharH` (`u16`) | `101` |
| `+0x3e..+0x3f` | reserved/unnamed | layout inference |

The four `0x08700f00` words are therefore record size, canvas size, valid
size, and target size. Their packed halves are X=`3840` (`0x0f00`) and
Y=`2160` (`0x0870`). This record carries geometry and a unit handle, not the
Y/UV physical addresses. The traced encoder loop reads the selected row's
`+0x174/+0x178` cursor words, but the static callers do not connect this
`UnitType=0x02d9` / `UnitHandle` pair to the `ImolaEncAPicture` output words.
The eight reported `UnitHandle` values are `0x1c8f`, `0x208f`, `0x1885`,
`0x7b73`, `0x7f73`, `0x2085`, `0x1c85`, and `0x7773`. The resolver at
`0x63c0cddc` exists; the specific row-to-plane path remains unproven.
The codec path at `0x636898d0` passes `YcCompress` into
`input_image_compress`, and `create_imola_enc_start_param` (`0x639f12bc`) uses
it to select input format. No verified code computes the UV base or plane
stride for `YcCompress=1` versus `0`, and no fixed 2160-line compression tile
boundary was established.

## DMM YUV descriptor and wrap arithmetic

Camera logs show all three 4K DMM descriptors unchanged at idx-4:

| Descriptor | W | H | Hstride | Vstride | flag | pool ID |
|---|---:|---:|---:|---:|---:|---:|
| `0x63de8ed8` | 3840 | 2160 | 3840 | 2160 | 1 | 665 |
| `0x63de8f80` | 3840 | 2160 | 3840 | 2160 | 1 | 665 |
| `0x63de9028` | 3840 | 2160 | 3840 | 2160 | 1 | 665 |

The pool field is selector ID 665 (`0x299`), not a byte-capacity value. A
3840x2304 NV12 frame needs 13,271,040 B; 3456x2304 needs 11,943,936 B. For
comparison, 3840x2160 NV12 is 12,441,600 B. The operator reports rows
2160–2303 wrap into the adjacent YUV ring slot.

The A7M3 FW 4.04
[DmmConfig.bin](</home/brennan/a7iii/a7iii/fw_unpacked/firmware.tar_unpacked/0800_appli/setting/DmmConfig.bin>)
(76,524 B, SHA-256
`3de50aead57d7ceb4d39e0ba75073d0c8c316707d65cbeb42c46faa326685262`) chain
for unit `0x02d9` resolves through extent `0x3f1` and parent `116` to a
configured leaf budget of 8,294,400 B (numerically equal to 3840x2160 bytes).
The six matching records are identical configured alternatives, each with
that leaf budget; this is not evidence of six physical slots or a total pool
size. It is a configured leaf size, not proof of a live physical allocation
or live per-slot capacity. The number of simultaneous `0x02d9` allocations
remains unresolved.

Units `0x0295` and `0x0299` map through extents `0x38e` / `0x393` to shared
parent `0x33` and family `0x1f1`. That family references eight leaves of
8,388,608 B each, but this does not establish per-slot size or slot count for
either unit. `Updating[4]` at `0x63f997bc` labels the writable row paired with
`0x02d9` at `0x64743140`; it is not a verified DMM owner name. The owner names
for `0x0295` and `0x0299` are unresolved. Larger configured budgets in the
same census include `0x36e` (209,715,200 B), `0x372` (157,286,400 B),
`0x2e1` (73,543,680 B), `0x3a4` (67,108,864 B), and `0x2ee` (37,748,736 B).
Their extent-list lengths are configuration values, not verified slot counts.

In `av-cam.bin`, `.rodata` entries at `0x63e3cbd4` / `0x63e3cdcc` include
unit/flag/code-offset records: `0x63e3cbd4` is `{0x0295,1,0x0069032d}` and
`0x63e3cdcc` is `{0x02d9,1,0x006902a8}`. The third words resolve to code
addresses `0x63c5632d` / `0x63c562a8`, not capacities. The registry's
`0x0299` record carries code offset `0x00690330` (`0x63c56330`), also not a
size. The writable `.data` row at `0x64743140` contains label pointer
`0x63f997bc` (`Updating[4]`), status fields, and ID `0x02d9`. No `av-cam.bin`
`.rodata`, `.data`, or `.text` byte was verified as the 8,294,400 B size
source; that configured budget comes from the separate `DmmConfig.bin`.

Runtime handling is external to `av-cam.bin`: initrd `sbin/init` contains the
boot module-list strings `/usr/kmod/dmm.ko` and
`DmmConfig=/setting/DmmConfig.bin` (file offsets `0x3080` / `0x3091`).
`nflasha15_ext/lib/libIMDB.so` contains a second string pair at offsets
`0x2f4f` / `0x2f5c`: `/kmod/dmm.ko` and
`DmmConfig=/usr/share/dmm/DmmConfig.bin`. The module `dmm.ko` declares
`DmmConfig:charp` and has `dmm_config_Init` / `dmm_module_LoadConfigBuf`
code. This supports configuration parsing at module initialization; it does
not identify the live RAM field holding unit `0x02d9`'s size, or prove a mode
switch reload. The searched `av-cam.bin` contains no `DmmConfig` string.

Thus the static descriptors and observed file behavior identify the 2160-row
boundary, but they do not prove why the writes wrap or whether compressed YC
fits a larger frame. The live Y/UV bases, per-slot capacities for 665/661, and
row-to-plane handle resolution remain unresolved.

## YC/image-parameter BSS table at `0x6433a2fc` (`0x24` row spacing)

GOT slot `0x64755058` resolves to zero-initialized `.bss` root `0x6433a2ec`;
the YC table begins at root `+0x10`, address `0x6433a2fc`. `gotxref.py` finds
67 GOT loads through this slot. The corrected mapped `(mem_id, comp)` field
pairs include `0x6433a388/0x6433a38c`, `0x6433a3ac/0x6433a3b0`,
`0x6433a3f4/0x6433a3f8`, and `0x6433a418/0x6433a41c`; the applicable table
rows advance by `0x24` bytes. The earlier `0x20`-spacing interpretation is
withdrawn.

The active 4K runtime values are width/height `3840x2160` at `0x6433a378`,
DMM unit `0x02d9` at `0x6433a388`, and `YcCompress=1` at `0x6433a38c`. These
are runtime `.bss` values, not Y/UV pixel addresses. `sixk_blocks.h` names
`0x6433a38c` `yc_mode_4k_comp` and changes its value `1->0`; other named
pairs include `0x6433a3ac/0x6433a3b0`, `0x6433a3f4/0x6433a3f8`, and
`0x6433a418/0x6433a41c`. The header is a patch list and does not identify the
firmware initializer that fills these values.

The table row stride is `0x24`. Row 0 starts at `root+0x68` (`0x6433a354`);
row 1 starts exactly `0x24` bytes later at `root+0x8c` (`0x6433a378`). In
`ImageParam_Sync` (`0x63934a40`, `.text`), one branch passes row 0 to
`0x63d41680` at `0x639349e0..e4`, and another passes row 1 at
`0x63934b2c..30`. The helper copies descriptor halfwords `+0x0a/+0x0c` and
`+0x16/+0x18` into image-object W/H pairs `+0x14e/+0x150` and
`+0x152/+0x154`. This corrects the earlier description that treated
`0x6433a354` as a separate, unrelated descriptor. The branches select rows;
they do not prove that changing the row in RAM updates all four
`McAvcYcData` dimensions.

The complete C0256 row dump refines the earlier partial survey. Row 0 has
`W2/H2=1024/684` (`0x02ac0400`) and IDs `0x0298/0x0296`; row 1 has
`W2/H2=3840/2160` and IDs `0x02d7/0x02d9`; row 3 has `W2/H2=1920/540`, IDs
`0x0297/0x0294`, and comp/scan bytes `1/1`; row 6 has `W2/H2=1440/920`
(`0x039805a0`) and IDs `0x0297/0x0295`. Rows 2–6 use first ID `0x0297`; rows
2, 4, 5, and 6 use second ID `0x0295`. All seven rows report flag 1 and comp 1.
Row starts are `0x6433a354`, `0x6433a378`, `0x6433a39c`, `0x6433a3c0`,
`0x6433a3e4`, `0x6433a408`, and `0x6433a42c`.

An alias-aware audit of the 67 GOT-load references (48 containing functions)
found no CFG-visible store through this root into `root+0x10..+0x140`, including
the live row 1 fields at `0x6433a378/0x6433a388/0x6433a38c`. No `.rodata`
initializer or immediate `.text` writer was identified. This bounded negative
result leaves indirect callbacks and unrecovered aliases open; the
initialization path for these `.bss` rows remains unknown.

## Sensor mode 0x1f and FE records

`rt_t14` row 28 assigns mode ID `0x1f`. In the CFG-decoded selector at
`0x637872c4`, the `0x1f` arm returns `0x63e0d798` for subchannel 10 and
`0x63e12b98` for subchannel 25. These file-backed FE records are at image file
offsets `0x847798` and `0x84cb98` (`.rodata`-like in this flat image, which has
no ELF section labels). Their `+0x10/+0x12` pairs are 3156x3376 and
3164x3376; `+0x44` is 3168 in both. Raw pairs at `+0x60`, `+0x7c`, `+0xa4`,
and `+0xd0` are 1968x2376, with `+0xf2=0`. Their field meanings and which
pair controls output height or downscale ratio remain unverified.

The cited records `0x63e0f718` and `0x63e10198` are different selector returns:
mode IDs `0x4c/0x4d`, variants 10/25. Their active dimensions are 2164x2160 and
2188x2160. They are not the mode-0x1f records. The separate mode-0x13 record
family contains literal 2304 halfwords at `+0xea/+0xec`, but those fields are
not semantically named and mode 0x13 is the 5012x2820 drive.

The referenced private headers are in
[`a7iii-mods-private-main(1).zip`](/home/brennan/Downloads/a7iii-mods-private-main%281%29.zip).
`src/sixk_2430/sixk_blocks.h` changes the HD 24p selector at `0x63937d84`
from mode 7 to `0x1f`; it does not patch FE[10]/FE[26] and also changes a 4K
YC composite setting, so the mode switch alone is not a clean 4K fix.
`src/pro_422_bitrate/p422_blocks.h` v7h targets APS-C 2x2 oversampled
1080p59.94; at FE entries `0x63e0f778` and `0x63e101f8` it changes raw
`0x0870` to `0x0438` (2160 to 1080). It supplies no 2304 path. The taller
mode-0x1f FE records therefore do not prove that the current 4K YUV ring or
downstream timing can carry 2304 lines.

The `rt_t14` selector report identifies mode `0x1f` as row 28 with
`W=6000`, `Ht=3376`, `H=525`, `V=2860`, and 23.976 fps. Its source ID/timing/
geometry tables at `0x63e20978`, `0x63e20f58`, and `0x63e21840` are file-backed;
installer `0x637b2dc0` is `.text`, and the rebuilt runtime table at
`0x64200000` is `.bss` (47 rows of `0x78` bytes). The audited stock timed
video rows contain no mode above 3376 active lines at 24 fps or faster. The
4000-line entries are slow-timing or still paths, including `V=1` sentinels.
This supports the conclusion that true >3376-line Wall C needs a new or
changed sensor/receiver vertical timing mode; it does not prove that a
particular VTOTAL register must change.

## CFG trace: encoder records, movie pins, and the 2160-line producer

The requested encoder and helper ranges were decoded only inside
`functions.json`-anchored CFG spans. In `encode_picture_loop` (`0x639f7144`),
`0x7392` loads the `0xb3c` row stride, `0x739a` loads the array root returned
by `0x63d5c0a0`, and `0x739e` selects `root + index*stride`. The loop reads
selected-row words `+0x174/+0x178` at `0x639f73b2/73b6` and again at
`0x639f78b2/78b6`. These feed `0x63d61140` (add and clear the top byte),
`0x63d61150` (24-bit wrap/difference arithmetic), and related cursor math in
`0x63d61188`. Within this function's full CFG span (`0x639f7144..0x639f7d3e`),
these are the only direct reads from a selected picture-info row. At
`0x639f73e6/0x639f78e2`, `sl` is reassigned to `sp+0x20`; the later `sl+0x10`
read is stack scratch, not a row field. Direct object accesses include the
vtable, callback path `object+0xe970`, and cursor field `object+0xea54`; none
identifies a Y/UV base or stride. Indirect callback targets remain outside
this bounded negative result.

The `0x63d5c0f6` path is separate. It indexes the same array, passes the
record's `+0x654` block through `0x63d60d82 -> 0x63d6210c` for a `0x288`-byte
copy, looks up a configuration through `0x63d60ed8 -> 0x639ff174`, and copies
12 bytes from `+0x72c` through
`0x63d60866 -> 0x63d6330a -> 0x63d63438`. The operator reports that the old
block repeats the `ILCE` / `-7M3` identity header. The open height at
`state+0x6ee` (`m_open_param+0x0a`, 2160/`0x0870`) is loaded at
`0x63d5c16c`, passed through `0x63d60d82`, and stored by `0x63d6210c` at
`state+0x428`. This reaches an encoder configuration record, but no evidence
ties that field to Y/UV allocation or the upstream pixel writer. The operator
reports that the copied `+0x654..+0x8db` region repeats `ILCE` / `-7M3`.

The earlier probe build surveyed `+0x180..+0x653`, but this range had no direct
loop reads in the bounded CFG and did not identify Y/UV pointers. The current
probe removes that high-offset dump to keep the USB log compact.

The Imola parameter blocks provide known geometry boundaries but no proven
Y/UV pointer link. `m_open_param` is copied as 0x88 bytes at state `+0x6e4`;
its requested width and height are at `+0x08/+0x0a`, respectively. The 4K open
path writes a 2160 (`0x870`) channel height. `0x63d5c0f6` reads that height at
state `+0x6ee`, and the helper chain stores it at state `+0x428`; this is an
encoder configuration field, with no proven link to Y/UV allocation. The
`m_start_param` copy is 0x74 bytes at state `+0x76c`; `0x639f12bc` copies
halfwords from state `+0x7a0/+0x7a2` into offsets `+0x14/+0x18`. These transfers
identify configured values but not which field controls plane allocation or
is the height. The final consumer of plane pointers and strides remains
unlocated.

Upstream, mode `0x1f` selects FE records `0x63e0d798` / `0x63e12b98` with
active dimensions 3156x3376 and 3164x3376. The cited records
`0x63e0f718` / `0x63e10198` are mode `0x4c/0x4d`, with active dimensions
2164x2160 and 2188x2160. The taller FE dimensions do not prove that the
current 4K YUV ring accepts those lines.

`Sequence_MovieSplit` (`0x639475f8`) reads runtime W/H from sequence fields
`+0x14e/+0x150` into an SSYC stack record and passes index 1 (REC) to the pin
writer. `0x63955c24` populates the `0x3c`-byte pin-row array at
`0x64356e58`. `SyncYCOut` (`0x639563c0`) forms a selected-row pointer at
`0x64356e58 + 0x3c*r5` and passes it as the source to `0x63d8cd96`; that helper
copies the row into a local output object. This traces pin geometry, not Y/UV
allocation capacity. The remaining
2160 boundary has three observed sides: the DMM idx-4 descriptors are
3840x2160, the recorded REC/EE pin data is 3840x2160, and the cited FE records
are 2160. To produce 2304 active lines without ring wrap, the effective
upstream producer and the Y/UV backing allocation/stride must agree on that
height. The exact RAM field and producer write remain unresolved, so no field
patch is justified from these records alone.

The movie APL lookup is also on this path: `apl_mov_get_table` (`0x637791b8`,
`.text`) scans 0x10-byte file-backed `.rodata` entries beginning at
`0x63e08b3c`. The 3840x2160 rows at `+0x00/+0x10` have selector keys 2/3 and
return IDs `0/0x13`; the 4096x2160 rows at `+0x20/+0x30` have keys 2/3 and
return IDs `1/0x14`. `Sequence_Movie` (`0x63957b60..0x63957d00`) reaches this
lookup through `APL_SetMovMode` (`0x6396c230`). Function `0x63776eb0` maps IDs
`0/0x13` to `0xf00` and `1/0x14` to `0x1000`; this is a width/configuration
selection, not proof of active DMA height.

`sapl_mov_set_tbl` (`0x637783de` / `0x637788e2`) selects 8-byte rows from
file-backed `.rodata` at `0x63e05150`; `apl_mov_mem_InitBankInfo`
(`0x63778838`) copies the selected row into `.bss` at `0x641f0974`. The rows
are `{kind, value}`:

| ID | kind | value | resolved APL size row |
|---:|---:|---:|---|
| `00` | 2 | `0x1fe00` | 3840x2160 |
| `01` | 2 | `0x22000` | 4096x2160 |
| `02` | 2 | `0x0f180` | unresolved |
| `03` | 2 | `0x13b00` | 1920x1080 |
| `04` | 2 | `0x15000` | 2048x1080 |
| `05` | 2 | `0x09d80` | 960x1080 |
| `06` | 2 | `0x04b00` | 640x480 |
| `07` | 2 | `0x05a00` | 768x480 |
| `08` | 2 | `0x0e600` | 1280x720 |
| `09` | 2 | `0x12b00` | 1440x812 |
| `0a` | 2 | `0x14d80` | 1440x920 |
| `0b` | 2 | `0x18700` | 1440x1080 |
| `0c` | 2 | `0x07f80` | 960x540 |
| `0d` | 2 | `0x0ff00` | unresolved |
| `0e` | 3 | `0x0c380` | 1440x540 |
| `0f` | 3 | `0x0ff00` | 1920x540 |
| `10` | 3 | `0x07f80` | 960x540 |
| `11` | 3 | `0x0b800` | 720x240 |
| `12` | 3 | `0x0e600` | 720x288 |
| `13` | 2 | `0x1fe00` | 3840x2160 |
| `14` | 2 | `0x22000` | 4096x2160 |
| `15` | `0xf00` | `0x01000` | unresolved |
| `16`–`18` | `0x30e00` | `0x30e00` | unresolved |

For ID 0/13, `0x1fe00 = 3840*34`, where 34 equals
`ceil(2160/64)`; for ID 1/14, `0x22000 = 4096*34`. Other rows do not follow
one universal `W*ceil(H/64)` formula, so these products alone do not identify
the bank field as a plane size, tile count, or vertical limit. The traced
`apl_mov_set_dma_addr` (`0x63777a34`) consumes per-port handles and params,
then updates mutable `.bss` port rows at `0x641ef754` with stride `0x38`. The
kind-`0x10`/sub-1 calls in this path are identity pass-throughs, not handle-to-PA
resolution. The CFG did not expose a W/H write or explicit 2160 write limit.
`pbl_iib` helpers validate ranges/repeat/stop state, but no active writer-height
argument was found. `Sequence_Movie` (`0x63957a10`) reads width/height at
sequence `+0x14e/+0x150` and the second pair at `+0x152/+0x154`; VFX
(`0x63958ef4`) selects height from `+0x150` or `+0x154`. No fixed `0x870`
clamp was found. The exact pixel-writer height remains unresolved.

### ImolaEncAPicture packet and safe capture point

`encode_picture_loop` (`0x639f7144`) loads `arg0 = *(enc_obj+0xe970)` at
`0x639f7634..40` and calls `0x639e3080` with a 0x20c-byte stack packet.
`0x639e08c8` clears the owner buffer at `owner+0x4bc8` during construction;
`0x639e3080` later copies the populated packet there at `0x639e4142..4e` and
does not clear it per call. C0256's first slot-136 callback still saw zeros at
that address because the packet had not yet been sent. `encode_picture_loop`
has paths that skip `0x639e3080`, including the `r6==0` / zero return from
`0x63d5caf8` path (`0x639f7210 -> 0x639f7364 -> 0x639f7d2a`). The exact early
gate taken during C0256 remains unknown.

Within `0x639e3080`, calls at `0x639e3700`, `0x639e370c`, `0x639e3718`, and
`0x639e3724` pass packet words `+0x0c/+0x10/+0x14/+0x18` through
`0x63c0cddc` with `r1=0x10`, `r2=1`; that selector returns the incoming `r0`
unchanged, and the same value is written back. This does not resolve an address
or prove Y/UV roles. Kind `0x10`, sub 2 dispatches through the manager vtable at
`+0x308`; `+0x30c` is used for kind `0x12`, sub 0 or 1. The dynamic virtual
methods remain unresolved. Related constructor paths include `0x63d5c7e0` and
`0x63d5c824`, which call `0x63d5c6d8`, `0x63d5c0d8`, and `0x63d5c0f6`.
The selector dispatch is through a runtime manager object's vtable; no
file-backed writable `.data` callback slot was identified on that inner path.
The confirmed writable callback entry suitable for observation is command
table slot 136 at `0x64718df4`.
The `ImolaEncAPicture` packet has no verified named pitch, height, or Y/UV
fields in `+0x00..+0x40`; do not label any captured word as a physical plane
address without resolving the selector's contract.

The slot-136 observer samples after the stock callback returns. It now retries
until dword 0 at `owner+0x4bc8` equals `0x000000ff`, tracks every callback with an atomic
counter, records the ordinal of the first populated packet, and copies the
first 24 words into reserved probe scratch before publishing completion. The
firmware builder's initialized packet sentinel is dword `0x000000ff`; the
probe latches only on that value. It also records the live
picture-info base and dumps each active row's
`McAvcYcData` header (`+0x00..+0x3f`) and the seven complete `0x24`-byte YC
rows. The table dump ends at `0x6433a44f` inclusive (`0x6433a450` exclusive);
this includes the entire row 6, whereas `0x6433a443` would stop partway through
that row. The observer temporarily changes the slot-136 pointer and uses its
own scratch, but it does not patch firmware `.text` or write geometry.

## Wall B1: `3456x2304` fit and gate status

The arithmetic makes `3456x2304` the better capacity candidate than
`3840x2304`, but it does not prove that the AIC representation fits. At 3456
wide, the image has 7,962,624 luma pixels, 331,776 fewer than the configured
`0x02d9` leaf budget of 8,294,400 B. The width is exactly `54*64` (and
`27*128`), and 2304 is divisible by 16 and 64. If the compressed YC stream
used exactly 1 B per luma pixel, it would fit with 331,776 B spare. No trace
establishes that rate, the per-slot live capacity, or AIC's alignment and
overhead rules. Separate uncompressed NV12 needs 11,943,936 B at 3456x2304 and
13,271,040 B at 3840x2304, both above that configured leaf budget. `YcCompress=1`
is a format/compression selector, not evidence of a 1-B-per-pixel allocation.
The current trace does not distinguish a fixed-rate compressed stream from
separate Y and UV allocations.

The current evidence chain is partial; the unresolved joins are important:

`mode 0x1f -> FE record` is confirmed. Separately,
`ImageParam_Sync -> image-object W/H -> Sequence_MovieSplit -> SSYC pin rows`
and `Sequence_Movie -> VFX/APL configuration` are traced. `DmmConfig.bin`
configures the same unit ID `0x02d9` found in `McAvcYcData`, but live allocation
capacity is unknown. The row-1 selection into `ImageParam_Sync` is verified;
the initializer for that `.bss` row, the `McAvcYcData.UnitHandle` to
`ImolaEncAPicture` descriptor join, and `VFX/APL height` to actual pixel-writer
height remain unproven.

1. Sensor mode `0x1f` is selected by `.text` at `0x637872c4`, which returns
   file-backed FE records `0x63e0d798` / `0x63e12b98` (file offsets
   `0x847798` / `0x84cb98`) describing 3156x3376 / 3164x3376. These source
   records are tall enough for 2304 lines, but their downscale/output role is
   not semantically resolved.
2. Runtime YC state has W/H `3840x2160` at `.bss` `0x6433a378`, unit
   `0x02d9` at `0x6433a388`, and `YcCompress=1` at `0x6433a38c`. This is row 1,
   exactly `0x24` bytes after row 0 at `0x6433a354`. Separate
   `ImageParam_Sync` branches pass row 0 or row 1 to `0x63d41680`; the bounded
   GOT-root audit found no CFG-visible store that initializes either row.
   Selection is therefore verified, while mutation propagation to all four
   `McAvcYcData` size pairs is not.
3. `Sequence_MovieSplit` (`0x639475f8`, `.text`) reads object dimensions at
   `+0x14e/+0x150` and `+0x152/+0x154`; `0x63955c24` copies pin geometry into
   `.bss` rows at `0x64356e58 + 0x3c*n`. `SyncYCOut` consumes a selected row.
   This proves geometry propagation through pin records, not where the pixels
   stop being written.
4. `Sequence_Movie` (`0x63957a10`, `.text`) reads both W/H pairs at
   `+0x14e/+0x150` and `+0x152/+0x154` into movie parameters. VFX
   (`0x63958ef4`, `.text`) directly reads the two height fields and selects
   between them; its local source/destination labels are unresolved. No direct
   2160 active-pixel clamp has been located in this path or in
   `apl_mov_set_dma_addr` (`0x63777a34`). Thus the exact writer/resizer height
   is still unknown.
5. `apl_mov_get_table` (`0x637791b8`, `.text`) accepts exact 3840x2160 and
   4096x2160 rows only: `.rodata` `0x63e08b3c/0x63e08b4c` return IDs `0/0x13`,
   while `0x63e08b5c/0x63e08b6c` return `1/0x14`. There is no 3456x2304 row.
   `sapl_mov_set_tbl` stores the selected ID in `.bss` `0x641f082c`; bank rows
   are copied from `.rodata` `0x63e05150 + 8*id` into `.bss` `0x641f0974`.
   `0x63776eb0` maps IDs `0/0x13` to `0xf00/0xf00` and `1/0x14` to
   `0x1000/0x1000`. Bank rows come from `.rodata` `0x63e05150 + 8*id` and are
   copied to `.bss` `0x641f0974`. `0x1fe00 = 3840*34` and `0x22000 = 4096*34`,
   where 34 is `ceil(2160/64)`, but the other rows disprove a universal
   `W*ceil(H/64)` rule. Neither bank values nor mapped sizes are proven to be
   active height, plane offset, or tile count.
6. DMM config file
   [`DmmConfig.bin`](</home/brennan/a7iii/a7iii/fw_unpacked/firmware.tar_unpacked/0800_appli/setting/DmmConfig.bin>)
   gives unit `0x02d9` extent `0x3f1`, six equal Rule-0 rows of 8,294,400 B
   each. Unit `0x02d7` has extent `0x3ef`, two equal Rule-0 rows of 9,295,872 B
   each. Their config ancestry shares `0x33` / `0x1f1` branches; row counts do
   not establish live slots or whether `0x02d7` is a plane, AIC metadata, or a
   display buffer. The config is passed to `dmm.ko` at module initialization;
   a live runtime capacity field and mode-switch reload behavior were not
   found.
7. `picture_info+0x04..+0x3f` is `McAvcYcData`: it carries unit `0x02d9`, a
   per-row handle, and four `3840x2160` size pairs. The record has geometry and
   a handle, not Y/UV PAs or strides. No proven edge connects this row's handle
   to the words copied into `ImolaEncAPicture`.
8. `encode_picture_loop` loads the APicture owner from `*(enc_obj+0xe970)` and
   the `0x639e3080` path copies a 0x20c-byte packet to `owner+0x4bc8`. Four
   packet words are passed through `0x63c0cddc` selector 1 and written back;
   their address semantics and plane roles remain unknown. The extended
   slot-136 probe captures the first 24 words after the stock callback returns,
   so it does not rely on packet retention until OFF. This verifies a safe
   observation path, not a Y/UV address interpretation.

| Gate | Address / class | Effect for 3456x2304 | Persistence / what remains |
|---|---|---|---|
| Sensor source | `0x637872c4` `.text`; FE records `0x63e0d798/0x63e12b98` file-backed | Mode `0x1f` provides 3376-line inputs; no source-height shortage for 2304 | ROM code/table state; a new mode patch would need a firmware or loaded-module change. Which FE field drives scaling is unresolved. |
| YC config and initializer | `0x6433a378/0x6433a388/0x6433a38c` `.bss`; initializer `0x6392a844` `.text` | Live tuple is 3840x2160 / `0x02d9` / comp 1; initializer is known, invocation timing is not | Volatile RAM. A direct write may be overwritten; boot versus mode-switch reinitialization is unresolved. |
| Image/pin geometry | `0x63934a40`, `0x63d41680`, `0x639475f8`, `0x63955c24` `.text`; descriptors/pins in `.bss` | Geometry copies through image objects and SSYC pin rows; direct propagation from `0x6433a378` and pixel-write effect unproven | Runtime state is volatile. Any code-side change needs a loaded module/MLV2 reload; no data-only patch set is established. |
| VFX / pixel writer | `0x63958ef4`, `0x63777a34`, `0x63776eb0` `.text` | No proven 2160 write-height clamp or 3456 scaling rule | Exact writer parameter is unresolved; if a `.text` gate is required, it needs a code hook and module reload. |
| APL lookup and bank tables | `0x637791b8`, `0x6377839c`, `0x63778838` `.text`; `0x63e08b3c..0x63e08b6c`, `0x63e05150..` file-backed `.rodata`; selected state `.bss` | Sequence dimensions reach the exact-row lookup; 3456x2304 misses. The selected ID configures width-like fields and a bank stride, but active pixel pitch/height semantics remain unproven. | A new matching profile must also have valid width and bank rows. No minimal data-only route is verified; RAM state is volatile. |
| DMM unit `0x02d9` | External `DmmConfig.bin`; parser `dmm.ko` module-init; runtime allocation extent unknown | 8,294,400 B configured per alternative; 3456 fit is conditional on AIC bytes and live extent | Config is read at module initialization. No writable post-boot size field or reload trigger identified. |
| YUV ring descriptors | `0x63de8ed8/0x63de8f80/0x63de9028`, live records; exact ELF class unresolved | Observed descriptor height/stride is 2160, pool ID 665; row wrap is consistent with a 2160 boundary | Runtime descriptor class and owner unresolved; no allocation resize or adjacent-slot guarantee. |
| VCD / Wall-A hooks | `vcd_firmware.bin+0x118ae8` RAM bind-mount patch; Stage3B1b/B2 module code | VCD changes instruction `0x2c420811 -> 0x2c4208a1` for CREATE_CH height only. Stage3 hooks change `0x08700f00 -> 0x09000f00`; 3456x2304 needs `0x09000d80` | VCD does not set width, so it does not by itself enable 3456. Retargeting Stage3 constants requires rebuilt modules and MLV2 reload/power cycle; not a `.data`-only persistent edit. |
| `McAvcYcData` to APicture | Picture rows at `0x71772ed8`; packet owner pointer in runtime object at `enc_obj+0xe970`; copy code `.text` at `0x639e3080` | Packet at `owner+0x4bc8`; first `0x60` bytes can be latched after stock call. Handle-to-plane mapping and packet address semantics unresolved | Packet buffer is runtime object state. Slot-136 observation uses a temporary writable table pointer and reserved scratch; no firmware `.text` patch or geometry write. Capture is ready for one read-only run. |

Wall C remains distinct from this output-format problem. The audited stock
timed-video mode table has no mode above 3376 active lines at 24 fps or faster;
the 4000-line entries are still/slow paths. The source tables at
`0x63e20978/0x63e20f58/0x63e21840` are file-backed, installer `0x637b2dc0`
is `.text`, and runtime `rt_t14` at `0x64200000` is `.bss`. True >3376-line
sensor readout therefore needs a changed sensor/receiver timing mode; no
specific VTOTAL register is identified by this pass.

**Recommended next step:** use the rebuilt RouteFYuvProbe for a read-only
capture alongside the already verified Wall-A modules. It snapshots the first
APicture packet after the stock callback, dumps all active `McAvcYcData`
headers, and dumps complete YC table rows 0–6. Compare the selected row's
handle with packet words `+0x0c/+0x14` and the live YC row; keep all packet
words unlabeled because selector-1 is an identity operation and their address
and plane semantics remain unverified. Do not change geometry on this run.

## The 68:45 file

C0247 was recorded after Stage 2B deliberately set active `ValidSizeX=3264`
while height stayed 2160 and the canvas stayed 3840x2160. The file ratio is
`3264/2160 = 68/45` (divide both by 48). This was a horizontal crop of the
3840-wide input, not extra sensor area. The number 3264 also equals the
horizontal stride of Sony's idx-6 row (`logical W=3240`, `H=2160`, `Hstride=3264`),
but that is a numerical coincidence: Stage 2B's 3264 choice was deliberate,
not a mistake that copied the stride into `ValidSizeX`. The choice landed on
the 64-aligned width nearest exact 3:2 at height 2160. C0251–C0255 at
3840x2304 are 5:3 and are a separate Wall-A result.

## Rebuilt-module preflight

`RouteFYuvProbe.mod`: 6,280 bytes,
SHA-256 `2aa0fe383f5eaa87b7246514e7a599df1fe98770f545130495435df2fdda7785`.
The builder pins firmware and checks `functions.json` CFG spans, the packet
copy/sentinel path, head-only record dump, bounded APL reads, and scratch
separation. SMOD `f34=0`, BSS 0, 192 direct branches/calls with zero
out-of-bounds targets, and the disassembled 128-byte trampoline with balanced
stack pass. Compiler stack use is max 280 B, aggregate 984 B. The trampoline
atomically counts callbacks, retries unless packet dword 0 is `0x000000ff`, snapshots 24 words
from `owner+0x4bc8`, and publishes completion after a DMB.

`RouteFStage3B2.mod`: 2,568 bytes,
SHA-256 `3166ed5ca9ec2643a01f68863f01c8ed87a7cffb64e66326f8cfe7804ca94cb9`.
The builder verifies `f34=0`, BSS 0, 71 direct branches/calls with zero
out-of-bounds targets, and a clean 112-byte trampoline image / 92-byte code
with balanced stack and scratch disjointness from Stage3B1b and VcdPatch2304.

The private bundle was refreshed offline with the exact YUV module above.
`MLV2.TAR` is 378,880 bytes, SHA-256
`46aec88d4e557f4acd71cad73c626abec1792206bc62152bd8aa4ad29e02590a`;
`libJit.so` is 17,116 bytes, SHA-256
`ee32c9c1fc694d50e9ce9e24c4a8d1b779c9a5a416715a17409ee2680eb59297`.
`verify_bundle()` passed, and the archive's `RouteFYuvProbe.mod` member matches
the standalone module byte-for-byte. The next capture procedure is
[WALL_B_OPERATOR_RUNBOOK.md](WALL_B_OPERATOR_RUNBOOK.md). Nothing was staged
to the camera, and no camera test was run with these rebuilt artifacts.

### Wave 93 (2026-12-13): YC initializer unresolved at the time; APicture latch and log are fixed

#### Track A — YC row source

The seven-row array occupies `.bss` `0x6433a354..0x6433a44f` (image offsets
`0xd74354..0xd7444f` are all zero). GOT slot `0x64755058` roots at
`0x6433a2ec`; `gotxref` reports 67 sites in 48 CFG functions. The Wave 93
audit did not find a row writer; Wave 94 traces a missed initializer whose
GOT base spills to stack and whose stores go through a helper. The proven
read/copy path remains `ImageParam_Sync` passing row 0 or row 1 to
`0x63d41680`.

Row 1 at `0x6433a378` is `3840x2160`; `+0x04=0x02d7`, `+0x08=1`,
`+0x0a/+0x0c=3840/2160`, and `+0x10=0x02d9`. The copied W/H pair lands in
sequence object `+0x14e/+0x150`. ROM occurrences `0x63e3cdb4` (`0x02d7`, file
offset `0x876db4`) and `0x63e3cdcc` (`0x02d9`, offset `0x876dcc`) are DMM ID
registry records with no proven dataflow into the YC BSS array. Boot-time vs
mode-switch population remains unknown; editing these ROM occurrences has no
evidenced effect on the rows.

Across the live rows, the mapped prefix is `+0x00/+0x02` = `u16 W1/H1`,
`+0x04` = `u32 unit_id_0`, `+0x08` = `u16 flag`, `+0x0a/+0x0c` = `u16 W2/H2`,
`+0x10` = `u32 unit_id_1`, and `+0x14/+0x15` = compression and scan/interlace
bytes. Helper `0x63d41680` also copies `+0x16/+0x18` as the second sequence
W/H pair into object `+0x152/+0x154`; labels for `+0x1a..+0x23` remain
unresolved. Row 1 has W1/H1 and W2/H2 both 3840/2160, IDs `0x02d7/0x02d9`,
flag 1, comp 1, scan/interlace 0.

#### Track B — DMM units and selector semantics

In pinned `DmmConfig.bin` (76,524 B, SHA-256
`3de50aead57d7ceb4d39e0ba75073d0c8c316707d65cbeb42c46faa326685262`), unit
`0x02d7` maps to extent `0x3ef`, Rule 0 only, with two configured records at
file offsets `0x6670` and `0x6684`; each has a `0x8dd800` (9,295,872 B)
budget. The extent fields themselves are at `0x6674` and `0x6688`. Unit
`0x02d9` maps to extent `0x3f1`, Rule 0 only, with six equal `0x7e9000`
(8,294,400 B) records. Neither record count proves live allocation slots or
establishes whether `0x02d7` is a second plane, AIC metadata, or display data.

`0x63c0cddc` (`.text`, file offset `0x64ddc`) returns incoming `r0` unchanged
for kind `0x10`, sub 1. `0x639e3080` passes packet words `+0x0c/+0x10/+0x14/
+0x18` through that case and writes the same words back. Kind `0x10`, sub 2
uses the manager vtable at `+0x308`; `+0x30c` is used for kind `0x12`, sub 0
or 1. The dynamic virtual methods and the address space of sub-2 returns
remain unresolved.

#### Track C — first populated APicture packet

`0x639e08c8` zeroes `owner+0x4bc8..+0x4dd3` (0x20c bytes) at construction.
`0x639e3080` does not clear this buffer per call; after queue and validation
gates it copies a populated packet at `0x639e414e`. C0256's owner buffer
`0x64379844` was zero at slot-136 call 1. `encode_picture_loop` can skip the
copier when the input state is zero and `0x63d5caf8` returns zero, but the
specific C0256 early gate is not identified.

The initialized packet's dword 0 is `0x000000ff`: setup at `0x639f86c0`
writes byte `+0x804=0xff` and halfword `+0x806=0`, then `0x63d5c6d8` copies
them to packet `+0`. The probe now retries unless packet dword 0 equals `0x000000ff`, counts all
slot-136 invocations with an atomic counter, and stores the successful
invocation ordinal at scratch `+0x0c`. It copies the first 24 words and stores
the source VA at telemetry `+0x34` before publishing DONE. A reused owner could
retain a prior nonzero packet until reconstruction; C0256 began with a zeroed
buffer.

#### Track D — sequence/VFX/APL and bounded runtime snapshots

`Sequence_MovieSplit` (`0x639475f8`) reads both sequence W/H pairs at
`+0x14e/+0x150` and `+0x152/+0x154` into SSYC parameters. `Sequence_Movie`
(`0x63957a10`) reads `+0x14e/+0x150`; VFX (`0x63958ef4`) selects heights
from `+0x150/+0x154`. APL lookup rows cover 3840x2160 and 4096x2160, but no
active pixel-writer parameter or 2160 clamp was found. APL bank state
`[0x641f0974,0x641f0994)` and port state `[0x641ef754,0x641ef914)` fall inside
the image zero-fill `.bss` interval `0x64045400..0x64696c00`. The port rows
are mutable and `apl_mov_set_dma_addr` (`0x63777a34`) writes into them; the
probe maps both spans with `PROT_READ`. Their raw values remain unlabeled for
pitch/address semantics.

#### Updated offline probe and next run

The OFF dump omits the old `picrec_hi` range and emits active record heads
`+0x00..+0x3f`, the seven YC rows, the APicture snapshot, and the two bounded
APL BSS spans. With eight active records, the expected log is about 4–6 KB,
below the reported ~50 KB USB scrape stall range. The rebuilt module is 6,280
bytes, SHA-256
`2aa0fe383f5eaa87b7246514e7a599df1fe98770f545130495435df2fdda7785`.
Preflight: 128-byte balanced trampoline, 192 in-bounds branch/call sites,
`f34=0`, BSS 0, max stack 280 B / aggregate 984 B. Geometry writes remain
zero. The next camera step is a read-only probe capture alongside the verified
Wall-A modules; do not change geometry on that run. No camera staging or test
was done for this update.

### Wave 94 (2026-12-13): VCD packet audit, FE consumers, YC initializer, and Wall C timing

#### MIPS32 VCD geometry and APicture command

`/home/brennan/a7iii/a7iii/fw_unpacked/firmware.tar_unpacked/0700_part_image/dev/nflasha15_unpacked/codec/vcd_firmware.bin`
is `0x5316dc` bytes, base `0x80000000`, SHA-256
`18b06ba859d7849c702b3d77c9e86c9141f29b70c0989aa036758dc8f1c09cb2`.
CmdNum `0x0f` maps through table `0x8019d490` to `CREATE_CH` handler
`0x80115ccc`; its dimension checker is `0x80118aac`. The checker subtracts
`0x60` from each `u16`: width is bounded by `<0xfa1` (96–4096), while height
uses `<0x811` (96–2160). The Wall A patch at file offset `0x118ae8` changes
the latter threshold to `<0x8a1` (96–2304). Width 3456 passes the stock
CREATE_CH bound.

CmdNum `0x1e` selects `ENC_START` handler `0x80116378`; it checks width at
`+0x0c`, height at `+0x10`, and stride at `+0x14`. With `YcCompress=1`, ARM
start-param setup selects input format 3 (one-plane 4:2:2 APL0 50% DPCM).
Format 3 requires a 64-pixel rounded stride plus X offset and 16-byte stride
alignment. Width 3456 is divisible by both 64 and 16, so it passes when X
offset is zero. The Wall A height patch does not change the ARM-side 3840
width configuration. The VCD UV-offset/strip-count formula remains unknown.

CmdNum `0x1f` maps to `ENC_A_PICTURE` handler `0x80116ba4`. Its packet base
is `$s3`; verified outer-packet reads are:

| Offset | Verified use |
|---|---|
| `+0x04` | byte control, must be `<16` |
| `+0x08..+0x0b` | byte controls; bit 0 of `+0x0b` enables the optional `+0x18` path |
| `+0x0c` | selector choosing whether `+0x20` or `+0x24` supplies an address |
| `+0x10` | address; 64-byte alignment/range checked, translated through MBUS `0x8066xxxx` |
| `+0x14` | not read as an outer command-packet field by this handler |
| `+0x18` | conditional address if `(+0x0b & 1) != 0`; passed to `0x8011945c` with selector `0x1f` |
| `+0x20` / `+0x24` | selected address, alignment/range checked |
| `+0x34` | another address, alignment/range checked |

Offsets omitted from this table have no assigned meaning in the bounded
handler trace; this is not a complete typed layout for every byte through
`+0x5f`.

The `+0x10` buffer is cache-invalidated for `0x40` bytes and checked by
`0x80119420`, which reads payload offsets `+0x00/+0x10/+0x14`. The conditional
`+0x18` buffer's selector-`0x1f` parser reads payload byte `+0` and requires
zero. These checks do not identify Y/UV planes, pitch, height, or AIC metadata.
They are MBUS-window addresses used for validation/cache handling, not proven
physical plane addresses. ARM `ImolaEncAPicture` words `+0x0c/+0x10/+0x14/+0x18`
pass unchanged through selector 1 of `0x63c0cddc`; static evidence does not
prove they are the same fields as the separately built MIPS command packet.

#### Mode `0x1f` FE record consumers

Selector `0x637872c4` returns mode-`0x1f` records at `0x63e0d798` (subchannel
10; file offset `0x847798`) and `0x63e12b98` (subchannel 25; file offset
`0x84cb98`), both `.rodata`:

| Record | `+0x10/+0x12` | `+0x44` | `+0x60`, `+0x7c`, `+0xa4`, `+0xd0` | `+0xea/+0xec` |
|---|---:|---:|---:|---:|
| subchannel 10 | `3156x3376` | `3168` | each pair `1968x2376` | `0/0` |
| subchannel 25 | `3164x3376` | `3168` | each pair `1968x2376` | `2848/2856` |

The runtime copier `0x63ccca90` stages `+0x10/+0x12`, `+0x44`, `+0x60`,
`+0x7c`, and `+0xa4`; it maps `+0xd0/+0xd2` to destination `+0x5b0/+0x5b4`
and `+0xea/+0xec` to `+0x60c/+0x610`. Another consumer (`0x63cc9974`)
propagates subchannel-25 `+0xd2` into an output/config pair. No 2160-line trim
appears in the reviewed consumers. These FE fields reach a runtime config
object, but the last link to a pixel-writer register or YUV allocation is open;
field roles beyond the selector's dimensions are not assigned.

#### Wall C: timed readout records and limits

The `.rodata` source arrays are ID list `0x63e20978` (file `+0x85a978`),
timing rows `0x63e20f58` (`+0x85af58`, stride `0x18`), geometry rows
`0x63e21840` (`+0x85b840`, stride `0x4c`), and descriptor-D rows
`0x63e22724` (file `+0x85c724`). Installer `0x637b2dc0` builds the
47-by-`0x78` runtime `rt_t14` table at `.bss` `0x64200000` (file image
offset `+0xc3a000`).

| `rt_t14` row | ID | Active `W x Ht` | `H x V` | Rate/status |
|---:|---:|---:|---:|---|
| 27 | `0x89` | `6000x3376` | `1x1` | still sentinel |
| 28 | `0x1f` | `6000x3376` | `525x2860` | `23.976` video |
| 30–32 | `0x0b/0x37/0x50` | `2000x4000` | `1120x4500` | `7.143` |
| 33–34 | `0x68/0x4e` | `2000x4000` | `637x4500` | `12.559` |
| 41–43 | `0xac/0xb0/0xc6` | `6000x4000` | `800x1` | still sentinels |

Raw `rt_t14` indicators `(w1,bpp,H2,w27)` are row 27 `(3,12,836,1)`, row 28
`(3,12,836,1718)`, rows 30–32 `(0,4,1120,4064)`, rows 33–34
`(0,4,637,4064)`, and rows 41–43 `(0/0/3,12,256/293/330,16002/16002/8001)`.
These raw fields are recorded without assigning sensor binning semantics.

Near-3:2 records also include row 16 `0x44` (`2000x1332`, 29.970), row 17
`0x45` (`1312x872`, 29.970), and row 29 `0x0f` (`1024x684`, 29.970).
These are not eligible for the movie FE selector's subchannels 10/25. Still
records `0xac/0xb0/0xc6` and `0xaf/0xb3/0xc9` (`3936x2624`) use the `V=1`
still sentinel; they do not establish a timed 3:2 video mode.

Mode `0x1f`'s `H x V = 525x2860`; the clock table at `0x63e4e79c` contains
72 MHz, which gives 47.952 timing units/s, while the observed output is
23.976 fps. A descriptor byte `+1=2` is present, but its physical line meaning
and clock consumer are untraced. Therefore the 4000-line frame-margin estimate
and physical line time are unresolved. At 6000-pixel width, moving from 3376
to 4000 active lines raises nominal pixel payload from about 485.66 to 575.42
Mpixels/s (+18.5%), but the sensor/CSI throughput ceiling is unknown.

IMX410 mode `0x1f` selects a 229-by-24-byte runtime register-list region at
`0x646f0320` (file image offset `+0x112a320`); its exact sensor-register
meanings remain unresolved. The still IDs `0xac/0xb0/0xc6` have not been
linked through `ID_LIST` and `drvp_ids_cols` to selected register-list bytes.
No stock full-width timed movie mode above 3376 lines at 24 fps or faster is
established. Wall C requires
coordinated continuous IMX410 timing, `rt_t14` H/V/readout geometry, matching
FE records, and receiver vertical timing/acceptance; the receiver's active
height ceiling is still unknown.

#### YC table initializer correction

Wave 93's negative writer result was incomplete. The alternate scan finds two
GOT words in the file-backed range `0x647538b4..0x6475e578` that point into the
wider root region: `0x64755058` (`0x6433a2ec`) and `0x64756064`
(`0x6433a2dc`). Their file offsets are `+0x118f058` and `+0x1190064`.
Only the first roots the YC rows. `picmap` finds no direct
target in `0x6433a354..0x6433a44f`; its hits at `0x6433a2ac` and `0x6433a2c4`
are before the row array. The second GOT slot has four read sites and does not
target a row. CFG decoding finds 29 `MOVW` immediates matching IDs
`0x02d7/0x02d9/0x0298/0x0296`.

The writer is `0x6392a844` (file `+0x364844`, `.text`, string xref
`Initialize/StaticSetInfo.cpp`). It resolves PIC target `0x647538b4` at
`0x6392a84e`, spills the GOT base at `[sp+0x2c]`, reloads it with offset
`0x17a4`, and gets root `0x6433a2ec` from file-backed GOT/data slot
`0x64755058` (file `+0x118f058`). It calls row-store helper `0x63d40200`
(file `+0x77a200`, `.text`; its only caller is `0x6392a844`) with
`r0 = root + row_offset`; `recscan` confirms stores to row offsets
`+0x00/+0x02/+0x04/+0x08/+0x0a/+0x0c/+0x10/+0x14/+0x15/+0x16/+0x18/+0x1c/+0x20/+0x21`.

For the 4K row, call site `0x6392a954` passes
`r0=root+0x8c=0x6433a378` (file `+0xd74378`),
W1/H1 `3840/2160`, unit ID 0 `0x02d7`, flag `1`, W2/H2 `3840/2160`, unit ID
1 `0x02d9`, `YcCompress=1`, scan `0`, and zeroes at
`+0x16/+0x18/+0x1c/+0x20/+0x21`;
`+0x22/+0x23` are not written by the helper. The `0x02d7` value is formed by
subtracting 2 from immediate `0x02d9` at `0x6392a92a`. The `1024x684` row-0
branch also builds `0x0400/0x02ac` in `.text`; 13 matching `.rodata` byte-pair
hits (first at `0x63e0b2e8`, file `+0x8452e8`) are not the source used by this
call. The `.rodata` DMM registry `0x02d7` occurrence at `0x63e3cdb4` (file
`+0x876db4`) likewise has no writer dataflow. Thus the table is runtime
`.bss` populated from `.text` constants, not an external descriptor. The
initializer runs through veneer `0x63d401fc` into `0x6392a4ec`; exact boot
versus mode-switch trigger remains unproven.

### Wave 95 (2026-12-13): Wall B1 `3456x2304` static blueprint

This is a read-only map of known gates, not a camera-ready geometry patch. For
ARM addresses below, `av-cam.bin` file offset is `VA - 0x635c6000`; VCD offsets
are relative to `vcd_firmware.bin` base `0x80000000`.

#### Gate map

| Gate | Address / file offset / class | Finding for `3456x2304` (`0x09000d80`) |
|---|---|---|
| YC row source | `0x6433a378` (`+0xd74378`) and `+0x0a` at `0x6433a382` (`+0xd74382`), `.bss`; writer `0x6392a844` (`+0x364844`) via `0x63d40200` (`+0x77a200`), `.text` | Row 1 holds two W/H pairs, both `3840x2160`; both pairs are candidate inputs to change to `3456x2304`. `ImageParam_Sync` selects row 1 and `0x63d41680` copies both pairs to sequence object offsets `+0x14e/+0x150` and `+0x152/+0x154`. The initializer's invocation timing is unresolved, and the row-to-four-`McAvcYcData` size propagation is not proven. |
| `ImageParam_Sync` conditional conversion | `0x63934a04..0x63934a2c` (`+0x36ea04..+0x36ea2c`) and `0x63934a4c..0x63934a74` (`+0x36ea4c..+0x36ea74`), `.text`; height halve at `0x639349f0` (`+0x36e9f0`) | If `[object+0x1ac] == 2` and area exceeds `0xe1000`, the path substitutes `1024x684`; `3456x2304` exceeds that area threshold. Another flag can halve height. Whether either branch is active for this movie path is a runtime-state question. |
| Movie split clamp | `0x63947820..0x63947842` (`+0x381820..+0x381842`), `.text` | If `seq+0xe58` is 1 or 6 and width exceeds 1920, it forces `1920x1080`; otherwise this clamp does not reject the target. The active selector value must be confirmed. |
| Sequence / VFX propagation | `Sequence_Movie` `0x63957a10` (`+0x391a10`), `VFX` `0x63958ef4` (`+0x392ef4`), `0x63a4af18` (`+0x484f18`), `.text` | Sequence passes its W/H pair into `APL_SetMovMode`; VFX reads both sequence heights and passes selected values in a request to `0x63a4af18`. No active 2160 pixel-writer clamp or final hardware/register sink was identified. `0x63958a18` (`+0x392a18`) sends width 3456 through a non-fatal generic arm and reuses the 3840 parameter pointer; this is not a dedicated 3456 setup. |
| APL exact-size lookup | `0x637791b8` (`+0x1b31b8`), `.text`; rows at `0x63e08b3c` (`+0x842b3c`), `.rodata` | Exact rows cover `3840x2160` (IDs 0/`0x13`, keys 2/3) and `4096x2160` (IDs 1/`0x14`, keys 2/3). No `3456x2304` row exists. A miss writes output ID `-1` and returns status 1; `APL_SetMovMode` at `0x6396c230` (`+0x3a6230`) does not branch immediately on that status. Subsequent handling of ID `-1` is not proven safe. |
| APL width/profile and bank stride | `0x63776eb0` (`+0x1b0eb0`), `0x6377839c` (`+0x1b239c`), `0x63778934/0x63778958` (`+0x1b2934/+0x1b2958`), `0x63777a34` (`+0x1b1a34`), `.text`; source rows `0x63e05150` (`+0x83f150`) and geometry rows `0x63e4c17c/0x63e4c224` (`+0x88617c/+0x886224`), `.rodata`; selected state `0x641f082c/0x641f0974/0x641f083c` (`+0xc2a82c/+0xc2a974/+0xc2a83c`), `.bss` | IDs 0/`0x13` produce width-like values `0xf00`; IDs 1/`0x14` produce `0x1000`. The Movie caller copies these to sequence `+0x156/+0x15a`; they are not proven line pitch or strip width. Bank `kind=2` is a two-slot bound; `0x1fe00` is consumed as a byte step in `base + stride*slot` DMA-address setup. Its AIC/frame-size meaning is unknown. A new profile needs a 3456 width mapping, a compatible geometry row, and a verified bank step; no minimal data-only row edit is established. |
| Imola open-time dimensions | `0x6368b7f4` (`+0x0c57f4`), `0x639f45c4` (`+0x42e5c4`), `0x639f1e78` (`+0x42be78`), `.text`; ROM tables `0x63e389d8` (`+0x8729d8`) and `0x63e34054` (`+0x86e054`), `.rodata` | Open lookup keys come from request `+0x08/+0x0a` (stock PRM dimensions), not the YC start-size fields. Keeping the request at `3840x2160` preserves the stock exact-size match. Changing the open request itself to `3456x2304` misses the stock 4K row; an added/edited codec row would then be needed. The resulting container/mux dimensions with distinct open and YC sizes remain unverified. |
| Imola start-size and pitch fields | `0x6368bda8` (`+0x0c5da8`), builder `0x639f12bc` (`+0x42b2bc`), copy helper `0x63d5c088` (`+0x796088`), `.text` | State `+0x79c/+0x79e` goes to packet `+0x0c/+0x10` as valid offsets; `+0x7a0/+0x7a2` goes to `+0x14/+0x18` as valid W/H; `+0x798` goes to `+0x1c` as CanvasSizeX/line-pitch input. For `YcCompress=1`, packet byte `+0x50=3`; separate byte `+0x23=2` is not that format selector. `start_event+0x34` is copied into state `+0x7a0`, so Stage3B2 currently changes valid size `3840x2160 -> 3840x2304`. For B1, that injected word must become `0x09000d80`; the `+0x1c` pitch input must also be observed and resolve to 3456. Its live source is not fully traced. |
| VCD `CREATE_CH` / `ENC_START` | MIPS `.text`: `0x80118aac` (file `+0x118aac`), patched threshold at `0x80118ae8` (file `+0x118ae8`); `ENC_START` handler `0x80116378` (`+0x116378`), nested checker `0x80118c98` (`+0x118c98`) | The existing threshold patch raises height max to 2304; width 3456 passes the stock 4096 bound. The nested geometry checker accepts even W 32–4096, H 16–4096. Under nested format byte `+0x48==3`, stride must be 64–65532, at least `round_up(W + X-offset,64)`, and 16-byte aligned. `3456,2304,3456,X=0` passes these numeric checks. ARM Imola packet `+0x50=3` is confirmed, but its mapping to nested MIPS `+0x48` is not; the outer MIPS command `+0x0c/+0x10/+0x14` are checked pointers, not these geometry values. |
| Wall-A Stage3 modules | `RouteFStage3B1b` `st3cch[6]` hook and `RouteFStage3B2` start-event hook; loaded `.mod` code, outside `av-cam.bin` | Both currently inject `0x09000f00` (3840x2304). The 3456 target requires `0x09000d80` at both geometry sources. The existing VCD patch only changes height validation and supplies no width. Retargeting module constants requires a rebuilt/reloaded module in a later authorized pass. |
| DMM extent and YUV ring | DMM unit `0x02d9` external `DmmConfig.bin`; descriptors `0x63de8ed8/0x63de8f80/0x63de9028` (`+0x822ed8/+0x822f80/+0x823028`), runtime records | Configured 8,294,400-B leaf exceeds the 7,962,624-byte target pixel count, but only conditionally fits a 1-byte-per-pixel representation; uncompressed NV12 is 11,943,936 B. Live AIC overhead, actual slot extent, and ring height remain unproven. Existing descriptor height is 2160 and the wrap/PAs still need correlation. |

#### Blueprint status

The numeric VCD geometry limits do not block `3456x2304` once the existing
height-threshold patch is active. The blocking work is upstream: a valid APL
profile/width/bank tuple, correct YC record propagation, a 3456 start pitch,
and confirmation that conditional `ImageParam_Sync`/movie-split branches do
not override the target. The observed 3456 luma count is below unit `0x02d9`'s
configured leaf size, but this is not a proof of compressed-frame capacity.

The lean `RouteFYuvProbe` capture should first verify all four live
`McAvcYcData` sizes, selected APL profile ID and bank fields, Imola start
`+0x14/+0x18/+0x1c/+0x50`, and resolved Y/UV addresses/strides. At the end of
Wave 95, the nested ARM-to-MIPS descriptor mapping was still open; Wave 96
below closes it. The APL bank step, active conditional branches, and YUV
writer height remain unresolved, so this static pass does not justify a
geometry experiment. No module/bundle was built or changed, and no camera
action was performed.

### Wave 96 (2026-12-13): VFX/YC/APL/ENC_START closure

This read-only pass closes the ARM-to-MIPS `ENC_START` geometry mapping and
the APL lookup failure behavior. It does not locate the final VFX pixel-writer
sink or prove the live `McAvcYcData` dimensions and CanvasSizeX source. ARM
file offsets are `VA - 0x635c6000`; VCD offsets are `VA - 0x80000000`.

#### Wall B1 gate-table updates

| Gate | Address / file offset / class | Wave 96 result for `3456x2304` |
|---|---|---|
| YC initializer and lifetime | `0x6392a4ec` (`+0x3644ec`) -> `0x6392a844` (`+0x364844`), `.text`; row `0x6433a378` (`+0xd74378`), `.bss` | `0x6392a4ec` has the mapped caller veneer `0x63d401fc`; initializer writes row-1 W1/H1 and W2/H2 as `3840x2160`. No bounded `.init_array` pointer was found. Whether the initializer reruns on mode change or REC start is unresolved; RAM edits cannot be assumed persistent. |
| YC row into sequence / pin record | `ImageParam_Sync` `0x639345d8` (`+0x36e5d8`) -> `0x63d41680` (`+0x7b680`); `Sequence_MovieSplit` `0x639475f8` (`+0x3815f8`); `0x63955c24` (`+0x399c24`) | Row `+0x0a/+0x0c` W2/H2 become sequence `+0x14e/+0x150`; row `+0x00..+0x03` is mirrored at `+0x168`. The second sequence pair comes from row `+0x16..+0x19`, initialized zero. Split pin 1 copies sequence-derived pairs into `.bss` `0x64356e58 + pin*0x3c`, but propagation through `SyncYCOut` to all four final `McAvcYcData` size pairs is not fully traced. |
| Conditional size clamps | `0x63934680..0x6393469a` (`+0x36e680..+0x36e69a`); `0x63934972..0x6393497e` (`+0x36e972..+0x36e97e`); `0x6395830c` (`+0x39270c`), `.text` | `[image_obj+0x1ac]` is copied from descriptor `[r5+8]+0xb4`; the producer/meaning is unknown. `seq+0xe58` comes from selected root descriptor `+0x5d0` (root index uses `[root+0x689]&7`). The EE path can rewrite selector values 2–5 to 1 when global `0x64688b25` is set (EE row value 802 or 811); initial selector values and target-path activity remain unresolved. |
| VFX request and sink | `0x63958ef4` (`+0x392ef4`) -> `0x63a4af18` (`+0x484f18`), `.text` | VFX reads sequence heights `+0x150/+0x154`; the sink copies request blocks and dispatches IPC. The four height words land at message `+0x24/+0x34/+0xf4/+0x10c`. No direct MMIO write, 2160 ceiling, or height lookup was found in this bounded path. The final service-side resizer/DMA sink is unresolved. |
| APL lookup and profile tables | lookup `0x637791b8` (`+0x1b31b8`), `.text`; exact-size table `0x63e08b3c` (`+0x842b3c`), `.rodata`; config index `0x63e052a0` (`+0x83f2a0`), `.rodata` | A miss returns status 1 and profile ID `-1`. The wrapper stores `-1`; `0x63779004` then indexes the 0x38-byte config array at `base + 0x38*id` without a bounds check, so the miss is an out-of-bounds read path, not a verified graceful skip. No `3456x2304` profile exists. A row-only edit is not established as safe. |
| APL geometry/bank consumers | geometry rows `0x63e4c17c` (`+0x88617c`) / `0x63e4c224` (`+0x886224`) and bank rows `0x63e05150` (`+0x83f150`), `.rodata`; runtime bank `0x641f0974` (`+0xc2a974`), `.bss` | Geometry rows for IDs 0/1/3/`0x13` are respectively `1920x2160`, `2048x2160`, `1920x1080`, `1920x2160`; the second table gives `1920x540`, `2048x540`, `1920x648`, `1920x540`. They feed the encoder-core APL configuration path, not a proven active YC-frame DMA. Bank `kind=2` bounds two slots; step `0x1fe00` (ID 0/`0x13`) is used in slot address arithmetic, but its relationship to frame pitch/capacity is unknown. |
| VDF pool descriptors | table bases `0x63de8e78` (`+0x822e78`), `0x63de8f20` (`+0x822f20`), `0x63de8fc8` (`+0x822fc8`), `.rodata`; row-4 descriptors `0x63de8ed8/0x63de8f80/0x63de9028` (`+0x822ed8/+0x822f80/+0x823028`) | Indexed by VDF YUV update/resize routines, including `VdfInputCmdUpdateYuv` at `0x63737c24` (`+0x1b1c24`). These 3840x2160 pool-665 descriptors are not proven to feed the movie REC pixel writer or set its write height/capacity. |
| Imola `ENC_START` shared packet | ARM `0x639e09b0` (`+0x41a9b0`), `0x639e4498` (`+0x41e498`), `0x639fbfb0` (`+0x435fb0`); VCD `0x80116378` (`+0x116378`), `0x80118c98` (`+0x118c98`) | ARM copies 0x80 bytes from packet `+0x08` into a shared block; command `0x1e` passes that block pointer at outer packet `+0x0c`. The MIPS checker receives the shared-block base. Exact mapping: ARM `+0x14/+0x18/+0x1c/+0x50` -> MIPS nested `+0x0c/+0x10/+0x14/+0x48` (width/height/stride/format). Format 3 accepts width 3456, height 2304, stride 3456 with zero X offset under the verified numeric bounds/alignment checks. |
| CanvasSizeX / stride source | `0x636898d0` (`+0x0c38d0`), `0x639f12bc` (`+0x42b2bc`), `0x639f599c` (`+0x43399c`), `.text`; runtime state / event | `0x636898d0` copies `McAvcYcData` CanvasSizeX from payload `+0x18` into a local record. Builder `0x639f12bc` reads state `+0x798` into ARM packet `+0x1c`; copied start state makes that event `+0x2c`. The intermediate transfer from that local record to event `+0x2c` remains unproven. Stage3B2's event `+0x34` is a separate valid-size word, copied to state `+0x7a0`, not CanvasSizeX. |

#### Consolidated static conclusion

The nested VCD geometry checks do not block `3456x2304` when the existing
height-threshold patch is active: `3456` is 64-pixel aligned, and stride
3456 satisfies format-3's 64-pixel minimum-rounding and 16-byte alignment
checks. The ARM-to-MIPS packet offset mapping is now verified. The remaining
blockers are upstream and runtime-dependent: APL has no matching profile and
its miss reaches an unchecked negative index; StaticSetInfo lifetime and the
conditional clamps are unresolved; all four live YC size words and the
CanvasSizeX-to-event bridge are not proven; and neither the VFX IPC service
nor the VDF descriptors are linked to the active REC pixel writer. The
configured `0x02d9` leaf-size arithmetic alone does not prove compressed
frame capacity. No geometry experiment is supported by this static pass.

The next useful capture remains observation-only: decode the lean probe log,
check active `McAvcYcData` rows and APL BSS values, then correlate the
`ImolaEncStart` packet fields. Pointer-shaped words remain candidates until
their consumers establish Y/UV meaning. No `.mod`, bundle, library, or camera
deployment artifact was changed; no camera action was performed.

### Wave 97 (2026-12-14): live APL port map and Wall B1 readiness

This read-only pass incorporates the user-provided C0260 capture and bounded
CFG traces. ARM file offsets are `VA - 0x635c6000`; runtime `.bss` addresses
have no file-backed contents to patch.

#### C0260 ring and split-half evidence

| Observation | Value | Interpretation / limit |
|---|---:|---|
| Port 0 `0x641ef754+0x30` | `0x24000000` | Live first-slot base candidate |
| Port 1 `0x641ef754+0x38+0x30` | `0x247e9780` | `0x24000000 + 0x7e9000 + 0x780`; second-slot/right-half address candidate |
| APicture packet `0x64379844+0x0c` | `0x24fd2000` | `0x24000000 + 2*0x7e9000`; numerically the third-slot base, but packet field semantics remain untyped |
| DMM `0x02d9` configured leaf | `0x7e9000` B | Six configured leaves are each 8,294,400 B; live addresses show the same slot step |
| Target `3456x2304` | `0x798000` B | 331,776 B (`0x51000`) below the configured leaf, under the observed 1-B/pixel model |

The C0260 address deltas support a one-plane, one-byte-per-pixel ring model.
The measured right-half delta is `0x780` (1920 bytes). A `1728`-pixel half
would use `0x6c0`; that is arithmetic extrapolation, not a traced writer
formula. The probe's APicture `+0x0c` value is address-shaped and matches slot
2, but its role is not established by the static packet decoder.

Selected live port words were:

| Port row | `+0x00` | `+0x0c` | `+0x14` | `+0x1c` | `+0x20` | `+0x24` | `+0x28` | `+0x30` | `+0x34` |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Port 0 (`0x641ef754`) | `ff050000` | `fe07fe00` | `1f7c1180` | `fe060000` | `1f7c1180` | `0a000000` | `1fbb5980` | `24000000` | `fe0a4000` |
| Port 1 (`0x641ef78c`) | `ff060000` | `fe080c00` | `1f9bbd00` | `fe080d00` | `1f9bbc80` | `0a006580` | `1f7c1880` | `247e9780` | `fe0cc000` |

Other captured port words include `0x21c` at `+0x9c/+0xa4/+0xd4/+0xdc`,
`0x1e00`, `0x10e00`, `0x18e00`, `0x200`, `0x40/0x80`, and `0x28000` in
repeated blocks at `+0xe8..+0x118` and `+0x11c..+0x14c`. `0x28000` equals
`0xfe0cc000 - 0xfe0a4000`. These values are recorded without assigning
unverified pitch, tile, or plane meanings.

#### APL table and port-writer trace

`0x63e052a0` is file-backed `.rodata` (file `+0x83f2a0`), indexed as
`base + 0x38*id`. `0x63779004` copies the selected 14-word row without
transforming it. The exact row words are:

| ID | Row VA / file offset | Words 0 through 13 (`u32`) |
|---:|---|---|
| `0` | `0x63e052a0` / `+0x83f2a0` | `1,2,0,1,2,0,1,2,1,0,2,0x21c,0,0x21c` |
| `1` | `0x63e052d8` / `+0x83f2d8` | Same as ID 0 |
| `3` | `0x63e05348` / `+0x83f348` | `0,0,0,0,0,0,0,0,1,0,2,0x21c,0,0x21c` |
| `0x13` | `0x63e056c8` / `+0x83f6c8` | `1,1,0,1,1,0,1,1,1,1,2,0x21c,0,0x21c` |

Words 11 and 13 contain `0x21c` (=540, numerically 2160/4). The rows contain
none of the live `0x780`, `0x1e00`, `0x10e00`, or `0x18e00` values; the
remaining enum/config fields are not semantically decoded. The adjacent
file-backed geometry tables hold ID 0/1/3/`0x13` as `1920x2160`,
`2048x2160`, `1920x1080`, `1920x2160` at `0x63e4c17c` (file `+0x88617c`),
and `1920x540`, `2048x540`, `1920x648`, `1920x540` at `0x63e4c224`
(file `+0x886224`). Their row starts for IDs 0/1/3/`0x13` are respectively
`0x63e4c17c`, `0x63e4c184`, `0x63e4c194`, `0x63e4c214` (files `+0x88617c`,
`+0x886184`, `+0x886194`, `+0x886214`) and `0x63e4c224`, `0x63e4c22c`,
`0x63e4c23c`, `0x63e4c2bc` (files `+0x886224`, `+0x88622c`, `+0x88623c`,
`+0x8862bc`). These outputs suggest candidate APL geometry inputs, but do not
establish the frame-writer layout for 3456x2304.

`apl_mov_set_dma_addr` (`0x63777a34`, `.text`) writes mutable 0x38-byte
`.bss` rows at `0x641ef754`; it builds a descriptor from input `+0x28` and,
on one branch, `+0x34`, passes it through `0x63cc8e9e -> 0x63776220`, then
stores the returned address at row `+0x30` (`0x63777d7c`). The traced code
does not reveal where the live `+0x780` input is calculated. Therefore the
target `+0x6c0` is a hypothesis to verify in a future live descriptor, not a
safe `.rodata` edit by itself.

#### VFX and YC geometry propagation

`VFX` (`0x63958ef4`) calls `0x63a4af18` at `0x639590ea`. The sender issues
operation `0x10` with route value `0x01300000` and packs a 0x20-byte event
through `0x63a4914c` before RTOS submission. Queue/route literals include
`0x008f013a` at `0x63a491dc` (file `+0x4831dc`) and alternate
`0x008f0313`. The service-side receiver was not identified; this bounded path
has no MMIO/resizer/DMA write. VFX can select `seq+0x150` or `seq+0x154`, so
its ultimate output geometry remains unverified.

YC row 1 is mutable `.bss` at `0x6433a378`. `ImageParam_Sync`/`0x63d41680`
copies row `+0x0a/+0x0c` W2/H2 to sequence `+0x14e/+0x150`, which feeds
`Sequence_Movie` and APL. W1/H1 at row `+0x00/+0x02` is mirrored to sequence
`+0x168`; it does not populate sequence `+0x152/+0x154`. That second pair
comes from row `+0x16/+0x18`, currently zero, and may be selected by VFX.
`Sequence_MovieSplit -> 0x63955c24 -> SyncYCOut` has not been shown to update
all four final `McAvcYcData` size pairs when only row W1/H1 and W2/H2 change.

The `.text` writer `StaticSetInfo` (`0x6392a844`, file `+0x364844`) is called
inside `0x6392a4ec`; that function's only recorded direct caller is veneer
`0x63d401fc`, with no recorded callers to the veneer. Indirect registration
and rerun lifetime remain unknown. A runtime `.bss` edit to the YC row cannot
be assumed to survive mode changes or REC start.

#### Wall B1 `3456x2304` experiment patch table

| Gate | Address / persistence | Target change / status |
|---|---|---|
| YC W1/H1 | `0x6433a378` (`+0xd74378`), `.bss` | `3840x2160 -> 3456x2304`; runtime write only. Necessary candidate input, but does not feed every sequence/VFX size field. |
| YC W2/H2 | `0x6433a382` (`+0xd74382`), `.bss` | `3840x2160 -> 3456x2304`; feeds sequence `+0x14e/+0x150`. StaticSetInfo can potentially rewrite the row; invocation timing unresolved. |
| YC secondary pair | `0x6433a38e/+0x6433a390`, row `+0x16/+0x18`, `.bss` | Currently zero; feeds sequence `+0x152/+0x154`, including a VFX-selected height. Required target values are not yet established. |
| APL exact-size lookup | `0x63e08b3c` (file `+0x842b3c`), `.rodata`; consumer `0x637791b8`, `.text` | No `3456x2304` entry. A miss yields ID `-1`, later used by unchecked `0x63779004` row indexing. A safe profile/selector mapping is mandatory; simply appending/reusing a row is not proven safe. |
| APL 0x38-byte config rows | `0x63e052a0` (file `+0x83f2a0`), `.rodata` | Row fields are copied as-is; meanings needed to define a 3456 profile remain unresolved. Current rows do not encode `+0x780` or the live port constants. |
| APL bank rows | `0x63e05150` (file `+0x83f150`), `.rodata`; runtime copy at `0x641f0974`, `.bss` | IDs 0/`0x13` use `{kind=2,value=0x1fe00}`. `0x1fe00` is used in slot-address arithmetic; a 3456 value is not justified from current evidence. |
| APL geometry tables | `0x63e4c17c`/`0x63e4c224` (files `+0x88617c/+0x886224`), `.rodata` | Existing rows encode half-width 1920/2048 and 2160/540-style values. Candidate edits for 1728/2304 (and possibly 576) remain semantically unverified. |
| APL width mapping | `0x63777782` (file `+0x1b1782`), `.text` in `0x63776eb0` | IDs 0/`0x13` return hardcoded `0xf00`; 3456 requires `0xd80`. This is a code change/hook, not a `.rodata` edit. |
| Port descriptor/right half | Writer `0x63777a34`, `.text`; rows `0x641ef754..0x641ef913`, `.bss` | C0260 measures `+0x780`; `+0x6c0` for 1728 is inferred. The input calculation and other live fields still need tracing/observation. |
| VCD CREATE_CH height | `vcd_firmware.bin+0x118ae8`, RAM bind-mount patch | Existing patch already raises max height to 2304; it does not provide width 3456. No change indicated by this pass. |
| Stage3B1b / Stage3B2 geometry | Stage3B1b hook slot `0x64717b58`; Stage3B2 hook slot `0x64719700`; module code, reload required | Current target `0x09000f00`; change both target words to `0x09000d80` in a later module-build pass. Stage3B2 rewrites start-event `+0x34`; Stage3B1b handles its `st3cch[6]` geometry source. |
| Imola start pitch | ARM packet `+0x1c` from state `+0x798`, `.text` builder `0x639f12bc` | Must resolve to stride 3456. The CanvasSizeX-to-start-event bridge remains unproven; verify from the armed probe before a recording test. |
| VFX service sink / all four YC sizes | Sender `0x63a4af18`, `.text`; final receiver and pin data are unresolved | No safe write-height or automatic four-size propagation has been established. |

#### Readiness

C0260 closes the DMM slot-spacing and one-byte-per-pixel fit arithmetic, but
does not close the active APL writer's geometry. The current APL lookup has a
negative-index miss, `0x63776eb0` hardcodes width `0xf00`, the right-half
`0x6c0` source is not traced, StaticSetInfo lifetime is unknown, the secondary
YC pair may still feed VFX, and the VFX service receiver and all-four-size
propagation remain open. **The first Wall B1 hardware test module is not ready
to build.** The next safe step is to finish the bounded APL descriptor/profile
and VFX receiver trace, then confirm all live YC sizes, CanvasSizeX, port
addresses, and packet words with the observation-only probe before authorizing
a geometry capture. No module was compiled, no bundle/camera script changed,
and no camera action was performed.

### Wave 98 (2026-12-14): APL0, VFX, pin-size, and DMM route closure

Read-only consolidation of the C0260 port snapshot and four bounded traces.
No firmware module, pack, or camera script was changed.

#### APL0 runtime copy and height-field status

The C0260 `.bss` snapshot confirms two direct template copies:

| Runtime destination | Source / file offset | Template values |
|---|---|---|
| `0x641ef7c4..0x641ef7fb` | ID 0 at `0x63e052a0` / file `+0x83f2a0` | `1,2,0,1,2,0,1,2,1,0,2,0x21c,0,0x21c` |
| `0x641ef7fc..0x641ef833` | ID `0x13` at `0x63e056c8` / file `+0x83f6c8` | `1,1,0,1,1,0,1,1,1,1,2,0x21c,0,0x21c` |

`0x63779004` copies each 0x38-byte row from `.rodata` without transformation.
The repeated runtime block at `0x641ef83c..0x641ef8a0` contains the captured
`0x1e00`, `0x10e00`, `0x18e00`, `0x200`, `0x40/0x80`, and `0x28000` values,
but its exact writer and source table/formulas remain unresolved. The
`0x63e4c17c`/`0x63e4c224` geometry values contain `1920x2160` and `1920x540`
for ID 0/`0x13`; although `4*540=2160`, no traced consumer proves these fields
program APL0's pixel-write line count. A height-only candidate would change
`540 (0x21c) -> 576 (0x240)`, but that edit is not justified until the
consumer is identified. No height-dependent field in `0x63e05150`, the
0x38-byte profile, or the repeated `+0xe8..+0x14c` blocks is fully classified.

`apl_mov_set_dma_addr` (`0x63777a34`, `.text`) has direct callers at
`0x63957a10`, `0x63957d50`, and `0x63957fcc`. In the `Sequence_Movie` call at
`0x63957bd2`, input `+0x28` is zero and input `+0x34` comes from `[r4+0x24]`.
The helper passes the descriptor through `0x63cc8e9e -> 0x63776220` and
stores the returned DMA address at port-row `+0x30` (`0x63777d7c`). The
upstream value producing the measured `+0x780` remains untraced; `+0x6c0` for
1728 pixels is still an arithmetic inference. Port values alone do not
establish which table values affect width, height, or APL0 line count.

#### VFX service and StaticSetInfo reference status

`0x63a4af18` sends op `0x10` with route `0x01300000` through
`0x63d77d76 -> 0x63d77d88 -> 0x63a4914c`, which packs a 0x20-byte event and
submits it through RTOS APIs. Queue/route literals `0x008f013a` and
`0x008f0313` occur broadly (218 and 101 stored-word matches), so they do not
identify a unique receiver. No VFX service receiver, downstream resizer/DMA
write, or 2160-line clamp/pass-through was identified. The hardware sink stays
open.

There is one stored Thumb pointer to StaticSetInfo veneer `0x63d401fc` at
`0x646c7654` (file `+0x1101654`). No stored pointers to `0x6392a4ed` or
`0x6392a845`, and no computed PIC references to the veneer or its target were
found. The function `0x6392a4ec` calls writer `0x6392a844`; its direct caller
is the veneer, but the stored pointer's consumer and section role are
unassigned. This establishes an indirect reference, not whether initialization
runs only at boot or repeats on mode/REC transitions.

#### YC pin rows and CanvasSizeX bridge

`Sequence_MovieSplit` (`0x639475f8`, file `+0x3815f8`) calls wrapper
`0x63956380`, which tail-branches to `0x63955c24` (file `+0x399c24`). That
writer fills `.bss` pin rows at `0x64356e58 + 0x3c*index`.

| Pin-row size pair | Valid-object source | Fallback `r4` source |
|---|---|---|
| Record `+0x14/+0x16` | object `+0x96/+0x98` | `r4+0x20/+0x22` |
| Canvas `+0x18/+0x1a` | object `+0x92/+0x94` | `r4+0x24/+0x26` |
| Valid `+0x20/+0x22` | object `+0x96/+0x98` | `r4+0x2c/+0x2e` |
| Target `+0x28/+0x2a` | object `+0x96/+0x98` | `r4+0x34/+0x36` |

Thus Record, Valid, and Target duplicate one pair on the valid-object path;
Canvas uses a separate pair. The fallback also copies auxiliary pairs. No
trace links the YC row's W1/H1 or W2/H2 to these object/fallback source fields,
so changing only the YC row does not prove all four `McAvcYcData` sizes
change.

`0x636898d0` (file `+0x0c38d0`) copies payload CanvasSize `+0x18/+0x1a` to
its output record `r3+0/+2`. `0x639f12bc` (file `+0x42b2bc`) copies
`state+0x798` to Imola packet `+0x1c`; `0x639f599c` calls that builder. The
transfer from `0x636898d0`'s output to state `+0x798` / `start_event+0x2c`
was not found, so CanvasSizeX-to-pitch remains unresolved.

#### DMM census and route comparison

`DmmConfig.bin` is 76,524 B, SHA-256
`3de50aead57d7ceb4d39e0ba75073d0c8c316707d65cbeb42c46faa326685262`.
The bounded census gives:

| Unit | Extent | Rule-0 records / leaf | Registry and relevance |
|---:|---:|---|---|
| `0x02d7` | `0x3ef` | 2 at file `0x6670/0x6684`; each `0x8dd800` (9,295,872 B) | Registry `0x63e3cdb4` (file `+0x876db4`); byte size fits 3840x2304, but whether 2 records can support the observed slot-2 address is unresolved |
| `0x02d9` | `0x3f1` | 6 at file `0x70ec..0x7150`; each `0x7e9000` (8,294,400 B) | Registry `0x63e3cdcc` (file `+0x876dcc`); too small for 3840x2304, fits 3456x2304 by 331,776 B |
| `0x50504` | `0xeb` | 8; each `0xc00000` (12,582,912 B) | No hit in bounded registry `0x63e3c000..0x63e3d400` |
| `0x369` | `0x4ab` | 4; each `0xfd2000` (16,596,992 B) | No hit in bounded registry `0x63e3c000..0x63e3d400` |

The larger units' parent/pool compatibility and whether records are simultaneous
slots remain unverified; no compatible larger registered unit is established.

| Route | Keeps / changes | DMM status | Known route-specific work and unresolved gates |
|---|---|---|---|
| **1: 3840x2304** | Keeps `0xf00` width, `+0x780` measured half-offset, `0x1e00`, and current Stage3 targets `0x09000f00` | `0x02d9` is short by 552,960 B (`0x87000`); `0x02d7` has enough bytes but only 2 configured records; no larger compatible registered unit found | Fewer width-specific code changes, but requires a safe DMM unit/slot replacement and verified height fields (`2160->2304`, possible `540->576`). Pixel-writer height and APL consumer are unresolved. |
| **2: 3456x2304** | Keeps stock `0x02d9`; target dimensions `0x09000d80` | `0x798000` B fits under `0x7e9000` by `0x51000` on the live 1-B/pixel model | Requires `0x63776eb0` width `0xf00->0xd80`, Stage3B1b/B2 target changes `0x09000f00->0x09000d80`, and a verified right-half `0x6c0`. The 0x1e00 block's width dependence is unknown. |

Both routes share the unresolved APL0 line-count/writer sink, VFX receiver,
YC-to-pin-size construction, CanvasSizeX-to-start-event bridge, and
StaticSetInfo re-entry question. Route 1 avoids known width changes but has an
unresolved larger-unit/slot problem; Route 2 has the better verified DMM fit
but needs width-specific hooks and descriptor changes. Neither route has a
fully mapped minimal patch set. The shared gating blocker is the missing
end-to-end mapping from configured geometry through APL/VFX to the active
pixel writer. No bounded Wall B1 geometry capture is justified yet.

### Wave 99 (2026-12-14): APL MMIO sinks, pin/Canvas bridges, and test gates

Read-only, CFG-anchored continuation. No `.mod`, archive, library, or camera
script was modified.

#### APL0 row reads, DMA port writer, and MMIO

Within `0x63776000..0x63779600`, `apl_mov_set_dma_addr` at `0x63777a34`
(file `+0x1b1a34`) is the only writer found for port rows
`0x641ef754..0x641ef913` (`.bss`). It passes its descriptor through
`0x63cc8e9e` (`0x63777d6e`) and stores the returned DMA address at row
`+0x30` (`0x63777d7c`). `Sequence_Movie` copies `[seq+0x24]` at
`0x63957bc8` into descriptor `+0x34` and calls the writer at `0x63957bd2`.
That is the immediate input path for Port 1's measured `+0x780`; the producer
of `seq+0x24` remains unresolved.

`0x63776eb0` (file `+0x1b0eb0`) reads selected config rows from BSS
`0x641ef7c4 + profile*0x38`. For profile 0, row `+0x2c` at
`0x641ef7f0` (`0x21c`) calls `0x63775100`; row `+0x34` at `0x641ef7f8`
calls `0x63775150`. Those helpers perform MMIO writes:

| Helper / source | Profile 0 destination | Profile 1 destination | Meaning established |
|---|---:|---:|---|
| `0x63775100` / row `+0x2c` | `0xf3851c00` | `0xf3951c38` | Register semantics not identified |
| `0x63775150` / row `+0x34` | `0xf3851c00` | `0xf3951c40` | Register semantics not identified |

This closes the row-to-MMIO call chain, but does not identify either word as
active line count, crop height, or pixel-writer height. The repeated BSS block
`0x641ef83c..0x641ef8a0` is read by `0x63776eb0`; no stores to it were found
within the audited APL range. Its initializer remains outside this trace.
Thus `0x21c`/`0x200`, geometry table heights, and the `+0xe8..+0x14c`
values cannot yet be turned into proven height-register patches.

#### StaticSetInfo pointer record

File-backed data `0x646c7604..0x646c76d0` (file `+0x1101604..+0x11016d0`)
contains adjacent records beginning with `0x41` and `0x42`. At `0x646c7644`,
two words point back to that same node; `0x646c7654` contains the only stored
Thumb pointer to `0x63d401fc` (`0x63d401fd`). Words at `0x646c764c/+0x7650`
are zero, so no RTTI/typeinfo was identified. The record is not in the
`.init_array` region (beginning `0x63dce15c`); no name/string fields or direct
reference to the record base were found. A callback/dispatch-list record is
plausible, but its owner, section role, and invocation lifetime remain unknown.
`0x6392a4ec` calls writer `0x6392a844`; the veneer has no direct caller in the
CFG, and the stored pointer does not prove boot-only versus mode/REC execution.

#### YC pin-size and CanvasSizeX source maps

`Sequence_MovieSplit` (`0x639475f8`) calls `0x63956380`, which tail-branches
to `0x63955c24`; that function writes `.bss` rows at
`0x64356e58 + 0x3c*index`. In the valid-object path:

| Pin-row field | Source pair |
|---|---|
| Record `+0x14/+0x16` | object `+0x96/+0x98` |
| Canvas `+0x18/+0x1a` | object `+0x92/+0x94` |
| Valid `+0x20/+0x22` | object `+0x96/+0x98` |
| Target `+0x28/+0x2a` | object `+0x96/+0x98` |

Fallback `r4` sources for those same four pairs are `+0x20`, `+0x24`,
`+0x2c`, and `+0x34`. The object comes through a runtime table; its producer
and the link from YC Row 1 are unresolved. Record, Valid, and Target duplicate
one input pair on the valid-object path, while Canvas uses another. Changing
YC Row 1 alone therefore does not establish all four output dimensions.

`VIDEO_ENC_START` at `0x6368bda8` calls `0x636898d0` at `0x6368be20` with
`r3=sp+0x50`; the helper copies payload CanvasSize `+0x18/+0x1a` to that
stack record's `+0/+2`. Later, `0x639f599c` calls `0x639f12bc`, which copies
encoder state `+0x798` into Imola packet `+0x1c`. No transfer from the
`sp+0x50` record to state `+0x798` / `start_event+0x2c` was found, so the
CanvasSizeX-to-start-pitch bridge remains open.

#### VFX dispatch and height checks

`0x63a4914c` (file `+0x48314c`) packs event type 2/subcommand `0x67` and
submits it through RTOS wrappers. Primary handle `0x008f013a` goes through
`0x635e38c8`/`0x635e3804`; fallback handle `0x008f0313` uses
`0x635e3820` and cleanup `0x635e38e4`. `0x635e3804` obtains a global object
and indirect-calls vtable slot `+0x1d4`. This is an RTOS queue/message path,
not direct MMIO; the receiving task/core and downstream handler are
unidentified. `litmap.py who-loads 0x01300000` found no literal load.

The bounded VFX/Sequence path selects and forwards heights but contains no
identified 2160 ceiling and no 2048/2304 rejection. Both 3840x2048 and
3456x2304 nevertheless miss the current exact-size APL lookup unless the
lookup/profile is handled: its rows cover only 3840x2160 and 4096x2160; a miss
returns ID `-1`, which `0x63779004` uses for unchecked row indexing.

#### Test A / Test B go-no-go and candidate address lists

The following are candidate inputs for a later controlled run, not approved
patches. They are insufficient for GO until the APL MMIO words and YC-to-pin
dimension path are tied to the active pixel writer.

| Test | Candidate exact inputs/hooks | Preserved state / unresolved requirement | Verdict |
|---|---|---|---|
| **A: 3840x2048** (`0x08000f00`) | YC row 1 at `.bss` `0x6433a378` (W1/H1) and `0x6433a382` (W2/H2); exact-size APL entries `0x63e08b3c` and `0x63e08b4c`; geometry rows ID 0/`0x13` at `0x63e4c17c`/`0x63e4c214` (`2160->2048`) and `0x63e4c224`/`0x63e4c2bc` (`540->512`); profile rows `0x63e052a0`/`0x63e056c8` words 11/13 (`0x21c->0x200`); future Stage3B1b/B2 targets at hook slots `0x64717b58`/`0x64719700` (`0x08000f00`) | Keeps width `0xf00`, DMM `0x02d9`, and measured `+0x780`; target frame is `0x780000` B, below `0x7e9000`. Bank-row `0x63e05150` height dependence, repeated-block initializer, pin-object sources, and MMIO height semantics are unresolved. Existing VCD height patch accepts 2048. | **NO-GO** until profile and writer-height fields are proven; exact-size miss is unsafe. |
| **B: 3456x2304** (`0x09000d80`) | YC row 1 at `0x6433a378`/`0x6433a382`; add/retarget exact-size APL selectors at `0x63e08b3c/+0x10`; width mapping immediate at `0x63777782` (`0xf00->0xd80`); geometry ID 0/`0x13` rows `0x63e4c17c`/`0x63e4c214` (candidate `1728x2304`) and `0x63e4c224`/`0x63e4c2bc` (candidate `1728x576`); future Stage3B1b/B2 targets at `0x64717b58`/`0x64719700` (`0x09000d80`) | Keeps DMM `0x02d9` (`0x798000` B within `0x7e9000`). Must verify `seq+0x24 -> descriptor+0x34` produces right-half `0x6c0`, identify any width-derived `0x1e00` dependency, update all per-pin sizes, and deliver CanvasSizeX 3456 to state `+0x798`. | **NO-GO**; same writer-height gap plus unresolved width/pitch/half-offset propagation. |

For Test A the config words `0x21c->0x200` and table heights above are
conditional candidates only; no consumer proves they control the 2048-line
write. For Test B, `0x21c->0x240`, 0x38-byte profile words, and repeated
`0x1e00` blocks likewise need field semantics before editing. In both cases,
the single shared gating gap is an end-to-end proof from YC/sequence geometry
through APL/VFX register state to the active pixel-writer height; Test B adds
the independent 3456 width and `+0x6c0` address-source gaps. No test module
was built or camera run.

### Wave 100 (2026-12-14): reversible APL 2048 height-isolation probe

Two read-only checks pinned the candidate `.rodata` words against the target
`av-cam.bin` (SHA-256
`e1b0f84e8323005a34b43de6dd0083fca712d2c654f0d9716512e0a54631bbe7`). The
profile fields are 32-bit words: `0x63e052cc`, `0x63e052d4`, `0x63e056f4`,
and `0x63e056fc` each hold `0x21c`. They are set to `0x200` for the
2048-line diagnostic. The geometry fields are 16-bit words: `0x63e4c180`
and `0x63e4c218` hold `0x870` (2160) and are set to `0x800`; `0x63e4c228`
and `0x63e4c2c0` hold `0x21c` (540) and are set to `0x200` (512).

| VA | PA | `av-cam.bin` offset | Width | Stock bytes | ON bytes |
|---:|---:|---:|---:|---|---|
| `0x63e052cc` | `0x03e052cc` | `+0x83f2cc` | u32 | `1c020000` | `00020000` |
| `0x63e052d4` | `0x03e052d4` | `+0x83f2d4` | u32 | `1c020000` | `00020000` |
| `0x63e056f4` | `0x03e056f4` | `+0x83f6f4` | u32 | `1c020000` | `00020000` |
| `0x63e056fc` | `0x03e056fc` | `+0x83f6fc` | u32 | `1c020000` | `00020000` |
| `0x63e4c180` | `0x03e4c180` | `+0x886180` | u16 | `7008` | `0008` |
| `0x63e4c218` | `0x03e4c218` | `+0x886218` | u16 | `7008` | `0008` |
| `0x63e4c228` | `0x03e4c228` | `+0x886228` | u16 | `1c02` | `0002` |
| `0x63e4c2c0` | `0x03e4c2c0` | `+0x8862c0` | u16 | `1c02` | `0002` |

All eight values are in exactly two physical pages: `0x03e05000` and
`0x03e4c000`. `WallB1Apl2048.mod` opens `/dev/mem` with `O_RDWR|O_SYNC`,
maps only those pages, requires every ON value to equal its firmware-pinned
stock value before writing, verifies every readback, and on OFF accepts only
stock or this module's patched value before restoring stock. It has zero
firmware hooks, zero RTOS scratch, zero BSS (`f34=0`), and does not change
YC Row 1 or `0x63e08b3c`. The module SHA-256 is
`399d39f3997aa3ce7ef1feb81a2f763a13ccf6ef005df1f5c6b86645f81577cc`.
The refreshed offline bundle contains that exact module; `MLV2.TAR` SHA-256 is
`3c6e6ede6216a0b5a97fbf4f131ae9df7850da66c308af789222baa93e8b4ed0` and
`libJit.so` SHA-256 is
`b54d75ca6707f06cb28eed21ea4479f67027d122170bacd955bee90ec4e01bb5`.

The `0x641ef83c..0x641ef8a0` repeated APL `.bss` block is read by
`0x63776eb0`; `recscan` found no stores in the audited APL range
`0x63776000..0x63779600`, so its writer remains unresolved. Candidate
`.rodata` templates occur at `0x63e08c7c` (file `+0x842c7c`, PA
`0x03e08c7c`; includes `0x1e00`×4, `0x10e00`, `0x18e00`, `0x200`,
`0x40`, `0x28000`) and `0x63e09058` (file `+0x843058`, PA `0x03e09058`; a
similar pattern with `0x80`). No copy/initializer link was verified. This
probe deliberately does not edit those blocks. Its result will test whether
the pinned APL profile/geometry values affect the movie write height; it
cannot by itself prove the unknown repeated-block writer. No camera staging or
run was performed.

### Wave 101 (2026-12-14): C0261 cycle diagnosis and Shrink 2048 module

#### C0261 behavior

The C0261 file and YUV probe show a three-slot cycle consistent with the
`0x02d9` addresses `0x24000000`, `0x247e9000`, and `0x24fd2000`. Slot 0 frames
1/4/7/10 are clean through row 2159 and wrap rows 2160–2303 into Slot 1. Slot 1
frames 2/5/8/11 contain real pixels through row 2159, including 2048–2159, then
change to 60 vertical APL0 stripes at row 2160. Slot 2 frames 3/6/9 are striped
throughout. This confirms the prior APL-only 2048 edits are live in the 4K REC
compressor but do not move the upstream pixel-write boundary from 2160; YC Row 1
and `apl_mov_get_table` were still 2160.

#### Table trace and optional edits

`apl_mov_get_table` rows are 0x10 bytes. ID 0 row `0x63e08b3c` and ID `0x13`
row `0x63e08b4c` both have `u16` height `0x0870` at row `+0x02`; their full
bytes are respectively `000f7008010000000200000000000000` and
`000f7008010000000300000013000000`. The runtime YC Row 1 at `0x6433a378`
stores H1 at `+0x02` (`0x6433a37a`) and H2 at `+0x0c` (`0x6433a384`); both
probe logs `20261214_140314` and `20261214_152621` show `0x0870`.

The `0x641ef83c` copy link is now traced (correcting the Wave 100 note that it
was unresolved): `0x63778f80` copies the selected 0x34-byte, 13-word row from
`.rodata` base `0x63e08c7c + id*0x34` to a temporary; caller `0x6396c0f8` passes
that temporary to `0x63778044`, which copies it into `.bss` at
`0x641ef83c + id*0x34`. ID 0 and ID `0x13` rows have `0x10e00` at `+0x10/+0x20`
and `0x18e00` at `+0x1c`; those fit `2160*32` and `2160*32+0x8000`. But the
analogous ID 3 (1920x1080) row at `0x63e08d18` contains `0x14400`, not
`0x8700`. So proposed 2048 values `0x10000`/`0x18000` are unverified
extrapolations. `0x63e05150` begins with `(kind=2,value=0x1fe00)`,
`(2,0x22000)`, `(2,0xf180)`; its height formula and link to the row copies
remain open. The module leaves `0x63e08c7c`, `0x63e09058`, and `0x63e05150`
unchanged, and logs `optional_templates=unchanged formula_not_proven`.

The known profile words `+0x2c/+0x34` still flow from `0x63776eb0` through
`0x63775100`/`0x63775150` to MMIO `0xf3851c00`, `0xf3951c38`, and
`0xf3951c40`; register semantics remain unidentified.

#### ENC_START check and exact Experiment 1B write set

The MIPS nested checker `0x80118c98` accepts W=3840, H=2048, stride=3840,
InputFormat=3, and X offset 0. Its bounds are W 32–4096 and H 16–4096; format-3
stride must be at least `round_up(W+X,64)`, at most 65532, and 16-byte aligned.
It does not compare with stock CREATE_CH height 2160. ARM `0x639f12bc` copies
ValidSizeY into Imola packet `+0x18` without a height rejection; the requested
`0x6368bda8` path has no valid-height/open-height comparison. This establishes
those static gates only, not later codec acceptance.

`WallB1Shrink2048.mod` uses `/dev/mem` only, zero hooks/BSS, `f34=0`, and four
pages (`PA 0x03e08000`, `0x0433a000`, `0x03e05000`, `0x03e4c000`). Its 12
targets are:

| Targets | Persistence / type | Stock → ON |
|---|---|---|
| `0x63e08b3e`, `0x63e08b4e` | `.rodata`, u16 selector-row H | `0x0870 → 0x0800` |
| `0x6433a37a`, `0x6433a384` | live `.bss`, u16 YC H1/H2 | `0x0870 → 0x0800` |
| `0x63e052cc`, `0x63e052d4`, `0x63e056f4`, `0x63e056fc` | `.rodata`, u32 APL profile words | `0x021c → 0x0200` |
| `0x63e4c180`, `0x63e4c218` | `.rodata`, u16 APL geometry H | `0x0870 → 0x0800` |
| `0x63e4c228`, `0x63e4c2c0` | `.rodata`, u16 APL geometry sub-height | `0x021c → 0x0200` |

Every `.rodata` stock value was checked against the pinned firmware at build
time. ON checks all 12 live words before any write; OFF accepts only stock or
the patched values, restores all words, and verifies readback. Build preflight
passed: zero BSS/data, hooks=0, `f34=0`, 104-byte lifecycle frame (112-byte
maximum), and 76 direct branches/calls in bounds. Module SHA-256 is
`950fa5313577ebea116aa99f41d9d2d3458bda2af05c3cadb96779d2b1ca7352`.
The refreshed offline bundle passed `verify_bundle()`; `MLV2.TAR` SHA-256 is
`12291194b03277a5f6e0c1a13c10621ad2391120ae35ff523f97450d59e2d004` and
`libJit.so` is
`db1e7923577469e4b66fb96c0d7817a4293df59ec72b5980be94bdc7e2fb8c53`. All
five earlier modules retained their pinned bytes. No camera staging or run was
performed.

### Wave 102 (2026-12-14): C0262 2048-line APL mismatch audit

#### C0262 live state

The supplied C0262 recording is native 3840x2048 (`0x08000f00`, High@L5.1,
144 frames); it was made with `WallB1Shrink2048` and `RouteFYuvProbe` and with
all Wall-A modules off. The probe confirms YC Row 1 and all seven active
`McAvcYcData` records use height 2048. The APL configuration did not follow:
`0x641f0974` retains `{kind=2, step=0x1fe00}`, while the selected port row at
`0x641ef83c` retains `0x10e00` and `0x18e00` (along with `0x1e00`, `0x200`,
`0x40`/`0x80`, and `0x28000`). The reported frame pattern is clean frames,
frames sheared at x=1920 with roughly 112 lines of vertical displacement per
64-pixel column, and 60-stripe DPCM-desync frames.

#### APL table and address path

`0x63778f80` selects a 13-word (`0x34`-byte) row at
`0x63e08c7c + id*0x34`; `0x6396c0f8` passes it to `0x63778044`, which copies
it to `.bss` at `0x641ef83c + id*0x34`. Selected row values (`u32`, VA / file
offset) are:

| ID | Table VA / file offset | Words 0..12 |
|---:|---|---|
| 0 | `0x63e08c7c` / `+0x842c7c` | `1e00,1e00,1e00,1e00,10e00,1e00,1e00,18e00,10e00,200,40,0,28000` |
| 1 | `0x63e08cb0` / `+0x842cb0` | `2000,2000,2000,2000,10e00,2000,2000,18e00,10e00,200,40,0,28000` |
| 3 | `0x63e08d18` / `+0x842d18` | `f00,f00,f00,f00,14400,f00,f00,1c400,14400,280,40,0,28000` |
| 7 (1280x720) | `0x63e08de8` / `+0x842de8` | `600,600,600,600,f000,600,600,17000,f000,200,40,0,28000` |
| `0x13` | `0x63e09058` / `+0x843058` | same as ID 0 except word 10 is `80` |

`0x10e00` numerically equals `2160*32`, and `0x18e00=0x10e00+0x8000`,
but the other profile rows do not establish a simple height formula. The
reader `0x63776eb0` was not shown to send row `+0x10`, `+0x1c`, `+0x20`,
`0x1e00`, `0x200`, or `0x28000` to a specific MMIO sink. Its confirmed
profile-row writes are from the distinct `.bss` table at `0x641ef7c4`:
`+0x2c` reaches `0xf3851c00+0x38` via `0x63775100`, and `+0x34` reaches
`0xf3851c00+0x40` via `0x63775150` (profile 1 uses base `0xf3951c00`).

The bank pair table at `.rodata` `0x63e05150` (`PA 0x03e05150`, file
`+0x83f150`) contains `{u32 kind,u32 byte_step}` rows. Index 0 is
`{2,0x1fe00}`, index 1 `{2,0x22000}`, index 2 `{2,0xf180}`, and index 3
`{2,0x13b00}`. `0x63778838` copies the selected pair to `.bss`
`0x641f0974 + 12*profile`; `0x63778934` advances its slot. `0x63778958`
computes `base + byte_step*slot` using the base-pointer table at
`0x641f083c + 4*profile`, then passes that address to `0x63777a34`, which
resolves memory-manager handles and fills APL DMA descriptors. Thus
`0x1fe00=3840*34=3840*ceil(2160/64)` is an APL bank address increment, not a
verified active YC pitch or frame capacity. The 2048 geometry suggests
`3840*32=0x1e000`, but no evidence proves changing `0x1fe00` to `0x1e000`
would remove the shear.

`0x637785d0` separately allocates unit `0x292` and stores the range
`[0xfe0a4000,0xfe0cc000]` at `0x641f098c/0x641f0990`; the static trace does not
connect that range to the bank base-pointer table. Two addresses spaced by
`0x1fe00` fit within the `0x28000` range, but two full `0x1fe00`-byte slots do
not. The exact SRAM/buffer role remains unknown.

#### Remaining height sources and diagnosis

The bounded CFG audit of `0x63776000..0x63779600` and
`0x63957a10..0x63959200` found no direct `0x870`, `0x7e9000`, `0x10e00`,
`0x18e00`, `0x1e00`, or `0x21c00` code constant. APL helper `0x63779078`
still selects `0x21c`/`0x438` (540/1080); `0x637778ec` stores `0x438` into a
row field, and `0x637785d0` forms the `+0x28000` endpoint. None was proven to
control the active pixel-write height.

VFX `0x63958ef4` chooses sequence height `+0x150` when arg7 is nonzero, or
secondary height `+0x154` otherwise. `0x63d41680` copies the secondary pair
from YC Row 1 `+0x16/+0x18`, currently zero. The values/meaning of arg7 at
`Sequence_MovieSplit` calls `0x639484d0` and `0x63948d24` are unresolved; no
static evidence proves that standby/EE writes the same `0x02d9` REC ring.
Other `apl_mov` callers (`0x63957a10`, `0x63957d50`, `0x63957fcc`) establish
shared API use only.

**Conclusion:** C0262 has 2048-line YC/encoder dimensions alongside APL values
with numerical 2160-line associations, but this static pass does not prove
that those APL values cause the 112-line shear or striped frames. In
particular, `0x1fe00 -> 0x1e000` and
`0x10e00/0x18e00 -> 0x10000/0x18000` are hypotheses, not a verified minimal
fix. Do not treat any as a complete patch set until the `0x641ef83c` row's
hardware consumers and the `0xf3851c00` register semantics are identified or
a controlled experiment isolates them. No module was built, and no camera or
bundle artifact was touched in this pass.

### Wave 103 (2026-12-14): formula-backed 2048 APL templates

#### Formula verification and helper scope

The stock tables confirm the 2048 replacements for both live 4K profile rows.
In port templates at `0x63e08c7c + id*0x34`, words 0,1,2,3,5,6 equal
`W*2`; words 4 and 8 equal `sub_h*128`; word 7 equals `sub_h*128 + 0x8000`.
The matching sub-height is the u16 at `0x63e4c224 + id*8 + 4`. The table
formula also agrees across IDs `0,1,3..0x0c,0x0e..0x10,0x13,0x14`.
For `sub_h=512`, each 4K template row therefore changes words 4/8 from
`0x10e00` to `0x10000`, and word 7 from `0x18e00` to `0x18000`.

The paired `{kind,byte_step}` rows at `0x63e05150 + id*8` follow
`round_up(W,64) * (round_up(sub_h,32)/16)` for those same profiles. IDs 0
and `0x13` have stock step `0x1fe00` (`3840*34`); with 2048 lines the
formula gives `3840*32 = 0x1e000`. These are exact table-derived replacements,
not assumed MMIO meanings; the previous Wave102 consumer limitation remains.

The function index and bounded CFG confirm both helper paths are shared by
movie sequence setup. `0x63779078` is called at `0x63777728` from
`0x63776eb0`, which `Sequence_Movie` (`0x63957a10`) calls at `0x63957bee`;
other callers are `0x63957d50` and `0x63957fcc`. `0x637778ec` is called by
`0x6396c1a4` within `0x6396c0f8`, reached through `0x63d4cf10` from those same
movie sequence functions. They are not restricted to interlaced/1080 paths.
The specific `0x21c`/`0x438` outputs or guarded `0x438` store remain dependent
on profile/table values; the call trace alone does not show those branches
being taken for IDs 0/`0x13`.

#### Experiment 1C module write set

`WallB1Shrink2048.mod` is extended to 20 total targets: 2 live YC `.bss`
halfwords and 18 `.rodata` words. The added data-only targets are:

| VA | PA | File offset | Width | Stock → 2048 |
|---:|---:|---:|---:|---|
| `0x63e05154` | `0x03e05154` | `+0x83f154` | u32 | `0x1fe00 → 0x1e000` |
| `0x63e051ec` | `0x03e051ec` | `+0x83f1ec` | u32 | `0x1fe00 → 0x1e000` |
| `0x63e08c8c` | `0x03e08c8c` | `+0x842c8c` | u32 | `0x10e00 → 0x10000` |
| `0x63e08c98` | `0x03e08c98` | `+0x842c98` | u32 | `0x18e00 → 0x18000` |
| `0x63e08c9c` | `0x03e08c9c` | `+0x842c9c` | u32 | `0x10e00 → 0x10000` |
| `0x63e09068` | `0x03e09068` | `+0x843068` | u32 | `0x10e00 → 0x10000` |
| `0x63e09074` | `0x03e09074` | `+0x843074` | u32 | `0x18e00 → 0x18000` |
| `0x63e09078` | `0x03e09078` | `+0x843078` | u32 | `0x10e00 → 0x10000` |

The stock-byte precheck passed for all eight added words against the pinned
`av-cam.bin` identity. The module maps five exact physical pages, retaining the
four existing pages and adding `0x03e09000`; it keeps all-stock ON checks,
stock-or-patched OFF checks, full write/readback verification, and zero hooks,
RTOS scratch, `.bss`, and `f34`. Its log marker is
`apl_templates=patched targets=20`. No camera staging or capture was done.

The rebuilt module is 2,288 bytes, SHA-256
`f3c02857db37e91f36051dfdc83aab06fee52dd03702f4fd0ccbee2f74b99173`.
Preflight passed: firmware identity and all 18 `.rodata` stock-byte checks,
zero `.bss`/`.data`, zero hooks, `f34=0`, stack frame 144 B, and 77 direct
branches/calls with zero out-of-bounds targets. The refreshed offline bundle
passed `verify_bundle()`: `MLV2.TAR` SHA-256
`297c2b3be0cf8c4cab6ea7cffa6d21a7f8a27b015884652881aab16ebfc66ce3`;
`libJit.so` SHA-256
`494e7b544148e22223d6464bb3c632771a5338175207a5275309785411afab22`.
Archive comparison passed for all 19 other `.mod` members, including the five
protected Wall-A/trace modules; only `WallB1Shrink2048.mod` changed. No
camera staging or test was performed.

### Wave 104 (2026-12-14): APL ring/MMIO trace and YC-only 2048 module

#### C0263 ring evidence and limits

C0263 (20-target `WallB1Shrink2048` plus `RouteFYuvProbe`, Wall-A modules
off) is reported as 3840x2048 with the same repeating `CLEAN`, `SHEAR`,
`STRIPES` sequence as C0262. The live `apl_dma_ports` values
`0x1f7c1180`, `0x1f9bb580`, and `0x1fbb5980` differ by `0x1fa400`
(`3840*540`); the right-half address is `0x1f9bbd00`, base plus `0x780`.
`DmmConfig.bin` has four `0x1fa400` entries under extent `0x3f2`, associated
by the firmware registry with unit `0x02da` (`0x63e3cdd8`, file `+0x876dd8`);
adjacent unit `0x02d9` maps to extent `0x3f1`. The three addresses and
three-frame defect cycle strongly suggest a three-slot APL ring, but the
config has four leaves and the capture does not correlate frame numbers with
addresses. Unit/slot ownership and the physical slot count remain unproven.
`0x63777a34` sends port descriptors through `0x63cc8e9e` → `0x63776220` and
the memory resolver; the live handle-to-unit mapping is still open.

#### Geometry consumers and APL register writers

`0x63779180` copies the `0x63e4c224` geometry row; `0x6377919c` copies the
`0x63e4c17c` row. `0x63776eb0` sends these records through `0x63d6c930` to
`0x63a196f8`. Its `.rodata` base table at `0x63e3e234` (file `+0x878234`)
selects blocks `0xf3852000`, `0xf3853000`, `0xf3952000`, or `0xf3953000`.
`0x63a196f8` writes row halfword `+2` (1920) to selected block `+0x28` and
row halfword `+4` to `+0x2c`: the `0x63e4c17c` row supplies 2160, while
`0x63e4c224` supplies 540. These are the confirmed geometry MMIO-block
destinations; their hardware function is not named in the image.

The 14 APL profile wrappers called by `0x63776eb0` write offsets
`+0x00,+0x04,+0x08,+0x10,+0x14,+0x18,+0x20,+0x24,+0x28,+0x30,+0x34,+0x38,+0x3c,+0x40`
at `0xf3851c00`, `0xf3951c00`, or `0xf3a51c00`. They are functions
`0x63774f48, 0x63774f70, 0x63774f98, 0x63774fc0, 0x63774fe8,
0x63775010, 0x63775038, 0x63775060, 0x63775088, 0x637750b0,
0x637750d8, 0x63775100, 0x63775128, 0x63775150`, respectively.
The `0x21c` profile words at source row `+0x2c/+0x34` feed register offsets
`+0x38/+0x40`; their line-count meaning is not established. Separately,
`0x637754dc`, `0x63775524`, and `0x63775570` write assembled config values
to selected `0xf3851000`/`0xf3951000`/`0xf3a51000` banks at `+0`, `+0xc`,
and `+0x18`; their runtime `.bss` inputs near `0x64653a27..0x64653af2`
remain unidentified. `0x63775670` is outside the main movie setup call path.

The bounded CFG audit found no remaining `0x870` or `0x7e9000` immediate in
the audited APL/Sequence/VFX code, and no 2160/540 ceiling on the MIPS
format-3 path. `0x63779078` still contains dynamic `0x21c`/`0x438` cases;
`0x637778ec` has a guarded `0x438` store. Both are reachable from movie
setup, but current runtime selector/guard values do not establish whether
either branch is active for 4K profile IDs 0/`0x13`. These remain candidates,
not a proven cause of the 112-line shear or DPCM stripes.

#### YC-only isolation module

`WallB1YcOnly2048.mod` patches only these four halfwords, leaving all APL
profile, geometry, bank, and port-template `.rodata` at stock:

| VA | PA | Target | Stock → ON |
|---:|---:|---|---|
| `0x6433a37a` | `0x0433a37a` | YC Row 1 H1 `.bss` | `0x0870 → 0x0800` |
| `0x6433a384` | `0x0433a384` | YC Row 1 H2 `.bss` | `0x0870 → 0x0800` |
| `0x63e08b3e` | `0x03e08b3e` | APL selector ID 0 height `.rodata` | `0x0870 → 0x0800` |
| `0x63e08b4e` | `0x03e08b4e` | APL selector ID `0x13` height `.rodata` | `0x0870 → 0x0800` |

The module maps only PA pages `0x03e08000` and `0x0433a000`, checks all four
stock values before ON writes, verifies readback, and restores exact stock on
OFF. It logs to `/tmp_bt/wall_b1_yconly2048.log`; `fetch_mod_log.py` now fetches
that path. Static preflight passed: pinned firmware identity, both `.rodata`
stock-byte checks, four-target source contract, no hooks or RTOS scratch,
zero `.bss`/`.data`, `f34=0`, a
112-byte maximum stack frame, and 71 direct branches/calls with no bounds
failures. Module SHA-256:
`e764cd559a5f899fcfe4d09e64b1b7fe043238343a016c7557dec42c53828729`.

The offline bundle passed `verify_bundle()`. All 20 pre-existing archive
modules retained their hashes; `WallB1YcOnly2048.mod` was added.
`MLV2.TAR` SHA-256:
`392d9c3b21ba8997cbe521f5a269a164b0752c94face382d2a6883fdce9bf8c6`.
`libJit.so` SHA-256:
`7bd6d006c34efa8ea60ffe293519ef6298f271c635b2debcd507e71fff8a33a9`.
The module was not staged or run on the camera.

### Wave 105 (2026-12-14): remaining mode-height source and cycle limits

#### Five-clip truth table

The supplied all-4K24p XAVC-S observations are:

| Clip | YC / APL8 / template heights | Observed sequence |
|---|---|---|
| C0260 | `2160 / 2160 / 2160` | clean, clean, clean |
| C0261 | `2160 / 2048 / 2160` (Wall-A 2304) | frames 0–2 clean; stripes at 3, 6, 9, 12 |
| C0262 | `2048 / 2048 / 2160` | clean at 0,1,4,7,10; shear at 2,5,8,11; stripes at 3,6,9,12 |
| C0263 | `2048 / 2048 / 2048` | same sequence as C0262 |
| C0264 | `2048 / 2160 / 2160` | shear at 0,1,2,4,5,7,8,10,11; stripes at 3,6,9,12 |

The supplied C0261 DRAM-wrap observation places the corruption upstream of
encoder ordering: later frames contain stripe data already written before
those buffers are encoded. The repeated three-frame pattern therefore points
to a capture/APL buffer path, but does not by itself prove which buffer or
phase counter causes it.

#### Unpatched movie-mode height table

The bounded PIC/xref trace found a separate `.rodata` table at
`0x63e09114`, with `0xac`-byte records. `0x63778f64` copies the record indexed
by the mode selector; its caller `0x6396c1a4` obtains that selector from
`mode_obj+0x48`. The selector originates in `0x6396c230` → `0x637791b8`,
which maps the `0x63e08b3c` APL selection row to output `+0x48`: ID 0 maps to
selector 0 and ID `0x13` maps to selector `0x13`.

| APL ID / mode index | Row VA | Height field VA (`+0x18`) | File offset | Stock u32 |
|---|---:|---:|---:|---:|
| ID 0 / index 0 | `0x63e09114` | `0x63e0912c` | `+0x84312c` | `0x00000870` |
| ID `0x13` / index 19 | `0x63e09dd8` | `0x63e09df0` | `+0x843df0` | `0x00000870` |

The ID `0x13` address is just beyond Track 3’s declared `.rodata` scan window;
a targeted read confirmed bytes `70 08 00 00` at `0x63e09df0`. `0x63e091d8`
is index 1, not ID `0x13`; it also contains `0x870`. Indices 2–5 have
`0x438` at `0x63e09284`, `0x63e09330`, `0x63e093dc`, and `0x63e09488`.
`WallB1Shrink2048`’s 20-target version did not edit this `0xac`-stride table.
The selected record is copied into the mode configuration path, but the
specific `+0x18` field’s final active pixel-writer role is not established.

#### Other conditional 540/1080 values

`0x63779078` builds an 8-byte record from `0x63e4c2cc + selector*8`; when
its runtime flag is zero, its text switch sets record `+4` to `0x21c` for ID
0 or `0x438` for ID `0x13`. The flag is read from `.bss`
`0x64653a78 + profile`; the selector comes from `.bss`
`0x641f082c + 4*profile`. The output record is consumed by
`0x63d6c8a8` → `0x63a192f8`, which writes record `+4` to a selected state
object `+0x2c`; another field `+0x34` is sent through a separate MMIO
pointer. Static call flow confirms the destination, not its active pixel
height semantics or the runtime selector/flag values.

`0x637778ec` conditionally writes `0x438` to a per-profile row `+0x6c` only
when handle checks pass, `0x64653a23[profile] != 0`, and
`0x64653a78[profile] == 0`. Those are runtime `.bss` flags. The three
`0x637754dc`/`0x63775524`/`0x63775570` helpers assemble ten byte pairs each
from runtime configuration into the `0xf3851000`/`0xf3951000`/
`0xf3a51000` register banks (offset groups `0x00..0x24`, `0x30..0x54`,
`0x60..0x84`); they do not compute height or strip count. The inputs’ mode
semantics remain unresolved. These switch and guarded values remain
additional candidates, not a proven source of the corruption.

#### Three-frame rotation and DMM ownership

The live port values `0x1f7c1180`, `0x1f9bb580`, `0x1fbb5980` are separated
by `0x1fa400` (`3840*540`); `0x1f9bbd00` is the middle address plus
`0x780`. DMM configuration has four `0x1fa400` leaves under extent `0x3f2`
at file offsets `0x64d0`, `0x64e4`, `0x64f8`, and `0x650c`. Registry entry
`0x63e3cdd8` (file `+0x876dd8`) contains `{0x02da,1,0x006902ad}`; its code
pointer does not encode a buffer capacity. Unit `0x02da` ownership of those
live port addresses remains unproven, as does a frame-to-address mapping.

`0x63778934` is a generic runtime slot rotator, not a hard-coded `%3`: it
increments slot byte `0x641f096c + 12*id + 8` and wraps at the per-ID count
byte `0x641f096c + 12*id`. `0x63778958` resolves `base + slot_size*index`
from the per-ID rows and BSS base table `0x641f083a`; `0x63777a34` calls the
resolver. A three-frame cycle is possible if the runtime count equals 3, but
that count was not observed. No hard-coded modulo-3 logic or proven
three-buffer DMM mapping was found.

The geometry path also still programs 2160/540 values: `0x63776eb0` sends
`0x63e4c224` (1920x540) and `0x63e4c17c` (1920x2160) through
`0x63d6c930` to `0x63a196f8`, which writes width to selected block `+0x28`
and height to `+0x2c` (`0xf3852000/3000`, `0xf3952000/3000`). The 20-target
shrink module changes the referenced geometry heights, but C0263’s unchanged
pattern shows those geometry edits alone do not fix the cycle. Register
semantics remain unidentified.

#### Next-test decision

The strongest new table candidate is a diagnostic addition to the 20-target
shrink set: change the two movie-mode u32 fields
`0x63e0912c` and `0x63e09df0` from `0x870` to `0x800`, while retaining
stock-guarded restore behavior. This is sufficiently specified as an
isolation experiment, not a proven repair; it tests the remaining mode-table
height path while keeping the other known settings controlled. Before
attributing any result to the three-frame mechanism, a read-only probe still
needs to capture the live selector/flags (`0x641f082c`, `0x64653a23`,
`0x64653a78`) and slot count/index (`0x641f096c + 12*id`). No module was
built or changed in this pass.

### Wave 106 (2026-12-14): mode-row audit, guarded height targets, and OFF BSS snapshots

#### Full movie-mode row audit

The `0xac`-byte mode rows at `0x63e09114` are 43 little-endian u32 words.
The audited row bases are:

| ID | VA | PA | File offset |
|---:|---:|---:|---:|
| 0 | `0x63e09114` | `0x03e09114` | `+0x843114` |
| 1 | `0x63e091c0` | `0x03e091c0` | `+0x8431c0` |
| 3 | `0x63e09318` | `0x03e09318` | `+0x843318` |
| `0x13` | `0x63e09dd8` | `0x03e09dd8` | `+0x843dd8` |

These are the only differing u32 offsets across those four complete rows;
values are ordered ID `0 / 1 / 3 / 0x13`:

| Offset | Values |
|---:|---|
| `+0x14` | `0x7c0 / 0x840 / 0x780 / 0x7c0` |
| `+0x18` | `0x870 / 0x870 / 0x438 / 0x870` |
| `+0x1c` | `0x7c0 / 0x840 / 0x780 / 0x7c0` |
| `+0x20` | `0x21c / 0x21c / 0x288 / 0x21c` |
| `+0x24` | `0x1f0 / 0x210 / 0x1e0 / 0x1f0` |
| `+0x28` | `0x87 / 0x87 / 0xa2 / 0x87` |
| `+0x58` | `0 / 0 / 1 / 0` |
| `+0x68` | `0 / 0 / 0 / 1` |
| `+0x6c` | `0 / 0 / 0 / 0x4380` |
| `+0x70` | `0x800 / 0x880 / 0x800 / 0x800` |
| `+0x98` | `0x7c0 / 0x840 / 0x780 / 0x7c0` |
| `+0xa8` | `0 / 0 / 0 / 0x740` |

`+0x18` is the explicit 2160/1080 height word. `+0x20` varies as
`0x21c` for the 4K rows and `0x288` for ID 3; its field meaning is unresolved
and it does not follow a verified height formula across these modes. No
`0x10e` or literal strip-count 34 occurs in the audited rows.
`0x63778f64` copies a selected full row to the stack in the
`0x6396c0f8` → `0x6396c1a4` path. The direct path applies guarded updates via
`0x637778ec` and exports selected fields from that row; no direct read/export
of row `+0x18` was observed in that caller path. Its downstream role remains
unresolved.

#### `0x63e4c2cc` 8-byte rows

The rows are `{u16,u16,u16,u16}` and none contains `0x870`, `0x438`, or
`0x21c`:

| ID | VA / PA | File offset | Raw bytes | u16 values |
|---:|---|---:|---|---|
| 0 | `0x63e4c2cc / 0x03e4c2cc` | `+0x8862cc` | `00 00 40 00 64 41 00 00` | `0, 0x40, 0x4164, 0` |
| 1 | `0x63e4c2d4 / 0x03e4c2d4` | `+0x8862d4` | `00 00 40 00 9c 45 00 00` | `0, 0x40, 0x459c, 0` |
| 3 | `0x63e4c2e4 / 0x03e4c2e4` | `+0x8862e4` | `00 00 40 00 f0 4b 00 00` | `0, 0x40, 0x4bf0, 0` |
| `0x13` | `0x63e4c364 / 0x03e4c364` | `+0x886364` | `00 00 40 00 80 43 00 00` | `0, 0x40, 0x4380, 0` |

`0x63779078` reads this table. Its `0x21c`/`0x438` output comes from a
conditional text switch controlled by the runtime flag, rather than from
these row values.

#### Runtime BSS spans and probe output

The OFF-only read spans are word-aligned and inside firmware `.bss`
`0x64045400..0x64696c00`:

| Label | VA span | Purpose |
|---|---|---|
| `apl_sel_bases` | `0x641f0828..0x641f0847` (`0x20` B) | selectors and bank base pointers |
| `apl_bank_ext` | `0x641f0960..0x641f099f` (`0x40` B) | bank metadata; includes former `apl_active_bank` at `0x641f0974` |
| `apl_rt_flags` | `0x64653a20..0x64653aff` (`0xe0` B) | mode flags and parser source bases through `0x64653af2` |

The `0xe0`-byte flags span includes source bases used by the APL setup helpers
and the flags at `0x64653a23`/`0x64653a78`. Profile-indexed source arrays may
extend beyond this snapshot. Compact formatting keeps the three added BSS
snapshots and layout line to 863 bytes. The existing `apl_dma_ports` dump
remains unchanged; the extended bank span contains the prior active-bank row.

#### Updated artifacts and preflight

`WallB1Shrink2048` retains its 20 prior guarded targets and adds two u32
height targets: `0x63e0912c` (`PA 0x03e0912c`, file `+0x84312c`) and
`0x63e09df0` (`PA 0x03e09df0`, file `+0x843df0`), each `0x870 -> 0x800`.
No other mode-row field was added because its height formula is unverified.
The resulting count is 22 (20 `.rodata`, 2 YC `.bss`), with zero hooks,
zero module `.bss`/`.data`, and 77 direct branches/calls within bounds.
`WallB1Shrink2048.mod` is 2,328 B, SHA-256
`3d49c610c969f5e69a8203565e8ab3e813db382fad3b2af369ea4c6e95331ade`.

`RouteFYuvProbe.mod` now dumps the selector, extended bank, and runtime-flag
spans on OFF. Its new BSS logging is read-only, remains below 1 KiB, and the
128-byte assembled trampoline matched the pre-update bundled module byte for
byte (trampoline SHA-256 `f4fde21f1772da44f6cf6068828d16c7b1ae3194d53d18d7ebeda48d845403c6`).
`route_f_yuv_probe_trampoline.S` was unchanged (SHA-256
`88ad723ed91289674bb30e176284512aadb6d5a07e85b55277a2b493321b892f`). The
new `RouteFYuvProbe.mod` is 7,032 B, SHA-256
`f9993794e9db901876ac211c8ce049ece7b459e1244e4f65beecad958f5dd778`.
The decoder self-test passed.

The offline private bundle passed `verify_bundle()`. All 19 other `.mod`
members in `MLV2.TAR` retain their pre-pass SHA-256 values. Updated archive
SHA-256: `b2d2a8789380c7a687ebbde96a05b0b830271ae83b33342b30dc26cb3eb3e1fb`;
updated `libJit.so` SHA-256:
`7af68d80072595011d875bd89520ca0c41c23d0de9c0dc7a6ab964c8aff123d2`.
The bundle was refreshed offline and was not staged or run on the camera.

### Wave 107 (2026-12-14): verified sub-height and strip-count targets

The four audited mode rows confirm a shared height-derived set of fields:

| ID | Active size | `sub_h` | `+0x28 = sub_h/4` | `+0x14/+0x1c/+0x98` (`half_w_pad`) |
|---:|---:|---:|---:|---:|
| 0 | `3840x2160` | `540` (`0x21c`) | `135` (`0x87`) | `0x7c0` |
| 1 | `4096x2160` | `540` (`0x21c`) | `135` (`0x87`) | `0x840` |
| 3 | `1920x1080` | `648` (`0x288`) | `162` (`0xa2`) | `0x780` |
| `0x13` | `3840x2160` | `540` (`0x21c`) | `135` (`0x87`) | `0x7c0` |

The `0x63e4c2cc` 8-byte records are `{0, 0x40, strips*sub_h, 0}`.
Their third u16 values are ID 0: `31*540=0x4164`; ID 1:
`33*540=0x459c`; ID 3: `30*648=0x4bf0`; and ID `0x13`:
`32*540=0x4380`. The `0x63e09e44` field for ID `0x13` is likewise
`(0x800/64)*540=0x4380`.

For the 2048-line diagnostic, the ID 0 and ID `0x13` row `sub_h` fields
become `0x200`; their `sub_h/4` fields become `0x80`. The ID `0x13` strip total becomes
`32*512=0x4000`, and the ID 0/`0x13` table totals become `31*512=0x3e00`
and `32*512=0x4000`. `WallB1Shrink2048.mod` now contains these seven new
targets in addition to its 22 Wave 106 targets:

| VA | PA | File offset | Width | Stock → patched |
|---:|---:|---:|---:|---:|
| `0x63e09134` | `0x03e09134` | `+0x843134` | u32 | `0x21c → 0x200` |
| `0x63e0913c` | `0x03e0913c` | `+0x84313c` | u32 | `0x87 → 0x80` |
| `0x63e09df8` | `0x03e09df8` | `+0x843df8` | u32 | `0x21c → 0x200` |
| `0x63e09e00` | `0x03e09e00` | `+0x843e00` | u32 | `0x87 → 0x80` |
| `0x63e09e44` | `0x03e09e44` | `+0x843e44` | u32 | `0x4380 → 0x4000` |
| `0x63e4c2d0` | `0x03e4c2d0` | `+0x8862d0` | u16 | `0x4164 → 0x3e00` |
| `0x63e4c368` | `0x03e4c368` | `+0x886368` | u16 | `0x4380 → 0x4000` |

All 29 targets passed pinned stock-byte verification against the target
firmware. The module has 27 `.rodata` and 2 runtime `.bss` targets, zero
hooks, zero module `.bss`/`.data`, `f34=0`, 77 in-bounds direct branches and
calls, and a 176-byte maximum stack frame. `WallB1Shrink2048.mod` is 2,452 B,
SHA-256 `4c224961b2bba1666aedd35f809ab12b69edfc4d1572a2020927f399e924e241`.

The offline bundle passed `verify_bundle()`. Its other 20 `.mod` members,
including Wave 106 `RouteFYuvProbe.mod` (`f9993794e9db901876ac211c8ce049ece7b459e1244e4f65beecad958f5dd778`),
retain their pre-pass hashes. Updated `MLV2.TAR` SHA-256:
`8988df909e135553b0d4f0319565373ac772370984fb4216d2c9a6c600ce3725`.
Updated `libJit.so` SHA-256:
`e3ec7a192903c35aae7f7be20bcc05e4fdcb245b52f3e3f5f5c2756d29da29a7`.
The bundle was refreshed offline and not staged or run on the camera.

### Wave 108 (2026-12-14): C0266 clean-frame stall and dynamic geometry override

#### C0266 live result

The nine Wave 106/107 mode-table targets removed the diagonal shear and the
60-column DPCM stripes. All three observed ring slots produced clean,
sharp `3840x2048` images. The monitor image in slots A and B then remained
frozen for the 7.5-second capture; slot C showed uninitialized DRAM until one
clean write near 3.8 seconds, then froze. Meanwhile the encoder logged 180
frames at 24 fps (`slot136_calls=0x166`) and all eight `picrec_head` rows
remained active at `0x08000f00`. This isolates an upstream write-cadence or
buffer-commit problem after the pixel corruption was removed; the exact
frame-done/EOF cause remains open.

#### Live selector and bank state

The `route_f_yuv_probe_8.log` snapshots show `apl_sel_bases` at
`0x641f0828` as `1, 0, -1, 0, 0, 0xfe060000, 0xfe060f00, 1`:
`0x641f082c=0` selects ID 0 for profile 0, while `0x641f0830=0xffffffff`
is the next selector entry. `0x6377839c` writes the selector array; at
`0x6377841c` its profile-0 update path can store `-1` when a secondary-state
byte is nonzero. This proves `-1` is an intentional invalidation value under
that condition. The captured state does not prove whether that condition
means an expected inactive secondary path or a failed lookup.

Bank rows at `0x641f0974` and `0x641f0980` each showed `{count=2,
step=0x1e000, index=1}`. These values describe the live bank rows; they do not
by themselves map the three observed picture slots. The runtime flags showed
`[0x64653a23]=0` and `[0x64653a78]=0`. Port `+0x28` was zero on both DMA rows
in C0261–C0266; C0260 had nonzero addresses at those fields.

#### `0x63779078` override enters selected shared-block state

`0x63776eb0` loads selector `[0x641f082c + 4*profile]` and flag byte
`[0x64653a78 + profile]`, then calls `0x63779078` at `0x63777728`.
`0x63779078` copies the selected 8-byte row from
`0x63e4c2cc + selector*8`. With a nonzero flag, it retains row `+4`.
With a zero flag, selector 0 replaces that field with text constant
`0x21c` (immediate at `0x63779132`); selector `0x13` replaces it with
`0x438` (immediate at `0x6377916a`). The halfword store is at
`0x6377916e`.

For C0266 profile 0, the live selector/flag are 0/0, so the Wave 107 table
value `0x3e00` from row `0x63e4c2cc+4` is overridden by `0x21c`. The record
flows through `0x63d6c8a8` to `0x63a192f8`, which copies record fields to
offsets `+0x18/+0x24/+0x28/+0x2c/+0x30/+0x34` of an indirect selected
shared block. Its pointer comes from `.rodata` table `0x63e641b8`; the
selected word traced was `0x80008000`. This function does not directly
write `0xf385402c` or `0xf395402c`; downstream mapping and hardware meaning
are unverified. It also forwards the `+0x34` value via GOT slot
`0x6475e4fc` (slot value `0x6438acb8`).

#### Mode-row consumer and DMA port writer limits

`0x6396c1a4` copies the selected `0xac` row using `0x63778f64`, then calls
`0x637778ec`, which replaces that local row from another selected profile
row before applying guarded updates. The caller exports row `+0x60`,
`+0x2c`, `+0x48`, `+0x4c`, and `+0x00`; the bounded path contains no direct
read/export of `+0x18`, `+0x20`, `+0x28`, `+0x70`, or `+0xa8`. The guarded
`+0x6c` write of `0x438` requires `[0x64653a23+profile] != 0` and
`[0x64653a78+profile] == 0`; with C0266's first flag zero, this path is
inactive for profile 0. The trace does not identify which other consumer
made the patched mode-row values remove image corruption.

`0x63777a34` builds DMA port rows at `0x641ef754 + 0x38*profile`. It sets
`+0x14` from resolved handles/helper results; `+0x20` derives from `+0x14`
or becomes zero; `+0x28` comes from helper output and can be preserved,
reduced by `0x80`, or explicitly zeroed; `+0x30` uses the `0x63cc8e9e`
address resolver and alternate base-transfer paths. The three direct
`Sequence_Movie` callers pass a zero descriptor `+0x28`, but that input is
not copied directly to the DMA row. A setter branch can also write zero.
No EOF/frame-done or line-count completion poll was found in those callers
or in `0x63777a34`; static flow does not tie the zero `+0x28` to the stall.

#### Next diagnostic

The cleanest next step is an observation pass that samples the state byte and
the selected shared-block record while the 4K24p path is active. No write
test was recommended here because the destination semantics and flag
lifecycle were still unresolved. No module or bundle was built or changed in
that pass.

### Wave 109 (2026-12-14): profile-state byte, full switch, and shared-block sink

#### `0x64653a78` and `0x64653a23` lifecycle

`picmap.py` resolves direct references to `0x64653a78` at
`0x63776510`, `0x6377651e`, `0x637769ee`, `0x63776ba2`, `0x63776dfe`,
`0x63776daa`, `0x63777724`, `0x637777f0`, `0x63777924`, `0x63777998`,
`0x63778250`, and `0x63778520`. Verified writers/consumers include:

| Function / instruction | Observed action |
|---|---|
| `0x637769c8` | initializes/clears the first two profile bytes |
| `0x6377650c` (`0x63776510` store site) | indexed byte-zero helper; called by `0x63776a44` and `0x6377839c` |
| `0x63776c18` | clears the indexed byte during teardown; also reads/reports state |
| `0x63776eb0` (`0x637777fa`) | after successful setup, increments the indexed byte when its previous value is at most 1 |
| `0x63776eb0` (`0x63777726`) | reads the byte and passes it to `0x63779078` |
| `0x637778ec` (`0x63777926`, `0x6377799a`) | reads the byte for the guarded mode-row update |
| `0x6377651c`, `0x63778214`, `0x6377850c` | byte-read/report/helper paths |

The exact semantic name of this per-profile byte is not established. It is
initialized, cleared during teardown, and conditionally incremented during
setup, so it should not be treated as a freely writable boolean. C0266's OFF
snapshot had `[0x64653a78]=0` and `[0x64653a79]=0`; the stock 4K24p active
REC value is unproven. The teardown path can clear the byte, so an OFF value
does not establish the value seen during active recording. Other xref-only
sites at `0x63776ba2`, `0x63776dfe`, `0x63777924`, `0x63778250`, and
`0x63778520` remain incompletely named.

Direct references to `0x64653a23` occur at `0x6377653e`, `0x637769ea`,
`0x63776b92`, `0x63776df0`, `0x63776d2e`, `0x637777aa`, `0x63777990`,
`0x63777ac0`, `0x63777c9c`, `0x63777d10`, `0x63777e14`, `0x63777eac`,
`0x637783f8`, `0x6377842c`, `0x63778434`, `0x6377845e`, and
`0x63778518`. It is also initialized/cleared. The established guard in
`0x637778ec` writes literal `0x438` to mode-row `+0x6c` only when
`[0x64653a23+profile] != 0` and `[0x64653a78+profile] == 0`.

Changing `[0x64653a78]` can affect `0x63779078` output and the guarded
`0x637778ec` update. Setup may increment it after the write, and selectors
`0x0f..0x12` have flag-one cases distinct from flag-zero cases. Whether any
other xref-only branch changes a mode or hardware setting is unresolved.

#### Complete `0x63779078` selector table

Each 8-byte row starts at `0x63e4c2cc + selector*8`; `+4` is the copied
u32 value. The table below gives the stock value and the value written when
the per-profile state byte is zero. Values are hexadecimal.

| Selector | Stock row `+4` | State 0 output `+4` | State nonzero behavior |
|---:|---:|---:|---|
| `00` | `4164` | `021c` | retain copied row |
| `01` | `459c` | `021c` | retain copied row |
| `02` | `3a38` | `0288` | retain copied row |
| `03` | `4bf0` | `0288` | retain copied row |
| `04` | `5100` | `0288` | retain copied row |
| `05` | `25f8` | `0288` | retain copied row |
| `06` | `12c0` | `01e0` | retain copied row |
| `07` | `1680` | `01e0` | retain copied row |
| `08` | `3840` | `01e0` | retain copied row |
| `09` | `48f4` | `02d0` | retain copied row |
| `0a` | `52a8` | `032c` | retain copied row |
| `0b` | `6108` | `0438` | retain copied row |
| `0c` | `1fe0` | `0398` | retain copied row |
| `0d` | `3f48` | `0220` | retain copied row |
| `0e` | `6108` | `0438` | retain copied row |
| `0f` | `7e90` | `021c` | state 1 writes `32a0`; state >1 returns without store |
| `10` | `3f48` | `021c` | state 1 writes `4164`; state >1 returns without store |
| `11` | `1680` | `021c` | state 1 writes `21c0`; state >1 returns without store |
| `12` | `1b00` | `0100` | state 1 writes `0c40`; state >1 returns without store |
| `13` | `4380` | `0438` | return without store |
| `14` | `47b8` | `0438` | return without store |

The selector 0 and `0x13` constants are separate text switch outputs at
`0x63779132` (`0x21c`) and `0x6377916a` (`0x438`); the halfword output
store is at `0x63779164`/`0x6377916e`. The switch provides those constants
explicitly; no additional hardware rationale is encoded in the traced path.
The patched selector-0 table value `0x3e00` is preserved only on the
nonzero-state path. The arithmetic table relation is
`strips*sub_h`, but it does not prove the receiving block expects `0x3e00`
rather than a height value such as `0x0200`.

#### `0x63a192f8` output fields and correction to Wave 108

`0x63a192f8` copies input record fields into a selected shared block:

| Input record field | Destination shared-block field |
|---|---|
| byte `+0` | `+0x18` |
| byte `+1` | `+0x24` |
| halfword `+2` (`0x40` for selector 0) | `+0x28` |
| halfword `+4` (`0x21c`, `0x438`, or table value) | `+0x2c` |
| byte `+6`, shifted right 2 | `+0x30` |
| byte `+7`, shifted right 2 | `+0x34` |

For the selector-0 row, these inputs are `0, 0, 0x40, state-dependent
+4, 0, 0`. The selected block pointer is loaded through `.rodata`
`0x63e641b8`; the traced selected word is `0x80008000`. `0x63a192f8`
does not directly write `0xf3854000` or `0xf3954000`. The downstream
mapping from this shared block to those MMIO regions is unproven. The
`+0x34` value is also stored via GOT slot `0x6475e4fc`, whose slot value is
`0x6438acb8`.

This corrects Wave 108's direct-MMIO wording: the `0x21c`/`0x3e00` value is
proven to reach selected shared-block `+0x2c`; it is not proven to reach
`0xf385402c`. Thus the receiver's expected `0x0200` versus `0x3e00` value
cannot be determined from this path alone.

#### Exact branch producing DMA port `+0x28`

`0x63777a34` calls `0x63778ae0` with mode 1, profile, and output storage at
`sp+0x14c`; its candidate value is at `sp+0x154`. If status byte
`[sp+0x14c]` is zero, the source value is stored to the selected port row
`+0x28` (`0x63777cd4..0x63777cde`). For nonzero status, the function checks
`[0x64653a23+profile]`: zero stores the source unchanged; nonzero subtracts
`0x80` if source `>0x80`, otherwise stores zero and logs an error
(`0x63777ca8..0x63777cce`). The three `Sequence_Movie` callers supply a
zero descriptor field, but the setter derives the port result through this
helper. C0261–C0266 logs do not capture status or source, so their observed
zero does not identify which helper result produced it. The OFF snapshot of
`0x64653a23` is not sufficient to establish its active-time value.

#### Next-test decision

The proposed data-only change `[0x64653a78]=1` with table values
`0x63e4c2d0=0x0200` / `0x63e4c368=0x0400` is not justified by the static
trace. It would select the nonzero switch path, preserve these table values,
and alter other profile-state branches; neither the selected shared-block
consumer nor the expected `+0x2c` unit is known. The stock active-REC state
is also unknown.

The clean next experiment is a read-only active-path capture that samples
the state byte as passed into `0x63779078`, its output `+4`, the selected
shared-block pointer and `+0x2c` after `0x63a192f8`, and the helper status/
source used by `0x63777a34` for port `+0x28`. This separates the state
lifecycle, the `0x0200` versus `0x3e00` question, and the zero-port branch
before any data-only write is chosen. No modules, `MLV2.TAR`, or `libJit.so`
were modified in Wave 109.

### Wave 110 (2026-12-14): descriptor-ring source, setup cadence, and stall observation plan

#### Live slot-update evidence

Across C0260–C0266, C0260 updated its three `f -> f+3` slots `34/39`,
`31/39`, and `32/39`, with nonzero DMA `+0x28` values. C0261–C0264 each
updated only one slot once (`f3`), with `0/39` in the other two; C0266
updated one slot twice (`f3`, `f87`) and the others `0/39`. The C0266 writes
that landed were clean `3840x2048` frames, with no shear or stripes. Zero
`+0x28` correlates with the stall, but these samples do not prove that this
field controls frame commit or explain why the selected descriptor candidate
became zero.

#### `0x63778ae0` supplies the port `+0x28` candidate

CFG analysis identifies `0x63778ae0` (file `+0x1b2ae0`) as a five-dword
descriptor-ring reader, not an address-returning allocator. It calls
`0x63778550` (`+0x1b2550`) to select a slot, then copies five dwords from
`0x641f0844 + 0x40*profile + 0x14*slot + 4` into its output. The selector
uses count byte `[0x64653b1a+profile]` and cursor byte
`[0x641f0844+profile]`; for mode 1 it selects the previous slot modulo the
count (or slot 0 when mode is out of range). `0x63778ab4` writes the
corresponding row. The source address candidate is output dword 2 (`sp+0x154`)
in `0x63777a34`; helper return `r0` is a distinct status from copied dword 0.

The `0x63777a34` port `+0x28` store is therefore conditional on both status
and candidate:

| Helper status | `[0x64653a23+profile]` | Port `+0x28` result |
|---|---:|---|
| zero | either | candidate, including zero if candidate is zero |
| nonzero | zero | candidate, including zero if candidate is zero |
| nonzero | nonzero | candidate minus `0x80` if candidate `>0x80`; otherwise zero and an error is logged |

C0266's Port 1 `+0x20` value `0x1f7c1880` is `0x1f7c1900 - 0x80`, evidence
that `[0x64653a23+1]` was nonzero during active recording; teardown had
cleared it before the OFF dump. This narrows the observed zero `+0x28` to
either a zero candidate on a direct-copy path or a nonzero-status candidate
at most `0x80` on the adjusted path. The logs do not contain the helper status
or candidate, so they do not identify which case occurred in C0261–C0266.

The ring cursor helpers `0x63778934` (bank index at `base+12*profile+8`) and
`0x63778a8c` (descriptor cursor at `0x641f0844+0x40*profile`) are called by
`0x63776eb0`. No direct IRQ, frame-done, EOF, or timeout caller that advances
these rings or calls `0x63776eb0` was found in the audited APL CFG range.
This does not rule out an external completion path.

#### `0x63a192f8` shared-block writes and the `0x63776eb0` call cadence

`0x63a192f8` indexes a 16-word `.rodata` table at `0x63e641b4`
(av-cam.bin file `+0x89e1b4`); the
`0x63e641b8` address in the earlier trace is entry 1, not the base. Entries
0–8 are `0x80008000`; entries 9–15 are `0x00008000`, `0x03ff01ff`,
`0x07ff05ff`, `0x0bfc09fe`, `0x0ff80dfa`, `0x13f011f4`, and `0x17e515eb`.
Initializer `0x63a192ac` iterates these 16 entries and writes defaults at
each nonzero destination's `+0x38..+0x4c`. `0x63a192f8` selects
`[table + 4*r0]` and copies record fields into that selected destination at
`+0x18/+0x24/+0x28/+0x2c/+0x30/+0x34`; for selector 0, `+0x28` receives
`0x40` and `+0x2c` receives the state-dependent `0x21c` or copied table
value. The `+0x34` global is reached through GOT slot `0x6475e4fc` to
`0x6438acb8`; six initializer/setter functions reference that global. No
later in-image consumer or hardware identity for the selected destination
was proven. Therefore the receiver's expected units for `+0x2c`—and whether
it expects `0x0200`, `0x3e00`, or another value—remain unknown.

There is one static call to `0x63776eb0` in each of three Sequence setup
functions: `0x63957a10` at `0x63957bee`, `0x63957d50` at `0x63957f72`, and
`0x63957fcc` at `0x6395823a`. Their callers are sequence/mode paths, and the
calls appear after setup construction; no per-frame loop call was found.
Static code does not establish runtime ordering among these paths, but it
does not support the claim that the state byte advances `0->1->2` on frames
0, 1, and 2. The switch immediates are confirmed as `mov.w r2,#0x21c` at
`0x63779132` (bytes `4f f4 07 72`; preceding `cbnz r5` at `0x63779130`,
branch at `0x63779136`) and `mov.w r2,#0x438` at `0x6377916a` (bytes
`4f f4 87 62`; preceding `cbnz r5` at `0x63779168`, halfword store at
`0x6377916e`).

#### Active-state probe feasibility and next step

The existing RouteFYuvProbe scratch reservation is `0x64696300..0x6469647f`
(0x180 bytes): telemetry `+0x00..+0x3f`, packet snapshot `+0x40..+0x9f`,
unused data `+0xa0..+0xff` (96 bytes), and the full 128-byte trampoline at
`+0x100..+0x17f`. The current trampoline cannot take a call-`0x20` snapshot:
after the stock callback it exits on the ordinary return path. A snapshot can
reuse slot 136 and the reserved bytes, but requires a redesigned/relocated
trampoline, an updated absolute BL encoding, and corresponding OFF decoder
changes. No adjacent RAM beyond `0x64696480` was verified free.

Bounded CFG/literal inspection of `0x63a18000..0x63a1c000` found no additional
verified `0x870`, `0x438`, `0x21c`, or `0x10e` height/sub-height constant or
table. `0x63a192f8` and `0x63a196f8` are short executable field-copy routines;
their table/GOT references resolve elsewhere.

The next camera step should be an active-state observation before any direct
write experiment. A future probe revision should capture the requested state
flags/selectors and both DMA rows at a mid-record ordinal, and, if it can be
sampled safely, the descriptor cursor/count and selected ring record. That
would distinguish the helper's status/candidate branches from the downstream
shared-block stall. The current verified probe binary cannot provide that
mid-record snapshot unchanged; no module, archive, or camera artifact was
modified in Wave 110.

### Wave 111 (2026-12-14): descriptor lifecycle, guarded APL row, and slot-136 snapshot

#### Descriptor writer and setup-vs-frame cadence

`0x63778ab4` (file `+0x1b2ab4`) copies five dwords into the profile's
`0x641f0848 + 0x40*profile + 0x14*slot` descriptor record; the cursor is at
`0x641f0844 + 0x40*profile`, four bytes before the records. Its CFG callers are
`0x63777a34` (DMA setup), `0x63778b1c` (called from `0x63776eb0`), and
`0x63778bb0` (profile setup/teardown through `0x63776528` and `0x63776c18`).
No completed-frame, VSYNC, or IRQ caller was found. Ring count
`[0x64653b1a+profile]` is initialized by `0x637789c8` (file `+0x1b29c8`):
input `-1` clears it; otherwise it copies a count byte from `.rodata`
`0x63ef3208 + index`. Its callers are profile initialization/setup, not a
frame callback. The cursor advance `0x63778a8c` and bank index advance
`0x63778934` are called only by `0x63776eb0` in this APL range.

There is one static call to `0x63776eb0` in each Sequence setup body:
`0x63957a10` at `0x63957bee`, `0x63957d50` at `0x63957f72`, and `0x63957fcc`
at `0x6395823a`. No per-frame call, height/EOF test, or two-frame completion
gate was found in these setup chains. This does not rule out a completion
path outside the audited CFG range; it does mean the `0->1->2` setup-state
increment is not evidence of a three-frame counter.

#### `0x63a192f8` selected destination and `0x637778ec` guard

At `0x63776eb0`, `r0` is a selector and `r1` points to the 8-byte record.
The veneer `0x63d6c8a8` tail-branches to `0x63a192f8`, which uses `r0` to
index the 16-word `.rodata` table at `0x63e641b4` (file `+0x89e1b4`), then
writes the record fields to the selected destination at `+0x18/+0x24/+0x28/
+0x2c/+0x30/+0x34`. Entries 0–8 are `0x80008000`; entries 9–15 are
`0x00008000`, `0x03ff01ff`, `0x07ff05ff`, `0x0bfc09fe`, `0x0ff80dfa`,
`0x13f011f4`, and `0x17e515eb`. Initializer `0x63a192ac` writes defaults
at nonzero destinations' `+0x38..+0x4c`. The `+0x34` global is addressed via
GOT slot `0x6475e4fc` to `0x6438acb8`. No later in-image consumer or hardware
identity for the selected destination was found, so the hardware meaning of
`+0x28=0x40` and `+0x2c=0x21c`/table data remains unresolved.

The guarded `0x438` write is a separate, verified path. `0x6396c1a4` passes
its local mode row to `0x637778ec`; that function caches the row in BSS at
`0x641f06cc + 0xac*profile`. If `[0x64653a23+profile] != 0` and
`[0x64653a78+profile] == 0`, it writes `0x438` to the cached row's `+0x6c`
(`0x637779a8`). It does **not** overwrite ROM word `0x63e09e44`. Later,
`0x63776eb0` reads cached `+0x6c` at `0x63776fd0` and passes it to
`0x63773d0c`, which writes it to profile-selected `0xf38500a4`,
`0xf39500a4`, or `0xf3a500a4`. C0266 proves profile-1 `[0x64653a23+1]`
was nonzero while active, but the matching `0x64653a78` value at setup time
is unknown, so execution of this guard is not established.

#### Mid-REC snapshot implementation and preflight

RouteFYuvProbe keeps its existing slot-136 hook and RAM window
`0x64696300..0x6469647f` (0x180 bytes). The layout is telemetry `+0x00..+0x3f`,
APicture `+0x40..+0x9f`, the 12-word source/snapshot area `+0xa0..+0xcf`,
and relocated trampoline `+0xd0..+0x17f`. ON seeds the 12 in-window words
with the requested source VAs. After the stock callback, call ordinal `0x20`
copies the pointed-to words back over those addresses, stores the ordinal in
telemetry `+0x3c`, executes `DMB`, then publishes `midrec_captured=1` in
`+0x38`. The callback return in `r0` is preserved. OFF logs the 12-word
`midrec_active_bss` snapshot when captured, plus read-only `apl_desc_ring`
(`0x641f0844`, 0x80 B) and `apl_desc_cnt` (`0x64653b18`, 8 B) spans.

Build preflight passed: trampoline image 168 B / 176 B capacity; internal
branch bounds pass; stock BL at `0x64696402` decodes to `0x63d5f030`; every
return path has SP delta 0; no post-BL instruction writes `r0`; `f34=0`, BSS
size 0, hook count 0, and stack gate pass (max frame 224 B, summed static
frames 1024 B). The log-size estimate for the added APL/midrec data is 1457 B.
`decode_yuv_probe.py --selftest` passes. No camera deployment or recording
was performed.

#### Bundle verification

The standalone and bundled `RouteFYuvProbe.mod` hashes match:
`5abf8021b29e31080b4d35822896e2748a47c05e087de93da26e0e39cc1506cc`.
After repacking, all 20 other `.mod` members retain their exact pre-pass
SHA-256 values. `verify_bundle()` passes with `MLV2.TAR` SHA-256
`98e746bbb9c4d0e0e240c8bb84dfeb5b07d148a4150f66d707b56722bc4dd0c5` and
`libJit.so` SHA-256
`4384b00555307056191ddc3083edbefaf98160ff19ca532c3b21720d2bdaaa41`.

### Wave 112 (2026-12-14): C0267/C0268 selector loss and setup-state gates

#### Live comparison

| Snapshot | `state[0,1]` | `selector[0,1]` | descriptor count | cursor | Port `+0x28` |
|---|---:|---:|---:|---:|---:|
| C0267 stock, mid-REC | `[2,2]` | `[0,0x13]` | `[2,2]` | `[1,1]` | `[0x1f7c1180,0x1fbb6080]` |
| C0268 2048, mid-REC | `[0,0]` | `[0,-1]` | `[2,0]` | `[0,0]` | `[0,0]` |
| C0268 after STOP, Shrink still ON | `[1,1]` | `[0,0x13]` | `[2,2]` | `[1,1]` | `[0,0]` |

C0267's descriptor `dw3` advances by `0x200` per frame on both profiles. In C0268 it advances by `0x2ea00` during the six-second clip, with no descriptors pushed. The C0268 mid-REC sample is `state=0`, not a recorded `0->1` sequence; the post-STOP sample is `1`. The `0->1->2` state byte is setup state, not a frame counter.

#### Selector lookup and reset paths

`0x637791b8` has one CFG caller, `0x6396c230`; that lookup is called by `0x6396c0f8` through veneer `0x63d4cf10`. The veneer is called from `0x63957a10`, `0x63957d50`, and `0x63957fcc`. Each sequence path supplies W/H from `seq+0x14e/+0x150`; `0x63d41680` populates that pair from YC Row 1 W2/H2. The lookup also compares a normalized input flag derived from `+0x24` and a key derived from `+0x34`.

The 20-row, 16-byte table at `0x63e08b3c` (file `+0x842b3c`) has only two 3840-wide rows: row 0 (`3840x2160`, key 2) returns ID 0; row 1 at `0x63e08b4c` (`3840x2160`, key 3) returns ID `0x13`. Rows 2/3 are `4096x2160` keys 2/3; rows 4–18 cover smaller sizes; row 19 at `0x63e08c6c` is the `-1` sentinel. In C0268 the two 4K rows were patched to 2048. If the runtime query is `(3840,2048)` with the corresponding flag/key, a row exists. Therefore the snapshot does not prove that the selector miss came from height alone; the full query tuple and lookup return were not captured.

There are two statically verified routes to profile-1 selector `-1` in `0x6377839c`:

1. A failed `0x637791b8` lookup writes output ID `-1`; the wrapper passes it to `0x6377839c`, which stores it at `0x641f0830`.
2. When profile 0's selector changes, `0x6377839c` checks byte `0x64653a24`; if nonzero, it resets profile 1 and explicitly stores `-1` to its selector. This byte is distinct from the captured `[0x64653a23]`. C0268 did not capture `0x64653a24` at mid-REC, so the two routes cannot be distinguished from its log.

Either route calls `0x6377650c(1)` to clear profile-1 setup state and `0x63776528(1)` to reinitialize it. That setup passes selector `-1` to `0x637789c8`, which clears descriptor count `[0x64653b1b]` and resets the descriptor ring. This directly explains the observed `selector[1]=-1` / `desc_cnt[1]=0` pairing, but not which route ran in C0268.

#### State increment and shared-stall limits

`0x63776eb0` has only the three Sequence setup callers above in the indexed CFG; no per-frame/VSYNC caller was found. Before its state-byte increment at `0x637777f8/fa`, it can exit if `0x63776098` does not return 1 (`0x63776ec8/ecc`) or if `0x637760d8` does not equal the entry value saved in `r7` (`cmp r0,r7` at `0x63776ed8`; mismatch branches to the code-4 return at `0x6377780a`). **[Proven-from-firmware]** The latter is an equality check against incoming `r0`, not a profile-specific constant; see `WAVE117_REPORT.md` for the instruction trace. Even after those checks, increment requires nonzero results from `0x63778b1c` and `0x63778d8c` and an old state byte no greater than 1. In `0x63778b1c`, the `r6==0` path can return 0 when its descriptor-status callback `0x6396b3ec` is nonzero; `0x63778d8c` also has a status-dependent 0 return. C0268 did not capture these return/status values, so static code cannot identify the failed gate or establish the REC/STOP ordering of the three Sequence paths. The BSS words `0x641f0964..0x641f0970` were not tied to a writer; targeted `picxref`/`gotxref` probes did not resolve them.

**Pipeline (binding, §7a):** Codex supplies this disassembly correction; Claude retains experiment design, evidence judgement, and verification.

C0261 stalled with the exact-size lookup table stock and no YC H1/H2 shrink; C0264 also stalled with stock APL words. These results rule out the C0268 lookup miss or an H1 edit as the common cause of every 2048 stall. H1 (`0x6433a37a`) feeds sequence `+0x168/+0x16a`, later copied by `Sequence_MovieSplit` into pin parameters `+0x20/+0x22`; the exact EVF/display consumer is not proven. The common frame-commit stall and C0268's garbled EVF remain unresolved.

#### Next diagnostic

Do not force selector 1 or its descriptor count from the present evidence. The smallest useful follow-up is a call-time trace at `0x637783fe` recording `[0x64653a24]` and whether its branch to `0x6377840a` fires; the routine clears that byte on the invalidation path, so an after-the-fact snapshot can miss it. In the same trace, record `0x637791b8`'s W/H, normalized flag, key, output ID/status. To diagnose why setup state fails to reach 2, also capture the two setup checks and the `0x63778b1c`/`0x63778d8c` results. Until those values are captured, no single safe patch is verified to restore continuous 24 fps.

### Wave 113 (2026-12-14): APL setup exits, profile query inputs, and hookability

Read-only CFG pass on the verified FW 4.04 image; no modules or camera artifacts were changed.

#### `0x63776eb0` exit gates and descriptor status

- The first two exits are **software state-table checks**, not ISP status-register reads. `0x63776098` reads `.bss` `0x641ef50c + 12*profile + 4*index`; `0x63776eb0` queries index 0 and requires 1, otherwise it exits with code 2 at `0x63777806`. `0x637760d8` reads `.bss` `0x641ef4f4 + 12*profile`; its result must equal the entry value saved in `r7`, otherwise exit code 4 at `0x6377780a`.
- `0x63775fb4` initializes both state tables. `0x637760ac` updates the first table and is reached by `0x63cc8cb0` and related state handlers; `0x6377601c` updates the second, with limits read from `.rodata` `0x63e0513e` and `0x63e05146`. Static code identifies the producers but not the live values or why a particular C0268 setup call failed either comparison.
- The later state increment at `0x637777f8/fa` requires both `r5` from `0x63778b1c` and `r6` from `0x63778d8c` to be nonzero, with the current state byte at most 1. `0x63778b1c` reads a descriptor in the `0x641f0844 + 0x40*profile` ring. When its descriptor status is set and its mode flag is clear, it calls `0x6396b3ec` with descriptor fields; a nonzero result suppresses the descriptor publish and returns 0. That callback sends an IPC command through `0x635e3b70` and rejects a nonzero response status or a response that does not match command `0x800d` / token `0x55`.
- `0x63778d8c` performs the analogous status check on the second descriptor ring (`0x641f09a0 + 0x54*profile + 0x14*slot + 4`) through `0x6396b2c8`; callback failure returns 0. Neither callback directly reads `0xf385xxxx` or `0xf395xxxx`. The captured clips do not contain descriptor status bytes or IPC return values, so the specific failed gate is still unknown.
- This shared state progression is the nearest common failure point for C0261 and C0268; the C0268 selector miss is not a common explanation because C0261 used the stock lookup. Current evidence does **not** prove one root cause for the two stalls or show that changing another geometry word will restore commits.

#### Profile lookup and `0x64653a24`

- All three setup bodies (`0x63957a10`, `0x63957d50`, `0x63957fcc`) call `0x63d4cf10` once in their CFG body; that veneer tail-calls `0x6396c0f8`, which invokes `0x6396c230` and the lookup `0x637791b8`. No indexed per-frame caller was found. Their query W/H source is sequence `+0x14e/+0x150` (YC Row 1 W2/H2).
- `0x6396c230` normalizes input `+0x24` as a flag (values 0..3 retained, other values become 1), and maps input `+0x34` values 0/1/2 to lookup keys 1/2/3 (other values to 0). The lookup also receives the query start selector from input word 0. This maps the query tuple construction, but the actual flag/key/start values for C0268 are absent from the logs; the numeric profile-0/profile-1 tuples and which query missed cannot be recovered statically from this evidence.
- In `0x6377839c`, a profile-0 selector change checks byte `0x64653a24` at `0x637783fe`; if nonzero, it resets profile 1, clears that byte at `0x6377841a`, stores selector 1 = `-1` at `0x6377841c`, and reinitializes its descriptor count. The other route to selector `-1` is a failed lookup stored directly by the wrapper. The byte is also cleared by teardown `0x63776c18`; no direct store-to-1 was identified in the indexed references. Its producer and the REC/STOP call ordering that explains C0268's mid-REC `-1` versus post-STOP `0x13` remain unresolved.

#### Writable hook slot and YC H1

- A bounded raw pointer scan of initialized image data `0x64690000..0x6475e578` found no stored pointer to `0x63957a10`, `0x63957d50`, `0x63957fcc`, `0x6396b3ec`, `0x6396c0f8`, or `0x6396c230`; `0x6396b3ec` is directly called at `0x63778b1c` and `0x63d469de`. Nearby GOT cell `0x647551f0` holds `0x639475f9`, but its readers compare it as an identity and do not dispatch through it. No clean writable `.data` callback slot for this trace was found.
- YC Row 1 H1 (`0x6433a37a`, unit `0x02d7`) is a distinct path: `0x63d41680` copies it to sequence `+0x168/+0x16a`, and `0x63948062/66` copies those halfwords into the MovieSplit pin record `+0x20/+0x22`. H2 follows sequence `+0x14e/+0x150` into Movie/APL setup. The H1 pin's EVF/display role and whether H1=2160 with H2=2048 is safe are unproven; leave H1 stock in a diagnostic to isolate H2.
- **Next step:** capture the lookup inputs/result and `[0x64653a24]` at the invalidation branch, plus the two early table-gate results and `0x63778b1c`/`0x63778d8c` return values with their descriptor status and IPC status. Because no suitable `.data` dispatch slot exists, an in-function register/return trace requires RTOS `.text` instrumentation (or a debugger); current YUV hook snapshots alone cannot identify which return gate blocked setup. No geometry patch is justified before that trace.

## Wave 114 corrections

Pipeline (binding under HANDOFF.md §7a): Claude owns experiment design,
evidence judgement, and verification; Codex owns disassembly, decompilation,
helper C, builds, and hash pinning.

- [Proven-from-firmware] The descriptor cursor remains at `0x641f0844 + 0x40*profile`; records begin at cursor `+4`, with `0x14` stride and fields `{status, handle, buffer, tick, 0x54}`. The second ring's cursor is the halfword at `0x641f099e`, with its aligned dump beginning at `0x641f0998`. Evidence: firmware functions `0x63778ab4`, `0x63778b1c`, `0x63778d8c`, and the task-supplied descriptor dumps.
- [Inferred] The mid-REC field map is: word 5 `0x641f0844` and word 7 `0x641f0884` are ring cursors; word 6 `0x641f0850` is a buffer-address field; words 8 and 10 (`0x641ef77c`, `0x641ef7b4`) are ports, both zero under the stall. Evidence: firmware references and `camera_logs/20261214_{165004,183746,201242}/route_f_yuv_probe.log` as rechecked in the Wave 114 brief.
- [Inferred] The Wave 111 paragraph above records the earlier 12-word probe build. Wave 114 appends four words while preserving the first 12 indices, so the current mid-REC snapshot is 16 words (`0x40` bytes) at scratch `+0xa0..+0xdf`; the trampoline begins at `+0xe0`. The trigger remains `slot136_calls == 0x20`. Evidence: Wave 114 `route_f_yuv_probe_mod/route_f_yuv_probe.c` and its build gates.
- [Inferred] C0264, C0266, and C0268 show the `McAvcYcData` size pairs at `0x08000f00`; the Stage3B2 rewrite predicate requires `0x08700f00`, so that variant is excluded from the camera plan. Evidence: `camera_logs/20261214_{165004,183746,201242}/route_f_yuv_probe.log` and the Stage3B2 rewrite predicate.

### Wave 118 — `r0` provenance, teardown/open path, and wait loop

**PIPELINE (binding, HANDOFF.md §7a):** Claude does the thinking; Codex does the doing. This section records Codex's static disassembly and decompilation. Experiment design, evidence judgement, and verification remain with Claude.

- **[Proven-from-firmware]** The three callers of `0x63776eb0` supply `r0` from an incoming argument (`0x63957bee`, producer `mov r0,r6` at `0x63957be6`, with `r6` copied from entry `r1` at `0x63957a18`) or from entry-object field `+0xd64` (`ldr.w` at `0x63957f68` and `0x63958230`). None locally calls `0x637760d8` or `FUN_63776a44`; the field writer/upstream argument source remains unresolved. From producer through `cmp r0,r7` at `0x63776ed8` there are 20 decoded instructions and four BLs including entry to `0x63776eb0`; from the save at `0x63776eb8`, there are 13 instructions and three internal BLs. None calls the counter incrementer `0x6377601c`; the only counter access in the check is getter `0x637760d8`. Mismatch still returns code 4 at `0x6377780a`. Evidence: the three functions' `functions.json` CFG spans, Thumb instruction flow, and bounded `recscan.py` field query.
- **[Inferred]** The static support result is **B structurally**: in `FUN_63930bc4`, the path at `0x63930c66` can call teardown handler `FUN_6393018c` when `FUN_6392fd6c` at `0x63930c5a` returns nonzero; events `0x14/0x15` plus handler guards can reach teardown at `0x63930566`; a nonzero handler return lets the parent continue to open at `0x6393132e`. Runtime repetition and the meaning of the status return are not established. **A is unproven**, since no local counter provenance appears at the three inputs and no increment lies in the short compare window. Evidence: CFG/disassembly at those call sites and `gotxref resolves` found zero pointer words for both open and teardown targets.
- **[Proven-from-firmware]** Successful open calls that reach counter increment at `0x63776b46` also call byte-zero helper `0x6377650c` at `0x63776b3e`, resetting `0x64653a78 + profile`; branch-direction verification at `0x63776aca` shows the helper is on the nonzero return path from `FUN_637785d0`. A later successful `0x63776eb0` call increments that byte at `0x637777f8/fa`; therefore an open after a successful return can reset it, but state is nonzero between a code-0 return and a later reset. Evidence: CFG-span disassembly of `FUN_63776a44`, helper store at `0x63776510`, and state update at `0x637777fa`.
- **[Proven-from-firmware]** Teardown polls `0x63775f4c(profile)` at most 200 times. The helper ORs seven dwords at offsets `{0,0xc8,0xcc,0xd0,0xd4,0xe8,0xec}` from one of `0xf3850700`, `0xf3950700`, or `0xf3a50700`, returning zero only when all reads are zero. Timeout increments `0x64653a25 + profile`; indexed references show reads for logging, not a compare/branch test. No writer to the exact polled MMIO set was identified in the bounded caller checks. Evidence: `0x63775f4c..0x63775f8a`, teardown's count/loop at `0x63776c9e..0x63776cd6`, timeout update at `0x63776e34..0x63776e38`, and `picxref.py base 0x64653a25`.
- **[Proven-from-firmware]** At `0x63777824`, `r5` is the return code; `r6/r7/r8` depend on path. Early code-2/code-4 returns preserve entry `r1/r0` in `r6/r7` and the first gate result in `r8`. On the later path, `r5=0`, `r6` retains `0x63778d8c`'s result, and `r7/r8` hold profile-coded values. Thus `r6` is not the `0x63778d8c` result on early errors, and the common tail does not retain the current getter operand for the equality check. Evidence: stores/assignments at `0x63776eb4/eb8/eca`, `0x6377773c..4c`, `0x637777be`, `0x637777fe`, and common tail at `0x63777824`.
- **[Inferred]** The full HANDOFF §6 suite plus `wave56.py` and `trace_rt_t14_selector.py` passed. The exact commands and per-gate counts are in `research/deep_analysis/WAVE118_REPORT.md`. This was read-only; no camera run, hook, build, firmware change, `.mod`, `MLV2.TAR`, or `libJit.so` edit was performed.

### Wave 119 — `seq+0xd64` writer and reopen-storm gate

**PIPELINE (binding, HANDOFF.md §7a):** Claude does the thinking; Codex does the doing. This section records Codex's static disassembly and decompilation. Experiment design, evidence judgement, and verification remain with Claude.

- **[Proven-from-firmware]** `recscan.py fields 0xd64 0xd68 --range 0x63920000 0x63975000` found 26 accesses and one `+0xd64` write: `str.w r3,[r4,#0xd64]` at `0x639351c2` (file `+0x36f1c2`) in `ImageParam_Sync` (`0x639345d8`). `movs r3,#0` at `0x639351c0` produces the stored zero; `0x639351c6` clears `+0xd68`. The successful-open return at `0x6393132e` is copied to `r8` and stored at outgoing stack `[sp,#0]` at `0x6393134e`, not into `+0xd64`. Evidence: bounded `recscan.py` output and CFG disassembly.
- **[Inferred]** No `+0xd64` refresh on the identified reopen path is shown. The only writer in the scanned range clears the field; the open return is a stack argument. Whole-image absence is unproven because a whole-image `recscan` run did not finish within 30 seconds.
- **[Proven-from-firmware]** The `+0xd64` field is inside the Sequence_Movie object layout: setup paths obtain the same getter-return base, and `Sequence_MovieSplit` accesses through `+0xe74` (minimum span `0xe78`). `0x63957a10` receives either `[global_table]` from `Sequence_MovieSplit` (`0x639484f8`, two entries) or `[seq+0xd64]` from `0x63949358` (`0x6394a06c`). Its validator call uses profile 0. Static evidence does not label the two global entries as profiles or Standby/REC handles, nor prove runtime pointer identity across invocations.
- **[Proven-from-firmware — correction to supplied Ground Truth]** The claimed same-event route through `0x63930c66` for events `0x14/0x15` cannot occur: `0x63930c56` passes selector `r6` to `FUN_6392fd6c`, which returns nonzero only for selectors 3 or 6 after its row guards; selectors 20/21 return zero at `0x6392fdc2`, so `cbz` at `0x63930c5e` skips `0x63930c66`. Evidence: manager and gate CFG disassembly.
- **[Proven-from-firmware]** A separate conditional list loop calls handler `FUN_6393018c` at `0x63930e7c` when the manager row byte `+5` is zero and row count `+0x20` is nonzero. A nonzero handler return continues the loop, and count exhaustion reaches the selector dispatch. The `0x14/0x15` TBH entries target open case `0x6393131c`, which calls `FUN_63776a44` at `0x6393132e`. The list values and live handler returns are unknown.
- **[Proven-from-firmware]** Direct callers of `FUN_63930bc4` are wrapper call sites `0x638e61be` and `0x638e626a`, plus self-calls at `0x6393161c` and `0x6393168c`. Wrapper dispatch is guarded by selected table-row status byte `==1`; the two self-calls require `FUN_6392ff70(0x1a)==0`. `gotxref resolves 0x63930bc4` found zero exact stored pointer words; computed dispatch is not excluded.
- **[Inferred]** No inspected manager gate directly reads the 2160/2048 height, `sub_h`, `byte_step`, or a known strip/descriptor total. The control-flow route is partly identified, but the shrink-dependent reason for the observed 30–48 Hz reopen cadence remains unknown; no direct data/table/flag fix is supported. The next diagnostic remains the specified aligned `.text` return-code hook candidate at `0x63777824` with `r5`, `r7`, `[0x641ef4f4]`, `[0x641ef500]`, call count, and OFF-time site readback. This wave does not design or place it.
- **[Inferred]** The full HANDOFF §6 suite, `wave56.py`, and `scripts/trace_rt_t14_selector.py` passed with `FW` set; per-command counts are recorded in `research/deep_analysis/WAVE119_REPORT.md`. No camera run, hook, build, staging, hash pinning, firmware edit, `.mod`, `MLV2.TAR`, or `libJit.so` edit was performed.

### Wave 120 — minted handle sink and zero-.text probe

**PIPELINE (binding, HANDOFF.md §7a):** Claude does the thinking; Codex does the doing. Disassembly, decompilation, helper C, builds, and hash pinning are Codex work; experiment design, evidence judgement, and verification stay with Claude.

- **[Proven-from-firmware]** `FUN_63776a44` saves entry `r0` as an output pointer in `r5` at `0x63776a50`; after `BL 0x6377601c` at `0x63776b46`, it stores the minted value through that pointer with `str r0,[r5]` at `0x63776b4c` (file `+0x1b0b4c`). Its `r0` return is status via `mov r0,r4` at `0x63776bc6`, not the minted handle.
- **[Proven-from-firmware]** The only indexed direct caller is the open case `0x6393132e` in `FUN_63930bc4`; its output pointer is manager-row `+0x0c`. Status travels `r0→r8`, to `[sp,#0]`, then through the tail branch at `0x6393135e` to `0x63931272`. The indexed call site is reached by events `0x14/0x15`.
- **[Inferred]** `0x64355958/0x6435595c` as the two profiles' expected-handle storage is **unresolved**. `gotxref.py slot 0x6475dee8` finds 35 loaders for `0x64355958`; aligned firmware words at both entries are zero. A complete writer census and runtime identity were not established, so the probe treats both as raw candidate words.
- **[Proven-from-firmware]** The alternate `+0xd64` writers at `0x637bf842` and `0x63b8dda4` have traced bases `0x646f2410` and `0x64184340 + i*4` respectively; neither trace ties its base to the object returned through `0x63d2c33e`. The latter is `ldr r0,[r0]; bx lr` at file `+0x76633e`, not a fixed-address singleton. Therefore no static VA for `seq+0xd64` is probe safe; that address was omitted.
- **[Proven-from-firmware]** The `0x20`-stride wrapper rows selected through `0x638e5fe8` require status byte `+0 == 1` and pass dword `+4` as selector. The firmware image contains selectors `0x14/0x15` with status 1 in the selected row-9 candidates; their writer, runtime selection, and guards remain unresolved.
- **[Proven-from-firmware]** After validation at `0x63957bee`, `0x63957f72`, or `0x6395823a`, nonzero returns are logged and setup continues or returns; these three consumers do not enqueue `0x14/0x15`. **[Inferred]** No direct consumer-to-reopen link or supported data/table/flag fix was found.
- **[Inferred]** The rebuilt mid-REC snapshot preserves indices 0–17 and appends index 18=`0x641ef500`, 19=`0x64355958`, 20=`0x6435595c` (21 words, `0x54` bytes). The trampoline moves to offset `0xf4`, VA `0x646963f4`; its 160-byte image fits the `0x10c`-byte capacity with `0x6c` headroom. OFF explicitly dumps the P1 counter and two table words. The whole-window zero check and whole-list echo check remain in place.
- **[Inferred]** Standalone `RouteFYuvProbe.mod` is 8,136 bytes, SHA-256 `0b0d10baa045255f85663c476f918e8658570e492c70ab5d4cbc6e88243a4119`. The updated private offline bundle has `MLV2.TAR` SHA-256 `b5574a4e6d479ff453fd23b8ee6138f15fcfd53652606a48b3a5a93694d7e5c8` and `libJit.so` SHA-256 `40780bfcb3d3acbffbbc9359bffb653a9186cf4a5888cb7b0fca0d6b7af187d6`; `build_custom_pack.py` passed `verify_bundle()`. A disposable-copy archive-member comparison found only `RouteFYuvProbe.mod` changed.
- **[Inferred]** The full HANDOFF §6 suite, `wave56.py`, `scripts/trace_rt_t14_selector.py`, `decode_yuv_probe.py --selftest`, and the probe build gates passed; each gate result is in `WAVE120_REPORT.md`. No camera, service mode, USB, sudo, `.text` edit, arm, firmware write, or commit was performed.
- **[Inferred]** Operator sequence: cold boot in Movie / Full Frame / XAVC S 4K24p 100M; capture stock flowing clip with Route F YUV Trace ON, then OFF and save log; enable the existing 28-target `Wall B1 Shrink 2048 Minus H1` module on the same boot; capture the matching stalled clip with the probe ON, then turn the probe OFF before restoring shrink. Review both mid-REC indices 18–20 and OFF blocks; require `midrec_captured=0x20`, else mark unavailable.
- **[Inferred]** This build cannot establish table-entry semantics, live handle staleness, active runtime table selection, or why the shrink repeats opens; those require the operator's paired capture and evidence review.

### Wave 121 — manager-row mint base, logger sink, and final zero-hook probe

**PIPELINE (binding, HANDOFF.md §7a):** Claude does the thinking; Codex does the doing. This section records Codex's firmware disassembly, probe C, build, and hash pinning. Experiment design, evidence judgement, and verification stay with Claude.

- **[Proven-from-firmware]** `FUN_63930bc4` loads `r7` from GOT slot `0x6475b67c`; the slot contains fixed manager-row base `0x64347154`. `FUN_6392ff70` uses the same slot and `0x34` row stride. `0x63d40ba8` is a mask predicate and does not itself access manager rows. Evidence: CFG/disassembly at `0x63930c70..0x63930c74`, `0x6392ff82..0x6392ff88`, aligned GOT word, and `gotxref.py`.
- **[Proven-from-firmware]** Probe row addresses are P0 handle `0x64347570`, P1 handle `0x643475a4`, row `0x14` span `[0x64347564,0x64347598)`, row `0x15` span `[0x64347598,0x643475cc)`, and row `0x1a` span `[0x6434769c,0x643476d0)`. Corresponding `+4` words are `0x64347568`, `0x6434759c`, and `0x643476a0`.
- **[Proven-from-firmware]** `0x6396abc0` submits formatted messages through dynamic queue allocation; its `0x6435967c` global is a byte quota counter, not a fixed ring cursor. No static RAM ring base/length/stride was found, so the probe adds no logger dump. Evidence: logger/helper CFGs and `picxref.py base 0x6435967c`.
- **[Proven-from-firmware]** Of 34 indexed wrapper call relationships, five sites pass row index 9 to `0x638e616c` and none to `0x638e6214`: `0x63941a0a`, `0x6394260a`, `0x63943b04`, `0x63949a1a`, and `0x63949bec`. The selected row status must be 1; its `+4` selector is `0x14` or `0x15`.
- **[Inferred]** The inspected call paths establish neither a frame-driven cadence nor a direct read of the shrink geometry. The bounded GOT-loader/manager trace found no nonzero writer to row-`0x1a` `+4`; `recscan.py` cannot resolve this GOT-loaded base, so the other writer remains unknown.
- **[Proven-from-firmware]** `FUN_6393018c` clears manager row bytes `+4` and `+5` at `0x63930876`/`0x63930878`; the manager completion block sets row `+5` to 1 at `0x639318f8`.
- **[Inferred]** The rebuilt probe preserves source indices `0..20` and appends 21–28 for the two handles, three manager words, and three enqueue row-9 words. It adds OFF dumps of rows `0x14`, `0x15`, and `0x1a`. No prioritized address was dropped; `0x4c` trampoline bytes remain. The manager and wrapper findings are static; runtime contents and caller cadence still require Claude's evidence review of the operator's paired clips.
- **[Inferred]** `RouteFYuvProbe.mod` SHA-256 is `e9bf4e75e6748054dd6339b35362a2ab855d22a9b813b9d89f9ca7a13aa178aa`; rebuilt private `MLV2.TAR` SHA-256 is `890950ef92f999b6f193eccf93435059d05838698d6221dd3888e39e6e37b25c`. Build gates, HANDOFF §6 gates, `wave56.py`, and `trace_rt_t14_selector.py` passed; full results are in `WAVE121_REPORT.md`.
- **[Inferred]** Execution-order deviation: the three requested read-only agent audits were launched after an initial probe build rather than immediately. Their findings were reconciled against the instruction stream; the probe row addresses match the unchanged `r7` base and `0x34` stride. I then reran the final build, bundle pinning, and full gate suite. No camera/runtime result is claimed. No camera, service mode, USB, `sudo`, firmware write, `.text` patch, arm, or commit was performed.

### Wave 122 — the ~24 Hz storm trigger one hop above the four `r1=9` callers

**PIPELINE (binding, HANDOFF.md §7a):** Claude does the thinking; Codex does the doing. This section records Codex's firmware disassembly, decompilation, and static sweeps. Experiment design, evidence judgement, and verification stay with Claude.

- **[Proven-from-firmware]** The inspected `av-cam.bin` is the pinned FW 4.04 image (base `0x635c6000`, 18,449,784 bytes, SHA-256 `e1b0f84e8323005a34b43de6dd0083fca712d2c654f0d9716512e0a54631bbe7`). Evidence: `sha256sum`, `stat`, and CFG-based reads.
- **[Inferred]** The ~24 Hz trigger remains unidentified. The four Sequence methods contain the five known row-9 wrapper sites, but `functions.json` has no indexed direct callers for those methods. Pointer loaders at `0x639330f2`, `0x639332da`, and `0x6393337c` compare callback pointers and update/classify state; they do not dispatch `FUN_63949358`. The static pass cannot tell whether a frame tick always occurs or becomes active under shrink. Evidence: CFG spans, `functions.json`, aligned pointer words, and `gotxref.py` slot analysis.
- **[Proven-from-firmware]** `FUN_63949358` contains row-9 calls at `0x63949a1a` and `0x63949bec` and the `[r4+0xd64]` read/call path at `0x6394a06c/0x6394a074`. Its function pointer at `0x6475d9e4` (file `+0x11979e4`) is `0x63949359`; equality in `0x63933058` maps it to ID `0x14`, while the other pointer references update state. Neither path establishes the actual invocation source.
- **[Proven-from-firmware]** No CFG backedge re-enters any of the five row-9 call sites inside their containing functions. For `FUN_63949358`, zero returns from both row-9 wrapper calls exit the method; `0x63941720` also requires the preceding row call to return nonzero. Thus each reached site runs once per method invocation; external re-invocation is unresolved. Evidence: branch targets in all four function CFGs.
- **[Proven-from-firmware]** `FUN_63949358` and `FUN_63941720` read sequence geometry halfwords at `+0x14e/+0x150`. No direct compare to the edited height/sub-height values was found at the enqueue sites; opaque helper behavior remains open. Evidence: `recscan.py fields 0x14e 0x152` and CFG disassembly.
- **[Proven-from-firmware]** The `FUN_6392ff70(0x1a)==0` predicate gates only the manager's two selector-`0x1a` self-calls at `0x6393161c`/`0x6393168c`. It does not gate the row-9 Sequence callers. The manager clears row `+4/+5` at `0x63930876/0x63930878` and sets row `+5` at `0x639318f8`; no nonzero row `+4` writer was established in the bounded GOT-rooted trace.
- **[Proven-from-firmware]** The whole-image `recscan.py fields 0xd64 0xd68` sweep found three immediate `+0xd64` stores: `0x639351c2` stores zero in an `ImageParam`-tagged function, `0x637bf842` targets resolved base `0x646f2410`, and `0x63b8dda4` has an unresolved computed base. `0x63949358` only reads `[seq+0xd64]` at `0x6394a06c`. No nonzero producer tied to the Sequence object was identified.
- **[Inferred]** A tracked effective-offset store scan found no additional resolved-base `+0xd64` store after `add` rebasing. The recognized `memcpy`/`memset` sweep found 48 calls with tracked destination/size ranges covering offset `+0xd64`, but none is rooted at `ret(0x63d2c33e)`; generic argument/unresolved-base copies remain a gap. Evidence: CFG-based `recscan.py` sweeps and `COPY_FNS` inventory.
- **[Inferred]** No shrink-sensitive table/flag fix is supported. Since the periodic source remains unresolved, the stated next-wave fallback is the aligned `0x63777824` return-code `.text` hook candidate; Wave 122 does not design or place it. Evidence: static caller/condition trace and the task's fallback.
- **[Inferred]** The full HANDOFF §6 gate suite plus `wave56.py`, `trace_rt_t14_selector.py`, and static-tool selftests all passed; per-gate results are in `WAVE122_REPORT.md`. No camera, service mode, USB, `sudo`, build, `.mod`, staging, hook, firmware write, or commit was performed. Evidence: captured gate log and worktree review.
- **[Inferred]** This pass cannot establish which indirect dispatcher invokes the Sequence methods, whether its input is a per-frame event, the shrink's effect inside unresolved helpers, the live manager row values, or the runtime value/identity of `[seq+0xd64]`. Evidence: unresolved caller references, unknown-base stores/copies, and static-only scope.

### Wave 123 — pre-build gates block both module builds

**PIPELINE (binding, HANDOFF.md §7a):** Claude does the thinking; Codex does the doing. This section records Codex's read-only firmware disassembly and gate-suite run. Experiment design, evidence judgement, and verification stay with Claude.

- **[Proven-from-firmware]** Track 1 fails as written: the conditional `bl` at `0x63777820` targets `0x6396abc0` and preserves `r7/r8`; the bit-clear path skips it. The all-path preservation condition is false because the code-0 path rewrites `r7` and `r8` at the sites listed in `WAVE123_REPORT.md`. Evidence: `functions.json` CFG spans and Thumb/ARM disassembly of the pinned FW 4.04 image.
- **[Proven-from-firmware]** Track 2 passes: all `r5` paths to `0x63777824` carry 0, 2, or 4, and no branch targets `0x63777826`. Evidence: the `0x63776eb0` CFG and halfword-aligned branch-target scan.
- **[Proven-from-firmware]** Track 3 fails: GOT slot `0x64753be8` points to `0x646965a0`, with loaders at `0x63a8b170` and `0x63a8b4e6`; the wider scan found 62 distinct referenced addresses in the proposed `0x64696500..0x646968ff` window. Its zero bytes, range, separation, and branch-distance checks pass, but it is not unreferenced. Evidence: `gotxref.py`, `picmap.py`, `picxref.py`, the pinned image bytes, and interval arithmetic.
- **[Inferred]** Because Tracks 1 and 3 fail their stated safety requirements, the pipeline stopped before Step 4. No `RouteFYuvProbe` fix, `.mod`, bundle, or Unicorn result was produced. Evidence: Wave 123 command record and the explicit stop rule.
- **[Inferred]** The requested HANDOFF §6 selftests, `wave56.py`, `scripts/trace_rt_t14_selector.py`, `decode_yuv_probe.py`, and static-tool selftests all passed; per-gate results are in `WAVE123_REPORT.md`. Evidence: captured selftest output.
- **[Inferred]** The planned two-clip sequence remains pending until the failed gates are resolved and modules are built. Nothing was armed, no camera was touched, and no firmware or live `.text` was modified. Evidence: this pass's tool activity and read-only scope.
- **[Inferred]** This pass cannot determine the runtime exit-path distribution or whether `[seq+0xd64]` is stale; those remain camera-run questions for Claude's evidence review after the static blockers are addressed. Evidence: no hook build, arm, or camera capture occurred.

### Wave 123b — cleared-window confirm gate stops before build

**PIPELINE (binding, HANDOFF.md §7a):** Claude does the thinking; Codex does
the doing. This section records Codex's read-only firmware checks and gate
execution. Experiment design, evidence judgement, and verification stay with
Claude.

- **[Proven-from-firmware]** Track 1 fails its any-reference rule. `gotxref.scan` found function `0x63a873ec`, loader `0x63a87436`, slot `0x6475410c`, whose image value `0x646961a0` lies in the proposed `0x64695f00..0x646962ff` range. The same scan found loader `0x63a87426`, slot `0x6475cd2c`, value `0x646963a0` in the `RouteFYuvProbe` window. Evidence: read-only `gotxref.py` scan of pinned FW 4.04.
- **[Proven-from-firmware]** The proposed 0x400-byte range is zero in the static image and within `0x64045400..0x64696c00`. The nearest PIC base reported below it, `0x64695310`, has one byte read and one byte write at offset zero; its extent does not span into the proposed range. Evidence: image-byte check and `picxref.py base 0x64695310`.
- **[Inferred]** Existing `picmap.json` lists zero PIC targets in the candidate and probe windows, but a fresh full `picmap.scan` did not complete. That result is not counted as a fresh PIC-map pass. Evidence: Track 1 command record.
- **[Proven-from-firmware]** Track 2 passes: code-2 and code-4 paths bypass the listed code-0 `r7`/`r8` rewrites, and the conditional logger call preserves `r6`/`r7` and leaves `r8` untouched. Evidence: `functions.json` CFG spans and static instruction review of the pinned image.
- **[Inferred]** Because Track 1 fails, neither `.mod` was built. The pre-existing `RouteFYuvProbe.mod` is 8,284 bytes with SHA-256 `e9bf4e75e6748054dd6339b35362a2ab855d22a9b813b9d89f9ca7a13aa178aa`; the pre-existing 409,600-byte `MLV2.TAR` has SHA-256 `890950ef92f999b6f193eccf93435059d05838698d6221dd3888e39e6e37b25c`. Its existing probe member byte-matches the existing standalone module. No new module hashes or refreshed bundle digest were produced. Evidence: read-only file/archive hashes and member comparison.
- **[Inferred]** The full HANDOFF §6 suite plus `wave56.py` and `scripts/trace_rt_t14_selector.py` passed 17/17 commands. Per-command counts and logs are in `WAVE123B_REPORT.md` and `/tmp/wave123b_gate_suite/`. Evidence: captured selftest output.
- **[Inferred]** Unicorn verification was not run because there was no new module to exercise. The requested two clips remain pending: Clip 1 stock plus hook (ON hook while `0x641ef4f4 == 2`, then probe; OFF probe, hook); Clip 2 shrink plus hook (ON hook, shrink, probe; OFF probe, shrink, hook). Evidence: the stop rule and absence of a build.
- **[Inferred]** Nothing was armed; no camera, service mode, USB, or `sudo` was used; no firmware or live `.text` was modified; and no commit was made. This pass cannot show runtime exit-path distribution, `[seq+0xd64]` freshness, map-error behavior, or recording-time hook behavior. Evidence: read-only static work and offline selftests.

### Wave 123c — callback reachability remains unproved; Option A blocked

**PIPELINE (binding, HANDOFF.md §7a):** Claude does the thinking; Codex does the doing. This section records Codex's firmware disassembly and static sweeps. Experiment design, evidence judgement, and verification stay with Claude.

- **[Proven-from-firmware]** Track 1 finds that `0x63a873ec` fills `0x646963a0` with `0xde` and `0x646961a0` with zero for `0x200` bytes each. The callback pointer is registered beside `" test"`/`"Test"` records, but its Movie/Menu exclusion is not established; an indirect method may access the buffers beyond those fills. Evidence: `WAVE123C_REPORT.md`, `gotxref.py`, `recscan.py`, and CFG disassembly.
- **[Inferred]** `OPTION_A: BLOCKED` because the callback's Movie/Menu unreachability or init-only status is unproved. `PRECEDING: CLEAR`: the nearest observed GOT/PIC extents end before the window, whose 1,024 static image bytes are zero. Evidence: Track 1–2 in `WAVE123C_REPORT.md`.
- **[Inferred]** The full HANDOFF §6 suite plus `wave56.py`, `scripts/trace_rt_t14_selector.py`, the YUV decoder, and static-tool selftests passed 22/22 commands. Each result is in `WAVE123C_REPORT.md`; raw output is in `/tmp/wave123c_gate_suite/`.
- **[Inferred]** No build followed the blocked gate: the `RouteFYuvProbe` fix and decoder changes were not made, no `WallB1GateTrace.mod` or refreshed `MLV2.TAR` was produced, and no Unicorn verification ran. The next brief should use the specified Option B constrained scan over `0x64695000..0x64695eff` with a preceding-symbol extent audit. Evidence: the STOP criterion and command record.
- **[Inferred]** The requested two-clip sequence remains pending a safe build: Clip 1 stock plus hook; Clip 2 shrink plus hook; ON hook while `0x641ef4f4 == 2`, shrink, probe; OFF probe, shrink, hook. Nothing was armed, no camera/service-mode/USB/`sudo` operation occurred, no firmware or live `.text` was modified, and no commit was made. Evidence: this pass's tool activity and offline-only scope.

### Wave 123d — Option B has no cold 0x400 window

**PIPELINE (binding, HANDOFF.md §7a):** Claude does the thinking; Codex does the doing. This section records Codex's read-only scans and disassembly. Experiment design, evidence judgement, and verification stay with Claude.

- **[Proven-from-firmware]** Full `gotxref.scan` found 364 loader rows from 65 slots pointing into `0x64695000..0x64695eff`; the largest pointer-free gap is 0x17f bytes, too short for the required 0x400. Full `picxref` found 171 concrete access rows across 18 bases and nine unresolved register-indexed accesses; the bounded bases end at `0x64695313`. Evidence: `WAVE123D_REPORT.md`, `gotxref.py`, `picxref.py`, and `picmap.py` full scans.
- **[Proven-from-firmware]** `recscan.py` confirms `memcpy` destination `0x64694fd5..0x646951bc`, overlapping the first aligned candidate. GOT-rooted disassembly of `0x636bb510` also finds a copy from `0x646953e8` through `0x646954e6`, writes into `0x646954e8..0x64695517`, copies/fills through `0x646957c7`, copies or zero-fills at `0x64695948`, copies into `0x64695a14`, and zero-fills at `0x64695b14`. These destinations invalidate the sparse shifted candidates. Evidence: `WAVE123D_REPORT.md`, `recscan.py copies`, GOT slots, and instructions in `0x636bb510`.
- **[Inferred]** No candidate is marked CLEAR or recommended. The least-dense shifted window, `0x64695520..0x6469591f`, still contains three GOT targets, copy writes, and unresolved indexed PIC references. The far-window lead `0x64653e00..0x646794ff` lacks the required preceding-object and full writer/access audits. Evidence: the ranked candidate table and Track 3 audit limits in `WAVE123D_REPORT.md`.
- **[Inferred]** The HANDOFF §6 suite, `wave56.py`, `scripts/trace_rt_t14_selector.py`, and the added decoder/static-tool selftests passed 22/22 commands; individual results are in `WAVE123D_REPORT.md`. No gate failed.
- **[Inferred]** Nothing was built or armed; no camera was touched; no service mode, USB, or `sudo` was used; and no firmware, live memory, or `.text` was written. Only the requested report and trace documentation were written. No `waveNN.py`, `FINDINGS.md` section, or commit was added. Evidence: this pass's commands and worktree review.

### Wave 124 — trimmed Wall B1 gate trace built offline

**PIPELINE (binding, HANDOFF.md §7a):** Claude does the thinking, Codex does the doing. Disassembly, decompilation, helper C, builds and hash pinning are Codex's work; experiment design, evidence judgement and verification stay with Claude. This rule applies to this trace.

- **[Proven-from-firmware]** Track 1a returned clear for 0x64695f00..0x6469617f: the full GOT census found no value in the 0x280-byte window; picmap/picxref found no PIC target/envelope into it; all 640 bytes are zero. The 0x646961a0 slot value is above the window. Evidence: Track 1a gotxref.py, picmap.py, picxref.py and image-byte scan.
- **[Proven-from-firmware]** Track 1b found no memcpy/memset/byte-fill destination reaching the window. The 0x636bb510 copy at 0x64695c10..0x64695c27 ends below it; 0x63bfe8dc's copy ends at 0x646951bc; the 0x63a873ec fills start at 0x646961a0 and 0x646963a0. Evidence: Track 1b recscan.py copy/fill census and writer review.
- **[Inferred]** RouteFYuvProbe source now reuses one /dev/mem fd and a 64-page cache, emits all 29 mid-REC words, and reports map status for required dumps. MIDREC_SOURCE_ADDRESSES[0..28] is unchanged. Evidence: route_f_yuv_probe_mod/route_f_yuv_probe.c, builder source checks and scripts/decode_yuv_probe.py selftest.
- **[Inferred]** Initial probe source-contract checks failed during refactoring; the builder now explicitly checks the one-fd/page-cache, complete-word logger, required-dump and map-status behavior. A separate unchanged stack gate then failed at 2,536 total frame bytes; moving scratch to static data brought it to 64/520, without weakening that gate. Evidence: initial/final probe build output and final builder source/stack checks.
- **[Inferred]** WallB1GateTrace source uses the exact 0x280 layout and an emitted 260-byte Thumb-2 trampoline at 0x64696060. The OFF path restores 0xb0044628 before two 50-ms drains, full trampoline readback, slack scan, record dump and zeroing. It is MUTUALLY EXCLUSIVE with RouteFStage3B1b, VcdPatch2304 and RouteFStage3B2, and DISJOINT from RouteFYuvProbe. Evidence: wall_b1_gate_trace_mod source and final builder gates.
- **[Inferred]** Both module builds passed their final offline gates. The probe stack gate passed at 64-byte maximum frame / 520-byte checked total after scratch buffers moved to static writable data; the original stack gate was not weakened. The Wall B trampoline is 260/288 bytes and its tail branch decodes to 0x63777828. Evidence: final build outputs.
- **[Inferred]** Unicorn verification passed for r5={0,2,4,99}, bucket/latch/ring operation, the stock epilogue effects and return address; 12 back-to-back LDREX/STREX calls; latch saturation and ring wrap; and OFF byte-exact restore/readback/drain/slack/zero lifecycle. Evidence: wall_b1_gate_trace_mod/verify_wall_b1_gate_trace.py --selftest. This is emulation, not camera verification.
- **[Inferred]** Final HANDOFF §6 suite results: wave40 47/47; wave45 26/26; wave47 16/16; wave48 34/34; wave49 37/37; wave50 33/33; wave51 22/22; wave52 29/29; wave53 15/15; wave54 35/35; wave55 21/21; wave56 35/35; rt_table 37/37; diff_dump PASS with 37/37 rt_table structural checks; extract_result 6/6; m3og zero failed. Added gates: trace_rt_t14_selector 66/66, decoder PASS, picmap PASS, picxref PASS, gotxref PASS, recscan 15/15. Initial wave40/45 calls lacked FW and wave48 skipped its firmware-dependent portion; reruns with FW set passed. Evidence: final selftest outputs recorded in WAVE124_REPORT.md.
- **[Inferred]** Final module pins: RouteFYuvProbe.mod 9,388 bytes, SHA-256 2eeb59c4124dd279eafa1827f7221ca98b69172f91f6a9109950ee9dace026d6; WallB1GateTrace.mod 4,404 bytes, SHA-256 dd3e3f6636122b4ef3b9e6185e68f6d77f047934d9147585199628a0373355c1. Refreshed MLV2.TAR is 409,600 bytes, SHA-256 b84b34cdbbff1a41c19b46bdf51ec02938e59c3706885c45f8d7ef5b5f4d8323; both module members byte-match their standalone files. Evidence: sha256sum, stat and archive member comparison.
- **[Inferred]** Pending two-clip operator sequence: Clip 1 stock + hook + probe; ON hook while 0x641ef4f4 equals 2, then probe; OFF probe then hook. Clip 2 same boot, hook → 28-target shrink → probe; OFF probe → shrink → hook. The sequence was not run.
- **[Inferred]** Nothing was armed, no camera was touched, no service mode, USB, or sudo was used, no firmware or live .text was written, and no commit was made. This pass cannot establish live dump mapping success, runtime call distribution, stale-handle status, or shrink behavior; those require camera evidence and Claude's review. Evidence: offline-only build and emulation record.
- **[Inferred]** Full details, gates, hashes and limits are in WAVE124_REPORT.md. Evidence: this report.

### Wave 125a — read-only wrapper, caller, and state-writer audit

**PIPELINE (binding, HANDOFF.md §7a):** Claude does the thinking; Codex does the doing. This entry records Codex's firmware disassembly and mechanical cross-reference results. Experiment design, evidence judgement, and verification stay with Claude.

- **[Proven-from-firmware]** `0x638e616c` begins at aligned file offset `0x32016c` with `push.w {r4-r8,sb,sl,fp,lr}` (`2d e9 f0 4f`); entry `LR/r0/r1/r2` are live before it. A Thumb `B.W` to `0x64696060` is in range (`+0x00cafef0` from `site+4`), and the full anchored CFG scan found no direct branch or aligned image word targeting `site+2`/the entry's interior. Evidence: `functions.json`, all-function CFG scan, and image-word scan.
- **[Proven-from-firmware]** There is a second wrapper at `0x638e6214` that directly calls `FUN_63930bc4`; a caller passes dynamic `r1=uxtb(r6)`. Table rows 9 and 37 for `r0=1` select `0x14` and `0x15`, so that route can bypass `0x638e616c` if the runtime byte is 9 or 37. The two manager self-calls use `r0=0x1a`. Evidence: wrapper/caller CFGs, GOT/PIC scans, and aligned table words.
- **[Proven-from-firmware]** Four of the five specified `r1=9` sites pass `r0=1` and select `0x14`; the fifth passes dynamic `r0=r6`. The two `0x63949358` sites both select `0x14` and follow successful row-`0x18` calls. None of their guards reads the audited selector, invalidation, cursor, or geometry fields. Evidence: four caller CFG spans and `0x638e616c` wrapper disassembly.
- **[Proven-from-firmware]** `FUN_6377839c` can write lookup ID `-1` to `0x641f0830` on a lookup miss and has a second explicit `-1` write on the profile0-change/invalidation path. Writers to `0x64653a24` are init, teardown, and status-derived byte stores. The stores to `0x641f097c/0988` are byte cursor reset/advance/wrap writes in profile rows, with no 2048-specific check. Evidence: `picmap.py`, `picxref.py`, `gotxref.py`, `recscan.py`, and CFG disassembly.
- **[Inferred]** Static code does not establish which writer ran in the Wave 124 shrink clip or whether `selector1=-1` / cursor 1 is cause or symptom; no direct data/table fix was identified. A trace at `0x638e616c` would miss the possible `0x638e6214` bypass, so whether the Wave 125b trace should be broadened or retargeted remains Claude's experiment-design decision. Evidence: static-only coverage and no runtime trace in this pass.
- **[Inferred]** HANDOFF §6 plus Wave 56 and all requested decoder/static-tool checks passed: wave40 47/47; wave45 26/26; wave47 16/16; wave48 34/34; wave49 37/37; wave50 33/33; wave51 22/22; wave52 29/29; wave53 15/15; wave54 35/35; wave55 21/21; wave56 35/35; `rt_table` 37/37; `diff_dump` PASS with 37/37 structural checks; `extract_result` 6/6; `m3og` zero failed; selector trace 66/66; decoder PASS; `picmap`, `picxref`, `gotxref` PASS; `recscan` 15 checks PASS. One unsupported selector `--selftest` invocation exited 2; the correct `selftest` subcommand passed 66/66. Evidence: captured selftest outputs.
- **[Inferred]** Nothing was built or armed, the camera was not touched, no service mode/USB/`sudo`/firmware write occurred, and no commit was made. Details and evidence bounds: [WAVE125A_REPORT.md](WAVE125A_REPORT.md).

### Wave 125b — Wall B1 funnel trace build, Unicorn, and offline repack

**PIPELINE (binding, HANDOFF.md §7a):** [Inferred] Claude does the thinking, Codex does the doing. Disassembly, decompilation, helper C, builds, and hash pinning are Codex work; experiment design, evidence judgement, and verification stay with Claude. [Inferred] This entry records Codex's requested mechanical outputs for Claude's review.

- **[Proven-from-firmware]** Builder verified the stock hook word 0x4ff0e92d at 0x63930bc4 and the specified firmware identity. Wave 125a records the wrapper stack/register invariant and caller LR evidence.
- **[Inferred]** The 304 B trampoline uses the approved 4-entry latch fallback. Hook B.W is 0x922cf165 (0x63930bc4 → 0x64696020); tail B.W is 0x9548f69a (0x64696134 → 0x63930bc8).
- **[Inferred]** Unicorn covered both wrapper shapes, selectors 0x14/0x15/0x1a/0x05, guarded self-calls, register/stack preservation, fast filtering, counters, latch/ring, samples, and ON/OFF lifecycle. It is emulation only.
- **[Inferred]** Module: 4,524 B, SHA-256 f0a032a917ac188d995a43efbf7decc2fcd68c5d98742b99582bac9f430f716c; MLV2.TAR: 419,840 B, SHA-256 fa29d8a9060964f3168fb1a5e1abacc624d9e0688bf373cf905739d535d8643e; libJit.so: 17,116 B, SHA-256 af626e935e0e018435ee39b4b974770b87804da37593b49da6d1c3934b4c1e28. Bundle members and pins passed offline comparison.
- **[Inferred]** All HANDOFF §6 gates, wave56, selector trace, YUV decoder, funnel Unicorn, and requested static-tool selftests passed; per-gate counts and the FW-guard reruns are in WAVE125B_REPORT.md.
- **[Inferred]** Nothing was armed or touched on the camera; no USB/service mode/sudo/--go/firmware write/commit occurred. Static and emulated work cannot establish camera runtime behavior. No waveNN.py or FINDINGS.md section was added.
- **[Inferred]** Full artifact hashes, gate outcomes, and evidence bounds: [WAVE125B_REPORT.md](WAVE125B_REPORT.md).

### Wave 126a — runtime caller, reopen gate, and reset-path static audit

**PIPELINE (binding, HANDOFF.md §7a):** Claude does the thinking; Codex does the doing. This entry records Codex's disassembly and mechanical cross-references. Experiment design, evidence judgement, and verification stay with Claude.

- **[Proven-from-firmware]** The caller LRs identify one ordinary Sequence_MovieSplit route: FUN_639475f8 calls FUN_63d44168 at 0x63947f16; its inner BL at 0x63d441aa passes selector 0x14 with LR 0x63d441af. A nonzero return causes a tail-call selector 0x15 with the preserved LR 0x63947f1b. Evidence: functions.json CFG spans and bytes at the two call sites.
- **[Inferred]** The funnel logs show 478 selector-0x14/0x15 pairs in stock and 460 under shrink. Thus these are recurring traffic in both clips, not shrink-only callers; the static route does not establish exact frame cadence. Evidence: both Wave 125b wall_b1_funnel_trace.log captures and WAVE126A_REPORT.md.
- **[Proven-from-firmware]** The direct FUN_6392fd6c gate returns zero for 0x14/0x15 and skips the direct FUN_6393018c call. The later open/skip gate reads row +5 at outer manager rows 0x64347564/0x64347598: nonzero skips list/open; zero permits list processing. Open success sets that row +5 to 1; handler cleanup clears it to 0. These rows are separate from state 0x64653a78; FUN_6377850c copies state to byte 0x641f0a55 of another profile record. Evidence: CFG/PIC resolution at 0x63930c5a..c66, 0x63930de4..dec, 0x639318f8, 0x63930878, 0x63778520, and 0x6377964c.
- **[Proven-from-firmware]** Outer manager-row +5 !=0 takes the immediate skip; +5==0 reaches the +0x20 list pointer and further list-item checks before open. State and sel1 do not feed this branch. **[Inferred]** RouteFYuvProbe OFF snapshots show +5=1 for both event rows in both clips, consistent with skip, but are not aligned to individual funnel calls. Evidence: CFG at 0x63930de4..0x63930dec, decoded probe logs, and call-index limitations.
- **[Proven-from-firmware]** Successful open clears only the selected state through FUN_6377650c; it does not clear selector1. Conditional teardown FUN_63776c18 clears the selected state byte and 0x64653a24, and writes selector1=-1 for profile 1. FUN_6377839c is a second selector/state invalidation route; initialization also starts both states at zero and selectors at -1. Evidence: CFG, picxref, gotxref, and recscan results in WAVE126A_REPORT.md.
- **[Proven-from-firmware]** APL0 calls FUN_63777a34 then FUN_63776eb0; status, handle, callback, state<=1, invalidation, and candidate-size checks govern advancement and port preparation. Cursor 0→1 is ordinary increment. The audited guards do not compare the requested shrink geometry constants. Evidence: APL0 caller CFGs and recscan/PIC cross-references.
- **[Inferred]** Static code lists paired-reset candidates but cannot assign the writer before call 0x90 or after 0xa5/0xa6 from the provided tuples: guarded teardown, or FUN_6377839c's profile-0 update path when invalidation is set. Successful open alone clears state but not selector1. No direct fix was identified; a synchronized runtime observation would be needed, with Wave 126b experiment design left to Claude. Evidence: static writer census and missing per-writer runtime records.
- **[Inferred]** HANDOFF §6 gates plus Wave 56, selector trace, decoder, and static-tool selftests all passed; individual results are recorded in WAVE126A_REPORT.md. Nothing was built or armed, no camera/service mode/USB/sudo/--go/firmware write occurred, and no commit was made; no waveNN.py or FINDINGS.md section was added. Evidence: this pass's command outputs and worktree review.

### Wave 126b — Wall B1 teardown trace build, Unicorn, and offline repack

**PIPELINE (binding, HANDOFF.md §7a):** [Inferred] Claude does the thinking, Codex does the doing. Disassembly, decompilation, helper C, builds, and hash pinning are Codex work; experiment design, evidence judgement, and verification stay with Claude. This entry records Codex's requested mechanical outputs for Claude's review.

- **[Proven-from-firmware]** Builder verified the target firmware hash, stock word `0x41f0e92d` at `0x6393018c`, decoded `push.w {r4,r5,r6,r7,r8,lr}`, and confirmed all `0x280` bytes of `0x64695f00..0x6469617f` are zero. Evidence: `wall_b1_teardown_trace_mod/build_wall_b1_teardown_trace.py` firmware gates.
- **[Inferred]** Hook B.W is `0x9748f165` (`0x6393018c` → `0x64696020`); the tail B.W is `0x9020f69a` at `0x6469614c` → `0x63930190`. The trampoline is 320 B and leaves exactly 0x20 B slack. Evidence: final builder branch decode and trampoline-size/slack gates.
- **[Inferred]** The 4,624 B SMOD v2 module has 4,556 B code, `bss=0`, `flags=0`, `hooks=0`, `on=off=wall_b1_teardown_trace_life`; SHA-256 `f3323bc81a8804e012cf9cb3dd80574ded5cf6571953fad3c01cab74b89b5f48`. The hook's telemetry and caller context, four first-call latches, four-slot rolling ring, and `last_other_sel`/`last_other_lr` passed builder and expanded Unicorn checks. Evidence: final module gate, source, and `verify_wall_b1_teardown_trace.py --selftest`.
- **[Inferred]** Unicorn passed 26 calls (`sel14=11`, `sel15=9`, `other=6`, ring sequence=20), including `0x16`–`0x19` fast-path calls followed by `0x14`/`0x15` captures. Per-call assertions check the `cnt_other` increment, tuple non-interference, both last-other fields, and each following tuple's `caller_ctx` low 16 bits. The run also checked the specified cascaded LRs, register/LR preservation, caller stack arguments, `sp_exit=sp_entry-0x18`, push words, tail target, latch saturation, ring wrap, and full ON/OFF lifecycle. This remains emulation only. Evidence: expanded teardown verifier assertions and final selftest output.
- **[Inferred]** The k40 assembly review caught and corrected a boundary bug that could route `0x16`–`0x18` into tuple telemetry. The expanded fast-path cases pass without changing the 320 B cap or weakening any gate. Evidence: `k40_wave126b_trampoline_fastpath_fix.md`, final assembly, builder output, and Unicorn selftest.
- **[Inferred]** Offline pack contains 27 `.mod` members, all byte-matching component files. `MLV2.TAR` is 419,840 B / SHA-256 `fb3d7c020a0c705a116b8324b1d587a64179003a9d2cb02824eac144686975ec`; `libJit.so` is 17,116 B / SHA-256 `19491ab44dee14848cadff67b6d2ac8488f85da4d5835e775207c42485b0ec6a`. The generated manifest and `run_a7m3_ram_test.py` pins match. Evidence: final repack output, archive-member comparison, manifest and pin comparison.
- **[Inferred]** The four protected modules retain their specified hashes. The 15 commands literally listed in HANDOFF §6 all passed; with separately requested Wave 56 (35/35) and selector trace (66/66), all 17 core gate commands passed. The YUV decoder, teardown Unicorn, builder, and whitespace checks also passed. The optional stack-usage check was skipped because Zig clang emitted no `.su` file. Individual results are in [WAVE126B_REPORT.md](WAVE126B_REPORT.md).
- **[Inferred]** No camera, service mode, USB, `sudo`, `--go`, firmware write, flash, or commit occurred; no `waveNN.py` or `FINDINGS.md` section was added. This work cannot establish camera runtime call distribution or recording behavior. Evidence: this pass's offline command record and Unicorn-only execution.

### Wave 127a — read-only selector teardown and invalidation audit

**PIPELINE (binding, HANDOFF.md §7a):** [Inferred] Claude does the thinking; Codex does the doing. This entry records Codex’s static disassembly and mechanical cross-reference results. Experiment design, evidence judgement, and verification stay with Claude.

- **[Proven-from-firmware]** `FUN_638e62c0` calls `FUN_6393018c` for wrapper row 9 with `r1=0`, `r2` forwarded, and LR `0x638e62f3`; tables map row 9 to `0x14` or `0x15` according to entry `r0`. Table `r0=2` can issue `0x13` then `0x15`; the table-1 `0x14` row has status 2 and is rejected. Evidence: Ghidra disassembly and row dump in [WAVE127A_REPORT.md](WAVE127A_REPORT.md).
- **[Inferred]** The exact outer caller for the stock `0x13→0x15` and later `0x12→0x14` sequence remains unresolved because the clip tuples preserve inner LR/row, not outer LR/table ID. The 399 extra `0x15` calls equal the 399 extra reopens in Clip 2, but no wrapper retries from the handler return and the static paths do not explain the `0x27→0x14` predecessor. Evidence: caller CFGs, table-status rows, and supplied Clip 1/2 captures.
- **[Proven-from-firmware]** `FUN_6393018c` gates on a one-hot selector bit in a mutable 64-bit pair. The pair is initialized to zero, then runtime dependency paths OR and clear bits; it is not built directly from all manager `+5` bytes. The `0x14/0x15` body runs teardown then clears row `+4,+5,+0xc,+0x10` on common cleanup; both skip and teardown return 1 for the logged call shape. Evidence: `0x63d25a84`, `0x6392febc`, `0x6392fbf0`, `0x6392fc88`, `0x6393018c`, and `0x63930412..0x63930882` in [WAVE127A_REPORT.md](WAVE127A_REPORT.md).
- **[Inferred]** The `[1,1]→[0,1]` and selector1 `0x13→-1` transition is compatible with teardown at `0x544e` or invalidation between entries; the ring does not record writer hits or guard results. Static candidate observation sites for Claude are `0x639301c8/0x63930412`, `0x63776db8`, `0x637783fe/0x6377841c`, and wrapper entry `0x638e62c0` (`r0-r3/LR`). No fix is established.
- **[Inferred]** Clip 1’s post-restore drain increased by 34 calls in 50 ms; Clip 2’s drain was stable. This static pass cannot attribute the difference to I-cache latency. Nothing was built, armed, or touched on camera; no commit was made. All 22 requested gates passed, listed individually in [WAVE127A_REPORT.md](WAVE127A_REPORT.md).

### Wave 127b — selector mask trace `r10` latch fix, Unicorn, and offline repack

**PIPELINE (binding, HANDOFF.md §7a):** [Inferred] Claude does the thinking; Codex does the doing. Disassembly, decompilation, helper C, builds, and hash pinning are Codex work; experiment design, evidence judgement, and verification stay with Claude. This entry records Codex's mechanical outputs for Claude's review.

- **[Proven-from-firmware]** The builder matched `av-cam.bin` SHA-256 `e1b0f84e8323005a34b43de6dd0083fca712d2c654f0d9716512e0a54631bbe7`, verified stock word `0xb92eb130` (`30 b1 2e b9`) at `0x639301c8`, and found `0x64695f00..0x6469617f` zero-filled. Evidence: final builder firmware gates.
- **[Inferred]** The `.Lskip` branch now targets `.Lskip_no_latch` immediately before `movs r10, #4`; this makes the latch index reject the skip tuple while the saved-register restore preserves caller `r10`. The 4,764 B module has SHA-256 `05b6190fa8a2c0075b3a19b91e5747c2724f6f84bb358ca4e47696da1af121f7`; the trampoline remains 304 B with 0x30 B slack. Evidence: final assembly, builder, and Unicorn gates.
- **[Inferred]** Unicorn passed 44 total calls with counters `(9,3,9,3)`, four enter tuples latched, and 24 ring records. It explicitly seeded `r10=0,1,2,3` for skips on both selectors `0x14/0x15`, before any enter and again after four enter tuples; the register was preserved, pre-enter slots stayed zero, and post-latch tuples stayed unchanged. ON, both OFF paths, branch exits, register/stack preservation, and tuple checks passed. Evidence: final `verify_wall_b1_mask_trace.py --selftest`.
- **[Inferred]** The private kit repack passed: `MLV2.TAR` 430,080 B / SHA-256 `3e051ce20fb487a7fc045fb09ca737ca8969749ad0729608cebfe092327a9811`; `libJit.so` 17,116 B / SHA-256 `ac7066d2bcc15452a2a5d5dcb707cc6b5f3da11d5aea15105008c4012daf7187`; `manifest.json` SHA-256 `3f42c7b3db7a79bcb57e295c17157feeaf428c4f93eda77424971caa894ab813`; `run_a7m3_ram_test.py` SHA-256 `da0403de6fc369d32f56bafed2c508c50ae6fa0c0cebd2b20c4c0305389b13d4`. The runner pins and manifest entries match; all 28 archive modules byte-match `components/`, and all five protected module hashes are unchanged. Evidence: offline archive, component, manifest, runner-pin, and SHA-256 audits.
- **[Inferred]** All 15 literal HANDOFF §6 gates passed: waves 40/45/47/48/51/52/53/55/49/50/54, `rt_table`, `diff_dump`, `extract_result`, and `m3og`. The added gates passed: `wave56.py` 35/35, `trace_rt_t14_selector.py` 66/66, `decode_yuv_probe.py`, and the module Unicorn selftest. Builder stack-usage reporting was skipped because Zig emitted no `.su` file. Exact counts and command results are in [WAVE127B_REPORT.md](WAVE127B_REPORT.md).
- **[Inferred]** The offline work cannot show live hook reachability, camera selector/mask traffic, runtime cache behavior, real drain timing/quiescence, runtime safety, or recording behavior; the bounded 100 ms stable-call drain is only a quiet-count heuristic. No camera, service mode, USB, `sudo`, `--go`, firmware write, flash, or commit occurred; no `waveNN.py` or `FINDINGS.md` section was added. Evidence: offline command record, trampoline increment order, OFF source, and modeled verifier.
- **[Inferred]** Full gate results, fixed hashes, the intermediate stale-call-count assertion, and evidence limits are recorded in [WAVE127B_REPORT.md](WAVE127B_REPORT.md).

### Wave 127b (Camera) & Wave 128a — `WallB1MaskTrace` 2-clip capture (`0x639301c8`) + static wrapper/parent audit (`0x638e62c0`)

- **[Live-camera]** Two-clip session (`camera_logs/20261216_164651` Clip 1 Stock, `camera_logs/20261216_164746` Clip 2 Shrink, same cold boot): bounded OFF drain passed on both clips (`drain_polls=2`, `drain_first == drain_final`, `drain_ok=PASS`, `status=PASS stock_restored`); `RouteFYuvProbe` passed (`slot136_calls=286`, `diagnostics: []`).
- **[Live-camera]** Clip 1 Stock logged `total_calls=1` (`cnt_14_skip=0, cnt_14_enter=0, cnt_15_skip=0, cnt_15_enter=0`) despite `manager_row_14/15[+5] == 1` mid-REC and at OFF. Clip 2 Shrink logged `total_calls=5130` (`0x140a = 641*8 + 2`), **`cnt_14_enter=641`, `cnt_15_enter=641`, `cnt_14_skip=0`, `cnt_15_skip=0`**, `saved_lr=0x638e62f3`, `packed_meta=0x00150000`/`0x00140000` (`r0=0, r6=0`), and **`[0x640dc0f0]=0x00000000`, `[0x640dc0f4]=0x00000000`**; `0x15` entered with `state=0x00020101` (`sel1=0x13`) and `0x14` followed `+4` calls later with `state=0x00020001` (`sel1=0xffffffff`), with `p0_p1` advancing 1:1 from `0x0002` to `0x0283` (`641` reopens).
- **[Proven-from-firmware]** Static audit ([WAVE128A_REPORT.md](WAVE128A_REPORT.md)): (1) `FUN_6393018c` has only `r4 > 0x2a` and `row[+5] == 0` early exits before `0x639301c8`; (2) `FUN_638e5fe8` (`0x638e5ffa: subs r2, #1` -> `0x1001`) routes `r0 = 0` and `r0 = 1` both to `0x646bc698` (row `9 = 01/0x14`), not `0x646bd1d8` (`r0 = 0x1001`), so `FUN_63d44104` emits both `0x15` and `0x14`; (3) `0x638e62c0` (`2d e9 f8 43`, `mod4=0`, zero interior branches) has 39 direct callers with only `FUN_63d44026` (`0x63d440c0`, via `FUN_63d44104`) and `0x638e634e` (`r1=0x1d`) able to reach row `9`; (4) `FUN_63d44026` (`push.w {r4-r8, lr}` = `0x18 B`, LR at `[sp_entry+0x14]`) and `FUN_63d44104` (`push {r4-r6, lr}` = `0x10 B`, outer LR at `[sp_entry+0x24]` for pass 1 and `[sp_entry+0x14]` on tail pass 2) contain zero `sub sp` instructions. No build, flash, or commit occurred.

### Wave 128b — Wall B1 wrapper trace fixes, Unicorn, and offline repack

**PIPELINE (binding, HANDOFF.md §7a):** [Inferred] Claude does the thinking; Codex does the doing. Disassembly, decompilation, helper C, builds, and hash pinning are Codex work; experiment design, evidence judgement, and verification stay with Claude. This entry records Codex's mechanical work for Claude's review.

- **[Proven-from-firmware]** The builder matched `av-cam.bin` SHA-256 `e1b0f84e8323005a34b43de6dd0083fca712d2c654f0d9716512e0a54631bbe7`, verified stock hook bytes `2d e9 f8 43` at `0x638e62c0`, and found `0x64695f00..0x6469617f` zero-filled. Evidence: final builder firmware gates.
- **[Inferred]** The tuple bounds use separate unsigned checks, and packed `r0` now occupies bits 16–28 before `r1` and `r2` are inserted. Header words 2–5 are the requested active `r1=9` counters, `r1=0x1d` counter, and reserved word; active counts use one shared increment path. Evidence: final trampoline/C sources and builder source contract.
- **[Inferred]** The final trampoline is 336 B (`0x150`), with the required 16 B zero slack, 125 Thumb instructions, six literals, no calls, and C4 tail. Its one tuple is constructed in `r0-r7` and conditionally written with two `stmia.w` stores; it does not use the requested temporary-stack `ldmia` shape. The module is 5,128 B, SHA-256 `88faaeccab311b2e3aff7b319c3f9e7ff012bffa310d7dd3284cebab87f1a0c9`. Evidence: final builder output and Unicorn tuple/stack checks.
- **[Inferred]** Unicorn passed equal indices `(1,1)`, `(2,2)`, `(3,3)`; all 40 packed-input cases; inactive and `r0=0x1001` rejections; invalid state and `p0<3` rejections; four-call burst capture and fifth-call saturation; helper frame cases; register/stack/push/tail preservation; and ON, clean OFF, and timeout OFF lifecycles. Evidence: `verify_wall_b1_wrapper_trace.py --selftest`.
- **[Inferred]** The private-kit repack passed with 29 archive modules matching `components/`, manifest and runner pins matching, and all six protected module hashes unchanged. `MLV2.TAR` is 430,080 B / SHA-256 `da7d3043816ab1633b476c1f6de381c61c19dee64293317dfb1cd3c3cf20cdd5`; `libJit.so` is 17,116 B / SHA-256 `f30b83cd725e5678809910b7b54dcadb1196106f3c232ae67f8bca1478fc217d`. Evidence: repacker output and offline archive/component/manifest/pin audit.
- **[Inferred]** All 15 HANDOFF §6 gates and the four added gates passed: Wave 56 35/35; selector trace 66/66; decoder PASS; wrapper Unicorn PASS. Individual §6 counts and artifact hashes are in [WAVE128B_REPORT.md](WAVE128B_REPORT.md). The builder's stack-usage report was skipped because Zig clang emitted no `.su` file.
- **[Inferred]** This offline work cannot establish live hook execution, camera traffic, actual drain timing/quiescence, or recording behavior. No camera, service mode, USB, `sudo`, `--go`, firmware write, flash, or commit occurred; no wave script or FINDINGS entry was added. Evidence: command record and Unicorn-only execution.

### Wave 128b (Camera) — `WallB1WrapperTrace` 2-clip capture (`0x638e62c0`) & static `0x64688ab8` / `0x639383a4` trace

- **[Live-camera]** Two-clip cold-boot Movie 4K 24p 100M session (`camera_logs/20261216_191043` Clip 1 Stock, `camera_logs/20261216_191147` Clip 2 Shrink, exact ON/OFF sequence confirmed in `mod_loader.log`): `WallB1WrapperTrace` passed `drain_polls=2`, `drain_ok=PASS`, `trampoline_readback=PASS`, `unused_slack=PASS`, `status=PASS stock_restored` on both clips; `RouteFYuvProbe` passed (`slot136_calls=334` Clip 1, `slot136_calls=310` Clip 2, `diagnostics=[]`, `status=PASS hook_stock scratch_zero`); `WallB1Shrink2048MinusH1` restored stock cleanly.
- **[Live-camera]** Clip 1 Stock logged `total_calls=0x00003f00` (`16,128`), `cnt_r1_9_active_t01=0`, `cnt_r1_9_active_t2=0`, `cnt_r1_1d=0`, `active9_latched=0`, `burst_latched=0`. Clip 2 Shrink logged `total_calls=0x00007315` (`29,461`), `cnt_r1_9_active_t01=0x00000205` (`517`), `cnt_r1_9_active_t2=0x00000205` (`517`), `active9_latched=4`, `burst_latched=4`, with **every** captured `active_r1_9` and `burst_calls` tuple firing exclusively from **`FUN_63935c38`** via `FUN_63d44104` at **`0x63935dd6` (`sp24=0x63935ddb`)** and **`0x63935de4` (`sp14=0x63935de9`)**. Crucially, `active_r1_9[0]` (`0x50c3`) caught `state=0x00020202` (`[2, 2]`) at `p0_p1=0x00030003` before teardown wiped it; see [OPENGATE_HANDOFF_REPLY68.md](OPENGATE_HANDOFF_REPLY68.md).
- **[Proven-from-firmware]** Inside `FUN_63935c38`, `0x63935db4` calls `FUN_639383b4()` to test and clear `byte[0x64688ab8]` (`0x639383bc + 0xd506fc`), gating `0x63935dd6` / `0x63935de4`. **`0x639383a4`** (`02 4b 01 22`, LE `0x22014b02`, `mod4=0`, zero interior branches, zero stored pointers) is the sole `0x64688ab8 = 1` setter in `av-cam.bin`, with **only three direct `BL` callers**: (1) **`0x63939648`** (`job_RCV_dataset_main: RC_ERR:0x%02x rcct_DistCorrectionV error!`, iff `0x63a34cd4` returns `7`); (2) **`0x63958adc`** (`FUN_63958a18` / `Sequence_Movie: SPC_ERR:0x%02x SpicaApiExpandParam error!`, nonzero `0x63a430ac`); and (3) **`0x63958c9e`** (`FUN_63958a18` / `Sequence_Movie: SPC_ERR:0x%02x SpicaApiExecute error!`, nonzero `0x63a4310c`, which calls parameter check `0x63a4371c`). Proposed Wave 129 `WallB1ErrTrace.mod` at `0x639383a4` in [OPENGATE_HANDOFF_REPLY68.md](OPENGATE_HANDOFF_REPLY68.md).

### Wave 129 (Camera) — `WallB1ErrTrace` 2-clip capture (`0x639383a4`) & `SpicaApi*` / `RCV` analysis

- **[Live-camera]** Two-clip cold-boot Movie 4K 24p 100M session (`camera_logs/20261217_113102` Clip 1 Stock, `camera_logs/20261217_113159` Clip 2 Shrink, exact ON/OFF sequence verified in `mod_loader.log`): `WallB1ErrTrace` passed `drain_polls=2`, `drain_ok=PASS`, `trampoline_readback=PASS`, `unused_slack=PASS`, `status=PASS stock_restored` on both clips; `RouteFYuvProbe` passed (`slot136_calls=310` Clip 1, `slot136_calls=286` Clip 2, `status=PASS hook_stock scratch_zero`); `WallB1Shrink2048MinusH1` restored stock cleanly.
- **[Live-camera]** Clip 1 Stock logged `total_calls=0`. Clip 2 Shrink logged `total_calls=0x00000396` (`918`): **`cnt_rcv=2`** (`0x6393964d`), **`cnt_spica_exp=457`** (`0x63958ae1`), **`cnt_spica_exec=459`** (`0x63958ca3`), `cnt_other=0`. `first4_latch` caught Frame-1 onset (`state=0x00020202`, `p0_p1=0x00030003`): `idx=0,2` `job_RCV_dataset_main` (`r5=7`, datasets `6` and `9`) and `idx=1,3` `SpicaApiExecute` (`dims=0x0f000800` `3840x2048`, `ctx=0x07c00800` `1984x2048`), with `SpicaApiExpandParam` passing on Frame 1 (`cnt_spica_exp=0`) before falling into `457` paired `(ExpandParam, Execute)` failures (`p0_p1` climbing `0x0003 -> 0x01cc`); see [OPENGATE_HANDOFF_REPLY69.md](OPENGATE_HANDOFF_REPLY69.md).
- **[Proven-from-firmware]** `0x63a45850` (`mod4=0`, `7f b5 0e 4c` = LE `0x4c0eb57f`, zero interior branches, zero stored pointers) is called at every `SpicaApi*` exit (`0x63a43092`, `0x63a430f8`, `0x63a43166`) with `r2 = SPC_ERR` and `r3 = Spica handle`; proposed Wave 130a static `RCV`/`Spica` audit + Wave 130b `WallB1SpicaRetTrace.mod` at `0x63a45850` in [OPENGATE_HANDOFF_REPLY69.md](OPENGATE_HANDOFF_REPLY69.md).

### Wave 130 (Static + Camera) — `WallB1SpicaRetTrace` 2-clip capture (`0x63a45850`) & `SPC_ERR = 4` queue lockup

- **[Build/Gates]** Codex built & Unicorn-verified `WallB1SpicaRetTrace.mod` (`5,248 B`, `sha256=a417831cc09a9686d7443e43deaf61c43ec304b7d21d0347d9b6a324e2fb32ca`, `312` B trampoline + `40` B slack in `0x64695f00..0x6469617f`) and repacked `MLV2.TAR` (`450,560 B`, `sha256=60552024f8bb87509d3976dba7a8bb37181b39ae02edd4c4cd87315e4cd8499f`); all 19 offline gates passed (`TOTAL FAILED: 0`) with all 8 protected `.mod` hashes intact.
- **[Live-camera]** Two-clip cold-boot Movie 4K 24p 100M session (`camera_logs/20261217_121640` Clip 1 Stock, `camera_logs/20261217_121800` Clip 2 Shrink, exact ON/OFF order verified in `mod_loader.log`): `WallB1SpicaRetTrace` passed `drain_polls=3`, `drain_ok=PASS`, `trampoline_readback=PASS`, `unused_slack=PASS`, `status=PASS stock_restored` on both clips; `121800/route_f_yuv_probe.log` captured Clip 1 (`slot136_calls=0x136`) and Clip 2 (`slot136_calls=0x14e`, `status=PASS hook_stock scratch_zero`); `WallB1Shrink2048MinusH1` restored stock cleanly.
- **[Live-camera]** Clip 1 Stock logged `total_calls=0x0000110a` (`4,362`) with zero errors (`cnt_err_set_tane=cnt_err_expand=cnt_err_exec=cnt_err_other=0`). Clip 2 Shrink logged `total_calls=0x00001183` (`4,483`), `cnt_err_set_tane=0`, **`cnt_err_expand=0x000001eb` (`491`)**, **`cnt_err_exec=0x000001ed` (`493`)**, `cnt_err_other=0x000001ed` (`493`, `SpicaApiOpen` `0x63a4359d` info tag `0x04010211`): calls `0x0004..0x0017` queued Frame-1 jobs with `r2=0`, then `idx=2,3` (`calls 0x0018, 0x001b`, `state=0x00020202`, `p0_p1=0x00030003`) returned **`SPC_ERR = 4`** (`0x63a4316b`), and all `491` post-teardown `(ExpandParam, Execute)` cycles returned **`SPC_ERR = 4`** (`SPC_ERR = 3, 5, 6` never fired).
- **[Proven-from-firmware]** `0x63a43294` reserves 2-slot queues `r4+4` (ExpandParam) and `r4+0x20` (Execute), returning `4` (`0x63a432de`) when both slots are occupied; `SpicaApiClose` (`0x63a42f78` → `0x63a433a0` → `0x63a45350`) resets HW and disables channels (`0x63d76a0a`, `0x63d765c8`) without calling queue-clear `0x63a43270` (called only in destructor `0x63a43334`), explaining why wedged Frame-1 jobs force `SPC_ERR = 4` across all `491` reopens. Meanwhile `0x63946890..0x63946920` runs `0x63d43eba` (`job_RCV_dataset_main(6/9)`, failing `0x63a34e08` `[r6]->+0x14 == 0 → 7`) right before `0x63958a18` (`Spica`), and `0x63a4546c` special-cases `1984×2160` (`0x3c00, 0x117`) vs `1984×2048` (`0x1f00, 0x200`); submitted Wave 131 options in [OPENGATE_HANDOFF_REPLY70.md](OPENGATE_HANDOFF_REPLY70.md).

### Wave 131a (Static) — APL0 Isolation, `0xf3817014` `0x200` Width/Height Check, & RCV 2-Slot Ring Stall

- **[Proven-from-firmware]** Whole-binary scan of `av-cam.bin` (`18,449,784 B`) confirms all 8 `WallB1Apl2048` `.rodata` cells (`0x63e052cc/2d4/6f4/6fc`, `0x63e4c180/218`, `0x63e4c228/2c0`) are **strictly APL0-internal** (zero `u32` data pointers; PC-rel readers are solely `0x63779004` via `0x6396c158`, and `0x63779078`/`0x63779180`/`0x6377919c` via `0x63777728`/`4e`/`6c` inside `0x63776eb0`); neither `Sequence_Movie`, `RCV`, nor `Spica` reads any of them (`0x63b52ae8` is inside Thumb-2 instruction `0x63b52ae4`).
- **[Proven-from-firmware]** `0x63a44f68` maps Spica HW MMIO sub-block `[r4, #0x30]` to `0xf3817000` (ch0) / `0xf3917000` (ch1) alongside `[r4, #0x2c] = 0xf3810000` / `0xf3910000`. In `0x63a4546c..0x63a454ea`, only `(0x7c0, 0x870)` (`1984×2160` → `(0x3c00, 0x117)`) and `(0x840, 0x870)` (`2112×2160` → `(0x3c00, 0x129)`) rewrite the tile geometry so `[MMIO+0x14][29:16]` stays strictly `< 0x200` (9 bits); `1984×2048` hits fallback `0x63a454c2`, writing `(0x1f00, 0x200)` (`height_field = 0x200`), which truncates to `0` if `0xf3817014[24:16]` is 9 bits wide in hardware.
- **[Proven-from-firmware]** `rcct_DistCorrectionV(6/9)` (`0x63a34e08` `[r6]->+0x14(sl)`) dispatches to `0x63d731db` (wrapped by `0x63d736eb` in vtables `0x646bf110`/`0x646bf168`/`0x646bf1c8`), which indexes a 2-slot descriptor ring (`[r4, #0x84] = 2` from `0x63a36f14`) and returns `0` (`r5 = 7` at `0x63a34e1e`) when `0x63d74d6a` (`[desc + 0x174]`) is nonzero—confirming Frame 1–2 `RCV` jobs also failed to complete via `0x63a374bc` before Frame 3 arrived (`state=[2,2]`, `p0_p1=0x00030003`).
- **[Proven-from-firmware]** `0x63d7649a` pops one lowest-seq callback per ISR; `0x63a452e4` (`08 b5 04 46` = LE `0x4604b508`, `mod4=0`, sole caller `0x63a43436`) is cleanly hookable vs `0x63a4342c` (`f8 b5 00 f1` splits 4-byte `add.w`). In `WallB1SpicaRetTrace`, `word5[7:0]` is `spica_mgr+0x08` (`slot0` lock), while `word5[31:8]` sampled `0x64391090+0x94/a8/a9` (12 B below Spica object `0x6439109c`). Paused before building any `.mod` and submitted Wave 131b options in [OPENGATE_HANDOFF_REPLY71.md](OPENGATE_HANDOFF_REPLY71.md).

### Wave 131b (Static + Camera) — `WallB1Spica2048Fix` (`(0x2000, 0x1f0)`) 2-clip session

- **[Build/Gates]** Codex built & Unicorn-verified Path 1A `WallB1Spica2048Fix.mod` (`2,600 B`, `sha256=4663e302853e7e7ff5cce2a98a3c21955bd38d38727771d8dde4ea1fa6aa50f5`, 5 aligned `mod4=0` writes on PA `0x03a45000`, zero scratch) and repacked `MLV2.TAR` (`450,560 B`, `sha256=e9c9488d08c7cda920c1616f556aa9c56f8a6b28799e95348df1777a242fef14`, `35` members); all 20 offline gates/checks (`TOTAL FAILED: 0`) and all 9 protected `.mod` hashes verified intact.
- **[Live-camera]** Two-clip cold-boot Movie 4K 24p 100M session (`camera_logs/20261217_131357` Clip 1, `camera_logs/20261217_131501` Clip 1 + Clip 2, exact ON/OFF order verified in `mod_loader.log`): `WallB1Spica2048Fix` (`precheck=PASS all_stock`, `armed=PASS`, `precheck_hook_raw=0xd10b6f07`, `status=PASS stock_restored`), `WallB1ErrTrace` (`drain_ok=PASS`, `status=PASS stock_restored`), `WallB1Shrink2048MinusH1` (`status=PASS stock_restored`), and `131501/route_f_yuv_probe.log` (`slot136_calls=0x11e` Clip 1, `slot136_calls=0x106` Clip 2, `status=PASS hook_stock scratch_zero`) all completed cleanly.
- **[Live-camera]** Clip 1 Stock logged `total_calls=0` in `wall_b1_err_trace.log`. Clip 2 Shrink (`WallB1Spica2048Fix` `(0x2000, 0x1f0)` co-armed) still stalled identically (`total_calls=0x00000363`, `cnt_rcv=2`, `cnt_spica_exp=0x1b0`, `cnt_spica_exec=0x1b1`, `first4_latch` at `state=0x00020202`, `p0_p1=0x00030003`), falsifying `0xf3817014` `0x200` height-field truncation as the sole Frame-1 blocker; submitted Wave 132 options (`0x63a452e4` `WallB1SpicaIsrTrace` vs Wave 132a RCV/APL0-linkage audit) in [OPENGATE_HANDOFF_REPLY72.md](OPENGATE_HANDOFF_REPLY72.md).

### Wave 132a (Static) — RCV MMIO, `Sequence_Movie` pipeline & `0x63a45340` Spica ISR hook audit

- **[Static]** Mapped RC/RCV HW MMIO (`0xf2801140/44/4c` in `0x63a38f08`, `0xf280404c/4158` in `0x63a38d68`, `0xf3480000`/`0xf3580000` in `0x63a2ce14`) vs. Spica (`0xf3810000`/`0xf3910000`), sharing crossbar/OTF `0xf2802000`/`0xf2802004` (`0x639d9668`, `0x63a45098`), plus RCV IRQ handlers (`0x63a429f0..0x63a42e48` → `0x63a374bc`/`0x63a377a8` → `0x63a40e8c` → `0x63a42e5c` → `0x63a331c4`).
- **[Static]** Audited `Sequence_Movie` (`0x63945ad0..0x639469da`, Cases `4`/`5`: `0x638e616c(1,0x14)` & `0x6392f698` DMM → `0x63d43eba`/`0x63939178` `job_RCV_dataset_main(6/9)` → `0x63958a18` `Spica` → `0x63958ef4` → `0x63957a10` `APL0`): both `RCV` and `Spica` already consume `[seq+0x14e/0x150]` (`1984 x 2048` from patched movie rows via `0x63d41680`), with no unpatched `2160` source and `CalcRegisterRc` (`0x63a3b656`) `0x205` confirmed as the descriptor-count cap, triggering the Wave 132b branch.
- **[Static]** Verified `0x63a45340` inside `0x63a452e4` (`mod4=0`, raw `28 46 38 bd` = LE `0xbd384628`, `mov r0, r5; pop {r3, r4, r5, pc}`): sits strictly after MMIO `[r3, #0x10]` read + `[r3, #0x14]` ACK and `0x63a44bac`/`0x63a45758`/`0x63a45098`/`0x63d76a0a` (with `r4` preserved, `0` branches on `0x63a45342`, `0` binary pointers targeting `0x63a45340..0x63a45343`, `B.W` disp `+0x00c50cdc` = `12.32 MiB`); documented full `WallB1SpicaIsrTrace.mod` spec in [OPENGATE_HANDOFF_REPLY73.md](OPENGATE_HANDOFF_REPLY73.md).

## Wave 132b — Two-Clip Spica ISR Trace (`WallB1SpicaIsrTrace.mod`) & Root-Cause Narrowing (2026-12-17)

- **[Build & Gate Audit]** Built `WallB1SpicaIsrTrace.mod` (`5,400 B`, `sha256=a426073bad2fdce699de4cd5bbc370a0692559dec4a9bf4b87245a59157fbaac`) hooking `0x63a45340` in `0x64695f00..0x6469617f` (`320 B` trampoline at `0x64696020` + `0x20 B` slack, bounded 3-equal-read `50 ms` drain loop, `SKIPPED_DRAIN_FAIL`). All 17 `HANDOFF §6` offline gates, `decode_yuv_probe.py --selftest`, `verify_wall_b1_spica_2048_fix.py --selftest`, `verify_wall_b1_spica_isr_trace.py --selftest`, and `git diff --check` passed.
- **[MLV2 Loader Discovery]** Initial camera menu lacked `"Route F YUV Trace"` because `core.bin` (`10,684 B`) in `MLV2.TAR` hard-caps loaded `.mod` files during `/tmp_bt/mods` `getdents64` scanning at **16** (`0..15`, via `cmp r3, #0xf; bhi #0x1732` at `0x169c..0x16a0` and `0x174e..0x1750`); with 33 `.mod`s packed, `RouteFYuvProbe.mod` sorted past index 16. Trimming `MLV2.TAR` to `<= 16` active `.mod`s restored all four modules cleanly (`0ceed000` `WallB1SpicaIsrTrace`, `08b1e000` `WallB1Spica2048Fix`, `04018000` `WallB1Shrink2048MinusH1`, `0ceef000` `RouteFYuvProbe`).
- **[Camera Session `20261217_212225` (Clip 1) & `20261217_212339` (Clip 2)]**
  - **Lifecycle:** Both clips passed every safety check (`WallB1SpicaIsrTrace` `drain_polls=2`, `drain_first == drain_final`: `0x820` in Clip 1, `0x308` in Clip 2, `trampoline_readback=PASS`, `unused_slack=PASS`, `header_magic=PASS`, `drain_ok=PASS`, `status=PASS stock_restored`; `WallB1Spica2048Fix` patched `6ff8f5b3/6f00f5b2/5100f44f/10f0f240/d10b6f07` and restored stock `6f04f5b3/6f07f5b2/5170f44f/1029f240/d1226f07`; `WallB1Shrink2048MinusH1` 28 targets armed/restored stock; `RouteFYuvProbe` `slot136_calls=382` Clip 1 / `334` Clip 2, `diagnostics=[]`, `status=PASS hook_stock scratch_zero`).
  - **Clip 1 (Stock + `WallB1Spica2048Fix`, flowing):** `total_calls=0x820` (`2,080`), `cnt_ch0_ok=0x410` (`1,040`), `cnt_ch1_ok=0x410` (`1,040`), `cnt_ch0_err=0`, `cnt_ch1_err=0`. Both Ch0 (`0xf3810000`, `[4c/50] = 5/3`) and Ch1 (`0xf3910001`, `[4c/50] = 6/4`) fired two IRQs per frame in exact 1:1 lockstep (`0x00001101` first, then `0x00000010` during REC / `0x00010010` at end). Probe `midrec_snapshot`: `state=[2, 2]`, `sel=[0, 0x13]`, `p0/p1=0x00000002 / 0x80000002`, `active_bank step=0x0001fe00`.
  - **Clip 2 (`WallB1Shrink2048MinusH1` + `WallB1Spica2048Fix`, stalled):** `total_calls=0x308` (`776`), **`cnt_ch0_ok=0x14` (`20`)**, **`cnt_ch1_ok=0x2f4` (`756`)**, `cnt_ch0_err=0`, `cnt_ch1_err=0`. `first4_latch` (`calls 0..3`, pre-3840x2048) matched Clip 1 (`0x1101` + `0x0010` on Ch0/Ch1). Once `3840x2048` engaged: (1) **zero `0x0010`/`0x10010` completion IRQs ever fired on either Ch0 or Ch1**; (2) **Ch0 (`0xf3810000`) froze completely after 20 IRQs** (0 more IRQs even after `Shrink` OFF); (3) **Ch1 (`0xf3910001`) continued firing `0x00001101` (`756` total, all `0x304..0x307` in `rolling_ring`)** without `0x0010`. Probe `midrec_snapshot`: `state=[0, 0]`, `sel1=0xffffffff`, `p0/p1=0x00000031 / 0x80000031` mid-REC climbing to `0x80000249` (`585`) at OFF, `active_bank step=0x0001e000`, `manager_row_14/15` `byte05=1`, `manager_row_1a` `word0c=0`.
- **[Static Follow-Up on `0x1101` vs `0x0010` & Ch0 vs Ch1]**
  - Disassembly of `0x63a4342c` + `0x63a436e8` + `0x63a4388a` + `0x63d76844` + `0x63a44844` shows each Spica channel owns **two** independent 2-slot HW queues: **`[r4 + 0x04]` (`SpicaApiExpandParam`**, calling `0x63d76844` → `0x63a44844` → `0x639da608` SA coefficient expansion, popped by **`tst r5, #0x1000` (`0x1101`)** at `0x63a434ce`), and **`[r4 + 0x20]` (`SpicaApiExecute`**, calling `0x63a453a4` + `0x63d769cc` pixel/DMA kick, popped + clearing `[r4+0xa8]`/`[r4+0xa9]` ONLY on **`tst r5, #0x00010010` (`0x0010`/`0x10010`)** at `0x63a43486`).
  - Therefore Clip 2 proves: (1) `SpicaApiExecute` DMA (`0x0010`/`0x10010`) **never completed once on either Ch0 or Ch1** at `3840x2048` despite `(0x2000, 0x1f0)` in `0xf3817014`/`0xf3917014` and zero `-1` HW error IRQs (`0x63a44bac`); (2) `Ch1` kept executing `ExpandParam` (`0x1101`) while `Ch0` remained permanently orphaned/wedged on both `[r4+0x04]` and `[r4+0x20]` (matching Wave 130b `rolling_ring` where `0x00000003` failed both `ExpandParam` and `Execute` with `SPC_ERR = 4`); (3) **RCV ISR entry (`0x63a374bc`, `mod4=0`, raw LE `0x3080f8d0`, `ldr.w r3, [r0, #0x80]`)** sits directly behind all 9 RCV ISR handlers (`0x63a429f0`/`a44`/`a98` via `0x646c2930/40/50`) and invokes `0x63a37370` for descriptor-ring completion checks. See [OPENGATE_HANDOFF_REPLY74.md](OPENGATE_HANDOFF_REPLY74.md).

### Wave 133a (Static) — RCV Height/Crossbar Setup, Upstream `2160` Census, Frame-1 `state == 0` Overrides, & `0x63a374dc` Hook Audit

- **[Proven-from-firmware]** **Check 1 (RCV HW & `job_RCV_dataset_main(6/9)`):**
  - `0x63a3b35c` (`CalcRegisterRc`) and `0x63a3fcd0` (`0` direct `BL` callers each; vtable-dispatched) enforce `[r4+0x108] + [r4+0x10c] <= 0x80` descriptors, `<= 0x205` loop iterations, `[r4+0x30..0x36] <= 0xfff` (`0x63a3a8f4`), and unit-vtable bounds (`0x63a3acd0` / `0x63a3ada4` / `0x63a3aa88`), with no `2048` height restriction.
  - Inside `0x63939178` (`job_RCV_dataset_main`), `0x639391d6` selects `0x280`/`0x1e0` from `0x63e673a8` for datasets `6`/`7` only when `[r6,#0x30]==1` (`0x6393926a`), and `0x639395ba..0x639395fe` checks total strip area `>= w * h (*2)`. `0x63d44224` (`cmp r0, #0x438 -> 6 vs 7`) only sets `[r4+0x834]` in `Sequence_MovieSplit` (`0x639483e4`/`0x63948452`), whereas `Sequence_Movie` Case 4/5 explicitly passes `6` (`0x63946894`/`0x639468f0`) and `[sb+0xc]` (`0x63946826`). Wave 129 Clip 2 Frame 1 already passed all `0x63939178` geometry checks and failed solely at `0x63939632 -> 0x63d76414 -> 0x63a34cd4` (`0x63a34e08 -> 7`) due to `[desc+0x174] != 0`.
- **[Proven-from-firmware]** **Check 2 (Crossbar `0xf2802004` & `Sequence_Movie` `2160` census):**
  - Crossbar MMIO `0xf2802000 + (port<<4)` is configured by `0x639d9e00..0x639da640`, polled by APL0 (`0x63776370`: `& 3`), and logged by Spica (`0x63a45098`, `[r4+0x4c/50]`: `5/3` Ch0, `6/4` Ch1).
  - `Sequence_Movie` (`0x639467e0..0x639469dc`) dispatches `RCV` (`0x63946826`/`0x63d43eba`) → `VFX` (`0x63946854`/`0x63958ef4` → `0x63a4af18`) → `RCV(6)` (`0x639468aa`) → `Spica` (`0x639468ce`/`0x63958a18`) → `APL0` (`0x63946974`/`0x63957a10`) in Case 4 (and `RCV -> Spica -> VFX -> APL0` in Case 5 `0x639468d8..0x63946974`). All stages read `[r4+0x14e/0x150]` / `[r4+0xd6c/0xd6e]`; `#0x870/#0x438/#0x21c/#0x10e` immediate scans across `Sequence_Movie` (`0x63934000..0x63960000`) and `VFX` (`0x63a49000..0x63a4e000`) found `0` hits (`0x63a2c022` in `RCV` is only `0x63a2bfe8 <- 0x63d6fee8`, checking `{0x438,0x2d0,0x1e0}`; `0x63a43bb2` in `Spica` has `0` direct callers). Prior `WallB1Shrink2048` (`H1 = 2048`) already excluded `H1 = 2160`.
- **[Proven-from-firmware]** **Check 3 (Frame-1 `state==0` overrides & Ch0 freeze vs Ch1 `0x1101`):**
  - `0x63779078` (`1` caller `0x63777728` in `0x63776eb0`) overrides selector `0` (`0x21c` at `0x63779132`) / `0x13` (`0x438` at `0x6377916a`) → `0x63d6c8a8` → `0x63a192f8` (`0x63e3e1b4[1..2] = 0xf3854000/0xf3954000` `+0x2c`); `0x637778ec` (`0x637779a8`) writes `0x438` → `0x63773d0c` (`0xf38500a4/0xf39500a4`). **Already falsified in Wave 116b** ([OPENGATE_HANDOFF_REPLY48.md](OPENGATE_HANDOFF_REPLY48.md)): `WallB1TextImm.mod` patched all three (`0x21c->0x200`, `0x438->0x400`, live `0x641f07e4=0x0400`) co-armed with `WallB1Shrink2048MinusH1` and stalled identically.
  - Exact `FUN_6393018c` `tbh [pc, r4, lsl #1]` table (`0x639301e2`): `0x10/0x11 -> 0x63930588` (`SpicaApiClose` `0x63a42f78 -> 0x63a45350`, clearing `[MMIO+0x14]=0x111111` without clearing `[r4+4]`/`[r4+0x20]`), `0x14/0x15 -> 0x63930412` (`0x63776c18`). After `SpicaApiClose` fails to drain Frame-1/2 jobs, `Ch0` (`0x00000003`) stays wedged with `SPC_ERR=4` across both `[r4+4]` (`ExpandParam`, 491× in Wave 130b) and `[r4+0x20]` (`Execute`), blocking further `0x1101` kicks, whereas `Ch1` (`0x10000003`) keeps `[r4+4]` unlocked and fires `0x1101` IRQs (`756` in Wave 132b) while `[r4+0x20]` remains wedged.
- **[Proven-from-firmware]** **Check 4 (`WallB1RcvIsrTrace` pre-flight — upgraded to `0x63a374d8`):**
  - `0x63a374d8` (`mod4=0`, raw `00 f0 5d 81` = LE `0x815df000`, single 4-byte `beq.w #0x63a37796`, `B.W` disp `+0x00c5eb44` = `12.37 MiB` to `0x64696020`): zero interior branches in `0x63a374bc..0x63a374df` (`0x63a374a0/a6 -> 0x63a374b0`; all 9 external `BL`s target `0x63a374bc`), zero stored pointers in `0x63a374b0..0x63a374ef` except `0x646bf118`/`0x646bf2f0 -> 0x63a374bd`.
  - `0x63a374cc` (`ldr.w r5, [r0, r3, lsl #2]`) loads `r5` before `0x63a37370`, and `0x63a37370` (`bl` at `0x63a374d2`) performs all RCV MMIO status reads (`0x63d742fe`/`0x63d742ee` `[r0,#0x18]`) and ACKs (`0x63d74326`/`0x63d7430e`) and updates `[r4+0x11c/11d]` **strictly before** `0x63a374d8` (`cmp r0, #0` at `0x63a374d6`), capturing both `r0==0` partial/single-pipe IRQs and `r0!=0` completions. `0x63d74d82` is `adds r0, #8`, so `[r5+0x13c]` = status alongside `[r5+0x174]` (`0x63d74d6a`), `[r4+0x88]`/`[r4+0x20]`/`[r4+0x8c]`/`[r4+0x118]`/`[r4+0x11c..0x11f]`. Gate passes cleanly to Wave 133b (`WallB1RcvIsrTrace.mod` at `0x63a374d8`, `first4_latch` gated on `p0 >= 3`); see [OPENGATE_HANDOFF_REPLY75.md](OPENGATE_HANDOFF_REPLY75.md) and [briefs/k44_wave133b_rcv_isr_trace_build.md](briefs/k44_wave133b_rcv_isr_trace_build.md).


