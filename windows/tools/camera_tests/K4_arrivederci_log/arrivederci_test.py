#!/usr/bin/env python3
"""Stage the A7M3 FW 4.04 RAM pack, then fetch Arrivederci's runtime log.

Staging uses the repository's guarded CT1 USB transport. The camera menu
toggles remain manual; this script later reads the resulting log.

Examples:
  python3 -I -B arrivederci_test.py --dry-run
  python3 -I -B arrivederci_test.py --list
  python3 -I -B arrivederci_test.py --run-pack --pack /path/to/test-pack.zip --firmware-shown 4.04
  python3 -I -B arrivederci_test.py --collect --firmware-shown 4.04
"""
from __future__ import annotations

import argparse
from contextlib import nullcontext
import hashlib
import json
import os
import struct
import sys
import tempfile
import time
from pathlib import Path, PurePosixPath, PureWindowsPath
from zipfile import ZipFile, is_zipfile

HERE = Path(__file__).resolve().parent
CT1_DIR = HERE.parent / "CT1_usb_first_contact"
K1_DIR = HERE.parent / "K1_readonly"
sys.path.insert(0, str(CT1_DIR))

import ct1_common as c  # noqa: E402
import ct1_stage2_service as s2  # noqa: E402
import ct1_compare  # noqa: E402

TEST = "M3ARR"
EXPECTED_MODEL = "ILCE-7M3"
EXPECTED_FIRMWARE = "4.04"
DEVICEINFO_PATH = b"../../usr/share/pmbp/DeviceInfo.xml"
DEVICEINFO_EXPECTED = json.loads(
    (K1_DIR / "expected_404.json").read_text(encoding="utf-8")
)["files"]["/usr/share/pmbp/DeviceInfo.xml"]

PINNED_FILES = {
    "MLV2.TAR": (727040, "82b2264d9adc1a7ab8067df938d89836654e7b97ac408c509ff1d4f2d9aa48fe"),
    "libJit.so": (17116, "87c53b4b7fc1b6dc0dcf280c2b5a211ac2d1e99ebfc5ad4d86afeb254ef5e92b"),
}

MOUNT = 0x4002
SET_FILE_PATH = 0x400F
SET_FILE2 = 0x4010
GET_FILE2 = 0x4011
FILE_DELETE2 = 0x4012
MOUNT_WORK_AREA = b"\x00\x00"
UNMOUNT_WORK_AREA = b"\x00\x01"
LIB_PATH = b"/tmp/jiritsu/libJit.so"
RAM_STAGE_PREFIX = b"/tmp/jiritsu/../../tmp_bt/mlv2"
READY_PATH = RAM_STAGE_PREFIX + b"/usb_ready"
RECEIPT_PATH = RAM_STAGE_PREFIX + b"/receipt"
LOG_PATH = b"../../tmp_bt/mods/arrivederci.log"
USB_CHUNK_BYTES = 20480
ST_NO_FILE = 0x10000006

READ_RULES = {
    (c.PFUNC_ADJUST, 0x1001, MOUNT): (
        "JIRITSU_MOUNT",
        lambda p: p in (MOUNT_WORK_AREA, UNMOUNT_WORK_AREA),
    ),
    (c.PFUNC_ADJUST, 0x1001, SET_FILE_PATH): (
        "SET_FILE_PATH",
        lambda p: p in (b"\x00" + DEVICEINFO_PATH, b"\x00" + LOG_PATH),
    ),
    (c.PFUNC_ADJUST, 0x1001, GET_FILE2): (
        "GET_FILE2",
        lambda p: p == b"\x00\xff\x00",
    ),
}


def locate_pack(path: Path, temporary_dir: Path | None) -> Path:
    """Return the pack directory from an extracted folder or ZIP archive."""
    path = path.expanduser().resolve()
    if path.is_dir():
        roots = [path]
    elif path.is_file() and is_zipfile(path):
        if temporary_dir is None:
            raise c.StopTest("internal error: ZIP extraction directory is missing")
        with ZipFile(path) as archive:
            for item in archive.infolist():
                posix_name = PurePosixPath(item.filename)
                windows_name = PureWindowsPath(item.filename)
                if (posix_name.is_absolute() or windows_name.is_absolute()
                        or ".." in posix_name.parts or ".." in windows_name.parts):
                    raise c.StopTest("pack ZIP contains an unsafe member path")
            archive.extractall(temporary_dir)
        roots = [temporary_dir]
    else:
        raise c.StopTest("--pack must be an extracted pack directory or a ZIP archive")

    matches = [
        manifest.parent
        for root in roots
        for manifest in root.rglob("manifest.json")
        if (manifest.parent / "MLV2.TAR").is_file() and (manifest.parent / "libJit.so").is_file()
    ]
    if len(matches) != 1:
        raise c.StopTest("expected exactly one pack manifest beside MLV2.TAR and libJit.so")
    return matches[0]


