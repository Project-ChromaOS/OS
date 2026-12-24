#!/usr/bin/env python3
"""Unit tests for ChromaOS Fedora 45 distribution builder."""
from __future__ import annotations

import ast
import importlib.util
import pathlib
import shutil
import subprocess
import sys
import tempfile
import unittest

REPO_ROOT = pathlib.Path(__file__).resolve().parent.parent


def load_mod(name: str, path: pathlib.Path):
    spec = importlib.util.spec_from_file_location(name, str(path))
    mod = importlib.util.module_from_spec(spec)
    assert spec and spec.loader
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


common = load_mod("common", REPO_ROOT / "tools" / "common.py")
validate_board = load_mod("validate_board", REPO_ROOT / "tools" / "validate-board.py")
pack_image = load_mod("pack_image", REPO_ROOT / "tools" / "pack-image.py")
build_rpms = load_mod("build_rpms", REPO_ROOT / "rpm" / "build-rpms.py")
publish_repo = load_mod("publish_repo", REPO_ROOT / "tools" / "publish-repo.py")


class TestFedoraBuilder(unittest.TestCase):
    def test_board_manifest_loads(self) -> None:
        errs = validate_board.validate("xiaomi-piano", "kde", "gaming", strict_files=False)
        self.assertEqual(errs, [])

    def test_edition_inheritance(self) -> None:
        kde = common.load_edition("kde", "gaming")
        self.assertEqual(kde["default_target"], "graphical.target")
        self.assertIn("fedora-release", kde["packages"])
        self.assertIn("plasma-desktop", kde["packages"])
        self.assertIn("waydroid", kde["optional_packages"])
        self.assertIn("sddm", kde["systemd_enable"])

        gnome = common.load_edition("gnome")
        self.assertEqual(gnome["default_target"], "graphical.target")
        self.assertIn("gnome-shell", gnome["packages"])
        self.assertIn("gdm", gnome["systemd_enable"])

        denial_mob = common.load_edition("denial-mobile")
        self.assertEqual(denial_mob["default_target"], "graphical.target")
        self.assertIn("denial", denial_mob["packages"])
        self.assertIn("denial-flutter-engine", denial_mob["packages"])
        self.assertIn("fcitx5-rime", denial_mob["packages"])
        self.assertNotIn("greetd", denial_mob["packages"])
        self.assertEqual(validate_board.validate("xiaomi-piano", "denial-mobile", None, strict_files=False), [])

        oobe = common.load_edition("oobe")
        self.assertEqual(oobe["default_target"], "multi-user.target")
        self.assertIn("cage", oobe["packages"])
        self.assertIn("python3-pyqt6", oobe["packages"])
        self.assertIn("chromaos-firstboot", oobe["systemd_enable"])

    def test_ootb_desktop_and_piano_assets_present(self) -> None:
        dc = REPO_ROOT / "rpm" / "sources" / "desktop-config"
        for name in (
            "kwinrc",
            "plasmakeyboardrc",
            "powerdevilrc",
            "chromium-chromaos.json",
            "chromaos-binderfs-guard",
            "chromaos-mirror",
            "chromaos-setup-flathub",
            "chromaos-flatpak-flathub.service",
            "99-chromaos-im.sh",
            "zz-chromaos-kde-im.sh",
        ):
            p = dc / name
            self.assertTrue(p.is_file(), f"Missing desktop-config source: {p}")
            self.assertNotIn(b"\r\n", p.read_bytes(), f"CRLF line ending in {p}")

        piano = REPO_ROOT / "rpm" / "sources" / "device-xiaomi-piano"
        for name in (
            "piano-apply-power-profile",
            "piano-apply-ppd",
            "tuned-piano-powersave.conf",
            "tuned-piano-powersave.sh",
            "tuned-piano-balanced.conf",
            "tuned-piano-balanced.sh",
            "tuned-piano-performance.conf",
            "tuned-piano-performance.sh",
            "10-chromaos-piano-denial-outputs.conf",
            "denial-settings-piano.json",
            "denial-mobile.service",
            "piano-perfd.service",
        ):
            p = piano / name
            self.assertTrue(p.is_file(), f"Missing piano source: {p}")
            self.assertNotIn(b"\r\n", p.read_bytes(), f"CRLF line ending in {p}")
        for name in ("Makefile", "piano_perf.h", "piano_policy.c", "piano_sysfs.c", "piano_perfd.c", "piano_perfctl.c"):
            p = piano / "piano-perfd" / name
            self.assertTrue(p.is_file(), f"Missing piano-perfd source: {p}")
            self.assertNotIn(b"\r\n", p.read_bytes(), f"CRLF line ending in {p}")
        sensors_rule = (piano / "81-chromaos-piano-sensors.rules").read_text(encoding="utf-8")
        self.assertIn('ACCEL_MOUNT_MATRIX}="0, 1, 0; -1, 0, 0; 0, 0, 1"', sensors_rule)
        piano_rule_bytes = (piano / "60-chromaos-piano.rules").read_bytes()
        self.assertNotIn(b"\r\n", piano_rule_bytes)
        self.assertIn(b'SUBSYSTEM=="backlight"', piano_rule_bytes)
        self.assertIn(b'SUBSYSTEM=="devfreq", DRIVERS=="adreno"', piano_rule_bytes)
        self.assertIn(b'ATTR{type}=="Battery", TEST=="charge_behaviour"', piano_rule_bytes)
        isp_patch = REPO_ROOT / "rpm" / "sources" / "iio-sensor-proxy" / "0001-chromaos-ssc-fixes.patch"
        self.assertTrue(isp_patch.is_file(), f"Missing iio-sensor-proxy patch: {isp_patch}")
        self.assertNotIn(b"\r\n", isp_patch.read_bytes(), f"CRLF line ending in {isp_patch}")

    def test_bls_entry_loopback_and_raw(self) -> None:
        board = common.load_board("xiaomi-piano")
        loop_txt = pack_image.render_bls_entry(board, "kde", "loopback")
        self.assertIn("ChromaOS 45 KDE", loop_txt)
        self.assertIn("architecture aa64", loop_txt)
        self.assertIn("chroma.partlabel=linux", loop_txt)
        self.assertIn("chroma.img=/chromaos/chromaos-fedora.img", loop_txt)
        self.assertIn("chroma.rootpart=0", loop_txt)

        raw_txt = pack_image.render_bls_entry(board, "gnome", "raw")
        self.assertIn("ChromaOS 45 GNOME", raw_txt)
        self.assertIn("chroma.rootdev=PARTLABEL=chromaos-root", raw_txt)

        denial_txt = pack_image.render_bls_entry(board, "denial-mobile", "loopback")
        self.assertIn("ChromaOS 45 DENIAL-MOBILE", denial_txt)

    def test_denial_mobile_repo_and_session_config(self) -> None:
        rel_dir = REPO_ROOT / "rpm" / "sources" / "chromaos-release"
        denial_repo = (rel_dir / "denial.repo").read_text(encoding="utf-8")
        self.assertNotIn(b"\r\n", (rel_dir / "denial.repo").read_bytes())
        self.assertNotIn(b"\r\n", (rel_dir / "RPM-GPG-KEY-denial").read_bytes())
        self.assertIn("https://repo.code002.xyz/mirrors/denial/fedora/$releasever/$basearch/", denial_repo)
        self.assertIn("https://packages.denialwm.org/rpm/fedora/$releasever/$basearch/", denial_repo)
        self.assertIn("gpgcheck=1", denial_repo)
        self.assertIn("repo_gpgcheck=0", denial_repo)
        self.assertIn("RPM-GPG-KEY-denial", denial_repo)
        preset = (rel_dir / "80-chromaos.preset").read_text(encoding="utf-8")
        self.assertNotIn("greetd.service", preset)

        piano_dir = REPO_ROOT / "rpm" / "sources" / "device-xiaomi-piano"
        outputs_conf = (piano_dir / "10-chromaos-piano-denial-outputs.conf").read_text(encoding="utf-8")
        self.assertIn("scale=DSI-1,2", outputs_conf)
        settings_json = (piano_dir / "denial-settings-piano.json").read_text(encoding="utf-8")
        self.assertIn('"idleDpmsEnabled": false', settings_json)
        self.assertIn('"idleSuspendEnabled": false', settings_json)
        self.assertIn('"scale": 1.25', settings_json)
        unit_txt = (piano_dir / "denial-mobile.service").read_text(encoding="utf-8")
        self.assertIn("PAMName=login", unit_txt)
        self.assertIn("XDG_SESSION_TYPE=wayland", unit_txt)
        self.assertIn("XDG_SESSION_CLASS=user", unit_txt)

        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp)
            sconf = root / "etc" / "denial" / "session.conf"
            sconf.parent.mkdir(parents=True)
            sconf.write_text("# upstream comment\n# DENIAL_SHELL_PROFILE=mobile\n", encoding="utf-8")
            common.configure_denial_mobile_session(root, "chroma", autologin=True)
            stxt = sconf.read_text(encoding="utf-8")
            self.assertIn("# upstream comment", stxt)
            self.assertIn("DENIAL_SHELL_PROFILE=mobile", stxt)
            self.assertIn("TERMINAL=kitty", stxt)
            self.assertIn("XMODIFIERS=@im=fcitx", stxt)
            dropin = (root / "etc" / "systemd" / "system" / "denial-mobile.service.d" / "user.conf").read_text(encoding="utf-8")
            self.assertIn("User=chroma", dropin)
            self.assertIn("ExecStart=/usr/bin/denial-session\n", dropin)
            self.assertTrue((root / "etc" / "systemd" / "system" / "display-manager.service").is_symlink())
            self.assertTrue((root / "etc" / "systemd" / "system" / "graphical.target.wants" / "denial-mobile.service").is_symlink())

            common.configure_denial_mobile_session(root, "alice", autologin=False)
            dropin_locked = (root / "etc" / "systemd" / "system" / "denial-mobile.service.d" / "user.conf").read_text(encoding="utf-8")
            self.assertIn("User=alice", dropin_locked)
            self.assertIn("ExecStart=/usr/bin/denial-session --start-locked\n", dropin_locked)

            common.configure_fcitx5_user(root / "cfg", root / "data")
            self.assertIn("XMODIFIERS=@im=fcitx", (root / "cfg" / "environment.d" / "60-chromaos-im.conf").read_text(encoding="utf-8"))
            self.assertIn("Name=rime", (root / "cfg" / "fcitx5" / "profile").read_text(encoding="utf-8"))
            self.assertIn("schema: pinyin_simp", (root / "data" / "fcitx5" / "rime" / "default.custom.yaml").read_text(encoding="utf-8"))

        for py_path in (
            *REPO_ROOT.glob("tools/*.py"),
            *REPO_ROOT.glob("rpm/*.py"),
            *REPO_ROOT.glob("rpm/sources/chromaos-firstboot/*.py"),
            REPO_ROOT / "infra" / "vps" / "traffic-guard" / "chromaos-traffic-guard",
            REPO_ROOT / "infra" / "vps" / "sync-denial" / "chromaos-sync-denial",
        ):
            ast.parse(py_path.read_text(encoding="utf-8"), filename=str(py_path))

    def test_piano_perfd_compile_and_policy_selftest(self) -> None:
        src_dir = REPO_ROOT / "rpm" / "sources" / "device-xiaomi-piano" / "piano-perfd"
        with tempfile.TemporaryDirectory() as tmp:
            tdir = pathlib.Path(tmp) / "piano-perfd"
            shutil.copytree(src_dir, tdir)
            if shutil.which("gcc"):
                subprocess.run(["make", "-C", str(tdir), "CC=gcc", "test"], check=True)
            if shutil.which("aarch64-linux-gnu-gcc"):
                subprocess.run(["make", "-C", str(tdir), "clean"], check=True)
                subprocess.run(["make", "-C", str(tdir), "CC=aarch64-linux-gnu-gcc", "all"], check=True)

    def test_rpm_specs_present(self) -> None:
        specs = {p.name for p in (REPO_ROOT / "rpm" / "specs").glob("*.spec")}
        self.assertTrue(
            {
                "chromaos-release.spec",
                "chromaos-desktop-config.spec",
                "chromaos-vaapi-iris.spec",
                "chromaos-libssc.spec",
                "chromaos-hexagonrpc.spec",
                "chromaos-iio-sensor-proxy.spec",
                "chromaos-mesa.spec",
                "chromaos-firstboot.spec",
                "kernel-chromaos.spec",
                "chromaos-firmware.spec",
                "chromaos-device-xiaomi-piano.spec",
            }.issubset(specs)
        )

    def test_chromavk_mesa_assets(self) -> None:
        patch = REPO_ROOT / "rpm" / "sources" / "chromaos-mesa" / "0001-chromavk-27.0.patch"
        spec = REPO_ROOT / "rpm" / "specs" / "chromaos-mesa.spec"
        self.assertTrue(patch.is_file())
        self.assertTrue(spec.is_file())
        patch_bytes = patch.read_bytes()
        self.assertNotIn(b"\r\n", patch_bytes)
        self.assertIn(b"vulkan_chromavk", patch_bytes)
        spec_txt = spec.read_text(encoding="utf-8")
        self.assertIn("27.0.0", spec_txt)
        for pkg in build_rpms.MESA_RUNTIME_PACKAGES:
            self.assertIn(f"%package -n {pkg}", spec_txt)
        self.assertEqual(len(build_rpms._mesa_build_key()), 16)
        with tempfile.TemporaryDirectory() as tmp:
            tdir = pathlib.Path(tmp)
            self.assertEqual(build_rpms._has_complete_mesa_rpms(tdir), [])
            for pkg in build_rpms.MESA_RUNTIME_PACKAGES:
                (tdir / f"{pkg}-27.0.0-10.chromaos.fc45.aarch64.rpm").write_text("", encoding="utf-8")
            self.assertEqual(len(build_rpms._has_complete_mesa_rpms(tdir)), len(build_rpms.MESA_RUNTIME_PACKAGES))

    def test_initramfs_compile_if_cross_gcc_available(self) -> None:
        if not shutil.which("aarch64-linux-gnu-gcc"):
            self.skipTest("aarch64-linux-gnu-gcc not installed")
        with tempfile.TemporaryDirectory() as tmp:
            out = pathlib.Path(tmp) / "initrd.img"
            subprocess.run(
                ["bash", str(REPO_ROOT / "initramfs" / "build_initrd.sh"), str(out)],
                check=True,
            )
            self.assertTrue(out.is_file())
            self.assertGreater(out.stat().st_size, 10_000)

    def test_vps_infra_and_publish_repo(self) -> None:
        vps_root = REPO_ROOT / "infra" / "vps"
        required = (
            "README.md",
            "setup-debian13-repo.sh",
            "sysctl/99-chromaos-repo.conf",
            "nginx/chromaos-limits.conf",
            "nginx/chromaos-throttle-normal.conf",
            "nginx/chromaos-repo.conf.template",
            "traffic-guard/chromaos-traffic-guard",
            "traffic-guard/chromaos-traffic-guard.default",
            "traffic-guard/chromaos-traffic-guard.service",
            "traffic-guard/chromaos-traffic-guard.timer",
            "sync-denial/chromaos-sync-denial",
            "sync-denial/chromaos-sync-denial.service",
            "sync-denial/chromaos-sync-denial.timer",
        )
        for rel in required:
            p = vps_root / rel
            self.assertTrue(p.is_file(), f"Missing VPS infra file: {p}")
            self.assertNotIn(b"\r\n", p.read_bytes(), f"CRLF line ending in {p}")

        for p in (
            REPO_ROOT / "tools" / "publish-repo.py",
            REPO_ROOT / "rpm" / "sources" / "chromaos-release" / "chromaos.repo",
            REPO_ROOT / "rpm" / "sources" / "chromaos-release" / "RPM-GPG-KEY-chromaos",
            REPO_ROOT / "rpm" / "sources" / "device-xiaomi-piano" / "chromaos-xiaomi-piano.repo",
        ):
            self.assertTrue(p.is_file(), f"Missing repo tooling/config file: {p}")
            self.assertNotIn(b"\r\n", p.read_bytes(), f"CRLF line ending in {p}")

        main_repo = (REPO_ROOT / "rpm" / "sources" / "chromaos-release" / "chromaos.repo").read_text(encoding="utf-8")
        self.assertIn("https://repo.code002.xyz/rpm/$releasever/$basearch/", main_repo)
        self.assertIn("enabled=1", main_repo)
        self.assertIn("gpgcheck=1", main_repo)
        self.assertIn("repo_gpgcheck=0", main_repo)
        self.assertIn("gpgkey=file:///etc/pki/rpm-gpg/RPM-GPG-KEY-chromaos", main_repo)

        board_repo = (
            REPO_ROOT / "rpm" / "sources" / "device-xiaomi-piano" / "chromaos-xiaomi-piano.repo"
        ).read_text(encoding="utf-8")
        self.assertIn("https://repo.code002.xyz/rpm/$releasever/boards/xiaomi-piano/$basearch/", board_repo)
        self.assertIn("enabled=1", board_repo)
        self.assertIn("gpgcheck=1", board_repo)
        self.assertIn("repo_gpgcheck=0", board_repo)
        self.assertIn("gpgkey=file:///etc/pki/rpm-gpg/RPM-GPG-KEY-chromaos", board_repo)

        self.assertEqual(build_rpms.kernel_rpm_version("7.4.0-chromaos"), "7.4.0")
        self.assertEqual(build_rpms.kernel_rpm_version("7.4.0-rc6-piano-chromaos"), "7.4.0~rc6")
        self.assertEqual(build_rpms.kernel_rpm_version("7.4.0-rc6-chromaos"), "7.4.0~rc6")
        with self.assertRaises(ValueError):
            build_rpms.kernel_rpm_version("invalid")

        with tempfile.TemporaryDirectory() as tmp:
            tdir = pathlib.Path(tmp)
            candidates = [
                tdir / "kernel-chromaos-7.4.0~rc6-1.fc45.aarch64.rpm",
                tdir / "kernel-chromaos-7.4.0~rc6-2.fc45.aarch64.rpm",
                tdir / "kernel-chromaos-7.4.0-1.fc45.aarch64.rpm",
                tdir / "kernel-chromaos-7.4.0-2.fc45.aarch64.rpm",
                tdir / "chromaos-firmware-xiaomi-piano-20261220-1.fc45.noarch.rpm",
                tdir / "chromaos-device-xiaomi-piano-1.0-10.fc45.aarch64.rpm",
                tdir / "chromaos-release-45-7.fc45.noarch.rpm",
                tdir / "chromaos-release-45-8.fc45.noarch.rpm",
                tdir / "chromaos-mesa-vulkan-drivers-27.0.0-15.chromaos.fc45.aarch64.rpm",
                tdir / "chromaos-mesa-debuginfo-27.0.0-15.chromaos.fc45.aarch64.rpm",
                tdir / "kernel-chromaos-7.4.0-2.fc45.src.rpm",
            ]
            for p in candidates:
                p.write_text("", encoding="utf-8")

            shared, board_pkgs = publish_repo.select_rpms(
                candidates,
                board="xiaomi-piano",
                arch="aarch64",
                keep_versions=2,
            )
            shared_names = [i.path.name for i in shared]
            board_names = [i.path.name for i in board_pkgs]
            self.assertEqual(
                shared_names,
                [
                    "chromaos-mesa-vulkan-drivers-27.0.0-15.chromaos.fc45.aarch64.rpm",
                    "chromaos-release-45-8.fc45.noarch.rpm",
                    "chromaos-release-45-7.fc45.noarch.rpm",
                ],
            )
            self.assertEqual(
                board_names,
                [
                    "chromaos-device-xiaomi-piano-1.0-10.fc45.aarch64.rpm",
                    "chromaos-firmware-xiaomi-piano-20261220-1.fc45.noarch.rpm",
                    "kernel-chromaos-7.4.0-2.fc45.aarch64.rpm",
                    "kernel-chromaos-7.4.0-1.fc45.aarch64.rpm",
                ],
            )


if __name__ == "__main__":
    unittest.main()
