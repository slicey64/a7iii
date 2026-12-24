"""Fail-safe USB-to-RAM host runner for the ILCE-7M3 (a7 III) FW 4.04 Mod Loader v2 test (v3).

Rebuilt to use the working CT1_usb_first_contact (ct1_common + ct1_stage2_service)
USB transport and 054C:0C02 -> 054C:0336 service-mode handoff.
"""
from __future__ import annotations

import argparse
import datetime
import hashlib
import json
from pathlib import Path
import struct
import sys
import time
import traceback

PINNED_FILES = {
    "MLV2.TAR": (
        194560,
        "e2b56fe8c139e611ad3ea6733dd0627c523b8e435c1acf4560816ccc47d204d0",
    ),
    "libJit.so": (
        17116,
        "ff14fc98c0a83541eb8d61315ae71e9aec443b632d3a6f9ddc24418f57b5ddfd",
    ),
}

JIRITSU_CATEGORY = 0x1001
JIRITSU_MOUNT = 0x4002
JIRITSU_SET_FILE_PATH = 0x400F
JIRITSU_SET_FILE2 = 0x4010
JIRITSU_GET_FILE2 = 0x4011
JIRITSU_FILE_DELETE2 = 0x4012

LIBJIT_TARGET = "/tmp/jiritsu/libJit.so"
USB_CHUNK_BYTES = 20480
RAM_STAGE_PREFIX = "/tmp/jiritsu/../../tmp_bt/mlv2"

FETCH_LOG_PATHS = (
    "/tmp_bt/mlv2/receipt",
    "/tmp_bt/mods/mod_loader.log",
    "/tmp_bt/mods/film_sims_3d.log",
    "/tmp_bt/mods/recipe_lab.log",
    "/tmp_bt/mods/arrivederci.log",
    "/tmp_bt/mods/menu_touch_full.log",
    "/tmp_bt/mods/pro_422_bitrate.log",
    "/tmp_bt/mods/open_gate_probe.log",
    "/tmp_bt/mods/libmpr_enum.log",
    "/tmp_bt/mods/step3a_dump.log",
    "/tmp_bt/mods/libmpr_trace.log",
    "/tmp_bt/mods/route_f_canary.log",
    "/tmp_bt/mods/route_f_stage2.log",
    "/tmp_bt/mods/route_f_stage2a.log",
    "/tmp_bt/mods/route_f_stage2b.log",
    "/tmp_bt/mods/route_f_stage3a.log",
    "/tmp_bt/mods/route_f_stage3b0.log",
    "/tmp_bt/quickmenu_events.log",
    "/tmp_bt/quickmenu_osd.log",
    "/tmp_bt/native_hud_test.log",
)
FETCH_VIAS = ("../..", "/tmp/jiritsu/../..")
GET_FILE2_ARGS = b"\x00\xff\x00"

DEFAULT_CT1_DIR = Path(
    "/home/brennan/a7iii-deep-analysis/windows/tools/camera_tests/CT1_usb_first_contact"
)


class JiritsuStatus(RuntimeError):
    def __init__(self, code: int, status: int):
        self.code = code
        self.status = status
        super().__init__(f"Jiritsu command {code:#06x} failed with status {status:#010x}")


def _utc_now() -> str:
    return datetime.datetime.now(datetime.timezone.utc).isoformat()


def _default_bundle_dir() -> Path:
    here = Path(__file__).resolve().parent
    if (here / "MLV2.TAR").is_file() and (here / "libJit.so").is_file():
        return here
    return here.parents[1] / "artifacts" / "tests" / "a7m3-senser-ramkit-test-v3" / "a7m3-fw404-ram-test-pack-v3"


def verify_bundle(bundle_dir: Path) -> dict[str, dict[str, object]]:
    expected = dict(PINNED_FILES)
    manifest_path = bundle_dir / "manifest.json"
    if manifest_path.is_file():
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        for name in ("MLV2.TAR", "libJit.so"):
            if name in manifest.get("files", {}):
                entry = manifest["files"][name]
                exp_bytes, exp_sha = expected[name]
                if entry["bytes"] != exp_bytes or entry["sha256"] != exp_sha:
                    raise ValueError(
                        f"manifest.json mismatch for {name}: "
                        f"expected ({exp_bytes}, {exp_sha}), got ({entry['bytes']}, {entry['sha256']})"
                    )
    results: dict[str, dict[str, object]] = {}
    for name, (exp_bytes, exp_sha) in expected.items():
        path = bundle_dir / name
        if not path.is_file():
            raise FileNotFoundError(f"Missing required bundle file: {path}")
        data = path.read_bytes()
        sha = hashlib.sha256(data).hexdigest()
        if len(data) != exp_bytes or sha != exp_sha:
            raise ValueError(
                f"{name} digest mismatch: expected ({exp_bytes} B, {exp_sha}), "
                f"got ({len(data)} B, {sha})"
            )
        results[name] = {"path": str(path), "bytes": len(data), "sha256": sha}
    return results


