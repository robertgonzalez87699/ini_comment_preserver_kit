"""Public interface for ini_comment_preserver_kit.

This package reads and writes INI files while preserving comments, key ordering,
and inline whitespace that configparser discards.  The main entry points are
`loads` and `dumps`; a convenience `load`/`dump` pair is also provided.
"""

from .core import IniDocument, IniError, load, loads, dump, dumps

__all__ = ["IniDocument", "IniError", "load", "loads", "dump", "dumps"]
