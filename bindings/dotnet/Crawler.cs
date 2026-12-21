using System.Diagnostics;
using System.Text.Json;
using System.Text;

namespace SkyCrawler;

public sealed class Crawler(string binary = "skycrawler")
{
    private async Task<JsonElement> Invoke(string body, params string[] args)
    {
        var info = new ProcessStartInfo(binary) {
            UseShellExecute = false, RedirectStandardInput = true,
            RedirectStandardOutput = true, RedirectStandardError = true,
            StandardInputEncoding = new UTF8Encoding(false), StandardOutputEncoding = Encoding.UTF8
        };
        foreach (var a in args) info.ArgumentList.Add(a);
        using var process = Process.Start(info) ?? throw new IOException("Could not start SkyCrawler");
        var output = process.StandardOutput.ReadToEndAsync();
        var error = process.StandardError.ReadToEndAsync();
        await process.StandardInput.WriteAsync(body);
        process.StandardInput.Close();
        await process.WaitForExitAsync();
        if (process.ExitCode != 0) throw new IOException(await error);
        return JsonSerializer.Deserialize<JsonElement>(await output);
    }

    public Task<JsonElement> FetchAsync(string url) => Invoke("", "fetch", url);
    public Task<JsonElement> ParseAsync(string html, string url) => Invoke(html, "parse", url);
    public Task<JsonElement> RunAsync(string input, string output, int concurrency = 4) =>
        Invoke("", "run", input, output, concurrency.ToString());
}
