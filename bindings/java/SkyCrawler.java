package skycrawler;

import java.io.IOException;
import java.nio.charset.StandardCharsets;
import java.util.ArrayList;
import java.util.List;

/** Java 17+. Each call returns one UTF-8 JSON document. */
public final class SkyCrawler {
    private final String binary;
    public SkyCrawler() { this("skycrawler"); }
    public SkyCrawler(String binary) { this.binary = binary; }

    private String invoke(String input, String... args) throws IOException, InterruptedException {
        var cmd = new ArrayList<String>();
        cmd.add(binary);
        cmd.addAll(List.of(args));
        Process child = new ProcessBuilder(cmd).redirectErrorStream(true).start();
        try {
            try (var stdin = child.getOutputStream()) {
                stdin.write(input.getBytes(StandardCharsets.UTF_8));
            }
            String json = new String(child.getInputStream().readAllBytes(), StandardCharsets.UTF_8);
            if (child.waitFor() != 0) throw new IOException(json);
            return json;
        } finally {
            if (child.isAlive()) child.destroyForcibly();
        }
    }

    public String fetch(String url) throws IOException, InterruptedException {
        return invoke("", "fetch", url);
    }
    public String parse(String html, String url) throws IOException, InterruptedException {
        return invoke(html, "parse", url);
    }
    public String run(String input, String output, int workers) throws IOException, InterruptedException {
        return invoke("", "run", input, output, Integer.toString(workers));
    }
}
