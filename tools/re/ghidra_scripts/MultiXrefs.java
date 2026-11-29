// Batch callers/callees for many functions (read-only). Args: names or addresses.
// Usage: -postScript <Script>.java <nameOrAddr> [<nameOrAddr> ...]
// @category PamstampRE
import ghidra.app.script.GhidraScript;
import ghidra.program.model.address.Address;
import ghidra.program.model.listing.*;
public class MultiXrefs extends GhidraScript {
  public void run() throws Exception {
    FunctionManager fm = currentProgram.getFunctionManager();
    for (String t : getScriptArgs()) {
      Function f = null;
      for (Function g : fm.getFunctions(true)) { if (g.getName().equals(t) || g.getEntryPoint().toString().equals(t)) { f = g; break; } }
      if (f == null) { println("NF\t" + t); continue; }
      println("FUNC\t" + f.getName() + "\t" + f.getEntryPoint() + "\tbody=" + f.getBody().getNumAddresses());
      for (Function c : f.getCallingFunctions(monitor)) println("  CALLER\t" + c.getEntryPoint() + "\t" + c.getName());
      for (Function c : f.getCalledFunctions(monitor)) println("  CALLEE\t" + c.getEntryPoint() + "\t" + c.getName());
    }
  }
}
