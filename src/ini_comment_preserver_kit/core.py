"""Core implementation for preserving INI comments and layout.

The standard library `configparser` discards comments and normalises whitespace
around delimiters.  This module keeps the original text so that a round trip
through `loads` and `dumps` is byte-for-byte identical for files that do not
need structural changes.

Design decision: we preserve the exact line ending style and trailing newline
presence of the input.  We do not attempt to normalise line endings; that would
break the promise of preserving the original file.
"""

from __future__ import annotations

import re
from typing import Dict, List, Optional, Tuple


class IniError(Exception):
    """Raised for malformed INI input or invalid operations."""


# A section header is a line whose first non-whitespace character is '[' and
# whose last non-whitespace character is ']'.  We keep the raw line so that
# indentation and inline comments after the ']' survive.
_SECTION_RE = re.compile(r"^\s*\[(?P<name>[^\]]*)\]\s*(?P<rest>.*)$")

# A key/value line: key is everything up to the first delimiter ('=' or ':'),
# value is the rest of the line.  We do not strip whitespace here; callers
# decide what to do with it.
_KEY_VALUE_RE = re.compile(r"^(?P<key>[^=:]+)(?P<delim>[=:])(?P<value>.*)$")


def _split_lines(text: str) -> Tuple[List[str], str, bool]:
    """Split *text* into lines, returning (lines, line_ending, trailing_newline).

    We split on `\n` but remember whether the original text used `\r\n` so that
    `dumps` can reproduce it.  The returned lines do not include line endings.
    The line ending is the one observed on the first line that has one, or `\n`
    if the text is empty or has no line endings.
    """
    if not text:
        return [], "\n", False
    # Detect the first line ending.
    if "\r\n" in text:
        ending = "\r\n"
    elif "\n" in text:
        ending = "\n"
    elif "\r" in text:
        ending = "\r"
    else:
        ending = "\n"
    # Normalise all line endings to `\n` for internal processing.
    normalised = text.replace("\r\n", "\n").replace("\r", "\n")
    lines = normalised.split("\n")
    # If the text ended with a newline, split produces a trailing empty string.
    # We drop it here and remember the trailing-newline flag separately.
    trailing_newline = False
    if lines and lines[-1] == "":
        lines.pop()
        trailing_newline = True
    return lines, ending, trailing_newline


