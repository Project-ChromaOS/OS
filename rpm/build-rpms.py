#!/usr/bin/env python3
"""Build ChromaOS Fedora 45 aarch64 RPM packages and generate DNF metadata."""
from __future__ import annotations

import argparse
import datetime
import hashlib
import json
import os
import pathlib
import re
import shutil
import subprocess
import sys
import tarfile
import urllib.request

REPO_ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT / "tools"))
from common import (
    chroot_exec,
    chroot_mounts,
    configure_fedora_mirror_repos,
    download_container_base,
    extract_oci_rootfs,
    host_builder_arch,
    load_board,
    load_edition,
    run,
)


def kernel_rpm_version(kver: str) -> str:
    """Extract RPM Version from kernel release, normalizing prerelease tags to '~'."""
    m = re.match(r"^(\d+(?:\.\d+)*)(?:-(rc\d+|alpha\d*|beta\d*|pre\d*))?(?:-|$)", kver)
    if not m:
        raise ValueError(f"Unrecognized kernel version format: {kver}")
    base, pre = m.group(1), m.group(2)
    return f"{base}~{pre}" if pre else base


def ensure_rpmbuilder_rootfs(work_dir: pathlib.Path, release: str) -> pathlib.Path:
    arch = host_builder_arch()
    builder = work_dir / f"rpmbuilder-f{release}-{arch}"
    marker = builder / ".chromaos-rpmbuilder-ready"
    if marker.is_file():
        return builder

    oci = download_container_base(work_dir / "downloads", release=release, arch=arch)
    extract_oci_rootfs(oci, builder)
    configure_fedora_mirror_repos(builder)
    with chroot_mounts(builder, with_qemu=False):
        chroot_exec(
            builder,
            [
                "dnf5",
                "install",
                "-y",
                "--setopt=install_weak_deps=False",
                "rpm-build",
                "rpm-sign",
                "createrepo_c",
                "systemd-rpm-macros",
                "tar",
                "zstd",
                "sed",
            ],
        )
        chroot_exec(builder, ["dnf5", "clean", "all"])
    marker.write_text("ok\n", encoding="utf-8")
    return builder


def ensure_aarch64_cc_builder(work_dir: pathlib.Path, release: str) -> pathlib.Path:
    """Native aarch64 C/Meson builder rootfs (under QEMU when host is x86_64)."""
    builder = work_dir / f"rpmbuilder-cc-f{release}-aarch64"
    use_qemu = (host_builder_arch() != "aarch64")
    marker = builder / ".chromaos-cc-v2-ready"
    if marker.is_file() and (not use_qemu or (builder / "usr" / "bin" / "bsdtar").is_file()):
        return builder

    if not (builder / ".chromaos-cc-ready").is_file():
        oci = download_container_base(work_dir / "downloads", release=release, arch="aarch64")
        extract_oci_rootfs(oci, builder)
        configure_fedora_mirror_repos(builder)
    with chroot_mounts(builder, with_qemu=use_qemu):
        chroot_exec(
            builder,
            [
                "dnf5",
                "install",
                "-y",
                "--setopt=install_weak_deps=False",
                "rpm-build",
                "gcc",
                "meson",
                "ninja-build",
                "libva-devel",
                "libdrm-devel",
                "glib2-devel",
                "libqrtr-glib-devel",
                "libqmi-devel",
                "protobuf-c-devel",
                "protobuf-c-compiler",
                "protobuf-compiler",
                "libgudev-devel",
                "polkit-devel",
                "systemd-devel",
                "tar",
                "bsdtar",
                "gzip",
            ],
        )
        chroot_exec(builder, ["dnf5", "clean", "all"])
    marker.write_text("ok\n", encoding="utf-8")
    return builder