def verify_pack(pack_dir: Path) -> dict[str, bytes]:
    """Check the same pinned files as the supplied runner before any USB writes."""
    try:
        manifest = json.loads((pack_dir / "manifest.json").read_text(encoding="utf-8"))
    except Exception as exc:
        raise c.StopTest("cannot read pack manifest: %s" % exc)
    if manifest.get("target") != EXPECTED_MODEL or manifest.get("firmware") != EXPECTED_FIRMWARE:
        raise c.StopTest("pack manifest is not for ILCE-7M3 firmware 4.04")

    payloads: dict[str, bytes] = {}
    for name, expected in PINNED_FILES.items():
        try:
            data = (pack_dir / name).read_bytes()
        except Exception as exc:
            raise c.StopTest("cannot read %s: %s" % (name, exc))
        size, digest = len(data), hashlib.sha256(data).hexdigest()
        entry = manifest.get("files", {}).get(name, {})
        if (size, digest) != expected or (entry.get("bytes"), entry.get("sha256")) != expected:
            raise c.StopTest("%s does not match the pinned size and SHA-256" % name)
        payloads[name] = data
    return payloads


def make_stage_rules(payloads: dict[str, bytes]):
    tar_data = payloads["MLV2.TAR"]
    writes: dict[bytes, bytes] = {LIB_PATH: payloads["libJit.so"]}
    chunk_count = (len(tar_data) + USB_CHUNK_BYTES - 1) // USB_CHUNK_BYTES
    for index in range(chunk_count):
        chunk = tar_data[index * USB_CHUNK_BYTES : (index + 1) * USB_CHUNK_BYTES]
        path = RAM_STAGE_PREFIX + ("/p%03d" % index).encode("ascii")
        writes[path] = chunk
    writes[READY_PATH] = b"ok\n"

    read_paths = {DEVICEINFO_PATH, LIB_PATH, RECEIPT_PATH}
    allowed_paths = read_paths | set(writes)
    allowed_writes = {b"\x00\xff\x00" + data for data in writes.values()}
    rules = {
        (c.PFUNC_ADJUST, 0x1001, MOUNT): (
            "JIRITSU_MOUNT",
            lambda p: p in (MOUNT_WORK_AREA, UNMOUNT_WORK_AREA),
        ),
        (c.PFUNC_ADJUST, 0x1001, SET_FILE_PATH): (
            "SET_FILE_PATH",
            lambda p: p[:1] == b"\x00" and p[1:] in allowed_paths,
        ),
        (c.PFUNC_ADJUST, 0x1001, SET_FILE2): (
            "SET_FILE2",
            lambda p: p in allowed_writes,
        ),
        (c.PFUNC_ADJUST, 0x1001, GET_FILE2): (
            "GET_FILE2",
            lambda p: p == b"\x00\xff\x00",
        ),
        (c.PFUNC_ADJUST, 0x1001, FILE_DELETE2): (
            "FILE_DELETE2",
            lambda p: p == b"\x00\xff",
        ),
    }
    return rules, writes, read_paths


