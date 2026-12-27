"""Values written the way the game writes an addon's saved file, so that the game or luasv can read them back."""


def literal(value):
    """A table, text, number, true, false or nil. Lists are numbered from 1, as Lua does."""
    if isinstance(value, dict):
        return "{\n" + "".join("[%s] = %s,\n" % (literal(key), literal(held)) for key, held in value.items()) + "}"
    if isinstance(value, (list, tuple)):
        return "{\n" + "".join(literal(held) + ",\n" for held in value) + "}"
    if isinstance(value, bool):
        return str(value).lower()
    if isinstance(value, str):
        return '"%s"' % value.replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n").replace("\r", "")
    return "nil" if value is None else repr(value)


def saved(**tables):
    """A whole saved file: each global with its value."""
    return "".join("\n%s = %s\n" % (name, literal(value)) for name, value in tables.items())