def stage_firmware_tarball(board: dict, out_tar: pathlib.Path) -> None:
    fw_repo = (REPO_ROOT.parent / "firmware").resolve()
    stage_script = fw_repo / "tools" / "stage-firmware.py"
    sets = board.get("firmware", {}).get("sets") or []
    if not stage_script.is_file():
        raise FileNotFoundError(f"stage-firmware.py not found at {stage_script}")

    tmp_stage = out_tar.parent / "fw-stage-tmp"
    if tmp_stage.exists():
        shutil.rmtree(tmp_stage)
    tmp_stage.mkdir(parents=True, exist_ok=True)
    try:
        run(["python3", str(stage_script), "--sets", *sets, "--out", str(tmp_stage)])
        with tarfile.open(out_tar, "w:gz") as tf:
            for item in sorted(tmp_stage.iterdir()):
                tf.add(item, arcname=item.name)
    finally:
        shutil.rmtree(tmp_stage, ignore_errors=True)


def stage_ucm_tarball(device_dir: pathlib.Path, out_tar: pathlib.Path) -> None:
    alsa_dir = device_dir / "rootfs-overlay" / "usr" / "share" / "alsa"
    if not alsa_dir.is_dir():
        raise FileNotFoundError(f"ALSA UCM directory missing: {alsa_dir}")
    # Use tar -chzf so cross-directory UCM2 symlinks dereference cleanly
    run(["tar", "-C", str(alsa_dir), "-chzf", str(out_tar), "."])


def stage_plymouth_tarball(out_tar: pathlib.Path) -> None:
    ply_dir = REPO_ROOT / "rpm" / "sources" / "chromaos-release" / "plymouth"
    if not ply_dir.is_dir():
        raise FileNotFoundError(f"Plymouth theme directory missing: {ply_dir}")
    run(["tar", "-C", str(ply_dir), "-czf", str(out_tar), "."])


def stage_vaapi_tarball(out_tar: pathlib.Path) -> None:
    va_dir = REPO_ROOT / "rpm" / "sources" / "vaapi-iris"
    if not va_dir.is_dir():
        raise FileNotFoundError(f"VA-API source directory missing: {va_dir}")
    run(["tar", "-C", str(va_dir), "-czf", str(out_tar), "."])


def stage_piano_perfd_tarball(out_tar: pathlib.Path) -> None:
    perf_dir = REPO_ROOT / "rpm" / "sources" / "device-xiaomi-piano" / "piano-perfd"
    if not perf_dir.is_dir():
        raise FileNotFoundError(f"piano-perfd source directory missing: {perf_dir}")
    run(["tar", "-C", str(perf_dir), "-czf", str(out_tar), "."])


MESA_COMMIT = "c2d46a57663d350251897cd992104dee64c81ff7"
MESA_TARBALL_NAME = f"mesa-{MESA_COMMIT}.tar.bz2"
MESA_UPSTREAM_URLS = [
    f"https://gitlab.freedesktop.org/mesa/mesa/-/archive/{MESA_COMMIT}/{MESA_TARBALL_NAME}",
]
MESA_RUNTIME_PACKAGES = (
    "mesa-filesystem",
    "mesa-libgbm",
    "mesa-libEGL",
    "mesa-libGL",
    "mesa-dri-drivers",
    "mesa-vulkan-drivers",
    "mesa-libOpenCL",
)
MESA_BUILD_DEPS = [
    "bindgen-cli",
    "bison",
    "bzip2",
    "clang-devel",
    "elfutils-libelf-devel",
    "expat-devel",
    "flex",
    "gcc-c++",
    "glslang",
    "libclc",
    "libclc-spirv",
    "libdisplay-info-devel",
    "libglvnd-core-devel",
    "libglvnd-devel",
    "libunwind-devel",
    "libX11-devel",
    "libXext-devel",
    "libXfixes-devel",
    "libXrandr-devel",
    "libxcb-devel",
    "libxshmfence-devel",
    "libXxf86vm-devel",
    "libzstd-devel",
    "llvm-devel",
    "lm_sensors-devel",
    "ncurses-devel",
    "OpenCL-ICD-Loader-devel",
    "opencl-headers",
    "patch",
    "python3-mako",
    "python3-packaging",
    "python3-pyyaml",
    "rust",
    "rust-std-static",
    "spirv-llvm-translator-devel",
    "spirv-tools-devel",
    "vulkan-headers",
    "wayland-devel",
    "wayland-protocols-devel",
    "xcb-util-keysyms-devel",
    "xorg-x11-proto-devel",
    "zlib-ng-compat-devel",
]


