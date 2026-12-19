#!/usr/bin/env python3
"""Validate ChromaOS Fedora 45 board and edition manifests."""
from __future__ import annotations

import argparse
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from common import REPO_ROOT, load_board, load_edition


def validate(board_name: str, desktop: str, profile: str | None, strict_files: bool) -> list[str]:
    errors: list[str] = []
    board = load_board(board_name)

    for req in ("board", "name", "vendor", "codename", "soc", "distro", "boot", "kernel", "image"):
        if req not in board:
            errors.append(f"Missing top-level field '{req}' in boards/{board_name}.yaml")

    ed = load_edition(desktop, profile)
    if not ed["packages"]:
        errors.append(f"Edition '{desktop}' resolved zero packages")

    if strict_files:
        k = board.get("kernel", {})
        for key in ("image", "dtb", "modules_tar"):
            rel = k.get(key)
            if not rel:
                errors.append(f"Missing kernel.{key}")
                continue
            p = (REPO_ROOT / rel).resolve()
            if not p.is_file():
                errors.append(f"Missing kernel file ({key}): {p}")

        dev_assets = board.get("device_assets", {}).get("source_dir")
        if dev_assets:
            d = (REPO_ROOT / dev_assets).resolve()
            if not d.is_dir():
                errors.append(f"Missing device_assets.source_dir: {d}")

        fw_root = (REPO_ROOT.parent / "firmware").resolve()
        if not fw_root.is_dir():
            errors.append(f"Missing shared firmware repository at {fw_root}")

    return errors


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--board", required=True)
    ap.add_argument("--desktop", default="kde")
    ap.add_argument("--profile", default=None)
    ap.add_argument("--strict-files", action="store_true")
    args = ap.parse_args()

    errs = validate(args.board, args.desktop, args.profile, args.strict_files)
    if errs:
        for e in errs:
            print(f"ERROR: {e}", file=sys.stderr)
        return 1
    print(f"Validated board={args.board} desktop={args.desktop} profile={args.profile or 'none'} OK")
    return 0


if __name__ == "__main__":
    sys.exit(main())