class StageGuard(c.ServiceGuard):
    """CT1 packet guard extended only for the pinned pack's exact file writes."""

    def __init__(self, device, session, rules, writes, read_paths):
        super().__init__(device, session, rules)
        self._writes = writes
        self._read_paths = read_paths
        self._written = set()
        self._large_lengths = {len(data) + 7 for data in writes.values() if len(data) + 7 > 0x1000}

    def _send(self, pFunc, data, _oData):
        if len(data) > 0x1000 and len(data) not in self._large_lengths:
            raise c.GuardRefusal("large service packet is not one of the pinned file transfers")
        device = self._device
        header = struct.pack(c.SENSER_HEADER, len(data), pFunc, device._sequence, 0, 0, 0, 0)
        device.driver.write(header + bytes(data))
        response, out = c.read_service_answer(device.driver, device._sequence, self.session.log)
        device._sequence += 1
        return response, out

    def send(self, pFunc, data, oData=None):
        name = c.classify_service_packet(pFunc, data, self.rules)
        if oData is not None:
            raise c.GuardRefusal("output redirection is not used")
        body = bytes(data[4:])
        path = self._path_set
        if name == "GET_FILE2" and path not in self._read_paths:
            raise c.GuardRefusal("GET_FILE2 path is not on the exact read allowlist")
        if name == "SET_FILE2":
            expected = self._writes.get(path)
            if expected is None or body != b"\x00\xff\x00" + expected:
                raise c.GuardRefusal("SET_FILE2 is not the pinned content for the selected path")
            if path in self._written:
                raise c.GuardRefusal("refusing a second write to the same pack path")
            self._written.add(path)
        if name == "FILE_DELETE2" and (path != LIB_PATH or path not in self._written):
            raise c.GuardRefusal("FILE_DELETE2 is allowed only for the just-written helper library")

        self.session.log(
            "service_out",
            name=name,
            pfunc=pFunc,
            bytes=len(data),
            sha256=c.sha256(bytes(data)),
            path=(path.decode("ascii", "replace") if name in ("GET_FILE2", "FILE_DELETE2") else None),
        )
        response, out = self._send(pFunc, data, None)
        self.session.log("service_in", name=name, response=response, bytes=len(out), sha256=c.sha256(out))
        self._path_set = bytes(data[5:]) if (name == "SET_FILE_PATH" and response == 0) else None
        return response, out


def guarded_stage_session(session, inner, body, rules, writes, read_paths) -> None:
    """Use the shared CT1 transport with the staging guard instead of raw interface claiming."""
    from pmca.usb.sony import SonySenserAuthDevice, SonySenserCamera, SonySenserDevice

    driver = c.GuardedDriver(inner, session, "senser")
    session.results["service_usb_id"] = "%04x:%04x" % driver.getId()
    auth = SonySenserAuthDevice(driver)
    session.say("Authenticating service session through CT1 transport")
    auth.start()
    try:
        try:
            auth.authenticate()
        finally:
            session.results["auth_service"] = ct1_compare.auth_summary(session.events, "senser")
        device = SonySenserDevice(driver)
        StageGuard(device, session, rules, writes, read_paths)
        body(SonySenserCamera(device))
    finally:
        auth.stop()
        session.say("Service stop request sent")


def command(camera, code: int, payload: bytes) -> tuple[int, bytes]:
    answer = camera._sendAdjustControlPacket(0x1001, code, payload)
    if len(answer) < 4:
        raise c.StopTest("camera returned a short Jiritsu reply")
    return int.from_bytes(answer[:4], "little"), answer[4:]


def select_path(camera, path: bytes) -> None:
    status, _ = command(camera, SET_FILE_PATH, b"\x00" + path)
    if status != 0:
        raise c.StopTest("selecting %s failed: %s" % (path.decode("ascii", "replace"), status_detail(status)))


def read_path(camera, path: bytes) -> tuple[int, bytes]:
    status, _ = command(camera, SET_FILE_PATH, b"\x00" + path)
    if status != 0:
        return status, b""
    return command(camera, GET_FILE2, b"\x00\xff\x00")


def status_detail(status: int) -> str:
    known = {
        0x00000000: "ok",
        0x10000004: "work area is not mounted",
        0x10000006: "file not found",
        0x10000008: "open failed",
        0x10000009: "write error",
        0x1000000A: "read error",
        0x10000011: "refused because /tmp/jbusy exists",
    }
    return known.get(status, "camera status 0x%08x" % status)