def load_ct1_stack(ct1_dir: Path):
    """Load CT1's working USB/PMCA stack (ct1_common + ct1_stage2_service)."""
    ct1_dir = ct1_dir.resolve()
    if not (ct1_dir / "ct1_stage2_service.py").is_file():
        raise FileNotFoundError(
            f"ct1_stage2_service.py not found in {ct1_dir}. "
            "Pass --ct1-dir /path/to/windows/tools/camera_tests/CT1_usb_first_contact"
        )
    if str(ct1_dir) not in sys.path:
        sys.path.insert(0, str(ct1_dir))
    import ct1_common as c  # noqa: PLC0415
    import ct1_stage2_service as s2  # noqa: PLC0415

    c.use_pmca()
    from pmca.usb.sony import SonySenserAuthDevice, SonySenserDevice  # noqa: PLC0415

    return {
        "c": c,
        "s2": s2,
        "SonySenserAuthDevice": SonySenserAuthDevice,
        "SonySenserDevice": SonySenserDevice,
    }


def jiritsu_cmd(senser_dev, code: int, body: bytes, events: list[dict], *, log_event: bool = True) -> bytes:
    if code not in (
        JIRITSU_MOUNT,
        JIRITSU_SET_FILE_PATH,
        JIRITSU_SET_FILE2,
        JIRITSU_GET_FILE2,
        JIRITSU_FILE_DELETE2,
    ):
        raise ValueError(f"Disallowed Jiritsu command {code:#06x}")
    pkt = struct.pack("<HH", JIRITSU_CATEGORY, code) + body
    res, data = senser_dev.sendSenserPacket(0x40, pkt)
    data = bytes(data)
    if res != 0 or len(data) < 4:
        raise RuntimeError(f"Senser envelope error for {code:#06x}: res={res!r} len={len(data)}")
    status = struct.unpack_from("<I", data)[0]
    if log_event:
        events.append({"t": _utc_now(), "code": f"{code:#06x}", "req_bytes": len(body), "status": f"{status:#010x}"})
    if status != 0:
        raise JiritsuStatus(code, status)
    return data[4:]


def _upload_file(senser, remote_path: str, payload: bytes, events: list[dict], *, log_event: bool = True) -> None:
    path_payload = b"\x00" + remote_path.encode("ascii") + b"\x00"
    jiritsu_cmd(senser, JIRITSU_SET_FILE_PATH, path_payload, events, log_event=log_event)
    jiritsu_cmd(senser, JIRITSU_SET_FILE2, b"\x00\xff\x00" + payload, events, log_event=log_event)


def enter_service_mode(stack, events: list[dict]):
    """Connect and authenticate via CT1's working s2.connect() transport."""
    c = stack["c"]
    s2 = stack["s2"]
    session = c.Session("ram_test", write=False, test="M3RAM")
    inner = s2.connect(session)
    events.append({"t": _utc_now(), "event": "ct1_connect_ok", "usb_id": "%04x:%04x" % inner.getId()})

    auth = stack["SonySenserAuthDevice"](inner)
    auth.start()
    try:
        auth.authenticate()
    except Exception:
        auth.stop()
        raise
    events.append({"t": _utc_now(), "event": "service_auth_ok"})
    senser = stack["SonySenserDevice"](inner)
    return session, auth, senser


def _leave_service_mode(stack, session, auth, events: list[dict]) -> None:
    try:
        auth.stop()
        events.append({"t": _utc_now(), "event": "service_stop_ok"})
    finally:
        if hasattr(stack["c"], "wait_for_mass_storage"):
            try:
                stack["c"].wait_for_mass_storage(session, "after the stop request")
            except Exception:
                pass


