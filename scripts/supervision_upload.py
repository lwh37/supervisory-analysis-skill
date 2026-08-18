#!/usr/bin/env python3
from __future__ import annotations

import argparse
from datetime import datetime
import json
from pathlib import Path
import sys
import time
from typing import Any

from openpyxl import Workbook, load_workbook

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

from providers import FixtureProvider, load_provider
from supervision_engine import InputRecord, analyze_batch, statistics

SKILL_DIR = SCRIPT_DIR.parent
DEFAULT_MAPPING = SKILL_DIR / "references/process_mapping.example.json"


def _parse_datetime(value: Any) -> datetime:
    if isinstance(value, datetime):
        return value
    return datetime.fromisoformat(str(value).strip().replace("/", "-"))


def _record(values: dict[str, Any]) -> InputRecord:
    date_text = str(values["inspection_date"]).strip().replace("/", "-")
    time_text = str(values["inspection_process_time"]).strip()
    if len(time_text.split(":")) == 2:
        time_text += ":00"
    return InputRecord(
        data_id=str(values["data_id"]).strip(),
        scene_id=str(values["scene_id"]).strip(),
        risk_level=str(values["risk_level"]).strip(),
        inspection_cutoff=_parse_datetime(f"{date_text} {time_text}"),
        updated_at=_parse_datetime(values["updated_at"]),
    )


def _batch_records(path: str) -> list[InputRecord]:
    workbook = load_workbook(path, read_only=True, data_only=True)
    sheet = workbook.active
    headers = {str(cell.value).strip(): index for index, cell in enumerate(sheet[1]) if cell.value is not None}
    required = {"等级", "巡检日期", "巡检处理时间", "场景ID", "信息ID", "最后更新时间"}
    missing = required - headers.keys()
    if missing:
        raise ValueError(f"missing columns: {sorted(missing)}")
    records = []
    for row in sheet.iter_rows(min_row=2, values_only=True):
        if all(value is None for value in row):
            continue
        records.append(_record({
            "risk_level": row[headers["等级"]],
            "inspection_date": row[headers["巡检日期"]],
            "inspection_process_time": row[headers["巡检处理时间"]],
            "scene_id": row[headers["场景ID"]],
            "data_id": row[headers["信息ID"]],
            "updated_at": row[headers["最后更新时间"]],
        }))
    workbook.close()
    return records


def _write_excel(path: str, results: list[dict[str, Any]], failures: list[dict[str, Any]]) -> None:
    workbook = Workbook()
    sheet = workbook.active
    sheet.title = "督导结果"
    sheet.append(["data_id", "scene_id", "session_id", "session_category", "final_category", "supervision_path"])
    for data in results:
        if not data["analysis_results"]:
            sheet.append([data["data_id"], data["scene_id"], None, None, data["final_supervision_category"], "无机审日志"])
        for item in data["analysis_results"]:
            sheet.append([data["data_id"], data["scene_id"], item["session_id"], item["supervision"]["category"], data["final_supervision_category"], " -> ".join(item["supervision"]["path"])])
    failure_sheet = workbook.create_sheet("失败明细")
    failure_sheet.append(["input_index", "data_id", "scene_id", "error_type", "reason"])
    for item in failures:
        failure_sheet.append([item.get(key) for key in ("input_index", "data_id", "scene_id", "error_type", "reason")])
    output = Path(path)
    output.parent.mkdir(parents=True, exist_ok=True)
    workbook.save(output)


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser()
    parser.add_argument("mode", choices=("single", "batch"))
    parser.add_argument("--provider")
    parser.add_argument("--fixture")
    parser.add_argument("--mapping", default=str(DEFAULT_MAPPING))
    parser.add_argument("--output", required=True)
    parser.add_argument("--input")
    parser.add_argument("--data-id")
    parser.add_argument("--scene-id")
    parser.add_argument("--risk-level")
    parser.add_argument("--inspection-date")
    parser.add_argument("--inspection-process-time")
    parser.add_argument("--updated-at")
    return parser


def main(argv: list[str] | None = None) -> int:
    started = time.perf_counter()
    args = _parser().parse_args(argv)
    try:
        if bool(args.provider) == bool(args.fixture):
            raise ValueError("provide exactly one of --provider or --fixture")
        provider = load_provider(args.provider) if args.provider else FixtureProvider(args.fixture)
        mapping = json.loads(Path(args.mapping).read_text(encoding="utf-8"))
        if args.mode == "batch":
            if not args.input:
                raise ValueError("batch mode requires --input")
            records = _batch_records(args.input)
        else:
            names = ("data_id", "scene_id", "risk_level", "inspection_date", "inspection_process_time", "updated_at")
            missing = [name for name in names if not getattr(args, name)]
            if missing:
                raise ValueError(f"missing single parameters: {missing}")
            records = [_record({name: getattr(args, name) for name in names})]
        results, failures = analyze_batch(records, provider, mapping, workers=4)
        _write_excel(args.output, results, failures)
        payload = {
            "ok": True,
            "analysis_status": "partial_failure" if failures else "success",
            "result_rows": len(results),
            "failure_rows": len(failures),
            "statistics": statistics(results, failures),
            "examples": [{"data_id": item["data_id"], "scene_id": item["scene_id"], "final_supervision_category": item["final_supervision_category"]} for item in results[:3]],
            "failure_summary": {"examples": failures[:3]},
            "timings_seconds": {"total": round(time.perf_counter() - started, 3)},
            "local_path": str(Path(args.output).resolve()),
        }
        print(json.dumps(payload, ensure_ascii=False))
        return 1 if failures else 0
    except Exception as exc:
        print(json.dumps({"ok": False, "error": str(exc), "timings_seconds": {"total": round(time.perf_counter() - started, 3)}}, ensure_ascii=False))
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
