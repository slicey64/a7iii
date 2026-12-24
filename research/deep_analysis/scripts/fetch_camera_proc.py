#!/usr/bin/env python3
"""Phase 0 of docs/history/briefs/k_libmpr_process_enum.md — read the camera's /proc over USB. READ-ONLY.

Answers: which Linux processes map libmpr.so, and what is yama's ptrace_scope. It needs NO
camera-side code: run_a7m3_ram_test.py's log fetch is a generic arbitrary-path file reader
(JIRITSU_SET_FILE_PATH 0x400F + JIRITSU_GET_FILE2 0x4011), and nothing restricts the path to
/tmp_bt. This script reuses that runner's transport helpers unmodified.

Only three Jiritsu commands are ever issued: MOUNT, SET_FILE_PATH, GET_FILE2. Never SET_FILE2,
never FILE_DELETE2, no /dev/mem, no writes of any kind, no mod staged, nothing built.

CAVEAT THAT GOES IN THE REPORT: this enters service mode (0C02 -> 0336), so it samples the
process table IN SERVICE MODE. Finding >=2 libmpr hosts proves the COW-isolation mechanism is
present. Finding only one does NOT disprove it -- that needs Phase 1 (LibmprEnum.mod), which
samples during normal operation and can also read /proc/<pid>/mem at the patch sites.

Usage (operator runs this; agents do not touch camera/USB/sudo):
    sudo /home/brennan/.venv-a7iii/bin/python /home/brennan/a7iii-deep-analysis/research/deep_analysis/scripts/fetch_camera_proc.py --probe-only      # 5 s gate, do this first
    sudo /home/brennan/.venv-a7iii/bin/python /home/brennan/a7iii-deep-analysis/research/deep_analysis/scripts/fetch_camera_proc.py  # full scan + report
"""
from __future__ import annotations

import argparse
import datetime
import importlib.util
import json
import os
from pathlib import Path
import sys
import time
import traceback

DEFAULT_REPO = Path(os.environ.get("A7III_PACK_DIR", Path(__file__).resolve().parents[3] / "pack"))
DEFAULT_OUT = Path("/home/brennan/a7iii-deep-analysis/research/deep_analysis/runs/camera_proc")

# libmpr patch sites (file offset == VA; single R E PT_LOAD at p_offset 0 / p_vaddr 0).
SITES = {
    "w0_fileformat": 0x85D630,   # subs r3,#0x1b  stock 0b601b3b -> patched 0b601a3b
    "w1_width": 0x85D7D2,        # mov.w r3,#0xf00   stock 4ff47063
    "w2_height": 0x85D7D8,       # mov.w r3,#0x870   stock 4ff40763
}
SO_FLAGS = ("libObj.so", "libMWF.so", "libmprctrl.so")

# Cheap gate: if these are unreadable, GET_FILE2 cannot serve zero-st_size pseudo-files.
PROBE_PATHS = (
    "/proc/version",
    "/proc/uptime",
    "/proc/loadavg",
    "/proc/sys/kernel/yama/ptrace_scope",
    "/proc/1/comm",
    "/proc/1/maps",
)


def load_runner(repo_dir: Path):
    """Import run_a7m3_ram_test.py by path, without putting the untrusted repo on sys.path."""
    path = (repo_dir / "run_a7m3_ram_test.py").resolve()
    if not path.is_file():
        raise FileNotFoundError(f"runner not found: {path} (pass --repo-dir)")
    spec = importlib.util.spec_from_file_location("a7m3_runner", path)
    if spec is None or spec.loader is None:
        raise ImportError(f"cannot load {path}")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    for name in ("load_ct1_stack", "enter_service_mode", "_leave_service_mode", "jiritsu_cmd",
                 "JIRITSU_MOUNT", "JIRITSU_SET_FILE_PATH", "JIRITSU_GET_FILE2",
                 "GET_FILE2_ARGS", "FETCH_VIAS", "JiritsuStatus", "DEFAULT_CT1_DIR"):
        if not hasattr(mod, name):
            raise AttributeError(f"{path.name} lacks {name}; runner changed shape")
    return mod


