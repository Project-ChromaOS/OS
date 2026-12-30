#!/usr/bin/env python3
"""Core backend for Chroma Recovery (independent RAM-resident mini-OS).

Provides:
  - ARM64 Image & FDT/DTB validation
  - Visor / systemd-boot BLS boot entry CRUD with protected-entry guards
  - Safe one-tap kernel updates (auto-backup old ESP assets + backup boot entry,
    replace ESP/OS kernel & modules, update primary or create new versioned entry)
  - Online ChromaOS 45 OS assembly via native `dnf5 --installroot`
  - Wi-Fi, mirror speed benchmark, wireless SSH PIN toggle, log export, fsck
"""
from __future__ import annotations

import dataclasses
import datetime
import json
import os
import pathlib
import random
import re
import shutil
import subprocess
import tarfile
import tempfile
import time
import urllib.request
from typing import Any, Callable

ProgressCB = Callable[[int, str], None]

PROTECTED_PREFIXES = ("chroma-recovery-",)
PROTECTED_NAMES = {"android.conf"}

MIRRORS: list[dict[str, str]] = [
    {
        "id": "tuna",
        "name": "清华 TUNA + Jtti 香港源",
        "fedora_base": "https://mirrors.tuna.tsinghua.edu.cn/fedora",
        "chromaos_base": "https://repo.code002.xyz",
    },
    {
        "id": "ustc",
        "name": "中科大 USTC + Jtti 香港源",
        "fedora_base": "https://mirrors.ustc.edu.cn/fedora",
        "chromaos_base": "https://repo.code002.xyz",
    },
    {
        "id": "official",
        "name": "Fedora 官方源 + Jtti 香港源",
        "fedora_base": "https://dl.fedoraproject.org/pub/fedora/linux",
        "chromaos_base": "https://repo.code002.xyz",
    },
]


def _safe_slug(value: str) -> str:
    slug = re.sub(r"[^A-Za-z0-9._~-]+", "-", value.strip()).strip("-.")
    return slug or "custom"


def _atomic_copy(src: pathlib.Path, dst: pathlib.Path) -> None:
    dst.parent.mkdir(parents=True, exist_ok=True)
    tmp = dst.with_name(f".{dst.name}.tmp")
    shutil.copy2(src, tmp)
    os.replace(tmp, dst)


def _atomic_write_text(dst: pathlib.Path, content: str) -> None:
    dst.parent.mkdir(parents=True, exist_ok=True)
    tmp = dst.with_name(f".{dst.name}.tmp")
    tmp.write_text(content, encoding="utf-8", newline="\n")
    os.replace(tmp, dst)


def _emit(cb: ProgressCB | None, pct: int, msg: str) -> None:
    if cb is not None:
        cb(max(0, min(100, int(pct))), msg)


# ---------------------------------------------------------------------------
# Binary validation
# ---------------------------------------------------------------------------


def verify_arm64_image(path: pathlib.Path) -> None:
    """Verify ARM64 Linux PE/EFI-stub Image header ('MZ' + 'ARMd' at 0x38)."""
    if not path.is_file():
        raise FileNotFoundError(f"Kernel Image not found: {path}")
    with path.open("rb") as fh:
        hdr = fh.read(0x40)
    if len(hdr) < 0x3C or hdr[:2] != b"MZ" or hdr[0x38:0x3C] != b"ARMd":
        raise ValueError(f"Invalid ARM64 Linux Image header: {path}")


def verify_dtb(path: pathlib.Path) -> None:
    """Verify Flattened Device Tree magic (0xd00dfeed)."""
    if not path.is_file():
        raise FileNotFoundError(f"DTB file not found: {path}")
    with path.open("rb") as fh:
        magic = fh.read(4)
    if magic != b"\xd0\x0d\xfe\xed":
        raise ValueError(f"Invalid DTB/FDT magic header: {path}")


# ---------------------------------------------------------------------------
# Visor / systemd-boot BLS entry management
# ---------------------------------------------------------------------------


@dataclasses.dataclass
class BlsEntry:
    filename: str
    title: str
    version: str = ""
    architecture: str = "aa64"
    linux: str = ""
    initrd: str = ""
    devicetree: str = ""
    options: str = ""
    is_default: bool = False
    protected: bool = False
    extras: list[tuple[str, str]] = dataclasses.field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return dataclasses.asdict(self)


def is_protected_entry(filename: str) -> bool:
    name = pathlib.Path(filename).name
    return name in PROTECTED_NAMES or any(name.startswith(p) for p in PROTECTED_PREFIXES)


def _asset_subdir(asset_path: str) -> str:
    clean = asset_path.strip().lstrip("/")
    if "/" not in clean:
        return ""
    return clean.rsplit("/", 1)[0]


