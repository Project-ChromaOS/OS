#!/usr/bin/env python3
"""Shared helpers for ChromaOS Fedora 45 builder scripts."""
from __future__ import annotations

import json
import os
import pathlib
import platform
import re
import shutil
import subprocess
import tarfile
import urllib.request
from contextlib import contextmanager
from typing import Any

import yaml

REPO_ROOT = pathlib.Path(__file__).resolve().parent.parent
DEFAULT_FEDORA_MIRROR = os.environ.get(
    "FEDORA_MIRROR",
    "https://mirrors.tuna.tsinghua.edu.cn/fedora",
)
CONTAINER_TEMPLATE = "Fedora-Container-Base-Generic-45-1.4.{arch}.oci.tar.xz"
QEMU_AARCH64 = "/usr/bin/qemu-aarch64-static"


def load_yaml(path: pathlib.Path) -> dict[str, Any]:
    with open(path, "r", encoding="utf-8") as fh:
        data = yaml.safe_load(fh)
    if not isinstance(data, dict):
        raise ValueError(f"Expected mapping in {path}")
    return data


def load_board(board: str) -> dict[str, Any]:
    path = REPO_ROOT / "boards" / f"{board}.yaml"
    if not path.is_file():
        raise FileNotFoundError(f"Board manifest not found: {path}")
    return load_yaml(path)


def load_edition(name: str, extra_profile: str | None = None) -> dict[str, Any]:
    """Resolve edition YAML including single-level inheritance and optional add-on."""
    path = REPO_ROOT / "editions" / f"{name}.yaml"
    if not path.is_file():
        raise FileNotFoundError(f"Edition not found: {path}")
    ed = load_yaml(path)

    merged: dict[str, Any] = {
        "name": ed.get("name", name),
        "default_target": "multi-user.target",
        "packages": [],
        "optional_packages": [],
        "systemd_enable": [],
        "systemd_disable": [],
    }

    chain: list[dict[str, Any]] = []
    if ed.get("inherits"):
        chain.append(load_yaml(REPO_ROOT / "editions" / f"{ed['inherits']}.yaml"))
    chain.append(ed)
    if extra_profile and extra_profile not in ("base", name):
        extra_path = REPO_ROOT / "editions" / f"{extra_profile}.yaml"
        if not extra_path.is_file():
            raise FileNotFoundError(f"Profile edition not found: {extra_path}")
        chain.append(load_yaml(extra_path))

    for item in chain:
        if item.get("default_target"):
            merged["default_target"] = item["default_target"]
        for key in ("packages", "optional_packages", "systemd_enable", "systemd_disable"):
            for val in item.get(key) or []:
                if val not in merged[key]:
                    merged[key].append(val)
    return merged


def run(cmd: list[str], *, check: bool = True, env: dict[str, str] | None = None) -> subprocess.CompletedProcess[str]:
    print("+", " ".join(cmd), flush=True)
    return subprocess.run(cmd, check=check, env=env, text=True)


def ensure_binfmt_aarch64() -> None:
    """Register qemu-aarch64-static with binfmt_misc if not yet registered."""
    reg_file = pathlib.Path("/proc/sys/fs/binfmt_misc/qemu-aarch64")
    if reg_file.exists():
        return
    if not pathlib.Path(QEMU_AARCH64).exists():
        raise RuntimeError(f"{QEMU_AARCH64} missing; install qemu-user-static")
    magic = (
        r":qemu-aarch64:M::\x7fELF\x02\x01\x01\x00\x00\x00\x00\x00\x00\x00\x00\x00"
        r"\x02\x00\xb7\x00:\xff\xff\xff\xff\xff\xff\xff\x00\xff\xff\xff\xff\xff\xff"
        rf"\xff\xff\xfe\xff\xff\xff:{QEMU_AARCH64}:F"
    )
    with open("/proc/sys/fs/binfmt_misc/register", "w", encoding="ascii") as fh:
        fh.write(magic)


def download_container_base(cache_dir: pathlib.Path, release: str = "45", arch: str = "aarch64") -> pathlib.Path:
    cache_dir.mkdir(parents=True, exist_ok=True)
    fname = CONTAINER_TEMPLATE.format(arch=arch)
    target = cache_dir / fname
    if target.is_file() and target.stat().st_size > 10_000_000:
        return target
    url = f"{DEFAULT_FEDORA_MIRROR.rstrip('/')}/releases/{release}/Container/{arch}/images/{fname}"
    print(f"Downloading {url} -> {target}", flush=True)
    tmp = target.with_suffix(".part")
    urllib.request.urlretrieve(url, tmp)
    tmp.replace(target)
    return target


