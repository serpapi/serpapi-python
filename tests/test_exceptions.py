import pickle
import subprocess
import sys
import traceback
from concurrent.futures import ProcessPoolExecutor
from unittest.mock import Mock, patch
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
    assert "test-key" not in str(error)
    assert "test-key" not in repr(error)
    assert "test-key" not in repr(error.args)
    assert "test-key" not in printed
    assert printed.count(str(error)) == 1


@pytest.mark.parametrize("key_name", ["api_key", "Api_Key"])
def test_http_error_does_not_include_the_api_key(monkeypatch, key_name):
    response = requests.Response()
    response.status_code = 401
    response.reason = "Unauthorized"
    response.url = f"https://serpapi.com/search?engine=google&q=coffee&{key_name}=test-key"
    response.request = requests.Request("GET", response.url).prepare()
    response._content = b'{"error": "Invalid API key."}'
    client = serpapi.Client(api_key="test-key")
    monkeypatch.setattr(client.session, "request", Mock(return_value=response))

    with pytest.raises(serpapi.HTTPError) as exc_info:
        client.search(engine="google", q="coffee")

    assert str(exc_info.value) == (
        "401 Client Error: Unauthorized for url: "
        f"https://serpapi.com/search?engine=google&q=coffee&{key_name}=<redacted>"
    )
    assert exc_info.value.status_code == 401
    assert exc_info.value.error == "Invalid API key."
    assert exc_info.value.response is response
    assert exc_info.value.request is response.request
    assert_api_key_hidden(exc_info.value)


def test_custom_http_error_is_translated_once(monkeypatch):
    class AdapterError(requests.HTTPError):
        def __init__(self, *, response):
            super().__init__(f"Unavailable: {response.url}", response=response)

    response = requests.Response()
    response.status_code = 503
    response.url = "https://serpapi.com/search?api_key=test-key"
    response._content = b'{"error": "Unavailable"}'
    cause = AdapterError(response=response)
    monkeypatch.setattr(response, "raise_for_status", Mock(side_effect=cause))
    client = serpapi.Client(api_key="test-key")
    monkeypatch.setattr(client.session, "request", Mock(return_value=response))

    with pytest.raises(serpapi.HTTPError) as exc_info:
        client.search(q="coffee")

    assert exc_info.value.__context__ is cause
    assert exc_info.value.status_code == 503
    assert str(exc_info.value) == "Unavailable: https://serpapi.com/search?api_key=<redacted>"
    assert_api_key_hidden(exc_info.value)


def _search_with_failed_connection(*, connect_timeout=False):
    # requests wraps urllib3's MaxRetryError, whose message has the request URL.
    def urlopen(pool, method, url, **kwargs):
        if connect_timeout:
            reason = ConnectTimeoutError("timed out")
        else:
            reason = NewConnectionError(None, "Failed to establish a new connection")
        raise MaxRetryError(pool, url, reason)

    client = serpapi.Client(api_key="test-key")
    with patch.object(HTTPConnectionPool, "urlopen", urlopen):
        client.search(engine="google", q="coffee")


@pytest.mark.parametrize("connect_timeout", [False, True])
def test_connection_errors_do_not_include_the_api_key(connect_timeout):
    with pytest.raises(serpapi.HTTPConnectionError) as exc_info:
        _search_with_failed_connection(connect_timeout=connect_timeout)

    assert "/search?engine=google&q=coffee&api_key=<redacted> (Caused by" in str(exc_info.value)
    assert_api_key_hidden(exc_info.value)


def test_custom_connection_error_is_not_reconstructed(monkeypatch):
    class AdapterError(requests.ConnectionError):
        def __init__(self, *, request, attempt):
            super().__init__(f"Attempt {attempt}: {request.url}", request=request)

    request = requests.Request("GET", "https://serpapi.com/search?api_key=test-key&q=coffee").prepare()
    cause = AdapterError(request=request, attempt=2)
    client = serpapi.Client(api_key="test-key")
    monkeypatch.setattr(client.session, "request", Mock(side_effect=cause))

    with pytest.raises(serpapi.HTTPConnectionError) as exc_info:
        client.search(q="coffee")

    assert exc_info.value.request is request
    assert str(exc_info.value) == "Attempt 2: https://serpapi.com/search?api_key=<redacted>&q=coffee"
    assert_api_key_hidden(exc_info.value)


def test_connection_error_preserves_only_unaffected_arguments(monkeypatch):
    class Detail(Exception):
        def __str__(self):
            return "Connection failed"

    retry = MaxRetryError(HTTPConnectionPool("example.test"), "/search")
    detail = Detail("/search?api_key=test-key")
    cause = requests.ConnectionError(retry, detail)
    client = serpapi.Client()
    monkeypatch.setattr(client.session, "request", Mock(side_effect=cause))

    with pytest.raises(serpapi.HTTPConnectionError) as exc_info:
        client.search(q="coffee")

    assert exc_info.value.args[0] is retry
    assert exc_info.value.args[1] == "Connection failed"
    assert cause.args[1] is detail
    assert_api_key_hidden(exc_info.value)


def test_redacted_connection_error_does_not_break_process_pool():
    with ProcessPoolExecutor(max_workers=1) as pool:
        with pytest.raises(serpapi.HTTPConnectionError) as caught:
            pool.submit(_search_with_failed_connection).result(timeout=30)

        error = caught.value
        printed = "".join(traceback.format_exception(type(error), error, error.__traceback__))
        assert "api_key=<redacted>" in str(error)
        assert "test-key" not in repr(error.args)
        assert "test-key" not in printed
        assert error.request.method == "GET"
        assert pool.submit(abs, -1).result(timeout=30) == 1


def test_http_error_pickle_preserves_redacted_message_and_metadata():
    response = requests.Response()
    response.status_code = 401
    response.url = "https://serpapi.com/search?api_key=test-key"
    response.request = requests.Request("GET", response.url).prepare()
    response._content = b'{"error": "Invalid API key."}'
    with pytest.raises(requests.HTTPError) as caught:
        response.raise_for_status()
    error = serpapi.HTTPError(caught.value)

    restored = pickle.loads(pickle.dumps(error))

    assert type(restored) is serpapi.HTTPError
    assert restored.args == error.args
    assert "api_key=<redacted>" in str(restored)
    assert restored.status_code == 401
    assert restored.error == "Invalid API key."
    assert restored.response.status_code == 401
    assert restored.request is restored.response.request
    assert restored.request.url == response.request.url


def test_async_client_explains_how_to_install_the_extra(monkeypatch):
    monkeypatch.setitem(sys.modules, "httpx2", None)

    with pytest.raises(ImportError, match=r'pip install "serpapi\[async\]"'):
        serpapi.AsyncClient(api_key="test-api-key")


def test_importing_serpapi_does_not_import_httpx2():
    code = "import sys, serpapi; assert 'httpx2' not in sys.modules"

    subprocess.run([sys.executable, "-c", code], check=True)
