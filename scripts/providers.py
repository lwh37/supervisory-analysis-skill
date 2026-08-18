from __future__ import annotations

from importlib import import_module
import json
from pathlib import Path
from typing import Any, Protocol


class ReviewProvider(Protocol):
    def machine_logs(self, scene_id: str, data_id: str, end_date: str) -> list[dict[str, Any]]: ...

    def manual_logs(self, scene_id: str, data_id: str, end_date: str) -> list[dict[str, Any]]: ...

    def strategy_risk_type(self, scene_id: str, strategy_id: str) -> str | None: ...


class FixtureProvider:
    """Offline provider for documentation and tests; never use as production data."""

    def __init__(self, path: str | Path):
        self.data = json.loads(Path(path).read_text(encoding="utf-8"))

    @staticmethod
    def _key(scene_id: str, item_id: str) -> str:
        return f"{scene_id}:{item_id}"

    def machine_logs(self, scene_id: str, data_id: str, end_date: str) -> list[dict[str, Any]]:
        del end_date
        return list(self.data.get("machine_logs", {}).get(self._key(scene_id, data_id), []))

    def manual_logs(self, scene_id: str, data_id: str, end_date: str) -> list[dict[str, Any]]:
        del end_date
        return list(self.data.get("manual_logs", {}).get(self._key(scene_id, data_id), []))

    def strategy_risk_type(self, scene_id: str, strategy_id: str) -> str | None:
        return self.data.get("strategy_risk_types", {}).get(self._key(scene_id, strategy_id))


def load_provider(spec: str) -> ReviewProvider:
    """Load `package.module:factory`; the factory must return a ReviewProvider."""

    module_name, separator, factory_name = spec.partition(":")
    if not separator or not module_name or not factory_name:
        raise ValueError("provider must use package.module:factory format")
    factory = getattr(import_module(module_name), factory_name)
    return factory()
