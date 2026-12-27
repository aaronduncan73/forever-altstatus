"""Line-local strategy markup. No GUI, network or storage dependencies."""
from itertools import groupby
import re
from urllib.parse import urlsplit


_STYLES = {"**": "bold", "*": "italic", "__": "underline", "_": "italic", "~": "small"}
# Match balanced parentheses in a web address (for example a wiki article).
# A non-web link is also consumed whole, so its label stays literal.
_MARKERS = r"\*+|_+|~+"
_TOKEN = re.compile(
    r"\[(?P<label>[^\[\]]+)\]\((?P<url>(?:[^\s()]|\([^()\s]*\))*)\)"
    r"|(?P<bare>(?<![a-z0-9/])[a-z][a-z0-9+.-]{0,31}://[^\s<>\"']+)|" + _MARKERS, re.I)
_STYLE_ONLY = re.compile(_MARKERS)


def _web(address):
    if len(address) > 2048 or not address.isprintable() or "\\" in address:
        return False
    try:
        url = urlsplit(address)
        return (url.scheme in ("http", "https") and bool(url.hostname)
                and url.port != 0 and url.username is None)
    except ValueError:
        return False


def _inline(line, links=True):
    # Each frame owns its text until the matching closing delimiter arrives.
    # Unclosed frames put the literal opener back. Depth is bounded by the
    # number of distinct markers, independent of imported note size.
    stack = [("", [])]

    def close(matched):
        marker, chunks = stack.pop()
        parent = stack[-1][1]
        if matched:
            parent.extend((text, (_STYLES[marker], *tags), url) for text, tags, url in chunks)
        else:
            parent.append((marker, (), None))
            parent.extend(chunks)

    cursor = 0
    for match in (_TOKEN if links else _STYLE_ONLY).finditer(line):
        start, end = match.span()
        out = stack[-1][1]
        if cursor < start:
            out.append((line[cursor:start], (), None))
        cursor = end
        token = match[0]
        if match.lastgroup == "url":
            address = match["url"]
            if _web(address) and match["label"].strip():
                out.extend((part, tags, address) for part, tags, _ in _inline(match["label"], False))
            else:
                out.append((token, (), None))
            continue
        if match.lastgroup == "bare":
            address = token.rstrip(".,;:!?")
            excess = address.count(")") - address.count("(")
            if excess > 0:
                address = address[:max(len(address.rstrip(")")), len(address) - excess)]
            # A closing emphasis marker immediately after a URL belongs to
            # the enclosing text. Underscores within the URL are untouched.
            closing = "".join(marker for marker, _ in reversed(stack[1:]))
            if closing and address.endswith(closing):
                address = address[:-len(closing)]
            else:
                closing = ""
            out.append((address, (), address if _web(address) else None))
            cursor = start + len(address) + len(closing)
            if closing:
                while len(stack) > 1:
                    close(True)
            continue

        before, after = line[start-1:start], line[end:end+1]
        if (token.startswith("_") and before.isalnum() and after.isalnum()
                or len(token) > 3 or token.startswith("~~")):
            out.append((token, (), None))
            continue
        # Three stars can close **bold *italic*** or open ***both***.
        if len(token) == 3:
            pair = token[:2]
            if not stack[-1][0].startswith(token[0]) and line.find(token, end) < 0:
                out.append((token, (), None))
                continue
            markers = [token[0], pair] if stack[-1][0] == token[0] else [pair, token[0]]
        else:
            markers = [token]
        for marker in markers:
            if stack[-1][0] == marker and before.strip():
                close(True)
            elif after.strip() and all(m != marker for m, _ in stack):
                stack.append((marker, []))
            else:
                stack[-1][1].append((marker, (), None))
    if cursor < len(line):
        stack[-1][1].append((line[cursor:], (), None))
    while len(stack) > 1:
        close(False)
    return stack[0][1]


def parse(text):
    """Return runs of (visible text, style names, optional HTTP(S) address)."""
    chunks = []
    for n, line in enumerate(text.split("\n")):
        if n:
            chunks.append(("\n", (), None))
        tags = ()
        if line.startswith(("# ", "- ")) and line[2:].strip():
            if line.startswith("# "):
                tags = ("heading",)
            else:
                tags = ("bullet",)
                chunks.append(("• ", tags, None))
            line = line[2:]
        chunks.extend((part, tags + styles, url) for part, styles, url in _inline(line))
    # Join adjacent plain runs, including any unmatched markers.
    return [("".join(c[0] for c in group), tags, url)
            for (tags, url), group in groupby(chunks, key=lambda c: c[1:])]


def strip(text, *, chat_bytes=None):
    """Plain labels, with whole addresses only when the chat budget permits."""
    chunks = parse(text)
    if chat_bytes is None:
        return "".join(part for part, _, _ in chunks)
    spare = chat_bytes - sum(len(part.encode()) for part, _, _ in chunks)
    result = []
    for url, group in groupby(chunks, key=lambda c: c[2]):
        label = "".join(c[0] for c in group)
        result.append(label)
        if url and url != label:
            suffix = f" ({url})"
            if len(suffix.encode()) <= spare:
                result.append(suffix)
                spare -= len(suffix.encode())
    return "".join(result)
