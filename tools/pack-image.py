#!/usr/bin/env python3
"""Pack a bootstrapped ChromaOS Fedora 45 rootfs into loopback or raw GPT images."""
from __future__ import annotations

import argparse
import os
import pathlib
import shutil
import struct
import subprocess
import sys
import zlib

REPO_ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT / "tools"))
from common import load_board, run


def build_initramfs(out_path: pathlib.Path) -> pathlib.Path:
    script = REPO_ROOT / "initramfs" / "build_initrd.sh"
    run(["bash", str(script), str(out_path)])
    return out_path


def render_bls_entry(board: dict, desktop: str, mode: str) -> str:
    codename = board["codename"]
    name = board["name"]
    subdir = board["boot"].get("esp_subdir", "chromaos")
    dtb_name = pathlib.Path(board["kernel"]["dtb"]).name
    cmdline = list(board["boot"].get("cmdline") or ["rw", "selinux=0"])
    if mode == "loopback":
        partlabel = board["boot"].get("partlabel")
        img_rel = board["boot"].get("image_relpath", "/chromaos/chromaos-fedora.img")
        rootpart = board["boot"].get("rootpart", 0)
        if partlabel:
            cmdline.append(f"chroma.partlabel={partlabel}")
        cmdline.append(f"chroma.img={img_rel}")
        cmdline.append(f"chroma.rootpart={rootpart}")
    else:
        label = board["image"].get("label", "chromaos-root")
        cmdline.append(f"chroma.rootdev=PARTLABEL={label}")

    opts = " ".join(cmdline)
    title = f"{name} (ChromaOS 45 {desktop.upper()})"
    kver = board.get("kernel", {}).get("version")
    lines = [f"title {title}"]
    if kver:
        lines.append(f"version {kver}")
    lines.extend([
        "architecture aa64",
        f"linux /{subdir}/Image",
        f"initrd /{subdir}/initrd.img",
        f"devicetree /{subdir}/{dtb_name}",
        f"options {opts}",
    ])
    return "\n".join(lines) + "\n"


def render_recovery_bls_entry(board: dict) -> str:
    """Render Visor BLS entry for the independent RAM-resident Chroma Recovery mini-OS."""
    name = board["name"]
    dtb_name = pathlib.Path(board["kernel"]["dtb"]).name
    base_opts = [
        o for o in (board["boot"].get("cmdline") or ["acpi=off", "rw", "rootwait", "selinux=0"])
        if not o.startswith("chroma.") and o not in ("quiet", "splash")
    ]
    base_opts.extend([
        "chroma.partlabel=esp,ESP,EFI,linux",
        "chroma.img=/chroma-recovery/recovery.sqsh",
        "chroma.rootfstype=squashfs",
        "chroma.copy2ram=1",
    ])
    kver = board.get("kernel", {}).get("version")
    lines = [f"title {name} (Chroma Recovery)"]
    if kver:
        lines.append(f"version {kver}")
    lines.extend([
        "architecture aa64",
        "linux /chroma-recovery/Image",
        "initrd /chroma-recovery/initrd.img",
        f"devicetree /chroma-recovery/{dtb_name}",
        f"options {' '.join(base_opts)}",
    ])
    return "\n".join(lines) + "\n"


def populate_esp_tree(esp_dir: pathlib.Path, board: dict, desktop: str, mode: str, initrd: pathlib.Path) -> None:
    subdir = board["boot"].get("esp_subdir", "chromaos")
    codename = board["codename"]
    kernel_src = (REPO_ROOT / board["kernel"]["image"]).resolve()
    dtb_src = (REPO_ROOT / board["kernel"]["dtb"]).resolve()

    payload_dir = esp_dir / subdir
    entries_dir = esp_dir / "loader" / "entries"
    payload_dir.mkdir(parents=True, exist_ok=True)
    entries_dir.mkdir(parents=True, exist_ok=True)

    shutil.copy2(kernel_src, payload_dir / "Image")
    shutil.copy2(dtb_src, payload_dir / dtb_src.name)
    shutil.copy2(initrd, payload_dir / "initrd.img")

    if board["boot"].get("bootmgr", "external") != "external" or mode == "raw":
        (esp_dir / "loader" / "loader.conf").write_text(
            f"default chromaos-{codename}.conf\ntimeout {board['boot'].get('timeout', 3)}\n",
            encoding="utf-8",
        )
    (entries_dir / f"chromaos-{codename}.conf").write_text(
        render_bls_entry(board, desktop, mode),
        encoding="utf-8",
    )


def make_ext4_image(rootfs: pathlib.Path, img_path: pathlib.Path, size_gb: int, label: str) -> None:
    if img_path.exists():
        img_path.unlink()
    img_path.parent.mkdir(parents=True, exist_ok=True)
    run(["truncate", "-s", f"{size_gb}G", str(img_path)])
    run(["mkfs.ext4", "-F", "-L", label, "-d", str(rootfs), str(img_path)])
    run(["e2fsck", "-pf", str(img_path)], check=False)


def fix_gpt_crc32(img_path: pathlib.Path) -> None:
    """Verify/recompute primary and backup GPT CRC32 headers if needed."""
    with open(img_path, "r+b") as fh:
        fh.seek(512)
        hdr = bytearray(fh.read(512))
        if hdr[:8] != b"EFI PART":
            return
        part_lba = struct.unpack_from("<Q", hdr, 72)[0]
        num_parts, part_sz = struct.unpack_from("<II", hdr, 80)
        fh.seek(part_lba * 512)
        parts = fh.read(num_parts * part_sz)
        struct.pack_into("<I", hdr, 88, zlib.crc32(parts) & 0xFFFFFFFF)
        struct.pack_into("<I", hdr, 16, 0)
        hdr_size = struct.unpack_from("<I", hdr, 12)[0]
        struct.pack_into("<I", hdr, 16, zlib.crc32(hdr[:hdr_size]) & 0xFFFFFFFF)
        fh.seek(512)
        fh.write(hdr)