def parse_bls_entry(path: pathlib.Path, *, default_name: str = "") -> BlsEntry:
    entry = BlsEntry(
        filename=path.name,
        title=path.stem,
        is_default=(path.name == default_name),
        protected=is_protected_entry(path.name),
    )
    for raw in path.read_text(encoding="utf-8", errors="replace").splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        parts = line.split(None, 1)
        key = parts[0].lower()
        val = parts[1].strip() if len(parts) > 1 else ""
        if key == "title":
            entry.title = val
        elif key == "version":
            entry.version = val
        elif key == "architecture":
            entry.architecture = val
        elif key == "linux":
            entry.linux = val
        elif key == "initrd":
            entry.initrd = val
        elif key == "devicetree":
            entry.devicetree = val
        elif key == "options":
            entry.options = val
        else:
            entry.extras.append((key, val))
    return entry


def render_bls_entry_obj(entry: BlsEntry) -> str:
    lines = [f"title {entry.title}"]
    if entry.version:
        lines.append(f"version {entry.version}")
    if entry.architecture:
        lines.append(f"architecture {entry.architecture}")
    if entry.linux:
        lines.append(f"linux {entry.linux}")
    if entry.initrd:
        lines.append(f"initrd {entry.initrd}")
    if entry.devicetree:
        lines.append(f"devicetree {entry.devicetree}")
    if entry.options:
        lines.append(f"options {entry.options}")
    for key, val in entry.extras:
        lines.append(f"{key} {val}" if val else key)
    return "\n".join(lines) + "\n"


def read_default_entry(esp_dir: pathlib.Path) -> str:
    loader_conf = esp_dir / "loader" / "loader.conf"
    if not loader_conf.is_file():
        return ""
    for raw in loader_conf.read_text(encoding="utf-8", errors="replace").splitlines():
        line = raw.strip()
        if line.lower().startswith("default "):
            return line.split(None, 1)[1].strip()
    return ""


def set_default_entry(esp_dir: pathlib.Path, filename: str) -> None:
    entries_dir = esp_dir / "loader" / "entries"
    target = entries_dir / pathlib.Path(filename).name
    if not target.is_file():
        raise FileNotFoundError(f"Boot entry not found: {target}")

    loader_conf = esp_dir / "loader" / "loader.conf"
    lines: list[str] = []
    replaced = False
    if loader_conf.is_file():
        for raw in loader_conf.read_text(encoding="utf-8", errors="replace").splitlines():
            if raw.strip().lower().startswith("default "):
                lines.append(f"default {target.name}")
                replaced = True
            else:
                lines.append(raw)
    if not replaced:
        lines.insert(0, f"default {target.name}")
        if not any(l.strip().lower().startswith("timeout ") for l in lines):
            lines.append("timeout 3")
    _atomic_write_text(loader_conf, "\n".join(lines).rstrip() + "\n")


def list_boot_entries(esp_dir: pathlib.Path) -> list[BlsEntry]:
    entries_dir = esp_dir / "loader" / "entries"
    if not entries_dir.is_dir():
        return []
    default_name = read_default_entry(esp_dir)
    entries = [
        parse_bls_entry(p, default_name=default_name)
        for p in sorted(entries_dir.glob("*.conf"))
        if p.is_file()
    ]
    return entries


def create_boot_entry(
    esp_dir: pathlib.Path,
    filename: str,
    entry: BlsEntry,
    *,
    overwrite: bool = False,
) -> pathlib.Path:
    name = pathlib.Path(filename).name
    if not name.endswith(".conf"):
        name += ".conf"
    entries_dir = esp_dir / "loader" / "entries"
    target = entries_dir / name
    if target.exists() and not overwrite:
        raise FileExistsError(f"Boot entry already exists: {target}")
    _atomic_write_text(target, render_bls_entry_obj(entry))
    return target


def _rewrite_asset_dir(asset_path: str, new_subdir: str) -> str:
    if not asset_path:
        return ""
    base = pathlib.Path(asset_path.lstrip("/")).name
    return f"/{new_subdir.strip('/')}/{base}" if new_subdir else f"/{base}"


