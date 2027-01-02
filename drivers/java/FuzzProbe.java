// Jazzer coverage target for the probe decoder and encoder. Built and run by
// scripts/fuzz-java.sh; drivers/java/build.sh does NOT compile it, it builds only the
// replay Driver.
//
// A rejection is the SofabException the generated decode() declares, and is expected.
// Anything else is a finding and is not caught: an unchecked exception out of the
// generated visitor or the corelib, an encode() that refuses a value its own decode
// accepted (the `E` verdict, oracle/canonical.md), or a value that does not survive
// encode -> decode -> encode. Cross-implementation divergence is caught by the
// differential run over the grown corpus, not here.
package crucible;

import java.io.IOException;
import java.util.Arrays;
import java.util.HexFormat;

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
        byte[] first = encode(m);
        Probe again;
        try {
            again = Probe.decode(first);
        } catch (SofabException e) {
            throw new AssertionError("decode() refused the encoder's own bytes "
                + HexFormat.of().formatHex(first), e);
        }
        byte[] second = encode(again);
        if (!Arrays.equals(first, second)) {
            throw new AssertionError("round trip: first encode " + HexFormat.of().formatHex(first)
                + ", second " + HexFormat.of().formatHex(second));
        }
    }

    private static byte[] encode(Probe m) {
        try {
            return m.encode();
        } catch (IOException e) {   // what encode() declares; SofabException is one
            throw new AssertionError("encode() refused a value decode() accepted", e);
        }
    }
}