class CamFiles:
    """Read-only arbitrary-path reader over the runner's authenticated senser session."""

    def __init__(self, runner, senser, events: list[dict]):
        self.r = runner
        self.senser = senser
        self.events = events
        self.vias = list(runner.FETCH_VIAS)
        self.reads = 0
        self.seconds = 0.0

    def read(self, path: str, *, log: bool = False) -> tuple[bytes | None, list[str]]:
        """Return (data, errors). data is None when every via failed. Pins the first via that works."""
        errors: list[str] = []
        for via in list(self.vias):
            t0 = time.monotonic()
            try:
                self.r.jiritsu_cmd(self.senser, self.r.JIRITSU_SET_FILE_PATH,
                                   b"\x00" + (via + path).encode("ascii") + b"\x00",
                                   self.events, log_event=log)
                data = self.r.jiritsu_cmd(self.senser, self.r.JIRITSU_GET_FILE2,
                                          self.r.GET_FILE2_ARGS, self.events, log_event=log)
            except self.r.JiritsuStatus as exc:
                errors.append(f"{via}: status {exc.status:#010x}")
                continue
            finally:
                self.seconds += time.monotonic() - t0
                self.reads += 1
            if len(self.vias) > 1:          # pin the working via; halves the scan's round trips
                self.vias = [via]
            return data, errors
        return None, errors


def run_probe(cam: CamFiles) -> tuple[bool, dict[str, object]]:
    """The gate. True iff procfs pseudo-files come back with real content."""
    out: dict[str, object] = {}
    ok = False
    print("--- Phase 0 gate: can GET_FILE2 read zero-st_size pseudo-files? ---")
    for path in PROBE_PATHS:
        data, errors = cam.read(path, log=True)
        if data is None:
            out[path] = {"result": "unreadable", "errors": errors}
            print(f"  {path:42s} UNREADABLE  ({'; '.join(errors)})")
            continue
        text = data.decode("utf-8", "replace").strip()
        out[path] = {"result": "ok", "bytes": len(data),
                     "head": text[:200]}
        print(f"  {path:42s} {len(data):6d} B  {text[:70]!r}")
        if data:
            ok = True
    return ok, out


def last_pid_from(cam: CamFiles) -> int | None:
    """/proc/loadavg's final field is the last PID assigned -- bounds the scan cheaply."""
    data, _ = cam.read("/proc/loadavg")
    if not data:
        return None
    try:
        return int(data.decode("ascii", "replace").split()[-1])
    except (ValueError, IndexError):
        return None


def scan_pids(cam: CamFiles, pids, out_dir: Path) -> dict[int, dict[str, object]]:
    """Read comm (cheap existence test) then maps, only for pids that exist."""
    proc_dir = out_dir / "proc"
    proc_dir.mkdir(parents=True, exist_ok=True)
    found: dict[int, dict[str, object]] = {}
    consecutive_hard_errors = 0
    for i, pid in enumerate(pids):
        if i and i % 50 == 0:
            rate = cam.seconds / max(cam.reads, 1)
            print(f"  ... pid {pid} ({i}/{len(pids)}), {len(found)} live, {rate*1000:.0f} ms/read")
        try:
            comm, _ = cam.read(f"/proc/{pid}/comm")
        except Exception as exc:  # noqa: BLE001  transport-level failure, not a missing file
            consecutive_hard_errors += 1
            print(f"  !! pid {pid}: transport error {exc!r}")
            if consecutive_hard_errors >= 25:
                print("  !! 25 consecutive transport errors -- aborting scan", file=sys.stderr)
                break
            continue
        consecutive_hard_errors = 0
        if comm is None:
            continue                                  # pid does not exist
        name = comm.decode("utf-8", "replace").strip()
        (proc_dir / f"{pid}.comm").write_bytes(comm)
        maps, errors = cam.read(f"/proc/{pid}/maps")
        entry: dict[str, object] = {"comm": name}
        if maps is None:
            entry["maps"] = None
            entry["maps_errors"] = errors
        else:
            (proc_dir / f"{pid}.maps").write_bytes(maps)
            entry["maps_bytes"] = len(maps)
            entry["maps_truncated"] = bool(maps) and not maps.endswith(b"\n")
            entry["maps_text"] = maps.decode("utf-8", "replace")
        found[pid] = entry
    return found


