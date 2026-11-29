// Ghidra headless post-script: list callers and callees of a function
// (by address or name). Useful to map a solver/operator control structure.
// Usage: -postScript FunctionXrefs.java <addrOrName>
// Read-only query against a pre-analyzed, saved program (run with -noanalysis).
// @category AutoFormRE
import ghidra.app.script.GhidraScript;
import ghidra.program.model.address.Address;
import ghidra.program.model.listing.Function;
import ghidra.program.model.listing.FunctionManager;

public class FunctionXrefs extends GhidraScript {
    @Override
    protected void run() throws Exception {
        String[] args = getScriptArgs();
        if (args.length < 1) {
            throw new IllegalArgumentException("usage: FunctionXrefs <addrOrName>");
        }
        Function f = resolve(args[0]);
        if (f == null) {
            println("FunctionXrefs: not found: " + args[0]);
            return;
        }
        println("FUNC\t" + f.getName() + "\t" + f.getEntryPoint());
        println("-- CALLERS --");
        for (Function c : f.getCallingFunctions(monitor)) {
            println("CALLER\t" + c.getEntryPoint() + "\t" + c.getName());
        }
        println("-- CALLEES --");
        for (Function c : f.getCalledFunctions(monitor)) {
            println("CALLEE\t" + c.getEntryPoint() + "\t" + c.getName());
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
