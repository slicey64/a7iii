#!/usr/bin/env python3
"""Read-only camera log fetcher using CT1's read_service_answer (safe for >32 KiB logs).

Replaces PMCA-RE's sendSenserPacket reader (which discards 512 bytes after every 0x8000
and times out on >32 KiB files such as multi-toggle libmpr_enum.log) with
ct1_common.read_service_answer, and preserves partial bytes if a transfer stalls.

Usage (operator runs; read-only MOUNT + SET_FILE_PATH + GET_FILE2 + UNMOUNT only):
    sudo /home/brennan/.venv-a7iii/bin/python /home/brennan/a7iii-deep-analysis/research/deep_analysis/scripts/fetch_mod_log.py
"""
from __future__ import annotations

import argparse
import datetime
import importlib.util
import os
from pathlib import Path
import struct
import sys
import traceback

DEFAULT_REPO = Path(os.environ.get("A7III_PACK_DIR", Path(__file__).resolve().parents[3] / "pack"))
DEFAULT_OUT = Path("/home/brennan/a7iii-deep-analysis/research/deep_analysis/runs/camera_logs")
DEFAULT_PATHS = (
    "/tmp_bt/mods/route_f_stage2.log",
    "/tmp_bt/mods/route_f_stage2a.log",
    "/tmp_bt/mods/route_f_stage2b.log",
    "/tmp_bt/mods/route_f_stage3a.log",
    "/tmp_bt/mods/route_f_stage3b0.log",
    "/tmp_bt/mods/route_f_stage3b1.log",
    "/tmp_bt/mods/route_f_stage3b1b.log",
    "/tmp_bt/mods/route_f_stage3b1b_2048.log",
    "/tmp_bt/mods/route_f_canary.log",
    "/tmp_bt/mods/libmpr_trace.log",
    "/tmp_bt/mods/step3a_dump.log",
    "/tmp_bt/mods/libmpr_enum.log",
    "/tmp_bt/mods/open_gate_probe.log",
    "/tmp_bt/mods/mod_loader.log",
    "/tmp_bt/vcd_patch_2304.log",
    "/tmp_bt/route_f_stage3b2.log",
    "/tmp_bt/route_f_yuv_probe.log",
    "/tmp_bt/wall_b1_gate_trace.log",
    "/tmp_bt/wall_b1_funnel_trace.log",
    "/tmp_bt/wall_b1_teardown_trace.log",
    "/tmp_bt/wall_b1_mask_trace.log",
    "/tmp_bt/wall_b1_wrapper_trace.log",
    "/tmp_bt/wall_b1_err_trace.log",
    "/tmp_bt/wall_b1_spica_ret_trace.log",
    "/tmp_bt/wall_b1_spica_isr_trace.log",
    "/tmp_bt/wall_b1_spica_param_dump.log",
    "/tmp_bt/wall_b1_spica_expand_dump.log",
    "/tmp_bt/wall_b1_rcv_vtable_probe.log",
    # Entry/early-exit counters from the hook at 0x63a374d8.
    "/tmp_bt/wall_b1_port6_status_probe.log",
    "/tmp_bt/wall_b1_rcv_isr_trace.log",
    "/tmp_bt/wall_b1_apl_dma_isr_trace.log",
    "/tmp_bt/wall_b1_spica_2048_fix.log",
    "/tmp_bt/wall_b1_spica_2048_fix_3e00.log",
    "/tmp_bt/wall_b1_apl2048.log",
    "/tmp_bt/wall_b1_shrink2048.log",
    "/tmp_bt/wall_b1_shrink2048_minus_h1.log",
    "/tmp_bt/wall_b1_text_imm.log",
    "/tmp_bt/wall_b1_yconly2048.log",
    "/tmp_bt/quickmenu_events.log",
    "/tmp_bt/quickmenu_osd.log",
    "/tmp_bt/native_hud_test.log",
    "/tmp_bt/mods/modsui.log",
    "/tmp_bt/mods/gpu_blit_test.log",
    "/tmp_bt/mods/modsui_gpu.log",
)


