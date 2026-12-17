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
