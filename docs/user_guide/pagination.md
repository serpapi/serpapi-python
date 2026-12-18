---
title: "Pagination"
description: "Collect additional pages with SerpResults helpers or engine-specific offsets."
---

# Pagination

Pagination means fetching more than one page of search results. If a JSON response includes a next-page link in `serpapi_pagination`, you can read it with `results.next_page_url` or fetch pages with `next_page()` and `yield_pages()`.

If you set `client.BASE_DOMAIN` to a gateway, `next_page()` and `yield_pages()` route absolute `https://serpapi.com` next-page links through that gateway, including its path prefix. For example, with `BASE_DOMAIN = "https://gateway.example/serpapi"`, a link to `https://serpapi.com/search.json?start=10` is fetched from `https://gateway.example/serpapi/search.json?start=10`. `results.next_page_url` still shows the original link. Links to other origins are not rewritten.

With `Client` and `AsyncClient`, a key already in a next-page link applies to that page. On keyless links to the same API origin, `next_page()` and `yield_pages()` use the `api_key` you passed to `search()` or `search_archive()`, or the current client or session key if you didn't pass one. The SDK does not add any of those keys when the scheme, host, or port changes. Passing `api_key=None` omits the key on every page, even when the link includes one.

Per-call [request options](request-options.md) such as `timeout` and `proxies` apply only to the initial request. Set defaults on the client or session when they should apply to later pages too.

Pickling results saves only the response data. After unpickling, set `results.client` to a `Client` or `AsyncClient` matching the result type before fetching more pages. Those requests use the reattached client's key and settings.

The examples below use a client created as shown in [Client Usage](client-usage.md#create-a-client).

## Fetch One More Page

```python
results = client.search(
    engine="google",
    q="coffee",
    location="Austin, Texas",
)

next_results = results.next_page()

if next_results:
    for item in next_results.get("organic_results", []):
        print(item.get("title"))
```

`next_page()` returns `None` when the response does not include a next page URL.

## Iterate Through Pages

Use `yield_pages()` when you want the current page plus following pages:

```python
results = client.search(
    engine="google",
    q="coffee",
    location="Austin, Texas",
)

for page in results.yield_pages(max_pages=5):
    for item in page.get("organic_results", []):
        print(item.get("position"), item.get("title"))
```

Set `max_pages` to limit how many pages your script reads, including the first page. Each additional page requires another request. The loop stops early if there is no next-page link, and results may change between requests.

## Google `start` Offsets

Google's `start` parameter tells SerpApi how many results to skip. For example, `start=10` skips the first ten results:

```python
for start in [0, 10, 20]:
    page = client.search(
        engine="google",
        q="coffee",
        location="Austin, Texas",
        start=start,
    )

    print("Offset:", start)
    for item in page.get("organic_results", []):
        print(item.get("title"))
```

Set offsets yourself when you need particular result ranges or want to request several ranges at the same time.

## Store Only What You Need

To keep less data in memory or storage, copy the fields you need into a list of dictionaries:

```python
records = []

for page in results.yield_pages(max_pages=3):
    for item in page.get("organic_results", []):
        records.append({
            "title": item.get("title"),
            "link": item.get("link"),
            "snippet": item.get("snippet"),
        })
```

## Pagination Parameters Vary by Engine

`start` is common for Google Search, but other engines may use different pagination parameters. Check the relevant engine page in the [SerpApi Search API documentation](https://serpapi.com/search-api) or build the request in the [SerpApi Playground](https://serpapi.com/playground).