def execute_ram_launch(stack, libjit_bytes: bytes, tar_bytes: bytes, events: list[dict]) -> str | None:
    session, auth, senser = enter_service_mode(stack, events)
    mounted = False
    uploaded_lib = False
    receipt_text: str | None = None
    try:
        jiritsu_cmd(senser, JIRITSU_MOUNT, b"\x00\x00", events)
        mounted = True
        uploaded_lib = True
        _upload_file(senser, LIBJIT_TARGET, libjit_bytes, events)
        events.append({"t": _utc_now(), "event": "libjit_set_file2_ok"})

        jiritsu_cmd(senser, JIRITSU_SET_FILE_PATH, b"\x00" + LIBJIT_TARGET.encode("ascii") + b"\x00", events)
        jiritsu_cmd(senser, JIRITSU_FILE_DELETE2, b"\x00", events)
        uploaded_lib = False
        events.append({"t": _utc_now(), "event": "libjit_deleted"})

        time.sleep(1.5)

        total_chunks = (len(tar_bytes) + USB_CHUNK_BYTES - 1) // USB_CHUNK_BYTES
        for idx in range(total_chunks):
            chunk = tar_bytes[idx * USB_CHUNK_BYTES : (idx + 1) * USB_CHUNK_BYTES]
            chunk_path = f"{RAM_STAGE_PREFIX}/p{idx:03d}"
            _upload_file(senser, chunk_path, chunk, events, log_event=False)
            print(f"\rUploading MLV2.TAR to RAM: {idx + 1}/{total_chunks}", end="", flush=True)
        print()
        events.append({"t": _utc_now(), "event": "tar_chunks_uploaded", "chunks": total_chunks, "bytes": len(tar_bytes)})

        _upload_file(senser, f"{RAM_STAGE_PREFIX}/usb_ready", b"ok\n", events)
        events.append({"t": _utc_now(), "event": "usb_ready_sent"})

        time.sleep(3.0)

        try:
            jiritsu_cmd(senser, JIRITSU_SET_FILE_PATH, b"\x00" + f"{RAM_STAGE_PREFIX}/receipt".encode("ascii") + b"\x00", events)
            raw = jiritsu_cmd(senser, JIRITSU_GET_FILE2, b"\x00", events)
            receipt_text = raw.decode("utf-8", errors="replace")
            events.append({"t": _utc_now(), "event": "receipt_read_ok", "receipt": receipt_text})
        except Exception as exc:  # noqa: BLE001
            events.append({"t": _utc_now(), "event": f"receipt_read_skipped: {exc!r}"})
    finally:
        if uploaded_lib:
            try:
                jiritsu_cmd(senser, JIRITSU_SET_FILE_PATH, b"\x00" + LIBJIT_TARGET.encode("ascii") + b"\x00", events)
                jiritsu_cmd(senser, JIRITSU_FILE_DELETE2, b"\x00", events)
                events.append({"t": _utc_now(), "event": "libjit_deleted"})
            except Exception as exc:  # noqa: BLE001
                events.append({"t": _utc_now(), "event": f"cleanup_delete_error: {exc!r}"})
        if mounted:
            try:
                jiritsu_cmd(senser, JIRITSU_MOUNT, b"\x00\x01", events)
                events.append({"t": _utc_now(), "event": "unmounted"})
            except Exception as exc:  # noqa: BLE001
                events.append({"t": _utc_now(), "event": f"cleanup_umount_error: {exc!r}"})
        _leave_service_mode(stack, session, auth, events)
    return receipt_text


