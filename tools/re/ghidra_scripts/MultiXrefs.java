// Batch callers/callees for many functions (read-only). Args: names or addresses.
// Usage: -postScript <Script>.java <nameOrAddr> [<nameOrAddr> ...]
// @category PamstampRE
import ghidra.app.script.GhidraScript;
import ghidra.program.model.address.Address;
import ghidra.program.model.listing.*;
public class MultiXrefs extends GhidraScript {
  public void run() throws Exception {
    FunctionManager fm = currentProgram.getFunctionManager();
    // One pass over all functions: index by name and by entry-point string. First match wins.
    java.util.Map<String, Function> byKey = new java.util.HashMap<>();
    for (Function g : fm.getFunctions(true)) {
      byKey.putIfAbsent(g.getName(), g);
      byKey.putIfAbsent(g.getEntryPoint().toString(), g);
    }
    for (String t : getScriptArgs()) {
      Function f = byKey.get(t);
      if (f == null) { println("NF\t" + t); continue; }
      println("FUNC\t" + f.getName() + "\t" + f.getEntryPoint() + "\tbody=" + f.getBody().getNumAddresses());
      for (Function c : f.getCallingFunctions(monitor)) println("  CALLER\t" + c.getEntryPoint() + "\t" + c.getName());
      for (Function c : f.getCalledFunctions(monitor)) println("  CALLEE\t" + c.getEntryPoint() + "\t" + c.getName());
    }
  }
}
