// Ghidra headless post-script: find defined strings matching a regex and
// report, for each, its address, value, and the function(s) that reference it.
// Usage: -postScript SearchStrings.java <regex> [maxResults]
// Read-only query against a pre-analyzed, saved program (run with -noanalysis).
// @category AutoFormRE
import java.util.regex.Pattern;

import ghidra.app.script.GhidraScript;
import ghidra.program.model.address.Address;
import ghidra.program.model.data.StringDataInstance;
import ghidra.program.model.listing.Data;
import ghidra.program.model.listing.DataIterator;
import ghidra.program.model.listing.Function;
import ghidra.program.model.symbol.Reference;
import ghidra.program.model.symbol.ReferenceManager;

public class SearchStrings extends GhidraScript {
    @Override
    protected void run() throws Exception {
        String[] args = getScriptArgs();
        if (args.length < 1) {
            throw new IllegalArgumentException("usage: SearchStrings <regex> [maxResults]");
        }
        Pattern pat = Pattern.compile(args[0], Pattern.CASE_INSENSITIVE);
        int max = args.length >= 2 ? Integer.parseInt(args[1]) : 200;

        ReferenceManager refMgr = currentProgram.getReferenceManager();
        DataIterator it = currentProgram.getListing().getDefinedData(true);
        int found = 0;
        while (it.hasNext() && found < max) {
            Data d = it.next();
            if (d == null || !d.hasStringValue()) {
                continue;
            }
            String val = StringDataInstance.getStringDataInstance(d).getStringValue();
            if (val == null || !pat.matcher(val).find()) {
                continue;
            }
            found++;
            Address a = d.getAddress();
            String shown = val.length() > 120 ? val.substring(0, 120) + "..." : val;
            println("STR\t" + a + "\t" + shown.replace("\n", "\\n").replace("\t", " "));
            // report referencing functions
            for (Reference r : refMgr.getReferencesTo(a)) {
                Address from = r.getFromAddress();
                Function f = getFunctionContaining(from);
                String fn = (f != null) ? (f.getName() + "@" + f.getEntryPoint()) : "(no func)";
                println("  XREF\t" + from + "\t" + fn);
            }
        }
        println("SearchStrings: matched " + found + " strings for /" + args[0] + "/");
    }
}
