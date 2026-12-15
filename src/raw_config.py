from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import List, Optional

import yaml


@dataclass(frozen=True)
class RawDatasetEntry:
    id: str
    workflow: str
    source_group: str
    format: str
    path: Path
    enabled: bool = True
    default_dept: str = "General_Ops"


@dataclass(frozen=True)
class RawConfig:
    version: int
    raw_root: Path
    processed_root: Path
    datasets: List[RawDatasetEntry]

    def active_datasets(
        self,
        source_group: Optional[str] = None,
        fmt: Optional[str] = None,
        check_exists: bool = True,
    ) -> List[RawDatasetEntry]:
        items = [d for d in self.datasets if d.enabled]
        if source_group is not None:
            items = [d for d in items if d.source_group == source_group]
        if fmt is not None:
            items = [d for d in items if d.format == fmt]
        if check_exists:
            missing = [str(d.path) for d in items if not d.path.exists()]
            if missing:
                raise FileNotFoundError(
                    "配置文件中以下 raw data 文件不存在:\n  - " + "\n  - ".join(missing)
                )
        return items


def load_raw_config(config_path: Path) -> RawConfig:
    data = yaml.safe_load(config_path.read_text(encoding="utf-8"))
    entries = [
        RawDatasetEntry(
            id=item["id"],
            workflow=item["workflow"],
            source_group=item["source_group"],
            format=item["format"],
            path=Path(item["path"]).expanduser(),
            enabled=bool(item.get("enabled", True)),
            default_dept=item.get("default_dept", "General_Ops"),
        )
        for item in data.get("datasets", [])
    ]
    return RawConfig(
        version=int(data.get("version", 1)),
        raw_root=Path(data.get("raw_root", "~/ _data/raw".replace(" ", ""))).expanduser(),
        processed_root=Path(data.get("processed_root", "~/ _data/processed".replace(" ", ""))).expanduser(),
        datasets=entries,
    )
