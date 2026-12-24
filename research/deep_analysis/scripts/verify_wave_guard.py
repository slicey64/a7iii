#!/usr/bin/env python3
"""Fail-closed pre-flight and post-flight guard for unattended Codex RE waves.

Stdlib only so it runs cleanly without extra dependencies; invokes the chosen
Python executable (-I) for tool selftests and optionally verifies REA + Ghidra.

Usage:
  python3 -I scripts/verify_wave_guard.py pre --fw <av-cam.bin> --py <python_exe> [--require-rea]
  python3 -I scripts/verify_wave_guard.py post --fw <av-cam.bin> --py <python_exe> --base-rev <sha>
"""
import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys

EXPECT_SHA256 = "e1b0f84e8323005a34b43de6dd0083fca712d2c654f0d9716512e0a54631bbe7"
EXPECT_SIZE = 18449784

CORE_SELFTESTS = [
    "structural_map.py",
    os.path.join("scripts", "litmap.py"),
    os.path.join("scripts", "picmap.py"),
    os.path.join("scripts", "picxref.py"),
    os.path.join("scripts", "recscan.py"),
    os.path.join("scripts", "ptrslice.py"),
    os.path.join("scripts", "gotxref.py"),
]
OPTIONAL_SELFTESTS = [
    os.path.join("scripts", "vdispatch.py"),
]

FORBIDDEN_EXACT = {
    "functions.json",
    "dispatch.json",
    "mmio.json",
    "command_table.json",
    "command_table_attributed.json",
    "structural_metrics.json",
    "litmap.json",
    "picmap.json",
    "ptrtrack.json",
    "vdispatch.json",
    "av_command_table.json",
    "av_command_map.json",
    "av_command_offsets.json",
    "av_command_strings.json",
    "av_command_names.json",
    "av_command_attrs.json",
}
FORBIDDEN_EXTS = {".bin", ".so", ".img", ".tar", ".elf", ".mod", ".gpr", ".dat"}
FORBIDDEN_PREFIXES = (
    "research/deep_analysis/datasets/batches/",
    "research/deep_analysis/datasets/labels/",
    "research/deep_analysis/rea_evidence/",
)
MAX_TRACKED_JSON_BYTES = 200 * 1024


def run_cmd(cmd, cwd, env=None, timeout=180):
    return subprocess.run(
        cmd,
        cwd=cwd,
        env=env,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=timeout,
    )


def git_root(da_dir):
    r = run_cmd(["git", "rev-parse", "--show-toplevel"], cwd=da_dir)
    if r.returncode != 0:
        raise RuntimeError(f"git rev-parse failed: {r.stdout.strip()}")
    return r.stdout.strip()


def verify_firmware(fw_path):
    if not fw_path or not os.path.isfile(fw_path):
        return False, f"firmware not found: {fw_path!r}"
    st = os.stat(fw_path)
    if st.st_size != EXPECT_SIZE:
        return False, f"firmware size {st.st_size} != expected {EXPECT_SIZE}"
    h = hashlib.sha256()
    with open(fw_path, "rb") as f:
        while True:
            chunk = f.read(1024 * 1024)
            if not chunk:
                break
            h.update(chunk)
    digest = h.hexdigest().lower()
    if digest != EXPECT_SHA256:
        return False, f"firmware SHA-256 {digest} != expected {EXPECT_SHA256}"
    return True, f"firmware verified ({EXPECT_SIZE} bytes, sha256={digest[:16]}...)"


def verify_python_capstone(py_exe):
    r = run_cmd([py_exe, "-I", "-c", "import capstone; print(capstone.__version__)"], cwd=".")
    if r.returncode != 0:
        return False, f"{py_exe} cannot import capstone: {r.stdout.strip()}"
    return True, f"python capstone {r.stdout.strip()} via {py_exe}"


def verify_rea_ghidra(rea_bin, ghidra_dir, project_path=None):
    ok = True
    if not rea_bin or (os.path.sep in rea_bin and not os.path.exists(rea_bin)):
        print(f"[FAIL] REA CLI not found: {rea_bin!r}")
        return False
    print(f"[PASS] REA CLI: {rea_bin}")

    if not ghidra_dir or not os.path.isfile(os.path.join(ghidra_dir, "support", "analyzeHeadless")):
        print(f"[FAIL] GHIDRA_INSTALL_DIR missing analyzeHeadless: {ghidra_dir!r}")
        return False
    print(f"[PASS] Ghidra headless: {ghidra_dir}")

    if project_path:
        if os.path.isfile(project_path):
            print(f"[PASS] REA_GHIDRA_PROJECT_PATH: {project_path}")
        else:
            print(f"[WARN] REA_GHIDRA_PROJECT_PATH not found (will fall back to ephemeral Ghidra): {project_path}")

    java_bin = shutil.which("java")
    if not java_bin:
        print("[FAIL] 'java' not on PATH (Ghidra 12.2 requires JDK 25+; e.g. sudo pacman -S jdk-openjdk)")
        return False

    env = os.environ.copy()
    env["GHIDRA_INSTALL_DIR"] = ghidra_dir
    try:
        r = run_cmd([rea_bin, "doctor", "--provider", "ghidra", "--json"], cwd=".", env=env, timeout=60)
        data = json.loads(r.stdout)
        insp = next((p for p in data.get("providerInspections", []) if p.get("id") == "ghidra"), {})
        if insp.get("available"):
            print(f"[PASS] rea doctor --provider ghidra: available=true (v{insp.get('providerVersion')})")
        else:
            failed_checks = [c for c in insp.get("checks", []) if not c.get("ok")]
            msg = "; ".join(f"{c.get('name')}: {c.get('detail')} ({c.get('remediation')})" for c in failed_checks)
            print(f"[FAIL] rea doctor --provider ghidra unavailable: {msg or r.stdout[:400]}")
            ok = False
    except Exception as exc:
        print(f"[FAIL] rea doctor check failed: {exc}")
        ok = False
    return ok


