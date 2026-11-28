// Ghidra headless post-script: export the function list of the current
// program as "<entry_address>\t<name>" lines.
// Usage: -postScript ExportFunctions.java <output_file>
// @category AutoFormRE
import java.io.PrintWriter;

import ghidra.app.script.GhidraScript;
import ghidra.program.model.listing.Function;

public class ExportFunctions extends GhidraScript {
    @Override
    protected void run() throws Exception {
        String[] args = getScriptArgs();
        if (args.length < 1) {
            throw new IllegalArgumentException("usage: ExportFunctions <output_file>");
        }
        int count = 0;
        try (PrintWriter out = new PrintWriter(args[0], "UTF-8")) {
            for (Function f : currentProgram.getFunctionManager().getFunctions(true)) {
                out.println(f.getEntryPoint() + "\t" + f.getName());
                count++;
            }
        }
        println("ExportFunctions: " + count + " functions -> " + args[0]);
    }
}
