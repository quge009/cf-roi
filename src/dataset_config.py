"""Shared registry for simulation inputs and versioned reference files."""

from __future__ import annotations

from dataclasses import dataclass
import hashlib
from pathlib import Path
import re

import yaml

CONFIG = Path(__file__).resolve().parents[1] / "config"
REFERENCE_ROLES = {"simulation_validation", "task_semantics"}


@dataclass(frozen=True)
class DatasetFile:
    id: str
    source_group: str
    role: str
    format: str
    path: Path
    checksum: str
    enabled: bool
    workflow: str | None
    default_dept: str | None

    def verify(self):
        algorithm, digest = self.checksum.split(":", 1)
        if algorithm == "git-blob-sha1":
            h = hashlib.sha1(f"blob {self.path.stat().st_size}\0".encode())
        elif algorithm == "sha256":
            h = hashlib.sha256()
        else:
            raise ValueError(f"Unsupported checksum algorithm: {algorithm}")
        with self.path.open("rb") as stream:
            for chunk in iter(lambda: stream.read(1024 * 1024), b""):
                h.update(chunk)
        if h.hexdigest() != digest:
            raise ValueError(f"Checksum mismatch for {self.path}")


@dataclass(frozen=True)
class DatasetConfig:
    data_root: Path
    groups: dict
    files: list[DatasetFile]

    def active_files(self, *, role=None, fmt=None, group=None, file_id=None, check_exists=True):
        items = [
            f for f in self.files if f.enabled
            and (role is None or f.role == role)
            and (fmt is None or f.format == fmt)
            and (group is None or f.source_group == group)
            and (file_id is None or f.id == file_id)
        ]
        if check_exists:
            missing = [str(f.path) for f in items if not f.path.is_file()]
            if missing:
                raise FileNotFoundError("Missing dataset files:\n" + "\n".join(missing))
        return items


def load_dataset_config(path=CONFIG / "datasets.yaml"):
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    if data["version"] != 1:
        raise ValueError("Unsupported dataset registry version")
    root = Path(data["data_root"]).expanduser()
    if not root.is_absolute():
        root = (path.parent / root).resolve()
    files = []
    ids = set()
    for name, group in data["datasets"].items():
        role = group["role"]
        directory = root / "raw"
        reference = role in REFERENCE_ROLES
        if reference:
            if not re.fullmatch(r"[a-zA-Z0-9_-]+", name) or not re.fullmatch(
                r"[0-9a-f]{40}", group["revision"]
            ):
                raise ValueError(f"Invalid reference group or revision: {name}")
            directory = directory / name / group["revision"]
        if not isinstance(group["enabled"], bool):
            raise ValueError(f"{name}: enabled must be boolean")
        for item in group["files"]:
            key = item["id"]
            if key in ids:
                raise ValueError(f"Duplicate file id: {key}")
            ids.add(key)
            relative = Path(item["path"]).expanduser()
            if reference and (relative.is_absolute() or ".." in relative.parts):
                raise ValueError(f"Expected a repository-relative path for {key}")
            enabled = item.get("enabled", True)
            if not isinstance(enabled, bool):
                raise ValueError(f"{key}: enabled must be boolean")
            files.append(DatasetFile(
                id=key, role=role, source_group=name, path=directory / relative,
                format=item.get("format", group.get("format", relative.suffix[1:])),
                checksum=item["checksum"], enabled=group["enabled"] and enabled,
                workflow=item.get("workflow", group.get("workflow")),
                default_dept=item.get("default_dept", group.get("default_dept")),
            ))
    return DatasetConfig(root, data["datasets"], files)


if __name__ == "__main__":
    cfg = load_dataset_config()
    active = cfg.active_files()
    for entry in active:
        entry.verify()
    print(f"Verified {len(active)} files from {len({f.source_group for f in active})} groups")
