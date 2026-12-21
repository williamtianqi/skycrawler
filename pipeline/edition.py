"""First-publication evidence, news page routing and immediate feed consumption."""
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from html import unescape
import re
import time
from urllib.parse import unquote, urlsplit
from zoneinfo import ZoneInfo

from .sources import Event, feed

# These are page routes, not keywords in headlines.
_EXCLUDE = re.compile(
    r'^/(?:advisor/report|report/top-financial-advisors|registration|user/(?:login|logout)'
    r'|login|logout|sign-in|signup|subscribe|author|authors|profile|tag|tags|search|category'
    r'|stocks|quote|quotes|assets-data|market-live|news/topics|gielda/indeks-polski'
    r'|advisor/author|rankings|directory|contact|privacy|about|sounds/play)(?:/|$)', re.I)
_META = re.compile(r'<(?:meta|time|span)\b[^>]{1,1600}>', re.I)
_ATTR = re.compile(r"""([\w:-]+)\s*=\s*(?:"([^"]*)"|'([^']*)')""")
_JSON_DATE = re.compile(r'"datePublished"\s*:\s*"([^"]{1,100})"', re.I)
_ARTICLE = re.compile(
    r'"@type"\s*:\s*(?:\[\s*)?"(?:[a-z]*NewsArticle|Article|ReportageNewsArticle|BlogPosting|LiveBlogPosting)"'
    r'|<article\b|itemtype=["\x27]https?://schema.org/(?:NewsArticle|Article)', re.I)
_VISIBLE = (
    ('timestamp', re.compile(r'<span class="timestamp">([^<]{1,70})<', re.I)),
    ('headline', re.compile(r'class="infos">\s*<div class="\s*item">([^<]{1,60})<', re.I)),
    ('byline', re.compile(r'<p class="time">([^<]{1,50})</p>', re.I)),
    ('pubtime', re.compile(r'id="pubtime_baidu">([^<]{1,50})<', re.I)),
    ('publishedDate', re.compile(r"'publishedDate':\s*'([^']{1,80})'", re.I)),
)


def excluded(url, exclude_urls=()):
    if url in exclude_urls:
        return "publisher_exclusion"
    path = unquote(urlsplit(url).path).strip().lower().rstrip('/')
    if not path or path in ('/index.html', '/index.htm', '/home'):
        return 'homepage'
    if _EXCLUDE.match(path) or path in ('/budget', '/impact-feature', '/news', '/sports', '/markets'):
        return 'directory_or_tool'
    return ''


def _parse(value, zone=None):
    value = unescape(value).strip()
    if ':' not in value:
        return None
    value = value.replace('IST+05:30', '+05:30')
    try:
        stamp = datetime.fromisoformat(value.replace('Z', '+00:00'))
    except ValueError:
        stamp = None
        for fmt in ('%B %d, %Y %I:%M %p EST', '%b %d, %Y, %I:%M:%S %p %z',
                    '%Y年%m月%d日 %H:%M', '%Y-%m-%d %I:%M:%S %p'):
            try:
                stamp = datetime.strptime(value, fmt)
                if fmt.endswith('EST'):
                    stamp = stamp.replace(tzinfo=timezone(timedelta(hours=-5)))
                break
            except ValueError:
                continue
        if stamp is None:
            try:
                stamp = parsedate_to_datetime(value)
            except (ValueError, OverflowError, TypeError):
                return None
    kind = 'explicit'
    if stamp.tzinfo is None:
        if not zone:
            return None
        tz = ZoneInfo(zone)
        stamp = stamp.replace(tzinfo=tz)
        # Reject folds and gaps in local clocks.
        if stamp.utcoffset() != stamp.replace(fold=1).utcoffset():
            return None
        kind = 'inferred'
    try:
        return stamp.timestamp(), kind
    except (ValueError, OverflowError, OSError):
        return None