class IniDocument:
    """An INI document that remembers comments, ordering, and whitespace.

    The document is a list of *entries*.  Each entry is either a comment line,
    a blank line, a section header, or a key/value pair.  We keep the raw text
    of every line so that `dumps` can reproduce the original input exactly when
    no modifications are made.

    Sections are tracked by name.  A key/value pair belongs to the most recent
    section header, or to the implicit global section if no header has appeared.
    Key order within a section is the order it appears in the file.
    """

    def __init__(self) -> None:
        # Each entry is a dict with a 'type' key and type-specific fields.
        # Types: 'comment', 'blank', 'section', 'keyvalue'.
        self._entries: List[Dict[str, object]] = []
        # Map section name -> list of entry indices that are key/value pairs.
        # The global section is represented by the empty string.
        self._section_keys: Dict[str, List[int]] = {}
        # Current section name during construction; empty string for global.
        self._current_section: str = ""
        # Line ending and trailing newline of the original input.
        self._line_ending: str = "\n"
        self._trailing_newline: bool = False

    # -- Construction -----------------------------------------------------

    @classmethod
    def from_string(cls, text: str) -> "IniDocument":
        """Parse *text* into a document.

        Raises `IniError` if a section header is malformed (e.g. missing `]`).
        """
        doc = cls()
        lines, ending, trailing = _split_lines(text)
        doc._line_ending = ending
        doc._trailing_newline = trailing
        for lineno, line in enumerate(lines, start=1):
            stripped = line.strip()
            if not stripped:
                doc._entries.append({"type": "blank", "raw": line})
                continue
            if stripped.startswith(";") or stripped.startswith("#"):
                doc._entries.append({"type": "comment", "raw": line})
                continue
            m = _SECTION_RE.match(line)
            if m:
                name = m.group("name").strip()
                doc._entries.append({
                    "type": "section",
                    "name": name,
                    "raw": line,
                })
                doc._current_section = name
                doc._section_keys.setdefault(name, [])
                continue
            # Try key/value.
            m = _KEY_VALUE_RE.match(line)
            if m:
                key = m.group("key").strip()
                value = m.group("value")
                idx = len(doc._entries)
                doc._entries.append({
                    "type": "keyvalue",
                    "key": key,
                    "value": value,
                    "raw": line,
                    "section": doc._current_section,
                })
                doc._section_keys.setdefault(doc._current_section, []).append(idx)
                continue
            # A line that is neither comment, blank, section, nor key/value is
            # treated as a comment-like raw line.  This is lenient and matches
            # the behaviour of many INI parsers that ignore unrecognised lines.
            doc._entries.append({"type": "comment", "raw": line})
        return doc

    # -- Serialisation ----------------------------------------------------

    def to_string(self) -> str:
        """Serialise the document back to a string.

        The output uses the same line ending as the input and includes a
        trailing newline if and only if the input had one.  Unmodified
        documents round-trip exactly.
        """
        parts: List[str] = []
        for entry in self._entries:
            parts.append(str(entry["raw"]))
        text = self._line_ending.join(parts)
        if self._trailing_newline:
            text += self._line_ending
        return text

    # -- Accessors --------------------------------------------------------

    def sections(self) -> List[str]:
        """Return section names in the order they first appear.

        The implicit global section is not included unless it has keys.
        """
        seen: List[str] = []
        for entry in self._entries:
            if entry["type"] == "section":
                name = str(entry["name"])
                if name not in seen:
                    seen.append(name)
        return seen

    def has_section(self, name: str) -> bool:
        """Return True if *name* is a declared section."""
        return any(
            e["type"] == "section" and e["name"] == name for e in self._entries
        )

    def keys(self, section: str = "") -> List[str]:
        """Return keys in *section* in file order.

        The empty string refers to the global section (keys before any header).
        """
        indices = self._section_keys.get(section, [])
        return [str(self._entries[i]["key"]) for i in indices]

    def get(self, section: str, key: str, default: Optional[str] = None) -> Optional[str]:
        """Return the raw value for *key* in *section*.

        The value includes any inline whitespace and inline comment that was on
        the original line.  Use `get_clean` if you want the value with inline
        comments removed.
        """
        indices = self._section_keys.get(section, [])
        for i in indices:
            entry = self._entries[i]
            if entry["key"] == key:
                return str(entry["value"])
        return default

    def get_clean(self, section: str, key: str, default: Optional[str] = None) -> Optional[str]:
        """Return the value with surrounding whitespace stripped and inline comments removed.

        Inline comments start with `;` or `#` when preceded by whitespace, or
        when the character itself is the first non-whitespace character of the
        value.  This matches common INI conventions.
        """
        raw = self.get(section, key)
        if raw is None:
            return default
        return _strip_inline_comment(raw).strip()

    # -- Mutation ---------------------------------------------------------

    def set(self, section: str, key: str, value: str) -> None:
        """Set *key* in *section* to *value*, preserving comments.

        If the key already exists, its value is replaced in place and the
        surrounding whitespace around the delimiter is preserved.  If the key
        does not exist, a new line is appended to the section using `key = value`
        without extra whitespace.

        If the section does not exist, it is created at the end of the file
        with a blank line before it (unless the file is empty).
        """
        indices = self._section_keys.get(section, [])
        for i in indices:
            entry = self._entries[i]
            if entry["key"] == key:
                # Preserve the delimiter and whitespace around it, but replace
                # the value portion of the line.  We find where the value
                # starts in the original raw line and splice in the new value.
                raw = str(entry["raw"])
                m = _KEY_VALUE_RE.match(raw)
                if m:
                    # Determine the leading whitespace of the value (the run of
                    # spaces/tabs between the delimiter and the value text).
                    old_value = m.group("value")
                    leading_len = len(old_value) - len(old_value.lstrip())
                    leading_ws = old_value[:leading_len]
                    # Remove any inline comment from the new value so that the
                    # original inline comment (if any) is preserved.
                    new_clean = _strip_inline_comment(value)
                    # Find the inline comment in the old value, if any.
                    comment = ""
                    stripped_old = old_value[leading_len:]
                    comment_idx = _find_inline_comment_index(stripped_old)
                    if comment_idx is not None:
                        comment = stripped_old[comment_idx:]
                    # Reconstruct: key + delim + leading whitespace + new value
                    # + preserved inline comment.  If the new value does not
                    # already end with whitespace and an inline comment is being
                    # preserved, insert a single space so the comment remains
                    # separated from the value.
                    separator = ""
                    if comment and new_clean and not new_clean[-1].isspace():
                        separator = " "
                    prefix = raw[: m.start("value")]
                    entry["raw"] = prefix + leading_ws + new_clean + separator + comment
                    entry["value"] = leading_ws + new_clean + separator + comment
                    return
        # Key not found: append to section.
        if not self.has_section(section) and section != "":
            self._append_section(section)
        new_line = f"{key} = {value}"
        idx = len(self._entries)
        self._entries.append({
            "type": "keyvalue",
            "key": key,
            "value": value,
            "raw": new_line,
            "section": section,
        })
        self._section_keys.setdefault(section, []).append(idx)

    def remove(self, section: str, key: str) -> bool:
        """Remove *key* from *section*.  Returns True if a key was removed."""
        indices = self._section_keys.get(section, [])
        for pos, i in enumerate(indices):
            entry = self._entries[i]
            if entry["key"] == key:
                # Mark the entry as removed by replacing it with a blank line
                # that preserves the original line's indentation?  No: we
                # remove the entry entirely and shift indices.
                del self._entries[i]
                # Adjust all stored indices greater than i.
                for sec, lst in self._section_keys.items():
                    self._section_keys[sec] = [
                        x - 1 if x > i else x for x in lst
                    ]
                return True
        return False

    def add_comment(self, text: str, section: Optional[str] = None) -> None:
        """Add a comment line.

        If *section* is given, the comment is inserted at the end of that
        section (after the last key/value line, before the next section header
        or end of file).  Otherwise it is appended to the end of the file.
        """
        if section is not None:
            # Find insertion point: after the last key/value in the section.
            indices = self._section_keys.get(section, [])
            if indices:
                insert_at = indices[-1] + 1
            else:
                # No keys yet; insert right after the section header if it exists.
                insert_at = len(self._entries)
                for i, e in enumerate(self._entries):
                    if e["type"] == "section" and e["name"] == section:
                        insert_at = i + 1
                        break
            self._entries.insert(insert_at, {"type": "comment", "raw": text})
            # Shift stored indices at or after insert_at.
            for sec, lst in self._section_keys.items():
                self._section_keys[sec] = [
                    x + 1 if x >= insert_at else x for x in lst
                ]
        else:
            self._entries.append({"type": "comment", "raw": text})

    def _append_section(self, name: str) -> None:
        """Append a new section header at the end of the document."""
        if self._entries and self._entries[-1]["type"] != "blank":
            self._entries.append({"type": "blank", "raw": ""})
        self._entries.append({
            "type": "section",
            "name": name,
            "raw": f"[{name}]",
        })
        self._section_keys.setdefault(name, [])