def analyze(found: dict[int, dict[str, object]]) -> list[dict[str, object]]:
    """Per-pid libmpr mapping facts: base, pgoff, computed patch VAs, sibling-library flags."""
    hits: list[dict[str, object]] = []
    for pid, entry in sorted(found.items()):
        text = entry.get("maps_text")
        if not isinstance(text, str) or "libmpr.so" not in text:
            continue
        base = pgoff = None
        writable = False
        for line in text.splitlines():
            if "libmpr.so" not in line:
                continue
            fields = line.split()
            if len(fields) < 3:
                continue
            perms = fields[1]
            if "w" in perms:
                writable = True
            if base is None and "x" in perms and "r" in perms:
                try:
                    base = int(fields[0].split("-")[0], 16)
                    pgoff = int(fields[2], 16)
                except ValueError:
                    base = pgoff = None
        hit: dict[str, object] = {
            "pid": pid,
            "comm": entry.get("comm"),
            "base": None if base is None else f"{base:08x}",
            "pgoff": None if pgoff is None else f"{pgoff:08x}",
            "libmpr_writable_mapping": writable,
            "flags": {so: (so in text) for so in SO_FLAGS},
            "maps_truncated": entry.get("maps_truncated", False),
        }
        if base is not None and pgoff is not None:
            hit["patch_vas"] = {k: f"{base + (off - pgoff):08x}" for k, off in SITES.items()}
        hits.append(hit)
    return hits


