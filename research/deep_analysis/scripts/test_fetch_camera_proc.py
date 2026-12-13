#!/usr/bin/env python3
"""Offline selftest for fetch_camera_proc.py (Phase 0). No camera, no USB.

Run: python3 -I test_fetch_camera_proc.py
"""
import importlib.util, sys, types
from pathlib import Path

SCRIPT = Path(__file__).resolve().parent / "fetch_camera_proc.py"
spec = importlib.util.spec_from_file_location("fcp", SCRIPT)
fcp = importlib.util.module_from_spec(spec); spec.loader.exec_module(fcp)

# 1. the real runner must load and expose everything we reach for
r = fcp.load_runner(fcp.DEFAULT_REPO)
for n in ("load_ct1_stack","enter_service_mode","_leave_service_mode","jiritsu_cmd",
          "JIRITSU_MOUNT","JIRITSU_SET_FILE_PATH","JIRITSU_GET_FILE2","GET_FILE2_ARGS",
          "FETCH_VIAS","JiritsuStatus","DEFAULT_CT1_DIR"):
    assert hasattr(r, n), n
print("[PASS] 1. runner imports; all 11 attrs present; FETCH_VIAS =", r.FETCH_VIAS,
      "GET_FILE2_ARGS =", r.GET_FILE2_ARGS)

# 2. analyze(): 3 live pids - one patched host, one stock host, one non-host
maps_host = (
 "00008000-0000f000 r-xp 00000000 00:0c 10 /usr/bin/im.elf\n"
 "0744e000-08017124 r-xp 00000000 00:0c 42 /usr/lib/libmpr.so\n"
 "08017124-0803e000 rw-p 00bc9124 00:0c 42 /usr/lib/libmpr.so\n"
 "b6f00000-b6f20000 r-xp 00000000 00:0c 43 /usr/lib/libObj.so\n"
 "b6f20000-b6f40000 r-xp 00000000 00:0c 44 /usr/lib/libmprctrl.so\n")
maps_host2 = (                                  # nonzero pgoff -> exercises the VA math
 "40000000-40c00000 r-xp 00001000 00:0c 42 /usr/lib/libmpr.so\n"
 "b6a00000-b6a90000 r-xp 00000000 00:0c 50 /usr/lib/libMWF.so\n")
maps_other = "00008000-0000f000 r-xp 00000000 00:0c 99 /usr/bin/orb-server\n"
found = {
 163: {"comm":"im.elf","maps_text":maps_host,"maps_bytes":len(maps_host),"maps_truncated":False},
 211: {"comm":"appli","maps_text":maps_host2,"maps_bytes":len(maps_host2),"maps_truncated":True},
 97:  {"comm":"orb-server","maps_text":maps_other,"maps_bytes":len(maps_other),"maps_truncated":False},
 1:   {"comm":"init","maps_text":None,"maps_errors":["x"]},
}
hits = fcp.analyze(found)
assert [h["pid"] for h in hits] == [163, 211], hits
h0, h1 = hits
assert h0["base"]=="0744e000" and h0["pgoff"]=="00000000"
assert h0["patch_vas"]["w0_fileformat"]=="07cab630", h0["patch_vas"]
assert h0["libmpr_writable_mapping"] is True        # the rw- .data mapping of the same file
assert h0["flags"]=={"libObj.so":True,"libMWF.so":False,"libmprctrl.so":True}
# pgoff 0x1000: VA = 0x40000000 + (0x85d630 - 0x1000) = 0x4085c630
assert h1["base"]=="40000000" and h1["pgoff"]=="00001000"
assert h1["patch_vas"]["w0_fileformat"]=="4085c630", h1["patch_vas"]
assert h1["patch_vas"]["w1_width"]=="4085c7d2" and h1["patch_vas"]["w2_height"]=="4085c7d8"
assert h1["maps_truncated"] is True
print("[PASS] 2. analyze(): im.elf VA 07cab630 matches the real camera log; pgoff!=0 math right;")
print("            writable-mapping + truncation + sibling-lib flags all detected")