def _mesa_build_key() -> str:
    h = hashlib.sha256()
    for p in (
        REPO_ROOT / "rpm" / "specs" / "chromaos-mesa.spec",
        REPO_ROOT / "rpm" / "sources" / "chromaos-mesa" / "0001-chromavk-27.0.patch",
        REPO_ROOT / "rpm" / "sources" / "chromaos-mesa" / "chromaos-mesa-rust-crates.tar.gz",
    ):
        h.update(p.read_bytes())
    return h.hexdigest()[:16]


def _has_complete_mesa_rpms(rpm_dir: pathlib.Path) -> list[pathlib.Path]:
    rpms = sorted(rpm_dir.glob("mesa-*.rpm"))
    names = {p.name for p in rpms}
    if all(any(n.startswith(f"{pkg}-") for n in names) for pkg in MESA_RUNTIME_PACKAGES):
        return rpms
    return []


def download_mesa_source(cache_dir: pathlib.Path) -> pathlib.Path:
    override = os.environ.get("CHROMAOS_MESA_TARBALL")
    if override:
        p = pathlib.Path(override).expanduser().resolve()
        if not p.is_file():
            raise FileNotFoundError(f"CHROMAOS_MESA_TARBALL does not exist: {p}")
        return p

    cache_dir.mkdir(parents=True, exist_ok=True)
    target = cache_dir / MESA_TARBALL_NAME
    if target.is_file() and target.stat().st_size > 20_000_000:
        return target

    last_err: Exception | None = None
    for url in MESA_UPSTREAM_URLS:
        tmp = target.with_suffix(".part")
        try:
            print(f"Downloading {url} -> {target}", flush=True)
            urllib.request.urlretrieve(url, tmp)
            if tmp.stat().st_size < 20_000_000:
                raise RuntimeError(f"Downloaded Mesa tarball unexpectedly small: {tmp.stat().st_size} bytes")
            tmp.replace(target)
            return target
        except Exception as exc:  # noqa: BLE001
            last_err = exc
            tmp.unlink(missing_ok=True)
    raise RuntimeError(f"Failed to download Mesa source tarball: {last_err}")


def ensure_mesa_cc_deps(cc_builder: pathlib.Path, *, use_qemu: bool) -> None:
    marker = cc_builder / ".chromaos-cc-mesa-v2-ready"
    if marker.is_file():
        return
    with chroot_mounts(cc_builder, with_qemu=use_qemu):
        chroot_exec(
            cc_builder,
            [
                "dnf5",
                "install",
                "-y",
                "--setopt=install_weak_deps=False",
                *MESA_BUILD_DEPS,
            ],
        )
        chroot_exec(cc_builder, ["dnf5", "clean", "all"])
    marker.write_text("ok\n", encoding="utf-8")


