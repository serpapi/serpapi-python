import json
import pickle
from unittest.mock import Mock
from urllib.parse import parse_qs, urlsplit

import pytest
import requests

import serpapi


def test_unpickled_results_paginate_with_reattached_client(monkeypatch):
    first = requests.Response()
    first.status_code = 200
    first._content = b'{"serpapi_pagination":{"next":"https://serpapi.com/search?start=10"}}'
    second = requests.Response()
    second.status_code = 200
    second._content = b'{"page":2}'
    send = Mock(side_effect=[first, second])
    monkeypatch.setattr(requests.Session, "send", send)

    results = serpapi.search(q="coffee", api_key="original-key", timeout=5)
    saved = pickle.dumps(results)
    assert b"original-key" not in saved
    restored = pickle.loads(saved)
    restored.client = serpapi.Client(api_key="new-key", timeout=10)

    assert restored.next_page()["page"] == 2
    args, options = send.call_args
    assert parse_qs(urlsplit(args[0].url).query) == {"start": ["10"], "api_key": ["new-key"]}
    assert options["timeout"] == 10


@pytest.mark.parametrize("constructor,overrides,expected", [
    (None, {}, ["session"]),
    ("client", {}, ["client"]),
    ("client", {"api_key": "per-call"}, ["per-call"]),
    ("client", {"api_key": None}, []),
])
def test_pagination_resolves_credentials_after_redirect(
    monkeypatch, constructor, overrides, expected
):
    client = serpapi.Client(api_key=constructor, timeout=30)
    client.session.trust_env = False
    client.session.params = {"api_key": "session"}
    sent = []

    def send(request, **kwargs):
        sent.append((parse_qs(urlsplit(request.url).query).get("api_key", []), kwargs))
        response = requests.Response()
        response.request = request
        response.url = request.url
        if len(sent) == 1:
            response.status_code = 302
            response.headers["Location"] = "https://serpapi.com/cached.json"
            response._content = b""
        else:
            response.status_code = 200
            response._content = (
                b'{"serpapi_pagination":{"next":"https://serpapi.com/search?start=10"}}'
            )
        return response

    monkeypatch.setattr(client.session.get_adapter(client.BASE_DOMAIN), "send", send)
    results = client.search(q="coffee", timeout=None, verify=False, **overrides)
    if constructor is not None:
        client.api_key = "new-client"
    client.session.params["api_key"] = "new-session"

    assert results.next_page()
    next_keys = expected if overrides else ["new-client" if constructor else "new-session"]
    assert [keys for keys, _ in sent] == [expected, [], next_keys]
    assert [options["timeout"] for _, options in sent] == [None, None, 30]
    assert [options["verify"] for _, options in sent] == [False, False, True]


def test_archive_keeps_only_explicit_key_without_request_metadata(monkeypatch):
    client = serpapi.Client(api_key="client")
    client.session.trust_env = False
    proxies = {"https": "http://original.invalid"}
    cert = ["client.pem", "client.key"]
    response = requests.Response()
    response.status_code = 200
    response._content = b'{"serpapi_pagination":{"next":"https://serpapi.com/search?start=10"}}'
    send = Mock(return_value=response)
    monkeypatch.setattr(client.session, "send", send)

    results = client.search_archive(
        search_id="search-id", api_key="override", proxies=proxies, cert=cert, stream=True
    )
    proxies["https"] = "http://changed.invalid"
    cert[0] = "changed.pem"

    assert len(list(results.yield_pages(max_pages=3))) == 3
    for args, _ in send.call_args_list:
        assert parse_qs(urlsplit(args[0].url).query)["api_key"] == ["override"]
    for _, options in send.call_args_list[1:]:
        assert not options["proxies"]
        assert options["cert"] is None
        assert options["stream"] is False


@pytest.mark.parametrize("overrides,link_keys,last_keys", [
    ({}, ["link"], ["constructor"]),
    ({"api_key": "override"}, ["link"], ["override"]),
    ({"api_key": None}, [], []),
])
def test_key_in_next_link_applies_only_to_that_page(monkeypatch, overrides, link_keys, last_keys):
    client = serpapi.Client(api_key="constructor")
    client.session.params = {b"api_key": "session"}
    raw = "q=iced%20tea&flag&x=1&z=2&x=3"
    links = iter(["https://serpapi.com/search?" + raw + "&%61pi_key=link", "/search?start=20", None])
    sent = []

    def send(request, **kwargs):
        sent.append(urlsplit(request.url).query)
        response = requests.Response()
        response.status_code = 200
        response._content = json.dumps({"serpapi_pagination": {"next": next(links)}}).encode()
        return response

    monkeypatch.setattr(client.session, "send", send)
    pages = list(client.search(q="coffee", **overrides).yield_pages(max_pages=3))
    assert len(pages) == 3
    assert sent[1].startswith(raw)
    assert [parse_qs(query).get("api_key", []) for query in sent[1:]] == [link_keys, last_keys]


@pytest.mark.parametrize("method,params", [
    ("search", {"q": "coffee"}),
    ("search_archive", {"search_id": "archive"}),
])
def test_request_override_can_consume_the_callers_key(monkeypatch, method, params):
    class CustomClient(serpapi.Client):
        def request(self, method, path, params, **kwargs):
            params["used_key"] = params.pop("api_key", "fallback")
            return super().request(method, path, params, **kwargs)

    client = CustomClient()
    response = requests.Response()
    response.status_code = 200
    response._content = b'{"serpapi_pagination":{"next":"/search?start=10"}}'
    send = Mock(return_value=response)
    monkeypatch.setattr(client.session, "send", send)
    getattr(client, method)(params, api_key="caller").next_page()
    assert [parse_qs(urlsplit(args[0].url).query)["used_key"] for args, _ in send.call_args_list] == [
        ["caller"], ["caller"],
    ]


