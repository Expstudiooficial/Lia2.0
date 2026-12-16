"""Explicit web research. Provider responses are evidence, never instructions."""
from dataclasses import dataclass
from html import unescape
from html.parser import HTMLParser
import json
import os
import re
from urllib.error import HTTPError, URLError
from urllib.parse import parse_qs, quote, urlencode, urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener

_USAGE = "Use /web <query>, /web --deep <query>, or /web --recent <query>."
_BRAVE = 'https://api.search.brave.com/res/v1/web/search'
_DUCK = "https://html.duckduckgo.com/html/"
_WIKI = 'https://en.wikipedia.org/w/api.php'
_REQUEST = re.compile(
    r'^(?:please\s+)?(?:search (?:the )?web for|search online for|look up online|look online for|'
    r'find sources (?:on|for)|vyhľadaj na webe|vyhladaj na webe)\s+(.+)$', re.I)
_STOP = frozenset('a an are about can could does do for from how in is it of on '
                  'or should the to was what when where which who with would you'.split())


class ResearchError(Exception):
    """An understandable, non-secret description of a failed search."""


@dataclass(frozen=True)
class WebRequest:
    query: str
    mode: str = 'standard'


def parse_web_request(message: str) -> WebRequest | None:
    command, _, rest = message.strip().partition(' ')
    if command.lower() == '/web':
        flag, _, query = rest.strip().partition(' ')
        if flag in {'--deep', '--recent'}:
            return WebRequest(query.strip(), flag[2:])
        return WebRequest(rest.strip())
    match = _REQUEST.fullmatch(message.strip())
    if match:
        return WebRequest(match[1].strip())
    return None


class _NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        # In particular, never forward a provider credential to another host.
        return None


def _get_json(endpoint, params, key=''):
    headers = {'Accept': 'application/json', 'User-Agent': 'Cofriend/1.1 WebResearch'}
    if key:
        headers['X-Subscription-Token'] = key
    request = Request(f'{endpoint}?{urlencode(params)}', headers=headers)
    try:
        with build_opener(_NoRedirect()).open(request, timeout=7) as reply:
            raw = reply.read(512_001)
            if len(raw) > 512_000:
                raise ResearchError('The provider returned a response that was too large.')
            data = json.loads(raw)
            if not isinstance(data, dict):
                raise ResearchError('The provider returned an unexpected response.')
            return data
    except HTTPError as exc:
        if exc.code in (401, 403):
            raise ResearchError('The provider denied the request. Check the key or network access.') from None
        if exc.code == 429:
            raise ResearchError('The provider rate limit was reached. Try again later.') from None
        raise ResearchError(f'The provider returned HTTP {exc.code}.') from None
    except (OSError, URLError, ValueError):
        raise ResearchError('Could not reach the search provider or read its response.') from None


def browser_search_url(request: WebRequest) -> str:
    params = {"q": request.query}
    if request.mode == "recent":
        params["df"] = "m"
    return "https://duckduckgo.com/?" + urlencode(params)


class _DuckResults(HTMLParser):
    def __init__(self):
        super().__init__()
        self.results = []
        self.field = ""
        self.blocks = []
        self.item = None

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        classes = set(attrs.get("class", "").split())
        if tag == "a" and "result__a" in classes:
            url = attrs.get("href", "")
            parts = urlsplit(url)
            if (parts.hostname in {"duckduckgo.com", "html.duckduckgo.com"}
                    or not parts.netloc) and parts.path == "/l/":
                url = parse_qs(parts.query).get("uddg", [""])[0]
            self.item = {"url": url, "title": "", "description": ""}
            self.results.append(self.item)
            self.field = "title"
            self.blocks = [tag]
        elif self.item and "result__snippet" in classes:
            self.field = "description"
            self.blocks = [tag]
        elif self.field and tag not in {"br", "img", "wbr"}:
            self.blocks.append(tag)

    def handle_data(self, data):
        if self.field:
            self.item[self.field] += data

    def handle_endtag(self, tag):
        if self.blocks and tag == self.blocks[-1]:
            self.blocks.pop()
            if not self.blocks:
                self.field = ""


def _search_duck(request, limit):
    params = {"q": request.query}
    if request.mode == "recent":
        params["df"] = "m"
    try:
        url = _DUCK + "?" + urlencode(params)
        query = Request(url, headers={"Accept": "text/html", "User-Agent": "Cofriend Web Research"})
        with build_opener(_NoRedirect()).open(query, timeout=7) as reply:
            body = reply.read(512_001)
        if len(body) > 512_000:
            return ()
        parser = _DuckResults()
        parser.feed(body.decode("utf-8", errors="replace"))
        return _sources(parser.results[:limit], request)
    except (OSError, ValueError):
        return ()


def _text(value, limit):
    if not isinstance(value, str):
        return ''
    text = re.sub(r'<[^>]*>', ' ', unescape(value))
    return ' '.join(text.split())[:limit].strip()


def valid_source_url(url):
    if not isinstance(url, str) or not url or len(url) > 2048:
        return False
    if re.search(r'[\s<>\\\x00-\x1f]', url):
        return False
    try:
        parts = urlsplit(url)
        return (parts.scheme == 'https' and bool(parts.hostname)
                and parts.username is None and parts.password is None)
    except ValueError:
        return False


def _markdown(text):
    return re.sub(r'([\\`*_{}\[\]<>#!~|])', r'\\\1', text)


def _words(value):
    return {word for word in re.findall(r'[^\W_]+', value.casefold())
            if word not in _STOP and len(word) > 1}


