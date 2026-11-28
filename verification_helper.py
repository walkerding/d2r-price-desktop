# -*- coding: utf-8 -*-
"""Maintain a user-verified DD373 browser session through Microsoft Edge."""
from __future__ import annotations

import argparse
import json
import os
import sqlite3
import subprocess
import time
from pathlib import Path

import psutil

from edge_cookies import read_edge_cookies

EDGE_CANDIDATES = (
    Path(os.environ.get("PROGRAMFILES(X86)", "")) / "Microsoft/Edge/Application/msedge.exe",
    Path(os.environ.get("PROGRAMFILES", "")) / "Microsoft/Edge/Application/msedge.exe",
    Path(os.environ.get("LOCALAPPDATA", "")) / "Microsoft/Edge/Application/msedge.exe",
)


def log(path: Path, message: str) -> None:
    with path.open("a", encoding="utf-8") as handle:
        handle.write(message.rstrip() + "\n")


def save_cookies(profile_dir: Path, output: Path) -> int:
    cookies = read_edge_cookies(profile_dir)
    if not cookies:
        return 0
    header = "; ".join(
        f"{cookie.name}={cookie.value}" for cookie in cookies
    )
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(header, encoding="utf-8")
    (output.parent / "dd373-session-normal.json").write_text(
        json.dumps(
            [
                {
                    "name": cookie.name,
                    "value": cookie.value,
                    "domain": cookie.domain,
                    "path": cookie.path,
                    "httpOnly": cookie.http_only,
                    "secure": cookie.secure,
                }
                for cookie in cookies
            ],
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )
    return len(cookies)


def find_edge() -> Path:
    for candidate in EDGE_CANDIDATES:
        if candidate.is_file():
            return candidate
    raise FileNotFoundError("找不到 Microsoft Edge")


def close_profile_edge(profile_dir: Path) -> None:
    """Close only Edge processes that use this application's profile."""
    profile = str(profile_dir).casefold()
    for process in psutil.process_iter(["name", "cmdline"]):
        if (process.info.get("name") or "").casefold() != "msedge.exe":
            continue
        command_line = " ".join(process.info.get("cmdline") or ())
        if profile not in command_line.casefold():
            continue
        try:
            process.kill()
        except (psutil.NoSuchProcess, psutil.AccessDenied):
            pass


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--profile-dir", required=True)
    parser.add_argument("--output", required=True)
    parser.add_argument("--url", required=True)
    args = parser.parse_args()

    profile_dir = Path(args.profile_dir).resolve()
    output = Path(args.output).resolve()
    profile_dir.mkdir(parents=True, exist_ok=True)
    log_file = output.parent / "verification-helper.log"
    log(log_file, "starting regular Edge verification session")
    marker = output.parent / "verification.done"

    process: subprocess.Popen | None = None
    try:
        if marker.exists():
            marker.unlink()
        edge = find_edge()
        process = subprocess.Popen(
            [
                str(edge),
                f"--user-data-dir={profile_dir}",
                "--no-first-run",
                "--no-default-browser-check",
                "--start-maximized",
                args.url,
            ],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        print("READY", flush=True)

        while not marker.exists():
            time.sleep(0.5)

        log(log_file, "completion requested; closing verification Edge")
        close_profile_edge(profile_dir)
        cookie_count = 0
        last_error: Exception | None = None
        log(
            log_file,
            "waiting for Edge to release the cookie database",
        )
        for _attempt in range(240):
            read_succeeded = False
            try:
                cookie_count = save_cookies(profile_dir, output)
                read_succeeded = True
                if cookie_count:
                    break
            except (
                OSError,
                sqlite3.Error,
                ValueError,
                KeyError,
                json.JSONDecodeError,
            ) as exc:
                last_error = exc
            if read_succeeded:
                break
            time.sleep(0.5)
        log(log_file, f"exported cookies={cookie_count}")
        if not cookie_count and last_error is not None:
            log(
                log_file,
                f"last cookie read error: "
                f"{type(last_error).__name__}: {last_error}",
            )
        return 0 if cookie_count else 2
    except Exception as exc:  # noqa: BLE001 - written for diagnostics
        log(log_file, f"failed: {type(exc).__name__}: {exc}")
        return 4


if __name__ == "__main__":
    raise SystemExit(main())