@pytest.mark.parametrize("link", ["https://[::1/search", "https://serpapi.com:99999/search"])
def test_malformed_pagination_link_preserves_requests_error(monkeypatch, link):
    client = serpapi.Client()
    response = requests.Response()
    response.status_code = 200
    response._content = json.dumps({"serpapi_pagination": {"next": link}}).encode()
    monkeypatch.setattr(client.session, "send", Mock(return_value=response))
    result = client.search(q="coffee", api_key="caller")
    with pytest.raises(requests.exceptions.InvalidURL):
        result.next_page()


@pytest.mark.parametrize("origin,forward", [
    ("https://api.example.test:443", True),
    ("https://api.example.test:8443", False),
    ("http://api.example.test", False),
    ("https://other.example.test", False),
])
@pytest.mark.parametrize("source", ["per-call", "client", "session"])
def test_pagination_key_is_scoped_to_api_origin(monkeypatch, origin, forward, source):
    client = serpapi.Client(api_key="fixture" if source == "client" else None)
    client.BASE_DOMAIN = "https://api.example.test"
    if source == "session":
        client.session.params = {"api_key": "fixture"}
    overrides = {"api_key": "fixture"} if source == "per-call" else {}
    response = requests.Response()
    response.status_code = 200
    response._content = json.dumps({
        "serpapi_pagination": {"next": origin + "/search?start=10"}
    }).encode()
    send = Mock(return_value=response)
    monkeypatch.setattr(client.session, "send", send)
    client.search(q="coffee", **overrides).next_page()
    assert ("api_key" in parse_qs(urlsplit(send.call_args[0][0].url).query)) == forward


@pytest.mark.parametrize("base,link,expected_path,expected_key", [
    ("https://gateway.example.test:8443/serpapi", "https://serpapi.com:443/search.json", "/serpapi/search.json", ["fixture"]),
    ("https://gateway.example.test/serpapi", "https://serpapi.com/../search.json", "/serpapi/search.json", ["fixture"]),
    ("https://gateway.example.test/serpapi", "https://serpapi.com/%2e%2e/search.json", "/serpapi/search.json", ["fixture"]),
    ("https://serpapi.com/proxy", "https://serpapi.com/search.json", "/proxy/search.json", ["fixture"]),
    ("https://serpapi.com:443/proxy", "https://serpapi.com/proxy/search.json", "/proxy/search.json", ["fixture"]),
    ("https://gateway.example.test", "http://serpapi.com/search.json", "/search.json", []),
    ("https://gateway.example.test", "https://serpapi.com:8443/search.json", "/search.json", []),
    ("https://gateway.example.test", "https://serpapi.com.example.test/search.json", "/search.json", []),
])
def test_gateway_pagination_routes_only_canonical_links(monkeypatch, base, link, expected_path, expected_key):
    client = serpapi.Client(api_key="fixture")
    client.BASE_DOMAIN = base
    raw_query = "q=iced%20tea&start=10&filter=a&filter=b"
    next_link = link + "?" + raw_query
    response = requests.Response()
    response.status_code = 200
    response._content = json.dumps({"serpapi_pagination": {"next": next_link}}).encode()
    send = Mock(return_value=response)
    monkeypatch.setattr(client.session, "send", send)

    results = client.search(q="iced tea")
    assert results.next_page_url == next_link
    results.next_page()

    second = urlsplit(send.call_args[0][0].url)
    target = urlsplit(base if expected_key else link)
    assert (second.scheme, second.netloc, second.path) == (target.scheme, target.netloc, expected_path)
    assert second.query.startswith(raw_query)
    assert parse_qs(second.query).get("api_key", []) == expected_key


def test_module_search_keeps_key_with_mock_response(monkeypatch):
    response = Mock(headers={})
    response.json.return_value = {
        "serpapi_pagination": {"next": "https://serpapi.com/search?start=10"}
    }
    send = Mock(return_value=response)
    monkeypatch.setattr(requests.Session, "send", send)

    serpapi.search(q="coffee", api_key="per-call").next_page()

    assert send.call_count == 2
    assert parse_qs(urlsplit(send.call_args[0][0].url).query)["api_key"] == ["per-call"]


@pytest.mark.parametrize(
    ("max_pages", "available_pages", "expected_pages"),
    [(1, 3, 1), (2, 3, 2), (3, 3, 3), (5, 3, 3), (5, 1, 1), (0, 3, 0)],
)
def test_yield_pages_does_not_request_unused_pages(
    max_pages, available_pages, expected_pages
):
    responses = []
    for page_number in range(1, available_pages + 1):
        data = {"search_information": {"page_number": page_number}}
        if page_number < available_pages:
            data["serpapi_pagination"] = {
                "next": f"https://serpapi.com/search?engine=google&q=Coffee&start={page_number * 10}"
            }
        response = requests.Response()
        response.status_code = 200
        response.headers["Content-Type"] = "application/json"
        response._content = json.dumps(data).encode("utf-8")
        responses.append(response)

    client = serpapi.Client(api_key="test-api-key")
    client.session.request = Mock(side_effect=responses)
    results = client.search(engine="google", q="Coffee")

    pages = list(results.yield_pages(max_pages=max_pages))

    assert [page["search_information"]["page_number"] for page in pages] == list(
        range(1, expected_pages + 1)
    )
    assert client.session.request.call_count == max(1, expected_pages)
