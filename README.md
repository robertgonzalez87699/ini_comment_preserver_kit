# ini_comment_preserver_kit

Reads and writes INI files while preserving comments, key ordering, and inline whitespace that `configparser` discards.

```python
from ini_comment_preserver_kit import loads, dumps

text = """\
; database settings
[db]
host = localhost ; the host
port = 5432
"""

doc = loads(text)
assert doc.get("db", "host") == " localhost ; the host"
assert doc.get_clean("db", "host") == "localhost"

doc.set("db", "port", "6432")
print(dumps(doc))
```

Output:

```ini
; database settings
[db]
host = localhost ; the host
port = 6432
```

## Why this exists

The standard library `configparser` is excellent for reading configuration, but it throws away comments and normalises whitespace around delimiters.  Tools that edit INI files in place (installers, migration scripts, editors) often need to leave the rest of the file untouched.  This library keeps the raw text of every line so that an unmodified document round-trips byte-for-byte, including line endings and the presence or absence of a trailing newline.

The trade-off is that the document is a thin wrapper over lines rather than a fully parsed mapping.  Mutating a value replaces only the value portion of the original line, so surrounding whitespace and inline comments survive.  Adding a new key appends a plain `key = value` line; it does not try to guess an indentation style.  That keeps the behaviour predictable.

## Awkward edge

Inline comments are only recognised when `;` or `#` is the first non-whitespace character of the value or is preceded by whitespace.  A value like `url = http://example.org/#fragment` keeps its `#fragment` because the `#` is not preceded by whitespace.  If you need to strip a comment that does not follow that convention, use `get` and process the raw value yourself.

## API

- `loads(text) -> IniDocument`
- `dumps(doc) -> str`
- `load(path) -> IniDocument`
- `dump(doc, path) -> None`
- `IniDocument.sections() -> list[str]`
- `IniDocument.has_section(name) -> bool`
- `IniDocument.keys(section="") -> list[str]`
- `IniDocument.get(section, key, default=None) -> str | None`
- `IniDocument.get_clean(section, key, default=None) -> str | None`
- `IniDocument.set(section, key, value) -> None`
- `IniDocument.remove(section, key) -> bool`
- `IniDocument.add_comment(text, section=None) -> None`

The empty string `""` names the implicit global section that holds keys appearing before any `[section]` header.