def backup_boot_entry(
    esp_dir: pathlib.Path,
    src_filename: str,
    *,
    backup_subdir: str | None = None,
    backup_filename: str | None = None,
    copy_assets: bool = True,
) -> BlsEntry:
    """Clone a boot entry and optionally copy its ESP kernel/DTB/initrd into a backup folder."""
    src_name = pathlib.Path(src_filename).name
    src_path = esp_dir / "loader" / "entries" / src_name
    if not src_path.is_file():
        raise FileNotFoundError(f"Source boot entry not found: {src_path}")

    src_entry = parse_bls_entry(src_path)
    src_subdir = _asset_subdir(src_entry.linux) or "chromaos"
    b_subdir = (backup_subdir or f"{src_subdir}-backup").strip("/")
    b_name = pathlib.Path(backup_filename or f"{src_path.stem}-backup.conf").name
    if not b_name.endswith(".conf"):
        b_name += ".conf"

    if copy_assets:
        for asset in (src_entry.linux, src_entry.devicetree, src_entry.initrd):
            if not asset:
                continue
            s_file = esp_dir / asset.lstrip("/")
            if s_file.is_file():
                d_file = esp_dir / b_subdir / s_file.name
                _atomic_copy(s_file, d_file)

    ver_tag = src_entry.version or datetime.datetime.now().strftime("%Y%m%d-%H%M")
    clean_title = re.sub(r"\s*\[Backup[^\]]*\]\s*$", "", src_entry.title).strip()
    backup_entry = BlsEntry(
        filename=b_name,
        title=f"{clean_title} [Backup {ver_tag}]",
        version=src_entry.version,
        architecture=src_entry.architecture,
        linux=_rewrite_asset_dir(src_entry.linux, b_subdir) if copy_assets else src_entry.linux,
        initrd=_rewrite_asset_dir(src_entry.initrd, b_subdir) if copy_assets else src_entry.initrd,
        devicetree=_rewrite_asset_dir(src_entry.devicetree, b_subdir) if copy_assets else src_entry.devicetree,
        options=src_entry.options,
        extras=list(src_entry.extras),
    )
    create_boot_entry(esp_dir, b_name, backup_entry, overwrite=True)
    return backup_entry


def restore_backup_entry(
    esp_dir: pathlib.Path,
    backup_filename: str,
    target_filename: str,
) -> BlsEntry:
    """Restore ESP assets and boot entry config from a backup entry back to target."""
    b_name = pathlib.Path(backup_filename).name
    t_name = pathlib.Path(target_filename).name
    if is_protected_entry(t_name):
        raise PermissionError(f"Refusing to overwrite protected boot entry: {t_name}")

    b_path = esp_dir / "loader" / "entries" / b_name
    if not b_path.is_file():
        raise FileNotFoundError(f"Backup boot entry not found: {b_path}")
    b_entry = parse_bls_entry(b_path)

    t_path = esp_dir / "loader" / "entries" / t_name
    if t_path.is_file():
        t_subdir = _asset_subdir(parse_bls_entry(t_path).linux) or "chromaos"
    else:
        b_subdir = _asset_subdir(b_entry.linux)
        t_subdir = b_subdir[:-7] if b_subdir.endswith("-backup") else "chromaos"

    for asset in (b_entry.linux, b_entry.devicetree, b_entry.initrd):
        if not asset:
            continue
        s_file = esp_dir / asset.lstrip("/")
        if s_file.is_file():
            _atomic_copy(s_file, esp_dir / t_subdir / s_file.name)

    restored_title = re.sub(r"\s*\[Backup[^\]]*\]\s*$", "", b_entry.title).strip()
    restored = BlsEntry(
        filename=t_name,
        title=restored_title,
        version=b_entry.version,
        architecture=b_entry.architecture,
        linux=_rewrite_asset_dir(b_entry.linux, t_subdir),
        initrd=_rewrite_asset_dir(b_entry.initrd, t_subdir),
        devicetree=_rewrite_asset_dir(b_entry.devicetree, t_subdir),
        options=b_entry.options,
        extras=list(b_entry.extras),
    )
    create_boot_entry(esp_dir, t_name, restored, overwrite=True)
    return restored


def delete_boot_entry(esp_dir: pathlib.Path, filename: str) -> None:
    name = pathlib.Path(filename).name
    if is_protected_entry(name):
        raise PermissionError(f"Protected boot entry cannot be deleted: {name}")
    target = esp_dir / "loader" / "entries" / name
    if not target.is_file():
        raise FileNotFoundError(f"Boot entry not found: {target}")
    target.unlink()


# ---------------------------------------------------------------------------
# Kernel artifact extraction & one-tap update
# ---------------------------------------------------------------------------


def _detect_kver_from_modules_dir(mod_root: pathlib.Path) -> str:
    if not mod_root.is_dir():
        return ""
    dirs = [d.name for d in sorted(mod_root.iterdir()) if d.is_dir() and not d.name.startswith(".")]
    return dirs[0] if dirs else ""


def _extract_tar_zst(archive: pathlib.Path, dst: pathlib.Path) -> None:
    dst.mkdir(parents=True, exist_ok=True)
    if shutil.which("tar"):
        proc = subprocess.run(
            ["tar", "--zstd", "-xf", str(archive), "-C", str(dst)],
            capture_output=True,
            text=True,
        )
        if proc.returncode == 0:
            return
    # Fallback via zstd -dc | tarfile
    raw = subprocess.check_output(["zstd", "-dc", str(archive)])
    import io

    with tarfile.open(fileobj=io.BytesIO(raw), mode="r:*") as tf:
        tf.extractall(dst)