def stage_body(session, camera, payloads: dict[str, bytes], writes: dict[bytes, bytes]) -> None:
    tar_data = payloads["MLV2.TAR"]
    session.results["ram_pack"] = {
        "target": EXPECTED_MODEL,
        "firmware": EXPECTED_FIRMWARE,
        "tar_bytes": len(tar_data),
        "tar_sha256": hashlib.sha256(tar_data).hexdigest(),
        "libjit_bytes": len(payloads["libJit.so"]),
        "libjit_sha256": hashlib.sha256(payloads["libJit.so"]).hexdigest(),
    }
    mount_attempted = False
    library_maybe_present = False
    failure: Exception | None = None
    try:
        session.say("Mounting service work area")
        mount_attempted = True
        status, _ = command(camera, MOUNT, MOUNT_WORK_AREA)
        session.results["mount_status"] = status
        if status != 0:
            raise c.StopTest("Jiritsu MOUNT failed: " + status_detail(status))

        status, device_info = read_path(camera, DEVICEINFO_PATH)
        session.results["deviceinfo_status"] = status
        if status != 0:
            raise c.StopTest("could not read 4.04 DeviceInfo.xml: " + status_detail(status))
        identity = (len(device_info), hashlib.sha256(device_info).hexdigest())
        expected_identity = (DEVICEINFO_EXPECTED["bytes"], DEVICEINFO_EXPECTED["sha256"])
        session.results["deviceinfo"] = {"bytes": identity[0], "sha256": identity[1]}
        if identity != expected_identity:
            raise c.StopTest("DeviceInfo.xml does not match the known ILCE-7M3 firmware 4.04 file; no pack writes sent")
        session.say("Known-answer check passed: ILCE-7M3 firmware 4.04")

        session.say("Uploading the pinned libJit helper")
        library_maybe_present = True
        select_path(camera, LIB_PATH)
        status, _ = command(camera, SET_FILE2, b"\x00\xff\x00" + payloads["libJit.so"])
        session.results["libjit_write_status"] = status
        if status != 0:
            raise c.StopTest("libJit upload/load failed: " + status_detail(status))

        select_path(camera, LIB_PATH)
        status, _ = command(camera, FILE_DELETE2, b"\x00\xff")
        session.results["libjit_delete_status"] = status
        if status not in (0, ST_NO_FILE):
            raise c.StopTest("could not delete temporary libJit file: " + status_detail(status))
        status, _ = read_path(camera, LIB_PATH)
        library_maybe_present = status != ST_NO_FILE
        if status != ST_NO_FILE:
            raise c.StopTest("temporary libJit file was not confirmed absent after deletion")

        time.sleep(1.5)
        chunk_count = (len(tar_data) + USB_CHUNK_BYTES - 1) // USB_CHUNK_BYTES
        for index in range(chunk_count):
            path = RAM_STAGE_PREFIX + ("/p%03d" % index).encode("ascii")
            chunk = writes[path]
            session.say("Uploading RAM bundle chunk %d/%d (%d bytes)" % (index + 1, chunk_count, len(chunk)))
            select_path(camera, path)
            status, _ = command(camera, SET_FILE2, b"\x00\xff\x00" + chunk)
            if status != 0:
                raise c.StopTest("bundle chunk %03d failed: %s" % (index, status_detail(status)))

        session.say("Sending usb_ready to start the RAM loader")
        select_path(camera, READY_PATH)
        status, _ = command(camera, SET_FILE2, b"\x00\xff\x00" + writes[READY_PATH])
        session.results["usb_ready_status"] = status
        if status != 0:
            raise c.StopTest("usb_ready write failed: " + status_detail(status))

        time.sleep(3.0)
        status, receipt = read_path(camera, RECEIPT_PATH)
        session.results["receipt_status"] = status
        if status == 0:
            session.save_bytes("camera_receipt.txt", receipt)
            session.results["receipt_bytes"] = len(receipt)
            session.say("Camera receipt read: %d bytes" % len(receipt))
            print("--- Camera receipt ---")
            print(receipt.decode("utf-8", errors="replace"), end="" if receipt.endswith(b"\n") else "\n")
            print("----------------------")
        else:
            session.results["receipt_read_skipped"] = status_detail(status)
            session.say("Receipt was not readable: " + status_detail(status))
    except Exception as exc:
        failure = exc
    finally:
        if library_maybe_present:
            try:
                select_path(camera, LIB_PATH)
                status, _ = command(camera, FILE_DELETE2, b"\x00\xff")
                session.results["libjit_cleanup_status"] = status
            except Exception as exc:
                session.results["libjit_cleanup_error"] = "%s: %s" % (type(exc).__name__, exc)
                if failure is None:
                    failure = c.StopTest("temporary libJit cleanup failed: %s" % exc)
        if mount_attempted:
            try:
                status, _ = command(camera, MOUNT, UNMOUNT_WORK_AREA)
                session.results["unmount_status"] = status
                if status != 0 and failure is None:
                    failure = c.StopTest("Jiritsu unmount failed: " + status_detail(status))
            except Exception as exc:
                session.results["unmount_error"] = "%s: %s" % (type(exc).__name__, exc)
                if failure is None:
                    failure = c.StopTest("could not unmount service work area: %s" % exc)
    if failure is not None:
        raise failure


