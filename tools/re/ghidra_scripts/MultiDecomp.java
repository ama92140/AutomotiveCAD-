// Decompile several functions (read-only). Args: names or addresses.
// Usage: -postScript <Script>.java <nameOrAddr> [<nameOrAddr> ...]
// @category PamstampRE
import ghidra.app.decompiler.*;
import ghidra.app.script.GhidraScript;
import ghidra.program.model.listing.*;
public class MultiDecomp extends GhidraScript {
  public void run() throws Exception {
    FunctionManager fm = currentProgram.getFunctionManager();
    DecompInterface d = new DecompInterface(); d.openProgram(currentProgram);
    for (String t : getScriptArgs()) {
      Function f = null;
      for (Function g : fm.getFunctions(true)) { if (g.getName().equals(t) || g.getEntryPoint().toString().equals(t)) { f = g; break; } }
      if (f == null) { println("NF\t" + t); continue; }
      println("@@FUNC\t" + f.getName() + "\t" + f.getEntryPoint() + "\tbody=" + f.getBody().getNumAddresses());
      DecompileResults r = d.decompileFunction(f, 300, monitor);
      if (r != null && r.decompileCompleted()) println(r.getDecompiledFunction().getC()); else println("DECOMP FAILED");
      println("@@END");
    }
  }
}
