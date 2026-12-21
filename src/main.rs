use skycrawler::{fetch, parse, run, LIMIT};
use std::io::{self, Read};
fn main() {
    if let Err(e) = execute() {
        eprintln!("skycrawler: {e}");
        std::process::exit(2)
    }
}
fn execute() -> Result<(), Box<dyn std::error::Error>> {
    let args = std::env::args().skip(1).collect::<Vec<_>>();
    let args = args.iter().map(String::as_str).collect::<Vec<_>>();
    let result = match args.as_slice() {
        [] | ["--help"] | ["-h"] => {
            println!("SkyCrawler 0.1.0\n  skycrawler fetch URL\n  skycrawler parse URL < page.html\n  skycrawler run INPUT.txt OUTPUT.jsonl [1..16]\n  skycrawler version\nJSON output. No link traversal or redirects.");
            return Ok(());
        }
        ["version"] | ["--version"] => {
            println!("skycrawler {}", env!("CARGO_PKG_VERSION"));
            return Ok(());
        }
        ["fetch" | "crawl", u] => serde_json::to_string(&fetch(u))?,
        ["parse", u] => {
            let mut src = String::new();
            io::stdin()
                .take((LIMIT + 1) as u64)
                .read_to_string(&mut src)?;
            serde_json::to_string(&parse(u, &src))?
        }
        ["run", input, output, ..] if args.len() <= 4 => serde_json::to_string(&run(
            input.as_ref(),
            output.as_ref(),
            args.get(3).unwrap_or(&"4").parse()?,
        )?)?,
        _ => return Err("invalid command. See skycrawler --help".into()),
    };
    println!("{result}");
    Ok(())
}