def publication(url, html, zone=None, exclude_urls=()):
    """Prefer article fields to visible bylines. Keep ambiguous pages out of the index."""
    reason = excluded(url, exclude_urls)
    if reason:
        return dict(page_type=reason, published=None, evidence='excluded')
    markup = html[:4 * 1024 * 1024]
    article = bool(_ARTICLE.search(markup))
    fields = []
    # A collection often embeds the dates of its child stories.
    if re.search(r'"@type"\s*:\s*"(CollectionPage|ProfilePage|SearchResultsPage)"', markup, re.I):
        return dict(page_type='collection', published=None, evidence='excluded')
    types = set()
    for tag in _META.findall(markup):
        attrs = {key.lower(): unescape(a or b) for key, a, b in _ATTR.findall(tag)}
        name = (attrs.get('itemprop') or attrs.get('property') or attrs.get('name', '')).lower()
        value = attrs.get('content') or attrs.get('datetime', '')
        if name == 'og:type':
            types.add(value.lower())
        if (tag.lower().startswith('<time') and attrs.get('data-testid') == 'timestamp'
                and value and '/videos/' in urlsplit(url).path):
            fields.append(('video timestamp', value))
        if name in ('datepublished', 'article:published_time', 'publisheddate', 'pubdate'):
            fields.append((name, value))
    if types.intersection(('profile', 'product', 'book', 'music.album')):
        return dict(page_type='non_article', published=None, evidence='excluded')
    fields.extend(('datePublished', v) for v in _JSON_DATE.findall(markup))
    visible = [(name, m.group(1)) for name, pattern in _VISIBLE
               if (m := pattern.search(markup))]
    article = article or 'article' in types or bool(fields or visible)
    # Validate an Indian publisher's clock against the matching, labelled byline.
    if zone == 'Asia/Kolkata':
        times = set(re.findall(r'([0-9]{1,2}:[0-9]{2} [AP]M) IST\b',
                               markup.replace('<!-- -->', '')))
    if not article or ('website' in types and not _ARTICLE.search(markup) and not visible):
        return dict(page_type='unclassified', published=None, evidence='unknown')
    result = dict(page_type='article', published=None, evidence='unknown')
    for group in (fields, visible):
        values = {}
        for key, value in group:
            parsed = _parse(value, zone)
            if parsed:
                stamp, kind = parsed
                if kind == 'inferred' and zone == 'Asia/Kolkata':
                    local = datetime.fromtimestamp(stamp, ZoneInfo(zone))
                    if local.strftime('%I:%M %p') in times:
                        kind = 'byline'
                if stamp not in values or kind == 'explicit':
                    values[stamp] = (key, kind)
        if len(values) > 1:
            return dict(result, evidence='conflict')
        if values:
            stamp, (key, kind) = next(iter(values.items()))
            return dict(result, published=stamp, evidence=kind, field=key)
    return result


def assess(row, minimum=120, zone=None, exclude_urls=()):
    """Apply identical checks to live captures and historical HTML."""
    from .news import review
    metadata = publication(row['url'], row.get('html', ''), zone, exclude_urls)
    quality = review(row, minimum)
    if metadata['page_type'] != 'article':
        quality = 'filtered' if row['ok'] else 'failed'
    elif quality == 'accepted':
        sample = row['text'][:1800]
        prose = any(len(line.strip()) >= minimum and line.strip() != row['title'].strip()
                    and re.search(r'[.!?。！？।]', line) for line in sample.splitlines())
        if not prose or re.search(r'just a moment|access denied|verify you are human|subscribe to continue'
                                  r'|enable javascript to continue|sign in to continue',
                                  sample + row['title'], re.I):
            quality = 'no_prose'
    return dict(metadata, quality=quality)


def discoveries(path, *, since=None, until=None, clock=time.time, exclude_urls=()):
    """Stream first editions immediately. The worker ledger deduplicates exact URLs."""
    from .news import source_epoch
    for item in feed(path, publication_only=True):
        try:
            parsed = urlsplit(item.url)
            if (parsed.scheme != 'https' or not parsed.hostname or parsed.username is not None
                    or parsed.port not in (None, 443) or excluded(item.url, exclude_urls)):
                continue
        except ValueError:
            continue
        stamp = source_epoch(item.updated)
        if stamp is None or stamp > clock():
            continue
        if (since is not None and stamp < since) or (until is not None and stamp >= until):
            continue
        yield Event(item.url, 'first-edition', item.updated)