def _extract_kernel_rpm(rpm_path: pathlib.Path, dst: pathlib.Path) -> dict[str, Any]:
    dst.mkdir(parents=True, exist_ok=True)
    p1 = subprocess.Popen(["rpm2cpio", str(rpm_path)], stdout=subprocess.PIPE)
    assert p1.stdout is not None
    p2 = subprocess.run(["cpio", "-idmu", "--quiet"], stdin=p1.stdout, cwd=str(dst), check=True)
    p1.stdout.close()
    if p1.wait() != 0 or p2.returncode != 0:
        raise RuntimeError(f"Failed to extract kernel RPM: {rpm_path}")

    mod_dir = dst / "usr" / "lib" / "modules"
    if not mod_dir.is_dir():
        mod_dir = dst / "lib" / "modules"
    kver = _detect_kver_from_modules_dir(mod_dir)
    if not kver:
        raise ValueError(f"No kernel modules directory found inside RPM: {rpm_path}")

    image_candidates = list((dst / "boot").glob("vmlinuz-*")) + list((dst / "boot").glob("Image*"))
    if not image_candidates:
        raise ValueError(f"No kernel Image/vmlinuz found inside RPM: {rpm_path}")
    image_path = image_candidates[0]

    dtbs = sorted(dst.rglob("*.dtb"))
    if not dtbs:
        raise ValueError(f"No .dtb file found inside RPM: {rpm_path}")
    return {
        "kver": kver,
        "image": image_path,
        "dtb": dtbs[0],
        "modules_dir": mod_dir / kver,
        "all_dtbs": dtbs,
    }


def _load_local_kernel_dir(src_dir: pathlib.Path, stage_dir: pathlib.Path) -> dict[str, Any]:
    image_path = src_dir / "Image"
    if not image_path.is_file():
        cands = list(src_dir.glob("vmlinuz*"))
        if not cands:
            raise FileNotFoundError(f"No Image found in {src_dir}")
        image_path = cands[0]

    dtbs = sorted(src_dir.glob("*.dtb"))
    if not dtbs:
        raise FileNotFoundError(f"No .dtb found in {src_dir}")

    mod_tar = src_dir / "modules.tar.zst"
    mod_dir: pathlib.Path | None = None
    kver = ""
    if mod_tar.is_file():
        mod_stage = stage_dir / "mods"
        _extract_tar_zst(mod_tar, mod_stage)
        kver = _detect_kver_from_modules_dir(mod_stage)
        if not kver:
            raise ValueError(f"modules.tar.zst contains no <kver> directory: {mod_tar}")
        mod_dir = mod_stage / kver
    elif (src_dir / "kver.txt").is_file():
        kver = (src_dir / "kver.txt").read_text(encoding="utf-8").strip()

    if not kver:
        kver = datetime.datetime.now().strftime("custom-%Y%m%d-%H%M")

    return {
        "kver": kver,
        "image": image_path,
        "dtb": dtbs[0],
        "modules_dir": mod_dir,
        "all_dtbs": dtbs,
    }


def _install_modules_and_boot_into_rootfs(
    os_rootfs: pathlib.Path,
    artifacts: dict[str, Any],
) -> None:
    kver = artifacts["kver"]
    mod_src: pathlib.Path | None = artifacts.get("modules_dir")
    if mod_src is not None and mod_src.is_dir():
        dst_mod = os_rootfs / "usr" / "lib" / "modules" / kver
        dst_mod.parent.mkdir(parents=True, exist_ok=True)
        if dst_mod.exists():
            shutil.rmtree(dst_mod)
        shutil.copytree(mod_src, dst_mod, symlinks=True)
        if os.geteuid() == 0 and shutil.which("depmod"):
            subprocess.run(["depmod", "-b", str(os_rootfs), kver], check=False)

    boot_dir = os_rootfs / "boot"
    boot_dir.mkdir(parents=True, exist_ok=True)
    _atomic_copy(artifacts["image"], boot_dir / f"vmlinuz-{kver}")
    dtb_dst_dir = boot_dir / f"dtb-{kver}" / "qcom"
    dtb_dst_dir.mkdir(parents=True, exist_ok=True)
    for dtb in artifacts.get("all_dtbs") or [artifacts["dtb"]]:
        _atomic_copy(dtb, dtb_dst_dir / dtb.name)


