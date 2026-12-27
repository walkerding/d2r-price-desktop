"""Repeatable, offline comprehensive acceptance (developer tool; see docs)."""
from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor
import json
import os
from pathlib import Path
import re
import socket
import subprocess
import sys
import tempfile
import time
from xml.etree import ElementTree

ROOT = Path(__file__).resolve().parent

class OfflineGuard:
    """Keep accidental real network requests out of acceptance tests."""
    def pytest_configure(self, config):
        connect, connect_ex = socket.socket.connect, socket.socket.connect_ex

        def no_network(sock, address):
            if sock.family in (socket.AF_INET, socket.AF_INET6):
                raise RuntimeError("offline acceptance: network disabled")
            return connect(sock, address)

        def no_network_ex(sock, address):
            if sock.family in (socket.AF_INET, socket.AF_INET6):
                raise RuntimeError("offline acceptance: network disabled")
            return connect_ex(sock, address)

        socket.socket.connect, socket.socket.connect_ex = no_network, no_network_ex
        from PySide6.QtWidgets import QMessageBox

        def dismiss(*args, **kwargs):
            print("OFFSCREEN_DIALOG", args[1:3])
            return QMessageBox.StandardButton.Ok

        def refuse(*args, **kwargs):
            print("OFFSCREEN_QUESTION", args[1:3])
            return QMessageBox.StandardButton.No

        for name in ("information", "warning", "critical"):
            setattr(QMessageBox, name, staticmethod(dismiss))
        QMessageBox.question = staticmethod(refuse)

def child(args):
    import pytest
    return int(pytest.main(args, plugins=[OfflineGuard()]))

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--report-dir", type=Path, default=ROOT / "runtime" / "verification-027")
    parser.add_argument("--workers", type=int, default=2)
    parser.add_argument("--all", action="store_true", help="also attempt missing archive-dependent tests, preserving failures")
    parser.add_argument("--only", nargs="+", help="optional explicit test file names for a targeted developer check")
    opt = parser.parse_args()
    if not 1 <= opt.workers <= 8:
        parser.error("--workers must be 1 through 8")
    try:
        import pytest
    except ImportError:
        parser.error("install requirements-build.txt in the developer Python environment first")
    out = opt.report_dir.resolve()
    out.mkdir(parents=True, exist_ok=True)
    manifest = json.loads((ROOT / "archive_test_dependencies.json").read_text(encoding="utf-8"))
    files = sorted(ROOT.glob("test_*.py"), key=lambda p: (p.name != "test_ui.py", p.name))
    if opt.only:
        selected = set(opt.only)
        if selected - {p.name for p in files}:
            parser.error("unknown --only test file")
        files = [p for p in files if p.name in selected]
    exclusions = {test: [p for p in paths if not (ROOT / p).is_file()]
                  for test, paths in manifest.items()
                  if test.split("::", 1)[0] in {f.name for f in files}}
    exclusions = {k:v for k,v in exclusions.items() if v} if not opt.all else {}
    (out / "archive-exclusions.json").write_text(json.dumps(exclusions, ensure_ascii=False, indent=2), encoding="utf-8")
    env0 = os.environ.copy()
    env0.update(QT_QPA_PLATFORM="offscreen", D2R_PRICE_DISABLE_STARTUP_VERIFY="1",
                PYTHONDONTWRITEBYTECODE="1")
    env0.pop("D2R_LEGACY_TESTS", None)
    with tempfile.TemporaryDirectory(prefix="d2r-verify-") as tmp:
        def run(file):
            env = env0.copy()
            env["D2R_PRICE_USER_DATA"] = str(Path(tmp) / file.stem)
            env["D2R_PRICE_SAMPLES"] = str(Path(tmp) / "empty")
            xml, log = out / (file.stem + ".xml"), out / (file.stem + ".log")
            if xml.exists():
                xml.unlink()
            args = [sys.executable, str(Path(__file__).resolve()), "--child", "-q",
                    "-p", "no:cacheprovider", "--junitxml=" + str(xml), file.name]
            for test in exclusions:
                if test.startswith(file.name + "::"):
                    args.extend(("--deselect", test))
            start = time.monotonic()
            with log.open("w", encoding="utf-8") as stream:
                try:
                    rc = subprocess.run(args, cwd=ROOT, env=env, stdout=stream,
                                        stderr=subprocess.STDOUT, timeout=240 if file.name == "test_ui.py" else 120).returncode
                except subprocess.TimeoutExpired:
                    rc = 124
            summary = dict(file=file.name, returncode=rc, seconds=round(time.monotonic()-start, 1))
            if xml.exists():
                for case in ElementTree.parse(xml).iter("testcase"):
                    status = next((k for k in ("failure", "error", "skipped") if case.find(k) is not None), "passed")
                    summary[status] = summary.get(status, 0) + 1
            counts = re.findall(r"(\d+) subtests? passed", log.read_text(encoding="utf-8", errors="replace"))
            summary["subtests_passed"] = int(counts[-1]) if counts else 0
            print(json.dumps(summary, ensure_ascii=False), flush=True)
            return summary
        with ThreadPoolExecutor(max_workers=opt.workers) as executor:
            results = list(executor.map(run, files))
    totals = {k:sum(r.get(k,0) for r in results) for k in ("passed","failure","error","skipped","subtests_passed")}
    completed = all(r["returncode"] == 0 for r in results)
    report = {"version":"0.2.7", "selected_files":len(files), "totals":totals,
              "excluded_archive_tests":len(exclusions), "results":results, "all_selected_passed":completed,
              "scope":"offline; existing archive opt-in tests stay disabled; no Windows/live acceptance claim"}
    (out / "summary.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({k:v for k,v in report.items() if k!="results"},ensure_ascii=False), flush=True)
    return 0 if completed else 1

if __name__ == "__main__":
    raise SystemExit(child(sys.argv[2:]) if sys.argv[1:2] == ["--child"] else main())
