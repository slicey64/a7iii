#!/usr/bin/env python3
"""Gate the salvage of a partially-read service answer.

THE RUN THIS COMES FROM. On 2026-12-07 three camera runs in a row were lost the same way. The
camera declared a 32329-byte answer, the host's first 4096-byte read timed out after 15 s, the
remaining 28233 bytes arrived, and because the part was then 4096 bytes short the reader spun
through five more timeouts and raised. `read_service_answer` threw the 28233 bytes away, so the
session folder got a manifest and a transcript and no result at all -- and the result file was
still sitting on the camera, where the NEXT run's pre-flight read tripped over it and died the
same way, never even sending its library.

A stalled read cannot be resumed: libusb has cancelled the transfer and the chunk on the wire is
gone. But the bytes in hand are most of a text file. They are now attached to the StopTest as
`.partial` and written by `Session.__exit__` as `partial_answer.txt`.

The second defect was in the arithmetic of the message. `len(out) + got` double-counted, because
`out` already held the current part: the real 28233 was reported as 56466, which read as the
camera sending nearly twice what it promised and sent three people looking in the wrong place.

The third was the waiting. The read timeout was a flat 15 s and the retry budget five, so a
broken part cost 90 s -- and the phase timings say that was the whole of the "45 s to a minute a
run" the tool felt like. A clean run is 4.7 s end to end: 0.13 s to let go of the mass-storage
driver, 1.2 s to come up in service mode, 0.55 s of work, 3.0 s of tail sleep. Measured against
every session in windows/camera_private -- 545 parts, 935 reads after the first in a part -- the
slowest gap between consecutive successful reads inside a part is 8.8 ms and the slowest first
read of a part 33 ms, so 15 s was ~1700x the worst healthy gap. It is now 15 s for the first
attempt of a part and 2 s for retries, which caps a broken part at 25 s; and the 3 s tail sleep
is a poll with the same cap, which returns in milliseconds.

NOT fixed, deliberately: "a short read ends the transfer" would have cut the dead waiting to
nothing, and it is wrong on this device. Three archived sessions (041416Z_dump, 043801Z_dump,
043943Z_vtbias) contain a non-zero short read followed by more data in the same part. All three
had already stalled, so the rule may hold for healthy transfers, but the evidence does not
support acting on it.

    test_partial_answer.py            run the gates
"""
import struct
import sys
import types
from pathlib import Path

KIT = Path(__file__).resolve().parents[1] / "windows" / "tools" / "camera_tests"
sys.path.insert(0, str(KIT / "CT1_usb_first_contact"))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "windows" / "tools" / "third_party"
                       / "sony-pmca-re"))

import ct1_common as c  # noqa: E402


class GenericUsbException(Exception):
    """Named to match what the reader matches on: its own type name, not its class."""


class FakeDriver:
    """Serves one declared answer, dropping the chunks named in `lose`."""

    def __init__(self, body, sequence=1, lose=()):
        self.header = struct.pack(c.SENSER_HEADER, len(body), 0x40, sequence, 0, 0, 0, 0)
        self.body = body
        self.lose = set(lose)
        self.pos = 0
        self.chunk = 0
        self.gave_header = False

    def read(self, length, timeout=None):
        if not self.gave_header:
            self.gave_header = True
            return self.header
        n = self.chunk
        self.chunk += 1
        if n in self.lose:                       # the transfer libusb cancelled
            self.pos += min(0x1000, len(self.body) - self.pos)   # the camera sent it; we lost it
            raise GenericUsbException()
        if self.pos >= len(self.body):
            raise GenericUsbException()          # nothing left to send; the host keeps asking
        take = min(length, 0x1000, len(self.body) - self.pos)
        out = self.body[self.pos:self.pos + take]
        self.pos += take
        return out


def preflight_survives_a_stalled_old_result(partial):
    """m3og.steps() must save a stalled old result, delete it, and go on to send its library.

    This drives the real `steps()` with its file reads replaced: the known-answer read passes, no
    library is present, and the FIRST read of the result path stalls exactly as the camera made it
    stall on 2026-12-07. Before the fix this raised in the pre-flight and the library was never
    sent -- which is why that run produced no dump at all.
    """
    sys.path.insert(0, str(KIT / "K2_open_gate"))
    import m3og

    known = b"<DeviceInfo/>"
    m3og.KNOWN = {"bytes": len(known), "sha256": c.sha256(known)}
    deleted = []

    def fake_read(_camera, path):
        if path == m3og.KNOWN_PATH:
            return True, known
        if path == m3og.RESULT_PATHS[0] and path not in deleted:
            exc = c.StopTest("service answer stalled at %d of 32329 bytes" % len(partial))
            exc.partial = partial
            raise exc
        return False, b""

    def fake_delete(_session, _camera, path, out, key):
        deleted.append(path)
        out[key] = {"path": path.decode(), "gone": True}
        return out[key]

    session = types.SimpleNamespace(saved={})
    said = []
    session.say = said.append
    session.save_bytes = lambda name, data: session.saved.setdefault(name, data)

    out = {}
    m3og.read, m3og.delete = fake_read, fake_delete
    m3og.select = lambda _camera, _path: None

    def no_send(*_a, **_k):
        raise RuntimeError("the cable, as far as this test is concerned")

    m3og.command = no_send
    try:
        m3og.steps(session, object(), "vtbias", b"lib", out)
    except c.StopTest:
        pass                       # the send fails in this test; getting there is the point
    except Exception as exc:       # noqa: BLE001
        return False, "the pre-flight still stops on a stalled old result", repr(exc)

    saved = session.saved.get("old_result_0.txt", b"")
    detail = (f"library_sent={out.get('library_sent')}, "
              f"deleted={[d.decode() for d in deleted]}, "
              f"old_result_0.txt={len(saved)} bytes (status word stripped: "
              f"{saved == partial[4:]})")
    # the saved file must have the 4-byte status word stripped, as command() strips it
    ok = (out.get("library_sent") is True
          and m3og.RESULT_PATHS[0] in deleted
          and session.saved.get("old_result_0.txt") == partial[4:]
          and any("Checks passed" in t for t in said))
    return ok, "a stalled stale result is saved status-stripped, deleted, and the step goes on", detail


