"""A7 III (ILCE-7M3, firmware 4.04) K3 slog3_ext RAM-only patcher & verifier.

Reuses CT1 service/USB transport and guard machinery with SHA-256-pinned
single-packet ARM helper libraries built from helper/slog3_ext.c:

  check    READ-ONLY. Verifies av-cam 4.04 identity, the .data gamma pointer at
           0x6472949c -> 0x63e7d90c, fixed header/tail SHA-256, and reports the
           live [65..95] S-Log3 LUT slice at 0x63e7d98e (STOCK / SLOG3_EXT).
  apply    RAM-ONLY WRITE (62 bytes at .rodata 0x63e7d98e / phys 0x03e7d98e).
           Replaces Sony's stock highlight roll-off/803 clip ([65..95] = 671..803)
           with true unclipped S-Log3 continuation (672..887 in 10-bit Q6),
           verified immediately by read-back.
  putback  RAM-ONLY WRITE. Restores the 62 stock 4.04 bytes at 0x63e7d98e and
           reads back to confirm.

Nothing is written to NAND; a 10-second battery pull or putback reverts RAM.

  python3 -I -B slog3_ext.py --selftest
  python3 -I -B slog3_ext.py check --dry-run
  python3 -I -B slog3_ext.py --list
  python3 -I -B slog3_ext.py check --go --firmware-shown 4.04
  python3 -I -B slog3_ext.py apply --go --firmware-shown 4.04
  python3 -I -B slog3_ext.py putback --go --firmware-shown 4.04
"""
import argparse
import contextlib
import hashlib
import io
import json
import os
import struct
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "CT1_usb_first_contact"))
import ct1_common as c                 # noqa: E402
import ct1_stage2_service as s2        # noqa: E402

KIT = "m3_slog3_ext_v1"
TEST = "M3K3"
EXPECTED_MODEL = "ILCE-7M3"
EXPECTED_FIRMWARE = "4.04"
HELPER = HERE / "helper"
c.PREDICTIONS = HERE.parent / "K2_open_gate" / "predictions.json"
KNOWN = json.loads((HERE.parent / "K1_readonly" / "expected_404.json").read_text(encoding="utf-8"))["files"]["/usr/share/pmbp/DeviceInfo.xml"]

STEPS = {
    "check": ("libJit_slog3_check.so", "11459a87ed0fb20c4fe38b0089e269d80f246064b302ae9422d3b4ba46d0ca52", False,
              "read-only check of av-cam 4.04 identity and S-Log3 LUT (0x63e7d98e)"),
    "apply": ("libJit_slog3_apply.so", "9dba43e30227a1c3570cffafd3b06f6ee3eadece574371f05bac224b40953e30", True,
              "apply unclipped S-Log3 LUT extension [65..95] (672..887 in Q6, 62 bytes at 0x63e7d98e)"),
    "putback": ("libJit_slog3_putback.so", "3a59c32be9364baba995bcbd1dd7fa0343806cef9f5cb2b321675630fe00671f", True,
                "restore stock 4.04 S-Log3 LUT bytes (62 bytes at 0x63e7d98e)"),
}
PINNED = {sha for _n, sha, _w, _t in STEPS.values()}
LIB_MAX = 65520

SET_FILE_PATH, SET_FILE2, GET_FILE2, FILE_DELETE2, MOUNT = 0x400F, 0x4010, 0x4011, 0x4012, 0x4002
MOUNT_WORK_AREA, UNMOUNT_WORK_AREA = b"\x00\x00", b"\x00\x01"
KNOWN_PATH = b"../../usr/share/pmbp/DeviceInfo.xml"
LIB_PATH = b"/tmp/jiritsu/libJit.so"
RESULT_PATHS = (b"../../tmp_network/m3og_result.txt", b"m3og_result.txt")
BUSY_PATH = b"../../tmp/jbusy"
PATHS = (KNOWN_PATH, LIB_PATH, BUSY_PATH) + RESULT_PATHS

ST_OK, ST_LOAD_FAILED, ST_UNMOUNTED, ST_NO_FILE, ST_BUSY = 0, 0x10000000, 0x10000004, 0x10000006, 0x10000011
STATUS_TEXT = {ST_OK: "ok", ST_LOAD_FAILED: "written, but the camera could not load it", ST_UNMOUNTED: "work partition not mounted",
               ST_NO_FILE: "no such file", ST_BUSY: "refused: /tmp/jbusy exists", 0x10000008: "open failed",
               0x10000009: "write error", 0x1000000A: "read error", 0x10000201: "request refused as malformed"}


