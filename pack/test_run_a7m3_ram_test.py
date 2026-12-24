"""Offline tests for run_a7m3_ram_test.py with a fake camera (no USB, no pmca).

  python3 test_run_a7m3_ram_test.py -v
"""
import json
import posixpath
import struct
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import run_a7m3_ram_test as R


class FakeDev:
    def __init__(self, pid):
        self.idProduct = pid

    def is_kernel_driver_active(self, i):
        return False

    def set_configuration(self):
        pass


class FakeCamera:
    """Mass Storage -> (auth) -> service mode; a tiny Jiritsu file system keyed by path."""

    def __init__(self, files):
        self.files = dict(files)
        self.mode = 0x0C02
        self.codes = []
        self.path = None
        self.mounted = False
        self.stopped = False

    def getId(self):
        return (0x054C, self.mode)

    def stack(self):
        cam = self

        class FakeSession:
            def __init__(self, *args, **kwargs):
                pass

        class CT1:
            Session = FakeSession

        class Stage2Service:
            @staticmethod
            def connect(session):
                return cam

        class Auth:
            def __init__(self, drv):
                self.driver = drv

            def start(self):
                pass

            def authenticate(self):
                if cam.mode == 0x0C02:
                    cam.mode = 0x0336

            def stop(self):
                if cam.mode == 0x0336:
                    cam.stopped = True

        class Senser:
            def __init__(self, drv):
                pass

            def sendSenserPacket(self, pfunc, pkt):
                cat, code = struct.unpack_from("<HH", pkt)
                body = pkt[4:]
                cam.codes.append(code)
                status, out = 0, b""
                if code == R.JIRITSU_MOUNT:
                    cam.mounted = body == b"\x00\x00"
                elif code == R.JIRITSU_SET_FILE_PATH:
                    cam.path = body[1:-1].decode()
                elif code == R.JIRITSU_GET_FILE2:
                    # 3 selector bytes required (E0525); the path is joined to the area base (E0808).
                    real = posixpath.normpath("/tmp/jiritsu/" + cam.path)
                    if body != b"\x00\xff\x00":
                        status = 0x10000201          # parameter error, as seen on the camera
                    elif real in cam.files:
                        out = cam.files[real]
                    else:
                        status = 0x10000202
                elif code == R.JIRITSU_SET_FILE2:
                    cam.files[posixpath.normpath(cam.path)] = body[3:]
                elif code == R.JIRITSU_FILE_DELETE2:
                    cam.files.pop(posixpath.normpath(cam.path), None)
                return 0, struct.pack("<I", status) + out

        return {
            "c": CT1, "s2": Stage2Service,
            "SonySenserAuthDevice": Auth, "SonySenserDevice": Senser,
        }




class FetchLogs(unittest.TestCase):
    def test_reads_only_and_saves(self):
        cam = FakeCamera({
            "/tmp_bt/mods/film_sims_3d.log": b"region_busy 04860123\n",
            "/tmp_bt/mods/mod_loader.log": b"mod_on 06119000\n",
            "/tmp_bt/mlv2/receipt": b"A7M3_RAM_USB_DONE\n",
        })
        before = dict(cam.files)
        with tempfile.TemporaryDirectory() as d:
            res = R.execute_fetch_logs(cam.stack(), [], Path(d))
            self.assertEqual((Path(d) / "film_sims_3d.log").read_bytes(), b"region_busy 04860123\n")
            self.assertEqual((Path(d) / "receipt").read_bytes(), b"A7M3_RAM_USB_DONE\n")
            self.assertFalse((Path(d) / "recipe_lab.log").exists())
        self.assertEqual(res["/tmp_bt/mods/film_sims_3d.log"], "ok 21 B via ../..")
        self.assertTrue(res["/tmp_bt/mods/recipe_lab.log"].startswith("not read"))
        self.assertEqual(len(res), len(R.FETCH_LOG_PATHS))
        self.assertEqual(cam.files, before, "fetch must not change camera files")
        self.assertTrue(set(cam.codes) <= {R.JIRITSU_MOUNT, R.JIRITSU_SET_FILE_PATH, R.JIRITSU_GET_FILE2})
        self.assertEqual(cam.codes[0], R.JIRITSU_MOUNT)
        self.assertEqual(cam.codes[-1], R.JIRITSU_MOUNT)
        self.assertFalse(cam.mounted, "unmounted at the end")
        self.assertTrue(cam.stopped, "left service mode")

    def test_cleanup_on_usb_error(self):
        cam = FakeCamera({})
        st = cam.stack()
        orig = st["SonySenserDevice"]

        class Broken(orig):
            n = 0

            def sendSenserPacket(self, pfunc, pkt):
                Broken.n += 1
                if Broken.n == 3:
                    raise IOError("usb gone")
                return super().sendSenserPacket(pfunc, pkt)
        st["SonySenserDevice"] = Broken
        with tempfile.TemporaryDirectory() as d, self.assertRaises(IOError):
            R.execute_fetch_logs(st, [], Path(d))
        self.assertFalse(cam.mounted)
        self.assertTrue(cam.stopped)


class OldFormatRejected(unittest.TestCase):
    def test_one_byte_get_is_parameter_error(self):
        """Reproduces the camera: the first --fetch-logs sent GET_FILE2 with 1 byte and got 0x10000201."""
        cam = FakeCamera({"/tmp_bt/mlv2/receipt": b"x"})
        st = cam.stack()
        senser = st["SonySenserDevice"](None)
        cam.path = "../../tmp_bt/mlv2/receipt"
        self.assertEqual(senser.sendSenserPacket(0x40, struct.pack("<HH", 0x1001, R.JIRITSU_GET_FILE2) + b"\x00")[1][:4],
                         struct.pack("<I", 0x10000201))
        self.assertEqual(R.GET_FILE2_ARGS, b"\x00\xff\x00")


class RunUnchanged(unittest.TestCase):
    def test_run_sequence(self):
        cam = FakeCamera({})
        with patch.object(R.time, "sleep", return_value=None):
            R.execute_ram_launch(cam.stack(), b"L" * 100, b"T" * 50000, [])
        M, P, S, G, D = (R.JIRITSU_MOUNT, R.JIRITSU_SET_FILE_PATH, R.JIRITSU_SET_FILE2,
                         R.JIRITSU_GET_FILE2, R.JIRITSU_FILE_DELETE2)
        chunks = [P, S] * 3                      # 50000 B in 20 KiB chunks
        want = [M, P, S, P, D] + chunks + [P, S, P, G, M]
        self.assertEqual(cam.codes, want)
        self.assertNotIn("/tmp/jiritsu/libJit.so", cam.files, "libJit.so deleted")
        self.assertEqual(cam.files["/tmp_bt/mlv2/p001"], b"T" * 20480)
        self.assertTrue(cam.stopped and not cam.mounted)


class Cli(unittest.TestCase):
    def test_run_and_fetch_exclusive(self):
        with tempfile.TemporaryDirectory():
            R.load_ct1_stack = lambda p: FakeCamera({}).stack()
            self.assertEqual(R.main(["--run", "--fetch-logs", "--yes"]), 2)


if __name__ == "__main__":
    unittest.main()
