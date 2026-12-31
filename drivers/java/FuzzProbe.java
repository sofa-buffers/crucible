// Jazzer coverage target for the probe decoder and encoder. Built and run by
// scripts/fuzz-java.sh; drivers/java/build.sh does NOT compile it, it builds only the
// replay Driver.
//
// A rejection is the SofabException the generated decode() declares, and is expected.
// Anything else is a finding and is not caught: an unchecked exception out of the
// generated visitor or the corelib, or an encode() that refuses a value its own decode
// accepted (the `E` verdict, oracle/canonical.md). Cross-implementation divergence is
// caught by the differential run over the grown corpus, not here.
package crucible;

import java.io.IOException;

import message.Probe;
import org.sofabuffers.sofab.SofabException;

public final class FuzzProbe {
    public static void fuzzerTestOneInput(byte[] data) {
        Probe m;
        try {
            m = Probe.decode(data);
        } catch (SofabException expected) {
            return;   // malformed (or incomplete) input; not a finding
        }
        try {
            m.encode();
        } catch (IOException e) {   // what encode() declares; SofabException is one
            throw new AssertionError("encode() refused a value decode() accepted", e);
        }
    }
}