def text(status):
    return "no status" if status is None else "0x%08x (%s)" % (status, STATUS_TEXT.get(status, "unknown status"))


def library(step):
    name, sha, _w, _t = STEPS[step]
    path = HELPER / name
    if not path.is_file():
        raise SystemExit("%s is missing from this kit. Nothing was sent." % name)
    data = path.read_bytes()
    if c.sha256(data) != sha or not 0 < len(data) <= LIB_MAX:
        raise SystemExit("%s is not the pinned build (SHA-256 %s, %d bytes). Nothing was sent." % (name, c.sha256(data), len(data)))
    return data


def rules(lib):
    return {
        (c.PFUNC_PRODUCT_INFO, 0x0000, 0x001F): ("READ_HASP", lambda p: p == b"\x00"),
        (c.PFUNC_ADJUST, 0x1001, MOUNT): ("JIRITSU_MOUNT", lambda p: p in (MOUNT_WORK_AREA, UNMOUNT_WORK_AREA)),
        (c.PFUNC_ADJUST, 0x1001, SET_FILE_PATH): ("SET_FILE_PATH", lambda p: p[:1] == b"\x00" and p[1:] in PATHS),
        (c.PFUNC_ADJUST, 0x1001, GET_FILE2): ("GET_FILE2", lambda p: p == b"\x00\xff\x00"),
        (c.PFUNC_ADJUST, 0x1001, SET_FILE2): ("SET_FILE2", lambda p: p == b"\x00\xff\x00" + lib and c.sha256(p[3:]) in PINNED),
        (c.PFUNC_ADJUST, 0x1001, FILE_DELETE2): ("FILE_DELETE2", lambda p: p == b"\x00\xff"),
    }


class Guard(c.ServiceGuard):
    def __init__(self, device, session, rule_list, lib):
        super().__init__(device, session, rule_list)
        self._big = len(lib) + 7
        self.writes = 0

    def _send(self, pFunc, data, _oData):
        if len(data) > 0x1000 and len(data) != self._big:
            raise c.GuardRefusal("a %d-byte service packet that is not the pinned library" % len(data))
        device = self._device
        header = struct.pack(c.SENSER_HEADER, len(data), pFunc, device._sequence, 0, 0, 0, 0)
        device.driver.write(header + bytes(data))
        response, out = c.read_service_answer(device.driver, device._sequence, self.session.log)
        device._sequence += 1
        return response, out

    def send(self, pFunc, data, oData=None):
        name = c.classify_service_packet(pFunc, data, self.rules)
        if name == "SET_FILE2":
            if self._path_set != LIB_PATH:
                raise c.GuardRefusal("SET_FILE2 when path is not %s" % LIB_PATH.decode())
            if self.writes:
                raise c.GuardRefusal("a second file write in one session")
            self.writes += 1
        if name == "FILE_DELETE2" and self._path_set not in (LIB_PATH,) + RESULT_PATHS:
            raise c.GuardRefusal("FILE_DELETE2 on unlisted path")
        return super().send(pFunc, data, oData)


def service_session(session, inner, fn, lib):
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
        fn(SonySenserCamera(device))
    finally:
        auth.stop()
        session.say("Stop request sent")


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
    select(camera, path)
    status, data = command(camera, GET_FILE2, b"\x00\xff\x00")
    if status == ST_OK:
        return True, data
    if status == ST_NO_FILE:
        return False, b""
    raise c.StopTest("reading %s: status %s" % (path.decode(), text(status)))


def delete(session, camera, path, out, key):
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
    out = session.results["k3"] = {"step": step, "library": STEPS[step][0], "library_bytes": len(lib),
                                   "library_sha256": c.sha256(lib), "library_sent": False}
    hasp = camera.readHasp()
    session.save_bytes("hasp.bin", hasp)
    session.say("Mounting the service work area (Jiritsu MOUNT)")
    jiritsu_mount(session, camera, MOUNT_WORK_AREA, "mount")
    try:
        run_steps(session, camera, step, lib, out)
    finally:
        session.say("Unmounting the service work area (Jiritsu MOUNT, unmount form)")
        jiritsu_mount(session, camera, UNMOUNT_WORK_AREA, "unmount")


