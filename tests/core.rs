use skycrawler::{fetch, parse, LIMIT};

#[test]
fn reads_article_and_normalizes_links() {
    let page = parse(
        "https://example.org/a/b",
        r#"<title>A &amp; B</title><main><article><h2>内容</h2>
        <p>正文</p><footer>版权</footer><a href="../c#x">3</a>
        <a href="../c">4</a><a href="javascript:void(0)">5</a></article></main>"#,
    );
    assert_eq!(page.title, "A & B");
    assert_eq!(page.markdown, "## 内容\n\n正文");
    assert_eq!(page.links, vec!["https://example.org/c"]);
    assert_eq!(page.status, None);
}

#[test]
fn rejects_local_and_invalid_inputs() {
    for u in ["http://169.254.169.254/", "http://10.0.0.1/", "http://[::1]/"] {
        assert_eq!(fetch(u).error.as_deref(), Some("non_public_host"));
    }
    assert_eq!(fetch("file:///etc/passwd").error.as_deref(),Some("invalid_url"));
}

#[test]
fn no_body_on_failure() {
    for body in ["<title>Access denied</title><p>error</p>", "<script>x</script>"] {
        let p = parse("https://example.org", body);
        assert!(!p.ok && p.html.is_empty() && p.text.is_empty());
    }
    assert_eq!(parse("https://example.org", &"x".repeat(LIMIT+1)).error.as_deref(),Some("too_large"));
}
