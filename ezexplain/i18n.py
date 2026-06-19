"""
Translation loader and lookup — loads JSON files from the ``i18n/`` directory.
"""

from __future__ import annotations

import json
from pathlib import Path

I18N_DIR = Path(__file__).resolve().parent.parent / "i18n"

_translations: dict[str, dict[str, str]] | None = None


def _load_translations() -> dict[str, dict[str, str]]:
    """Load all translation JSON files lazily."""
    global _translations
    if _translations is not None:
        return _translations

    _translations = {}
    for path in sorted(I18N_DIR.glob("*.json")):
        lang = path.stem  # "en", "ru", etc.
        try:
            with path.open(encoding="utf-8") as f:
                _translations[lang] = _flatten(json.load(f))
        except Exception:
            _translations[lang] = {}
    return _translations


def _flatten(d: dict, prefix: str = "") -> dict[str, str]:
    """Flatten nested dict to dot-separated keys like ``start.welcome``."""
    items: dict[str, str] = {}
    for k, v in d.items():
        key = f"{prefix}.{k}" if prefix else k
        if isinstance(v, dict):
            items.update(_flatten(v, key))
        else:
            items[key] = str(v)
    return items


def get_text(key: str, lang: str = "en", **fmt_kwargs: str) -> str:
    """Look up a translation string by dot path.

    Falls back to English if the language or key is missing.
    Supports str.format() via *fmt_kwargs*.
    """
    t = _load_translations()

    for attempt in (lang, "en"):
        val = t.get(attempt, {}).get(key)
        if val is not None:
            if fmt_kwargs:
                try:
                    return val.format(**fmt_kwargs)
                except KeyError:
                    pass
            return val

    return key