def build_all_rpms(board_name: str, work_dir: pathlib.Path, clean: bool) -> pathlib.Path:
    board = load_board(board_name)
    release = str(board["distro"]["fedora_release"])
    repo_out = work_dir / "repo" / board_name
    if clean and repo_out.exists():
        shutil.rmtree(repo_out)
    repo_out.mkdir(parents=True, exist_ok=True)

    builder = ensure_rpmbuilder_rootfs(work_dir, release)
    rpmbuild_top = builder / "root" / "rpmbuild"
    for sub in ("BUILD", "RPMS", "SOURCES", "SPECS", "SRPMS"):
        d = rpmbuild_top / sub
        if d.exists():
            shutil.rmtree(d)
        d.mkdir(parents=True, exist_ok=True)

    sources_dir = rpmbuild_top / "SOURCES"
    specs_dir = rpmbuild_top / "SPECS"

    # Copy static spec sources
    for src_group in ("chromaos-release", "desktop-config", "chromaos-firstboot", "chromaos-recovery", "device-xiaomi-piano"):
        gdir = REPO_ROOT / "rpm" / "sources" / src_group
        if gdir.is_dir():
            for f in gdir.iterdir():
                if f.is_file():
                    shutil.copy2(f, sources_dir / f.name)

    # Generate synced editions.json for chromaos-firstboot & chromaos-recovery from editions/*.yaml
    editions_bundle = {
        name: load_edition(name)
        for name in ("base", "kde", "gnome", "denial-mobile", "gaming")
    }
    (sources_dir / "editions.json").write_text(
        json.dumps(editions_bundle, indent=2) + "\n",
        encoding="utf-8",
    )
    (sources_dir / "board.json").write_text(
        json.dumps(board, indent=2) + "\n",
        encoding="utf-8",
    )

    # Copy specs
    for spec in (REPO_ROOT / "rpm" / "specs").glob("*.spec"):
        shutil.copy2(spec, specs_dir / spec.name)

    # Kernel assets
    k = board["kernel"]
    kver = k["version"]
    rpm_kver = kernel_rpm_version(kver)
    dtb_rel = pathlib.Path(k["dtb"]).name
    shutil.copy2((REPO_ROOT / k["image"]).resolve(), sources_dir / "Image")
    shutil.copy2((REPO_ROOT / k["dtb"]).resolve(), sources_dir / "board.dtb")
    shutil.copy2((REPO_ROOT / k["modules_tar"]).resolve(), sources_dir / "modules.tar.zst")

    # Firmware tarball
    fwver = datetime.datetime.utcnow().strftime("%Y%m%d")
    stage_firmware_tarball(board, sources_dir / "firmware-stage.tar.gz")

    # Board assets (touchd, i2c-diag, zikway-xbox-remap, ALSA UCM2)
    dev_dir = (REPO_ROOT / board["device_assets"]["source_dir"]).resolve()
    shutil.copy2(dev_dir / "rootfs-overlay/usr/sbin/piano-touchd", sources_dir / "piano-touchd")
    shutil.copy2(dev_dir / "rootfs-overlay/usr/sbin/i2c-diag", sources_dir / "i2c-diag")
    shutil.copy2(dev_dir / "state-overlay/dev_image/bin/zikway-xbox-remap", sources_dir / "zikway-xbox-remap")
    stage_ucm_tarball(dev_dir, sources_dir / "ucm-stage.tar.gz")
    stage_plymouth_tarball(sources_dir / "chromaos-plymouth.tar.gz")
    stage_vaapi_tarball(sources_dir / "vaapi-iris.tar.gz")
    stage_piano_perfd_tarball(sources_dir / "piano-perfd.tar.gz")
    shutil.copy2(
        REPO_ROOT / "rpm" / "sources" / "vaapi-iris" / "50-chromaos-vaapi.conf",
        sources_dir / "50-chromaos-vaapi.conf",
    )

    # Patch TU_DEBUG if customized in board YAML (default: UBWC enabled)
    tu_dbg = board.get("desktop", {}).get("turnip_tu_debug", "")
    adreno_conf = f"TU_DEBUG={tu_dbg}\n" if tu_dbg else "# ChromaVK Adreno UBWC enabled by default\nTU_DEBUG=\n"
    (sources_dir / "50-chromaos-adreno.conf").write_text(adreno_conf, encoding="utf-8")

    device_spec_name = f"{board['device_assets']['rpm_name']}.spec"
    spec_jobs = [
        ("chromaos-release.spec", []),
        ("chromaos-desktop-config.spec", []),
        ("chromaos-firstboot.spec", []),
        ("chromaos-recovery.spec", []),
        (
            "kernel-chromaos.spec",
            [
                "--define", f"kver {kver}",
                "--define", f"rpmver {rpm_kver}",
                "--define", f"dtb_rel qcom/{dtb_rel}",
            ],
        ),
        (
            "chromaos-firmware.spec",
            [
                "--define", f"board {board_name}",
                "--define", f"fwver {fwver}",
            ],
        ),
    ]

    with chroot_mounts(builder, with_qemu=False):
        for spec_name, extra_defs in spec_jobs:
            cmd = [
                "rpmbuild",
                "-bb",
                "--target=aarch64",
                "--define", "_topdir /root/rpmbuild",
                *extra_defs,
                f"/root/rpmbuild/SPECS/{spec_name}",
            ]
            chroot_exec(builder, cmd)

    # Build native C/Meson packages in an aarch64 rootfs (via QEMU if host != aarch64)
    cc_builder = ensure_aarch64_cc_builder(work_dir, release)
    cc_top = cc_builder / "root" / "rpmbuild"
    for sub in ("BUILD", "RPMS", "SOURCES", "SPECS", "SRPMS"):
        d = cc_top / sub
        if d.exists():
            shutil.rmtree(d)
        d.mkdir(parents=True, exist_ok=True)
    shutil.copy2(sources_dir / "vaapi-iris.tar.gz", cc_top / "SOURCES" / "vaapi-iris.tar.gz")
    shutil.copy2(sources_dir / "50-chromaos-vaapi.conf", cc_top / "SOURCES" / "50-chromaos-vaapi.conf")
    shutil.copy2(REPO_ROOT / "rpm" / "sources" / "libssc-0.4.4.tar.gz", cc_top / "SOURCES" / "libssc-0.4.4.tar.gz")
    shutil.copy2(REPO_ROOT / "rpm" / "sources" / "iio-sensor-proxy-3.9.tar.gz", cc_top / "SOURCES" / "iio-sensor-proxy-3.9.tar.gz")
    shutil.copy2(
        REPO_ROOT / "rpm" / "sources" / "iio-sensor-proxy" / "0001-chromaos-ssc-fixes.patch",
        cc_top / "SOURCES" / "0001-chromaos-ssc-fixes.patch",
    )
    shutil.copy2(REPO_ROOT / "rpm" / "sources" / "hexagonrpc-0.5.0.tar.gz", cc_top / "SOURCES" / "hexagonrpc-0.5.0.tar.gz")
    shutil.copy2(REPO_ROOT / "rpm" / "sources" / "hexagonrpc-0.5.0-overlay-odm.patch", cc_top / "SOURCES" / "hexagonrpc-0.5.0-overlay-odm.patch")
    for cc_spec in ("chromaos-vaapi-iris.spec", "chromaos-libssc.spec", "chromaos-hexagonrpc.spec", "chromaos-iio-sensor-proxy.spec", device_spec_name):
        shutil.copy2(specs_dir / cc_spec, cc_top / "SPECS" / cc_spec)
    for item in sources_dir.iterdir():
        if item.is_file():
            shutil.copy2(item, cc_top / "SOURCES" / item.name)

    use_qemu = (host_builder_arch() != "aarch64")
    # GNU tar >= 1.35 calls openat2(), which older qemu-aarch64-static rejects with ENOSYS
    tar_def = ["--define", "__tar /usr/bin/bsdtar"] if use_qemu else []

    with chroot_mounts(cc_builder, with_qemu=use_qemu):
        for cc_spec in ("chromaos-vaapi-iris.spec", "chromaos-libssc.spec", "chromaos-hexagonrpc.spec", device_spec_name):
            chroot_exec(
                cc_builder,
                [
                    "rpmbuild",
                    "-bb",
                    "--target=aarch64",
                    "--define", "_topdir /root/rpmbuild",
                    *tar_def,
                    f"/root/rpmbuild/SPECS/{cc_spec}",
                ],
            )
        chroot_exec(
            cc_builder,
            [
                "bash",
                "-c",
                "rpm -Uvh --force --nosignature /root/rpmbuild/RPMS/aarch64/chromaos-libssc-*.rpm",
            ],
        )
        chroot_exec(
            cc_builder,
            [
                "rpmbuild",
                "-bb",
                "--target=aarch64",
                "--define", "_topdir /root/rpmbuild",
                *tar_def,
                "/root/rpmbuild/SPECS/chromaos-iio-sensor-proxy.spec",
            ],
        )

    cc_rpms_arch = cc_top / "RPMS" / "aarch64"
    cc_rpms_arch.mkdir(parents=True, exist_ok=True)
    prebuilt_env = os.environ.get("CHROMAOS_PREBUILT_MESA_RPMS")
    mesa_cache_dir = work_dir / "cache" / f"mesa-{_mesa_build_key()}"
    cached_mesa_rpms: list[pathlib.Path] = []
    if prebuilt_env:
        cached_mesa_rpms = _has_complete_mesa_rpms(pathlib.Path(prebuilt_env).expanduser().resolve())
        if not cached_mesa_rpms:
            raise FileNotFoundError(f"CHROMAOS_PREBUILT_MESA_RPMS missing Mesa RPMs: {prebuilt_env}")
    elif not clean and mesa_cache_dir.is_dir():
        cached_mesa_rpms = _has_complete_mesa_rpms(mesa_cache_dir)

    if cached_mesa_rpms:
        print(f"Using cached Mesa RPMs ({len(cached_mesa_rpms)} packages)", flush=True)
        for rpm_file in cached_mesa_rpms:
            shutil.copy2(rpm_file, cc_rpms_arch / rpm_file.name)
    else:
        ensure_mesa_cc_deps(cc_builder, use_qemu=use_qemu)
        mesa_tar = download_mesa_source(work_dir / "downloads")
        shutil.copy2(mesa_tar, cc_top / "SOURCES" / MESA_TARBALL_NAME)
        shutil.copy2(
            REPO_ROOT / "rpm" / "sources" / "chromaos-mesa" / "0001-chromavk-27.0.patch",
            cc_top / "SOURCES" / "0001-chromavk-27.0.patch",
        )
        shutil.copy2(
            REPO_ROOT / "rpm" / "sources" / "chromaos-mesa" / "chromaos-mesa-rust-crates.tar.gz",
            cc_top / "SOURCES" / "chromaos-mesa-rust-crates.tar.gz",
        )
        shutil.copy2(specs_dir / "chromaos-mesa.spec", cc_top / "SPECS" / "chromaos-mesa.spec")
        with chroot_mounts(cc_builder, with_qemu=use_qemu):
            chroot_exec(
                cc_builder,
                [
                    "rpmbuild",
                    "-bb",
                    "--target=aarch64",
                    "--define", "_topdir /root/rpmbuild",
                    *tar_def,
                    "/root/rpmbuild/SPECS/chromaos-mesa.spec",
                ],
            )
        built_mesa = _has_complete_mesa_rpms(cc_rpms_arch)
        if built_mesa:
            mesa_cache_dir.mkdir(parents=True, exist_ok=True)
            for rpm_file in built_mesa:
                shutil.copy2(rpm_file, mesa_cache_dir / rpm_file.name)

    with chroot_mounts(builder, with_qemu=False):
        # Gather RPMs and build DNF repo metadata inside Fedora 45 chroot
        out_in_chroot = builder / "tmp" / "repo-out"
        if out_in_chroot.exists():
            shutil.rmtree(out_in_chroot)
        out_in_chroot.mkdir(parents=True, exist_ok=True)
        for rpm_file in (rpmbuild_top / "RPMS").rglob("*.rpm"):
            shutil.copy2(rpm_file, out_in_chroot / rpm_file.name)
        for rpm_file in (cc_top / "RPMS").rglob("*.rpm"):
            shutil.copy2(rpm_file, out_in_chroot / rpm_file.name)
        chroot_exec(builder, ["createrepo_c", "/tmp/repo-out"])

        for f in repo_out.iterdir():
            if f.is_dir():
                shutil.rmtree(f)
            else:
                f.unlink()
        for item in out_in_chroot.iterdir():
            if item.is_dir():
                shutil.copytree(item, repo_out / item.name)
            else:
                shutil.copy2(item, repo_out / item.name)

    built = sorted(p.name for p in repo_out.glob("*.rpm"))
    print(f"Built {len(built)} RPMs in {repo_out}:")
    for name in built:
        print(f"  - {name}")
    return repo_out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--board", required=True)
    ap.add_argument("--work", default=str(REPO_ROOT / "work"))
    ap.add_argument("--clean", action="store_true")
    args = ap.parse_args()
    build_all_rpms(args.board, pathlib.Path(args.work), args.clean)
    return 0


if __name__ == "__main__":
    sys.exit(main())
