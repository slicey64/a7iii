# ARMv7 Headless Ghidra + Codex Workflow
- **Target:** ARM32 v7 Little-Endian (`ARM:LE:32:v7`). Watch for Thumb-2 mode (`TMode=1`, odd branch targets) and MMIO peripheral register bitmasks.
- **Minimize Headless Runs:** Do NOT invoke `analyzeHeadless` for single-function queries. Rely on the dumped files in `./exports/`. Only re-run `analyzeHeadless` when exporting a new batch or applying `symbols.csv` back to the Ghidra project.
- **Role Split:**
  - **Claude (Architect):** Navigate call graphs, trace cross-references, maintain `HANDOFF.md`, and update `types.h` and `symbols.csv`.
  - **Codex MCP (Decompiler Worker):** Whenever a function in `./exports/` needs variable renaming, struct recovery, or clean C translation, call the `codex` MCP tool.
- **Strict Input Slicing:** Pass ONLY the target function's raw code from `./exports/` and the contents of `types.h` to Codex. Never pass full dumps or large logs.
- **Output Format from Codex:** Instruct Codex to return: (1) clean annotated C code, (2) any new struct definitions for `types.h`, and (3) `address,name` pairs to append to `symbols.csv`.