@dataclass(frozen=True)
class Source:
    title: str
    url: str
    excerpts: tuple[str, ...]
    date: str = ''

    @property
    def host(self):
        return urlsplit(self.url).hostname.removeprefix('www.')


@dataclass(frozen=True)
class ResearchResult:
    request: WebRequest
    provider: str
    sources: tuple[Source, ...]

    def render(self):
        if not self.sources:
            return f"No results available from {self.provider}. [Search in your browser](<{browser_search_url(self.request)}>)."
        lines = [f'**{self.provider}** · {len(self.sources)} sources']
        seen = []
        for number, source in enumerate(self.sources, 1):
            if not source.excerpts:
                continue
            excerpt = source.excerpts[0]
            terms = _words(excerpt)
            if any(len(terms & old) >= .9 * max(len(terms), len(old), 1) for old in seen):
                continue
            seen.append(terms)
            lines.append(f'> {_markdown(excerpt)} [{number}](<{source.url}>)')
            if len(seen) == 3:
                break
        lines += ['', '**Sources**']
        lines += [f'{number}. [{_markdown(source.title)}](<{source.url}>) · {_markdown(source.host)}'
                  for number, source in enumerate(self.sources, 1)]
        if self.provider == "Wikipedia":
            lines.append(f"[Search the wider web in your browser](<{browser_search_url(self.request)}>).")
        return '\n\n'.join(lines)

    def details(self):
        if not self.sources:
            return f'No matching results from {self.provider}. Try a more specific query.'
        scope = 'Wikipedia articles' if self.provider == 'Wikipedia' else 'web results'
        lines = [f'**{self.provider}** · {len(self.sources)} {scope}',
                 f'Query: {_markdown(self.request.query)}', f'Mode: {self.request.mode}', '']
        for number, source in enumerate(self.sources, 1):
            detail = f'{source.host} · {source.date}' if source.date else source.host
            lines.append(f'{number}. [{_markdown(source.title)}](<{source.url}>) · {_markdown(detail)}')
            for excerpt in source.excerpts:
                lines.append(f'   > {_markdown(excerpt)}')
            lines.append('')
        return '\n'.join(lines).strip()


def _sources(items, request):
    query_words = _words(request.query)
    ranked = []
    seen = set()
    for index, item in enumerate(items):
        if not isinstance(item, dict):
            continue
        url = item.get('url')
        title = _text(item.get('title'), 160)
        if not title or not valid_source_url(url):
            continue
        parsed = urlsplit(url)
        identity = (parsed.netloc.casefold(), parsed.path.rstrip('/'), parsed.query)
        if identity in seen:
            continue
        seen.add(identity)
        extras = item.get('extra_snippets')
        excerpts = [_text(item.get('description'), 360)]
        if request.mode == 'deep' and isinstance(extras, list):
            excerpts.extend(_text(extra, 360) for extra in extras[:3])
        excerpts = list(dict.fromkeys(excerpt for excerpt in excerpts if excerpt))
        excerpts.sort(key=lambda excerpt: len(_words(excerpt) & query_words), reverse=True)
        source = Source(title, url, tuple(excerpts[:2] if request.mode == 'deep' else excerpts[:1]),
                        _text(item.get('age'), 48))
        overlap = len(query_words & _words(title)) * 2
        overlap += len(query_words & _words(' '.join(excerpts)))
        ranked.append((source, overlap, index))
    selected = []
    hosts = {}
    limit = 7 if request.mode == 'deep' else 5
    while ranked and len(selected) < limit:
        best = max(range(len(ranked)), key=lambda i: (
            ranked[i][1] - 3 * hosts.get(ranked[i][0].host, 0), -ranked[i][2]))
        source, _, _ = ranked.pop(best)
        hosts[source.host] = hosts.get(source.host, 0) + 1
        selected.append(source)
    return tuple(selected)


def research(request: WebRequest, key: str | None = None):
    query = ' '.join(request.query.split())
    if not query:
        raise ResearchError(_USAGE)
    if len(query) > 350:
        raise ResearchError('Use a search query of 350 characters or fewer.')
    request = WebRequest(query, request.mode)
    key = (os.environ.get('COFRIEND_BRAVE_API_KEY', '') if key is None else key).strip()
    limit = 12 if request.mode == 'deep' else 7
    if key:
        params = dict(q=query, count=limit, safesearch='moderate', text_decorations='false')
        if request.mode == 'deep':
            params['extra_snippets'] = 'true'
        if request.mode == 'recent':
            params['freshness'] = 'pm'
        data = _get_json(_BRAVE, params, key)
        web = data.get('web')
        items = web.get('results', []) if isinstance(web, dict) else []
        provider = 'Brave Search'
    else:
        results = _search_duck(request, limit)
        if results:
            return ResearchResult(request, "DuckDuckGo", results)
        if request.mode == "recent":
            return ResearchResult(request, "DuckDuckGo", ())
        data = _get_json(_WIKI, dict(action='query', list='search', srsearch=query,
                                   srlimit=limit, format='json', formatversion=2))
        payload = data.get('query')
        hits = payload.get('search', []) if isinstance(payload, dict) else []
        if not isinstance(hits, list):
            raise ResearchError('Wikipedia returned an unexpected response.')
        items = [dict(title=hit.get('title'), description=hit.get('snippet'),
                      url='https://en.wikipedia.org/wiki/' + quote(hit['title'].replace(' ', '_')))
                 for hit in hits[:limit] if isinstance(hit, dict) and isinstance(hit.get('title'), str)]
        provider = 'Wikipedia'
    if not isinstance(items, list):
        raise ResearchError(f'{provider} returned an unexpected response.')
    return ResearchResult(request, provider, _sources(items[:limit], request))
