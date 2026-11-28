# -*- coding: utf-8 -*-
"""Run every saved DD373 sample through the canonical listing standardizer."""
from __future__ import annotations

import sys
import re
from collections import Counter
from pathlib import Path

DESKTOP_ROOT = Path(__file__).resolve().parents[1]
if str(DESKTOP_ROOT) not in sys.path:
    sys.path.insert(0, str(DESKTOP_ROOT))

import core  # noqa: E402


def main() -> int:
    counts: Counter[str] = Counter()
    empty_reasons: Counter[str] = Counter()
    empty_by_item: Counter[str] = Counter()
    errors: list[tuple[str, str]] = []
    item_count = 0
    row_count = 0

    for slug in core.DB:
        if not (core.SAMPLE_DIR / f"{slug}.json").is_file():
            continue
        item_count += 1
        detail = core.item_detail(slug)
        config = core._config_for(core.DB[slug])
        for raw in core._load_sample(core.DB[slug]):
            row_count += 1
            try:
                row = core._standardize_listing(
                    slug,
                    raw,
                    detail=detail,
                    config=config,
                )
            except Exception as exc:  # Keep auditing after one bad title.
                errors.append((slug, f"{type(exc).__name__}: {exc}"))
                continue
            confidence = row.get("confidence") or "empty"
            counts[confidence] += 1
            if confidence == "empty":
                empty_by_item[slug] += 1
                title = row.get("title") or ""
                if not row.get("identity_confident"):
                    reason = "identity_conflict"
                elif not re.search(r"\d", title):
                    reason = "no_digits"
                elif (
                    len(core._matched_mutex_values(title, config)) > 1
                    or any(word in title for word in ("先到先选", "选1", "打包"))
                ):
                    reason = "multi_offer"
                elif not re.search(
                    r"\d+\s*(?:点|%|％)?\s*[\u4e00-\u9fffA-Za-z]",
                    title,
                ):
                    reason = "non_semantic_numbers"
                else:
                    reason = "unparsed_numeric_fields"
                empty_reasons[reason] += 1

    print(f"items={item_count}")
    print(f"rows={row_count}")
    print(f"schema_version={core.STANDARDIZATION_SCHEMA_VERSION}")
    for key in (
        "trusted", "partial", "conflict", "overflow", "identity_only",
        "empty", "blind", "bundle",
    ):
        print(f"{key}={counts[key]}")
    print(f"errors={len(errors)}")
    for key in (
        "no_digits",
        "non_semantic_numbers",
        "multi_offer",
        "identity_conflict",
        "unparsed_numeric_fields",
    ):
        print(f"empty_{key}={empty_reasons[key]}")
    for slug, message in errors[:20]:
        print(f"ERROR | {slug} | {message}")
    print("empty_by_item_top10")
    for slug, count in empty_by_item.most_common(10):
        print(f"{slug}={count}")
    return 1 if errors else 0


if __name__ == "__main__":
    raise SystemExit(main())
