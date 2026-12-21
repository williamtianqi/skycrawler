//! Portable, local-only crawler engine. No credentials or production adapters.
mod batch;
pub use batch::{run, Summary};
use reqwest::{
    blocking::{Client, Response},
    Url,
};
use scraper::{ElementRef, Html, Selector};
use serde::{Deserialize, Serialize};
use sha2::{Digest, Sha256};
use std::{
    collections::HashSet,
    io::Read,
    net::{IpAddr, ToSocketAddrs},
    time::Duration,
};
pub const LIMIT: usize = 4 * 1024 * 1024;
#[derive(Debug, Default, Serialize, Deserialize, Clone)]
pub struct Page {
    pub url: String,
    pub url_sha256: String,
    pub status: Option<u16>,
    pub ok: bool,
    pub error: Option<String>,
    pub title: String,
    pub text: String,
    pub markdown: String,
    pub html: String,
    pub links: Vec<String>,
}
pub fn hash(s: &str) -> String {
    format!("{:x}", Sha256::digest(s.as_bytes()))
}
impl Page {
    fn new(url: &str) -> Self {
        Self {
            url: url.into(),
            url_sha256: hash(url),
            ..Default::default()
        }
    }
    fn fail(mut self, msg: &str) -> Self {
        self.error = Some(msg.to_owned());
        self
    }
}
fn valid(url: &str) -> Option<Url> {
    let u = Url::parse(url).ok()?;
    (matches!(u.scheme(), "http" | "https")
        && u.host().is_some()
        && u.username().is_empty()
        && u.password().is_none()
        && url.len() <= 8192)
        .then_some(u)
}
fn visible(el: ElementRef) -> String {
    let mut out = String::new();
    for n in el.descendants() {
        if let Some(t) = n.value().as_text() {
            if n.ancestors().filter_map(ElementRef::wrap).any(|e| {
                matches!(
                    e.value().name(),
                    "script"
                        | "style"
                        | "noscript"
                        | "template"
                        | "nav"
                        | "footer"
                        | "aside"
                        | "svg"
                        | "form"
                ) || e.attr("hidden").is_some()
                    || e.attr("aria-hidden") == Some("true")
            }) {
                continue;
            }
            out.push_str(t);
            out.push(' ');
        }
    }
    out.split_whitespace().collect::<Vec<_>>().join(" ")
}
fn sel(s: &str) -> Selector {
    Selector::parse(s).expect("internal selector")
}
pub fn parse(url: &str, source: &str) -> Page {
    let mut p = Page::new(url);
    let Some(u) = valid(url) else {
        return p.fail("invalid_url");
    };
    if source.len() > LIMIT {
        return p.fail("too_large");
    }
    let doc = Html::parse_document(source);
    let title = ["title", "h1"]
        .iter()
        .filter_map(|s| doc.select(&sel(s)).next().map(visible))
        .find(|s| !s.is_empty())
        .unwrap_or_default();
    if [
        "just a moment",
        "access denied",
        "attention required",
        "verify you are human",
        "captcha",
        "request blocked",
    ]
    .iter()
    .any(|x| title.to_ascii_lowercase().starts_with(x))
    {
        return p.fail("access_page");
    }
    let root = ["article", "main", "body"]
        .iter()
        .find_map(|s| doc.select(&sel(s)).max_by_key(|e| visible(*e).len()))
        .unwrap_or(doc.root_element());
    let mut parts = vec![];
    let mut md = vec![];
    for el in root.select(&sel("h1,h2,h3,h4,h5,h6,p,li,blockquote,pre")) {
        if el
            .ancestors()
            .filter_map(ElementRef::wrap)
            .any(|a| matches!(a.value().name(), "li" | "blockquote" | "pre"))
        {
            continue;
        }
        let t = visible(el);
        if t.is_empty() {
            continue;
        }
        let prefix = match el.value().name() {
            "h1" => "# ",
            "h2" => "## ",
            "h3" => "### ",
            "h4" => "#### ",
            "h5" => "##### ",
            "h6" => "###### ",
            "li" => "- ",
            "blockquote" => "> ",
            _ => "",
        };
        md.push(if el.value().name() == "pre" {
            format!("\x60\x60\x60\n{t}\n\x60\x60\x60")
        } else {
            format!("{prefix}{t}")
        });
        parts.push(t)
    }
    if parts.is_empty() {
        let t = visible(root);
        if t.is_empty() {
            return p.fail("empty_text");
        }
        md.push(t.clone());
        parts.push(t)
    }
    let base = doc
        .select(&sel("base[href]"))
        .next()
        .and_then(|e| u.join(e.attr("href")?).ok())
        .unwrap_or(u);
    let mut seen = HashSet::new();
    for e in doc.select(&sel("a[href]")) {
        let raw = e.attr("href").unwrap().trim();
        if raw.is_empty() || raw.starts_with('#') {
            continue;
        }
        if let Ok(mut l) = base.join(raw) {
            l.set_fragment(None);
            if valid(l.as_str()).is_some() && seen.insert(l.to_string()) {
                p.links.push(l.to_string());
                if p.links.len() == 2000 {
                    break;
                }
            }
        }
    }
    p.title = title;
    p.text = parts.join("\n\n");
    p.markdown = md.join("\n\n");
    p.html = source.into();
    p.ok = true;
    p
}
fn public(ip: IpAddr) -> bool {
    match ip {
        IpAddr::V4(v) => {
            let [a, b, c, _] = v.octets();
            !v.is_private()
                && !v.is_loopback()
                && !v.is_link_local()
                && !v.is_documentation()
                && a != 0
                && a < 224
                && !(a == 100 && (64..128).contains(&b))
                && !(a == 198 && (18..=19).contains(&b))
                && !(a == 192 && b == 0 && c == 0)
        }
        IpAddr::V6(v) => {
            let s = v.segments();
            (0x2000..0x4000).contains(&s[0])
                && s[0] != 0x2002
                && !(s[0] == 0x2001 && (s[1] <= 0x1ff || s[1] == 0xdb8))
        }
    }
}
fn bounded(r: Response, max: usize) -> Result<Vec<u8>, &'static str> {
    let mut bytes = Vec::new();
    r.take((max + 1) as u64)
        .read_to_end(&mut bytes)
        .map_err(|_| "read_error")?;
    if bytes.len() > max {
        Err("too_large")
    } else {
        Ok(bytes)
    }
}
fn decode(bytes: &[u8], ct: &str) -> String {
    let head = String::from_utf8_lossy(&bytes[..bytes.len().min(4096)]).to_ascii_lowercase();
    let label = |s: &str| {
        s.split_once("charset")
            .and_then(|(_, v)| v.trim_start().strip_prefix('='))
            .and_then(|v| {
                let name = v
                    .trim_start_matches([' ', '\'', '"'])
                    .split([';', ' ', '\'', '"', '>', '/', '\r', '\n'])
                    .next()?;
                encoding_rs::Encoding::for_label_no_replacement(name.as_bytes())
            })
    };
    let enc = encoding_rs::Encoding::for_bom(bytes)
        .map(|x| x.0)
        .or_else(|| label(ct))
        .or_else(|| label(&head))
        .unwrap_or(encoding_rs::UTF_8);
    enc.decode(bytes).0.into_owned()
}
pub fn fetch(url: &str) -> Page {
    let mut p = Page::new(url);
    let Some(u) = valid(url) else {
        return p.fail("invalid_url");
    };
    let host = u.host_str().unwrap().trim_matches(['[', ']']);
    let Ok(addrs) = (host, u.port_or_known_default().unwrap()).to_socket_addrs() else {
        return p.fail("dns");
    };
    let addresses: Vec<_> = addrs.collect();
    if addresses.is_empty()
        || addresses.iter().any(|a| {
            !public(a.ip())
                && !(a.ip().is_loopback()
                    && std::env::var("SKYCRAWLER_TEST_LOOPBACK").as_deref() == Ok("1")
                    && host == "127.0.0.1")
        })
    {
        return p.fail("non_public_host");
    }
    let Ok(client) = Client::builder()
        .no_proxy()
        .resolve_to_addrs(host, &addresses)
        .user_agent("SkyCrawler/0.1")
        .redirect(reqwest::redirect::Policy::none())
        .timeout(Duration::from_secs(15))
        .build()
    else {
        return p.fail("client");
    };
    let Ok(r) = client.get(u.join("/robots.txt").unwrap()).send() else {
        return p.fail("robots_unavailable");
    };
    let mut delay = 1.;
    match r.status().as_u16() {
        404 | 410 => {}
        200 => {
            let Ok(raw) = bounded(r, 512000) else {
                return p.fail("robots_unavailable");
            };
            let rules = String::from_utf8_lossy(&raw);
            if rules.to_ascii_lowercase().contains("<html")
                || !robotstxt::DefaultMatcher::default().one_agent_allowed_by_robots(
                    &rules,
                    "SkyCrawler",
                    u.as_str(),
                )
            {
                return p.fail("robots_denied");
            }
            for line in rules.lines() {
                if let Some((key, val)) = line.split_once(':') {
                    if key.trim().eq_ignore_ascii_case("crawl-delay") {
                        if let Ok(s) = val.split('#').next().unwrap().trim().parse::<f64>() {
                            if s > 30. {
                                return p.fail("crawl_delay");
                            }
                            if s > delay {
                                delay = s
                            }
                        }
                    }
                }
            }
        }
        _ => return p.fail("robots_unavailable"),
    }
    std::thread::sleep(Duration::from_secs_f64(delay));
    let Ok(response) = client.get(u).send() else {
        return p.fail("network");
    };
    let status = response.status();
    p.status = Some(status.as_u16());
    if !status.is_success() {
        return p.fail(if status.is_redirection() {
            "redirect"
        } else {
            "http_error"
        });
    }
    if response
        .headers()
        .get("cf-mitigated")
        .is_some_and(|x| x == "challenge")
    {
        return p.fail("access_page");
    }
    let ct = response
        .headers()
        .get("content-type")
        .and_then(|v| v.to_str().ok())
        .unwrap_or("")
        .to_ascii_lowercase();
    if !matches!(
        ct.split(';').next().unwrap().trim(),
        "text/html" | "application/xhtml+xml"
    ) {
        return p.fail("not_html");
    }
    let bytes = match bounded(response, LIMIT) {
        Ok(b) => b,
        Err(e) => return p.fail(e),
    };
    let mut result = parse(url, &decode(&bytes, &ct));
    result.status = p.status;
    result
}
