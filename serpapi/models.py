import json

from collections import UserDict
from urllib.parse import unquote_plus, urlsplit

from requests.exceptions import InvalidURL
from requests.utils import requote_uri
from urllib3.exceptions import LocationValueError
from urllib3.util import parse_url

from .http import HTTPClient, _DEFAULT_BASE_DOMAIN
from .textui import prettify_json
from .utils import _response_json


_UNSET = object()


def _origin(url):
    try:
        parsed = parse_url(url)
    except LocationValueError:
        raise InvalidURL("Invalid URL for pagination.") from None
    port = parsed.port if parsed.port is not None else {"https": 443, "http": 80}.get(parsed.scheme)
    return parsed.scheme, parsed.host, port


_SERPAPI_ORIGIN = _origin(_DEFAULT_BASE_DOMAIN)


def _gateway_page_url(base, url):
    gateway = urlsplit(base)
    prefix = gateway.path.rstrip("/")
    # Resolve dot segments at the upstream root, not against the gateway prefix.
    path = parse_url(_DEFAULT_BASE_DOMAIN + requote_uri(url.path)).path or "/"
    if _origin(base) != _SERPAPI_ORIGIN or not (path == prefix or path.startswith(prefix + "/")):
        path = prefix + path
    return gateway._replace(path=path, query=url.query, fragment=url.fragment)


class _BaseSerpResults(UserDict):
    # Pickles contain only result data, never the client or its credentials.
    _pagination_key = _UNSET

    def __init__(self, data, *, client):
        super().__init__(data)
        self.client = client

    def __getstate__(self):
        return self.data

    def __setstate__(self, state):
        self.data = state

    def __repr__(self):
        """The visual representation of the data, which is pretty printed, for
        ease of use.
        """

        return prettify_json(json.dumps(self.data, indent=4))

    def as_dict(self):
        """Returns the data as a standard Python dictionary.

        This can be useful when passing results to libraries that expect a
        plain ``dict``.
        """

        return self.data.copy()

    @property
    def next_page_url(self):
        """The URL of the next page of results, if any."""

        serpapi_pagination = self.data.get("serpapi_pagination")

        if serpapi_pagination:
            return serpapi_pagination.get("next")

    def _next_page_request(self, link):
        base = getattr(self.client, "BASE_DOMAIN", HTTPClient.BASE_DOMAIN)
        try:
            url = urlsplit(link)
            if (
                base != _DEFAULT_BASE_DOMAIN and url.scheme == "https"
                and url.hostname == _SERPAPI_ORIGIN[1] and _origin(link) == _SERPAPI_ORIGIN
            ):
                url = _gateway_page_url(base, url)
                link = url.geturl()
        except ValueError:
            raise InvalidURL("Invalid URL for pagination.") from None
        fields = url.query.split("&")
        # Keep unrelated query bytes (escapes, repeated fields and bare flags) intact.
        without_key = [f for f in fields if unquote_plus(f.partition("=")[0]) != "api_key"]
        if len(without_key) != len(fields):
            if self._pagination_key is None:
                link = url._replace(query="&".join(without_key)).geturl()
            return link, {"api_key": None}  # Don't append a client or session key.
        if self._pagination_key is not None:
            destination = link if link.startswith("http") else base + link
            if _origin(destination) != _origin(base):
                return link, {"api_key": None}
        if self._pagination_key is _UNSET:
            return link, {}
        return link, {"api_key": self._pagination_key}

    @classmethod
    def from_http_response(cls, r, *, client=None, api_key=_UNSET):
        """Construct results from an HTTP response.

        :param r: The HTTP response to parse.
        :param client: The client that sent the request.
        :param api_key: Explicit search key to reuse on later pages; omit to use client defaults.

        An instance of this class is returned if the response is a valid JSON object.
        Otherwise, the raw text (as a properly decoded unicode string) is returned.
        """
        content_type = r.headers.get("Content-Type", "").split(";", 1)[0].lower()
        if content_type in {"text/html", "text/markdown"}:
            return r.text

        try:
            results = cls(_response_json(r), client=client)
        except ValueError:
            return r.text
        results._pagination_key = api_key
        return results


class SerpResults(_BaseSerpResults):
    """A dictionary-like object that represents the results of a SerpApi request.

    An instance of this class is returned if the response is a valid JSON object.
    It can be used like a dictionary, but also has some additional methods.
    """

    def next_page(self):
        """Return the next page of results, if any."""

        link = self.next_page_url
        if link:
            path, params = self._next_page_request(link)
            r = self.client.request("GET", path=path, params=params)
            return SerpResults.from_http_response(r, client=self.client, api_key=self._pagination_key)

    def yield_pages(self, max_pages=1_000):
        """A generator that ``yield`` s the next ``n`` pages of search results, if any.

        :param max_pages: limit the number of pages yielded to ``n``.
        """

        current_page_count = 0
              
        current_page = self
        while current_page and current_page_count < max_pages:
            yield current_page
            current_page_count += 1
            if current_page_count >= max_pages:
                break
            if current_page.next_page_url:
                current_page = current_page.next_page()
            else:
                break


class AsyncSerpResults(_BaseSerpResults):
    """A dictionary-like object that represents the results of a :class:`AsyncClient <serpapi.AsyncClient>` request.

    It works like :class:`SerpResults <serpapi.SerpResults>`, but :meth:`next_page`
    is a coroutine and :meth:`yield_pages` is an asynchronous generator.
    """

    async def next_page(self):
        """Return the next page of results, if any. Use it with ``await``."""

        link = self.next_page_url
        if link:
            path, params = self._next_page_request(link)
            r = await self.client.request("GET", path=path, params=params)
            return AsyncSerpResults.from_http_response(r, client=self.client, api_key=self._pagination_key)

    async def yield_pages(self, max_pages=1_000):
        """An asynchronous generator that ``yield`` s the next ``n`` pages of search results, if any.

        Use it with ``async for``.

        :param max_pages: limit the number of pages yielded to ``n``.
        """

        current_page_count = 0

        current_page = self
        while current_page and current_page_count < max_pages:
            yield current_page
            current_page_count += 1
            if current_page_count >= max_pages:
                break
            if current_page.next_page_url:
                current_page = await current_page.next_page()
            else:
                break
