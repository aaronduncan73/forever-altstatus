"""Minimal parser for WoW SavedVariables files (Lua table literals).

    import luasv
    data = luasv.load(open(path, encoding="utf-8").read())   # {global: value}

Lua arrays come back as dicts keyed from 1, exactly as written in the file.
"""
import re

_NUMBER = re.compile(r'-?(?:0[xX][0-9a-fA-F]+|\d+\.?\d*(?:[eE][-+]?\d+)?|\.\d+(?:[eE][-+]?\d+)?|inf|nan)')
_INT = re.compile(r'-?\d+')
_NAME_KEY = re.compile(r'([A-Za-z_]\w*)\s*=(?!=)')
_USUAL_KEY = re.compile(r'\[(?:"([^"\\]*)"|(-?\d+))\]\s*=\s*')
_SPACE = re.compile(r'[ \t\r\n,;]*')
_GLOBAL = re.compile(r'([A-Za-z_]\w*)\s*=')
_LONG_OPEN = re.compile(r'\[(=*)\[')
_KEYWORD = re.compile(r'(true|false|nil)\b')
_DEC_ESC = re.compile(r'\d{1,3}')
_HEX_ESC = re.compile(r'[0-9a-fA-F]{2}')
_UNI_ESC = re.compile(r'\{([0-9a-fA-F]+)\}')
_SIMPLE_ESC = {'n': '\n', 't': '\t', 'r': '\r', '\\': '\\', '"': '"', "'": "'",
               '\n': '\n', 'a': '\a', 'b': '\b', 'f': '\f', 'v': '\v'}
# The closing quote or the first backslash, whichever comes first: a string
# with no escapes can then be sliced out in one go.
_QUOTE_OR_ESCAPE = {quote: re.compile(re.escape(quote) + r'|\\') for quote in ('"', "'")}


class _P:
    def __init__(self, s):
        self.s, self.i = s, 0

    def fail(self, what):
        line = self.s.count('\n', 0, self.i) + 1
        raise ValueError('%s at line %d: %r' % (what, line, self.s[self.i:self.i + 30]))

    def long_bracket(self):
        """Read [[...]] / [==[...]==] starting at self.i; return the body."""
        m = _LONG_OPEN.match(self.s, self.i)
        close = ']' + m.group(1) + ']'
        start = m.end()
        end = self.s.find(close, start)
        if end < 0:
            self.fail('unclosed long bracket')
        self.i = end + len(close)
        body = self.s[start:end]
        return body[1:] if body.startswith('\n') else body   # Lua drops a leading newline

    def ws(self):
        s = self.s
        self.i = _SPACE.match(s, self.i).end()
        while s.startswith('--', self.i):
            self.i += 2
            if _LONG_OPEN.match(s, self.i):
                self.long_bracket()
            else:
                j = s.find('\n', self.i)
                self.i = len(s) if j < 0 else j
            self.i = _SPACE.match(s, self.i).end()

    def value(self):
        self.ws()
        s = self.s
        if self.i >= len(s):
            self.fail('unexpected end of file')
        c = s[self.i]
        if c == '{':
            return self.table()
        if c in '"\'':
            return self.string()
        if c == '[' and _LONG_OPEN.match(s, self.i):
            return self.long_bracket()
        m = _KEYWORD.match(s, self.i)
        if m:
            self.i = m.end()
            return {'true': True, 'false': False, 'nil': None}[m.group(1)]
        m = _NUMBER.match(s, self.i)
        if not m:
            self.fail('bad token')
        self.i = m.end()
        t = m.group(0)
        if 'x' in t or 'X' in t:
            return int(t, 16)
        if _INT.fullmatch(t):
            return int(t)
        return float(t)

    def string(self):
        s = self.s
        q = s[self.i]
        self.i += 1
        match = _QUOTE_OR_ESCAPE[q].search(s, self.i)
        if match is not None and s[match.start()] == q:
            value = s[self.i:match.start()]
            self.i = match.end()
            return value
        out, raw = [], bytearray()     # raw: bytes from \ddd / \xXX escapes

        def flush():
            if raw:
                try:
                    out.append(raw.decode('utf-8'))
                except UnicodeDecodeError:
                    out.append(raw.decode('latin-1'))
                raw.clear()

        while True:
            if self.i >= len(s):
                self.fail('unclosed string')
            c = s[self.i]
            if c == q:
                break
            if c != '\\':
                flush()
                out.append(c)
                self.i += 1
                continue
            self.i += 1
            c = s[self.i]
            if c.isdigit():
                m = _DEC_ESC.match(s, self.i)
                raw.append(int(m.group(0)) & 0xFF)
                self.i = m.end()
            elif c == 'x' and _HEX_ESC.match(s, self.i + 1):
                raw.append(int(s[self.i + 1:self.i + 3], 16))
                self.i += 3
            elif c == 'u' and _UNI_ESC.match(s, self.i + 1):
                m = _UNI_ESC.match(s, self.i + 1)
                flush()
                out.append(chr(int(m.group(1), 16)))
                self.i = m.end()
            elif c == 'z':                          # skip following whitespace
                self.i += 1
                while self.i < len(s) and s[self.i] in ' \t\r\n':
                    self.i += 1
            else:
                flush()
                out.append(_SIMPLE_ESC.get(c, c))
                self.i += 1
        flush()
        self.i += 1
        return ''.join(out)

    def expect(self, ch):
        self.ws()
        if self.i >= len(self.s) or self.s[self.i] != ch:
            self.fail('expected %r' % ch)
        self.i += 1

    def table(self):
        self.i += 1
        d = {}
        n = 1
        while True:
            self.ws()
            if self.i >= len(self.s):
                self.fail('unclosed table')
            c = self.s[self.i]
            if c == '}':
                self.i += 1
                return d
            # Nearly every line the game writes is ["name"] = or [number] =.
            m = _USUAL_KEY.match(self.s, self.i)
            if m:
                self.i = m.end()
                k = m.group(1)
                d[int(m.group(2)) if k is None else k] = self.value()
                continue
            if c == '[' and not _LONG_OPEN.match(self.s, self.i):
                self.i += 1
                k = self.value()
                self.expect(']')
                self.expect('=')
                d[k] = self.value()
            else:
                m = _NAME_KEY.match(self.s, self.i)
                if m:
                    self.i = m.end()
                    d[m.group(1)] = self.value()
                else:
                    d[n] = self.value()
                    n += 1


def load(text):
    """Return {global_name: value} for every top-level assignment."""
    if text.startswith('﻿'):
        text = text[1:]
    p = _P(text)
    out = {}
    while True:
        p.ws()
        if p.i >= len(text):
            return out
        m = _GLOBAL.match(text, p.i)
        if not m:
            p.fail('expected "name = value"')
        p.i = m.end()
        out[m.group(1)] = p.value()
