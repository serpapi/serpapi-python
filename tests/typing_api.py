"""Static checks for the installed SDK (Python 3.11+). No requests are sent."""

from gzip import GzipFile
from io import BytesIO
from pathlib import Path
from typing import IO, TYPE_CHECKING, Any, Dict

import serpapi
from serpapi import AsyncClient, AsyncSerpResults, Client, SerpResults

if TYPE_CHECKING:
    from typing import assert_type


def check_client(output: str, params: Dict[str, Any]) -> None:
    client = Client(timeout=(3, 20))
    results = client.search(q="coffee", start=10, no_cache=True)
    assert_type(results, SerpResults)
    assert_type(results.client, Client | None)
    assert_type(results.as_dict(), dict[str, Any])
    assert_type(results.next_page(), SerpResults | str | None)
    for page in results.yield_pages():
        assert_type(page, SerpResults | str)

    assert_type(serpapi.search(q="coffee"), SerpResults)
    keywords = {"engine": "google", "q": "coffee"}
    assert_type(serpapi.search(**keywords), SerpResults | str)
    assert_type(serpapi.search(params), SerpResults | str)
    assert_type(client.search(params=params), SerpResults | str)
    assert_type(client.search(params=params, output="html"), str)
    assert_type(serpapi.search(**keywords, output="json"), SerpResults)
    assert_type(client.search(**params, output="json"), SerpResults)
    assert_type(client.search(params, output="json"), SerpResults)
    assert_type(client.search(q="coffee", output=output), SerpResults | str)
    assert_type(client.search(q="coffee", output="html"), str)
    assert_type(client.search_archive(search_id="id"), SerpResults)
    assert_type(client.search_archive(params=params, output="json"), SerpResults)
    assert_type(serpapi.search_archive(params, output="md"), str)
    urls = {"url": "https://example.com"}
    assert_type(serpapi.extract(**urls, output="md"), str)
    assert_type(serpapi.extract(url="https://example.com", output="md"), str)
    assert_type(client.extract(params), SerpResults | str)
    assert_type(client.upload_image(Path("test.png")), dict[str, Any])
    assert_type(serpapi.upload_image(BytesIO()), dict[str, Any])
    assert_type(client.locations(q="Austin", limit=1), list[dict[str, Any]])
    assert_type(serpapi.locations(**keywords), list[dict[str, Any]])
    assert_type(client.account(**keywords), dict[str, Any])
    assert_type(serpapi.account(), dict[str, Any])


async def check_uploads(stream: IO[bytes], compressed: GzipFile) -> None:
    assert_type(serpapi.upload_image(stream), dict[str, Any])
    assert_type(Client().upload_image(compressed), dict[str, Any])
    async with AsyncClient() as client:
        assert_type(await client.upload_image(stream), dict[str, Any])


async def check_async_client(output: str, params: Dict[str, Any]) -> None:
    async with AsyncClient(timeout=(3, None)) as client:
        assert_type(client, AsyncClient)
        results = await client.search(q="coffee")
        assert_type(results, AsyncSerpResults)
        assert_type(results.client, AsyncClient | None)
        assert_type(await results.next_page(), AsyncSerpResults | str | None)
        async for page in results.yield_pages():
            assert_type(page, AsyncSerpResults | str)

        assert_type(await client.search(params), AsyncSerpResults | str)
        byte_params: dict[bytes, str | None] = {b"api_key": "per-call", b"hl": None}
        assert_type(await client.search(byte_params), AsyncSerpResults | str)
        await client.request("GET", "/search", byte_params)
        mixed_params: dict[str | bytes, str] = {"q": "coffee", b"hl": "en"}
        assert_type(await client.search(mixed_params, output="json"), AsyncSerpResults)
        await client.request("GET", "/search", mixed_params)
        keywords = {"engine": "google", "q": "coffee"}
        assert_type(await client.search(**keywords), AsyncSerpResults | str)
        assert_type(await client.search(**keywords, output="html"), str)
        assert_type(await client.search(**params, output="json"), AsyncSerpResults)
        assert_type(await client.search(params=params, output="json"), AsyncSerpResults)
        assert_type(await client.search(output="md"), str)
        assert_type(await client.search_archive(search_id="id"), AsyncSerpResults)
        archive = {"search_id": "id"}
        assert_type(await client.search_archive(**archive, output="json"), AsyncSerpResults)
        assert_type(await client.search_archive(params, output=output), AsyncSerpResults | str)
        assert_type(await client.extract(params=params, output="md"), str)
        assert_type(await client.extract(params, output="json"), AsyncSerpResults)
        assert_type(await client.extract(url="https://example.com", output="html"), str)
        assert_type(await client.upload_image(BytesIO()), dict[str, Any])
        assert_type(await client.locations(), list[dict[str, Any]])
        assert_type(await client.locations(**keywords), list[dict[str, Any]])
        assert_type(await client.account(**keywords), dict[str, Any])
        assert_type(await client.account(), dict[str, Any])
