# -*- coding: utf-8 -*-
"""Probe live DD373 coverage for representative unsampled items."""
from __future__ import annotations

import argparse
import json
import sys
import time
from datetime import datetime
from pathlib import Path

DESKTOP_ROOT = Path(__file__).resolve().parents[1]
if str(DESKTOP_ROOT) not in sys.path:
    sys.path.insert(0, str(DESKTOP_ROOT))

import core  # noqa: E402

DEFAULT_SLUGS = (
    "the-meat-scraper",
    "twitchthroe",
    "coif-of-glory",
    "stormguild",
    "verdungos-hearty-cord",
    "gravepalm",
    "treads-of-cthon",
    "gheeds-fortune",
    "renewed-flame-rift",
    "rainbow-facet",
    "cerebus-bite",
    "alma-negra",
)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--limit", type=int, default=len(DEFAULT_SLUGS))
    parser.add_argument("--offset", type=int, default=0)
    parser.add_argument("--delay", type=float, default=1.2)
    parser.add_argument("--keywords", type=int, default=2)
    parser.add_argument("--all-unsampled", action="store_true")
    parser.add_argument("--slug", action="append", default=[])
    parser.add_argument("--force", action="store_true")
    parser.add_argument(
        "--state-file",
        default=str(DESKTOP_ROOT / "runtime" / "live-coverage.json"),
    )
    args = parser.parse_args()

    runtime = DESKTOP_ROOT / "runtime"
    state_path = Path(args.state_file)
    try:
        state = json.loads(state_path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        state = {}
    if not isinstance(state, dict):
        state = {}

    if args.slug:
        candidates = list(dict.fromkeys(args.slug))
    elif args.all_unsampled:
        candidates = [
            row["slug"] for row in core.ITEMS
            if not row["has_samples"]
        ]
    else:
        candidates = list(DEFAULT_SLUGS)
    if not args.force:
        candidates = [
            slug for slug in candidates
            if slug not in state
        ]
    cookie_header = core.load_cookie_header(runtime)
    realms = core.realms()
    realm = next((row for row in realms if row.get("is_default")), realms[0])
    checked = 0
    failed = 0
    verification_required = False

    start = max(0, args.offset)
    stop = start + max(0, args.limit)
    for slug in candidates[start:stop]:
        if checked:
            time.sleep(max(0.0, args.delay))
        checked += 1
        try:
            result = core.run_query(
                slug,
                core.QuerySettings(
                    source="live",
                    max_pages=1,
                    keyword_limit=max(1, args.keywords),
                    season=realm["season"],
                    mode=realm["mode"],
                    version=realm["version"],
                    cookie_header=cookie_header,
                ),
            )
        except Exception as exc:  # noqa: BLE001 - diagnostic report
            print(f"{slug} | ERROR | {type(exc).__name__}: {exc}")
            failed += 1
            state[slug] = {
                "checked_at": datetime.now().isoformat(timespec="seconds"),
                "status": "error",
                "error": f"{type(exc).__name__}: {exc}",
            }
            continue

        groups = {key: len(rows) for key, rows in result["groups"].items()}
        print(
            f"{slug} | pool={result['pool_size']} | "
            f"errors={len(result['fetch_errors'])} | groups={groups}"
        )
        for message in result["fetch_errors"]:
            print(f"  {message}")
        state[slug] = {
            "checked_at": datetime.now().isoformat(timespec="seconds"),
            "status": (
                "verification_required"
                if result["verification_required"]
                else "error"
                if result["fetch_errors"]
                else "ok"
            ),
            "pool_size": result["pool_size"],
            "groups": groups,
            "errors": list(result["fetch_errors"]),
        }
        if result["verification_required"]:
            verification_required = True
            failed += 1
            break
        if result["fetch_errors"]:
            failed += 1

    state_path.parent.mkdir(parents=True, exist_ok=True)
    temporary = state_path.with_suffix(".tmp")
    temporary.write_text(
        json.dumps(state, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    temporary.replace(state_path)
    print(f"checked={checked}")
    print(f"failed={failed}")
    print(f"verification_required={verification_required}")
    print(f"state_file={state_path}")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
