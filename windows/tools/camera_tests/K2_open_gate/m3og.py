"""A7 III (ILCE-7M3, firmware 4.04) kit 2 (m3kit2_v14): open-gate tests, and a debug dump.

v14 (2026-11-28), after the v13 run (a7m3_map FINDINGS M3-F065): tests 14 and 15 stood still like 12 and 13, with the
link generator at the same line and column, so the drive table is not the cause. The decoded status prints show the
image stage is not short of lines either: in test 11 and in tests 12 to 15 the image generator's line is the link
generator's line + 3378. The link and receiver generators are restarted while the sensor's frame is still arriving, 155
lines before its end; the image stage finishes the frame and then misses its own start. In stock the frame is over
before that restart. Every test since test 3 writes the sensor's block registers as 0 / 21 / 27 with a first row of 327,
which puts 327 rows between the scan start and the window (stock: 45; no stock mode: more than 163). v14 adds
test16 = test 12 with first row 329 and the block registers left stock (1 row before the window), and test17 = test 12
with first row 281 and the stock rule's values 2 / 19 / 25 (117 rows; the window ends at the stock last row).

v13 (2026-11-27), after the v12 run (a7m3_map FINDINGS M3-F060): with the memory ports at 3529 lines the faults the log
showed for every frame are gone, and a new one appears. The first frame passes every stage; in the second the front
end's image generator does not start, its link generator stands at line 156, and the output keeps sending the stored
frame: the picture stands still. 156 = 64 (the link line where the image stage starts) + 92 (the rows added), which
reads as the image stage ending the first frame 92 lines short. The front end's drive table is the one front-end table
tests 12 and 13 left at the stock height (crops of 3392 lines, an output size of 3437). v13 adds test14 = test 12 plus
that table's twelve heights raised by 92 (the words of test 10), and test15 = test 12 plus ten of them (the two
inner-window heights stay stock).

v12 (2026-11-27), after the v11 run (a7m3_map FINDINGS M3-F058): test 11 recorded the same frame as test 9, so the line
period was not the cause; the time budget is withdrawn. The dump's copy of the camera's own log worked, and the log
names the cause. With a test applied the firmware logs, every frame, "Ofmt_Mwrap::Deactivate() status wait failed",
"Lost CAMOUT_V .. sgc2[hq:0x05f7 vq:0x0d6a]" and "S-Ele Refresh"; its status print shows the front end's output-format
generator resting at line 3437. That is the line count of the front end's three frame-memory port entries (two write
ports, one read port), which tests 9 to 11 left stock. v12 adds test12 = test 11 plus those three entries at 3529
lines, and test13 = test 9 plus the same (the stock line period).

v11 (2026-11-27), after the v10 run (a7m3_map FINDINGS M3-F056): test 9 removed the black bar and the strip, so the
front end's stock frame was their cause. Its frame then ran out of time: the transfer sends one line every 11.6 us and
starts 1.64 ms after the frame start, so 3451 lines fit before the next frame; 3453 arrived and test 9 asked for 3518.
The last 40 rows of the recorded frame were never written. v11 adds test11 = test 9 with the line period shortened
from 836 to 814, so the taller frame ends when the stock one does. Test 10 made things worse and is no longer on the
tester page. The dump's copy of the camera's own log failed in v10 on a header word that changes while the camera
runs; the check is corrected. The copy of the kernel's application log (always empty) is dropped.

v10 (2026-11-27), after the v9 run and a trace of the picture path (a7m3_map FINDINGS M3-F050..F054, PIPELINE.md): tests
7 and 8 recorded test 3's frame again. The trace found a stage no test had written: the front end between the sensor
and the camera core is programmed from its own per-mode register lists, and they still describe the stock frame (3436
lines). v10 adds test9 (test 3 plus those lists: 45 register fields), test10 (test 9 plus the front end's geometry
table), and dfelog (one flag byte: the firmware's own status print for the front end). The dump now copies the camera
core's own log lines out of RAM, which is where that print goes. Tests 9 and 10 set the no-restart bit and the
status print themselves.

v9 (2026-11-27), after the v8 run (a7m3_map FINDINGS M3-F049): test 6 (first row 281) recorded test 3's frame again, so
the first row does not matter. Tests 3 to 6 all deliver the stock head lines plus half the added rows, which equals
(our line-pair count + the stock one) - 10 lines: one new count plus one stock count. The sensor's row-count register
and the timing pair's count were always raised by the same amount, so v9 adds two steps that double one of them:
test7 (pair 815 / 1810) and test8 (3596 sensor rows). Whichever gives a whole frame names the second copy.

v8 (2026-11-27), after the v7 run (a7m3_map FINDINGS M3-F048): test 5 (test 3 + size row) recorded the same frame as
test 3 (picture to row 2136, black to 2155, four strip rows), so the size row does not set the last row. In tests 3,
4 and 5 the valid picture ends at the stock last sensor row: only the rows gained by starting higher arrive. v8 adds
test6 = test 3 with the first row moved up by the whole 92 rows (281 instead of 327), so every row it needs lies above
the stock last row.

v7 (2026-11-27), after the v6 run and two camera clips (a7m3_map FINDINGS M3-F046, M3-F047): test 3 (line count only)
still stutters, so the shortened line period is cleared. In the clips the picture is valid for the stock crop plus
HALF the added rows, then black, then the top of the frame again: the valid data ends at the stock last sensor row.
The register list holds no other window register, so that row is set from something the design left stock. v7 adds
test5 = test3 plus the size row's inner height (ROM row, runtime entry, the two read-out words the firmware derives).

v6 (2026-11-27), after the v5 timing read (a7m3_map FINDINGS M3-F044): the output sync sits 22.49 / 22.50 / 22.54 ms
after the frame start in stock, test 4 and test 2, so it does not follow the picture height. With a test applied the
sequence's two frame counters are one apart, the refresh loop runs about nine times a second, and test 2 showed the
top strip of the picture at the bottom. Tests 2 and 4 change the line count and the line period together. v6
redefines test3 as the step that changes only the line count: +92 rows, V2 1764, line period stock (836) on the
59.94 system. (The 50 system has no room: its stock pair already leaves the minimum blank.)

v5 (2026-11-27), after the v4 run (a7m3_map FINDINGS M3-F043): with the forced restart switched off the camera stays
on and stutters; with the refresh loop off the picture is jittery and dark; the loop's lost-output-sync path did run.
The imaging pipeline stops when USB starts, so a dump holds the time stamps of the last frame before USB. v5 changes
only the dump (it also copies the imaging sequence's state objects) and reports that last frame's timing; the tester
page now takes the dumps with the dial left on movie.

v4 (2026-11-27), after a second tester's run of v3 on a 50-system camera (a7m3_map FINDINGS M3-F042): tests 2, 3 and 4
each showed the open-gate picture for about a second, then the camera restarted itself at the same place as before.
So the picture path works with the matched timing pair, at every height, and the firmware's output-sync refresh loop
still gives up after ten retries. v4 adds the firmware's own two switches for that loop as steps (norestart, nocheck),
and the dump reads the loop's counters and time stamps, so a run with a switch set shows what the loop was doing.

v3 (2026-11-26), after the second run on a tester's camera (a7m3_map FINDINGS M3-F039..F041): v2's test 1 ran with no
fault; v2's test 2 restarted the camera when movie mode started. The restart was the firmware's own forced stop
("S-Ele Refresh ng force exception") after ten refreshes of a lost output sync, and it put the 4.04 bytes back by
itself. Cause as far as the firmware shows it: test 2 made the front-end records 624 lines taller but left the
camera-core timing pair of that drive at the stock 3436 lines. v3 moves the timing pair with the records, adds two
smaller heights, and the dump now also copies the camera's application log.

Twenty-two steps, each one service session that loads one small helper library on the camera (helper/m3og.c, design og_m3_v2
of a7m3_map; modding/OG_M3_V2.md there):

  dump      READ-ONLY. Kernel and memory facts, the kernel log and the application log, where av-cam sits in memory
            (checked against the 4.04 file), what every byte of the design holds now (stock / test 1..4), and copies
            of the sensor, front-end and timing tables. Run it first, and straight after any restart.
  test1     WRITES 7 bytes in the camera's RAM: the sensor register list of the 4K 24p/25p full-frame mode reads the
            whole sensor height (4036 rows from row 61) instead of the 16:9 band (3412 rows from row 373). The front end
            is left stock, so the recorded 16:9 picture is the TOP band of the sensor: a shift, not yet a taller picture.
            Ran on a camera with no fault.
  test2     WRITES the sensor window, both front-end records of that mode (heights +624, vertical scaler step 6888) and
            the camera-core timing pair (2030 line pairs; cycle 726, or 696 in the 50 system): the whole 3:2 sensor
            height recorded squeezed into the stock 3840x2160 file (stretch it vertically by 1.185). The line rate is
            15 % (18 %) above stock: the camera may not keep up, in which case it restarts and is stock again.
  test3     v6: the line count alone. 3504 rows, picture 3468 rows (stretch 1.027), timing pair 836 / 1764: the stock
            line period on the 59.94 system (801 on the 50 system, which has no room for more lines at 823).
  test4     The same for a quarter: 3568 rows, picture 3532 rows (stretch 1.046), line rate 2 % (5 %) above stock.
  test5     v7: test 3's bytes plus the size row's inner height (3376 -> 3468) in the ROM row, the runtime entry
            and the two read-out time words: tests whether the size row is what ends the picture early.
  test6     v8: test 3's bytes with the first sensor row at 281 instead of 327 (one byte differs from test 3): tests
            whether the valid picture ends at a fixed sensor row.
  test7     v9: test 3's bytes with the timing pair 815 / 1810 (781 / 1810 on the 50 system) instead of 836 / 1764.
  test8     v9: test 3's bytes with the sensor's row-count register at 1798 (3596 rows) instead of 1752.
  test9     v10: test 3's bytes plus the front end's register lists of the 4K full-frame mode: every line count + 92
            (receiver, link, image, output format, transfer generator, both channels), the two frame totals, and
            the transfer cycle. Also sets the no-restart bit and the status print (norestart and dfelog below).
  test10    v10: test 9's bytes plus the front end's drive table (twelve height words + 92). Withdrawn after its run:
            a brightness step between the two halves of the picture.
  test11    v11: test 9's bytes with the line period of the timing pair and of the front end's transfer generator at
            814 instead of 836 (59.94 system). On the 50 system test 9 already holds that value (801): same bytes.
  test12    v12: test 11's bytes plus the front end's three frame-memory port entries (two write ports, one read
            port) at 3529 lines instead of 3437. The memory behind them holds 4139 lines.
  test13    v12: test 9's bytes plus the same three entries. On the 50 system the same bytes as test 12.
  test14    v13: test 12's bytes plus the twelve height words of the front end's drive table raised by 92 (the
            words of test 10, which still had the stock ports).
  test15    v13: test 12's bytes plus ten of those words: the two inner-window heights (3376) stay stock.
  test16    v14: test 12's bytes with the sensor window at first row 329 (rows 329..3832) and the sensor's block
            registers 0x2c / 0x2e / 0x12 left at the 4K mode's own 4 / 17 / 23. Only on a stock camera.
  test17    v14: test 12's bytes with first row 281 (rows 281..3784) and block registers 2 / 19 / 25. Only on a
            stock camera.
  test18    the receiver V-total bias (code at 0x63b65f48): +320 lines. Confirmation step for open gate.
  test19    10-bit: the image stage's output format in both pipes (dfe_img0 / dfe_img1) from 8 to 10 bit, six bytes:
            clamp 0xfc0a1e68 0xff -> 0x3ff, depth fields 0xfc0a1eac / 0xfc0a1eb4 8 -> 10. Only on a stock camera. Pair
            On its own it only shows whether the ISP change is tolerated: the file stays 8-bit.
  test20    10-bit, full: test 19 plus AVC profile row 4 (0x63e341e4, the 4K row the encoder selects) set to
            profile 122 (High 4:2:2), chroma 2 (4:2:2), depth 1 (10 bit). Nine bytes. Goes on stock or over test19.
            2026-11-28: crashed the camera while recording.
  test21    10-bit, 4:2:0: test 19 plus row 4 as profile 110 (High 10), chroma 4:2:0, depth 10 bit. Eight bytes.
  test22    test 20's three row-4 bytes alone (High 4:2:2 10-bit), the image stage stock. Three bytes.
            2026-11-28: tests 21 and 22 both crashed in libmpr (the create_ch row was missing).
  test23    10-bit control: kit 3's avc10 for 4K 24p 100M, AVC row 4 (+0x25..+0x2a -> 6e 33 01 01 04 06) and the
            create_ch row 0x63e38a94 (-> 01 01 01 03 04 06). Seven bytes. Real 10-bit coding on this camera (C0135).
  test24    gate 4: test 23 plus test 19's six image-stage cells (img output 8 -> 10 bit). Compare with test23.
  putback   WRITES the 4.04 bytes back wherever a test changed them, and clears the switches below. A restart or a
            battery pull does the same.
  norestart WRITES one bit (0x40 of the refresh loop's switch byte): the loop keeps retrying but never forces the
            restart. Run it after a test step; the next dump shows how often the loop retried.
  nocheck   WRITES one bit (0x02 of the same byte): the refresh loop does nothing. Shows whether the picture is good
            when the loop leaves it alone.
  dfelog    v10: WRITES four bits of one flag byte: the firmware's own status print for its front end then writes
            the generators' cycles, counters and states to the camera's log whenever the sensor's drive mode
            changes. The next dump copies that log.

Nothing is written to flash except Sony's own service step: the library itself is written to the service work
partition (/tmp/jiritsu/libJit.so, which is how the camera loads it) and deleted again in the same session. The helper
writes its result to the RAM tmpfs /tmp_network (else /tmp/jiritsu), from where it is read back and deleted.

What one session sends, in order (camera in USB Mass Storage mode):
  1. service-mode switch and login with PMCA-RE's public keys (as kit 1);
  2. READ_HASP; Jiritsu MOUNT 00 00 (creates /tmp/jiritsu and mounts the work partition, kit 1 v2);
  3. known-answer read of DeviceInfo.xml (must equal 4.04, else nothing more);
  4. checks: no libJit.so on the partition (this kit's own one from an aborted run is deleted), no result file left
     (an old one is saved and deleted), no /tmp/jbusy;
  5. SET_FILE_PATH /tmp/jiritsu/libJit.so, SET_FILE2 with the pinned library: the camera writes it and loads it, which
     runs the helper once;
  6. FILE_DELETE2 of the library, and a read that confirms it is gone;
  7. the helper's result is read, saved and deleted;
  8. always: Jiritsu MOUNT 00 01 (unmount, remove /tmp/jiritsu); always the stop request.

Only READ_HASP, Jiritsu MOUNT (two payloads), SET_FILE_PATH (listed paths only), GET_FILE2, SET_FILE2 (only the pinned
library, only onto /tmp/jiritsu/libJit.so, once) and FILE_DELETE2 (only the library and the result files) can leave
the PC; the guard refuses anything else before a byte is sent.

  python -I -B m3og.py --selftest                      simulated camera, every rule and failure path
  python -I -B m3og.py <step> --dry-run                exactly what <step> would send (simulated camera)
  python -I -B m3og.py --list                          which Sony USB devices libusb sees; sends nothing
  python -I -B m3og.py <step> --go --firmware-shown 4.04

Results: windows/camera_private/M3K2_<time>_<step>/ (manifest.json, transcript.jsonl, m3og_result.txt; the dump also
klog.txt, camlog_first.txt, camlog_last.txt and one .bin per memory range).
"""
import argparse
import contextlib
import hashlib
import io
import json
import os
import re
import struct
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "CT1_usb_first_contact"))
import ct1_common as c                 # noqa: E402  guards, session log, pinned PMCA-RE
import ct1_stage2_service as s2        # noqa: E402  connect(), libusb_devices()

# Pipeline: Claude does the thinking; Codex does the doing. Claude owns evidence judgement and verification.

KIT = "m3kit2_v14"
TEST = "M3K2"
EXPECTED_MODEL = "ILCE-7M3"
EXPECTED_FIRMWARE = "4.04"
HELPER = HERE / "helper"
c.PREDICTIONS = HERE / "predictions.json"
KNOWN = json.loads((HERE.parent / "K1_readonly" / "expected_404.json").read_text(encoding="utf-8"))["files"]["/usr/share/pmbp/DeviceInfo.xml"]

