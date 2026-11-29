// Ghidra headless post-script: decompile a single function (by address or name)
// and print its C pseudocode plus a short call-structure summary.
// Usage: -postScript DecompileFunction.java <addrOrName> [timeoutSeconds]
// Read-only query against a pre-analyzed, saved program (run with -noanalysis).
// @category AutoFormRE
import ghidra.app.decompiler.DecompInterface;
import ghidra.app.decompiler.DecompileResults;
import ghidra.app.script.GhidraScript;
import ghidra.program.model.address.Address;
import ghidra.program.model.listing.Function;
import ghidra.program.model.listing.FunctionManager;

public class DecompileFunction extends GhidraScript {
    @Override
    protected void run() throws Exception {
        String[] args = getScriptArgs();
        if (args.length < 1) {
            throw new IllegalArgumentException("usage: DecompileFunction <addrOrName>");
        }
        String target = args[0];
        Function f = resolve(target);
        if (f == null) {
            println("DecompileFunction: not found: " + target);
            return;
        }
        println("FUNC\t" + f.getName() + "\t" + f.getEntryPoint()
                + "\tbody=" + f.getBody().getNumAddresses()
                + "\tparams=" + f.getParameterCount());
        println("SIG\t" + f.getPrototypeString(false, false));

        int timeout = args.length >= 2 ? Integer.parseInt(args[1]) : 120;
        DecompInterface decomp = new DecompInterface();
        try {
            decomp.openProgram(currentProgram);
            DecompileResults res = decomp.decompileFunction(f, timeout, monitor);
            if (res != null && res.decompileCompleted()) {
                println("=== DECOMPILED C ===");
                println(res.getDecompiledFunction().getC());
            } else {
                println("DECOMP FAILED: " + (res != null ? res.getErrorMessage() : "null"));
            }
        } finally {
            decomp.dispose();
        }
    }

    private Function resolve(String target) {
        FunctionManager fm = currentProgram.getFunctionManager();
        try {
            Address a = currentProgram.getAddressFactory().getAddress(target);
            if (a != null) {
                Function f = fm.getFunctionAt(a);
                if (f == null) {
                    f = getFunctionContaining(a);
                }
                if (f != null) {
                    return f;
                }
            }
        } catch (Exception ignore) {
            // fall through to name lookup
        }
        for (Function f : fm.getFunctions(true)) {
            if (f.getName().equals(target)) {
                return f;
            }
        }
        return null;
    }
}
