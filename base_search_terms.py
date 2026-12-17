"""Shared live-search term expansion for white bases."""
from __future__ import annotations

import re
import unicodedata


PUNCTUATION = re.compile(r"[\s·・,，。:：;；()（）\[\]【】<>《》'\"`★☆/]+")
IGNORED_MARKERS = ("关联", "可换", "也可", "或者", "参考")


def _normalize(term: str) -> str:
    value = unicodedata.normalize("NFKC", term or "").strip()
    value = PUNCTUATION.sub("", value)
    return value


def _usable(term: str) -> bool:
    if not term or len(term) < 2 or len(term) > 16:
        return False
    # DD373's Chinese market data is much more reliable than item-data
    # English labels, which frequently return zero.
    if term.isascii():
        return False
    return not any(marker in term for marker in IGNORED_MARKERS)


def terms_for_base(
    base: dict,
    *extra_terms,
) -> tuple[str, ...]:
    ordered = (
        base.get("name") or "",
        *extra_terms,
        *(base.get("aliases") or ()),
        base.get("legacy_name") or "",
        base.get("name_tw") or "",
    )
    result = []
    for value in ordered:
        term = _normalize(value)
        if _usable(term) and term not in result:
            result.append(term)
    return tuple(result)


def terms_for_bases(
    bases,
    extras_by_code: dict[str, tuple[str, ...]] | None = None,
) -> tuple[str, ...]:
    extras_by_code = extras_by_code or {}
    result = []
    for base in bases:
        code = str(base.get("code") or "")
        for term in terms_for_base(
            base,
            *extras_by_code.get(code, ()),
        ):
            if term not in result:
                result.append(term)
    return tuple(result)
