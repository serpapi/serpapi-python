from typing import Optional

import requests

from .utils import _response_json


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
    """Base class for HTTP errors returned by SerpApi."""

    status_code: int
    error: Optional[str]

    def __init__(self, original_exception: Exception) -> None:
        if isinstance(original_exception, requests.exceptions.HTTPError):
            self.status_code = original_exception.response.status_code
            # requests and httpx2 raise different JSON decoding errors; both are ValueErrors.
            try:
                body = _response_json(original_exception.response)
            except ValueError:
                self.error = None
            else:
                self.error = body.get("error") if isinstance(body, dict) else None
        else:
            self.status_code = -1
            self.error = None

        super().__init__(
            *original_exception.args,
            response=getattr(original_exception, "response", None),
            request=getattr(original_exception, "request", None),
        )


class BadRequestError(HTTPError):
    """The request is invalid or missing a required parameter (400)."""


class AuthenticationError(HTTPError):
    """The API key is missing or invalid (401)."""


class ForbiddenError(HTTPError):
    """The account cannot perform this request (403)."""


class NotFoundError(HTTPError):
    """The requested resource does not exist (404)."""


class GoneError(HTTPError):
    """The archived search has expired (410)."""


class RateLimitError(HTTPError):
    """The hourly throughput limit was exceeded or no searches remain (429)."""


class ServerError(HTTPError):
    """SerpApi encountered a server error (500 or 503)."""


class HTTPConnectionError(HTTPError, requests.exceptions.ConnectionError, SerpApiError):
    """Connection Error."""

    pass


class TimeoutError(requests.exceptions.Timeout, SerpApiError):
    """Timeout Error."""

    pass
