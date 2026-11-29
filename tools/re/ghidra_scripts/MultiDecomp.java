// Decompile several functions (read-only). Args: names or addresses.
// Usage: -postScript <Script>.java <nameOrAddr> [<nameOrAddr> ...]
// @category PamstampRE
import ghidra.app.decompiler.*;
import ghidra.app.script.GhidraScript;
import ghidra.program.model.listing.*;
public class MultiDecomp extends GhidraScript {
  public void run() throws Exception {
    FunctionManager fm = currentProgram.getFunctionManager();
    // One pass over all functions: index by name and by entry-point string. First match wins.
    java.util.Map<String, Function> byKey = new java.util.HashMap<>();
    for (Function g : fm.getFunctions(true)) {
      byKey.putIfAbsent(g.getName(), g);
      byKey.putIfAbsent(g.getEntryPoint().toString(), g);
    }
    DecompInterface d = new DecompInterface(); d.openProgram(currentProgram);
    try {
      for (String t : getScriptArgs()) {
        Function f = byKey.get(t);
        if (f == null) { println("NF\t" + t); continue; }
        println("@@FUNC\t" + f.getName() + "\t" + f.getEntryPoint() + "\tbody=" + f.getBody().getNumAddresses());
        DecompileResults r = d.decompileFunction(f, 300, monitor);
        if (r != null && r.decompileCompleted()) println(r.getDecompiledFunction().getC()); else println("DECOMP FAILED");
        println("@@END");
      }
    } finally {
      d.dispose();
    }
  }
}
