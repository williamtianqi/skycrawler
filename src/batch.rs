use super::*;
use std::{
    fs::{File, OpenOptions},
    io::{self, BufRead, BufReader, Seek, SeekFrom, Write},
    path::Path,
};
#[derive(Default, Serialize, Debug)]
pub struct Summary {
    pub inputs: usize,
    pub unique: usize,
    pub duplicates: usize,
    pub succeeded: usize,
    pub failed: usize,
    pub resumed: usize,
}
#[derive(Serialize, Deserialize)]
struct Entry {
    index: usize,
    duplicate: bool,
    #[serde(flatten)]
    page: Page,
}
fn require(ok: bool) -> io::Result<()> {
    if ok {
        Ok(())
    } else {
        Err(io::Error::new(
            io::ErrorKind::InvalidData,
            "input or checkpoint mismatch; use a new output",
        ))
    }
}
fn count(s: &mut Summary, r: &Entry) {
    s.inputs += 1;
    if r.duplicate {
        s.duplicates += 1
    } else {
        s.unique += 1;
        if r.page.ok {
            s.succeeded += 1
        } else {
            s.failed += 1
        }
    }
}
/// The output is the append-only checkpoint. Only newline-terminated records count.
pub fn run(input: &Path, output: &Path, workers: usize) -> io::Result<Summary> {
    require((1..=16).contains(&workers))?;
    let source = File::open(input)?;
    let mut out = OpenOptions::new()
        .create(true)
        .read(true)
        .append(true)
        .open(output)?;
    fs2::FileExt::try_lock_exclusive(&out)?;
    require(input.canonicalize()? != output.canonicalize()?)?;
    #[cfg(unix)]
    {
        use std::os::unix::fs::MetadataExt;
        let a = source.metadata()?;
        let b = out.metadata()?;
        require((a.dev(), a.ino()) != (b.dev(), b.ino()))?;
    }
    let mut lines = BufReader::new(source).lines();
    let mut seen = HashSet::new();
    let mut stats = Summary::default();
    {
        let mut prior = BufReader::new(&out);
        let mut offset = 0;
        loop {
            let mut line = String::new();
            // A process may have stopped inside a UTF-8 sequence.
            let mut buf = Vec::new();
            if prior.read_until(b'\n', &mut buf)? == 0 {
                break;
            }
            if buf.last() != Some(&b'\n') {
                require(buf.starts_with(b"{\"index\":") && (offset > 0 || buf.starts_with(b"{\"index\":0,")))?;
                out.set_len(offset)?;
                break;
            }
            offset += buf.len() as u64;
            line.push_str(std::str::from_utf8(&buf).map_err(io::Error::other)?);
            let r: Entry = serde_json::from_str(&line)?;
            let u = lines
                .next()
                .transpose()?
                .ok_or_else(|| io::Error::other("checkpoint exceeds input"))?;
            require(
                r.index == stats.inputs
                    && u.trim() == r.page.url
                    && hash(u.trim()) == r.page.url_sha256
                    && r.duplicate != seen.insert(r.page.url_sha256.clone()),
            )?;
            count(&mut stats, &r);
        }
    }
    stats.resumed = stats.inputs;
    out.seek(SeekFrom::End(0))?;
    loop {
        let chunk: Vec<_> = lines.by_ref().take(workers).collect::<Result<_, _>>()?;
        if chunk.is_empty() {
            break;
        }
        let entries = std::thread::scope(|scope| {
            let mut tasks = Vec::new();
            let mut gates = std::collections::HashMap::new();
            for (i, line) in chunk.iter().enumerate() {
                let u = line.trim();
                let index = stats.inputs + i;
                let duplicate = !seen.insert(hash(u));
                let host = valid(u).and_then(|v| v.host_str().map(str::to_owned));
                let gate = gates
                    .entry(host)
                    .or_insert_with(|| std::sync::Arc::new(std::sync::Mutex::new(())))
                    .clone();
                tasks.push(scope.spawn(move || {
                    let _guard = gate.lock().unwrap();
                    let page = if duplicate {
                        Page::new(u).fail("duplicate")
                    } else {
                        fetch(u)
                    };
                    Entry {
                        page,
                        index,
                        duplicate,
                    }
                }));
            }
            tasks
                .into_iter()
                .map(|t| t.join().unwrap())
                .collect::<Vec<_>>()
        });
        for row in entries {
            let mut bytes = serde_json::to_vec(&row)?;
            bytes.push(b'\n');
            out.write_all(&bytes)?;
            count(&mut stats, &row);
        }
        out.sync_data()?;
    }
    Ok(stats)
}
