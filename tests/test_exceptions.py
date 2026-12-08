import subprocess
import sys
import traceback
from unittest.mock import Mock
import pytest
import requests
from urllib3.connectionpool import HTTPConnectionPool
from urllib3.exceptions import ConnectTimeoutError, MaxRetryError, NewConnectionError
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


def assert_api_key_hidden(error):
    printed = "".join(traceback.format_exception(type(error), error, error.__traceback__))
    assert "test-key" not in repr(error)
    assert "test-key" not in printed


def test_http_error_does_not_include_the_api_key(monkeypatch):
    response = requests.Response()
    response.status_code = 401
    response.reason = "Unauthorized"
    response.url = "https://serpapi.com/search?engine=google&q=coffee&api_key=test-key"
    response._content = b'{"error": "Invalid API key."}'
    client = serpapi.Client(api_key="test-key")
    monkeypatch.setattr(client.session, "request", Mock(return_value=response))

    with pytest.raises(serpapi.HTTPError) as exc_info:
        client.search(engine="google", q="coffee")

    assert str(exc_info.value) == (
        "401 Client Error: Unauthorized for url: "
        "https://serpapi.com/search?engine=google&q=coffee&api_key=<redacted>"
    )
    assert exc_info.value.error == "Invalid API key."
    assert_api_key_hidden(exc_info.value)


@pytest.mark.parametrize(
    "reason",
    [
        NewConnectionError(None, "Failed to establish a new connection"),
        ConnectTimeoutError("timed out"),
    ],
)
def test_connection_errors_do_not_include_the_api_key(monkeypatch, reason):
    # requests wraps urllib3's MaxRetryError, whose message has the request URL.
    def urlopen(pool, method, url, **kwargs):
        raise MaxRetryError(pool, url, reason)

    monkeypatch.setattr(HTTPConnectionPool, "urlopen", urlopen)
    client = serpapi.Client(api_key="test-key")

    with pytest.raises(serpapi.HTTPConnectionError) as exc_info:
        client.search(engine="google", q="coffee")

    assert "/search?engine=google&q=coffee&api_key=<redacted> (Caused by" in str(exc_info.value)
    assert_api_key_hidden(exc_info.value)


def test_async_client_explains_how_to_install_the_extra(monkeypatch):
    monkeypatch.setitem(sys.modules, "httpx2", None)

    with pytest.raises(ImportError, match=r'pip install "serpapi\[async\]"'):
        serpapi.AsyncClient(api_key="test-api-key")


def test_importing_serpapi_does_not_import_httpx2():
    code = "import sys, serpapi; assert 'httpx2' not in sys.modules"

    subprocess.run([sys.executable, "-c", code], check=True)
