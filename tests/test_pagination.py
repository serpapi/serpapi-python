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
def test_pagination_keeps_search_settings_after_redirect(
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
    client.api_key = "changed"
    client.session.params["api_key"] = "changed"

    assert results.next_page()
    assert [keys for keys, _ in sent] == [expected, [], expected]
    assert sent[-1][1]["timeout"] is None
    assert sent[-1][1]["verify"] is False


def test_archive_pagination_keeps_options_without_request_metadata(monkeypatch):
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
    for args, options in send.call_args_list:
        assert parse_qs(urlsplit(args[0].url).query)["api_key"] == ["override"]
        assert options["proxies"]["https"] == "http://original.invalid"
        assert tuple(options["cert"]) == ("client.pem", "client.key")
        assert options["stream"] is True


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