def run_steps(session, camera, step, lib, out):
    there, data = read(camera, KNOWN_PATH)
    if not there or (len(data), c.sha256(data)) != (KNOWN["bytes"], KNOWN["sha256"]):
        raise c.StopTest("DeviceInfo.xml is not the 4.04 file; nothing else is sent")
    session.say("Known-answer read: DeviceInfo.xml equals the 4.04 file")

    there, data = read(camera, LIB_PATH)
    if there:
        if c.sha256(data) not in PINNED:
            raise c.StopTest("a foreign libJit.so is on the service partition; left alone, nothing written.")
        session.say("Cleaning leftover pinned libJit.so from earlier run")
        if not delete(session, camera, LIB_PATH, out, "old_library_delete").get("gone"):
            raise c.StopTest("old library could not be deleted; nothing written")

    for k, path in enumerate(RESULT_PATHS):
        there, old = read(camera, path)
        if there:
            session.save_bytes("old_result_%d.txt" % k, old)
            if not delete(session, camera, path, out, "old_result_delete_%d" % k).get("gone"):
                raise c.StopTest("old result file could not be deleted; nothing written")

    if read(camera, BUSY_PATH)[0]:
        raise c.StopTest("/tmp/jbusy exists; nothing written.")
    session.say("Checks passed: no library, no result file, not busy")

    select(camera, LIB_PATH)
    session.say("Sending %s (%d bytes): camera writes and loads it" % (STEPS[step][0], len(lib)))
    out["library_sent"] = True
    status = None
    try:
        status, _ = command(camera, SET_FILE2, b"\x00\xff\x00" + lib)
    except c.GuardRefusal:
        out["library_sent"] = False
        raise
    except Exception as exc:
        out["write_error"] = c.exc_detail(exc)
        session.say("Write got no answer (%s)" % out["write_error"])
    out["write_status"] = status
    if "write_error" not in out:
        session.say("Write and load: status %s" % text(status))

    rec = delete(session, camera, LIB_PATH, out, "library_delete")
    session.say("Confirmed: /tmp/jiritsu/libJit.so is gone again" if rec.get("gone") else "!! /tmp/jiritsu/libJit.so deletion uncertain")
    if "write_error" in out:
        raise c.StopTest("write got no answer; result not read")

    found = None
    for k, path in enumerate(RESULT_PATHS):
        there, result = read(camera, path)
        if there:
            found = (k, path, result)
            break
    if not found:
        raise c.StopTest("no result file created (write status %s)" % text(status))
    _k, path, result = found
    out["result_found"] = path.decode()
    session.save_bytes("m3og_result.txt", result)
    facts = out["result"] = parse_result(result, step)
    del_res = delete(session, camera, path, out, "result_delete")
    session.say("Result read (%d bytes) and %s" % (len(result), "deleted" if del_res.get("gone") else "NOT deleted"))
    for line in result.decode("utf8", "replace").splitlines():
        session.say("  " + line)
    if facts["outcome"] and facts["outcome"] not in ("DONE", "NOTHING TO DO"):
        session.say("WARNING: outcome = %s" % facts["outcome"])


def parse_result(data, step):
    t = data.decode("utf8", "replace")
    lines = t.splitlines()
    pick = lambda s: next((ln for ln in lines if ln.startswith(s)), None)  # noqa: E731
    states = [ln.split(" ", 1)[1] for ln in lines if ln.startswith("STATE ")]
    outcome = None
    if STEPS[step][2]:
        outcome = ("DONE" if pick("DONE: ") else "NOTHING TO DO" if pick("NOTHING TO DO:") else "NOT DONE" if pick("NOT DONE:") else "UNKNOWN")
    return {
        "bytes": len(data),
        "sha256": hashlib.sha256(data).hexdigest(),
        "header_ok": bool(lines) and lines[0].startswith("slog3_ext_v1 mode %s for ILCE-7M3 4.04" % step),
        "complete": any(ln.startswith("== done") for ln in lines[-3:]),
        "states": states,
        "final_state": states[-1] if states else None,
        "outcome": outcome,
        "verdict": next((ln for ln in lines if ln.startswith("VERDICT ")), None),
    }


