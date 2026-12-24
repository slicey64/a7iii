# Task: make the Step 0 camera session safe to run. Priority order matters.

**The operator is at the camera in roughly 25 minutes.** Do the items in order.
Item 1 is a correctness risk that will cost them a run; items 2 and 3 are
usability; item 4 is verification. If you only finish item 1, that is a good
outcome — commit nothing, report what you did, and stop cleanly.

Still read-only. No writes, no hook, no camera, no commit.

## 1. URGENT — `tail_post` is 6 KB under the result cap

`RESULT_CAP` in `helper/m3og.c` is `900u * 1024u` = 921,600 bytes. Your own
`STEP0_COVERAGE.md` reports `tail_post`'s canned result at **915,593 bytes**.
That is **6,007 bytes of margin, 0.65%**.

The canned simulator does not model everything the camera appends to the result
— the camera log tail, the directory listing from `dump_dir("/tmp_network", 0)`,
and the verdict lines. On the camera this will very likely cross the cap and
truncate, which is exactly the failure that has twice cost this project a run
and forced `extract_result.py` salvage.

Fix it: **split `tail_post`** into two or more ranges, each with real headroom.
Aim for no range whose canned result exceeds ~60% of `RESULT_CAP`, so the
camera's extra output cannot push it over. `tail_pre` at 670,573 bytes (72.8% of
the cap) should be split on the same rule. Re-pin every hash you change and keep
the combined coverage of `0x6481b300`..`0x648c5ffc` exact — state the new table
and prove the union is unchanged.

Say what the worst-case camera overhead actually is if you can measure it from
an existing dump's result file under `windows/camera_private/`; if you cannot,
say so and use the 60% rule.

## 2. Wire the read-only steps into `linux/vtotal_bias_stage2.sh`

Levels 78-82 are reachable only by calling `m3og.py` directly with the venv
python. Every other step is driven through the wrapper, which also runs
`verify()` — the wave40/wave45 gate check — before touching the camera. As
things stand the new steps skip that check and the operator has to use a
different command shape for one block of the session.

Add flags in the wrapper's existing style, e.g. `--tail-pre`, `--liro-shm`,
`--liro-code`, `--tail-post` (plus whatever item 1's split produces), and
`--sweep` passing through `--start`, `--size`, `--needle`. Route them with
`verify()` like the rest. Read the wrapper's own usage header and keep its
documentation habit — the header is the `usage()` output.

## 3. Add a named range for the context object

Verified today and gated in `scripts/trace_rt_t14_selector.py` (42/42):

- Five sibling accessors at `0x637b48f8 + k*0x28` read five table bases from
  one object: `[r0+0x10]` stride `0x30`, **`[r0+0x14]` stride `0x78` = rt_t14**,
  `[r0+0x18]` stride `0x34` = rt_t18/rt_t40, `[r0+0x1c]` stride `0x12`,
  `[r0+0x20]` stride 8.
- The accessor is slot 6 of two 13-entry vtables, `0x646bb248` and `0x646bb398`.
- bionz-x's "Context `0x641fec38`" records the rt_t18 base stored at its `+0x18`,
  which matches our slot-7 sibling exactly. The object is `0x641fec38`, and it
  is all zeros in the image, so runtime-populated.

Add a read-only range covering **`0x641fec38`..`0x641fece8`** — 176 bytes,
immediately below the existing `rt_t18` range. One read then shows all five
table bases and the bound at `+0x4` together.

The prediction to print, so the operator can read the answer off the terminal:
**`+0x14` should hold `0x64200000` and `+0x18` should hold `0x641fece8`.** If
both hold, the accessor is tied to `rt_t14` and the two slot-6 vtable entries
become a confirmed hook point. Print the decoded fields, not just raw bytes.

This supersedes the 4 MiB sweep for this particular question. Keep the sweep;
it is general and we will want it again.

## 4. Verify the session will actually work end to end

- `extract_result.py --selftest` and `diff_dump.py --selftest` must still pass
  with the new ranges present. If a new range breaks either, fix the tool and
  say what you changed.
- Consider whether the LIRO tail ranges belong in `diff_dump.py`'s `VOLATILE`
  list. If that RAM is in use, every session-to-session diff will be noisy —
  but the whole point of reading it is to see whether it changes, so do **not**
  mark it volatile without saying why. State the reasoning either way.
- Dry-run the full read-only sequence and paste what the operator will see.

## Dead ends already gated — do not re-walk

`rt_t18`/`rt_t40` non-causal; the four receiver V-total `add.w` sites;
`0x1296`/3734 as a VTOTAL; `avc_row4` `0x63e341ea` and `create_ch_23976`
`0x63e38a92`; the Thumb-pointer searches for the eleven functions listed in
earlier briefs; the accessor-entry and writer-prologue trampoline windows (both
disqualified by in-window targets).

Note §6b of `HANDOFF.md` before reading any zero: R14, R15, and the tool table
(`gotxref.py` finds loaders not dispatchers; `vdispatch.py` takes a slot
*offset*, not an address — I got that wrong today; `ptrtrack.py` must not be
cited).

## Output

Append to `research/deep_analysis/STEP0_COVERAGE.md`: the new range table with
hashes, the wrapper flags, the context range with its printed prediction, and
the end-to-end dry run. Label claims [Proven-from-firmware] or [Inferred]. Run
the §6 suite plus `gotxref` and `vdispatch` and report each. No gates, no wave
file, no commit.