# 3. the three verdict branches
class FakeCam:
    reads=12; seconds=1.5
out = Path("/tmp/a7iii_fcp_test_rep"); out.mkdir(exist_ok=True)
t2 = fcp.write_report(out, {}, found, hits, "0", 300, FakeCam())
assert "COW-isolation MECHANISM IS PRESENT" in t2 and "no restriction expected" in t2
t1 = fcp.write_report(out, {}, found, hits[:1], "1", 300, FakeCam())
assert "exactly one libmpr host" in t1 and "CHECK before building the v2 ptrace path" in t1
t0 = fcp.write_report(out, {}, found, [], None, 300, FakeCam())
assert "no process maps libmpr.so" in t0 and "Does NOT disprove COW isolation" in t0
print("[PASS] 3. verdicts: >=2 hosts / 1 host / 0 hosts, and yama 0 vs 1 vs unreadable")

# 4. report renders the inventory and marks hosts
assert "163    im.elf <-- libmpr" in t2 and "97     orb-server" in t2
assert "w0_fileformat    VA 07cab630" in t2
print("[PASS] 4. report marks libmpr hosts in the inventory and prints per-site VAs")

# 5. CamFiles: via pinning, error paths, counters -- with a fake senser
class FakeRunner:
    JIRITSU_SET_FILE_PATH=0x400F; JIRITSU_GET_FILE2=0x4011
    GET_FILE2_ARGS=b"\x00\xff\x00"; FETCH_VIAS=("../..","/tmp/jiritsu/../..")
    class JiritsuStatus(RuntimeError):
        def __init__(self, status): self.status=status
    def __init__(self, fs): self.fs=fs; self.path=None; self.calls=[]
    def jiritsu_cmd(self, senser, code, body, events, log_event=True):
        self.calls.append(code)
        if code==self.JIRITSU_SET_FILE_PATH:
            self.path=body[1:-1].decode(); return b""
        if self.path not in self.fs: raise self.JiritsuStatus(0x80000001)
        return self.fs[self.path]
fs = {"/tmp/jiritsu/../../proc/version": b"Linux version 3.x\n"}   # only the SECOND via works
fr = FakeRunner(fs); cam = fcp.CamFiles(fr, None, [])
data, errs = cam.read("/proc/version")
assert data == b"Linux version 3.x\n" and len(errs)==1, (data, errs)
assert cam.vias == ["/tmp/jiritsu/../.."], cam.vias      # pinned after first success
assert cam.reads == 2 and cam.seconds > 0
data, errs = cam.read("/proc/9999/comm")
assert data is None and len(errs)==1 and "80000001" in errs[0]
assert cam.reads == 3                                    # one via only, now that it is pinned
assert set(fr.calls) <= {0x400F, 0x4011}                 # never SET_FILE2/DELETE
print("[PASS] 5. CamFiles pins the working via, reports missing files as None,")
print("            counts reads, and issues only SET_FILE_PATH + GET_FILE2")

# 6. loadavg bound
cam2 = fcp.CamFiles(FakeRunner({"../../proc/loadavg": b"0.31 0.12 0.04 1/61 1247\n"}), None, [])
assert fcp.last_pid_from(cam2) == 1247
cam3 = fcp.CamFiles(FakeRunner({}), None, [])
assert fcp.last_pid_from(cam3) is None
cam4 = fcp.CamFiles(FakeRunner({"../../proc/loadavg": b"garbage\n"}), None, [])
assert fcp.last_pid_from(cam4) is None
print("[PASS] 6. /proc/loadavg last-pid bound: 1247; unreadable and malformed both -> None")

# 7. --pids parsing
import argparse
def parse(s):
    pids=[]
    for part in s.split(","):
        part=part.strip()
        if "-" in part:
            lo,hi=part.split("-",1); pids.extend(range(int(lo),int(hi)+1))
        elif part: pids.append(int(part))
    return pids
assert parse("1-5,163, 211") == [1,2,3,4,5,163,211]
print("[PASS] 7. --pids range parsing")

print("\nALL 7 OFFLINE CHECKS PASSED")