# step -> (library, SHA-256, writes?, what it does)
STEPS = {
    "dump": ("libJit_m3og_dump.so", "dcf90920e7341b66ae837046e26094035034b32f7b9f8da24ef1de0143d0c3f7", False,
             "read-only dump: facts, logs, where av-cam is, what the design's bytes hold, the tables, the refresh loop's state, the live YC mode table, the live movie mode info, the live encoder pin parameter table, live sfmc_enc_timing fileformat, the live VTOTAL bias object (vt_bias_obj, deep_analysis Wave 38) and the mode selector byte that decides whether the Path A VTOTAL generator runs at all (mode_sel +6, deep_analysis Wave 45)"),
    "test1": ("libJit_m3og_test1.so", "c8e683f7d4bd04330151d7b081be198499a32173c22a083fa039800284901234", True,
              "TEST 1: the 4K 24p/25p full-frame sensor mode reads the whole sensor height (7 bytes)"),
    "test2": ("libJit_m3og_test2.so", "a9248f9e8f2409626c4f3f6e67d4848403d3ed62d743f50aceb8c4e4e15dc97c", True,
              "TEST 2: sensor + front end + timing: the whole 3:2 height squeezed into the stock 4K file"),
    "test3": ("libJit_m3og_test3.so", "09553497d689ae14eb4802e3aaa890a066f8477979ba9a0f23c9da92ba102380", True,
              "TEST 3: 92 more rows with the stock line period (picture 3468 rows; 59.94 system)"),
    "test4": ("libJit_m3og_test4.so", "9f379dc068f44fcfc7c5262f91e34b2edd8c91971394e108a0c50704793974ec", True,
              "TEST 4: as test 2 for a quarter of the extra height (picture 3532 rows)"),
    "test5": ("libJit_m3og_test5.so", "7146be5a7609b37ca0f4c0aec422a16547d6fdac232c7f4d01fb04ed92e5c0b9", True,
              "TEST 5: test 3 plus the size row (inner height 3468): does the whole taller picture arrive?"),
    "test6": ("libJit_m3og_test6.so", "77556bb9e68a98036d04bf76c2037663369eda416580b9ddefe8ac55e2b141f2", True,
              "TEST 6: test 3 with the first sensor row moved up by all 92 rows (row 281): is the frame whole?"),
    "test7": ("libJit_m3og_test7.so", "6a42297d55acb27351f8e9b6acc9dfa92459f0568914206ecb831d807e3dd7da", True,
              "TEST 7: test 3 with the timing pair's line count raised twice as far (1810): is the frame whole?"),
    "test8": ("libJit_m3og_test8.so", "15d171d7dd4eee59c1fe1c7f805f3836ccad891b8662082538840660b8374701", True,
              "TEST 8: test 3 with the sensor's row count raised twice as far (3596 rows): is the frame whole?"),
    "test9": ("libJit_m3og_test9.so", "35f8b7455658cb6c237a353b2a40cd0c2ce7b074e3cce0df6783db7f1c10ee68", True,
              "TEST 9: test 3 plus the front end's own line counts (45 fields); also sets no-restart and the front-end log"),
    "test10": ("libJit_m3og_test10.so", "da0a44cd5335aae94ef01702e144c99e64b5130df435599ae38bb677f094c0e8", True,
               "TEST 10: test 9 plus the front end's geometry table (12 height words); also sets no-restart and the front-end log"),
    "test11": ("libJit_m3og_test11.so", "b7648e248666ead94259f061f2f90f08a7cd126e60660b6edee01aca8e3c59fc", True,
               "TEST 11: test 9 with the line period 814 so the taller frame ends in time; also sets no-restart and the front-end log"),
    "test12": ("libJit_m3og_test12.so", "66b52f9f8a73493112e09f845137a82916cd61531319024ad62a3bb732c4ea01", True,
               "TEST 12: test 11 plus the front end's three frame-memory ports at 3529 lines; also sets no-restart and the front-end log"),
    "test13": ("libJit_m3og_test13.so", "de923b4966f19506f8031abe195cb0f508d15f62c88aa779d0a26ea67c4677af", True,
               "TEST 13: test 9 plus the same three ports (stock line period); also sets no-restart and the front-end log"),
    "test14": ("libJit_m3og_test14.so", "f34a417a3d9f960dd08ab4c79a7a70136f04395bb761e244be5b64560dee2984", True,
               "TEST 14: test 12 plus the front end's geometry table at the taller height (12 height words); also sets no-restart and the front-end log"),
    "test15": ("libJit_m3og_test15.so", "a5330fd554945ea25343afbc4ad3682f1853f53124688e21c67eccff34a97d99", True,
               "TEST 15: test 12 plus ten of those height words (the two inner heights stay stock); also sets no-restart and the front-end log"),
    "test16": ("libJit_m3og_test16.so", "a301e7cfa1ea8769d9b4404fe58a2a701da1df0403f778bd5bca53021ba36d33", True,
               "TEST 16: test 12 with the sensor window from row 329 and the sensor's block registers left stock; also sets no-restart and the front-end log"),
    "test17": ("libJit_m3og_test17.so", "c6b3b3812f7fe35e9d5e5c9022c232289a1b73218ac2eae6159a711aba253d83", True,
               "TEST 17: test 12 with the sensor window from row 281 and matching block registers; also sets no-restart and the front-end log"),
    "test18": ("libJit_m3og_test18.so", "fbd97387e1db1eb3b07d3e72e1ad5ae085f11e395b77a4ba1aa324e014b5077e", True,
               "TEST 18 (VTOTAL bias): adds +320 lines to the receiver V-total baseline (code at 0x63b65f48/0x63b66126); confirmation step, no capture patch; sets no-restart+front-end log so the patch survives movie re-init"),
    "test19": ("libJit_m3og_test19.so", "b5c4bdf251f88bc751d73ff590921ca682acdb489a34d85d67ac79c9a3bbda95", True,
               "TEST 19 (10-bit): the image stage's output format 8 -> 10 bit in both pipes (6 bytes: clamp 0x1e68 0xff->0x3ff, depth 0x1eac/0x1eb4 8->10); open-gate blocks stay stock; sets no-restart and the front-end log"),
    "test20": ("libJit_m3og_test20.so", "7bb64f20f3c38b1732f4eac85aa3af0b6837b78eb335f57e67bbfa30555f6bd6", True,
               "TEST 20 (10-bit, full): test 19 plus AVC row 4 (the 4K row the encoder selects) set to High 4:2:2 / 4:2:2 / 10-bit (9 bytes); sets no-restart and the front-end log"),
    "test21": ("libJit_m3og_test21.so", "26f26e6b74527d4e9816b6ace4b6ecd6cc0e6f11e8cd4134f56c60344335fe2d", True,
               "TEST 21 (10-bit, 4:2:0): test 19 plus AVC row 4 as High 10 / 4:2:0 / 10-bit (8 bytes): only the depth changes; sets no-restart and the front-end log"),
    "test22": ("libJit_m3og_test22.so", "0439673aec6e5c710f71fb0765ed5ac1cf70e3500ed38aad863743132e09e03c", True,
               "TEST 22: test 20's row-4 bytes alone (High 4:2:2 / 4:2:2 / 10-bit), image stage stock (3 bytes): is the row alone what crashed test 20?; sets no-restart and the front-end log"),
    "test23": ("libJit_m3og_test23.so", "c864f46de83563423a275ea3ed9f6bfc475df3b13779596ac2f631496f12b309", True,
               "TEST 23 (10-bit control): kit 3's avc10 for 4K 24p 100M (AVC row 4 + create_ch row, 7 bytes); sets no-restart and the front-end log"),
    "test24": ("libJit_m3og_test24.so", "79fe17ed0721d940773e4018aa75080a60a6eaf73409b6dea059d79cdc0936a8", True,
               "TEST 24 (gate 4): test 23 plus test 19's image-stage cells, img output 8 -> 10 bit (13 bytes); sets no-restart and the front-end log"),
    "putback": ("libJit_m3og_putback.so", "618b07a27772f47a679c1008498b9b3201bbf3a94e6986e6808cff7e90c1eca1", True,
                "PUT BACK: the 4.04 bytes again wherever a test changed them; the switches and the front-end log cleared"),
    "norestart": ("libJit_m3og_norestart.so", "beffd583012e30d59f8b33a273b5cb497d07d937dcd4f9d9aa4f9615fca6d7c0", True,
                  "NO RESTART: the camera's refresh loop keeps retrying but never forces a restart (1 bit)"),
    "nocheck": ("libJit_m3og_nocheck.so", "3cd71cad860e95cac6c814815e7e4f1cf63d20f8b883f81b30c0a89b70c85330", True,
                "NO CHECK: the camera's refresh loop is switched off (1 bit)"),
    "dfelog": ("libJit_m3og_dfelog.so", "afd2dd4b39a17c3277d6a8403d80cc17caf0aee7ecdcc92cdca625be26d7ffcf", True,
               "FRONT-END LOG: the firmware's own status print for its front end is switched on (4 bits of one byte)"),
    "vtbias": ("libJit_m3og_vtbias.so", "a5de7a1d4519bfac47c098ad7cd04f2032449aca888c8860a61ee3db34a06cb0", True,
               "VTOTAL BIAS ON: sets the dormant bias halfword at 0x643451a8 to 320 (2 bytes of .bss, read back). "
               "0x63b74e18 then REPLACES VTOTAL's first addend with it instead of leaving it alone, so VTOTAL "
               "changes by 320 minus that addend's normal value, which is unknown until this is run. Refuses "
               "unless all eight bytes there are still zero. UNDO WITH vtbias_off, WHICH IS THE ONLY RELIABLE "
               "UNDO: a restart does NOT clear it. Measured 2026-12-07 (Wave 47) -- the write was read "
               "back as 320 on two later boots, one of them after a 10-second battery pull, because this "
               "camera warm-boots by resuming a saved RAM image. putback does NOT undo it either. "
               "putback does NOT undo it. Also prints the live VTOTAL from rt_t18/rt_t40 either side of the write, so the measurement is in this step's own small result "
               "(deep_analysis FINDINGS Wave 38/39/40)"),
    "vtbias_off": ("libJit_m3og_vtbias_off.so", "f6a3e92fe29ab0d0f9a437bedf8750fb52634020b7c957bca5d343d4be01fb7f", True,
                   "VTOTAL BIAS OFF: puts the bias halfword at 0x643451a8 back to zero (2 bytes, read back), "
                   "which is what the camera boots with. The undo for vtbias"),
    "vrow": ("libJit_m3og_vrow.so", "e514ab201af21b7701e5a160b3b38cf5048f4f3052098e4c7acb64c84331955b", True,
             "VTOTAL ROW ON: raises the live drive row's VTOTAL from 3300 to 3620 (+320) by writing "
             "rt_t18 and rt_t40 row 25 -- c8 at +0x524 (V-1), c12 at +0x52c and c13 at +0x52e (V) -- "
             "six halfwords in all, each read back. This is the cell the hardware has provably "
             "followed: row 25 c12 equals sgc1_param +0x3c, the camera's own V, in every one of the "
             "nine dump sessions on record, across two days and four boots. Unlike the Wave 38 bias "
             "it does not involve the Path A generator, the four-way dispatch or its guard byte at "
             "all. REFUSES unless all six cells still read exactly 3299/3300/3300, so it cannot fire "
             "twice or act on a camera in another mode, and nothing is written until all six have "
             "been read and checked. Prints the live drive geometry either side of the write. The "
             "tables are installed once (0x637b2dc0), so the hardware may not follow until a mode is "
             "re-entered: force 4K 24p -> HD 120p -> 4K 24p and dump. Undo with vrow_off, the ONLY "
             "undo -- a restart does not clear it (Wave 47) and putback does not either "
             "(deep_analysis FINDINGS Wave 48/49)"),
    "vrow_off": ("libJit_m3og_vrow_off.so", "34a9c2874c2c1c341863b2ed0b244f825195b0be2bdfb7c5ba1a530ec97cd627", True,
                 "VTOTAL ROW OFF: puts rt_t18/rt_t40 row 25 back to the stock 3299/3300/3300 (six "
                 "halfwords, each read back). Refuses unless they hold what vrow wrote. The undo for vrow"),
    "vrow14": ("libJit_m3og_vrow14.so", "d03be994c480666fd407d3cb20069e08b0d1337517f8e365fdaa0a88bdcc3879", True,
               "RT_T14 V ON: raises V from 3300 to 3620 (+320) in rt_t14 entries 19, 22 and 25 "
               "(0x64200000 + entry*0x78 + 0xc, one 32-bit word each). rt_t14 is the table that "
               "carries BOTH of the live drive's numbers -- entry 25 is (H 455, V 3300) and equals "
               "sgc1_param +0x38/+0x3c in all 11 dump sessions -- whereas 455 occurs nowhere in "
               "rt_t18, and writing rt_t18/rt_t40 row 25 moved the drive not at all across a mode "
               "cycle with three recordings. All three entries are (455, 3300), three copies of the "
               "same drive, so whichever the runtime selects will respond. H is read as a sanity "
               "check and never written. REFUSES unless each entry is exactly (455, 3300), and ALSO "
               "unless rt_t18/rt_t40 row 25 is back at stock, so the experiment changes one thing "
               "only -- run vrow_off first. Undo with vrow14_off, the ONLY undo; a restart does not "
               "clear it (Wave 47) (deep_analysis FINDINGS Wave 50)"),
    "vrow14_off": ("libJit_m3og_vrow14_off.so", "ac25af0d4ab541bea404ce87113c3b43405e29ed9641cac80c6ec677e57c2b52", True,
                   "RT_T14 V OFF: puts V back to 3300 in rt_t14 entries 19, 22 and 25. The undo for vrow14"),
    "vheight": ("libJit_m3og_vheight.so", "414b821b582df85ef4ca0e50ba06688c3de12860cc7dddeab96096035d136e9a", True,
                "RT_T14 HEIGHT ON: raises the 4K entry's HEIGHT from 2160 to 2560 -- the 3:2 "
                "open-gate value, which pin_param_table already carries -- and sets its V to the "
                "3620 Wave 51 proved runs. Two 32-bit words of rt_t14 entry 25 only: +0x50 (height) "
                "and +0xc (V). e19 and e22 share e25's 455x3300 timing but NOT its geometry (they "
                "are 2000x1124 and 1920x1080), so only e25 may be touched. DO NOT EXPECT A TALLER "
                "RECORDING: 3840x2160 is asserted in six other places this does not write -- "
                "enc_state_yc three times, yc_mode_table, avc_row4, create_ch_23976 -- so the "
                "readout and the encoder will disagree. The question is whether the drive follows "
                "the height at all, as it followed V. REFUSES unless e25 reads (H455, W3840, "
                "Ht2160) with V either 3300 or 3620, and unless e19/e22 are back at V3300 -- run "
                "vrow14_off first. Undo with vheight_off, the only undo "
                "(deep_analysis FINDINGS Wave 54)"),
    "vheight_off": ("libJit_m3og_vheight_off.so", "bc1f76ea7b56a83cb6bd40ad69353fa6730194f06cc67efafc5de2bc98c73999", True,
                    "RT_T14 HEIGHT OFF: puts rt_t14 entry 25 back to height 2160 and V 3300. The undo for vheight"),
    "ve19": ("libJit_m3og_ve19.so", "75333a606df3071c8c3500ad2e99cd575ec07b8d9d8b1d2da1d1b73d91c13f7b", True,
             "RT_T14 e19 V ON: changes only entry 19 V from 3300 to 3620. e22 and e25 must be stock; e25 height must be 2160; rt_t18/rt_t40 row 25 must be stock; all eight VTOTAL-bias bytes must be zero. Cycle 4K 24p -> HD 120p -> 4K 24p and dump. Undo with ve19_off."),
    "ve19_off": ("libJit_m3og_ve19_off.so", "56e32aad60c9e9e097d628982e3fc2118572176e3afb72c31417c0bd7f433b76", True,
                 "RT_T14 e19 V OFF: restores only entry 19 V to 3300. The undo for ve19."),
    "ve22": ("libJit_m3og_ve22.so", "f9560b21aba09ab8c580c8f6c835579d3e58186a96c114f9b21610cefe4eaf26", True,
             "RT_T14 e22 V ON: changes only entry 22 V from 3300 to 3620. e19 and e25 must be stock; e25 height must be 2160; rt_t18/rt_t40 row 25 must be stock; all eight VTOTAL-bias bytes must be zero. Use after ve19_off if the e19 trial leaves the drive at V3300. Cycle 4K 24p -> HD 120p -> 4K 24p and dump. Undo with ve22_off."),
    "ve22_off": ("libJit_m3og_ve22_off.so", "462ec0d3da15badb12cc200cc5056eab26064ceb612273e06c86103326b2ca05", True,
                 "RT_T14 e22 V OFF: restores only entry 22 V to 3300. The undo for ve22."),
    "ve19h": ("libJit_m3og_ve19h.so", "a6e4bb0769acabe8cdd162029cf1b57dd52647f4a2cac9839b0bf0343482017d", True,
              "RT_T14 e19 H liveness ON: changes only w2 at 0x642008f0 from 455 to 456. Requires e19 exactly H455/V3300/2000x1124, e22 and e25 stock (e25 height 2160), rt_t18/rt_t40 row 25 stock, and all eight VTOTAL-bias bytes zero. The live H readout is sgc1_param +0x38. This is a liveness probe; it does not promise a taller recording. Cycle 4K 24p -> HD 120p -> 4K 24p, recording in each, then dump. Undo with ve19h_off."),
    "ve19h_off": ("libJit_m3og_ve19h_off.so", "378db6db0526749568e2de1a398fce927df2b819871fa18c56d53a0af7f279c8", True,
                  "RT_T14 e19 H liveness OFF: restores only w2 at 0x642008f0 from 456 to 455, and requires the written state plus the same stock sibling-table and zero-bias interlocks. Do not promise a taller recording; the experiment tests e19 field liveness only. The undo for ve19h."),
    "ve19ht": ("libJit_m3og_ve19ht.so", "b111be8903b9e8120176fd26c211caeffab2919ed41b9cedf375db87c7c9cb3a", True,
               "RT_T14 e19 height liveness ON: changes w20 1124 -> 1332 and w3 V 3300 -> 3911, two 32-bit words at 0x64200938 and 0x642008f4. Requires e19 exactly H455/V3300/2000x1124, e22 and e25 stock (e25 height 2160), rt_t18/rt_t40 row 25 stock, and all eight VTOTAL-bias bytes zero. Refuses if e19 H=456 from ve19h; run ve19h_off first. This asks whether e19's height is live; it does not promise a taller recording, because output geometry is asserted elsewhere, including baked ROM u16 heights. Cycle 4K 24p -> HD 120p -> 4K 24p, recording in each, then dump. Undo with ve19ht_off."),
    "ve19ht_off": ("libJit_m3og_ve19ht_off.so", "6e9f687fffe51f357be47303f85da43a195aff1565ab8b7cbdae37863e62e3fd", True,
                   "RT_T14 e19 height liveness OFF: restores only w20 to 1124 and w3 V to 3300, and requires the written state plus the same stock sibling-table and zero-bias interlocks. Do not promise a taller recording; the experiment tests e19 field liveness only. The undo for ve19ht."),
    "ve19w27": ("libJit_m3og_ve19w27.so", "ef1652fedfeb2a0ead91d6a9500910fd264977ea60e63d289c8c1ac74a1ba705", True,
                "RT_T14 e19 w27 probe ON: changes only w27 at 0x64200954 from 1154 to 1362. Requires e19 H455/V3300/W2000/w20=1124/w27=1154, stock e22 and e25, stock rt_t18/rt_t40 row 25, and all eight VTOTAL-bias bytes zero. This isolates w27 but does not identify its consumer or promise a taller recording. Cycle 4K 24p -> HD 120p -> 4K 24p, recording in each, then dump. Undo with ve19w27_off."),
    "ve19tall": ("libJit_m3og_ve19tall.so", "934179c0044fe84c7ca8cc14661aea1ef40918acbb935fd0c0432ba635f58a40", True,
                 "RT_T14 e19 tall-window attempt: changes w3 3300 -> 3911 at 0x642008f4, w20 1124 -> 1332 at 0x64200938, and w27 1154 -> 1362 at 0x64200954. Requires all three at stock, e19 H455/W2000, stock e22 and e25, stock rt_t18/rt_t40 row 25, and all eight VTOTAL-bias bytes zero. Timing is about 40.4 Hz (2 x 20.2), not 2 x 23.976; a downstream rate check may refuse it, which is expected information. Other output-size assertions remain untouched, so this does not promise a taller recording. Cycle 4K 24p -> HD 120p -> 4K 24p, recording in each, then dump. Undo with ve19tall_off."),
    "ve19w27_off": ("libJit_m3og_ve19w27_off.so", "c8d4a623d1bfcb15334f970b6e9ad3a58ceab56ccd3cdbee8fe04c6592da5968", True,
                    "RT_T14 e19 w27 probe OFF: restores only w27 at 0x64200954 from 1362 to 1154. Requires the written w27 state and the same stock sibling-table and zero-bias interlocks. The undo for ve19w27."),
    "ve19tall_off": ("libJit_m3og_ve19tall_off.so", "85293b5874f5d6ad00e00b38c5c9e810a03cd58c68e378d144969d298deb3c42", True,
                     "RT_T14 e19 tall-window OFF: restores w3/w20/w27 to 3300/1124/1154 at 0x642008f4/0x64200938/0x64200954. Requires the exact written state and the same stock sibling-table and zero-bias interlocks. The undo for ve19tall."),
    "tail_pre": ("libJit_m3og_tail_pre.so", "81cb5e101d3e987c71718965d0598658b2ce3f9ecfc71bfa04d3e97e5c2bb52d", False,
                 "READ-ONLY first LIRO pre-tail half: 0x6481b300..0x6483d97f (0x22680 bytes); emits a named mem range for salvage and diff_dump."),
    "liro_shm": ("libJit_m3og_liro_shm.so", "bcec4540fb312a686ee92f09b0e296fe02c4b6eb5c9a897a7c1f5c4aab7249ff", False,
                 "READ-ONLY LIRO SHM dump: 0x64860000..0x64863fff (0x4000 bytes); emits a named mem range for salvage and diff_dump."),
    "liro_code": ("libJit_m3og_liro_code.so", "9fd4f9cdde959763599d14515eb99ed0691cba5ff06984156801d90e13858330", False,
                  "READ-ONLY LIRO code-window dump: 0x64864000..0x64867fff (0x4000 bytes); emits a named mem range for salvage and diff_dump."),
    "tail_post": ("libJit_m3og_tail_post.so", "420434165de0957788978465a356134c8a321599d5391196db572aef88230835", False,
                  "READ-ONLY first LIRO post-tail half: 0x64868000..0x64896fff (0x2f000 bytes); emits a named mem range for salvage and diff_dump."),
    "tail_pre_2": ("libJit_m3og_tail_pre_2.so", "ded44a1ecb0fbce912fdf11c183aeeeaed6d786af3d071682d47c97ab2556527", False,
                   "READ-ONLY second LIRO pre-tail half: 0x6483d980..0x6485ffff (0x22680 bytes); emits a named mem range for salvage and diff_dump."),
    "tail_post_2": ("libJit_m3og_tail_post_2.so", "4a6c9dadba99506a26b9c708ae6a201f9945f820a8d4eb744dbdda73ceb63948", False,
                    "READ-ONLY second LIRO post-tail half: 0x64897000..0x648c5ffc (0x2effd bytes); emits a named mem range for salvage and diff_dump."),
    "context": ("libJit_m3og_context.so", "692b97595d450c9a755044fad1c0edf060362abc2b6a18d5396db4fa4c916381", False,
                "READ-ONLY selector context: 0x641fec38..0x641fece7 (176 bytes), with decoded bound, five table bases, and the rt_t14/rt_t18 base predictions."),
    # Pipeline: Claude does the thinking; Codex does the doing. Claude retains experiment design, evidence judgement, and verification.
    "hook": ("libJit_m3og_hook.so", "80a37cb6d14187df63205bb22f6e42dfd80afb55806cfd242fe6e0586116f562", True,
             "RAM-only rt_t14 selector logger candidate (level 86). Writes the LIRO interposer and 1808-byte SHM ring, verifies each write, then installs the vtable A slot-6 pointer at 0x646bb260 last. Refuses foreign code/SHM state or a non-stock pointer. Records caller LR, context, selected row, selector, returned row pointer, and w27 so the staging and gain-helper call sites can be distinguished; it does not prove the returned row becomes the sgc1_param staging block. No explicit data/instruction-cache synchronization is implemented; do not treat as run-ready."),
    "hook_off": ("libJit_m3og_hook_off.so", "5a4e05c75878b1bc5978c8fb4e799a71163f020a313ce396fdfd8985bccbf66f", True,
                 "RAM-only rt_t14 selector hook OFF (level 87). Restores and verifies the exact stock vtable pointer only when the installed pointer, code blob, and scratch header match this build."),
    "modeov4c": ("libJit_m3og_modeov4c.so", "ebb6b26d9453724641a6198d8b1f21b957f910ebda49bea7449e7769c4c0a478", True,
                 "RAM-only driver-mode override control (level 88). Requires MODEOV_VA 0x6433aa50 to be stock 0, writes and reads back u32 0x4c, and restores the original word if verification fails. Recipe: In 4K movie, cycle 4K 24p -> 4K 30p -> 4K 24p (stay in the 4K family; do NOT record in HD 120p while armed -- the override is not 4K-gated and would force the 4K drive code onto HD 120p), record a short clip in each, then dump. This proves the override hook takes effect (the dump will show which drive the forced 0x4c selected) without risking geometry. Undo with modeov_off."),
    "modeov13": ("libJit_m3og_modeov13.so", "4868ae82e9516183f25055c01db93677fbe41b77568a6cd8ad59a1fb3de9961b", True,
                 "RAM-only driver-mode override probe (level 89). Requires MODEOV_VA 0x6433aa50 to be stock 0, writes and reads back u32 0x13, and restores the original word if verification fails. MUST be shot in FULL-FRAME (APS-C/S35 OFF). In Super35 the remap collapses 0x13 to 0x4c and the test is void. 0x13 is the 5012x2820 drive (2820<=3376, freeze-safe). Cycle 4K 24p -> 4K 30p -> 4K 24p full-frame (stay in the 4K family; do NOT record in HD 120p while armed), record each, dump. Output assertions downstream are untouched; this tests whether the override redirects the 4K movie drive and does not promise a taller file. Undo with modeov_off."),
    "modeov_off": ("libJit_m3og_modeov_off.so", "a5b5a09265260f6899c97fa6da7b2ce755d2a92a7ec0c52c156c7c1713d3bd48", True,
                   "RAM-only driver-mode override undo (level 90). Requires MODEOV_VA 0x6433aa50 to be a known written u32 value 0x4c or 0x13, writes and reads back stock 0, and restores the prior known value if verification fails. The undo for modeov4c and modeov13."),
    "sweep": ("libJit_m3og_sweep.so", "279cbfec63cc188dd82641abe62aaf6070836f499737a03e872a2ef6bcc854d9", False,
              "READ-ONLY caller-parameterized 32-bit word sweep. Requires --start, --size and --needle; reads at most 0x400000 bytes and reports every hit address (up to the bounded report limit)."),
}
PINNED = {sha for _n, sha, _w, _t in STEPS.values()} | {
    "df05621755282f5705d85f553fa05bc9de5cba9b692a4d589f777438c5895028",
    "52e1597b3392ebf4980b699db35d630d3cd2dd159139100d2fa4d52fefefa7a9",
    "aaaab7a5d36ba32ee70930cfb6f02c87c0144db57d3c1bd4f5ec3094332253e2",
    "b0a30618d643caae1f671a8be5b96dc73536a949387cb23d58e3dd30fd7ed31a",
    "8bcb061bdd345844476a126fc381eb031c7838f82b9d62b8f828578eedea532b",   # v14 dump, before mode_sel
}
LIB_MAX = 65520                                  # one upload packet (the A7 IV client's bound)
SWEEP_MAGIC = 0x53575030
SWEEP_CONFIG_SIZE = 20                           # magic, start, size, needle, write-request flags
SWEEP_MAX_BYTES = 0x00400000
SWEEP_MAX_HITS = 32768
SWEEP_SELFTEST_ARGS = (0x64000000, 0x00400000, 0x64200000)
READ_ONLY_STEPS = frozenset(("tail_pre", "liro_shm", "liro_code", "tail_post", "tail_pre_2", "tail_post_2", "context", "sweep"))