def collect_body(session, camera) -> None:
    mount_attempted = False
    failure: Exception | None = None
    try:
        session.say("Mounting service work area for the guarded log read")
        mount_attempted = True
        status, _ = command(camera, MOUNT, MOUNT_WORK_AREA)
        session.results["mount_status"] = status
        if status != 0:
            raise c.StopTest("Jiritsu MOUNT failed: " + status_detail(status))

        status, device_info = read_path(camera, DEVICEINFO_PATH)
        session.results["deviceinfo_status"] = status
        if status != 0:
            raise c.StopTest("could not read 4.04 DeviceInfo.xml: " + status_detail(status))
        digest = hashlib.sha256(device_info).hexdigest()
        session.results["deviceinfo"] = {"bytes": len(device_info), "sha256": digest}
        if (len(device_info), digest) != (DEVICEINFO_EXPECTED["bytes"], DEVICEINFO_EXPECTED["sha256"]):
            raise c.StopTest("DeviceInfo.xml does not match the known ILCE-7M3 firmware 4.04 file")

        status, data = read_path(camera, LOG_PATH)
        session.results["read_status"] = status
        if status != 0:
            raise c.StopTest("could not read Arrivederci log: " + status_detail(status))
        if len(data) > 1_048_576:
            raise c.StopTest("Arrivederci log is unexpectedly large; refusing to save it")

        digest = hashlib.sha256(data).hexdigest()
        session.save_bytes("arrivederci.log", data)
        session.results["arrivederci_log"] = {
            "path": "/tmp_bt/mods/arrivederci.log",
            "bytes": len(data),
            "sha256": digest,
        }
        session.say("Arrivederci log: %d bytes, SHA-256 %s" % (len(data), digest))
        print("--- Arrivederci log ---")
        print(data.decode("utf-8", errors="replace"), end="" if data.endswith(b"\n") else "\n")
        print("-----------------------")
    except Exception as exc:
        failure = exc
    finally:
        if mount_attempted:
            try:
                status, _ = command(camera, MOUNT, UNMOUNT_WORK_AREA)
                session.results["unmount_status"] = status
                if status != 0 and failure is None:
                    failure = c.StopTest("Jiritsu unmount failed: " + status_detail(status))
            except Exception as exc:
                session.results["unmount_error"] = "%s: %s" % (type(exc).__name__, exc)
                if failure is None:
                    failure = c.StopTest("could not unmount service work area: %s" % exc)
    if failure is not None:
        raise failure


def wait_for_camera(session) -> None:
    """Wait without sending commands until exactly one Sony camera is visible."""
    session.say("Waiting for one Sony camera on USB; no camera commands are sent while waiting.")
    last_notice = 0.0
    try:
        while True:
            msc, service = s2.libusb_devices()
            count = len(msc) + len(service)
            if count == 1:
                session.say("Camera detected; starting the guarded USB session.")
                return
            if count > 1:
                raise c.StopTest("multiple Sony USB devices are visible; connect only the target camera")
            now = time.monotonic()
            if now - last_notice >= 5:
                print("Still waiting for the camera. Reconnect it in Mass Storage mode; Ctrl+C cancels the collector only.", flush=True)
                last_notice = now
            time.sleep(1)
    except KeyboardInterrupt:
        session.results["wait_cancelled"] = True
        raise c.StopTest("cancelled while waiting; no collector camera commands were sent")


def release_usb_driver(session, inner) -> None:
    """Release the PyUSB handle between stage, menu pause, and log collection."""
    try:
        import usb.util

        backend = getattr(inner, "backend", None)
        device = getattr(backend, "dev", None)
        if device is not None:
            usb.util.dispose_resources(device)
            session.log("usb_resources_disposed")
    except Exception as exc:
        session.log("usb_resource_dispose_error", error=c.exc_detail(exc))