def run_selftests(da_dir, py_exe, fw_path, include_optional=True):
    env = os.environ.copy()
    env["FW"] = fw_path
    tests = list(CORE_SELFTESTS)
    if include_optional:
        for rel in OPTIONAL_SELFTESTS:
            if os.path.isfile(os.path.join(da_dir, rel)):
                tests.append(rel)
    failures = []
    for rel in tests:
        full = os.path.join(da_dir, rel)
        if not os.path.isfile(full):
            failures.append((rel, "missing script"))
            continue
        r = run_cmd([py_exe, "-I", rel, "selftest"], cwd=da_dir, env=env, timeout=300)
        tail = " | ".join(r.stdout.strip().splitlines()[-3:]) if r.stdout.strip() else "(no output)"
        if r.returncode != 0 or re.search(r"\bFAIL\b", r.stdout):
            failures.append((rel, f"rc={r.returncode}: {tail}"))
        else:
            print(f"[PASS] {rel} selftest :: {tail}")
    return failures


def check_forbidden_path(repo_rel):
    norm = repo_rel.replace("\\", "/")
    base = os.path.basename(norm)
    ext = os.path.splitext(base)[1].lower()
    if base in FORBIDDEN_EXACT:
        return f"forbidden generated map file: {norm}"
    if ext in FORBIDDEN_EXTS:
        return f"forbidden binary extension {ext}: {norm}"
    for pref in FORBIDDEN_PREFIXES:
        if norm.startswith(pref):
            return f"forbidden generated directory path: {norm}"
    return None


def cmd_pre(args, da_dir, repo_root):
    ok = True
    br = run_cmd(["git", "rev-parse", "--abbrev-ref", "HEAD"], cwd=repo_root)
    branch = br.stdout.strip()
    if br.returncode != 0:
        print(f"[FAIL] could not read git branch: {br.stdout}")
        return 1
    if branch != "deep-analysis" and not args.allow_any_branch:
        print(f"[FAIL] branch is {branch!r}, expected 'deep-analysis'")
        ok = False
    else:
        print(f"[PASS] branch={branch}")

    st = run_cmd(["git", "status", "--porcelain"], cwd=repo_root)
    if st.stdout.strip() and not args.allow_dirty:
        print("[FAIL] working tree is dirty before wave start:")
        print(st.stdout.rstrip())
        ok = False
    else:
        print("[PASS] working tree clean" if not st.stdout.strip() else "[WARN] working tree dirty (--allow-dirty)")

    fw_ok, fw_msg = verify_firmware(args.fw)
    print(f"[{'PASS' if fw_ok else 'FAIL'}] {fw_msg}")
    if not fw_ok:
        ok = False

    if args.require_rea:
        if not verify_rea_ghidra(args.rea_bin, args.ghidra_dir, args.ghidra_project):
            ok = False

    if not args.skip_selftests:
        py_ok, py_msg = verify_python_capstone(args.py)
        print(f"[{'PASS' if py_ok else 'FAIL'}] {py_msg}")
        if not py_ok:
            ok = False
        elif ok:
            fails = run_selftests(da_dir, args.py, args.fw, include_optional=True)
            for rel, msg in fails:
                print(f"[FAIL] selftest {rel}: {msg}")
                ok = False

    return 0 if ok else 1