SET_FILE_PATH, SET_FILE2, GET_FILE2, FILE_DELETE2, MOUNT = 0x400F, 0x4010, 0x4011, 0x4012, 0x4002
MOUNT_WORK_AREA, UNMOUNT_WORK_AREA = b"\x00\x00", b"\x00\x01"
KNOWN_PATH = b"../../usr/share/pmbp/DeviceInfo.xml"
LIB_PATH = b"/tmp/jiritsu/libJit.so"             # must be exactly this string: adj_cmd_set_file2 compares it, then dlopen
RESULT_PATHS = (b"../../tmp_network/m3og_result.txt", b"m3og_result.txt")   # /tmp_network (RAM tmpfs), else /tmp/jiritsu (the work partition)
BUSY_PATH = b"../../tmp/jbusy"
PATHS = (KNOWN_PATH, LIB_PATH, BUSY_PATH) + RESULT_PATHS

ST_OK, ST_LOAD_FAILED, ST_UNMOUNTED, ST_NO_FILE, ST_BUSY = 0, 0x10000000, 0x10000004, 0x10000006, 0x10000011
STATUS_TEXT = {ST_OK: "ok", ST_LOAD_FAILED: "written, but the camera could not load it", ST_UNMOUNTED: "work partition not mounted",
               ST_NO_FILE: "no such file", ST_BUSY: "refused: /tmp/jbusy exists", 0x10000008: "open failed",
               0x10000009: "write error", 0x1000000A: "read error", 0x10000201: "request refused as malformed"}


def text(status):
    return "no status" if status is None else "0x%08x (%s)" % (status, STATUS_TEXT.get(status, "not a status this kit knows"))


def validate_sweep_args(args):
    if len(args) != 3:
        raise ValueError("sweep needs start, size and needle")
    start, size, needle = args
    if any(not isinstance(v, int) for v in args):
        raise ValueError("sweep parameters must be integers")
    if not (0 <= start <= 0xFFFFFFFF and 0 <= size <= 0xFFFFFFFF and 0 <= needle <= 0xFFFFFFFF):
        raise ValueError("sweep parameters must fit in 32 bits")
    if start < 0x60000000 or size == 0 or size > SWEEP_MAX_BYTES or (start & 3) or (size & 3):
        raise ValueError("sweep needs VA >= 0x60000000, nonzero size <= 0x400000, and 4-byte aligned start/size")
    if start + size > 0xFFFFFFFF:
        raise ValueError("sweep range overflows the 32-bit VA space")
    return start, size, needle


def reject_write_request(step, requested):
    if requested and step in READ_ONLY_STEPS:
        raise ValueError("%s is read-only and refuses --write/--writes before any device access" % step)


def sweep_config_offset(data):
    marker = struct.pack("<I", SWEEP_MAGIC)
    found = [m.start() for m in re.finditer(re.escape(marker), data)]
    if len(found) != 1 or found[0] + SWEEP_CONFIG_SIZE > len(data):
        raise ValueError("sweep ELF has no unique parameter block")
    return found[0]


def sweep_args_from_library(data):
    off = sweep_config_offset(data)
    magic, start, size, needle, flags = struct.unpack_from("<IIIII", data, off)
    if magic != SWEEP_MAGIC or flags:
        raise ValueError("sweep ELF has an invalid marker or requests a write")
    return validate_sweep_args((start, size, needle))


def normalized_sweep_library(data):
    off = sweep_config_offset(data)
    canonical = bytearray(data)
    canonical[off + 4:off + SWEEP_CONFIG_SIZE] = bytes(SWEEP_CONFIG_SIZE - 4)
    return bytes(canonical)


def library_is_pinned(data):
    sha = c.sha256(data)
    if sha in PINNED:
        return True
    try:
        sweep_args_from_library(data)
        return c.sha256(normalized_sweep_library(data)) == STEPS["sweep"][1]
    except (ValueError, struct.error):
        return False


def step_for_library(data):
    sha = c.sha256(data)
    for step, (_name, pinned_sha, _writes, _description) in STEPS.items():
        if sha == pinned_sha:
            return step
    if library_is_pinned(data) and c.sha256(normalized_sweep_library(data)) == STEPS["sweep"][1]:
        return "sweep"
    raise ValueError("uploaded helper is not a pinned step")


def library(step, sweep_args=None):
    name, sha, _w, _t = STEPS[step]
    path = HELPER / name
    if not path.is_file():
        raise SystemExit("%s is missing from this kit. Nothing was sent." % name)
    data = path.read_bytes()
    if c.sha256(data) != sha or not 0 < len(data) <= LIB_MAX:
        raise SystemExit("%s is not the pinned build (SHA-256 %s, %d bytes). Nothing was sent." % (name, c.sha256(data), len(data)))
    if step == "sweep":
        try:
            args = validate_sweep_args(sweep_args if sweep_args is not None else SWEEP_SELFTEST_ARGS)
            off = sweep_config_offset(data)
        except ValueError as exc:
            raise SystemExit("%s. Nothing was sent." % exc)
        patched = bytearray(data)
        struct.pack_into("<III", patched, off + 4, *args)
        data = bytes(patched)
    return data


def rules(lib):
    return {
        (c.PFUNC_PRODUCT_INFO, 0x0000, 0x001F): ("READ_HASP", lambda p: p == b"\x00"),
        (c.PFUNC_ADJUST, 0x1001, MOUNT): ("JIRITSU_MOUNT", lambda p: p in (MOUNT_WORK_AREA, UNMOUNT_WORK_AREA)),
        (c.PFUNC_ADJUST, 0x1001, SET_FILE_PATH): ("SET_FILE_PATH", lambda p: p[:1] == b"\x00" and p[1:] in PATHS),
        (c.PFUNC_ADJUST, 0x1001, GET_FILE2): ("GET_FILE2", lambda p: p == b"\x00\xff\x00"),
        (c.PFUNC_ADJUST, 0x1001, SET_FILE2): ("SET_FILE2", lambda p: p == b"\x00\xff\x00" + lib and library_is_pinned(p[3:])),
        (c.PFUNC_ADJUST, 0x1001, FILE_DELETE2): ("FILE_DELETE2", lambda p: p == b"\x00\xff"),
    }


class Guard(c.ServiceGuard):
    """CT1's guard plus the rules a library upload needs: the write only onto the library path and only once; deletes only
    of the library or a result file; the one large packet only of the library's exact size."""

    def __init__(self, device, session, rule_list, lib):
        super().__init__(device, session, rule_list)
        self._big = len(lib) + 7
        self.writes = 0

    def _send(self, pFunc, data, _oData):
        if len(data) > 0x1000 and len(data) != self._big:
            raise c.GuardRefusal("a %d-byte service packet that is not the pinned library" % len(data))
        device = self._device
        header = struct.pack(c.SENSER_HEADER, len(data), pFunc, device._sequence, 0, 0, 0, 0)
        device.driver.write(header + bytes(data))                      # one write, as for the A7 IV kits
        response, out = c.read_service_answer(device.driver, device._sequence, self.session.log)
        device._sequence += 1
        return response, out

    def send(self, pFunc, data, oData=None):
        name = c.classify_service_packet(pFunc, data, self.rules)      # raises before any write
        if name == "SET_FILE2":
            if self._path_set != LIB_PATH:
                raise c.GuardRefusal("SET_FILE2 when the path selected just before is not %s" % LIB_PATH.decode())
            if self.writes:
                raise c.GuardRefusal("a second file write in one session")
            self.writes += 1
        if name == "FILE_DELETE2" and self._path_set not in (LIB_PATH,) + RESULT_PATHS:
            raise c.GuardRefusal("FILE_DELETE2 when the path selected just before is not the library or a result file")
        return super().send(pFunc, data, oData)


def service_session(session, inner, body, lib):
    """As kit 1's service session, with this kit's guard. The stop request is always sent."""
    from pmca.usb.sony import SonySenserAuthDevice, SonySenserCamera, SonySenserDevice
    import ct1_compare
    driver = c.GuardedDriver(inner, session, "senser")
    session.results["service_usb_id"] = "%04x:%04x" % driver.getId()
    auth = SonySenserAuthDevice(driver)
    session.say("Authenticating")
    auth.start()
    try:
        try:
            auth.authenticate()
        finally:
            session.results["auth_service"] = ct1_compare.auth_summary(session.events, "senser")
        device = SonySenserDevice(driver)
        Guard(device, session, rules(lib), lib)
        body(SonySenserCamera(device))
    finally:
        auth.stop()
        session.say("Stop request sent")


# ------------------------------------------------------------ the steps

def command(camera, code, payload):
    answer = camera._sendAdjustControlPacket(0x1001, code, payload)
    if len(answer) < 4:
        return None, b""
    return struct.unpack_from("<I", answer)[0], answer[4:]


def select(camera, path):
    status, _ = command(camera, SET_FILE_PATH, b"\x00" + path)
    if status not in (None, ST_OK):
        raise c.StopTest("selecting %s: status %s" % (path.decode(), text(status)))


def read(camera, path):
    """(True, content) if the file is there, (False, b'') if the camera says it is not; anything else stops."""
    select(camera, path)
    status, data = command(camera, GET_FILE2, b"\x00\xff\x00")
    if status == ST_OK:
        return True, data
    if status == ST_NO_FILE:
        return False, b""
    raise c.StopTest("reading %s: status %s" % (path.decode(), text(status)))


def delete(session, camera, path, out, key):
    """Delete one file and confirm. Never raises for a camera answer: the outcome is recorded and said aloud."""
    rec = out[key] = {"path": path.decode()}
    try:
        select(camera, path)
        rec["status"], _ = command(camera, FILE_DELETE2, b"\x00\xff")
        rec["gone"] = read(camera, path)[0] is False
    except c.GuardRefusal:
        raise
    except Exception as exc:
        rec["error"] = c.exc_detail(exc)
    return rec


def jiritsu_mount(session, camera, payload, label):
    record = session.results[label] = {"payload": payload.hex()}
    try:
        answer = camera._sendAdjustControlPacket(0x1001, MOUNT, payload)
    except c.GuardRefusal:
        raise
    except Exception as exc:
        record["error"] = c.exc_detail(exc)
        session.say("  %s: no clean answer (%s)" % (label, record["error"]))
        return record
    record["reply"] = answer[:16].hex()
    record["status"] = struct.unpack_from("<I", answer)[0] if len(answer) >= 4 else None
    session.say("  %s answered %s" % (label, record["reply"] or "with no data"))
    return record


def body(session, camera, step, lib):
    out = session.results["k2"] = {"step": step, "library": STEPS[step][0], "library_bytes": len(lib),
                                   "library_sha256": c.sha256(lib), "library_sent": False}
    hasp = camera.readHasp()
    session.save_bytes("hasp.bin", hasp)
    session.say("Mounting the service work area (Jiritsu MOUNT)")
    jiritsu_mount(session, camera, MOUNT_WORK_AREA, "mount")
    try:
        steps(session, camera, step, lib, out)
    finally:
        session.say("Unmounting the service work area (Jiritsu MOUNT, unmount form)")
        jiritsu_mount(session, camera, UNMOUNT_WORK_AREA, "unmount")