def make_sim(files, result_payload=b""):
    from unittest.mock import Mock
    sim = Mock()
    sim.fs = dict(files)
    sim.path = None
    sim.mounted = False
    sim.loads = 0
    sim.seq = 0
    sim.rules = None

    def read_hasp():
        return b"SIM_HASP"

    def send_adj(cat, code, payload):
        assert cat == 0x1001
        if sim.rules is not None:
            c.classify_service_packet(c.PFUNC_ADJUST, struct.pack("<HH", cat, code) + payload, sim.rules)
        if code == MOUNT:
            sim.mounted = (payload == MOUNT_WORK_AREA)
            return struct.pack("<I", ST_OK)
        if code == SET_FILE_PATH:
            assert payload[:1] == b"\x00"
            p = payload[1:].decode()
            if not p.startswith("/"):
                p = "/tmp/jiritsu/" + p
            sim.path = os.path.normpath(p)
            return struct.pack("<I", ST_OK)
        if code == GET_FILE2:
            if sim.path in sim.fs:
                return struct.pack("<I", ST_OK) + sim.fs[sim.path]
            return struct.pack("<I", ST_NO_FILE)
        if code == SET_FILE2:
            assert payload[:3] == b"\x00\xff\x00"
            sim.fs[sim.path] = payload[3:]
            sim.loads += 1
            if result_payload:
                sim.fs["/tmp_network/m3og_result.txt"] = result_payload
            return struct.pack("<I", ST_OK)
        if code == FILE_DELETE2:
            if sim.path in sim.fs:
                del sim.fs[sim.path]
                return struct.pack("<I", ST_OK)
            return struct.pack("<I", ST_NO_FILE)
        raise AssertionError("unexpected code 0x%x" % code)

    sim.readHasp.side_effect = read_hasp
    sim._sendAdjustControlPacket.side_effect = send_adj
    return sim


