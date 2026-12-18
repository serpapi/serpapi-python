from functools import lru_cache
from typing import Callable


@lru_cache(maxsize=1)
def _json_highlighter() -> Callable[[str], str]:
    try:
        from pygments import highlight, lexers, formatters
    except ImportError:
        return str

    return lambda s: highlight(s, lexers.JsonLexer(), formatters.TerminalFormatter())


def prettify_json(s: str) -> str:
    return _json_highlighter()(s)