def steps(session, camera, step, lib, out):
    there, data = read(camera, KNOWN_PATH)
    if not there or (len(data), c.sha256(data)) != (KNOWN["bytes"], KNOWN["sha256"]):
        raise c.StopTest("DeviceInfo.xml is not the 4.04 file (%s); nothing else is sent"
                         % ("the camera returned no file" if not there else "%d bytes, SHA-256 %s" % (len(data), c.sha256(data)[:16])))
    session.say("Known-answer read: DeviceInfo.xml equals the 4.04 file")
    there, data = read(camera, LIB_PATH)
    if there:
        if c.sha256(data) not in PINNED:
            raise c.StopTest("a libJit.so that is NOT one of this kit's libraries is on the service partition (%d bytes). "
                             "It is left alone and nothing was written." % len(data))
        session.say("This kit's own libJit.so from an earlier, interrupted run is on the partition; deleting it first")
        rec = delete(session, camera, LIB_PATH, out, "old_library_delete")
        if not rec.get("gone"):
            raise c.StopTest("the old library could not be deleted (%s); nothing was written" % rec)
    for k, path in enumerate(RESULT_PATHS):
        # A stalled read of an OLD result must not end the run. 2026-12-07: a 32329-byte answer
        # from an earlier stalled step was still on the camera, this read stalled on it, and the
        # step died here -- before sending its library, and without deleting the file, so the
        # next run tripped over it too. The channel recovers from a stall (the unmount that
        # followed answered 0), so save whatever arrived, delete the file, and carry on.
        try:
            there, old = read(camera, path)
        except c.StopTest as exc:
            if getattr(exc, "partial", None) is None:
                raise
            # `.partial` is the RAW answer; command() strips the 4-byte status word, and a
            # salvaged partial has to be stripped the same way or the saved file is offset by
            # four bytes. The first salvage, old_result_0.txt in M3K2_20261207T151128Z_vtbias,
            # was written before this and carries a 4-byte prefix of its own status word.
            old = exc.partial[4:] if len(exc.partial) >= 4 else b""
            there = bool(old)
            session.say("Reading the earlier result file stalled; %d bytes of it arrived and the "
                        "file is deleted anyway so the step can go on" % len(old))
        if there:
            session.save_bytes("old_result_%d.txt" % k, old)
            session.say("An earlier result file was still on the camera (%d bytes): saved as old_result_%d.txt, deleting it" % (len(old), k))
            rec = delete(session, camera, path, out, "old_result_delete_%d" % k)
            if not rec.get("gone"):
                raise c.StopTest("the old result file could not be deleted; the helper would do nothing. Nothing was written.")
    if read(camera, BUSY_PATH)[0]:
        raise c.StopTest("/tmp/jbusy exists; the camera would refuse the library. Nothing was written.")
    session.say("Checks passed: no library, no result file, not busy")

    select(camera, LIB_PATH)
    session.say("Sending the library %s (%d bytes): the camera writes it and loads it" % (STEPS[step][0], len(lib)))
    out["library_sent"] = True
    status = None
    try:
        status, _ = command(camera, SET_FILE2, b"\x00\xff\x00" + lib)
    except c.GuardRefusal:
        out["library_sent"] = False
        raise
    except Exception as exc:
        out["write_error"] = c.exc_detail(exc)
        session.say("The write got no answer (%s)" % out["write_error"])
    out["write_status"] = status
    if "write_error" not in out:
        session.say("Write and load: status %s" % text(status))

    rec = delete(session, camera, LIB_PATH, out, "library_delete")       # always, once the library was sent
    if rec.get("gone"):
        session.say("Confirmed: /tmp/jiritsu/libJit.so is gone again")
    else:
        session.say("!! THE LIBRARY MAY STILL BE ON THE SERVICE PARTITION (%s). It is not loaded again by itself. Run this step "
                    "again: it deletes its own library first." % rec)
    if "write_error" in out:
        raise c.StopTest("the write got no answer; the result is not read")

    found = None
    for k, path in enumerate(RESULT_PATHS):
        there, result = read(camera, path)
        if there:
            found = (k, path, result)
            break
    out["result_found"] = None if not found else found[1].decode()
    if not found:
        raise c.StopTest("no result file: the helper did not create one (write status %s)" % text(status))
    _k, path, result = found
    session.save_bytes("m3og_result.txt", result)
    facts = out["result"] = parse_result(result, step)
    for name, blob in facts.pop("_ranges", {}).items():
        session.save_bytes("mem_%s.bin" % name, blob)
    for key, name in (("_klog", "klog.txt"), ("_alog", "alog.txt"), ("_camlog_first", "camlog_first.txt"), ("_camlog_last", "camlog_last.txt")):
        blob = facts.pop(key, None)
        if blob is not None:
            session.save_bytes(name, blob)
    rec = delete(session, camera, path, out, "result_delete")
    session.say("Result read (%d bytes) and %s" % (len(result), "deleted" if rec.get("gone") else "NOT deleted (%s)" % rec))
    say_result(session, facts)


def parse_result(data, step):
    """The facts of a helper result."""
    t = data.decode("utf8", "replace")
    lines = t.split("\n")
    pick = lambda start: next((ln for ln in lines if ln.startswith(start)), None)    # noqa: E731
    verdicts = [ln[8:] for ln in lines if ln.startswith("VERDICT ")]
    outcome = None
    if STEPS[step][2]:
        outcome = ("UNDO INCOMPLETE" if pick("!! UNDO INCOMPLETE") else "DONE" if pick("DONE: ") else "NOTHING TO DO" if pick("NOTHING TO DO")
                   else "NOT DONE" if pick("NOT DONE: ") else "UNKNOWN")
    blocks = {}
    for ln in lines:
        m = re.match(r"block (\S+) va (0x[0-9a-f]+) len (0x[0-9a-f]+) .*  (STOCK|TEST\d+|MIXED|OTHER)$", ln)
        if m:
            blocks.setdefault(m.group(1), []).append(m.group(4))
    facts = {"bytes": len(data), "sha256": hashlib.sha256(data).hexdigest(), "header": lines[0] if lines else "",
             "header_ok": bool(lines) and lines[0].startswith("m3og ") and ("level %s for ILCE-7M3 4.04" % step) in lines[0],
             "complete": any(ln.startswith("== done") for ln in lines[-3:]),
             "identity_same": sum(1 for ln in lines if ln.endswith("SAME as the 4.04 file")),
             "image_pages_live": [ln.split()[2] for ln in lines if ln.startswith("page va ") and "differs from 4.04" in ln],
             "identity_differs": sum(1 for ln in lines if ln.endswith("DIFFERS from the 4.04 file")),
             "guard": [ln[6:] for ln in lines if ln.startswith("GUARD ")],
             "dfelog": [ln[7:] for ln in lines if ln.startswith("DFELOG ")],
             "camlog": [ln for ln in lines if ln.startswith("camlog ")],
             "tv_system": next((ln.split("tv system ", 1)[1].strip() for ln in lines if ln.startswith("slot 28 hmax ") and "tv system " in ln), None),
             "verdicts": verdicts, "outcome": outcome,
             "outcome_line": pick("DONE: ") or pick("NOTHING TO DO") or pick("NOT DONE: ") or pick("!! UNDO INCOMPLETE"),
             "blocks": blocks, "problems": [ln for ln in lines if ln.startswith("!!")]}
    sweep_header = re.search(r"^== sweep va (0x[0-9a-f]+) phys (0x[0-9a-f]+) end_exclusive (0x[0-9a-f]+) len (0x[0-9a-f]+) needle (0x[0-9a-f]+)$", t, re.M)
    if sweep_header:
        complete_sweep = next((ln for ln in lines if ln.startswith("SWEEP COMPLETE: ")), None)
        not_done = next((ln for ln in lines if ln.startswith("SWEEP NOT DONE:") or ln.startswith("SWEEP INCOMPLETE:")), None)
        facts["sweep"] = {
            "start": int(sweep_header.group(1), 16), "phys": int(sweep_header.group(2), 16),
            "end_exclusive": int(sweep_header.group(3), 16), "size": int(sweep_header.group(4), 16),
            "needle": int(sweep_header.group(5), 16),
            "hits": [int(m.group(1), 16) for m in re.finditer(r"^hit (0x[0-9a-f]+)$", t, re.M)],
            "complete": complete_sweep is not None, "status": complete_sweep or not_done,
        }
    context_bound = re.search(r"^context bound \+0x04: (0x[0-9a-f]{8})$", t, re.M)
    context_bases = {}
    for m in re.finditer(r"^context base \+(0x[0-9a-f]{2}) stride (0x[0-9a-f]{8}) (\S+): (0x[0-9a-f]{8})$", t, re.M):
        context_bases[int(m.group(1), 16)] = {
            "stride": int(m.group(2), 16), "name": m.group(3), "base": int(m.group(4), 16),
        }
    context_predictions = {}
    for m in re.finditer(r"^selector prediction \+(0x[0-9a-f]{2}) should hold (0x[0-9a-f]{8}), observed (0x[0-9a-f]{8}) (MATCH|MISMATCH)$", t, re.M):
        context_predictions[int(m.group(1), 16)] = {
            "expected": int(m.group(2), 16), "observed": int(m.group(3), 16), "match": m.group(4) == "MATCH",
        }
    if context_bound or context_bases or context_predictions:
        facts["selector_context"] = {
            "bound": int(context_bound.group(1), 16) if context_bound else None,
            "bases": context_bases, "predictions": context_predictions,
        }
    cmd = re.search(r"== file /proc/cmdline\n(.*?)\n== end", t, re.S)
    facts["kernel_command_line"] = cmd.group(1).strip() if cmd else None
    ver = re.search(r"== file /proc/version\n(.*?)\n== end", t, re.S)
    facts["kernel_version"] = ver.group(1).strip() if ver else None
    ranges = {}
    for m in re.finditer(r"== mem (\S+) va (0x[0-9a-f]+) phys (0x[0-9a-f]+) len (0x[0-9a-f]+)\n(.*?)== end", t, re.S):
        hexes = "".join(ln.split(" ", 1)[1] for ln in m.group(5).strip().split("\n") if " " in ln and not ln.startswith("!!"))
        try:
            ranges["%s_%s" % (m.group(1), m.group(2))] = bytes.fromhex(hexes)
        except ValueError:
            pass
    if ranges:
        facts["_ranges"] = ranges
    facts["last_frame"] = last_frame(ranges)
    for key in ("klog", "alog", "camlog_first", "camlog_last"):
        k = re.search(r"== %s phys \S+ len \S+\n(.*?)\n== (end|cut)" % key, t, re.S)
        if k:
            facts["_" + key] = k.group(1).encode("utf8", "replace")
            facts[key + "_bytes"] = len(facts["_" + key])
    facts["log_lines"] = log_highlights(facts.get("_camlog_first", b"") + b"\n" + facts.get("_camlog_last", b""))
    sfmc = parse_sfmc_enc_timing(t)
    if sfmc is not None:
        facts["sfmc_enc_timing"] = sfmc
    return facts


# Verified from 0x63689420 (fileformat -> stream_type) and 0x639fd39c (stream_type -> name).
STREAM_TYPE_NAMES = {
    0: "MP4", 1: "AVCHD", 2: "MPEG2", 3: "DV", 4: "XAVCS_MP4", 5: "XAVC_MXF_L",
    6: "MPEG2_HD422_MXF", 7: "MPEG2_HD420_MXF", 8: "XAVC_MXF_I", 9: "MPEG2_IMX",
    10: "DVCAM_MXF", 11: "MPEG4_SSTP", 12: "DNXHD_MXF", 13: "PRO_RES_QT", 14: "HEVC_MP4",
    15: "MPEG2_HD_MP4", 16: "STREAMING_AVC_FF", 17: "STREAMING_AVC_BSF",
    18: "STREAMING_HEVC_FF", 19: "STREAMING_HEVC_BSF", 20: "XAVC_PROXY_AVC",
    21: "XAVC_PROXY_HEVC", 22: "UNKNOWN",
}
FILEFORMAT_TO_STREAM_TYPE = {
    0x01: 1, 0x02: 0, 0x04: 3, 0x05: 4, 0x06: 5, 0x07: 6, 0x08: 7, 0x09: 8,
    0x0A: 9, 0x0B: 10, 0x0C: 11, 0x0D: 12, 0x0E: 13, 0x0F: 14, 0x10: 15,
    0x11: 20, 0x12: 21,
}


def decode_fileformat(ff, codec=None):
    """Map McIf::PRM_AVSC_CMD+0x14 (fileformat) to (stream_type, name) via 0x63689420 + 0x639fd39c."""
    if ff == 0x30:
        st = 17 if codec == 4 else 22
    elif ff == 0x31:
        st = 19 if codec == 4 else 22
    else:
        st = FILEFORMAT_TO_STREAM_TYPE.get(ff, 22)
    return st, STREAM_TYPE_NAMES.get(st, "UNKNOWN")


def parse_sfmc_enc_timing(t):
    m = re.search(r"== sfmc_enc_timing\n(.*?)(?=\n== |\Z)", t, re.S)
    if not m:
        return None
    sec = m.group(1)
    instances = []
    for ln in sec.splitlines():
        hm = re.match(
            r"hit phys (0x[0-9a-f]+) comp_phys (0x[0-9a-f]+) fileformat (0x[0-9a-f]+) "
            r"f1f8 (0x[0-9a-f]+) f200 (0x[0-9a-f]+) f1f9 (0x[0-9a-f]+) f1fa (0x[0-9a-f]+) f1fb (0x[0-9a-f]+) "
            r"w39c (0x[0-9a-f]+) w3a0 (0x[0-9a-f]+) b3a4 (0x[0-9a-f]+) w (\d+) h (\d+) fps (\d+) "
            r"codec (0x[0-9a-f]+) src48 (0x[0-9a-f]+) src34 (0x[0-9a-f]+) sig (PASS|FAIL) xcheck (PASS|FAIL)$",
            ln,
        )
        if hm:
            ff = int(hm.group(3), 16)
            codec = int(hm.group(15), 16)
            st, st_name = decode_fileformat(ff, codec)
            instances.append({
                "phys": hm.group(1), "comp_phys": hm.group(2), "fileformat": ff,
                "stream_type": st, "stream_name": st_name,
                "f1f8": int(hm.group(4), 16), "f200": int(hm.group(5), 16),
                "f1f9": int(hm.group(6), 16), "f1fa": int(hm.group(7), 16), "f1fb": int(hm.group(8), 16),
                "w39c": int(hm.group(9), 16), "w3a0": int(hm.group(10), 16), "b3a4": int(hm.group(11), 16),
                "w": int(hm.group(12)), "h": int(hm.group(13)), "fps": int(hm.group(14)),
                "codec": codec, "sig_ok": hm.group(18) == "PASS", "xcheck_ok": hm.group(19) == "PASS",
            })
    sm = re.search(r"sfmc_enc_timing summary hits (\d+) sig_pass (\d+) sig_fail (\d+)", sec)
    return {
        "hits": int(sm.group(1)) if sm else len(instances),
        "sig_pass": int(sm.group(2)) if sm else sum(1 for x in instances if x["sig_ok"]),
        "sig_fail": int(sm.group(3)) if sm else sum(1 for x in instances if not x["sig_ok"]),
        "instances": instances,
        "scans": [ln for ln in sec.splitlines() if ln.startswith("scan ")],
        "singletons": [ln for ln in sec.splitlines() if ln.startswith("singleton")],
    }


def hv_text(word):
    """A generator's counter word from the status print (column in the high half, line in the low half)."""
    v = int(word, 16)
    return "idle" if v == 0x3FFF3FFF else "at line %d, column %d" % (v & 0xFFFF, v >> 16)


def log_highlights(blob):
    """The lines of the camera core's log that say what the front end runs and why a frame was refreshed (first of each)."""
    t = blob.decode("utf8", "replace")
    out = []
    for pat in (r"\[DrvSgc0Start\][^.\n]{0,70}", r"HVcyc:[ 0-9a-fDT]{0,60}", r"Lost CAMOUT_V[^\n]{0,90}?\]", r"S-Ele Refresh[^.\n]{0,40}",
                r"Ofmt_Mwrap::Deactivate\(\) status wait failed", r"DfeCamAif\d+ memSize\d+<rawSize\d+[^.\n]{0,30}", r"camIntHandler1: fact=[0-9a-f]+"):
        found = re.findall(pat, t)
        for m in list(dict.fromkeys(found))[:3]:
            out.append(m.strip())
    flat = t.replace("\r", "").replace("\n", "")
    for m in list(dict.fromkeys(re.findall(r"(?:imgSGC|nrSGC|OfSGC|OutSGC|ZpdPreSGC|(?:Lnk|Rcv|Trs|Drv)SGC(?: sub)?\d):Last frame is not started", flat)))[:6]:
        out.append(m)
    for a, b in list(dict.fromkeys(re.findall(r",L([0-9a-f]{8} [0-9a-f]{8}) [0-9a-f]{8} [0-9a-f]{8},I([0-9a-f]{8} [0-9a-f]{8}),N", flat)))[:4]:
        if a.split()[1] != "00000000":                 # channel 1 in use: a 4K status print
            out.append("link generator %s, image generator %s" % (hv_text(a.split()[0]), hv_text(b.split()[0])))
    return out


def last_frame(ranges):
    """The timing of the last frame before USB stopped the imaging pipeline, from the dump's memory ranges (the firmware's
    own time stamps, in half microseconds): how long after the sensor frame start (CamV) the output sync (CamOutV) came.
    The CamV stamp keeps ticking on its grid while USB is on, so the phase is taken modulo the frame time."""
    try:
        def cell(prefix, va):
            name = next(k for k in ranges if k.startswith(prefix + "_0x"))
            base = int(name.rsplit("_0x", 1)[1], 16)
            return struct.unpack_from("<I", ranges[name], va - base)[0]
        h, v = cell("sgc1_param", 0x64326DC4 + 0x38), cell("sgc1_param", 0x64326DC4 + 0x3C)
        clocks = 1440000 if (h, v) == (525, 2740) else h * v            # the 50-system 4K row has a fractional part
        frame = clocks / 36.0 * 2                                       # in half microseconds
        camv, camout = cell("sync_stamps", 0x6435643C), cell("sync_stamps", 0x64356064)
        phase = (-((camv - camout) % 0x100000000)) % frame
        return {"sgc1_h": h, "sgc1_v": v, "frame_ms": round(frame / 2000.0, 4), "camoutv_after_camv_ms": round(phase / 2000.0, 3),
                "camoutv_stamp": camout, "eestart_before_camoutv_ms": round(((camout - cell("sync_stamps", 0x64356440)) % 0x100000000) / 2000.0, 3),
                "idtdriver_before_camoutv_ms": round(((camout - cell("sync_stamps", 0x64356438)) % 0x100000000) / 2000.0, 3),
                "refresh_counter": cell("refresh_state", 0x643548DC), "kick_frame": cell("refresh_state", 0x64354794),
                "camoutv_frame": cell("refresh_state", 0x643547C8), "lost_sync_seen": cell("refresh_latch", 0x64688AA8) >> 8 & 0xFF}
    except Exception:                                                   # an older or cut dump: no figures
        return None