def extract_oci_rootfs(oci_tar_xz: pathlib.Path, dest: pathlib.Path) -> None:
    """Extract all OCI layers from Fedora's .oci.tar.xz into dest."""
    if dest.exists():
        shutil.rmtree(dest)
    dest.mkdir(parents=True, exist_ok=True)

    stage = dest.parent / f".oci-stage-{dest.name}"
    if stage.exists():
        shutil.rmtree(stage)
    stage.mkdir(parents=True, exist_ok=True)
    try:
        run(["tar", "-xf", str(oci_tar_xz), "-C", str(stage)])
        manifest_path = stage / "manifest.json"
        layers: list[str] = []
        if manifest_path.is_file():
            manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
            layers = manifest[0]["Layers"]
        else:
            index = json.loads((stage / "index.json").read_text(encoding="utf-8"))
            digest = index["manifests"][0]["digest"].split(":", 1)[1]
            m_obj = json.loads((stage / "blobs" / "sha256" / digest).read_text(encoding="utf-8"))
            layers = ["blobs/sha256/" + l["digest"].split(":", 1)[1] for l in m_obj["layers"]]

        for layer in layers:
            layer_path = stage / layer
            run(["tar", "--numeric-owner", "-xpf", str(layer_path), "-C", str(dest)])
    finally:
        shutil.rmtree(stage, ignore_errors=True)


def host_builder_arch() -> str:
    m = platform.machine()
    return "x86_64" if m in ("x86_64", "AMD64") else "aarch64"


@contextmanager
def chroot_mounts(rootfs: pathlib.Path, extra_binds: list[tuple[pathlib.Path, str]] | None = None, *, with_qemu: bool = True):
    """Mount proc/sys/dev/resolv.conf and optional host dirs cleanly for chroot."""
    if with_qemu:
        ensure_binfmt_aarch64()
        qemu_dst = rootfs / QEMU_AARCH64.lstrip("/")
        if pathlib.Path(QEMU_AARCH64).exists() and not qemu_dst.exists():
            qemu_dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(QEMU_AARCH64, qemu_dst)

    resolv_dst = rootfs / "etc" / "resolv.conf"
    resolv_bak = None
    if resolv_dst.is_symlink() or resolv_dst.exists():
        resolv_bak = rootfs / "etc" / "resolv.conf.chromaos-bak"
        resolv_dst.rename(resolv_bak)
    shutil.copy2("/etc/resolv.conf", resolv_dst)

    mounted: list[pathlib.Path] = []
    try:
        for fstype, rel, opts in [
            ("proc", "proc", []),
            ("sysfs", "sys", []),
            ("devtmpfs", "dev", []),
            ("devpts", "dev/pts", []),
            ("tmpfs", "run", []),
        ]:
            mp = rootfs / rel
            mp.mkdir(parents=True, exist_ok=True)
            cmd = ["mount", "-t", fstype] + opts + [fstype, str(mp)]
            run(cmd)
            mounted.append(mp)

        for src, rel in extra_binds or []:
            mp = rootfs / rel.lstrip("/")
            mp.mkdir(parents=True, exist_ok=True)
            run(["mount", "--bind", str(src), str(mp)])
            mounted.append(mp)

        yield
    finally:
        for mp in reversed(mounted):
            subprocess.run(["umount", "-lf", str(mp)], check=False)
        if resolv_bak is not None:
            if resolv_dst.exists() or resolv_dst.is_symlink():
                resolv_dst.unlink()
            resolv_bak.rename(resolv_dst)


def chroot_exec(rootfs: pathlib.Path, script_or_args: list[str], *, check: bool = True) -> subprocess.CompletedProcess[str]:
    env = {
        "PATH": "/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin",
        "LANG": "C.UTF-8",
        "LC_ALL": "C.UTF-8",
        "HOME": "/root",
    }
    return run(["chroot", str(rootfs)] + script_or_args, check=check, env=env)