def timeouts_asked_for(body):
    """(every timeout asked for, only those that actually expired) while losing chunk 0."""
    asked, expired = [], []

    class Recorder(FakeDriver):
        def read(self, length, timeout=None):
            if self.gave_header:
                asked.append(timeout)
            try:
                return super().read(length, timeout)
            except GenericUsbException:
                expired.append(timeout)         # this is the wait the user actually sits through
                raise

    try:
        c.read_service_answer(Recorder(body, lose=(0,)), 1)
    except c.StopTest:
        pass
    return asked, expired


def main():
    res = []

    def gate(ok, what, detail=""):
        res.append(bool(ok))
        print(f"  [{'PASS' if ok else 'FAIL'}] {what}  {detail}")

    # positive control: an answer that arrives whole still arrives whole
    body = bytes((i * 7 + 3) & 0xFF for i in range(32329))
    resp, out = c.read_service_answer(FakeDriver(body), 1)
    gate(out == body and resp == 0, "an answer that arrives whole is returned whole",
         f"{len(out)} bytes")

    # the real 2026-12-07 shape: chunk 0 lost, the rest arrives, 4096 bytes short
    try:
        c.read_service_answer(FakeDriver(body, lose=(0,)), 1)
        gate(False, "a short answer raises StopTest")
        return 1
    except c.StopTest as exc:
        stall = exc
    short = len(body) - 0x1000
    gate("stalled at %d of %d bytes" % (short, len(body)) in str(stall),
         f"the message reports the honest {short} of {len(body)}", str(stall))
    gate(str(2 * short) not in str(stall),
         f"and not the double-counted {2 * short} the old code printed")
    gate(getattr(stall, "partial", None) == body[0x1000:],
         "the partial bytes ride on the exception, and are the ones that arrived",
         f"{len(getattr(stall, 'partial', b''))} bytes")

    # and the session writes them out
    session = c.Session.__new__(c.Session)
    session.test, session.stage, session.started_utc = "T", "s", "now"
    session.events, session.files, session.results = [], {}, {}
    session.write = False
    session.say = lambda text: None
    saved = {}
    session.save_bytes = lambda name, data: saved.setdefault(name, data)
    session.finish = lambda status, error=None: None
    kept = session.__exit__(type(stall), stall, None)
    gate(saved.get("partial_answer.txt") == body[0x1000:],
         "Session.__exit__ saves them as partial_answer.txt",
         f"{len(saved.get('partial_answer.txt', b''))} bytes")
    gate(kept is True, "and a stop rule is still a clean end, not a crash")

    # negative control: a clean answer leaves nothing behind to salvage
    saved.clear()
    session.events, session.files = [], {}
    session.__exit__(None, None, None)
    gate(not saved, "negative control: a completed stage saves no partial_answer.txt")

    # and the pre-flight no longer dies on a stale result file it cannot read whole
    gate(*preflight_survives_a_stalled_old_result(stall.partial))

    # the timeouts a broken part now costs, against the measured healthy gaps
    gate(c.SENSER_FIRST_READ_MS == 15000 and c.SENSER_RETRY_READ_MS == 2000,
         "one generous first wait, then short retries",
         f"first={c.SENSER_FIRST_READ_MS} ms, retry={c.SENSER_RETRY_READ_MS} ms")
    seen, expired = timeouts_asked_for(body)
    gate(seen[:1] == [c.SENSER_FIRST_READ_MS] and set(seen[1:]) == {c.SENSER_RETRY_READ_MS},
         "the first attempt of a part asks for the long timeout and no later one does",
         f"{seen[:3]} ... {seen[-2:]}  ({len(seen)} reads)")
    waited = sum(expired) / 1000.0
    gate(waited <= 25 and len(expired) == 6,
         "the six waits a broken part costs now total 25 s, not 90",
         f"{len(expired)} expired waits, {waited:.0f} s: {expired}")

    # and the flat 3 s tail wait is now a poll with the same cap
    for name, rows, want_fast in (
            ("returns as soon as the camera is back as mass storage",
             [{"instance_id": "USB 054C:0C02 1-6.2.1", "class": "8", "service": "usb-storage",
               "name": "ILCE-7M3"}], True),
            ("still honours the 3 s cap when it never comes back", [], False)):
        session = types.SimpleNamespace(log=lambda *a, **k: None)
        import time as _t
        c.pnp_sony_devices = lambda: rows
        t0 = _t.monotonic()
        got = c.wait_for_mass_storage(session, "test", cap=0.6, poll=0.02)
        dt = _t.monotonic() - t0
        ok = got == rows and ((dt < 0.2) if want_fast else (0.55 <= dt < 1.2))
        gate(ok, name, f"{dt * 1000:.0f} ms")

    print(f"\n{sum(res)} of {len(res)} gates passed")
    print("SELFTEST PASS" if all(res) else "SELFTEST FAIL")
    return 0 if all(res) else 1


if __name__ == "__main__":
    sys.exit(main())
