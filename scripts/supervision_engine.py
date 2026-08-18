from __future__ import annotations

from collections import Counter
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass
from datetime import datetime
from typing import Any, Iterable

from providers import ReviewProvider


@dataclass(frozen=True)
class InputRecord:
    data_id: str
    scene_id: str
    risk_level: str
    inspection_cutoff: datetime
    updated_at: datetime


PRIORITY = {
    "策略误判": 0,
    "人工漏判": 1,
    "人工已处理": 1,
    "更新后无人审日志": 1,
    "人审结果异常": 1,
    "漏召": 2,
    "更新后无机审日志": 2,
    "无任何命中日志": 3,
    "无日志": 4,
}


def parse_time(value: Any) -> datetime:
    text = str(value or "").strip().replace("/", "-")
    if text.isdigit():
        return datetime.fromtimestamp(int(text) / (1000 if len(text) >= 13 else 1))
    return datetime.fromisoformat(text)


def _texts(value: Any) -> list[str]:
    items = value if isinstance(value, list) else [value]
    result = []
    for item in items:
        text = item.get("fieldText") if isinstance(item, dict) else item
        if text is not None and str(text).strip():
            result.append(str(text).strip())
    return list(dict.fromkeys(result))


def _aliases(value: Any) -> list[str]:
    return [text.split("-", 1)[0].strip() for text in _texts(value)]


def _strategy_ids(value: Any) -> list[str]:
    return list(dict.fromkeys(text.split("#", 1)[0].strip() for text in _texts(value) if "#" in text))


def _manual_result(record: InputRecord, machine: dict[str, Any], manual: dict[str, Any]) -> dict[str, Any]:
    session_id = str(machine.get("sessionId") or "")
    path = ["存在机审日志", "存在处理方式", "策略风险类型一致", "机审处理方式包含推人审", "存在人审日志"]
    round_value = int(manual.get("checkround", 0))
    if round_value < 0:
        category = "人审结果异常"
        path.append("审核轮次<0")
    elif str(manual.get("checktype")) != record.risk_level:
        category = "人审结果异常"
        path.append("人审风险类型不一致")
    elif str(manual.get("checkresult")) == "1":
        category = "人工漏判"
        path.append("人审结果为通过")
    elif str(manual.get("checkresult")) == "2":
        earlier = parse_time(manual.get("inserttime")) < record.updated_at
        category = "更新后无人审日志" if earlier else "人工已处理"
        path.append("人审日志早于更新时间" if earlier else "人审日志晚于或等于更新时间")
    else:
        category = "人审结果异常"
        path.append("人审结果不是1或2")
    return {
        "session_id": session_id,
        "machine_review": machine,
        "manual_review": manual,
        "supervision": {"category": category, "path": path + [f"归类为{category}"]},
    }


def analyze(record: InputRecord, provider: ReviewProvider, mapping: dict[str, Any]) -> dict[str, Any]:
    end_date = record.inspection_cutoff.date().isoformat()
    machines = [
        item for item in provider.machine_logs(record.scene_id, record.data_id, end_date)
        if parse_time(item.get("dateTime")) <= record.inspection_cutoff
    ]
    if not machines:
        return _data_result(record, [])
    manuals = [
        item for item in provider.manual_logs(record.scene_id, record.data_id, end_date)
        if parse_time(item.get("inserttime")) <= record.inspection_cutoff
    ]
    manual_by_session: dict[str, list[dict[str, Any]]] = {}
    for item in manuals:
        manual_by_session.setdefault(str(item.get("sessionid") or ""), []).append(item)

    scene_mapping = mapping.get(record.scene_id, {})
    pass_aliases = set(scene_mapping.get("pass_aliases", []))
    manual_aliases = set(scene_mapping.get("manual_aliases", []))
    results = []
    for machine in machines:
        session_id = str(machine.get("sessionId") or "")
        processes = _aliases(machine.get("processHit"))
        exempt = _aliases(machine.get("exemptProcess"))
        if not processes and not exempt:
            results.append(_simple(session_id, machine, "无任何命中日志", ["存在机审日志", "不存在处理方式"]))
            continue
        strategy_ids = _strategy_ids(machine.get("strategyHit"))
        risk_types = [provider.strategy_risk_type(record.scene_id, item) for item in strategy_ids]
        consistent = any(value == record.risk_level for value in risk_types)
        if processes and not consistent:
            later = parse_time(machine.get("dateTime")) > record.updated_at
            category = "漏召" if later else "更新后无机审日志"
            results.append(_simple(session_id, machine, category, ["存在机审日志", "存在处理方式", "策略风险类型不一致"]))
            continue
        if processes and any(alias in manual_aliases for alias in processes):
            session_manuals = manual_by_session.get(session_id, [])
            if not session_manuals:
                results.append(_simple(session_id, machine, "人审结果异常", ["存在机审日志", "存在处理方式", "策略风险类型一致", "机审处理方式包含推人审", "无人审记录"]))
            else:
                results.extend(_manual_result(record, machine, item) for item in session_manuals)
            continue
        if processes and processes and all(alias in pass_aliases for alias in processes):
            results.append(_simple(session_id, machine, "策略误判", ["存在机审日志", "存在处理方式", "策略风险类型一致", "机审处理方式均为通过"]))
            continue
        results.append(_simple(session_id, machine, "人审结果异常", ["存在机审日志", "存在处理方式", "处理方式未配置映射"]))
    return _data_result(record, results)


def _simple(session_id: str, machine: dict[str, Any], category: str, path: list[str]) -> dict[str, Any]:
    return {"session_id": session_id, "machine_review": machine, "manual_review": None, "supervision": {"category": category, "path": path + [f"归类为{category}"]}}


def _data_result(record: InputRecord, results: list[dict[str, Any]]) -> dict[str, Any]:
    categories = [item["supervision"]["category"] for item in results] or ["无日志"]
    best = min(PRIORITY.get(item, 99) for item in categories)
    final = "|".join(dict.fromkeys(item for item in categories if PRIORITY.get(item, 99) == best))
    return {"data_id": record.data_id, "scene_id": record.scene_id, "analysis_results": results, "final_supervision_category": final}


def analyze_batch(records: Iterable[InputRecord], provider: ReviewProvider, mapping: dict[str, Any], workers: int = 4) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    records = list(records)
    results: list[tuple[int, dict[str, Any]]] = []
    failures: list[dict[str, Any]] = []
    with ThreadPoolExecutor(max_workers=workers) as pool:
        futures = {pool.submit(analyze, item, provider, mapping): index for index, item in enumerate(records)}
        for future in as_completed(futures):
            index = futures[future]
            try:
                results.append((index, future.result()))
            except Exception as exc:
                item = records[index]
                failures.append({"input_index": index, "data_id": item.data_id, "scene_id": item.scene_id, "error_type": type(exc).__name__, "reason": str(exc)[:300]})
    return [item for _, item in sorted(results)], sorted(failures, key=lambda item: item["input_index"])


def statistics(results: list[dict[str, Any]], failures: list[dict[str, Any]]) -> dict[str, Any]:
    categories = Counter(item["final_supervision_category"] for item in results)
    return {"input_count": len(results) + len(failures), "success_count": len(results), "failure_count": len(failures), "session_count": sum(len(item["analysis_results"]) for item in results), "final_category_counts": dict(categories)}