def say_result(session, f):
    session.say("Helper result: header %s, %s, identity %d same / %d differ"
                % ("ok" if f["header_ok"] else "NOT as expected", "complete" if f["complete"] else "INCOMPLETE",
                   f["identity_same"], f["identity_differs"]))
    if f["image_pages_live"]:
        session.say("  %d of the first 16 image pages hold live data (reported only, not required): %s"
                    % (len(f["image_pages_live"]), " ".join(f["image_pages_live"])))
    if f.get("tv_system"):
        session.say("  TV system of the 4K full-frame drive: " + f["tv_system"])
    for v in f["verdicts"]:
        session.say("  VERDICT " + v)
    if f.get("guard"):
        session.say("  Refresh-loop switch: " + f["guard"][-1])
    if f.get("dfelog"):
        session.say("  Front-end log switch: " + f["dfelog"][-1])
    if f.get("camlog"):
        session.say("  Camera log: first lines %d bytes, last lines %d bytes%s" % (f.get("camlog_first_bytes", 0), f.get("camlog_last_bytes", 0),
                    "" if all("NOT" not in ln for ln in f["camlog"]) else " (an area was not where expected: see m3og_result.txt)"))
        for ln in f.get("log_lines") or []:
            session.say("    log: " + ln)
    if f.get("sweep"):
        q = f["sweep"]
        session.say("  Read-only sweep: VA [0x%08x, 0x%08x), needle 0x%08x, %s" %
                    (q["start"], q["end_exclusive"], q["needle"], q["status"] or "no completion line"))
    context = f.get("selector_context")
    if context:
        session.say("  Selector context at 0x641fec38:")
        if context["bound"] is not None:
            session.say("    +0x04 bound=0x%08x" % context["bound"])
        for off, row in sorted(context["bases"].items()):
            session.say("    +0x%02x stride=0x%x %-18s base=0x%08x" %
                        (off, row["stride"], row["name"], row["base"]))
        for off, row in sorted(context["predictions"].items()):
            session.say("    prediction +0x%02x should hold 0x%08x; observed=0x%08x %s" %
                        (off, row["expected"], row["observed"], "MATCH" if row["match"] else "MISMATCH"))
    lf = f.get("last_frame")
    if lf:
        session.say("  Last frame before USB: frame %.3f ms (cycle %d x %d), output sync %.3f ms after frame start, refresh count %d, lost sync seen: %s"
                    % (lf["frame_ms"], lf["sgc1_h"], lf["sgc1_v"], lf["camoutv_after_camv_ms"], lf["refresh_counter"], "yes" if lf["lost_sync_seen"] else "no"))
    sfmc = f.get("sfmc_enc_timing")
    if sfmc:
        session.say("  sfmc_enc_timing: %d hit(s), %d sig PASS, %d sig FAIL"
                    % (sfmc["hits"], sfmc["sig_pass"], sfmc["sig_fail"]))
        for inst in sfmc["instances"]:
            if inst["sig_ok"]:
                session.say("    %s: fileformat=0x%02x -> stream_type=%d (%s), %dx%d @ %dfps, +0x1f8/+0x200=0x%02x/0x%02x, xcheck=%s"
                            % (inst["phys"], inst["fileformat"], inst["stream_type"], inst["stream_name"],
                               inst["w"], inst["h"], inst["fps"], inst["f1f8"], inst["f200"],
                               "PASS" if inst["xcheck_ok"] else "FAIL"))
    if f["outcome"]:
        session.say("  Outcome: %s  (%s)" % (f["outcome"], f["outcome_line"]))
    for p in f["problems"]:
        session.say("  " + p)


# ------------------------------------------------------------ simulated camera

def canned_result(step, state, sweep_args=None):
    """What the helper would report on a model camera when it cannot be emulated here (the kit ships no firmware).
    state: the design's state before the step ('stock', 'test1' .. 'test24'), with '|<hex>' appended while a switch bit is
    set (0x40 / 0x02 = the refresh loop's bits, 0x100 = the front-end log). Returns (text, new state)."""
    name = {"stock": "READY (stock)", **{"test%d" % n: "READY (test %d applied)" % n for n in range(1, 25)}}
    state, _bar, gtxt = state.partition("|")
    state, _hook_sep, hook_state = state.partition("#")
    hook_state = hook_state or "off"
    state, _at, t14_state = state.partition("@")
    t14_state = t14_state or "stock"
    state, _modeov_sep, modeov_state = state.partition("^")
    modeov_state = modeov_state or "0"
    guard = int(gtxt or "0", 16)
    gline = lambda g: ("GUARD flag byte 0x%02x  refresh loop %s\nDFELOG flag byte 0x%02x  front-end status print %s"   # noqa: E731
                       % (g & 0xFF, "OFF" if g & 2 else "on, NO FORCED RESTART" if g & 0x40 else "STOCK", 0x0F if g & 0x100 else 0, "ON" if g & 0x100 else "off"))
    lines = ["m3og m3og_v3 level %s for ILCE-7M3 4.04" % step, "euid 0x00000000 pid 0x00000001",
             "== file /proc/cmdline", "(simulated camera)", "== end 0x00000012 bytes", "== identity"]
    lines += ["lirohdr  SAME as the 4.04 file"] + ["range r%d  SAME as the 4.04 file" % k for k in range(2)]
    lines += ["page va 0x635c6000 sha256 00  differs from 4.04 (live data, not required)"]
    lines += ["page va 0x%08x sha256 00  matches 4.04" % (0x635c6000 + 0x1000 * k) for k in range(1, 16)]
    if step in READ_ONLY_STEPS:
        lines.append("VERDICT READY (read-only)")
    else:
        lines += ["== tv system", "slot 28 hmax 0x0000020d slot 27 hmax 0x00000001  tv system 59.94 (slot 28)"]
        lines += ["VERDICT " + name[state], gline(guard)]
    new = state
    if step in ("hook", "hook_off"):
        level = 86 if step == "hook" else 87
        lines += ["== write level 0x%02x" % level,
                  "hook site 0x646bb260 stock pointer 0x637b4921; accessor 0x637b4920",
                  "LIRO code 0x648672e0; SHM scratch 0x64860000 length 0x00000710"]
        if step == "hook":
            if hook_state != "off":
                lines.append("NOT DONE: unexpected/foreign redirect or LIRO contents (negative errno -16); nothing was repaired")
            else:
                hook_state = "installed"
                lines += ["code written and read back first", "scratch header/ring written and read back second",
                          "vtable pointer written and read back last",
                          "NOTE: each record samples caller LR, selected rt_t14 row, and w27; this does not prove it becomes the sgc1_param staging block",
                          "BLOCKER: explicit CPU data/instruction-cache synchronization is not implemented; offline pass does not establish runtime visibility",
                          "DONE: hook code, 1808-byte SHM ring, and last-write vtable pointer were all read back"]
        elif hook_state == "installed":
            hook_state = "off"
            lines += ["stock vtable pointer restored and read back",
                      "DONE: stock vtable pointer restored and read back; LIRO code and scratch remain inert"]
        elif hook_state == "off":
            lines.append("NOTHING TO DO: stock vtable pointer is already restored")
        else:
            lines.append("NOT DONE: unexpected/foreign redirect or LIRO contents (negative errno -16); nothing was repaired")
        lines += ["after:", "VERDICT " + name[new], gline(guard)]
    elif step in ("modeov4c", "modeov13", "modeov_off"):
        level = {"modeov4c": 88, "modeov13": 89, "modeov_off": 90}[step]
        value = {"modeov4c": "4c", "modeov13": "13", "modeov_off": "00"}[step]
        lines += ["== write level 0x%02x" % level,
                  "modeov before VA 0x6433aa50 phys 0x0433aa50 u32 0x%08x" % int(modeov_state, 16)]
        if step in ("modeov4c", "modeov13"):
            if modeov_state != "0":
                lines.append("NOT DONE: MODEOV_VA is not stock (0x%08x); run --modeov_off first if this is a prior modeov value; unknown values are not cleared" % int(modeov_state, 16))
            else:
                modeov_state = value
                lines += ["modeov after VA 0x6433aa50 phys 0x0433aa50 u32 0x000000%s" % value,
                          "DONE: 0x00000004 bytes written in 0x00000001 run, read back"]
                if step == "modeov4c":
                    lines += ["NOTE: 0x4c is the remap-identity control.",
                              "In 4K movie, cycle 4K 24p -> 4K 30p -> 4K 24p (stay in the 4K family; do NOT record in HD 120p while armed -- the override is not 4K-gated and would force the 4K drive code onto HD 120p), record a short clip in each, then dump. This proves the override hook takes effect (the dump will show which drive the forced 0x4c selected) without risking geometry. Undo with modeov_off."]
                else:
                    lines += ["HARD PRECONDITION: MUST be shot in FULL-FRAME (APS-C/S35 OFF). In Super35 the remap collapses 0x13 to 0x4c and the test is void.",
                              "0x13 is the 5012x2820 drive (2820<=3376, freeze-safe). Cycle 4K 24p -> 4K 30p -> 4K 24p full-frame (stay in the 4K family; do NOT record in HD 120p while armed), record each, dump.",
                              "Output assertions downstream are untouched; this tests whether the override redirects the 4K movie drive and does not promise a taller file. Undo with modeov_off."]
        elif modeov_state in ("4c", "13"):
            modeov_state = "0"
            lines += ["modeov after VA 0x6433aa50 phys 0x0433aa50 u32 0x00000000",
                      "NOTE: MODEOV_VA restored to stock; this is the undo for modeov4c and modeov13.",
                      "DONE: 0x00000004 bytes written in 0x00000001 run, read back"]
        else:
            lines.append("NOT DONE: MODEOV_VA is not a known modeov value (0x%08x); modeov_off only undoes 0x4c or 0x13" % int(modeov_state, 16))
        lines += ["after:", "VERDICT " + name[new], gline(guard)]
    elif step in ("vtbias", "vtbias_off"):
        # Levels 44/45 touch no design block, so the verdict is unchanged either side of the write.
        # These lines mirror write_level() in m3og.c for a camera whose bias fields are still zero.
        lines.append("== write level " + ("2c" if step == "vtbias" else "2d"))
        lines.append("bias fields before: 0x643451a8 0000000000000000")
        vt = lambda w: ["vtotal rt_t18 %s:" % w + " 0e96" * 10, "vtotal rt_t40 %s:" % w + " 0e96" * 10]  # noqa: E731
        lines += vt("before")                                   # 0x0e96 = 3734, the stock VTOTAL
        if step == "vtbias":
            lines.append("bias halfword after:  4001")
            lines += vt("after")
            lines.append("DONE: 0x00000002 bytes written in 0x00000001 runs, each read back")
        else:
            lines.append("NOTHING TO DO: the bias halfword is already zero")
        lines += ["after:", "VERDICT " + name[new], gline(guard)]
    elif step in ("vrow", "vrow_off"):
        # Levels 46/47 touch no design block either, so the verdict is unchanged. These lines
        # mirror write_level() in m3og.c for a camera whose row 25 is still the stock
        # 3299/3300/3300: vrow writes all six halfwords, vrow_off finds nothing to do.
        lines.append("== write level " + ("2e" if step == "vrow" else "2f"))
        row = lambda w, v: ["row25 rt_t18 %s: %04x %04x %04x" % (w, v - 1, v, v),      # noqa: E731
                            "row25 rt_t40 %s: %04x %04x %04x" % (w, v - 1, v, v)]
        drv = lambda w, v: "drive %s: H000001c7 V%08x" % (w, v)                        # noqa: E731
        lines += row("before", 3300) + [drv("before", 3300)]
        if step == "vrow":
            lines += row("after", 3620) + [drv("after", 3300)]
            lines.append("NOTE: the drive above may not have moved yet -- the tables are installed "
                         "once, so force a")
            lines.append("mode change (4K 24p -> HD 120p -> 4K 24p) and dump to see whether the "
                         "hardware follows.")
            lines.append("DONE: 0x0000000c bytes written in 0x00000006 runs, each read back")
        else:
            lines.append("NOTHING TO DO: the row already holds this level's values")
        lines += ["after:", "VERDICT " + name[new], gline(guard)]
    elif step in ("vrow14", "vrow14_off"):
        # Levels 48/49, mirroring write_level() for a camera whose rt_t14 is still stock and whose
        # rt_t18/rt_t40 row 25 has been put back (which level 48 insists on).
        lines.append("== write level " + ("30" if step == "vrow14" else "31"))
        t14 = lambda w, v: ["t14[%02x] %s: H000001c7 V%08x" % (e, w, v)      # noqa: E731
                            for e in (0x13, 0x16, 0x19)]
        drv = lambda w, v: "drive %s: H000001c7 V%08x" % (w, v)              # noqa: E731
        lines += t14("before", 3300) + [drv("before", 3300)]
        if step == "vrow14":
            lines += t14("after", 3620) + [drv("after", 3300)]
            lines.append("NOTE: the drive above may not have moved yet -- force a mode change "
                         "(4K 24p -> HD 120p ->")
            lines.append("4K 24p, recording in each) and dump to see whether the hardware follows.")
            lines.append("DONE: 0x0000000c bytes written in 0x00000003 runs, each read back")
        else:
            lines.append("NOTHING TO DO: rt_t14 already holds this level's values")
        lines += ["after:", "VERDICT " + name[new], gline(guard)]
    elif step in ("vheight", "vheight_off"):
        # Levels 64/65, mirroring write_level() for a camera whose e25 is stock and whose
        # siblings are back at V3300 (which level 64 insists on).
        lines.append("== write level " + ("40" if step == "vheight" else "41"))
        e25 = lambda w, v, ht: ("e25 %s: H=0x000001c7 V=0x%08x W=0x00000f00 Ht=0x%08x"  # noqa: E731
                                % (w, v, ht))
        drv = lambda w, v: "drive %s: H0x000001c7 V0x%08x" % (w, v)                     # noqa: E731
        lines += [e25("before", 3300, 2160), drv("before", 3300)]
        if step == "vheight":
            lines += [e25("after", 3620, 2560), drv("after", 3300)]
            lines.append("NOTE: expect the readout and the encoder to DISAGREE -- 3840x2160 is "
                         "asserted in six")
            lines.append("other places that this does not touch. The question is only whether the "
                         "drive follows")
            lines.append("the height at all. Force a mode change (4K 24p -> HD 120p -> 4K 24p) "
                         "and dump.")
            lines.append("DONE: 0x00000008 bytes written in 0x00000002 runs, each read back")
        else:
            lines.append("NOTHING TO DO: e25 already holds this level's values")
        lines += ["after:", "VERDICT " + name[new], gline(guard)]
    elif step in ("ve19h", "ve19h_off"):
        hx = lambda x: "0x%08x" % x                                           # noqa: E731
        lines.append("== write level %02x" % (70 if step == "ve19h" else 71))
        lines += ["t14[13] before: H%s V%s W%s Ht%s" % (hx(455), hx(3300), hx(2000), hx(1124)),
                  "t14[16] before: H%s V%s W%s Ht%s" % (hx(455), hx(3300), hx(1920), hx(1080)),
                  "t14[19] before: H%s V%s W%s Ht%s" % (hx(455), hx(3300), hx(3840), hx(2160)),
                  "drive before: H000001c7 V00000ce4",
                  "WARNING: do not promise a taller recording. Output geometry is asserted in at least six other",
                  "places this level does not write, including baked ROM u16 heights at avc_row4 0x63e341ea",
                  "and create_ch_23976 0x63e38a92; the rt_t14 source height word is u32. This level tests e19",
                  "field liveness only."]
        if step == "ve19h":
            lines += ["t14[13] after: H%s V%s W%s Ht%s" % (hx(456), hx(3300), hx(2000), hx(1124)),
                      "drive after: H000001c7 V00000ce4",
                      "NOTE: only e19 H changed 455 -> 456. Force 4K 24p -> HD 120p -> 4K 24p, recording",
                      "in each, then dump sgc1_param +0x38/+0x3c. This does not promise a taller recording.",
                      "DONE: 0x00000004 bytes written in 0x00000001 run, read back"]
        else:
            lines.append("NOTHING TO DO: e19 already holds this level's values")
        lines += ["after:", "VERDICT " + name[new], gline(guard)]
    elif step in ("ve19ht", "ve19ht_off"):
        hx = lambda x: "0x%08x" % x                                           # noqa: E731
        lines.append("== write level %02x" % (72 if step == "ve19ht" else 73))
        lines += ["t14[13] before: H%s V%s W%s Ht%s" % (hx(455), hx(3300), hx(2000), hx(1124)),
                  "t14[16] before: H%s V%s W%s Ht%s" % (hx(455), hx(3300), hx(1920), hx(1080)),
                  "t14[19] before: H%s V%s W%s Ht%s" % (hx(455), hx(3300), hx(3840), hx(2160)),
                  "drive before: H000001c7 V00000ce4",
                  "WARNING: do not promise a taller recording. Output geometry is asserted in at least six other",
                  "places this level does not write, including baked ROM u16 heights at avc_row4 0x63e341ea",
                  "and create_ch_23976 0x63e38a92; the rt_t14 source height word is u32. This level tests e19",
                  "field liveness only."]
        if step == "ve19ht":
            lines += ["t14[13] after: H%s V%s W%s Ht%s" % (hx(455), hx(3911), hx(2000), hx(1332)),
                      "drive after: H000001c7 V00000ce4",
                      "NOTE: e19 height/V liveness only; do not promise a taller recording. Geometry is also",
                      "asserted elsewhere, including baked ROM u16 heights at avc_row4 0x63e341ea and",
                      "create_ch_23976 0x63e38a92. Force 4K 24p -> HD 120p -> 4K 24p, recording in each, then",
                      "dump. Height=1332 is a 3:2 hypothesis, not proof of recorded output geometry.",
                      "DONE: 0x00000008 bytes written in 0x00000002 runs, each read back"]
        else:
            lines.append("NOTHING TO DO: e19 already holds this level's values")
        lines += ["after:", "VERDICT " + name[new], gline(guard)]
    elif step in ("ve19w27", "ve19w27_off", "ve19tall", "ve19tall_off"):
        hx = lambda x: "0x%08x" % x                                           # noqa: E731
        level = {"ve19w27": 74, "ve19tall": 75,
                 "ve19w27_off": 76, "ve19tall_off": 77}[step]
        fields = {"stock": (3300, 1124, 1154),
                  "w27": (3300, 1124, 1362),
                  "tall": (3911, 1332, 1362)}
        cur_v, cur_ht, cur_readout = fields[t14_state]
        lines.append("== write level %02x" % level)
        lines += ["t14[13] before: H%s V%s W%s Ht%s R%s" %
                  (hx(455), hx(cur_v), hx(2000), hx(cur_ht), hx(cur_readout)),
                  "t14[16] before: H%s V%s W%s Ht%s R????????" %
                  (hx(455), hx(3300), hx(1920), hx(1080)),
                  "t14[19] before: H%s V%s W%s Ht%s R????????" %
                  (hx(455), hx(3300), hx(3840), hx(2160)),
                  "drive before: H000001c7 V%08x" % cur_v,
                  "WARNING: the static consumer of e19 w27 is unresolved, and output geometry is asserted in",
                  "at least six other places this level does not write, including baked ROM u16 heights at",
                  "avc_row4 0x63e341ea and create_ch_23976 0x63e38a92. These levels do not prove a taller",
                  "recording."]
        target = {"ve19w27": ("stock", "w27"), "ve19w27_off": ("w27", "stock"),
                  "ve19tall": ("stock", "tall"), "ve19tall_off": ("tall", "stock")}[step]
        expected_state, target_state = target
        if t14_state == target_state:
            outcome = "NOTHING TO DO: e19 already holds this level's values"
        elif t14_state == expected_state:
            t14_state = target_state
            outcome = None
        else:
            outcome = "NOT DONE: e19 w3, w20 or w27 is not in the exact state this level expects; no write was attempted"
        new_v, new_ht, new_readout = fields[t14_state]
        lines += ["t14[13] after: H%s V%s W%s Ht%s R%s" %
                  (hx(455), hx(new_v), hx(2000), hx(new_ht), hx(new_readout)),
                  "drive after: H000001c7 V%08x" % new_v]
        if outcome:
            lines.append(outcome)
        elif step == "ve19w27":
            lines += ["NOTE: only e19 w27 changed 1154 -> 1362. This isolates w27; it does not by itself identify",
                      "the field's consumer. Force 4K 24p -> HD 120p -> 4K 24p, recording in each, then dump.",
                      "DONE: 0x00000004 bytes written in 0x00000001 run, read back"]
        elif step == "ve19tall":
            lines += ["NOTE: e19 w3/w20/w27 changed to 3911/1332/1362. The resulting timing is about 40.4 Hz",
                      "(2 x 20.2), not 2 x 23.976; a downstream rate check may refuse it, and that is useful",
                      "information. Force 4K 24p -> HD 120p -> 4K 24p, recording in each, then dump.",
                      "DONE: 0x0000000c bytes written in 0x00000003 runs, each read back"]
        elif step == "ve19w27_off":
            lines += ["NOTE: only e19 w27 was restored 1362 -> 1154. Force 4K 24p -> HD 120p -> 4K 24p,",
                      "recording in each, then dump to verify the reversal.",
                      "DONE: 0x00000004 bytes written in 0x00000001 run, read back"]
        else:
            lines += ["NOTE: e19 w3/w20/w27 were restored to 3300/1124/1154. Force 4K 24p -> HD 120p -> 4K 24p,",
                      "recording in each, then dump to verify the reversal.",
                      "DONE: 0x0000000c bytes written in 0x00000003 runs, each read back"]
        lines += ["after:", "VERDICT " + name[new], gline(guard)]
    elif step in ("ve19", "ve19_off", "ve22", "ve22_off"):
        # Levels 66-69, mirroring the single-word rt_t14 experiments. The model camera is stock,
        # so the on levels write exactly one V word and the off levels are no-ops.
        ent = 0x13 if step in ("ve19", "ve19_off") else 0x16
        sibling = 0x16 if ent == 0x13 else 0x13
        width, height = (2000, 1124) if ent == 0x13 else (1920, 1080)
        hx = lambda x: "0x%08x" % x                                           # noqa: E731
        lines.append("== write level %02x" % {"ve19": 66, "ve19_off": 67, "ve22": 68, "ve22_off": 69}[step])
        for e, w, h in ((0x13, 2000, 1124), (0x16, 1920, 1080), (0x19, 3840, 2160)):
            lines.append("t14[%02x] before: H%s V%s W%s Ht%s" % (e, hx(455), hx(3300), hx(w), hx(h)))
        lines.append("drive before: H000001c7 V00000ce4")
        if not step.endswith("_off"):
            lines.append("t14[%02x] after: H%s V00000e24 W%s Ht%s" % (ent, hx(455), hx(width), hx(height)))
            lines.append("drive after: H000001c7 V00000ce4")
            lines.append("NOTE: only t14[%02x] V changed. Force 4K 24p -> HD 120p -> 4K 24p, recording in each, then dump." % ent)
            lines.append("If the drive stays at V3300, undo this entry before trying t14[%02x]." % sibling)
            lines.append("DONE: 0x00000004 bytes written in 0x00000001 run, read back")
        else:
            lines.append("NOTHING TO DO: the selected rt_t14 V is already stock")
        lines += ["after:", "VERDICT " + name[new], gline(guard)]
    elif step in ("norestart", "nocheck", "dfelog"):
        bit = {"norestart": 0x40, "nocheck": 0x02, "dfelog": 0x100}[step]
        lines.append("NOTHING TO DO: the switch bit is already set" if guard & bit
                     else "DONE: 0x00000001 bytes written in 0x00000001 runs, each read back (simulated)")
        guard |= bit
        lines += ["after:", "VERDICT " + name[new], gline(guard)]
    elif STEPS[step][2]:
        target = "stock" if step == "putback" else step
        cleared = step == "putback" and guard
        if cleared:
            lines.append("guard: switch bits cleared, 1 byte written and read back")
            guard = 0
        sets = 0x140 if step in ("test9", "test10", "test11", "test12", "test13", "test14", "test15", "test16", "test17", "test18", "test19", "test20", "test21", "test22", "test23", "test24") else 0
        if step != "putback" and state not in ("stock", step) and (step, state) not in (("test2", "test1"), ("test5", "test3"), ("test9", "test3"),
                                                                                    ("test10", "test9"), ("test10", "test3"), ("test11", "test9"), ("test11", "test3"), ("test12", "test11"), ("test12", "test9"),
                                                                                    ("test12", "test3"), ("test12", "test13"), ("test13", "test9"), ("test13", "test3"),
                                                                                    ("test14", "test12"), ("test14", "test11"), ("test14", "test9"), ("test14", "test3"), ("test14", "test13"),
                                                                                    ("test14", "test10"), ("test14", "test15"), ("test15", "test12"), ("test15", "test11"), ("test15", "test9"),
                                                                                    ("test15", "test3"), ("test15", "test13")):
            lines.append("NOT DONE: block fe_rec_0a byte at 0x63e0d79a holds 0xd2 (another test is applied: run the put-back first); nothing is written")
        elif target == state and not cleared and (guard & sets) == sets:
            lines.append("NOTHING TO DO: every byte already holds the target")
        else:
            lines.append("DONE: 0x00000007 bytes written in 0x00000004 runs, each read back (simulated)")
            new = target
            guard |= sets
        lines += ["after:", "VERDICT " + name[new], gline(guard)]
    elif step in ("tail_pre", "liro_shm", "liro_code", "tail_post", "tail_pre_2", "tail_post_2"):
        ranges = {
            "tail_pre": ("liro_tail_pre_a", 0x6481B300, 0x22680),
            "liro_shm": ("liro_shm", 0x64860000, 0x4000),
            "liro_code": ("liro_code", 0x64864000, 0x4000),
            "tail_post": ("liro_tail_post_a", 0x64868000, 0x2F000),
            "tail_pre_2": ("liro_tail_pre_b", 0x6483D980, 0x22680),
            "tail_post_2": ("liro_tail_post_b", 0x64897000, 0x2EFFD),
        }
        nm, va, ln = ranges[step]
        lines.append("== mem %s va 0x%08x phys 0x%08x len 0x%08x" % (nm, va, va - 0x60000000, ln))
        for off in range(0, ln, 32):
            n = min(32, ln - off)
            lines.append("0x%08x %s" % (va + off, "00" * n))
        lines.append("== end")
        lines.append("(simulated zero-filled RAM; not a camera observation)")
    elif step == "context":
        va, ln = 0x641FEC38, 0xB0
        lines.append("== mem selector_context va 0x%08x phys 0x%08x len 0x%08x" % (va, va - 0x60000000, ln))
        for off in range(0, ln, 32):
            n = min(32, ln - off)
            lines.append("0x%08x %s" % (va + off, "00" * n))
        lines += ["== end", "== decoded selector context at 0x641fec38",
                  "context bound +0x04: 0x00000000",
                  "context base +0x10 stride 0x00000030 table_0x10: 0x00000000",
                  "context base +0x14 stride 0x00000078 rt_t14: 0x00000000",
                  "context base +0x18 stride 0x00000034 rt_t18_rt_t40: 0x00000000",
                  "context base +0x1c stride 0x00000012 table_0x1c: 0x00000000",
                  "context base +0x20 stride 0x00000008 table_0x20: 0x00000000",
                  "selector prediction +0x14 should hold 0x64200000, observed 0x00000000 MISMATCH",
                  "selector prediction +0x18 should hold 0x641fece8, observed 0x00000000 MISMATCH",
                  "(simulated zero-filled RAM; not a camera observation)"]
    elif step == "sweep":
        start, size, needle = validate_sweep_args(sweep_args if sweep_args is not None else SWEEP_SELFTEST_ARGS)
        end = start + size
        lines.append("== sweep va 0x%08x phys 0x%08x end_exclusive 0x%08x len 0x%08x needle 0x%08x" %
                     (start, start - 0x60000000, end, size, needle))
        hits = size // 4 if needle == 0 else 0
        if hits > SWEEP_MAX_HITS:
            lines.append("SWEEP NOT DONE: %d hits exceed the %d-address report cap; no partial list emitted; split the range and retry" %
                         (hits, SWEEP_MAX_HITS))
        else:
            lines.extend("hit 0x%08x" % (start + 4 * i) for i in range(hits))
            lines.append("SWEEP COMPLETE: %d hit(s) (simulated zero-filled RAM; not a camera observation)" % hits)
    else:
        lines += ["== mem staging va 0x64745700 phys 0x04745700 len 0x00000020", "0x64745700 " + "00" * 32, "== end",
                  "== sfmc_enc_timing",
                  "hit phys 0x048006b0 comp_phys 0x04800000 fileformat 0x00000005 f1f8 0x20 f200 0x20 f1f9 0x01 f1fa 0x01 f1fb 0x00 w39c 0x00000000 w3a0 0x00000001 b3a4 0x01 w 3840 h 2160 fps 24 codec 0x0f src48 0x00 src34 0x01 sig PASS xcheck PASS",
                  "sfmc_enc_timing summary hits 1 sig_pass 1 sig_fail 0",
                  "== klog phys 0x035a5000 len 0x00020000", "<6>[ 0.000000] (simulated kernel log)", "== end",
                  "== camlog", "camlog subsystem phys 0x03162054 header 00  as expected",
                  "camlog area camlog_first phys 0x031c412c size 0x0000a044 header 00  as expected, written up to 0x00000a86",
                  "== camlog_first phys 0x031c4150 len 0x0000a020", "[DrvSgc0Start]mode4,syncMode0,H525,V2860,VdNum1 .HVcyc: D0 20c0b2c T0 3430d6c T1        0 T2        0", "== end",
                  "camlog area camlog_last phys 0x031a20e4 size 0x00002024 header 00  as expected, written up to 0x00000a86",
                  "== camlog_last phys 0x031a2108 len 0x00002000", "(simulated camera log)", "== end"]
    lines.append("== done, bytes before this line: 0x00000100")
    state_out = new + ("@" + t14_state if t14_state != "stock" else "")
    if hook_state != "off":
        state_out += "#" + hook_state
    if modeov_state != "0":
        state_out += "^" + modeov_state
    return ("\n".join(lines) + "\n").encode(), state_out + ("|%x" % guard if guard else "")