def execute_fetch_logs(stack, events: list[dict], out_dir: Path) -> dict[str, str]:
    out_dir.mkdir(parents=True, exist_ok=True)
    results: dict[str, str] = {}
    session, auth, senser = enter_service_mode(stack, events)
    mounted = False
    try:
        jiritsu_cmd(senser, JIRITSU_MOUNT, b"\x00\x00", events)
        mounted = True
        for cam_path in FETCH_LOG_PATHS:
            errors = []
            for via in FETCH_VIAS:
                try:
                    jiritsu_cmd(senser, JIRITSU_SET_FILE_PATH, b"\x00" + (via + cam_path).encode("ascii") + b"\x00", events)
                    data = jiritsu_cmd(senser, JIRITSU_GET_FILE2, GET_FILE2_ARGS, events)
                except JiritsuStatus as exc:
                    errors.append(f"{via}: {exc.status:#010x}" if hasattr(exc, "status") else f"{via}: {exc}")
                    continue
                (out_dir / cam_path.rsplit("/", 1)[1]).write_bytes(data)
                results[cam_path] = f"ok {len(data)} B via {via}"
                break
            else:
                results[cam_path] = "not read (" + "; ".join(errors) + ")"
            events.append({"t": _utc_now(), "event": "fetch", "path": cam_path, "result": results[cam_path]})
    finally:
        if mounted:
            try:
                jiritsu_cmd(senser, JIRITSU_MOUNT, b"\x00\x01", events)
                events.append({"t": _utc_now(), "event": "unmounted"})
            except Exception as exc:  # noqa: BLE001
                events.append({"t": _utc_now(), "event": f"cleanup_umount_error: {exc!r}"})
        _leave_service_mode(stack, session, auth, events)
    return results


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--bundle-dir", type=Path, default=_default_bundle_dir())
    parser.add_argument("--ct1-dir", type=Path, default=DEFAULT_CT1_DIR,
                        help="Path to windows/tools/camera_tests/CT1_usb_first_contact")
    parser.add_argument("--check", action="store_true", help="Verify hashes and USB readiness only (default)")
    parser.add_argument("--run", action="store_true", help="Execute the USB-to-RAM test on a connected ILCE-7M3")
    parser.add_argument("--yes", action="store_true", help="Skip interactive confirmation for --run")
    parser.add_argument("--fetch-logs", action="store_true",
                        help="Read-only: copy the camera's /tmp_bt mod logs and receipt to camera_logs/<time>/")
    args = parser.parse_args(argv)

    try:
        verified = verify_bundle(args.bundle_dir)
    except Exception as exc:  # noqa: BLE001
        print(f"FAIL bundle verification: {exc}", file=sys.stderr)
        return 1

    print("Bundle OK:")
    for name, info in verified.items():
        print(f"  {name}: {info['bytes']} B  sha256={info['sha256']}")

    try:
        stack = load_ct1_stack(args.ct1_dir)
    except Exception as exc:  # noqa: BLE001
        print(f"FAIL CT1/PMCA stack unavailable: {exc}", file=sys.stderr)
        return 1

    if args.fetch_logs:
        if args.run:
            print("Use --run or --fetch-logs, not both.", file=sys.stderr)
            return 2
        stamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
        out_dir = args.bundle_dir / "camera_logs" / stamp
        events: list[dict] = []
        exit_code = 0
        try:
            results = execute_fetch_logs(stack, events, out_dir)
            for cam_path, res in results.items():
                print(f"  {cam_path}: {res}")
            print(f"Logs saved in: {out_dir}")
        except Exception:  # noqa: BLE001
            traceback.print_exc()
            exit_code = 1
        finally:
            out_dir.mkdir(parents=True, exist_ok=True)
            (out_dir / "fetch_log.json").write_text(
                json.dumps({"events": events, "exit_code": exit_code}, indent=2) + "\n", encoding="utf-8"
            )
        return exit_code

    if not args.run:
        msc, senser = stack["s2"].libusb_devices()
        print("CT1 libusb sees:")
        print("  MSC   :", [f"{d.idVendor:04X}:{d.idProduct:04X}" for d in msc] or "none")
        print("  Senser:", [f"{d.idVendor:04X}:{d.idProduct:04X}" for d in senser] or "none")
        return 0

    if not args.yes:
        reply = input("Type YES to run USB-to-RAM test on ILCE-7M3 FW 4.04: ").strip()
        if reply != "YES":
            print("Aborted by user.")
            return 2

    events: list[dict] = []
    libjit_bytes = Path(verified["libJit.so"]["path"]).read_bytes()
    tar_bytes = Path(verified["MLV2.TAR"]["path"]).read_bytes()
    exit_code = 0
    try:
        receipt_text = execute_ram_launch(stack, libjit_bytes, tar_bytes, events)
        if receipt_text:
            print("--- Camera receipt ---")
            print(receipt_text.rstrip())
            print("----------------------")
        print("SUCCESS: MLV2.TAR staged to RAM and camera exited service mode.")
    except Exception:  # noqa: BLE001
        traceback.print_exc()
        exit_code = 1
    finally:
        log_path = args.bundle_dir / "a7m3_ram_test_log.json"
        log_path.write_text(
            json.dumps({"bundle": verified, "events": events, "exit_code": exit_code}, indent=2) + "\n",
            encoding="utf-8",
        )
        print(f"Receipt log: {log_path}")
    return exit_code


if __name__ == "__main__":
    sys.exit(main())
