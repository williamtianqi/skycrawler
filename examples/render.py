"""Offline demo. Replace set_content with navigation in your authorized browser session."""
import os
from playwright.sync_api import sync_playwright
from skycrawler import Crawler

with sync_playwright() as engine:
    browser = engine.chromium.launch(executable_path=os.getenv("CHROMIUM_PATH"))
    page = browser.new_page()
    page.set_content("""<article></article><script>
        setTimeout(() => {
            document.querySelector('article').innerHTML =
                '<h1>Live report</h1><p>Updated at 09:30</p>';
        }, 100);
    </script>""")
    page.locator("article p").first.wait_for()
    result = Crawler().parse(page.content(), "https://example.org/report")
    browser.close()
    assert result.ok and "Updated at 09:30" in result.text
    print(result.markdown)