def make_sim(files=None, mount_ok=True, load_status=ST_OK, write_raises=False, emulate=None):
    """The service device as the 4.04 libJiritsu behaves (M3-F011, M3-F030), with a file system and the library load."""
    import ct1_sim

    class Sim(ct1_sim.SimDriver):
        def __init__(self):
            super().__init__("senser", rules=None)
            self.fs = dict(files or {})
            self.fs.setdefault("/usr/share/pmbp/DeviceInfo.xml", b"<DeviceInfo stand-in/>")
            self.mounted = False
            self.loads = 0
            self.state = "stock"
            self.how = "canned"
            self.mount_calls = []

        def new_session(self):
            """The camera between two sessions: logged out (the stop request ends service mode), files and memory kept."""
            self._authed, self._rounds, self._challenge, self.queue, self._path = False, 0, None, [], None
            self.mounted = False

        def resolve(self, wire):
            p = wire.decode()
            if not p.startswith("/"):
                p = "/tmp/jiritsu/" + p
            parts = []
            for seg in p.split("/"):
                if seg in ("", "."):
                    continue
                if seg == "..":
                    if parts:
                        parts.pop()
                else:
                    parts.append(seg)
            return "/" + "/".join(parts)

        def _handle(self, pfunc, body):
            try:
                name = c.classify_service_packet(pfunc, body, self.rules)
            except c.GuardRefusal as exc:
                self.unexpected.append(("service packet", pfunc, body[:16].hex(), str(exc)))
                return 0xEE, b""
            payload = bytes(body[4:])
            if name == "READ_HASP":
                return 1, bytes(32)
            if name == "JIRITSU_MOUNT":
                self.mount_calls.append(payload)
                if payload == MOUNT_WORK_AREA:
                    self.mounted = mount_ok
                    return 0, struct.pack("<I", 0 if mount_ok else ST_UNMOUNTED)
                self.mounted = False
                return 0, struct.pack("<I", 0)
            if name == "SET_FILE_PATH":
                self._path = self.resolve(payload[1:])
                return 0, struct.pack("<I", 0)
            if not self.mounted:
                return 0, struct.pack("<I", ST_UNMOUNTED)
            if name == "GET_FILE2":
                if self._path not in self.fs:
                    return 0, struct.pack("<I", ST_NO_FILE)
                return 0, struct.pack("<I", 0) + self.fs[self._path]
            if name == "FILE_DELETE2":
                return 0, struct.pack("<I", 0 if self.fs.pop(self._path, None) is not None else ST_NO_FILE)
            if name == "SET_FILE2":
                data = payload[3:]
                self.fs[self._path] = data
                if write_raises:
                    raise ct1_sim.SimUsbError("cable pulled")
                if self._path == "/tmp/jiritsu/libJit.so":
                    self.loads += 1
                    if load_status != ST_OK:
                        return 0, struct.pack("<I", load_status)
                    step = step_for_library(data)
                    sweep_args = sweep_args_from_library(data) if step == "sweep" else None
                    if emulate:
                        res, self.state = emulate(step, data, self.state)
                        self.how = "emulated"
                    else:
                        res, self.state = canned_result(step, self.state, sweep_args)
                    if res is not None:
                        self.fs["/tmp_network/m3og_result.txt"] = res
                return 0, struct.pack("<I", 0)
            raise AssertionError(name)

    return Sim()


def simulate(step, sim=None, lib=None, sweep_args=None):
    """One full session against the simulated camera. Returns (session, msc driver, service driver)."""
    import ct1_sim
    c.use_pmca()
    lib = lib if lib is not None else library(step, sweep_args)
    session = c.Session("sim", write=False, test=TEST)
    msc = ct1_sim.SimDriver("msc")
    sim = sim or make_sim()
    sim.new_session()
    sim.rules = rules(lib)
    with contextlib.redirect_stdout(io.StringIO()):
        s2.phase_a(session, msc)
        try:
            service_session(session, sim, lambda cam: body(session, cam, step, lib), lib)
        except c.StopTest as exc:
            session.results["stopped"] = str(exc)
    return session, msc, sim


def sent(session):
    return [(e["name"], bytes.fromhex(e["hex"])[4:]) for e in session.events if e["kind"] == "service_out"]


def dry_run_lines(step, sweep_args=None):
    session, msc, sim = simulate(step, make_sim(files={"/usr/share/pmbp/DeviceInfo.xml": known_stand_in()}),
                                 sweep_args=sweep_args)
    if msc.unexpected or sim.unexpected:
        raise AssertionError("simulated camera saw something off the list: %r" % (msc.unexpected + sim.unexpected))
    lines, device, auth = [], None, 0

    def flush():
        nonlocal auth
        if auth:
            lines.append("  %d authentication packets of 516 bytes on bulk endpoint 0 (PMCA-RE SonySenserAuthDevice.authenticate)" % auth)
            auth = 0

    for e in session.events:
        if e.get("dev") and e["dev"] != device:
            flush()
            device = e["dev"]
            lines.append("To the mass-storage device (after SCSI TEST UNIT READY and INQUIRY):" if device == "msc" else "To the service device:")
        if e["kind"] == "usb_vendor_out":
            flush()
            lines.append("  vendor request out: request %d, value %s, index %s, no data  (%s)" % (e["request"], e["value"], e["index"], e["name"]))
        elif e["kind"] == "usb_out" and e["bytes"] == 516:
            auth += 1
        elif e["kind"] == "service_out":
            flush()
            b = bytes.fromhex(e["hex"])
            extra = ""
            if e["name"] == "SET_FILE_PATH":
                extra = ": " + b[5:].decode()
            elif e["name"] == "JIRITSU_MOUNT":
                extra = ": " + ("mount the work partition on /tmp/jiritsu" if b[4:] == MOUNT_WORK_AREA else "unmount it, remove /tmp/jiritsu")
            elif e["name"] == "SET_FILE2":
                extra = ": %d bytes, SHA-256 %s (%s)" % (len(b) - 7, c.sha256(b[7:]), STEPS[step][0])
            lines.append("  service packet type 0x%02x, body %s  (%s%s)" % (e["pfunc"], b[:8].hex(" ") + (" ..." if len(b) > 8 else ""), e["name"], extra))
    flush()
    return lines, session, sim


def known_stand_in():
    """The simulated camera's DeviceInfo.xml: the real 4.04 file if the analysis tree is here, else a stand-in whose
    hash is put in place of the expected one for the length of the self-test."""
    ext = Path(os.environ.get("M3_EXTRACTED", HERE.parents[4] / "a7m3_map" / "work" / "extracted" / "a7m3_404"))
    real = ext / KNOWN["from_update"]
    if real.is_file():
        return real.read_bytes()
    data = b"<DeviceInfo stand-in for the self-test/>"
    KNOWN["bytes"], KNOWN["sha256"] = len(data), c.sha256(data)
    return data


