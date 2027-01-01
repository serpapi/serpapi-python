import subprocess
import sys
from typing import get_type_hints
from unittest.mock import Mock
import pytest
import requests
import serpapi


def test_http_error():
    """Ensure that an HTTPError has the correct status code and error."""
    mock_response = Mock()
    mock_response.status_code = 401
    mock_response.json.return_value = { "error": "Invalid API key" }
    
    requests_error = requests.exceptions.HTTPError(response=mock_response, request=Mock())
    http_error = serpapi.HTTPError(requests_error)
        
    assert http_error.status_code == 401
    assert http_error.error == "Invalid API key"
    assert http_error.response == mock_response


@pytest.mark.parametrize(
    "status, expected",
    [
        (400, serpapi.BadRequestError),
        (401, serpapi.AuthenticationError),
        (403, serpapi.ForbiddenError),
        (404, serpapi.NotFoundError),
        (410, serpapi.GoneError),
        (429, serpapi.RateLimitError),
        (500, serpapi.ServerError),
        (503, serpapi.ServerError),
        (418, serpapi.HTTPError),
        (502, serpapi.HTTPError),
    ],
)
def test_search_http_error_by_status(monkeypatch, status, expected):
    response = requests.Response()
    response.status_code = status
    response.url = "https://serpapi.com/search?q=coffee"
    response.request = requests.Request("GET", response.url).prepare()
    response._content = b'{"error": "Search failed"}'
    monkeypatch.setattr(requests.Session, "send", Mock(return_value=response))

    with pytest.raises(serpapi.HTTPError) as caught:
        serpapi.search(q="coffee")

    error = caught.value
    assert type(error) is expected
    assert isinstance(error, serpapi.SerpApiError)
    assert isinstance(error, requests.exceptions.HTTPError)
    assert error.status_code == status
    assert error.error == "Search failed"
    assert error.response is response
    assert error.request is response.request
    assert str(error).startswith(f"{status} ")


@pytest.mark.parametrize("body", [b"Service unavailable", b"[]", b"null"])
def test_http_error_without_json_object(body):
    client = serpapi.Client()
    response = requests.Response()
    response.status_code = 503
    response._content = body
    client.session.request = Mock(return_value=response)

    with pytest.raises(serpapi.ServerError) as caught:
        client.search(q="coffee")

    assert caught.value.error is None


def test_request_can_return_an_error_response_without_raising():
    client = serpapi.Client()
    response = requests.Response()
    response.status_code = 429
    client.session.request = Mock(return_value=response)

    assert client.request("GET", "/search", {}, assert_200=False) is response


def test_successful_empty_search_is_not_an_http_error():
    client = serpapi.Client()
    response = requests.Response()
    response.status_code = 200
    response._content = b'{"search_metadata":{"status":"Success"},"error":"No results"}'
    client.session.request = Mock(return_value=response)

    assert client.search(q="coffee")["error"] == "No results"


@pytest.mark.parametrize(
    "cause, expected",
    [
        (requests.exceptions.Timeout, serpapi.TimeoutError),
        (requests.exceptions.ConnectionError, serpapi.HTTPConnectionError),
    ],
)
def test_transport_errors_are_translated(monkeypatch, cause, expected):
    client = serpapi.Client(api_key="test-key")
    monkeypatch.setattr(client.session, "request", Mock(side_effect=cause("Request failed")))

    with pytest.raises(expected):
        client.search(engine="google", q="coffee")


def test_async_client_explains_how_to_install_the_extra(monkeypatch):
    monkeypatch.setitem(sys.modules, "httpx2", None)

    with pytest.raises(ImportError, match=r'pip install "serpapi\[async\]"'):
        serpapi.AsyncClient(api_key="test-api-key")


def test_importing_serpapi_does_not_import_httpx2():
    code = "import sys, serpapi; assert 'httpx2' not in sys.modules"

    subprocess.run([sys.executable, "-c", code], check=True)


def test_public_type_hints_resolve_without_the_async_extra(monkeypatch):
    monkeypatch.setitem(sys.modules, "httpx2", None)
    for client in (serpapi.Client, serpapi.AsyncClient):
        for method in (client.__init__, client.request, client.upload_image):
            get_type_hints(method)
    get_type_hints(serpapi.SerpResults.from_http_response)