def write_report(out_dir: Path, probe: dict, found: dict, hits: list, yama: str | None,
                 scanned, cam: CamFiles) -> str:
    lines: list[str] = []
    add = lines.append
    add("Phase 0 — camera /proc snapshot (SERVICE MODE)")
    add(f"taken: {datetime.datetime.now(datetime.timezone.utc).isoformat()}")
    add(f"pids probed: {scanned}   live: {len(found)}   libmpr hosts: {len(hits)}")
    add(f"yama/ptrace_scope: {yama if yama is not None else 'unreadable/absent'}")
    add(f"USB reads: {cam.reads} in {cam.seconds:.1f}s")
    add("")
    add("libmpr.so hosts")
    add("-" * 78)
    if not hits:
        add("  (none)")
    for h in hits:
        flags = "".join(k[3] if v else "-" for k, v in h["flags"].items())  # O / M / m
        add(f"  pid {h['pid']:<6} comm={h['comm']:<16} base={h['base']} pgoff={h['pgoff']} "
            f"flags[Obj,MWF,mprctrl]={flags}"
            + ("  WRITABLE-MAPPING" if h["libmpr_writable_mapping"] else "")
            + ("  MAPS-TRUNCATED" if h["maps_truncated"] else ""))
        if "patch_vas" in h:
            for k, va in h["patch_vas"].items():
                add(f"        {k:16s} VA {va}   (file off {SITES[k]:#08x})")
    add("")
    add("verdict")
    add("-" * 78)
    if not hits:
        add("  INCONCLUSIVE: no process maps libmpr.so in this service-mode snapshot.")
        add("  Does NOT disprove COW isolation. Run Phase 1 (LibmprEnum.mod), which samples")
        add("  during normal operation and after recording.")
    elif len(hits) == 1:
        add("  INCONCLUSIVE: exactly one libmpr host here. Service mode may not show the")
        add("  record-path process. Run Phase 1 before discarding hypothesis 1 (COW isolation).")
    else:
        add(f"  {len(hits)} libmpr hosts -> the COW-isolation MECHANISM IS PRESENT: an in-process")
        add("  mprotect+write in one of them cannot reach the others. This is hypothesis 1's")
        add("  precondition, confirmed. Next: v2 patches 0x85d630 in every pid listed above")
        add("  (codex lane: ptrace ATTACH/PEEKDATA/POKEDATA/DETACH per Reply 13).")
    if yama in ("0", None):
        add(f"  yama={yama!r}: no restriction expected on cross-process ptrace as root.")
    elif yama is not None:
        add(f"  yama={yama!r}: CHECK before building the v2 ptrace path (scope>0 restricts attach).")
    add("")
    add("process inventory (pid comm)")
    add("-" * 78)
    for pid, entry in sorted(found.items()):
        mark = " <-- libmpr" if any(h["pid"] == pid for h in hits) else ""
        add(f"  {pid:<6} {entry.get('comm','')}{mark}")
    text = "\n".join(lines) + "\n"
    (out_dir / "proc_report.txt").write_text(text, encoding="utf-8")
    (out_dir / "proc_report.json").write_text(
        json.dumps({"probe": probe, "yama": yama, "hits": hits,
                    "inventory": {str(p): e.get("comm") for p, e in sorted(found.items())},
                    "reads": cam.reads, "seconds": round(cam.seconds, 2)},
                   indent=2) + "\n", encoding="utf-8")
    return text


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--repo-dir", type=Path, default=DEFAULT_REPO,
                    help="dir holding run_a7m3_ram_test.py (its transport is reused)")
    ap.add_argument("--ct1-dir", type=Path, default=None, help="CT1_usb_first_contact (default: runner's)")
    ap.add_argument("--out-dir", type=Path, default=None, help="default: <DEFAULT_OUT>/<timestamp>")
    ap.add_argument("--pid-max", type=int, default=4096, help="upper bound if /proc/loadavg is unreadable")
    ap.add_argument("--pids", type=str, default=None, help="comma/range list, e.g. 1-200,163 (skips bounding)")
    ap.add_argument("--probe-only", action="store_true", help="run the 6-file gate and stop")
    args = ap.parse_args(argv)

    try:
        runner = load_runner(args.repo_dir)
    except Exception as exc:  # noqa: BLE001
        print(f"FAIL loading runner: {exc}", file=sys.stderr)
        return 1
    ct1_dir = args.ct1_dir or runner.DEFAULT_CT1_DIR
    try:
        stack = runner.load_ct1_stack(Path(ct1_dir))
    except Exception as exc:  # noqa: BLE001
        print(f"FAIL CT1/PMCA stack unavailable: {exc}", file=sys.stderr)
        return 1

    stamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
    out_dir = args.out_dir or (DEFAULT_OUT / stamp)
    out_dir.mkdir(parents=True, exist_ok=True)
    events: list[dict] = []
    exit_code = 0
    print(f"READ-ONLY /proc snapshot. MOUNT + SET_FILE_PATH + GET_FILE2 only. Output: {out_dir}")

    session = auth = None
    mounted = False
    try:
        session, auth, senser = runner.enter_service_mode(stack, events)
        runner.jiritsu_cmd(senser, runner.JIRITSU_MOUNT, b"\x00\x00", events)
        mounted = True
        cam = CamFiles(runner, senser, events)

        ok, probe = run_probe(cam)
        if not ok:
            print("\nGATE FAILED: procfs is not readable through GET_FILE2.")
            print("Phase 0 is blocked -- go to Phase 1 (LibmprEnum.mod). Nothing else attempted.")
            write_report(out_dir, probe, {}, [], None, 0, cam)
            return 3
        print("\nGATE PASSED: procfs is readable over USB.\n")
        if args.probe_only:
            write_report(out_dir, probe, {}, [], None, 0, cam)
            print(f"Probe output: {out_dir}")
            return 0

        yama_raw, _ = cam.read("/proc/sys/kernel/yama/ptrace_scope")
        yama = yama_raw.decode("ascii", "replace").strip() if yama_raw else None

        if args.pids:
            pids: list[int] = []
            for part in args.pids.split(","):
                part = part.strip()
                if "-" in part:
                    lo, hi = part.split("-", 1)
                    pids.extend(range(int(lo), int(hi) + 1))
                elif part:
                    pids.append(int(part))
        else:
            last = last_pid_from(cam)
            hi = min(last + 64, args.pid_max) if last else args.pid_max
            print(f"last pid from /proc/loadavg: {last!r} -> scanning 1..{hi}")
            pids = list(range(1, hi + 1))

        per_read = cam.seconds / max(cam.reads, 1)
        print(f"~{per_read*1000:.0f} ms/read -> rough ETA {per_read*len(pids)/60:.1f} min for "
              f"{len(pids)} pids (plus one maps read per live pid)\n")

        found = scan_pids(cam, pids, out_dir)
        hits = analyze(found)
        print()
        print(write_report(out_dir, probe, found, hits, yama, len(pids), cam))
    except Exception:  # noqa: BLE001
        traceback.print_exc()
        exit_code = 1
    finally:
        if mounted:
            try:
                runner.jiritsu_cmd(senser, runner.JIRITSU_MOUNT, b"\x00\x01", events)
            except Exception as exc:  # noqa: BLE001
                print(f"cleanup umount error: {exc!r}", file=sys.stderr)
        if session is not None and auth is not None:
            try:
                runner._leave_service_mode(stack, session, auth, events)
            except Exception as exc:  # noqa: BLE001
                print(f"cleanup service-exit error: {exc!r}", file=sys.stderr)
        (out_dir / "fetch_proc_events.json").write_text(
            json.dumps({"events": events, "exit_code": exit_code}, indent=2) + "\n", encoding="utf-8")
        print(f"Saved: {out_dir}")
    return exit_code


if __name__ == "__main__":
    sys.exit(main())