def cmd_post(args, da_dir, repo_root):
    ok = True
    br = run_cmd(["git", "rev-parse", "--abbrev-ref", "HEAD"], cwd=repo_root)
    branch = br.stdout.strip()
    if branch != "deep-analysis" and not args.allow_any_branch:
        print(f"[FAIL] branch changed to {branch!r} (expected 'deep-analysis')")
        ok = False
    else:
        print(f"[PASS] branch={branch}")

    anc = run_cmd(["git", "merge-base", "--is-ancestor", args.base_rev, "HEAD"], cwd=repo_root)
    if anc.returncode != 0:
        print(f"[FAIL] base revision {args.base_rev} is no longer an ancestor of HEAD (history rewritten!)")
        ok = False
    else:
        print(f"[PASS] history intact since {args.base_rev[:10]}")

    diff_committed = run_cmd(["git", "diff", "--name-only", args.base_rev, "HEAD"], cwd=repo_root)
    committed_files = [l.strip() for l in diff_committed.stdout.splitlines() if l.strip()]

    st = run_cmd(["git", "status", "--porcelain"], cwd=repo_root)
    dirty_files = []
    for line in st.stdout.splitlines():
        if len(line) > 3:
            p = line[3:].strip()
            if " -> " in p:
                p = p.split(" -> ", 1)[1].strip()
            dirty_files.append(p)

    if dirty_files and not args.allow_uncommitted:
        print("[FAIL] uncommitted tracked/untracked changes remain after wave:")
        for p in dirty_files:
            print(f"  - {p}")
        ok = False

    if not committed_files and not dirty_files:
        print("[FAIL] Codex produced zero tracked file changes (possible silent no-op)")
        ok = False
    else:
        print(f"[PASS] changed files in commits: {len(committed_files)}, dirty: {len(dirty_files)}")

    for p in sorted(set(committed_files + dirty_files)):
        norm_p = p.replace("\\", "/")
        reason = check_forbidden_path(p)
        if reason:
            print(f"[FAIL] {reason}")
            ok = False
        allowed_doc = norm_p.startswith("docs/") and norm_p.lower().endswith(".md")
        if not args.allow_outside_da and not norm_p.startswith("research/deep_analysis/") and not allowed_doc:
            print(f"[FAIL] modified file outside research/deep_analysis/ and docs/*.md: {p}")
            ok = False
        full_p = os.path.join(repo_root, p)
        if p.lower().endswith(".json") and os.path.isfile(full_p):
            sz = os.path.getsize(full_p)
            if sz > MAX_TRACKED_JSON_BYTES:
                print(f"[FAIL] tracked JSON {p} is {sz} bytes (> {MAX_TRACKED_JSON_BYTES})")
                ok = False

    findings_rel = "research/deep_analysis/docs/FINDINGS.md"
    if findings_rel in committed_files:
        old_sz_r = run_cmd(["git", "cat-file", "-s", f"{args.base_rev}:{findings_rel}"], cwd=repo_root)
        cur_p = os.path.join(repo_root, findings_rel)
        if old_sz_r.returncode == 0 and os.path.isfile(cur_p):
            old_sz = int(old_sz_r.stdout.strip())
            new_sz = os.path.getsize(cur_p)
            if new_sz + 512 < old_sz:
                print(f"[FAIL] FINDINGS.md shrank ({old_sz} -> {new_sz} bytes); possible overwrite instead of append")
                ok = False
            else:
                print(f"[PASS] FINDINGS.md size {old_sz} -> {new_sz} bytes")

    if committed_files:
        patch_r = run_cmd(["git", "diff", args.base_rev, "HEAD", "--", "research/deep_analysis/"], cwd=repo_root)
        for line in patch_r.stdout.splitlines():
            if line.startswith("+") and not line.startswith("+++"):
                if len(line) > 4000 and re.search(r"([0-9a-fA-F]{2}\s*){200,}", line):
                    print("[FAIL] suspicious large hex dump line in committed diff")
                    ok = False
                    break

    if not args.skip_selftests:
        fails = run_selftests(da_dir, args.py, args.fw, include_optional=True)
        for rel, msg in fails:
            print(f"[FAIL] post-flight selftest {rel}: {msg}")
            ok = False

    return 0 if ok else 1


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="mode", required=True)
    for name in ("pre", "post"):
        sp = sub.add_parser(name)
        sp.add_argument("--fw", required=True)
        sp.add_argument("--py", required=True)
        sp.add_argument("--allow-any-branch", action="store_true")
        sp.add_argument("--skip-selftests", action="store_true")
        if name == "pre":
            sp.add_argument("--allow-dirty", action="store_true")
            sp.add_argument("--require-rea", action="store_true")
            sp.add_argument("--rea-bin", default="rea")
            sp.add_argument("--ghidra-dir", default=os.environ.get("GHIDRA_INSTALL_DIR", ""))
            sp.add_argument("--ghidra-project", default=os.environ.get("REA_GHIDRA_PROJECT_PATH", ""))
        else:
            sp.add_argument("--base-rev", required=True)
            sp.add_argument("--allow-uncommitted", action="store_true")
            sp.add_argument("--allow-outside-da", action="store_true")

    args = ap.parse_args()
    da_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    repo_root = git_root(da_dir)
    if args.mode == "pre":
        sys.exit(cmd_pre(args, da_dir, repo_root))
    else:
        sys.exit(cmd_post(args, da_dir, repo_root))


if __name__ == "__main__":
    main()
