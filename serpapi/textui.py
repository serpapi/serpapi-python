def prettify_json(s: str) -> str:
    try:
        from pygments import highlight, lexers, formatters
    except ImportError:
        return s

    return highlight(s, lexers.JsonLexer(), formatters.TerminalFormatter())