def update_kernel(
    esp_dir: pathlib.Path,
    codename: str,
    *,
    board_name: str = "",
    source_mode: str = "local_dir",
    source_path: pathlib.Path | None = None,
    os_rootfs: pathlib.Path | None = None,
    new_entry_mode: str = "replace_with_backup",
    primary_entry_name: str | None = None,
    progress_cb: ProgressCB | None = None,
) -> dict[str, Any]:
    """Perform a safe one-tap kernel update with automatic old-entry backup.

    Modes:
      - source_mode: 'local_dir' | 'rpm' | 'online'
      - new_entry_mode:
          'replace_with_backup' -> backup old entry & assets, update primary entry
          'create_new_entry'    -> backup old entry & assets, add new versioned entry
    """
    if new_entry_mode not in ("replace_with_backup", "create_new_entry"):
        raise ValueError(f"Invalid new_entry_mode: {new_entry_mode}")

    entry_name = primary_entry_name or f"chromaos-{codename}.conf"
    entry_path = esp_dir / "loader" / "entries" / entry_name
    if not entry_path.is_file():
        raise FileNotFoundError(f"Primary boot entry not found: {entry_path}")

    with tempfile.TemporaryDirectory(prefix="chroma-kupdate-") as td:
        tmp = pathlib.Path(td)
        _emit(progress_cb, 10, "获取并解压新内核包…")

        if source_mode == "online":
            dl_dir = tmp / "dl"
            dl_dir.mkdir(parents=True, exist_ok=True)
            subprocess.run(
                ["dnf5", "download", "--destdir", str(dl_dir), "kernel-chromaos"],
                check=True,
            )
            rpms = sorted(dl_dir.glob("kernel-chromaos-*.rpm"))
            if not rpms:
                raise FileNotFoundError("dnf5 download returned no kernel-chromaos RPM")
            artifacts = _extract_kernel_rpm(rpms[-1], tmp / "rpm")
        elif source_mode == "rpm":
            if source_path is None:
                raise ValueError("source_path required for source_mode='rpm'")
            artifacts = _extract_kernel_rpm(source_path, tmp / "rpm")
        elif source_mode == "local_dir":
            if source_path is None:
                raise ValueError("source_path required for source_mode='local_dir'")
            artifacts = _load_local_kernel_dir(source_path, tmp)
        else:
            raise ValueError(f"Unknown source_mode: {source_mode}")

        _emit(progress_cb, 25, "校验 ARM64 内核 Image 与 DTB 文件头…")
        verify_arm64_image(artifacts["image"])
        verify_dtb(artifacts["dtb"])

        old_entry = parse_bls_entry(entry_path)
        old_version = old_entry.version
        new_version = artifacts["kver"]
        base_subdir = _asset_subdir(old_entry.linux) or "chromaos"

        _emit(progress_cb, 45, f"备份旧内核并创建备份引导项 ({old_version or 'previous'})…")
        backup_entry = backup_boot_entry(esp_dir, entry_name, copy_assets=True)

        os_updated = False
        if os_rootfs is not None and os_rootfs.is_dir():
            _emit(progress_cb, 65, f"同步新内核模块至系统根分区 ({new_version})…")
            _install_modules_and_boot_into_rootfs(os_rootfs, artifacts)
            os_updated = True

        safe_kver = _safe_slug(new_version)
        if new_entry_mode == "create_new_entry":
            target_subdir = f"{base_subdir}-{safe_kver}"
            active_name = f"chromaos-{codename}-{safe_kver}.conf"
            title_base = board_name or re.sub(r"\s*\(.*\)\s*$", "", old_entry.title).strip() or codename
            new_title = f"{title_base} (ChromaOS {new_version})"
        else:
            target_subdir = base_subdir
            active_name = entry_name
            new_title = old_entry.title

        _emit(progress_cb, 82, f"写入新内核至 ESP/{target_subdir}/…")
        dst_dir = esp_dir / target_subdir
        dst_dir.mkdir(parents=True, exist_ok=True)
        _atomic_copy(artifacts["image"], dst_dir / "Image")
        _atomic_copy(artifacts["dtb"], dst_dir / artifacts["dtb"].name)
        initrd_src = esp_dir / old_entry.initrd.lstrip("/") if old_entry.initrd else None
        initrd_name = initrd_src.name if initrd_src else "initrd.img"
        if new_entry_mode == "create_new_entry" and initrd_src is not None and initrd_src.is_file():
            _atomic_copy(initrd_src, dst_dir / initrd_name)

        _emit(progress_cb, 94, f"更新 Visor 引导项 ({active_name})…")
        active_entry = BlsEntry(
            filename=active_name,
            title=new_title,
            version=new_version,
            architecture=old_entry.architecture or "aa64",
            linux=f"/{target_subdir}/Image",
            initrd=f"/{target_subdir}/{initrd_name}",
            devicetree=f"/{target_subdir}/{artifacts['dtb'].name}",
            options=old_entry.options,
            extras=list(old_entry.extras),
        )
        create_boot_entry(esp_dir, active_name, active_entry, overwrite=True)

        _emit(progress_cb, 100, f"内核更新完成：{new_version}（旧版本已保留为备份引导项）")
        return {
            "old_version": old_version,
            "new_version": new_version,
            "backup_entry": backup_entry.filename,
            "active_entry": active_entry.filename,
            "esp_subdir": target_subdir,
            "os_updated": os_updated,
        }


