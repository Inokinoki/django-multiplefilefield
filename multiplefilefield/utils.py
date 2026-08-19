"""Helpers for stored multiple-file values."""

from __future__ import annotations

import ast
import json
import re

_U_PREFIX = re.compile(r"\bu(['\"])")


def parse_stored_files(value):
    """Normalize a DB or assigned value to a list of file path strings.

    Accepts:
    - ``None`` / empty → ``[]``
    - a list/tuple of paths or file-like objects
    - JSON arrays (0.2+ storage)
    - the 0.1.x ``str(list)`` CharField format, including Python 2 ``u''`` prefixes
    """
    if value is None or value is False:
        return []
    if isinstance(value, (list, tuple)):
        names = []
        for item in value:
            name = _item_name(item)
            if name:
                names.append(name)
        return names
    if not isinstance(value, str):
        name = _item_name(value)
        return [name] if name else []

    text = value.strip()
    if not text:
        return []

    try:
        parsed = json.loads(text)
    except (json.JSONDecodeError, TypeError, ValueError):
        parsed = None
    else:
        if isinstance(parsed, list):
            return [str(item) for item in parsed if item not in (None, "")]
        if isinstance(parsed, str):
            return [parsed] if parsed else []

    if not (text.startswith("[") and text.endswith("]")):
        return [text]

    inner = text[1:-1].strip()
    if not inner:
        return []

    normalized = _U_PREFIX.sub(r"\1", text)
    try:
        parsed = ast.literal_eval(normalized)
    except (SyntaxError, ValueError):
        parsed = None
    if isinstance(parsed, (list, tuple)):
        return [str(item) for item in parsed if item not in (None, "")]
    if isinstance(parsed, str):
        return [parsed]

    return _split_legacy(text)


def _item_name(item):
    if item is None or item == "":
        return ""
    if isinstance(item, str):
        return item
    name = getattr(item, "name", None)
    if name:
        return str(name)
    return str(item)


def _split_legacy(files):
    """Last-resort parser matching django-multiplefilefield 0.1.x."""
    if files[:1] == "[":
        files = files[1:]
    if files[-1:] == "]":
        files = files[:-1]
    names = []
    for part in files.split(", "):
        token = part.strip()
        if not token:
            continue
        if token.startswith("u'") or token.startswith('u"'):
            token = token[2:]
        if token[:1] in "'\"":
            token = token[1:]
        if token[-1:] in "'\"":
            token = token[:-1]
        if token:
            names.append(token)
    return names