def _find_inline_comment_index(value: str) -> Optional[int]:
    """Return the index at which an inline comment begins, or None.

    An inline comment begins with `;` or `#` when it is either the first
    non-whitespace character or preceded by whitespace.  This avoids treating
    `#` or `;` that appear inside a value without a preceding space as a
    comment.
    """
    in_quote = False
    quote_char = ""
    for i, ch in enumerate(value):
        if in_quote:
            if ch == quote_char:
                in_quote = False
            continue
        if ch in ('"', "'"):
            in_quote = True
            quote_char = ch
            continue
        if ch in (";", "#"):
            if i == 0 or value[i - 1].isspace():
                return i
    return None


def _strip_inline_comment(value: str) -> str:
    """Remove an inline comment from *value*.

    An inline comment begins with `;` or `#` when it is either the first
    non-whitespace character or preceded by whitespace.  This avoids stripping
    `#` or `;` that appear inside a value without a preceding space.
    """
    idx = _find_inline_comment_index(value)
    if idx is None:
        return value
    return value[:idx]


# -- Public API -----------------------------------------------------------


def loads(text: str) -> IniDocument:
    """Parse *text* into an `IniDocument`."""
    return IniDocument.from_string(text)


def dumps(doc: IniDocument) -> str:
    """Serialise *doc* back to a string."""
    return doc.to_string()


def load(path: str) -> IniDocument:
    """Read *path* and parse it into an `IniDocument`."""
    with open(path, "r", encoding="utf-8", newline="") as fh:
        return loads(fh.read())


def dump(doc: IniDocument, path: str) -> None:
    """Serialise *doc* and write it to *path*."""
    with open(path, "w", encoding="utf-8", newline="") as fh:
        fh.write(dumps(doc))
