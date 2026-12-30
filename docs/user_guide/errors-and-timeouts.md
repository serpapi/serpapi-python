---
title: "Errors and Timeouts"
description: "Handle SerpApi HTTP errors, connection errors, timeouts, and API-level errors."
---

# Errors and Timeouts

The client raises exceptions when a request times out, cannot connect, or receives an HTTP error. Use `try` and `except` to decide what your script should do when a request fails.

The examples use a client created as shown in [Client Usage](client-usage.md#create-a-client). `serpapi.AsyncClient` raises the same exceptions. See [Async Client](async-client.md#errors).

## HTTP Errors

HTTP responses with a 4xx or 5xx status code raise `serpapi.HTTPError` or one of its subclasses. Catch a subclass first to handle a specific status, then catch `serpapi.HTTPError` for the rest:

```python
import serpapi

try:
    results = client.search(engine="google", q="coffee")
except serpapi.AuthenticationError:
    print("Check your SerpApi API key.")
except serpapi.RateLimitError as exc:
    print(exc.error or "Check your hourly limit and remaining searches.")
except serpapi.HTTPError as exc:
    print("Status:", exc.status_code)
    print("Error:", exc.error)
```

`exc.status_code` contains the HTTP status code, such as `401` for an invalid API key. `exc.error` contains the error message from SerpApi's JSON response, or `None` if the response has no JSON error message.

| HTTP status | Exception | Meaning |
| --- | --- | --- |
| 400 | `serpapi.BadRequestError` | The request is invalid or missing a required parameter. |
| 401 | `serpapi.AuthenticationError` | The API key is missing or invalid. |
| 403 | `serpapi.ForbiddenError` | The account cannot perform this request. |
| 404 | `serpapi.NotFoundError` | The resource does not exist. |
| 410 | `serpapi.GoneError` | The archived search has expired. |
| 429 | `serpapi.RateLimitError` | The hourly throughput limit was exceeded or the account has no searches left. |
| 500, 503 | `serpapi.ServerError` | SerpApi encountered a server error. |

Other 4xx and 5xx responses raise `serpapi.HTTPError` directly. See [SerpApi API status and error codes](https://serpapi.com/api-status-and-error-codes) for details.

## Connection Errors and Timeouts

Catch `TimeoutError` when a request takes too long to connect or receive data. Catch `HTTPConnectionError` when the client cannot establish a connection:

```python
try:
    results = client.search(engine="google", q="coffee", timeout=10)
except serpapi.TimeoutError:
    print("The request timed out.")
except serpapi.HTTPConnectionError:
    print("Could not connect to SerpApi.")
```

Timeouts are measured in seconds. Set a default for all requests made by a client:

```python
client = serpapi.Client(api_key="secret_api_key", timeout=20)
```

Override it for one request:

```python
results = client.search(
    engine="google",
    q="coffee",
    timeout=5,
)
```

The timeout applies to connecting and waiting for data. A request can take longer than the timeout overall if data continues to arrive. Without a timeout setting, the client can wait indefinitely. See the [Requests timeout documentation](https://requests.readthedocs.io/en/latest/user/quickstart/#timeouts).

## Missing Search IDs

`search_archive()` requires the ID of a previous search. If you leave out `search_id`, it raises `SearchIDNotProvided`:

```python
try:
    archived = client.search_archive()
except serpapi.SearchIDNotProvided:
    print("Provide search_id from search_metadata.id.")
```

## API-Level Errors in JSON

A successful search with no results can return HTTP 200 with `search_metadata.status` set to `Success` and an `error` message. The client returns the response without raising an exception, so check for `error` before reading result fields:

```python
results = client.search(engine="google", q="coffee")

if "error" in results:
    print(results["error"])
```
