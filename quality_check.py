"""Run explicit synthetic cases or replay a user-selected unique-item report offline."""
import json
import sys
from pathlib import Path
from unittest.mock import patch

import core
from app_paths import APP_VERSION, PROJECT_ROOT

CASES = PROJECT_ROOT / "tests/fixtures/query_cases.json"
REPORT = PROJECT_ROOT / "runtime/query-check.json"
FIELDS = ("values", "mutex_values", "derived", "overflow", "conflicts",
          "missing_fields", "group", "confidence", "reason", "comparison",
          "sale_scope", "identity_confident", "jewel", "final_values")


def projection(row):
    return {key: row[key] for key in FIELDS if key in row}


def check_case(case):
    query = core.QuerySettings(source="sample", ranges=case["ranges"])
    with patch.object(core, "_load_sample", return_value=[{"title": case["title"], "price": "1"}]):
        result = core.run_query(case["slug"], query)
    row, = [r for group in result["groups"].values() for r in group]
    passed = row["group"] == case["group"] and all(
        row["values"].get(k) == v for k, v in case.get("values", {}).items())
    return {"id": case["id"], "passed": passed, "expected_group": case["group"],
            "expected_values": case.get("values", {}), "actual": projection(row)}


def replay_report(path):
    data = json.loads(path.read_text(encoding="utf-8"))
    title = (data.get("listing") or {}).get("title")
    slug = data.get("slug")
    if data.get("schema") != 1 or slug not in core.DB or not title:
        raise ValueError("仅支持含所选暗金挂单的诊断报告")
    filters = data["query"]
    query = core.QuerySettings(source="sample", ranges=filters.get("ranges"),
                               states=filters.get("states"), mutex=tuple(filters.get("mutex") or ()))
    with patch.object(core, "_load_sample", return_value=[{"title": title, "price": "1"}]):
        result = core.run_query(slug, query)
    row, = [r for group in result["groups"].values() for r in group]
    return {"prior_group": data["group"], "actual": projection(row)}


def main():
    report = {"version": APP_VERSION}
    failures = []
    if len(sys.argv) > 1:
        report["replay"] = replay_report(Path(sys.argv[1]))
    else:
        cases = [check_case(c) for c in json.loads(CASES.read_text(encoding="utf-8"))]
        failures = [c["id"] for c in cases if not c["passed"]]
        report["cases"] = cases
        print("专项检查", len(cases), "未满足预期", failures)
    REPORT.parent.mkdir(exist_ok=True)
    REPORT.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print("本地报告", REPORT)
    return int(bool(failures))


if __name__ == "__main__":
    sys.exit(main())
