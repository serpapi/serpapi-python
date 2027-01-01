import json
from collections import UserDict
from typing import (
    TYPE_CHECKING, Any, AsyncIterator, Dict, Generic, Iterator, Optional, Type,
    TypeVar, Union,
)

import requests

from .http import _AsyncResponse
from .textui import prettify_json
from .utils import _response_json

if TYPE_CHECKING:
    from .core import AsyncClient, Client

    _ResultDict = UserDict[str, Any]
else:
    # UserDict is not subscriptable at runtime before Python 3.9.
    _ResultDict = UserDict

_Client = TypeVar("_Client")
_Result = TypeVar("_Result", bound="_BaseSerpResults")


class _BaseSerpResults(_ResultDict, Generic[_Client]):

    def __init__(self, data: Dict[str, Any], *, client: Optional[_Client]) -> None:
        super().__init__(data)
        self.client = client

    def __getstate__(self) -> Dict[str, Any]:
        return self.data

    def __setstate__(self, state: Dict[str, Any]) -> None:
        self.data = state
        self.client = None

    def __repr__(self) -> str:
        """The visual representation of the data, which is pretty printed, for
        ease of use.
        """

        return prettify_json(json.dumps(self.data, indent=4))

    def as_dict(self) -> Dict[str, Any]:
        """Returns the data as a standard Python dictionary.

        This can be useful when passing results to libraries that expect a
        plain ``dict``.
        """

        return self.data.copy()

    @property
    def next_page_url(self) -> Optional[str]:
        """The URL of the next page of results, if any."""

        serpapi_pagination = self.data.get("serpapi_pagination")

        if serpapi_pagination:
            return serpapi_pagination.get("next")
        return None

    @classmethod
    def from_http_response(
        cls: Type[_Result],
        r: Union[requests.Response, _AsyncResponse],
        *,
        client: Optional[_Client] = None,
    ) -> Union[_Result, str]:
        """Construct results from an HTTP response.

        :param r: The HTTP response to parse.
        :param client: The client that sent the request.

        An instance of this class is returned if the response is a valid JSON object.
        Otherwise, the raw text (as a properly decoded unicode string) is returned.
        """
        content_type = r.headers.get("Content-Type", "").split(";", 1)[0].lower()
        if content_type in {"text/html", "text/markdown"}:
            return r.text

        try:
            data = _response_json(r)
        except ValueError:
            return r.text
        if not isinstance(data, dict):
            return r.text
        return cls(data, client=client)


class SerpResults(_BaseSerpResults["Client"]):
    """A dictionary-like object that represents the results of a SerpApi request.

    An instance of this class is returned if the response is a valid JSON object.
    It can be used like a dictionary, but also has some additional methods.
    """

    def next_page(self) -> Optional[Union["SerpResults", str]]:
        """Return the next page of results, if any."""

        url = self.next_page_url
        if not url or self.client is None:
            return None

        # The next page URL does not include the API key.
        params = {"api_key": self.client.api_key}
        r = self.client.request("GET", path=url, params=params)
        return SerpResults.from_http_response(r, client=self.client)

    def yield_pages(self, max_pages: int = 1_000) -> Iterator[Union["SerpResults", str]]:
        """A generator that ``yield`` s the next ``n`` pages of search results, if any.

        A raw text response is the last page. Results without a client cannot fetch more pages.

        :param max_pages: limit the number of pages yielded to ``n``.
        """

        current_page_count = 0
        current_page: Optional[Union[SerpResults, str]] = self
        while current_page and current_page_count < max_pages:
            yield current_page
            current_page_count += 1
            if current_page_count >= max_pages or isinstance(current_page, str):
                break
            current_page = current_page.next_page()


class AsyncSerpResults(_BaseSerpResults["AsyncClient"]):
    """A dictionary-like object that represents the results of a :class:`AsyncClient <serpapi.AsyncClient>` request.

    It works like :class:`SerpResults <serpapi.SerpResults>`, but :meth:`next_page`
    is a coroutine and :meth:`yield_pages` is an asynchronous generator.
    """

    async def next_page(self) -> Optional[Union["AsyncSerpResults", str]]:
        """Return the next page of results, if any. Use it with ``await``."""

        url = self.next_page_url
        if not url or self.client is None:
            return None
        r = await self.client.request("GET", path=url, params={})
        return AsyncSerpResults.from_http_response(r, client=self.client)

    async def yield_pages(
        self, max_pages: int = 1_000
    ) -> AsyncIterator[Union["AsyncSerpResults", str]]:
        """An asynchronous generator that ``yield`` s the next ``n`` pages of search results, if any.

        Use it with ``async for``.
        A raw text response is the last page. Results without a client cannot fetch more pages.

        :param max_pages: limit the number of pages yielded to ``n``.
        """

        current_page_count = 0

        current_page: Optional[Union[AsyncSerpResults, str]] = self
        while current_page and current_page_count < max_pages:
            yield current_page
            current_page_count += 1
            if current_page_count >= max_pages or isinstance(current_page, str):
                break
            current_page = await current_page.next_page()