# ---------------------------------------------------------------------------
# Online OS assembly via native dnf5 --installroot
# ---------------------------------------------------------------------------


def _write_fedora_repos(target_root: pathlib.Path, mirror: dict[str, str]) -> None:
    repo_dir = target_root / "etc" / "yum.repos.d"
    repo_dir.mkdir(parents=True, exist_ok=True)
    fed = mirror["fedora_base"].rstrip("/")
    chr_base = mirror["chromaos_base"].rstrip("/")

    (repo_dir / "fedora-recovery.repo").write_text(
        f"[fedora]\n"
        f"name=Fedora $releasever - $basearch\n"
        f"baseurl={fed}/releases/$releasever/Everything/$basearch/os/\n"
        f"enabled=1\n"
        f"gpgcheck=0\n\n"
        f"[fedora-updates]\n"
        f"name=Fedora $releasever - $basearch - Updates\n"
        f"baseurl={fed}/updates/$releasever/Everything/$basearch/\n"
        f"enabled=1\n"
        f"gpgcheck=0\n",
        encoding="utf-8",
        newline="\n",
    )
    (repo_dir / "chromaos-online.repo").write_text(
        f"[chromaos]\n"
        f"name=ChromaOS $releasever - $basearch\n"
        f"baseurl={chr_base}/rpm/$releasever/$basearch/\n"
        f"enabled=1\n"
        f"gpgcheck=0\n"
        f"priority=10\n",
        encoding="utf-8",
        newline="\n",
    )


def resolve_online_packages(
    editions_data: dict[str, Any],
    board_data: dict[str, Any],
    desktop: str,
    *,
    gaming: bool = False,
) -> list[str]:
    pkgs: list[str] = []
    for group in ("base", desktop):
        info = editions_data.get(group) or {}
        for p in info.get("packages") or []:
            if p not in pkgs:
                pkgs.append(p)
    if gaming:
        for p in (editions_data.get("gaming") or {}).get("packages") or []:
            if p not in pkgs:
                pkgs.append(p)
    board_name = board_data.get("board", "")
    rpm_name = (board_data.get("device_assets") or {}).get("rpm_name", "")
    for extra in (
        "chromaos-release",
        "chromaos-desktop-config",
        "chromaos-vaapi-iris",
        "chromaos-libssc",
        "chromaos-hexagonrpc",
        "chromaos-iio-sensor-proxy",
        "kernel-chromaos",
        f"chromaos-firmware-{board_name}" if board_name else "",
        rpm_name,
    ):
        if extra and extra not in pkgs:
            pkgs.append(extra)
    return pkgs


