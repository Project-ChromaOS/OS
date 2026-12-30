#!/usr/bin/env python3
"""Bootstrap a ChromaOS Fedora 45 aarch64 rootfs using dnf5 and local ChromaOS RPMs."""
from __future__ import annotations

import argparse
import os
import pathlib
import shutil
import sys

REPO_ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT / "tools"))

from common import (
    QEMU_AARCH64,
    chroot_exec,
    chroot_mounts,
    configure_denial_mobile_session,
    configure_fcitx5_user,
    configure_fedora_mirror_repos,
    download_container_base,
    ensure_binfmt_aarch64,
    extract_oci_rootfs,
    host_builder_arch,
    load_board,
    load_edition,
)


def write_local_repo_file(rootfs: pathlib.Path, mount_point: str) -> pathlib.Path:
    repo_file = rootfs / "etc" / "yum.repos.d" / "chromaos-build-local.repo"
    repo_file.write_text(
        f"[chromaos-local]\n"
        f"name=ChromaOS Local Build Repo\n"
        f"baseurl=file://{mount_point}\n"
        f"enabled=1\n"
        f"gpgcheck=0\n"
        f"priority=10\n",
        encoding="utf-8",
    )
    return repo_file


def _enable_all_install_langs(root: pathlib.Path) -> None:
    """Keep all RPM translations (e.g. zh_CN) instead of container base's en_US-only macro."""
    macro = root / "etc" / "rpm" / "macros.image-language-conf"
    macro.parent.mkdir(parents=True, exist_ok=True)
    macro.write_text("%_install_langs all\n", encoding="utf-8")