def emulator():
    """The real helper code run in Unicorn against a model camera built from the 4.04 av-cam.bin, if this machine has the
    analysis tree (a7m3_map) and unicorn; else None (the self-test then uses canned helper results)."""
    where = Path(os.environ.get("M3_EMU", HERE.parents[4] / "a7m3_map" / "camera_tests" / "K2_open_gate" / "helper"))
    if not (where / "emu_m3og.py").is_file():
        return None
    try:
        sys.path.insert(0, str(where))
        import emu_m3og as E
        if not E.AVCAM.is_file():
            return None
    except Exception:
        return None
    mem = {"m": None}

    def run(step, data, state):
        import tempfile
        cam = E.Camera()
        if mem["m"] is not None:
            cam.mem[:] = mem["m"]
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "lib.so"
            p.write_bytes(data)
            r = E.Run(p, cam).go()
        if r.bad:
            raise AssertionError("emulated helper: %s" % r.bad)
        mem["m"] = bytes(cam.mem)
        res = b"".join(bytes(v) for v in cam.created.values())
        v = re.findall(rb"VERDICT READY \((stock|test \d+ applied)\)", res)
        st = state if not v else "stock" if v[-1] == b"stock" else "test" + v[-1].split()[1].decode()
        return res, st
    return run


def selftest():
    from unittest.mock import Mock
    failures = []

    def check(name, ok, detail=""):
        print("%-78s %s%s" % (name, "pass" if ok else "FAIL", ("  " + detail) if detail and not ok else ""))
        if not ok:
            failures.append(name)

    known = known_stand_in()
    files = {"/usr/share/pmbp/DeviceInfo.xml": known}
    emu = emulator()                    # each call is a new model camera (its own memory)
    print("helper results: %s\n" % ("EMULATED (real ARM code in Unicorn, 4.04 av-cam image)" if emu else "canned (no firmware in this kit)"))

    def ends_cleanly(session, sim):
        vendor = [e["name"] for e in session.events if e["kind"] == "usb_vendor_out"]
        return (sim.mount_calls[:1] == [MOUNT_WORK_AREA] and sim.mount_calls[-1:] == [UNMOUNT_WORK_AREA] and vendor[-1:] == ["STOP_SENSER"]
                and sent(session)[-1] == ("JIRITSU_MOUNT", UNMOUNT_WORK_AREA))

    # 1. every step against a stock camera, and the ladder stock -> test1 -> test2 -> putback on one camera
    for step in STEPS:
        sim = make_sim(files=files, emulate=emulator())
        s, msc, sim = simulate(step, sim)
        k2 = s.results.get("k2", {})
        f = k2.get("result", {})
        names = [n for n, _p in sent(s)]
        check("%s: runs to the end, nothing off the list" % step, "stopped" not in s.results and not msc.unexpected and not sim.unexpected,
              str(s.results.get("stopped")))
        check("%s: one SET_FILE2 with the pinned library, loaded once, then deleted" % step,
              names.count("SET_FILE2") == 1 and sim.loads == 1 and "/tmp/jiritsu/libJit.so" not in sim.fs
              and [p for n, p in sent(s) if n == "SET_FILE2"][0][3:] == library(step))
        check("%s: result read and deleted; unmount last; stop sent" % step,
              k2.get("result_found") == RESULT_PATHS[0].decode() and "/tmp_network/m3og_result.txt" not in sim.fs and ends_cleanly(s, sim))
        want = {"dump": None, "putback": "NOTHING TO DO", "vtbias_off": "NOTHING TO DO",
                "vrow_off": "NOTHING TO DO",
                "vrow14_off": "NOTHING TO DO",
                "vheight_off": "NOTHING TO DO", "ve19_off": "NOTHING TO DO",
                "ve22_off": "NOTHING TO DO", "ve19h_off": "NOTHING TO DO",
                "ve19ht_off": "NOTHING TO DO", "ve19w27_off": "NOTHING TO DO",
                "ve19tall_off": "NOTHING TO DO", "hook_off": "NOTHING TO DO",
                "modeov_off": "NOT DONE",
                **{name: None for name in READ_ONLY_STEPS}}.get(step, "DONE")
        expected_verdict = "READY (read-only)" if step in READ_ONLY_STEPS else "READY (stock)"
        check("%s: result header ok, complete, verdict %s%s" % (step, expected_verdict, "" if want is None else ", outcome " + want),
              f.get("header_ok") and f.get("complete") and f.get("verdicts", [""])[0] == expected_verdict and f.get("outcome") == want, str(f.get("verdicts")))
        if step == "ve19h":
            probe_text = canned_result(step, "stock")[0].decode("utf8", "replace")
            check("ve19h simulator reports only H=455->456 and the 4K24/HD120/4K24 dump sequence",
                  "only e19 H changed 455 -> 456" in probe_text and
                  "does not promise a taller recording" in probe_text and
                  "4K 24p -> HD 120p -> 4K 24p" in probe_text, "")
        if step == "ve19h_off":
            probe_text = canned_result(step, "stock")[0].decode("utf8", "replace")
            check("ve19h_off simulator carries the no-taller-recording warning",
                  all(x in probe_text for x in ("WARNING: do not promise a taller recording",
                      "avc_row4 0x63e341ea", "create_ch_23976 0x63e38a92", "u16", "u32")), "")
        if step == "ve19ht":
            probe_text = canned_result(step, "stock")[0].decode("utf8", "replace")
            check("ve19ht simulator reports H455/V3911/2000x1332 and no taller-recording promise",
                  all(x in probe_text for x in ("V0x00000f47", "Ht0x00000534",
                      "do not promise a taller recording", "avc_row4 0x63e341ea",
                      "create_ch_23976 0x63e38a92", "4K 24p -> HD 120p -> 4K 24p")), "")
        if step == "ve19ht_off":
            probe_text = canned_result(step, "stock")[0].decode("utf8", "replace")
            check("ve19ht_off simulator carries the no-taller-recording warning",
                  all(x in probe_text for x in ("WARNING: do not promise a taller recording",
                      "avc_row4 0x63e341ea", "create_ch_23976 0x63e38a92", "u16", "u32")), "")
        if step == "ve19w27":
            probe_text = canned_result(step, "stock")[0].decode("utf8", "replace")
            check("ve19w27 simulator changes only e19 w27 to 1362 and preserves the consumer uncertainty",
                  all(x in probe_text for x in ("V0x00000ce4", "Ht0x00000464", "R0x00000552",
                      "only e19 w27 changed 1154 -> 1362", "static consumer of e19 w27 is unresolved")), "")
        if step == "ve19tall":
            probe_text = canned_result(step, "stock")[0].decode("utf8", "replace")
            check("ve19tall simulator reports all three targets and the changed timing rate",
                  all(x in probe_text for x in ("V0x00000f47", "Ht0x00000534", "R0x00000552",
                      "40.4 Hz", "2 x 20.2", "not 2 x 23.976", "downstream rate check may refuse")), "")
        if step == "ve19w27_off":
            probe_text = canned_result(step, "stock")[0].decode("utf8", "replace")
            check("ve19w27_off simulator carries the w27 uncertainty warning and is a stock no-op",
                  "static consumer of e19 w27 is unresolved" in probe_text and
                  "NOTHING TO DO: e19 already holds this level's values" in probe_text, "")
        if step == "ve19tall_off":
            probe_text = canned_result(step, "stock")[0].decode("utf8", "replace")
            check("ve19tall_off simulator carries the geometry limitation and is a stock no-op",
                  all(x in probe_text for x in ("0x63e341ea", "0x63e38a92", "NOTHING TO DO: e19 already holds")), "")
        if step == "hook":
            probe_text = canned_result(step, "stock")[0].decode("utf8", "replace")
            check("hook simulator preserves code, scratch, then vtable install order and scope limitation",
                  all(x in probe_text for x in ("code written and read back first",
                      "scratch header/ring written and read back second", "vtable pointer written and read back last",
                      "caller LR, selected rt_t14 row, and w27", "does not prove it becomes the sgc1_param staging block",
                      "explicit CPU data/instruction-cache synchronization is not implemented")), "")
        if step == "hook_off":
            probe_text = canned_result(step, "stock#installed")[0].decode("utf8", "replace")
            check("hook_off simulator restores the vtable pointer and leaves LIRO code and records inert",
                  "stock vtable pointer restored and read back" in probe_text and
                  "LIRO code and scratch remain inert" in probe_text, "")
        if step == "modeov4c":
            probe_text = canned_result(step, "stock")[0].decode("utf8", "replace")
            check("modeov4c simulator prints the control recipe and remap-identity note",
                  all(x in probe_text for x in ("== write level 0x58", "0x6433aa50", "0x0433aa50",
                      "u32 0x0000004c", "In 4K movie, cycle 4K 24p -> 4K 30p -> 4K 24p",
                      "do NOT record in HD 120p while armed",
                      "This proves the override hook takes effect", "without risking geometry", "Undo with modeov_off")), "")
        if step == "modeov13":
            probe_text = canned_result(step, "stock")[0].decode("utf8", "replace")
            caveat = ("MUST be shot in FULL-FRAME (APS-C/S35 OFF). In Super35 the remap collapses "
                      "0x13 to 0x4c and the test is void.")
            check("modeov13 simulator keeps the full-frame caveat verbatim and makes no taller-file promise",
                  " ".join(caveat.split()) in " ".join(probe_text.split()) and
                  " ".join(caveat.split()) in STEPS["modeov13"][3] and
                  all(x in probe_text for x in ("== write level 0x59",
                      "0x13 is the 5012x2820 drive (2820<=3376, freeze-safe)",
                      "Cycle 4K 24p -> 4K 30p -> 4K 24p full-frame (stay in the 4K family; do NOT record in HD 120p while armed), record each, dump.",
                      "Output assertions downstream are untouched", "does not promise a taller file", "Undo with modeov_off")), "")
        if step == "modeov_off":
            probe_text = canned_result(step, "stock")[0].decode("utf8", "replace")
            check("modeov_off simulator refuses stock and only allows the two known written values",
                  all(x in probe_text for x in ("== write level 0x5a", "NOT DONE: MODEOV_VA is not a known modeov value",
                                                "modeov_off only undoes 0x4c or 0x13")), "")
    sim = make_sim(files=files, emulate=emulator())
    hook_trial = []
    for step in ("hook", "hook", "hook_off", "hook_off"):
        s, _m, sim = simulate(step, sim)
        facts = s.results.get("k2", {}).get("result", {})
        hook_trial.append((step, facts.get("outcome")))
    check("hook install/off ladder: repeat install refuses, off restores once, repeated off is a no-op",
          hook_trial == [("hook", "DONE"), ("hook", "NOT DONE"),
                         ("hook_off", "DONE"), ("hook_off", "NOTHING TO DO")], str(hook_trial))
    sim = make_sim(files=files, emulate=emulator())
    sim.state = "stock#foreign"
    s, _m, sim = simulate("hook", sim)
    facts = s.results.get("k2", {}).get("result", {})
    check("hook simulator refuses foreign redirect/window state without repair",
          facts.get("outcome") == "NOT DONE" and sim.state == "stock#foreign", str(facts.get("outcome")))
    sim = make_sim(files=files, emulate=emulator())
    modeov_trial = []
    for step in ("modeov4c", "modeov13", "modeov_off", "modeov13", "modeov_off", "modeov_off"):
        s, _m, sim = simulate(step, sim)
        facts = s.results.get("k2", {}).get("result", {})
        modeov_trial.append((step, facts.get("outcome")))
    check("modeov control/probe/undo ladder: one modeov value at a time, stock restored, repeated undo refuses",
          modeov_trial == [("modeov4c", "DONE"), ("modeov13", "NOT DONE"), ("modeov_off", "DONE"),
                           ("modeov13", "DONE"), ("modeov_off", "DONE"), ("modeov_off", "NOT DONE")], str(modeov_trial))
    txt = canned_result("modeov13", "stock^4c")[0].decode("utf8", "replace")
    check("modeov control refuses a prior non-stock value and tells the operator to run modeov_off",
          "NOT DONE: MODEOV_VA is not stock (0x0000004c); run --modeov_off first" in txt, "")
    txt = canned_result("modeov_off", "stock^17")[0].decode("utf8", "replace")
    check("modeov_off refuses an unknown value without trying to clear it",
          "NOT DONE: MODEOV_VA is not a known modeov value (0x00000017)" in txt, "")
    sim = make_sim(files=files, emulate=emulator())
    trial = []
    for step in ("ve19w27", "ve19tall", "ve19w27_off", "ve19tall", "ve19tall_off", "ve19w27_off", "dump"):
        s, _m, sim = simulate(step, sim)
        f = s.results.get("k2", {}).get("result", {})
        trial.append((step, f.get("outcome")))
    check("e19 w27/tall ladder: isolated write blocks tall step, undo restores stock, tall step and undo complete",
          trial == [("ve19w27", "DONE"), ("ve19tall", "NOT DONE"), ("ve19w27_off", "DONE"),
                    ("ve19tall", "DONE"), ("ve19tall_off", "DONE"),
                    ("ve19w27_off", "NOTHING TO DO"), ("dump", None)], str(trial))
    sim = make_sim(files=files, emulate=emulator())
    trail = []
    for step in ("dump", "test1", "test2", "dump", "test1", "test3", "putback", "test3", "test4", "putback", "test4", "dump", "putback", "dump"):
        s, _m, sim = simulate(step, sim)
        f = s.results.get("k2", {}).get("result", {})
        trail.append((step, f.get("verdicts", [""])[-1], f.get("outcome")))
    check("ladder on one camera: test1, test2, others refused over test2, putback, test3, test4 refused over test3, putback, test4, putback",
          trail == [("dump", "READY (stock)", None), ("test1", "READY (test 1 applied)", "DONE"), ("test2", "READY (test 2 applied)", "DONE"),
                    ("dump", "READY (test 2 applied)", None), ("test1", "READY (test 2 applied)", "NOT DONE"),
                    ("test3", "READY (test 2 applied)", "NOT DONE"), ("putback", "READY (stock)", "DONE"),
                    ("test3", "READY (test 3 applied)", "DONE"), ("test4", "READY (test 3 applied)", "NOT DONE"),
                    ("putback", "READY (stock)", "DONE"), ("test4", "READY (test 4 applied)", "DONE"),
                    ("dump", "READY (test 4 applied)", None), ("putback", "READY (stock)", "DONE"), ("dump", "READY (stock)", None)], str(trail))
    sim = make_sim(files=files, emulate=emulator())
    trail = []
    for step in ("test4", "norestart", "dump", "nocheck", "dump", "putback", "dump"):
        s, _m, sim = simulate(step, sim)
        f = s.results.get("k2", {}).get("result", {})
        trail.append((step, f.get("verdicts", [""])[-1], f.get("outcome"), (f.get("guard") or [""])[-1].split("refresh loop ")[-1]))
    check("switch ladder: test4, norestart, nocheck leave the test applied; putback clears the test and both switches",
          trail == [("test4", "READY (test 4 applied)", "DONE", "STOCK"), ("norestart", "READY (test 4 applied)", "DONE", "on, NO FORCED RESTART"),
                    ("dump", "READY (test 4 applied)", None, "on, NO FORCED RESTART"), ("nocheck", "READY (test 4 applied)", "DONE", "OFF"),
                    ("dump", "READY (test 4 applied)", None, "OFF"), ("putback", "READY (stock)", "DONE", "STOCK"),
                    ("dump", "READY (stock)", None, "STOCK")], str(trail))
    sim = make_sim(files=files, emulate=emulator())
    trail = []
    for step in ("test3", "test9", "test10", "dump", "test9", "putback", "dfelog", "dump", "putback", "dump"):
        s, _m, sim = simulate(step, sim)
        f = s.results.get("k2", {}).get("result", {})
        trail.append((step, f.get("verdicts", [""])[-1], f.get("outcome"), (f.get("guard") or [""])[-1].split("refresh loop ")[-1],
                      (f.get("dfelog") or [""])[-1].split("status print ")[-1]))
    check("v10 ladder: test9 over test3 and test10 over test9 go through and set both switches; test9 over test10 is refused; putback clears all",
          trail == [("test3", "READY (test 3 applied)", "DONE", "STOCK", "off"), ("test9", "READY (test 9 applied)", "DONE", "on, NO FORCED RESTART", "ON"),
                    ("test10", "READY (test 10 applied)", "DONE", "on, NO FORCED RESTART", "ON"), ("dump", "READY (test 10 applied)", None, "on, NO FORCED RESTART", "ON"),
                    ("test9", "READY (test 10 applied)", "NOT DONE", "on, NO FORCED RESTART", "ON"), ("putback", "READY (stock)", "DONE", "STOCK", "off"),
                    ("dfelog", "READY (stock)", "DONE", "STOCK", "ON"), ("dump", "READY (stock)", None, "STOCK", "ON"),
                    ("putback", "READY (stock)", "DONE", "STOCK", "off"), ("dump", "READY (stock)", None, "STOCK", "off")], str(trail))
    sim = make_sim(files=files, emulate=emulator())
    trail = []
    for step in ("test9", "test11", "dump", "test9", "putback", "test3", "test11", "putback", "dump"):
        s, _m, sim = simulate(step, sim)
        f = s.results.get("k2", {}).get("result", {})
        trail.append((step, f.get("verdicts", [""])[-1], f.get("outcome"), (f.get("guard") or [""])[-1].split("refresh loop ")[-1]))
    check("v11 ladder: test11 goes over test9 and over test3; test9 over test11 is refused; putback clears all",
          trail == [("test9", "READY (test 9 applied)", "DONE", "on, NO FORCED RESTART"), ("test11", "READY (test 11 applied)", "DONE", "on, NO FORCED RESTART"),
                    ("dump", "READY (test 11 applied)", None, "on, NO FORCED RESTART"), ("test9", "READY (test 11 applied)", "NOT DONE", "on, NO FORCED RESTART"),
                    ("putback", "READY (stock)", "DONE", "STOCK"), ("test3", "READY (test 3 applied)", "DONE", "STOCK"),
                    ("test11", "READY (test 11 applied)", "DONE", "on, NO FORCED RESTART"), ("putback", "READY (stock)", "DONE", "STOCK"),
                    ("dump", "READY (stock)", None, "STOCK")], str(trail))
    sim = make_sim(files=files, emulate=emulator())
    trail = []
    for step in ("test11", "test12", "dump", "test13", "putback", "test13", "test12", "putback", "dump"):
        s, _m, sim = simulate(step, sim)
        f = s.results.get("k2", {}).get("result", {})
        trail.append((step, f.get("verdicts", [""])[-1], f.get("outcome"), (f.get("guard") or [""])[-1].split("refresh loop ")[-1]))
    check("v12 ladder: test12 goes over test11 and over test13; test13 over test12 is refused; putback clears all",
          trail == [("test11", "READY (test 11 applied)", "DONE", "on, NO FORCED RESTART"), ("test12", "READY (test 12 applied)", "DONE", "on, NO FORCED RESTART"),
                    ("dump", "READY (test 12 applied)", None, "on, NO FORCED RESTART"), ("test13", "READY (test 12 applied)", "NOT DONE", "on, NO FORCED RESTART"),
                    ("putback", "READY (stock)", "DONE", "STOCK"), ("test13", "READY (test 13 applied)", "DONE", "on, NO FORCED RESTART"),
                    ("test12", "READY (test 12 applied)", "DONE", "on, NO FORCED RESTART"), ("putback", "READY (stock)", "DONE", "STOCK"),
                    ("dump", "READY (stock)", None, "STOCK")], str(trail))
    sim = make_sim(files=files, emulate=emulator())
    trail = []
    for step in ("test12", "test14", "dump", "test15", "putback", "test15", "test14", "putback", "dump"):
        s, _m, sim = simulate(step, sim)
        f = s.results.get("k2", {}).get("result", {})
        trail.append((step, f.get("verdicts", [""])[-1], f.get("outcome"), (f.get("guard") or [""])[-1].split("refresh loop ")[-1]))
    check("v13 ladder: test14 goes over test12 and over test15; test15 over test14 is refused; putback clears all",
          trail == [("test12", "READY (test 12 applied)", "DONE", "on, NO FORCED RESTART"), ("test14", "READY (test 14 applied)", "DONE", "on, NO FORCED RESTART"),
                    ("dump", "READY (test 14 applied)", None, "on, NO FORCED RESTART"), ("test15", "READY (test 14 applied)", "NOT DONE", "on, NO FORCED RESTART"),
                    ("putback", "READY (stock)", "DONE", "STOCK"), ("test15", "READY (test 15 applied)", "DONE", "on, NO FORCED RESTART"),
                    ("test14", "READY (test 14 applied)", "DONE", "on, NO FORCED RESTART"), ("putback", "READY (stock)", "DONE", "STOCK"),
                    ("dump", "READY (stock)", None, "STOCK")], str(trail))
    check("log summary: a stalled front end is named (the start that was not taken, where the link and image generators stand)",
          log_highlights(b"x.imgSGC:Last frame is not started.!.LnkSGC0:Last frame is not sta\nrted.d.HVcnt:D00941433,R3fff3fff 3fff3fff,L0035009c 0035\n009c 3fff3fff 3fff3fff,I3fff3fff 3fff3fff,N00000000v.")
          == ["imgSGC:Last frame is not started", "LnkSGC0:Last frame is not started", "link generator at line 156, column 53, image generator idle"], "")
    sim = make_sim(files=files, emulate=emulator())
    trail = []
    for step in ("test16", "dump", "test17", "putback", "test17", "test16", "test12", "putback", "dump"):
        s, _m, sim = simulate(step, sim)
        f = s.results.get("k2", {}).get("result", {})
        trail.append((step, f.get("verdicts", [""])[-1], f.get("outcome"), (f.get("guard") or [""])[-1].split("refresh loop ")[-1]))
    check("v14 ladder: test16 and test17 go on a stock camera only; neither goes over the other, and test12 does not go over them",
          trail == [("test16", "READY (test 16 applied)", "DONE", "on, NO FORCED RESTART"), ("dump", "READY (test 16 applied)", None, "on, NO FORCED RESTART"),
                    ("test17", "READY (test 16 applied)", "NOT DONE", "on, NO FORCED RESTART"), ("putback", "READY (stock)", "DONE", "STOCK"),
                    ("test17", "READY (test 17 applied)", "DONE", "on, NO FORCED RESTART"), ("test16", "READY (test 17 applied)", "NOT DONE", "on, NO FORCED RESTART"),
                    ("test12", "READY (test 17 applied)", "NOT DONE", "on, NO FORCED RESTART"), ("putback", "READY (stock)", "DONE", "STOCK"),
                    ("dump", "READY (stock)", None, "STOCK")], str(trail))
    s, _m, sim = simulate("dump", make_sim(files=files, emulate=emulator()))
    f = s.results.get("k2", {}).get("result", {})
    check("dump: TV system reported, kernel log saved",
          f.get("tv_system") == "59.94 (slot 28)" and f.get("klog_bytes", 0) > 0, str({k: f.get(k) for k in ("tv_system", "klog_bytes")}))
    check("dump: both areas of the camera's own log saved, the front end's lines picked out",
          f.get("camlog_first_bytes", 0) > 0 and f.get("camlog_last_bytes", 0) > 0 and any("DrvSgc0Start" in ln for ln in f.get("log_lines", []))
          and any(ln.startswith("HVcyc:") for ln in f.get("log_lines", [])), str(f.get("log_lines")))
    sfmc_good = f.get("sfmc_enc_timing")
    bad_sample = (
        b"m3og m3og_v14 level dump for ILCE-7M3 4.04\n== sfmc_enc_timing\n"
        b"hit phys 0x048006b0 comp_phys 0x04800000 fileformat 0x00000006 f1f8 0x50 f200 0x20 f1f9 0x00 f1fa 0x01 f1fb 0x00 "
        b"w39c 0x00000000 w3a0 0x00000000 b3a4 0x01 w 0 h 0 fps 0 codec 0x00 src48 0x00 src34 0x00 sig FAIL xcheck FAIL\n"
        b"sfmc_enc_timing summary hits 1 sig_pass 0 sig_fail 1\n== done, bytes before this line: 0x00000100\n"
    )
    sfmc_bad = parse_result(bad_sample, "dump").get("sfmc_enc_timing")
    check("dump: sfmc_enc_timing decodes fileformat (0x05->XAVCS_MP4, 0x06->XAVC_MXF_L, 0x0f->HEVC_MP4) and rejects sig FAIL",
          sfmc_good and sfmc_good["sig_pass"] == 1 and sfmc_good["instances"][0]["stream_name"] == "XAVCS_MP4"
          and decode_fileformat(0x06) == (5, "XAVC_MXF_L") and decode_fileformat(0x0f) == (14, "HEVC_MP4")
          and sfmc_bad and sfmc_bad["sig_pass"] == 0 and sfmc_bad["sig_fail"] == 1 and not sfmc_bad["instances"][0]["sig_ok"],
          str((sfmc_good, sfmc_bad)))
    # 2. the order of a session
    s, _m, sim = simulate("test1", make_sim(files=files))
    seq = sent(s)
    k = [n for n, _p in seq]
    w = k.index("SET_FILE2")
    check("order: READ_HASP, MOUNT, known answer before anything else",
          seq[0] == ("READ_HASP", b"\x00") and seq[1] == ("JIRITSU_MOUNT", MOUNT_WORK_AREA) and seq[2] == ("SET_FILE_PATH", b"\x00" + KNOWN_PATH))
    check("order: the library path is selected right before the write, deleted right after",
          seq[w - 1] == ("SET_FILE_PATH", b"\x00" + LIB_PATH) and seq[w + 1] == ("SET_FILE_PATH", b"\x00" + LIB_PATH) and k[w + 2] == "FILE_DELETE2")
    # 3. leftovers and refusals before any write
    s, _m, sim = simulate("test1", make_sim(files={**files, "/tmp/jiritsu/libJit.so": library("dump")}))
    check("own library left from an aborted run: deleted first, then the run goes on",
          "stopped" not in s.results and s.results["k2"].get("old_library_delete", {}).get("gone") and sim.loads == 1)
    s, _m, sim = simulate("test1", make_sim(files={**files, "/tmp/jiritsu/libJit.so": b"\x7fELF someone else's"}))
    check("a foreign libJit.so: stop, left alone, nothing written",
          "NOT one of this kit's" in s.results.get("stopped", "") and "SET_FILE2" not in [n for n, _ in sent(s)]
          and sim.fs.get("/tmp/jiritsu/libJit.so") == b"\x7fELF someone else's" and ends_cleanly(s, sim))
    s, _m, sim = simulate("dump", make_sim(files={**files, "/tmp_network/m3og_result.txt": b"old result"}))
    check("an earlier result: saved as old_result_0.txt and deleted, then the run goes on",
          "stopped" not in s.results and "old_result_0.txt" in s.files and s.results["k2"].get("result_found"))
    s, _m, sim = simulate("test2", make_sim(files={**files, "/tmp/jbusy": b""}))
    check("/tmp/jbusy present: stop, nothing written", "jbusy" in s.results.get("stopped", "") and sim.loads == 0 and ends_cleanly(s, sim))
    s, _m, sim = simulate("test2", make_sim(files={"/usr/share/pmbp/DeviceInfo.xml": b"<other/>"}))
    check("DeviceInfo.xml differs: stop after the known answer, nothing written",
          "DeviceInfo.xml is not the 4.04 file" in s.results.get("stopped", "") and len(sent(s)) == 5 and ends_cleanly(s, sim))
    s, _m, sim = simulate("test2", make_sim(files=files, mount_ok=False))
    check("work partition will not mount: stop at the known answer, unmount and stop still sent",
          "0x10000004" in s.results.get("stopped", "") and sim.loads == 0 and ends_cleanly(s, sim))
    # 4. failures after the write
    s, _m, sim = simulate("test1", make_sim(files=files, load_status=ST_LOAD_FAILED))
    check("library written but not loaded: deleted anyway, stops with no result",
          "no result file" in s.results.get("stopped", "") and "/tmp/jiritsu/libJit.so" not in sim.fs and ends_cleanly(s, sim))
    probe = Mock()
    probe.readHasp.return_value = b""
    answers = [bytes(4),                                                        # MOUNT
               bytes(4), bytes(4) + known,                                      # known answer
               bytes(4), struct.pack("<I", ST_NO_FILE),                         # library absent
               bytes(4), struct.pack("<I", ST_NO_FILE), bytes(4), struct.pack("<I", ST_NO_FILE),   # no results
               bytes(4), struct.pack("<I", ST_NO_FILE),                         # not busy
               bytes(4), OSError("cable pulled"),                               # select, then the write fails
               bytes(4), bytes(4), bytes(4), struct.pack("<I", ST_NO_FILE),     # delete + confirm
               bytes(4)]                                                        # unmount
    probe._sendAdjustControlPacket.side_effect = answers
    session = c.Session("sim", write=False, test=TEST)
    with contextlib.redirect_stdout(io.StringIO()):
        try:
            body(session, probe, "test1", library("test1"))
        except c.StopTest as exc:
            session.results["stopped"] = str(exc)
    calls = probe._sendAdjustControlPacket.call_args_list
    check("the write gets no answer: the library is still deleted, then unmount",
          "no answer" in session.results.get("stopped", "") and calls[-1].args == (0x1001, MOUNT, UNMOUNT_WORK_AREA)
          and any(cl.args[1] == FILE_DELETE2 for cl in calls))
    # 5. the guard
    lib = library("test1")
    g_rules = rules(lib)
    adj = lambda code, payload, cat=0x1001: struct.pack("<HH", cat, code) + payload   # noqa: E731
    for label, pfunc, data in (
            ("SET_FILE2 of other bytes", c.PFUNC_ADJUST, adj(SET_FILE2, b"\x00\xff\x00" + lib[:-1] + bytes([lib[-1] ^ 1]))),
            ("SET_FILE2 of another kit's pinned library", c.PFUNC_ADJUST, adj(SET_FILE2, b"\x00\xff\x00" + library("test2"))),
            ("format (0x4003)", c.PFUNC_ADJUST, adj(0x4003, b"\x00")),
            ("MOUNT of the memory card (area 1)", c.PFUNC_ADJUST, adj(MOUNT, b"\x01\x00")),
            ("Jiritsu MODE (0x4001)", c.PFUNC_ADJUST, adj(0x4001, b"\x00")),
            ("Jiritsu START (0x4004)", c.PFUNC_ADJUST, adj(0x4004, b"\x00")),
            ("Jiritsu FIRMUP (0x4006)", c.PFUNC_ADJUST, adj(0x4006, b"\x00")),
            ("old SET_FILE (0x4007)", c.PFUNC_ADJUST, adj(0x4007, b"\x00")),
            ("backup read (0x603/5)", c.PFUNC_ADJUST, adj(0x0005, b"\x01", 0x0603)),
            ("SET_FILE_PATH to an unlisted path", c.PFUNC_ADJUST, adj(SET_FILE_PATH, b"\x00../../etc/passwd")),
            ("memory dump packet type 0xff03", 0xFF03, struct.pack("<HH", 0, 0) + b"\x00")):
        try:
            c.classify_service_packet(pfunc, data, g_rules)
            check("guard refuses %s" % label, False, "was allowed")
        except c.GuardRefusal:
            check("guard refuses %s" % label, True)

    def stateful(fn):
        sim = make_sim(files=files)
        sim.rules = g_rules
        session = c.Session("sim", write=False, test=TEST)
        try:
            with contextlib.redirect_stdout(io.StringIO()):
                service_session(session, sim, lambda cam: (command(cam, MOUNT, MOUNT_WORK_AREA), fn(cam)), lib)
        except c.GuardRefusal as exc:
            return str(exc), sim
        return None, sim
    why, sim = stateful(lambda cam: (select(cam, RESULT_PATHS[0]), command(cam, SET_FILE2, b"\x00\xff\x00" + lib)))
    check("guard refuses SET_FILE2 onto a result path", why and "SET_FILE2 when" in why and sim.loads == 0)
    why, sim = stateful(lambda cam: (select(cam, LIB_PATH), command(cam, SET_FILE2, b"\x00\xff\x00" + lib),
                                     select(cam, LIB_PATH), command(cam, SET_FILE2, b"\x00\xff\x00" + lib)))
    check("guard refuses a second SET_FILE2 in one session", why and "second file write" in why and sim.loads == 1)
    why, sim = stateful(lambda cam: (select(cam, KNOWN_PATH), command(cam, FILE_DELETE2, b"\x00\xff")))
    check("guard refuses FILE_DELETE2 of DeviceInfo.xml", why and "FILE_DELETE2 when" in why and "/usr/share/pmbp/DeviceInfo.xml" in sim.fs)
    # 6. pins
    check("every step's library is the pinned build and fits one packet", all(len(library(s)) <= LIB_MAX for s in STEPS))
    # 7. dry run
    lines, _s, _sim = dry_run_lines("test2")
    txt = "\n".join(lines)
    check("dry run (test2) shows the mount, the write of libJit_m3og_test2.so, the deletes and the unmount",
          txt.count("JIRITSU_MOUNT") == 2 and "SET_FILE2: " in txt and STEPS["test2"][0] in txt and txt.count("FILE_DELETE2") == 2
          and txt.index("mount the work partition") < txt.index("SET_FILE2") < txt.index("unmount it"))
    print("\n%d failed" % len(failures))
    return not failures


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("step", nargs="?", choices=sorted(STEPS))
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--dry-run", action="store_true")
    mode.add_argument("--selftest", action="store_true")
    mode.add_argument("--list", action="store_true")
    mode.add_argument("--go", action="store_true")
    parser.add_argument("--firmware-shown", help="the version the camera's menu shows (must be 4.04)")
    parser.add_argument("--yes", action="store_true", help="do not ask before a step that writes")
    parse_hex_int = lambda value: int(value, 0)
    parser.add_argument("--start", type=parse_hex_int, help="sweep start VA (integer, e.g. 0x6481b300)")
    parser.add_argument("--size", type=parse_hex_int, help="sweep size in bytes (1..0x400000)")
    parser.add_argument("--needle", type=parse_hex_int, help="32-bit little-endian word value to find")
    parser.add_argument("--write", "--writes", dest="write", action="store_true",
                        help="request a write; all new coverage steps reject this before device access")
    args = parser.parse_args()

    if args.selftest:
        sys.exit(0 if selftest() else 1)
    if args.list:
        c.use_pmca()
        session = c.Session("list", write=False, test=TEST)
        c.print_pnp(session, "now")
        try:
            msc, senser = s2.libusb_devices()
        except c.StopTest as exc:
            print(exc)
            return
        print("libusb sees: %d Sony mass-storage device(s) %s, %d Sony service device(s) %s"
              % (len(msc), ["%04x:%04x" % (d.idVendor, d.idProduct) for d in msc], len(senser), ["%04x:%04x" % (d.idVendor, d.idProduct) for d in senser]))
        print("Nothing was sent to any device.")
        return
    if not args.step:
        parser.error("name a step: dump, test1 to test24, norestart, nocheck, dfelog, putback, vheight, ve19, ve22, ve19h, ve19ht, ve19w27, ve19tall, hook, modeov4c, modeov13, modeov_off, tail_pre, tail_pre_2, liro_shm, liro_code, tail_post, tail_post_2, context or sweep (plus matching _off steps)")
    try:
        reject_write_request(args.step, args.write)
    except ValueError as exc:
        raise SystemExit(str(exc))
    supplied_sweep_args = (args.start, args.size, args.needle)
    if args.step == "sweep":
        if any(value is None for value in supplied_sweep_args):
            parser.error("sweep requires all three caller parameters: --start, --size and --needle")
        try:
            sweep_args = validate_sweep_args(supplied_sweep_args)
        except ValueError as exc:
            parser.error(str(exc))
    else:
        if any(value is not None for value in supplied_sweep_args):
            parser.error("--start, --size and --needle are only valid with the sweep step")
        sweep_args = None
    lib = library(args.step, sweep_args)
    if args.dry_run:
        lines, _s, _sim = dry_run_lines(args.step, sweep_args)
        print("Kit 2, step %s (%s), would send in this order (simulated camera):" % (args.step, STEPS[args.step][3]))
        print("\n".join(lines))
        return
    if (args.firmware_shown or "").strip() != EXPECTED_FIRMWARE:
        raise SystemExit("This kit is for an %s on firmware %s only. Pass --firmware-shown with the version the camera's menu shows "
                         "(MENU > Setup > Version)." % (EXPECTED_MODEL, EXPECTED_FIRMWARE))
    if STEPS[args.step][2] and not args.yes:
        print("Step %s: %s" % (args.step, STEPS[args.step][3]))
        print("It changes the camera's working memory (RAM) until a restart, a battery pull or the put-back step. Nothing is flashed.")
        if input("Type YES to go on: ").strip() != "YES":
            raise SystemExit("Not confirmed. Nothing was sent.")
    with c.Session(args.step, test=TEST) as session:
        session.results.update(kit=KIT, step=args.step, firmware_shown_on_camera=args.firmware_shown)
        inner = s2.connect(session)
        model = (session.results.get("msc_inquiry") or {}).get("model")
        if model is not None:
            session.say("Mass-storage INQUIRY model text: %r" % model)
        try:
            service_session(session, inner, lambda cam: body(session, cam, args.step, lib), lib)
        finally:
            c.wait_for_mass_storage(session, "after the stop request")


if __name__ == "__main__":
    main()
