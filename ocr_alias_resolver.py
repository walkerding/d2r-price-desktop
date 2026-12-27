"""Shared alias normalization and matching for OCR item identity."""
from __future__ import annotations

import json
import re
import sys
import unicodedata
from dataclasses import dataclass
from difflib import SequenceMatcher
from pathlib import Path


ROOT = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))
FAMILY_PATH = ROOT / "data" / "ocr_item_family_aliases_v1.json"
SPACE_AND_PUNCT = re.compile(
    r"[\s·・,，。:：;；()（）\[\]【】<>《》'\"`★☆/]+"
)
GRADE_SUFFIX = re.compile(
    r"(?:普通|扩展|精英|普通级|扩展级|精英级|[普扩精])$"
)


def normalize(text: str) -> str:
    value = unicodedata.normalize("NFKC", text or "")
    return SPACE_AND_PUNCT.sub("", value).casefold().replace("裏", "裹")


@dataclass(frozen=True)
class AliasMatch:
    score: float
    alias: str
    mode: str


def _load_families() -> tuple[dict, ...]:
    payload = json.loads(FAMILY_PATH.read_text(encoding="utf-8"))
    return tuple(payload.get("families") or ())


FAMILIES = _load_families()
FAMILY_BY_EXACT_ALIAS = {
    normalize(alias): row
    for row in FAMILIES
    for alias in row.get("aliases") or ()
}
EMBEDDABLE_FAMILIES = tuple(
    row
    for row in FAMILIES
    if row.get("id") != "charm_generic"
)


def canonical_family(text: str) -> str:
    key = GRADE_SUFFIX.sub("", normalize(text))
    if not key:
        return ""
    exact = FAMILY_BY_EXACT_ALIAS.get(key)
    if exact is not None:
        return exact.get("canonical") or ""
    candidates = []
    for row in EMBEDDABLE_FAMILIES:
        for alias in row.get("aliases") or ():
            alias_key = normalize(alias)
            if len(alias_key) >= 2 and alias_key in key:
                candidates.append((
                    len(alias_key),
                    -len(key),
                    row.get("canonical") or "",
                ))
    return max(candidates)[2] if candidates else ""


def best_alias_match(
    text: str,
    aliases: tuple[str, ...] | list[str],
) -> AliasMatch:
    """Prefer exact and embedded aliases before OCR-tolerant similarity."""
    text_key = normalize(text)
    if not text_key:
        return AliasMatch(0.0, "", "none")

    best = AliasMatch(0.0, "", "none")
    for alias in aliases:
        alias_key = normalize(alias)
        if not alias_key:
            continue
        if text_key == alias_key:
            return AliasMatch(1.0, alias, "exact")

        score = 0.0
        mode = "none"
        if alias_key in text_key and len(alias_key) >= 2 and not (
            alias_key.isascii() and len(alias_key) < 4
        ):
            ratio = min(1.0, len(alias_key) / max(1, len(text_key)))
            score = 0.94 + 0.04 * ratio
            mode = "embedded"
        else:
            similarity = SequenceMatcher(
                None,
                text_key,
                alias_key,
            ).ratio()
            if (
                min(len(text_key), len(alias_key)) >= 4
                and abs(len(text_key) - len(alias_key)) <= 1
                and similarity >= 0.78
            ):
                similarity = max(similarity, 0.9)
            if len(alias_key) < max(2, len(text_key) - 1):
                similarity *= 0.82
            if similarity > 0:
                score = similarity
                mode = "fuzzy"

        if score > best.score:
            best = AliasMatch(score, alias, mode)
    return best


def expanded_aliases(
    values,
    *,
    variants: tuple[tuple[str, str], ...] = (),
) -> tuple[str, ...]:
    aliases = list(values)
    for value in tuple(aliases):
        for source, target in variants:
            if source in value:
                aliases.append(value.replace(source, target))
    return tuple(dict.fromkeys(
        str(value).strip()
        for value in aliases
        if isinstance(value, str) and value.strip()
    ))