def pack_loopback(
    board: dict,
    desktop: str,
    rootfs: pathlib.Path,
    out_dir: pathlib.Path,
    size_gb: int,
    gzip_out: bool,
) -> pathlib.Path:
    if out_dir.exists():
        shutil.rmtree(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    initrd = out_dir / ".tmp-initrd.img"
    build_initramfs(initrd)

    esp_dir = out_dir / "esp"
    populate_esp_tree(esp_dir, board, desktop, "loopback", initrd)
    initrd.unlink()

    subdir = board["boot"].get("esp_subdir", "chromaos")
    img_name = pathlib.Path(board["boot"].get("image_relpath", "/chromaos/chromaos-fedora.img")).name
    img_dir = out_dir / subdir
    img_dir.mkdir(parents=True, exist_ok=True)
    raw_img = img_dir / img_name
    label = board["image"].get("label", "chromaos-root")

    make_ext4_image(rootfs, raw_img, size_gb, label)
    if gzip_out:
        run(["gzip", "-f", "-1", str(raw_img)])
        print(f"Packed compressed loopback image: {raw_img}.gz")
        return raw_img.with_suffix(raw_img.suffix + ".gz")
    print(f"Packed loopback image: {raw_img}")
    return raw_img


def pack_raw_gpt(
    board: dict,
    desktop: str,
    rootfs: pathlib.Path,
    out_dir: pathlib.Path,
    size_gb: int,
) -> pathlib.Path:
    out_dir.mkdir(parents=True, exist_ok=True)
    codename = board["codename"]
    label = board["image"].get("label", "chromaos-root")
    out_img = out_dir / f"chromaos-45-{codename}-{desktop}.img"
    esp_mb = 512

    tmp_dir = out_dir / ".tmp-raw"
    if tmp_dir.exists():
        shutil.rmtree(tmp_dir)
    tmp_dir.mkdir(parents=True, exist_ok=True)
    try:
        initrd = tmp_dir / "initrd.img"
        build_initramfs(initrd)
        esp_tree = tmp_dir / "esp-tree"
        populate_esp_tree(esp_tree, board, desktop, "raw", initrd)

        esp_img = tmp_dir / "esp.img"
        run(["truncate", "-s", f"{esp_mb}M", str(esp_img)])
        run(["mkfs.vfat", "-F", "32", "-n", "CHROMAESP", str(esp_img)])
        if shutil.which("mcopy"):
            run(["mcopy", "-s", "-i", str(esp_img), *(str(p) for p in esp_tree.iterdir()), "::/"])
        else:
            mp = tmp_dir / "esp-mp"
            mp.mkdir()
            run(["mount", "-o", "loop", str(esp_img), str(mp)])
            try:
                for p in esp_tree.iterdir():
                    dst = mp / p.name
                    if p.is_dir():
                        shutil.copytree(p, dst, dirs_exist_ok=True)
                    else:
                        shutil.copy2(p, dst)
            finally:
                run(["umount", str(mp)])

        root_img = tmp_dir / "root.ext4"
        root_gb = max(4, size_gb - 1)
        make_ext4_image(rootfs, root_img, root_gb, label)

        total_bytes = (esp_mb + 16) * 1024 * 1024 + root_img.stat().st_size
        if out_img.exists():
            out_img.unlink()
        run(["truncate", "-s", str(total_bytes), str(out_img)])
        run(["parted", "-s", str(out_img), "mklabel", "gpt"])
        run(["parted", "-s", str(out_img), "mkpart", "ESP", "fat32", "1MiB", f"{esp_mb + 1}MiB"])
        run(["parted", "-s", str(out_img), "set", "1", "esp", "on"])
        run(["parted", "-s", str(out_img), "mkpart", label, "ext4", f"{esp_mb + 1}MiB", "100%"])

        run(["dd", f"if={esp_img}", f"of={out_img}", "bs=1M", "seek=1", "conv=notrunc,sparse"])
        run(["dd", f"if={root_img}", f"of={out_img}", "bs=1M", f"seek={esp_mb + 1}", "conv=notrunc,sparse"])
        fix_gpt_crc32(out_img)
    finally:
        shutil.rmtree(tmp_dir, ignore_errors=True)

    print(f"Packed raw GPT disk image: {out_img}")
    return out_img


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--board", required=True)
    ap.add_argument("--desktop", default="kde")
    ap.add_argument("--mode", choices=["loopback", "raw"], default="loopback")
    ap.add_argument("--size-gb", type=int, default=0)
    ap.add_argument("--gzip", action="store_true")
    ap.add_argument("--rootfs", default=None)
    ap.add_argument("--out", default=None)
    args = ap.parse_args()

    board = load_board(args.board)
    size_gb = args.size_gb or int(board["image"].get("default_size_gb", 24))
    rootfs = pathlib.Path(args.rootfs) if args.rootfs else (REPO_ROOT / "work" / f"rootfs-{args.board}-{args.desktop}")
    if not rootfs.is_dir():
        raise FileNotFoundError(f"Rootfs not found at {rootfs}; run bootstrap-fedora.py first")

    out_dir = pathlib.Path(args.out) if args.out else (REPO_ROOT / "dist" / f"{args.board}-{args.desktop}")
    if args.mode == "loopback":
        pack_loopback(board, args.desktop, rootfs, out_dir, size_gb, args.gzip)
    else:
        pack_raw_gpt(board, args.desktop, rootfs, out_dir, size_gb)
    return 0


if __name__ == "__main__":
    sys.exit(main())