def run_pack(session, pack_arg: str) -> None:
    pack_path = Path(pack_arg).expanduser().resolve()
    temp_context = tempfile.TemporaryDirectory(prefix="a7m3-arrivederci-pack-") if pack_path.is_file() else nullcontext(None)
    with temp_context as temp_name:
        temp_path = Path(temp_name) if temp_name else None
        pack_dir = locate_pack(pack_path, temp_path)
        payloads = verify_pack(pack_dir)
        rules, writes, read_paths = make_stage_rules(payloads)
        session.results["pack_manifest"] = str(pack_dir / "manifest.json")
        session.results["pack_hashes_verified"] = True

        wait_for_camera(session)
        inner = s2.connect(session)
        try:
            guarded_stage_session(
                session,
                inner,
                lambda camera: stage_body(session, camera, payloads, writes),
                rules,
                writes,
                read_paths,
            )
        finally:
            release_usb_driver(session, inner)
            time.sleep(3)
            c.print_pnp(session, "after the service stop request")


def list_devices() -> int:
    try:
        c.use_pmca()
        msc, service = s2.libusb_devices()
    except Exception as exc:
        print("USB discovery failed: %s" % exc, file=sys.stderr)
        return 1
    print("Mass-storage cameras:", ["%04x:%04x" % (d.idVendor, d.idProduct) for d in msc])
    print("Service-mode cameras:", ["%04x:%04x" % (d.idVendor, d.idProduct) for d in service])
    print("Nothing was sent to the camera.")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    modes = parser.add_mutually_exclusive_group(required=True)
    modes.add_argument("--dry-run", action="store_true", help="describe the allowed actions; send nothing")
    modes.add_argument("--list", action="store_true", help="list Sony USB devices; send nothing")
    modes.add_argument("--collect", action="store_true", help="read a log from a pack already staged and toggled")
    modes.add_argument("--run-pack", action="store_true", help="verify and stage the pinned pack, prompt for toggles, then collect")
    parser.add_argument("--pack", help="pack ZIP or extracted pack directory; required with --run-pack")
    parser.add_argument("--firmware-shown", help="firmware version confirmed in the camera menu (must be 4.04)")
    args = parser.parse_args()

    if args.dry_run:
        print("No USB calls are made.")
        print("The log collector allows MOUNT, SET_FILE_PATH/GET_FILE2 for the known 4.04 identity file and Arrivederci log, then unmount.")
        print("--run-pack additionally allows only the pinned libJit.so, exact MLV2.TAR chunks, usb_ready, receipt read, and helper deletion.")
        print("No general file, settings, format, or memory commands are allowed.")
        return 0
    if args.list:
        return list_devices()
    if (args.firmware_shown or "").strip() != EXPECTED_FIRMWARE:
        parser.error("confirm the camera menu shows firmware 4.04 with --firmware-shown 4.04")
    if args.run_pack and not args.pack:
        parser.error("--run-pack requires --pack with the supplied ZIP or its extracted directory")
    if sys.platform.startswith("linux") and os.geteuid() != 0:
        parser.error(
            "Linux USB access for --run-pack/--collect needs root to detach the mass-storage driver; "
            "rerun with sudo and this venv's Python interpreter"
        )

    c.use_pmca()
    with c.Session("arrivederci_log", test=TEST) as session:
        session.results.update(
            model_expected=EXPECTED_MODEL,
            firmware_shown=args.firmware_shown,
            operation="stage+manual-toggle+read-log" if args.run_pack else "read-log-only",
        )
        if args.run_pack:
            run_pack(session, args.pack)
            session.say("Pack staging completed. Toggle Arrivederci ON and then OFF from the camera's Mods menu.")
            try:
                input("Unplug USB while toggling, reconnect in Mass Storage mode, then press Enter to fetch the log: ")
            except KeyboardInterrupt:
                session.results["pause_cancelled"] = True
                raise c.StopTest("cancelled during the menu pause; no collector commands were sent")

        wait_for_camera(session)
        inner = s2.connect(session)
        try:
            s2.service_session(session, inner, lambda camera: collect_body(session, camera), READ_RULES)
        finally:
            release_usb_driver(session, inner)
            time.sleep(3)
            c.print_pnp(session, "after the service stop request")

    if ("arrivederci_log" in session.results
            and session.results.get("unmount_status", 0) == 0
            and "unmount_error" not in session.results):
        print("Saved report: %s" % session.dir)
        return 0
    print("No Arrivederci log was collected; see the session report for the stop reason.", file=sys.stderr)
    if session.dir:
        print("Session report: %s" % session.dir, file=sys.stderr)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
