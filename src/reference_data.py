"""Fetch or verify the enabled public references in the shared registry."""

import argparse
from hashlib import sha1
from urllib.request import urlopen

from src.dataset_config import REFERENCE_ROLES, load_dataset_config


def reference_files(fetch=False, cfg=None):
    cfg = cfg or load_dataset_config()
    groups = {}
    for name, group in cfg.groups.items():
        if group["role"] not in REFERENCE_ROLES or not group["enabled"]:
            continue
        revision = group["revision"]
        directory = cfg.data_root / "raw" / name / revision
        files = cfg.active_files(group=name, check_exists=False)
        for item in files:
            if item.path.exists():
                item.verify()
                continue
            if not fetch:
                raise FileNotFoundError(f"{item.path} missing. Run python3 -m src.reference_data --fetch")
            repo = group["source"].removeprefix("https://github.com/")
            relative = item.path.relative_to(directory).as_posix()
            url = f"https://raw.githubusercontent.com/{repo}/{revision}/{relative}"
            with urlopen(url, timeout=40) as response:
                data = response.read()
            digest = sha1(f"blob {len(data)}\0".encode() + data).hexdigest()
            if item.checksum != "git-blob-sha1:" + digest:
                raise ValueError(f"Git blob mismatch for {item.path}")
            item.path.parent.mkdir(parents=True, exist_ok=True)
            with item.path.open("xb") as output:
                output.write(data)
        if files:
            groups[name] = {item.id: item.path for item in files}
    return groups


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--fetch", action="store_true", help="Download missing files only")
    for name, files in reference_files(parser.parse_args().fetch).items():
        print(name, len(files), "verified files")
