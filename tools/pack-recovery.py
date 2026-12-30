#!/usr/bin/env python3
"""Pack a bootstrapped recovery rootfs into an ESP-ready Chroma Recovery mini-OS bundle."""
from __future__ import annotations

import argparse
import pathlib
import shutil
import sys

REPO_ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT / "tools"))
from common import load_board, run  # noqa: E402
from importlib import util as importlib_util  # noqa: E402


def _load_pack_image():
    spec = importlib_util.spec_from_file_location("pack_image", REPO_ROOT / "tools" / "pack-image.py")
    assert spec and spec.loader
    mod = importlib_util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def prune_recovery_rootfs(stage: pathlib.Path) -> None:
    """Trim non-essential docs/caches/headers so recovery.sqsh fits comfortably in a 512 MiB ESP."""
    for rel in (
        "usr/share/doc",
        "usr/share/man",
        "usr/share/info",
        "usr/share/gtk-doc",
        "usr/include",
        "var/cache/libdnf5",
        "var/cache/dnf",
        "var/log/journal",
    ):
        p = stage / rel
        if p.is_dir():
            shutil.rmtree(p)

    # Keep only English & Chinese locales
    locale_dir = stage / "usr" / "share" / "locale"
    if locale_dir.is_dir():
        keep_prefixes = ("en", "zh")
        for child in locale_dir.iterdir():
            if child.is_dir() and not child.name.startswith(keep_prefixes):
                shutil.rmtree(child)


def pack_recovery(board_name: str, rootfs: pathlib.Path, out_dir: pathlib.Path) -> pathlib.Path:
    board = load_board(board_name)
    codename = board["codename"]
    pack_image = _load_pack_image()

    if out_dir.exists():
        shutil.rmtree(out_dir)
    esp_dir = out_dir / "esp"
    rec_dir = esp_dir / "chroma-recovery"
    entries_dir = esp_dir / "loader" / "entries"
    rec_dir.mkdir(parents=True, exist_ok=True)
    entries_dir.mkdir(parents=True, exist_ok=True)

    stage = out_dir / ".tmp-recovery-stage"
    try:
        shutil.copytree(rootfs, stage, symlinks=True)
        prune_recovery_rootfs(stage)

        sqsh_path = rec_dir / "recovery.sqsh"
        if not shutil.which("mksquashfs"):
            raise RuntimeError("mksquashfs not found (install squashfs-tools)")
        run([
            "mksquashfs",
            str(stage),
            str(sqsh_path),
            "-comp", "zstd",
            "-Xcompression-level", "19",
            "-b", "1M",
            "-noappend",
        ])
    finally:
        shutil.rmtree(stage, ignore_errors=True)

    initrd_path = rec_dir / "initrd.img"
    pack_image.build_initramfs(initrd_path)

    kernel_src = (REPO_ROOT / board["kernel"]["image"]).resolve()
    dtb_src = (REPO_ROOT / board["kernel"]["dtb"]).resolve()
    shutil.copy2(kernel_src, rec_dir / "Image")
    shutil.copy2(dtb_src, rec_dir / dtb_src.name)

    bls_path = entries_dir / f"chroma-recovery-{codename}.conf"
    bls_path.write_text(pack_image.render_recovery_bls_entry(board), encoding="utf-8", newline="\n")

    total_bytes = 0
    print("=== Chroma Recovery ESP Footprint ===")
    for f in sorted(rec_dir.iterdir()):
        sz = f.stat().st_size
        total_bytes += sz
        print(f"  {f.name:36s} {sz / (1024 * 1024):6.2f} MiB")
    total_mib = total_bytes / (1024 * 1024)
    print(f"  TOTAL (chroma-recovery/)             {total_mib:6.2f} MiB  (512 MiB ESP budget)")
    if total_mib > 180.0:
        print(f"WARNING: Recovery footprint ({total_mib:.1f} MiB) exceeds 180 MiB target!", file=sys.stderr)
    return esp_dir


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--board", required=True)
    ap.add_argument("--rootfs", required=True)
    ap.add_argument("--out", required=True)
    args = ap.parse_args()
    pack_recovery(args.board, pathlib.Path(args.rootfs), pathlib.Path(args.out))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
