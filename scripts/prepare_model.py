"""Fetch a pinned, data-only MLX checkpoint and check the five weight files."""

import argparse
import hashlib
import json
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SPEC = json.loads(Path(__file__).with_name("model.json").read_text())
MODEL = ROOT / "models" / SPEC["repo"].split("/")[1]


def check(folder=MODEL, full=False):
    for name, info in SPEC["files"].items():
        p = folder / name
        if not p.is_file() or p.stat().st_size != info["size"]:
            raise ValueError(f"Incomplete checkpoint: {name}")
        if full and info["sha256"]:
            with p.open("rb") as f:
                if hashlib.file_digest(f, "sha256").hexdigest() != info["sha256"]:
                    raise ValueError(f"Checksum failed: {name}")
    index = json.loads((folder / "model.safetensors.index.json").read_text())
    if set(index["weight_map"].values()) != {
        n for n in SPEC["files"] if n.endswith(".safetensors")
    }:
        raise ValueError("Unexpected shard list")
    print(f"Checkpoint ready: {len(index['weight_map'])} tensors")


if __name__ == "__main__":
    cli = argparse.ArgumentParser()
    cli.add_argument("--download", action="store_true")
    cli.add_argument("--verify", action="store_true")
    args = cli.parse_args()
    if args.download:
        os.environ.setdefault("HF_HOME", str(ROOT / "models" / ".hf"))
        from huggingface_hub import snapshot_download

        snapshot_download(
            repo_id=SPEC["repo"],
            revision=SPEC["revision"],
            allow_patterns=list(SPEC["files"]),
            local_dir=MODEL,
            max_workers=3,
        )
    check(full=args.verify)
