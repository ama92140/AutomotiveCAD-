# Reverse-engineering toolchain (AutoForm AFplus R12F)

Headless Ghidra pipeline used for interoperability/learning analysis.
The AutoForm installation is treated as strictly read-only.

## Prerequisites (already installed on the dev machine)

- Ghidra 12.1.4: `C:/Tools/ghidra1214/ghidra_12.1.4_PUBLIC`
- JDK 25 (Ghidra 12.1 needs JDK 21+): `C:/Tools/jdk25/jdk-25.0.5.1+2`

## Usage

```powershell
powershell -File tools/re/ghidra_headless_import.ps1 `
  -Binary 'C:\Program Files\AutoForm\AFplus\R12F\bin\Persistence_ProcessDefinitionDataInterface.dll' `
  -OutDir  <output directory>
```

Parameters: `-Binary` (required), `-OutDir` (required), `-Project` (default `autoform-re`),
`-ProjectDir` (Ghidra project location, kept outside the repo; default `%LOCALAPPDATA%/autoform-re/ghidra-projects`), `-GhidraHome`, `-JavaHome`.

The wrapper sets `JAVA_HOME`, runs `analyzeHeadless -import ... -overwrite` with auto-analysis, then
runs `ghidra_scripts/ExportFunctions.java` as post-script. It writes
`<binary>.functions.txt` (`<entry address>\t<function name>` per line) into `-OutDir` and fails if
the `.gpr` or the export is missing/empty. Do not commit the project or the exports.

Note: Ghidra 12 ships without Jython, hence the export script is Java.

## rea MCP

The `rea` MCP server is registered for Claude Code (env `GHIDRA_INSTALL_DIR` and `JAVA_HOME`
scoped to the server). It drives the same Ghidra engine and becomes available after a Claude Code
session restart. Launch it from a trusted folder, never from the AutoForm directory.