def bootstrap_rootfs(
    board_name: str,
    desktop: str,
    profile: str | None,
    work_dir: pathlib.Path,
    repo_dir: pathlib.Path,
    *,
    clean: bool = False,
) -> pathlib.Path:
    board = load_board(board_name)
    edition = load_edition(desktop, profile)
    release = str(board["distro"]["fedora_release"])
    hostname = board["distro"].get("hostname", f"chromaos-{board['codename']}")
    username = board["distro"].get("default_user", "chroma")
    locale = board["distro"].get("locale", "zh_CN.UTF-8")
    timezone = board["distro"].get("timezone", "Asia/Shanghai")
    mirror_preset = board["distro"].get("mirror_preset", "")

    rootfs = work_dir / f"rootfs-{board_name}-{desktop}"
    if rootfs.exists():
        if clean:
            shutil.rmtree(rootfs)
        else:
            print(f"Reusing existing rootfs at {rootfs} (pass --clean to rebuild)")

    if not rootfs.exists():
        oci = download_container_base(work_dir / "downloads", release=release)
        extract_oci_rootfs(oci, rootfs)

    configure_fedora_mirror_repos(rootfs)
    _enable_all_install_langs(rootfs)
    local_repo_file = write_local_repo_file(rootfs, "/chromaos-repo")

    if desktop == "recovery":
        chromaos_pkgs = [
            "chromaos-release",
            "chromaos-recovery",
            "mesa-filesystem",
            "mesa-libgbm",
            "mesa-libEGL",
            "mesa-libGL",
            "mesa-dri-drivers",
            "kernel-chromaos",
            f"chromaos-firmware-{board_name}",
            board["device_assets"]["rpm_name"],
        ]
    else:
        chromaos_pkgs = [
            "chromaos-release",
            "chromaos-desktop-config",
            "chromaos-vaapi-iris",
            "chromaos-libssc",
            "chromaos-hexagonrpc",
            "chromaos-iio-sensor-proxy",
            "mesa-filesystem",
            "mesa-libgbm",
            "mesa-libEGL",
            "mesa-libGL",
            "mesa-dri-drivers",
            "mesa-vulkan-drivers",
            "kernel-chromaos",
            f"chromaos-firmware-{board_name}",
            board["device_assets"]["rpm_name"],
        ]
        if desktop == "oobe":
            chromaos_pkgs.append("chromaos-firstboot")

    use_host_dnf = (host_builder_arch() == "x86_64")
    if use_host_dnf:
        host_dnf_root = work_dir / f"rpmbuilder-f{release}-x86_64"
        if not (host_dnf_root / ".chromaos-rpmbuilder-ready").is_file():
            oci_x86 = download_container_base(work_dir / "downloads", release=release, arch="x86_64")
            extract_oci_rootfs(oci_x86, host_dnf_root)
        configure_fedora_mirror_repos(host_dnf_root)
        _enable_all_install_langs(host_dnf_root)
        ensure_binfmt_aarch64()
        qemu_in_target = rootfs / QEMU_AARCH64.lstrip("/")
        qemu_in_target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(QEMU_AARCH64, qemu_in_target)

    try:
        denial_repo_src = REPO_ROOT / "rpm" / "sources" / "chromaos-release" / "denial.repo"
        denial_key_src = REPO_ROOT / "rpm" / "sources" / "chromaos-release" / "RPM-GPG-KEY-denial"
        denial_cache_dir = work_dir / "denial-local"
        has_denial_cache = (denial_cache_dir / "repodata" / "repomd.xml").is_file()
        host_denial_files: list[pathlib.Path] = []
        if use_host_dnf:
            write_local_repo_file(host_dnf_root, "/chromaos-repo")
            binds = [
                (repo_dir.resolve(), "/chromaos-repo"),
                (rootfs.resolve(), "/target-rootfs"),
                (pathlib.Path("/proc"), "/target-rootfs/proc"),
                (pathlib.Path("/sys"), "/target-rootfs/sys"),
                (pathlib.Path("/dev"), "/target-rootfs/dev"),
            ]
            if has_denial_cache:
                binds.append((denial_cache_dir.resolve(), "/denial-local"))
                local_denial_repo = host_dnf_root / "etc" / "yum.repos.d" / "denial-build-local.repo"
                local_denial_repo.write_text(
                    "[denial-local]\n"
                    "name=Denial Cached Build Repo\n"
                    "baseurl=file:///denial-local\n"
                    "enabled=1\n"
                    "gpgcheck=0\n"
                    "priority=5\n",
                    encoding="utf-8",
                )
                host_denial_files.append(local_denial_repo)
            elif denial_repo_src.is_file() and denial_key_src.is_file():
                dst_repo = host_dnf_root / "etc" / "yum.repos.d" / "denial.repo"
                dst_key = host_dnf_root / "etc" / "pki" / "rpm-gpg" / "RPM-GPG-KEY-denial"
                dst_repo.parent.mkdir(parents=True, exist_ok=True)
                dst_key.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(denial_repo_src, dst_repo)
                shutil.copy2(denial_key_src, dst_key)
                host_denial_files.extend([dst_repo, dst_key])
            with chroot_mounts(host_dnf_root, extra_binds=binds, with_qemu=False):
                base_dnf = [
                    "dnf5",
                    "--installroot=/target-rootfs",
                    "--use-host-config",
                    f"--releasever={release}",
                    "--forcearch=aarch64",
                ]
                chroot_exec(host_dnf_root, [*base_dnf, "makecache", "--refresh"])
                req_pkgs = edition["packages"] + chromaos_pkgs
                chroot_exec(host_dnf_root, [*base_dnf, "install", "-y", "--allowerasing", *req_pkgs])
                if edition["optional_packages"]:
                    chroot_exec(
                        host_dnf_root,
                        [
                            *base_dnf,
                            "install",
                            "-y",
                            "--skip-unavailable",
                            "--setopt=install_weak_deps=False",
                            *edition["optional_packages"],
                        ],
                        check=False,
                    )
                chroot_exec(host_dnf_root, [*base_dnf, "clean", "all"])
            (host_dnf_root / "etc" / "yum.repos.d" / "chromaos-build-local.repo").unlink(missing_ok=True)
            for p in host_denial_files:
                p.unlink(missing_ok=True)

        with chroot_mounts(rootfs, extra_binds=[(repo_dir.resolve(), "/chromaos-repo")]):
            if not use_host_dnf:
                chroot_exec(rootfs, ["dnf5", "makecache", "--refresh"])
                req_pkgs = edition["packages"] + chromaos_pkgs
                chroot_exec(rootfs, ["dnf5", "install", "-y", "--allowerasing", *req_pkgs])
                if edition["optional_packages"]:
                    chroot_exec(
                        rootfs,
                        [
                            "dnf5",
                            "install",
                            "-y",
                            "--skip-unavailable",
                            "--setopt=install_weak_deps=False",
                            *edition["optional_packages"],
                        ],
                        check=False,
                    )

            # System configuration inside chroot
            for key_name in ("RPM-GPG-KEY-chromaos", "RPM-GPG-KEY-denial"):
                key_path = rootfs / "etc" / "pki" / "rpm-gpg" / key_name
                if key_path.is_file():
                    chroot_exec(rootfs, ["rpm", "--import", f"/etc/pki/rpm-gpg/{key_name}"], check=False)
            (rootfs / "etc" / "hostname").write_text(f"{hostname}\n", encoding="utf-8")
            (rootfs / "mnt" / "chroma_host").mkdir(parents=True, exist_ok=True)
            (rootfs / "etc" / "fstab").write_text(
                "LABEL=chromaos-root  /  ext4  defaults,noatime  0  1\n",
                encoding="utf-8",
            )
            if desktop != "oobe":
                is_zh = locale.startswith("zh")
                lang_list = "zh_CN:zh" if is_zh else "en_US:en"
                lang_short = "zh_CN" if is_zh else "en_US"
                (rootfs / "etc" / "locale.conf").write_text(
                    f"LANG={locale}\nLANGUAGE={lang_list}\nLC_MESSAGES={locale}\n",
                    encoding="utf-8",
                )
                zone_file = rootfs / "usr" / "share" / "zoneinfo" / timezone
                if zone_file.is_file():
                    localtime = rootfs / "etc" / "localtime"
                    if localtime.is_symlink() or localtime.exists():
                        localtime.unlink()
                    localtime.symlink_to(f"../usr/share/zoneinfo/{timezone}")

            # Create default sudo user cleanly if absent
            user_cmd = (
                f"id -u {username} >/dev/null 2>&1 || "
                f"useradd -m -G wheel,video,render,audio,input -s /bin/bash {username}; "
                f"echo '{username}:chromaos' | chpasswd; "
                f"echo 'root:chromaos' | chpasswd"
            )
            chroot_exec(rootfs, ["bash", "-c", user_cmd])

            if desktop == "kde":
                is_zh = locale.startswith("zh")
                lang_short = "zh_CN" if is_zh else "en_US"
                plasma_locale_txt = f"[Formats]\nLANG={locale}\n\n[Translations]\nLANGUAGE={lang_short}\n"
                for cfg_parent in (
                    rootfs / "etc" / "skel" / ".config",
                    rootfs / "home" / username / ".config",
                ):
                    cfg_parent.mkdir(parents=True, exist_ok=True)
                    (cfg_parent / "plasma-localerc").write_text(plasma_locale_txt, encoding="utf-8")
                chroot_exec(rootfs, ["chown", "-R", f"{username}:{username}", f"/home/{username}/.config"])

            # Enable/disable systemd units & default target
            for unit in edition["systemd_enable"] + [
                "piano-early-drm",
                "piano-rtc-sync",
                "piano-bt-addr",
                "piano-wifi-mac",
                "piano-adsp-sensors",
                "piano-backlight-floor",
                "piano-touchd",
                "piano-irq-affinity",
                "piano-perf-tune",
                "piano-perfd",
                "zikway-xbox-remap",
                "chromaos-flatpak-flathub",
            ]:
                chroot_exec(rootfs, ["systemctl", "enable", f"{unit}.service"], check=False)

            if (rootfs / "usr" / "bin" / "flatpak").is_file():
                chroot_exec(
                    rootfs,
                    [
                        "flatpak",
                        "remote-add",
                        "--system",
                        "--if-not-exists",
                        "flathub",
                        "https://dl.flathub.org/repo/flathub.flatpakrepo",
                    ],
                    check=False,
                )
                if mirror_preset and os.environ.get("FEDORA_MIRROR", "default") != "" and (rootfs / "usr" / "bin" / "chromaos-mirror").is_file():
                    chroot_exec(rootfs, ["chromaos-mirror", mirror_preset], check=False)

            for unit in edition["systemd_disable"]:
                chroot_exec(rootfs, ["systemctl", "disable", f"{unit}.service"], check=False)

            target = edition.get("default_target", "graphical.target")
            chroot_exec(rootfs, ["systemctl", "set-default", target])

            if desktop == "kde":
                sddm_d = rootfs / "etc" / "sddm.conf.d"
                sddm_d.mkdir(parents=True, exist_ok=True)
                (sddm_d / "20-chromaos-autologin.conf").write_text(
                    f"[Autologin]\nUser={username}\nSession=plasma\nRelogin=false\n",
                    encoding="utf-8",
                )
            elif desktop == "gnome":
                gdm_cfg = rootfs / "etc" / "gdm" / "custom.conf"
                gdm_cfg.parent.mkdir(parents=True, exist_ok=True)
                gdm_cfg.write_text(
                    f"[daemon]\nAutomaticLoginEnable=True\nAutomaticLogin={username}\n",
                    encoding="utf-8",
                )
            elif desktop == "denial-mobile":
                for home_root in (rootfs / "etc" / "skel", rootfs / "home" / username):
                    configure_fcitx5_user(home_root / ".config", home_root / ".local" / "share")
                chroot_exec(
                    rootfs,
                    ["chown", "-R", f"{username}:{username}", f"/home/{username}/.config", f"/home/{username}/.local"],
                )
                configure_denial_mobile_session(rootfs, username, autologin=True)

            if not use_host_dnf:
                chroot_exec(rootfs, ["dnf5", "clean", "all"])
    finally:
        if local_repo_file.exists():
            local_repo_file.unlink()
        # Strip temporary container qemu binary & resolver backup before packing
        qemu_in_root = rootfs / "usr" / "bin" / "qemu-aarch64-static"
        if qemu_in_root.exists():
            qemu_in_root.unlink()

    print(f"Bootstrapped ChromaOS Fedora {release} rootfs at {rootfs}")
    return rootfs


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--board", required=True)
    ap.add_argument("--desktop", default="kde")
    ap.add_argument("--profile", default=None)
    ap.add_argument("--work", default=str(REPO_ROOT / "work"))
    ap.add_argument("--repo", default=None)
    ap.add_argument("--clean", action="store_true")
    args = ap.parse_args()

    work = pathlib.Path(args.work)
    repo_dir = pathlib.Path(args.repo) if args.repo else (work / "repo" / args.board)
    if not repo_dir.is_dir():
        raise FileNotFoundError(f"Local RPM repo not found at {repo_dir}; run rpm/build-rpms.py first")

    bootstrap_rootfs(args.board, args.desktop, args.profile, work, repo_dir, clean=args.clean)
    return 0


if __name__ == "__main__":
    sys.exit(main())
