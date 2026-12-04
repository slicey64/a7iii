#!/bin/bash
# Fast targeted Ghidra 12.2 headless decompiler wrapper for A7 III av-cam.bin (base 0x635c6000).
# Uses a user-owned scratch project under /tmp so it never hits NotOwnerException on shared .gpr files.
# Usage:
#   FW=/path/to/av-cam.bin bash research/deep_analysis/scripts/ghidra_decomp.sh <out.c> <va1> [va2 ...]
set -euo pipefail

if [ "$#" -lt 2 ]; then
  echo "Usage: $0 <out.c> <hex_va1> [hex_va2 ...]" >&2
  exit 2
fi

OUT="$1"
shift

DEFAULT_FW="/home/brennan/a7iii/fw_unpacked/firmware.tar_unpacked/0700_part_image/dev/nflasha3_unpacked/av-cam.bin"
FW_PATH="${FW:-$DEFAULT_FW}"
GHIDRA_DIR="${GHIDRA_HOME:-/home/brennan/ghidra_12.2_PUBLIC_20261016/ghidra_12.2_PUBLIC}"
HEADLESS="$GHIDRA_DIR/support/analyzeHeadless"
JAVA_HOME_DIR="${JAVA_HOME:-/usr/lib/jvm/java-27-openjdk}"

PROJ_ROOT="/tmp/ghidra_work_${USER:-user}"
PROJ_NAME="a7iii_decomp"
CFG_DIR="${XDG_CONFIG_HOME:-$PROJ_ROOT/cfg}"
DATA_DIR="${XDG_DATA_HOME:-$PROJ_ROOT/data}"
CACHE_DIR="${XDG_CACHE_HOME:-$PROJ_ROOT/cache}"
SCRIPT_DIR="$PROJ_ROOT/scripts"
mkdir -p "$PROJ_ROOT" "$CFG_DIR" "$DATA_DIR" "$CACHE_DIR" "$SCRIPT_DIR" "$(dirname "$OUT")"

cat > "$SCRIPT_DIR/DecompSelected.java" <<'JAVA'
import ghidra.app.script.GhidraScript;
import ghidra.app.cmd.disassemble.DisassembleCommand;
import ghidra.app.decompiler.*;
import ghidra.program.model.address.*;
import ghidra.program.model.lang.Register;
import ghidra.program.model.listing.*;
import java.io.*;
import java.math.BigInteger;

public class DecompSelected extends GhidraScript {
    @Override
    public void run() throws Exception {
        String[] a = getScriptArgs();
        PrintWriter w = new PrintWriter(new FileWriter(a[0]));
        DecompInterface di = new DecompInterface();
        di.openProgram(currentProgram);
        FunctionManager fm = currentProgram.getFunctionManager();
        Register tmode = currentProgram.getLanguage().getRegister("TMode");
        int tx = currentProgram.startTransaction("Create target functions");
        try {
            for (int i = 1; i < a.length; i++) {
                long v = Long.parseLong(a[i].replace("0x", ""), 16);
                Address ad = toAddr(v);
                if (getInstructionAt(ad) == null) {
                    if (tmode != null) {
                        currentProgram.getProgramContext().setValue(tmode, ad, ad, BigInteger.ONE);
                    }
                    DisassembleCommand dcmd = new DisassembleCommand(ad, null, true);
                    dcmd.applyTo(currentProgram, monitor);
                }
                if (fm.getFunctionAt(ad) == null) {
                    fm.createFunction(null, ad, new AddressSet(ad, ad), ghidra.program.model.symbol.SourceType.USER_DEFINED);
                }
            }
        } finally {
            currentProgram.endTransaction(tx, true);
        }
        for (int i = 1; i < a.length; i++) {
            Address ad = toAddr(Long.parseLong(a[i].replace("0x", ""), 16));
            Function f = fm.getFunctionAt(ad);
            if (f == null) f = fm.getFunctionContaining(ad);
            if (f == null) { w.println("==== no function at " + ad); continue; }
            w.printf("==== %s @ %s%n", f.getName(), f.getEntryPoint());
            DecompileResults res = di.decompileFunction(f, 180, monitor);
            w.println(res.decompileCompleted() ? res.getDecompiledFunction().getC() : "(failed " + res.getErrorMessage() + ")");
        }
        w.close();
    }
}
JAVA

export JAVA_HOME="$JAVA_HOME_DIR"
export HOME="$CFG_DIR"
export XDG_CONFIG_HOME="$CFG_DIR"
export XDG_DATA_HOME="$DATA_DIR"
export XDG_CACHE_HOME="$CACHE_DIR"

if [ -f "$PROJ_ROOT/$PROJ_NAME.gpr" ]; then
  "$HEADLESS" "$PROJ_ROOT" "$PROJ_NAME" \
    -process "av-cam.bin" -noanalysis \
    -scriptPath "$SCRIPT_DIR" \
    -postScript DecompSelected.java "$OUT" "$@"
else
  "$HEADLESS" "$PROJ_ROOT" "$PROJ_NAME" \
    -import "$FW_PATH" \
    -loader BinaryLoader -loader-baseAddr 0x635c6000 \
    -processor ARM:LE:32:Cortex \
    -noanalysis \
    -scriptPath "$SCRIPT_DIR" \
    -postScript DecompSelected.java "$OUT" "$@"
fi