def selftest():
    print("slog3_ext selftest")
    for step in STEPS:
        lib = library(step)
        print(f"  [PASS] pinned {step}: {len(lib)} bytes sha={c.sha256(lib)[:16]}...")

    # Guard refusal tests
    lib = library("apply")
    g_rules = rules(lib)
    adj = lambda code, payload, cat=0x1001: struct.pack("<HH", cat, code) + payload  # noqa: E731
    for label, pfunc, data in (
        ("SET_FILE2 mutated byte", c.PFUNC_ADJUST, adj(SET_FILE2, b"\x00\xff\x00" + lib[:-1] + bytes([lib[-1] ^ 1]))),
        ("SET_FILE2 wrong path /tmp/evil", c.PFUNC_ADJUST, adj(SET_FILE_PATH, b"\x00../../etc/passwd")),
        ("MOUNT card area 1", c.PFUNC_ADJUST, adj(MOUNT, b"\x01\x00")),
    ):
        try:
            c.classify_service_packet(pfunc, data, g_rules)
            raise AssertionError("guard allowed %s" % label)
        except c.GuardRefusal:
            print(f"  [PASS] guard refused {label}")

    # Result parser checks
    sample_apply = (
        b"slog3_ext_v1 mode apply for ILCE-7M3 4.04\n"
        b"== before\nSTATE STOCK\n"
        b"== write apply\nDONE: 0x0000003e bytes written and read back\n"
        b"== after\nSTATE SLOG3_EXT\n== done, bytes before this line: 0x00000100\n"
    )
    f = parse_result(sample_apply, "apply")
    assert f["header_ok"] and f["complete"] and f["outcome"] == "DONE" and f["final_state"] == "SLOG3_EXT"
    print("  [PASS] parse_result(apply) decoded DONE -> SLOG3_EXT")

    sample_check = (
        b"slog3_ext_v1 mode check for ILCE-7M3 4.04\n"
        b"== before\nSTATE STOCK\nVERDICT READY\n== done, bytes before this line: 0x00000080\n"
    )
    f2 = parse_result(sample_check, "check")
    assert f2["header_ok"] and f2["complete"] and f2["final_state"] == "STOCK" and f2["verdict"] == "VERDICT READY"
    print("  [PASS] parse_result(check) decoded VERDICT READY / STOCK")

    # End-to-end simulated body() checks (refusals + clean apply)
    class FakeCam:
        def __init__(self, sim):
            self.sim = sim
        def readHasp(self):
            return self.sim.readHasp()
        def _sendAdjustControlPacket(self, cat, code, payload):
            return self.sim._sendAdjustControlPacket(cat, code, payload)

    saved_known = dict(KNOWN)
    try:
        xml_bytes = b"<DeviceInfo/>"
        KNOWN["bytes"] = len(xml_bytes)
        KNOWN["sha256"] = c.sha256(xml_bytes)

        # Foreign libJit.so must stop with nothing written
        sim = make_sim({"/usr/share/pmbp/DeviceInfo.xml": xml_bytes, "/tmp/jiritsu/libJit.so": b"\x7fELFother"})
        sim.rules = g_rules
        s = c.Session("sim_foreign", write=False, test=TEST)
        with contextlib.redirect_stdout(io.StringIO()):
            try:
                body(s, FakeCam(sim), "apply", lib)
                raise AssertionError("foreign libJit.so was not stopped")
            except c.StopTest as exc:
                assert "foreign libJit.so" in str(exc) and sim.loads == 0
        print("  [PASS] simulated foreign libJit.so refused (0 loads)")

        # Clean apply session
        sim = make_sim({"/usr/share/pmbp/DeviceInfo.xml": xml_bytes}, result_payload=sample_apply)
        sim.rules = g_rules
        s = c.Session("sim_apply", write=False, test=TEST)
        with contextlib.redirect_stdout(io.StringIO()):
            body(s, FakeCam(sim), "apply", lib)
        assert sim.loads == 1 and "/tmp/jiritsu/libJit.so" not in sim.fs and "/tmp_network/m3og_result.txt" not in sim.fs
        assert s.results["k3"]["result"]["final_state"] == "SLOG3_EXT"
        print("  [PASS] simulated apply lifecycle clean (upload, result parsed, cleaned up)")
    finally:
        KNOWN.clear()
        KNOWN.update(saved_known)

    print("SELFTEST PASS")
    return True


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("step", nargs="?", choices=sorted(STEPS))
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--dry-run", action="store_true")
    mode.add_argument("--selftest", action="store_true")
    mode.add_argument("--list", action="store_true")
    mode.add_argument("--go", action="store_true")
    parser.add_argument("--firmware-shown", help="version shown in camera MENU > Setup > Version (must be 4.04)")
    parser.add_argument("--yes", action="store_true", help="do not prompt before a step that writes")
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
        return
    if not args.step:
        parser.error("name the step: check, apply, or putback")
    lib = library(args.step)
    if args.dry_run:
        print("K3 slog3_ext step %s (%s):" % (args.step, STEPS[args.step][3]))
        print("  1. Connect & auth Sony Senser service mode, READ_HASP, JIRITSU_MOUNT")
        print("  2. Verify /usr/share/pmbp/DeviceInfo.xml == 4.04, no foreign libJit.so, no /tmp/jbusy")
        print("  3. SET_FILE2 /tmp/jiritsu/libJit.so (%s, %d bytes, sha256=%s)" % (STEPS[args.step][0], len(lib), STEPS[args.step][1]))
        print("  4. FILE_DELETE2 library, read+delete result, unmount, stop service mode")
        return
    if (args.firmware_shown or "").strip() != EXPECTED_FIRMWARE:
        raise SystemExit("This tool is for an %s on firmware %s only. Pass --firmware-shown 4.04." % (EXPECTED_MODEL, EXPECTED_FIRMWARE))
    if STEPS[args.step][2] and not args.yes:
        print("Step %s: %s" % (args.step, STEPS[args.step][3]))
        print("It modifies working memory (RAM) only until reboot, 10s battery pull, or putback. Nothing is flashed.")
        if input("Type YES to go on: ").strip() != "YES":
            raise SystemExit("Not confirmed. Nothing was sent.")
    with c.Session(args.step, test=TEST) as session:
        session.results.update(kit=KIT, step=args.step, firmware_shown_on_camera=args.firmware_shown)
        inner = s2.connect(session)
        try:
            service_session(session, inner, lambda cam: body(session, cam, args.step, lib), lib)
        finally:
            import time
            time.sleep(3)
            c.print_pnp(session, "after the stop request")


if __name__ == "__main__":
    main()