def configure_fedora_mirror_repos(rootfs: pathlib.Path) -> None:
    """Point Fedora repos to direct mirror, disable slow openh264, and speed up dnf5."""
    dnf_conf = rootfs / "etc" / "dnf" / "dnf.conf"
    if dnf_conf.is_file():
        cfg_txt = dnf_conf.read_text(encoding="utf-8")
        if "max_parallel_downloads" not in cfg_txt:
            dnf_conf.write_text(
                cfg_txt.rstrip() + "\nmax_parallel_downloads=8\ntimeout=15\n",
                encoding="utf-8",
            )

    if not DEFAULT_FEDORA_MIRROR:
        return
    mirror = DEFAULT_FEDORA_MIRROR.rstrip("/")
    repo_files: list[pathlib.Path] = []
    for rel_dir in ("etc/yum.repos.d", "etc/distro.repos.d", "usr/share/dnf5/repos.d"):
        d = rootfs / rel_dir
        if d.is_dir():
            repo_files.extend(d.glob("fedora*.repo"))
    for repo_file in repo_files:
        text = repo_file.read_text(encoding="utf-8")
        if "cisco" in repo_file.name:
            repo_file.write_text(re.sub(r"enabled\s*=\s*1", "enabled=0", text), encoding="utf-8")
            continue
        if "metalink=" not in text:
            continue
        lines = []
        for line in text.splitlines():
            if line.startswith("metalink=") and "fedora-updates" not in repo_file.name:
                lines.append(f"# {line}")
                lines.append(f"baseurl={mirror}/releases/$releasever/Everything/$basearch/os/")
            elif line.startswith("metalink=") and repo_file.name == "fedora-updates.repo":
                lines.append(f"# {line}")
                lines.append(f"baseurl={mirror}/updates/$releasever/Everything/$basearch/")
            else:
                lines.append(line)
        repo_file.write_text("\n".join(lines) + "\n", encoding="utf-8")

    override_dir = rootfs / "etc" / "dnf" / "repos.override.d"
    override_dir.mkdir(parents=True, exist_ok=True)
    (override_dir / "99-chromaos-mirror.repo").write_text(
        "[fedora]\n"
        "metalink=\n"
        f"baseurl={mirror}/releases/$releasever/Everything/$basearch/os/\n\n"
        "[updates]\n"
        "metalink=\n"
        f"baseurl={mirror}/updates/$releasever/Everything/$basearch/\n",
        encoding="utf-8",
    )


DENIAL_MOBILE_SERVICE_UNIT = """\
[Unit]
Description=Denial Mobile graphical session
ConditionPathExists=/etc/systemd/system/denial-mobile.service.d/user.conf
After=systemd-logind.service systemd-user-sessions.service dbus.service systemd-udev-trigger.service plymouth-quit-wait.service
After=getty@tty1.service kmsconvt@tty1.service
Conflicts=getty@tty1.service kmsconvt@tty1.service
StartLimitIntervalSec=120
StartLimitBurst=5

[Service]
Type=simple
PAMName=login
TTYPath=/dev/tty1
TTYReset=yes
TTYVHangup=yes
TTYVTDisallocate=yes
StandardInput=tty-fail
StandardOutput=journal
StandardError=journal
UtmpIdentifier=tty1
UtmpMode=user
WorkingDirectory=~
Environment=XDG_SESSION_TYPE=wayland
Environment=XDG_SESSION_CLASS=user
Environment=XDG_SESSION_DESKTOP=Denial
Environment=XDG_CURRENT_DESKTOP=Denial
Environment=LIBSEAT_BACKEND=logind
EnvironmentFile=-/etc/denial/session.conf
CacheDirectory=denial
CacheDirectoryMode=0700
Environment=DENIAL_GPU_CACHE_DIR=/var/cache/denial
ExecStart=/usr/bin/denial-session
AmbientCapabilities=CAP_SYS_NICE
LimitRTPRIO=10
Restart=on-failure
RestartSec=1
TimeoutStopSec=15

[Install]
WantedBy=graphical.target
Alias=display-manager.service
"""