def load_runner(repo_dir: Path):
    path = (repo_dir / "run_a7m3_ram_test.py").resolve()
    if not path.is_file():
        raise FileNotFoundError(f"runner not found: {path}")
    spec = importlib.util.spec_from_file_location("a7m3_runner", path)
    if spec is None or spec.loader is None:
        raise ImportError(f"cannot load {path}")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def install_ct1_reader(senser, ct1_common) -> None:
    """Route senser.sendSenserPacket replies through ct1_common.read_service_answer."""

    def safe_send_senser_packet(pFunc, data, oData=None):
        if oData is not None:
            raise RuntimeError("oData redirection unsupported")
        header = struct.pack(
            ct1_common.SENSER_HEADER, len(data), pFunc, senser._sequence, 0, 0, 0, 0
        )
        senser.driver.write(header + bytes(data))
        response, out = ct1_common.read_service_answer(senser.driver, senser._sequence)
        senser._sequence += 1
        return response, out

    senser.sendSenserPacket = safe_send_senser_packet


def read_cam_file(runner, senser, cam_path: str, events: list[dict]) -> tuple[bytes | None, str]:
    errors = []
    for via in runner.FETCH_VIAS:
        try:
            runner.jiritsu_cmd(
                senser,
                runner.JIRITSU_SET_FILE_PATH,
                b"\x00" + (via + cam_path).encode("ascii") + b"\x00",
                events,
            )
            data = runner.jiritsu_cmd(senser, runner.JIRITSU_GET_FILE2, runner.GET_FILE2_ARGS, events)
            return data, f"ok {len(data)} B via {via}"
        except runner.JiritsuStatus as exc:
            errors.append(f"{via}: {exc.status:#010x}" if hasattr(exc, "status") else f"{via}: {exc}")
        except Exception as exc:
            partial = getattr(exc, "partial", None)
            if partial:
                return partial, f"partial {len(partial)} B via {via} ({exc})"
            errors.append(f"{via}: {exc}")
    return None, "not read (" + "; ".join(errors) + ")"


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--repo-dir", type=Path, default=DEFAULT_REPO)
    ap.add_argument("--ct1-dir", type=Path, default=None)
    ap.add_argument("--out-dir", type=Path, default=None)
    ap.add_argument("paths", nargs="*", default=list(DEFAULT_PATHS))
    args = ap.parse_args(argv)

    runner = load_runner(args.repo_dir)
    ct1_dir = Path(args.ct1_dir or runner.DEFAULT_CT1_DIR)
    stack = runner.load_ct1_stack(ct1_dir)
    import ct1_common  # imported onto sys.path by load_ct1_stack

    stamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
    out_dir = args.out_dir or (DEFAULT_OUT / stamp)
    out_dir.mkdir(parents=True, exist_ok=True)
    events: list[dict] = []
    session = auth = senser = None
    mounted = False
    rc = 0
    try:
        session, auth, senser = runner.enter_service_mode(stack, events)
        install_ct1_reader(senser, ct1_common)
        runner.jiritsu_cmd(senser, runner.JIRITSU_MOUNT, b"\x00\x00", events)
        mounted = True
        for cam_path in args.paths:
            data, status = read_cam_file(runner, senser, cam_path, events)
            print(f"  {cam_path}: {status}")
            if data is not None:
                (out_dir / Path(cam_path).name).write_bytes(data)
    except Exception:
        traceback.print_exc()
        rc = 1
    finally:
        if mounted and senser is not None:
            try:
                runner.jiritsu_cmd(senser, runner.JIRITSU_MOUNT, b"\x00\x01", events)
            except Exception as exc:
                print(f"cleanup umount error: {exc!r}", file=sys.stderr)
        if session is not None and auth is not None:
            try:
                runner._leave_service_mode(stack, session, auth, events)
            except Exception as exc:
                print(f"cleanup service-exit error: {exc!r}", file=sys.stderr)
        print(f"Saved in: {out_dir}")
    return rc


if __name__ == "__main__":
    raise SystemExit(main())
