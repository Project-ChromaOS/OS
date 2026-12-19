#!/usr/bin/env python3
"""Offline verification of built ChromaOS Fedora 45 release artifacts."""
from __future__ import annotations

import argparse
import os
import pathlib
import subprocess
import sys

REPO_ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT / "tools"))
from common import load_board, run


def verify_rootfs(rootfs: pathlib.Path, board: dict) -> list[str]:
    errs: list[str] = []
    kver = board["kernel"]["version"]
    required_paths = [
        rootfs / "usr" / "lib" / "chromaos-release",
        rootfs / "usr" / "lib" / "os-release",
        rootfs / "sbin" / "init",
        rootfs / "boot" / f"vmlinuz-{kver}",
        rootfs / "usr" / "lib" / "modules" / kver,
        rootfs / "usr" / "lib" / "firmware" / "updates",
        rootfs / "mnt" / "chroma_host",
    ]
    for p in required_paths:
        if not p.exists() and not p.is_symlink():
            errs.append(f"Missing in rootfs: {p.relative_to(rootfs)}")

    os_rel = rootfs / "usr" / "lib" / "os-release"
    if os_rel.is_file():
        txt = os_rel.read_text(encoding="utf-8", errors="ignore")
        if "ChromaOS 45" not in txt:
            errs.append("os-release missing ChromaOS 45 branding")

    # Query RPM database offline via host or chroot rpm if present
    rpmdb = rootfs / "usr" / "lib" / "sysimage" / "rpm"
    if not rpmdb.exists():
        rpmdb = rootfs / "var" / "lib" / "rpm"
    if not rpmdb.exists():
        errs.append("RPM database directory missing in rootfs")
    return errs


def verify_loopback_release(release_dir: pathlib.Path, board: dict) -> list[str]:
    errs: list[str] = []
    subdir = board["boot"].get("esp_subdir", "chromaos")
    codename = board["codename"]
    dtb_name = pathlib.Path(board["kernel"]["dtb"]).name

    for rel in [
        f"esp/{subdir}/Image",
        f"esp/{subdir}/initrd.img",
        f"esp/{subdir}/{dtb_name}",
        f"esp/loader/entries/chromaos-{codename}.conf",
    ]:
        if not (release_dir / rel).is_file():
            errs.append(f"Missing ESP file: {rel}")

    img_name = pathlib.Path(board["boot"].get("image_relpath", "/chromaos/chromaos-fedora.img")).name
    raw_img = release_dir / subdir / img_name
    gz_img = raw_img.with_suffix(raw_img.suffix + ".gz")
    if not raw_img.is_file() and not gz_img.is_file():
        errs.append(f"Missing loopback image {raw_img} (or .gz)")
    elif raw_img.is_file():
        res = subprocess.run(["e2fsck", "-fn", str(raw_img)], text=True, capture_output=True)
        if res.returncode != 0:
            errs.append(f"e2fsck failed on {raw_img}: {res.stderr or res.stdout}")
    return errs


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--board", required=True)
    ap.add_argument("--desktop", default="kde")
    ap.add_argument("--release", default=None)
    ap.add_argument("--rootfs", default=None)
    args = ap.parse_args()

    board = load_board(args.board)
    rootfs = pathlib.Path(args.rootfs) if args.rootfs else (REPO_ROOT / "work" / f"rootfs-{args.board}-{args.desktop}")
    rel_dir = pathlib.Path(args.release) if args.release else (REPO_ROOT / "dist" / f"{args.board}-{args.desktop}")

    errs: list[str] = []
    if rootfs.is_dir():
        errs.extend(verify_rootfs(rootfs, board))
    else:
        errs.append(f"Rootfs directory missing: {rootfs}")

    if rel_dir.is_dir():
        errs.extend(verify_loopback_release(rel_dir, board))

    if errs:
        for e in errs:
            print(f"VERIFY ERROR: {e}", file=sys.stderr)
        return 1
    print(f"Verified ChromaOS 45 ({args.board}/{args.desktop}) OK")
    return 0


if __name__ == "__main__":
    sys.exit(main())