def assemble_os_online(
    target_mount: pathlib.Path,
    esp_dir: pathlib.Path,
    board_data: dict[str, Any],
    editions_data: dict[str, Any],
    *,
    desktop: str = "kde",
    gaming: bool = True,
    mirror_id: str = "tuna",
    username: str = "chroma",
    password: str = "chromaos",
    hostname: str = "",
    locale: str = "zh_CN.UTF-8",
    timezone: str = "Asia/Shanghai",
    mode: str = "loopback",
    progress_cb: ProgressCB | None = None,
) -> dict[str, Any]:
    """Assemble a fresh ChromaOS 45 system directly on-device via dnf5 --installroot."""
    mirror = next((m for m in MIRRORS if m["id"] == mirror_id), MIRRORS[0])
    release = str((board_data.get("distro") or {}).get("fedora_release", "45"))
    codename = board_data.get("codename", "piano")
    board_title = board_data.get("name", codename)
    host = hostname or f"chromaos-{codename}"

    _emit(progress_cb, 5, "准备在线软件源与安装目录…")
    target_mount.mkdir(parents=True, exist_ok=True)
    _write_fedora_repos(target_mount, mirror)
    pkgs = resolve_online_packages(editions_data, board_data, desktop, gaming=gaming)

    _emit(progress_cb, 15, f"正在通过 dnf5 在线安装 {len(pkgs)} 个软件包…")
    cmd = [
        "dnf5",
        f"--installroot={target_mount}",
        f"--releasever={release}",
        "install",
        "-y",
        "--setopt=install_weak_deps=False",
        *pkgs,
    ]
    proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    assert proc.stdout is not None
    lines_seen = 0
    for line in proc.stdout:
        lines_seen += 1
        if lines_seen % 15 == 0:
            pct = min(78, 15 + lines_seen // 25)
            _emit(progress_cb, pct, line.strip()[:120])
    if proc.wait() != 0:
        raise RuntimeError(f"dnf5 --installroot exited with status {proc.returncode}")

    _emit(progress_cb, 82, "配置主机名、时区、语言与用户账户…")
    _atomic_write_text(target_mount / "etc" / "hostname", host + "\n")
    _atomic_write_text(target_mount / "etc" / "locale.conf", f"LANG={locale}\n")
    tz_src = target_mount / "usr" / "share" / "zoneinfo" / timezone
    tz_dst = target_mount / "etc" / "localtime"
    if tz_src.exists():
        if tz_dst.exists() or tz_dst.is_symlink():
            tz_dst.unlink()
        tz_dst.symlink_to(f"/usr/share/zoneinfo/{timezone}")

    subprocess.run(
        ["chroot", str(target_mount), "useradd", "-m", "-G", "wheel", "-s", "/bin/bash", username],
        check=False,
    )
    subprocess.run(
        ["chroot", str(target_mount), "chpasswd"],
        input=f"{username}:{password}\nroot:{password}\n",
        text=True,
        check=False,
    )

    _emit(progress_cb, 90, "更新 ESP 内核与 Visor 引导项（自动备份旧项）…")
    entry_name = f"chromaos-{codename}.conf"
    backup_name = ""
    if (esp_dir / "loader" / "entries" / entry_name).is_file():
        b_ent = backup_boot_entry(esp_dir, entry_name, copy_assets=True)
        backup_name = b_ent.filename

    esp_subdir = (board_data.get("boot") or {}).get("esp_subdir", "chromaos")
    dst_dir = esp_dir / esp_subdir
    dst_dir.mkdir(parents=True, exist_ok=True)
    k_imgs = sorted((target_mount / "boot").glob("vmlinuz-*"))
    if k_imgs:
        _atomic_copy(k_imgs[-1], dst_dir / "Image")
    dtbs = sorted((target_mount / "boot").rglob("*.dtb"))
    dtb_name = dtbs[-1].name if dtbs else pathlib.Path(board_data["kernel"]["dtb"]).name
    if dtbs:
        _atomic_copy(dtbs[-1], dst_dir / dtb_name)
    kver = k_imgs[-1].name.replace("vmlinuz-", "", 1) if k_imgs else board_data["kernel"]["version"]

    cmdline = list((board_data.get("boot") or {}).get("cmdline") or ["rw", "selinux=0"])
    if mode == "loopback":
        partlabel = (board_data.get("boot") or {}).get("partlabel", "linux")
        img_rel = (board_data.get("boot") or {}).get("image_relpath", "/chromaos/chromaos-fedora.img")
        cmdline += [f"chroma.partlabel={partlabel}", f"chroma.img={img_rel}", "chroma.rootpart=0"]
    else:
        label = (board_data.get("image") or {}).get("label", "chromaos-root")
        cmdline.append(f"chroma.rootdev=PARTLABEL={label}")

    entry = BlsEntry(
        filename=entry_name,
        title=f"{board_title} (ChromaOS {release} {desktop.upper()})",
        version=kver,
        architecture="aa64",
        linux=f"/{esp_subdir}/Image",
        initrd=f"/{esp_subdir}/initrd.img",
        devicetree=f"/{esp_subdir}/{dtb_name}",
        options=" ".join(cmdline),
    )
    create_boot_entry(esp_dir, entry_name, entry, overwrite=True)

    _emit(progress_cb, 100, "在线组装完成，可直接重启进入新系统")
    return {
        "desktop": desktop,
        "gaming": gaming,
        "kernel": kver,
        "entry": entry_name,
        "backup_entry": backup_name,
        "packages_count": len(pkgs),
    }


# ---------------------------------------------------------------------------
# Device discovery & maintenance utilities
# ---------------------------------------------------------------------------


def find_partition_by_label(labels: tuple[str, ...]) -> pathlib.Path | None:
    block_root = pathlib.Path("/sys/class/block")
    if not block_root.is_dir():
        return None
    wanted = {l.lower() for l in labels}
    for dev in sorted(block_root.iterdir()):
        uevent = dev / "uevent"
        if not uevent.is_file():
            continue
        props: dict[str, str] = {}
        for line in uevent.read_text(encoding="utf-8", errors="ignore").splitlines():
            if "=" in line:
                k, v = line.split("=", 1)
                props[k] = v
        pname = props.get("PARTNAME", "").lower()
        if pname in wanted and "DEVNAME" in props:
            cand = pathlib.Path("/dev") / props["DEVNAME"]
            if cand.exists():
                return cand
    return None


def discover_esp(mount_point: pathlib.Path = pathlib.Path("/mnt/esp")) -> pathlib.Path | None:
    for cand in (pathlib.Path("/boot/efi"), pathlib.Path("/efi"), mount_point):
        if (cand / "loader" / "entries").is_dir():
            return cand
    if os.geteuid() != 0:
        return None
    dev = find_partition_by_label(("esp", "efi", "efi-system"))
    if dev is None:
        return None
    mount_point.mkdir(parents=True, exist_ok=True)
    proc = subprocess.run(["mount", "-t", "vfat", str(dev), str(mount_point)], capture_output=True)
    if proc.returncode == 0 and (mount_point / "loader" / "entries").is_dir():
        return mount_point
    return None


def scan_wifi() -> list[dict[str, Any]]:
    if not shutil.which("nmcli"):
        return []
    proc = subprocess.run(
        ["nmcli", "-t", "-f", "IN-USE,SSID,SIGNAL,SECURITY", "dev", "wifi", "list", "--rescan", "yes"],
        capture_output=True,
        text=True,
        check=False,
    )
    seen: set[str] = set()
    results: list[dict[str, Any]] = []
    for line in proc.stdout.splitlines():
        parts = line.split(":")
        if len(parts) < 4:
            continue
        ssid = parts[1].strip()
        if not ssid or ssid in seen:
            continue
        seen.add(ssid)
        results.append({
            "active": parts[0].strip() == "*",
            "ssid": ssid,
            "signal": int(parts[2]) if parts[2].isdigit() else 0,
            "security": parts[3].strip(),
        })
    results.sort(key=lambda x: (not x["active"], -x["signal"]))
    return results


def connect_wifi(ssid: str, password: str = "") -> tuple[bool, str]:
    if not shutil.which("nmcli"):
        return False, "nmcli 不可用"
    cmd = ["nmcli", "dev", "wifi", "connect", ssid]
    if password:
        cmd += ["password", password]
    proc = subprocess.run(cmd, capture_output=True, text=True, check=False)
    return proc.returncode == 0, (proc.stdout + proc.stderr).strip()


def benchmark_mirrors() -> list[dict[str, Any]]:
    results: list[dict[str, Any]] = []
    for m in MIRRORS:
        url = f"{m['fedora_base'].rstrip('/')}/releases/45/"
        t0 = time.monotonic()
        ok = False
        ms = 9999
        try:
            req = urllib.request.Request(url, method="HEAD")
            with urllib.request.urlopen(req, timeout=4) as resp:
                ok = resp.status < 400
                ms = int((time.monotonic() - t0) * 1000)
        except Exception:
            ok = False
        results.append({**m, "ok": ok, "latency_ms": ms})
    results.sort(key=lambda x: (not x["ok"], x["latency_ms"]))
    return results


def toggle_ssh(enable: bool) -> dict[str, Any]:
    pin = f"{random.SystemRandom().randint(0, 999999):06d}"
    if enable:
        if os.geteuid() == 0:
            subprocess.run(["chpasswd"], input=f"root:{pin}\n", text=True, check=False)
            subprocess.run(["systemctl", "start", "sshd"], check=False)
        return {"enabled": True, "pin": pin}
    if os.geteuid() == 0:
        subprocess.run(["systemctl", "stop", "sshd"], check=False)
    return {"enabled": False, "pin": ""}


def check_and_repair_fs(target: pathlib.Path) -> str:
    if not shutil.which("e2fsck"):
        return "e2fsck 未安装"
    proc = subprocess.run(["e2fsck", "-pf", str(target)], capture_output=True, text=True, check=False)
    return (proc.stdout + proc.stderr).strip() or f"e2fsck exited {proc.returncode}"


def export_diagnostic_logs(out_dir: pathlib.Path) -> pathlib.Path:
    out_dir.mkdir(parents=True, exist_ok=True)
    ts = datetime.datetime.now().strftime("%Y%m%d-%H%M%S")
    archive = out_dir / f"chroma-recovery-logs-{ts}.tar.zst"
    with tempfile.TemporaryDirectory(prefix="chroma-logs-") as td:
        stage = pathlib.Path(td)
        for name, cmd in (
            ("dmesg.txt", ["dmesg"]),
            ("journal.txt", ["journalctl", "-b", "--no-pager"]),
            ("lsblk.txt", ["lsblk", "-o", "NAME,SIZE,FSTYPE,LABEL,PARTLABEL,MOUNTPOINT"]),
            ("ip.txt", ["ip", "addr"]),
        ):
            if shutil.which(cmd[0]):
                proc = subprocess.run(cmd, capture_output=True, text=True, check=False)
                (stage / name).write_text(proc.stdout + proc.stderr, encoding="utf-8", newline="\n")
        subprocess.run(["tar", "--zstd", "-cf", str(archive), "-C", str(stage), "."], check=True)
    return archive


def load_json_if_exists(path: pathlib.Path, default: Any) -> Any:
    if path.is_file():
        return json.loads(path.read_text(encoding="utf-8"))
    return default
