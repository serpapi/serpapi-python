import re

import requests

from .utils import _response_json


_API_KEY_VALUE = re.compile(r"(?<=[?&]api_key=)[^&#\s]+", re.IGNORECASE)


def _redact_arg(arg):
    """Keep structured arguments unless their message or repr contains an API key."""
    message, count = _API_KEY_VALUE.subn("<redacted>", str(arg))
    # Logging the args tuple uses repr(arg), which may include more than str(arg).
    if count or _API_KEY_VALUE.search(repr(arg)):
        return message
    return arg


class SerpApiError(Exception):
    """Base class for exceptions in this module."""

    pass


class APIKeyNotProvided(ValueError, SerpApiError):
    """API key is not provided."""

    pass


class SearchIDNotProvided(ValueError, SerpApiError):
    """Search ID is not provided."""

    pass


class HTTPError(requests.exceptions.HTTPError, SerpApiError):
    """HTTP Error."""

    def __init__(self, original_exception):
        if (isinstance(original_exception, requests.exceptions.HTTPError)):
            http_error_exception: requests.exceptions.HTTPError = original_exception

            self.status_code = http_error_exception.response.status_code
            # requests and httpx2 raise different JSON decoding errors; both are ValueErrors.
            try:
                self.error = _response_json(http_error_exception.response).get("error", None)
            except ValueError:
                self.error = None
        else:
            self.status_code = -1
            self.error = None

        super().__init__(
            *(_redact_arg(arg) for arg in original_exception.args),
            response=getattr(original_exception, "response", None),
            request=getattr(original_exception, "request", None),
        )


class HTTPConnectionError(HTTPError, requests.exceptions.ConnectionError, SerpApiError):
    """Connection Error."""

    pass


class TimeoutError(requests.exceptions.Timeout, SerpApiError):
    """Timeout Error."""

    pass
