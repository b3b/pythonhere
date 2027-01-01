"""Named icons for Kivy labels and buttons."""

from functools import cache
from pathlib import Path

__all__ = ["icon", "glyph", "font", "names"]

_FONTS = {"material": ("MaterialIcons", "MaterialIcons-Regular")}
_ROOT = Path(__file__).resolve().parent / "fonts"


def _collection(collection):
    try:
        return _FONTS[collection]
    except KeyError:
        raise KeyError(f"Unknown icon collection {collection!r}") from None


@cache
def _mapping(collection):
    _, stem = _collection(collection)
    path = _ROOT / collection / f"{stem}.codepoints"
    with path.open(encoding="utf-8") as lines:
        return {name: chr(int(code, 16)) for name, code in map(str.split, lines)}


def names(collection):
    """Return sorted upstream icon names for a collection."""
    return sorted(_mapping(collection))


def glyph(identifier):
    """Return the Unicode character for a collection:name identifier."""
    collection, _, name = identifier.partition(":")
    if not collection or not name or ":" in name:
        raise ValueError(f"Expected 'collection:name', got {identifier!r}")
    mapping = _mapping(collection)
    try:
        return mapping[name]
    except KeyError:
        raise KeyError(f"Unknown icon {identifier!r}") from None


@cache
def font(collection):
    """Register a collection with Kivy and return its font alias."""
    alias, stem = _collection(collection)
    from kivy.core.text import LabelBase

    LabelBase.register(name=alias, fn_regular=str(_ROOT / collection / f"{stem}.ttf"))
    return alias


def icon(identifier):
    """Return Kivy markup for a collection:name identifier."""
    character = glyph(identifier)
    collection = identifier.partition(":")[0]
    return f"[font={font(collection)}]{character}[/font]"