def configure_fcitx5_user(config_home: pathlib.Path, data_home: pathlib.Path) -> None:
    """Seed native Wayland fcitx5 + Simplified Chinese Rime defaults."""
    env_dir = config_home / "environment.d"
    env_dir.mkdir(parents=True, exist_ok=True)
    (env_dir / "60-chromaos-im.conf").write_text("XMODIFIERS=@im=fcitx\n", encoding="utf-8")

    fcitx_dir = config_home / "fcitx5"
    fcitx_dir.mkdir(parents=True, exist_ok=True)
    (fcitx_dir / "profile").write_text(
        "[Groups/0]\n"
        "Name=Default\n"
        "Default Layout=us\n"
        "DefaultIM=keyboard-us\n\n"
        "[Groups/0/Items/0]\n"
        "Name=keyboard-us\n"
        "Layout=\n\n"
        "[Groups/0/Items/1]\n"
        "Name=rime\n"
        "Layout=\n\n"
        "[GroupOrder]\n"
        "0=Default\n",
        encoding="utf-8",
    )

    rime_dir = data_home / "fcitx5" / "rime"
    rime_dir.mkdir(parents=True, exist_ok=True)
    (rime_dir / "default.custom.yaml").write_text(
        "patch:\n"
        "  schema_list:\n"
        "    - schema: pinyin_simp\n"
        "    - schema: luna_pinyin_simp\n",
        encoding="utf-8",
    )


def configure_denial_mobile_session(root: pathlib.Path, username: str, *, autologin: bool = True) -> None:
    """Configure Denial Mobile shell profile and PAM login user session under root."""
    session_conf = root / "etc" / "denial" / "session.conf"
    session_conf.parent.mkdir(parents=True, exist_ok=True)
    managed_keys = (
        "DENIAL_SHELL_PROFILE",
        "DENIAL_CPU_PLACEMENT",
        "DENIAL_UI_CPU_MIN",
        "DENIAL_RENDER_AHEAD",
        "DENIAL_NO_SIM_PIN",
        "TERMINAL",
        "XMODIFIERS",
    )
    existing_lines: list[str] = []
    if session_conf.is_file():
        for line in session_conf.read_text(encoding="utf-8", errors="ignore").splitlines():
            if line.strip() == "# --- ChromaOS Denial Mobile defaults ---":
                continue
            if any(line.startswith(f"{k}=") or line.startswith(f"export {k}=") for k in managed_keys):
                continue
            existing_lines.append(line)
    defaults_block = [
        "# --- ChromaOS Denial Mobile defaults ---",
        "DENIAL_SHELL_PROFILE=mobile",
        "DENIAL_CPU_PLACEMENT=1",
        "DENIAL_UI_CPU_MIN=1024",
        "DENIAL_RENDER_AHEAD=1",
        "DENIAL_NO_SIM_PIN=1",
        "TERMINAL=kitty",
        "XMODIFIERS=@im=fcitx",
    ]
    merged = "\n".join(existing_lines).rstrip()
    content = f"{merged}\n\n" if merged else ""
    session_conf.write_text(content + "\n".join(defaults_block) + "\n", encoding="utf-8")

    packaged_unit = root / "usr" / "lib" / "systemd" / "system" / "denial-mobile.service"
    etc_unit = root / "etc" / "systemd" / "system" / "denial-mobile.service"
    if packaged_unit.is_file():
        target_unit = "/usr/lib/systemd/system/denial-mobile.service"
    else:
        etc_unit.parent.mkdir(parents=True, exist_ok=True)
        etc_unit.write_text(DENIAL_MOBILE_SERVICE_UNIT, encoding="utf-8")
        target_unit = "/etc/systemd/system/denial-mobile.service"

    dropin_dir = root / "etc" / "systemd" / "system" / "denial-mobile.service.d"
    dropin_dir.mkdir(parents=True, exist_ok=True)
    exec_cmd = "/usr/bin/denial-session" if autologin else "/usr/bin/denial-session --start-locked"
    (dropin_dir / "user.conf").write_text(
        f"[Service]\nUser={username}\nExecStart=\nExecStart={exec_cmd}\n",
        encoding="utf-8",
    )

    etc_systemd = root / "etc" / "systemd" / "system"
    wants_dir = etc_systemd / "graphical.target.wants"
    wants_dir.mkdir(parents=True, exist_ok=True)
    for stale in (wants_dir / "greetd.service", etc_systemd / "display-manager.service", wants_dir / "denial-mobile.service"):
        if stale.is_symlink() or stale.exists():
            stale.unlink()
    (wants_dir / "denial-mobile.service").symlink_to(target_unit)
    (etc_systemd / "display-manager.service").symlink_to(target_unit)
