#!/usr/bin/env python3
"""Unit tests for Chroma Recovery mini-OS, BLS entry manager, and safe kernel updater."""
from __future__ import annotations

import importlib.util
import io
import pathlib
import subprocess
import sys
import tarfile
import tempfile
import unittest

REPO_ROOT = pathlib.Path(__file__).resolve().parent.parent


def _load(name: str, path: pathlib.Path):
    spec = importlib.util.spec_from_file_location(name, str(path))
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


common = _load("common_rec", REPO_ROOT / "tools" / "common.py")
validate_board = _load("validate_board_rec", REPO_ROOT / "tools" / "validate-board.py")
pack_image = _load("pack_image_rec", REPO_ROOT / "tools" / "pack-image.py")
rec_core = _load("recovery_core", REPO_ROOT / "rpm" / "sources" / "chromaos-recovery" / "recovery_core.py")


def _fake_arm64_image(marker: bytes = b"OLD") -> bytes:
    buf = bytearray(0x80)
    buf[0:2] = b"MZ"
    buf[0x38:0x3C] = b"ARMd"
    buf[0x40 : 0x40 + len(marker)] = marker
    return bytes(buf)


def _fake_dtb(marker: bytes = b"DTB1") -> bytes:
    return b"\xd0\x0d\xfe\xed" + marker


def _make_modules_tar_zst(out_path: pathlib.Path, kver: str) -> None:
    raw = io.BytesIO()
    with tarfile.open(fileobj=raw, mode="w") as tf:
        data = b"kernel/test.ko:\n"
        info = tarfile.TarInfo(name=f"{kver}/modules.dep")
        info.size = len(data)
        tf.addfile(info, io.BytesIO(data))
    subprocess.run(["zstd", "-q", "-o", str(out_path)], input=raw.getvalue(), check=True)


class TestChromaRecovery(unittest.TestCase):
    def _seed_esp(self, esp: pathlib.Path) -> None:
        (esp / "chromaos").mkdir(parents=True)
        (esp / "chroma-recovery").mkdir(parents=True)
        (esp / "loader" / "entries").mkdir(parents=True)

        (esp / "chromaos" / "Image").write_bytes(_fake_arm64_image(b"OLD_KERNEL"))
        (esp / "chromaos" / "board.dtb").write_bytes(_fake_dtb(b"OLD_DTB"))
        (esp / "chromaos" / "initrd.img").write_bytes(b"INITRD_OLD")

        (esp / "loader" / "loader.conf").write_text("default chromaos-piano.conf\ntimeout 3\n", encoding="utf-8")
        (esp / "loader" / "entries" / "chromaos-piano.conf").write_text(
            "title Xiaomi Pad 8 Pro (ChromaOS 45 KDE)\n"
            "version 7.4.0-rc6-piano-chromaos\n"
            "architecture aa64\n"
            "linux /chromaos/Image\n"
            "initrd /chromaos/initrd.img\n"
            "devicetree /chromaos/board.dtb\n"
            "options acpi=off rw chroma.partlabel=linux chroma.img=/chromaos/chromaos-fedora.img\n",
            encoding="utf-8",
        )
        (esp / "loader" / "entries" / "chroma-recovery-piano.conf").write_text(
            "title Xiaomi Pad 8 Pro (Chroma Recovery)\n"
            "version 7.4.0-rc6-piano-chromaos\n"
            "architecture aa64\n"
            "linux /chroma-recovery/Image\n"
            "initrd /chroma-recovery/initrd.img\n"
            "devicetree /chroma-recovery/board.dtb\n"
            "options acpi=off rw chroma.partlabel=esp,ESP,EFI,linux chroma.img=/chroma-recovery/recovery.sqsh chroma.rootfstype=squashfs chroma.copy2ram=1\n",
            encoding="utf-8",
        )
        (esp / "loader" / "entries" / "android.conf").write_text(
            "title Android / HyperOS\n"
            "efi /EFI/Android/AndroidBoot.efi\n",
            encoding="utf-8",
        )

    def test_recovery_edition_and_assets_lf(self) -> None:
        self.assertEqual(validate_board.validate("xiaomi-piano", "recovery", None, strict_files=False), [])
        ed = common.load_edition("recovery")
        for req in ("dnf5", "cage", "python3-pyqt6", "btrfs-progs", "e2fsprogs", "chromaos-recovery", "libdrm", "mesa-libgbm", "mesa-libEGL", "mesa-dri-drivers"):
            self.assertIn(req, ed["packages"])
        for bloat in ("pipewire", "flatpak", "mesa-vulkan-drivers", "bluez"):
            self.assertNotIn(bloat, ed["packages"])

        rec_dir = REPO_ROOT / "rpm" / "sources" / "chromaos-recovery"
        launch_txt = (rec_dir / "chromaos-recovery-launch").read_text(encoding="utf-8")
        self.assertIn("/dev/dri/renderD128", launch_txt)
        self.assertIn("QT_QUICK_BACKEND=software", launch_txt)
        for name in (
            "recovery_core.py",
            "chroma-recovery-ctl",
            "recovery-app.py",
            "recovery-ui.qml",
            "chromaos-recovery-launch",
            "chromaos-recovery.service",
        ):
            p = rec_dir / name
            self.assertTrue(p.is_file(), f"Missing {p}")
            self.assertNotIn(b"\r\n", p.read_bytes(), f"CRLF detected in {p}")

        for p in (
            REPO_ROOT / "editions" / "recovery.yaml",
            REPO_ROOT / "rpm" / "specs" / "chromaos-recovery.spec",
            REPO_ROOT / "tools" / "pack-recovery.py",
            REPO_ROOT / "initramfs" / "init.c",
            REPO_ROOT / "initramfs" / "build_initrd.sh",
            REPO_ROOT / "build.sh",
        ):
            self.assertNotIn(b"\r\n", p.read_bytes(), f"CRLF detected in {p}")

    def test_render_recovery_bls_entry(self) -> None:
        board = common.load_board("xiaomi-piano")
        txt = pack_image.render_recovery_bls_entry(board)
        self.assertIn("Chroma Recovery", txt)
        self.assertIn("linux /chroma-recovery/Image", txt)
        self.assertIn("initrd /chroma-recovery/initrd.img", txt)
        self.assertIn("chroma.img=/chroma-recovery/recovery.sqsh", txt)
        self.assertIn("chroma.rootfstype=squashfs", txt)
        self.assertIn("chroma.copy2ram=1", txt)

    def test_bls_entry_crud_and_protection(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            esp = pathlib.Path(td) / "esp"
            self._seed_esp(esp)

            entries = rec_core.list_boot_entries(esp)
            names = [e.filename for e in entries]
            self.assertEqual(names, ["android.conf", "chroma-recovery-piano.conf", "chromaos-piano.conf"])
            by_name = {e.filename: e for e in entries}
            self.assertTrue(by_name["chromaos-piano.conf"].is_default)
            self.assertTrue(by_name["chroma-recovery-piano.conf"].protected)
            self.assertTrue(by_name["android.conf"].protected)
            self.assertFalse(by_name["chromaos-piano.conf"].protected)

            rec_core.set_default_entry(esp, "chroma-recovery-piano.conf")
            self.assertEqual(rec_core.read_default_entry(esp), "chroma-recovery-piano.conf")

            # Protected entries cannot be deleted
            with self.assertRaises(PermissionError):
                rec_core.delete_boot_entry(esp, "chroma-recovery-piano.conf")
            with self.assertRaises(PermissionError):
                rec_core.delete_boot_entry(esp, "android.conf")

            # Backup, restore, and delete backup
            backup = rec_core.backup_boot_entry(esp, "chromaos-piano.conf", copy_assets=True)
            self.assertEqual(backup.filename, "chromaos-piano-backup.conf")
            self.assertIn("[Backup 7.4.0-rc6-piano-chromaos]", backup.title)
            self.assertTrue((esp / "chromaos-backup" / "Image").is_file())

            (esp / "chromaos" / "Image").write_bytes(_fake_arm64_image(b"BROKEN"))
            restored = rec_core.restore_backup_entry(esp, "chromaos-piano-backup.conf", "chromaos-piano.conf")
            self.assertEqual(restored.filename, "chromaos-piano.conf")
            self.assertIn(b"OLD_KERNEL", (esp / "chromaos" / "Image").read_bytes())

            rec_core.delete_boot_entry(esp, "chromaos-piano-backup.conf")
            self.assertFalse((esp / "loader" / "entries" / "chromaos-piano-backup.conf").exists())

    def test_update_kernel_replace_with_backup_and_new_entry(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = pathlib.Path(td)
            esp = root / "esp"
            os_root = root / "os_root"
            ksrc = root / "new_kernel"
            self._seed_esp(esp)
            os_root.mkdir()
            ksrc.mkdir()

            new_kver = "7.4.1-piano-chromaos"
            (ksrc / "Image").write_bytes(_fake_arm64_image(b"NEW_KERNEL_741"))
            (ksrc / "board.dtb").write_bytes(_fake_dtb(b"NEW_DTB_741"))
            _make_modules_tar_zst(ksrc / "modules.tar.zst", new_kver)

            res = rec_core.update_kernel(
                esp,
                "piano",
                board_name="Xiaomi Pad 8 Pro",
                source_mode="local_dir",
                source_path=ksrc,
                os_rootfs=os_root,
                new_entry_mode="replace_with_backup",
            )
            self.assertEqual(res["old_version"], "7.4.0-rc6-piano-chromaos")
            self.assertEqual(res["new_version"], new_kver)
            self.assertEqual(res["backup_entry"], "chromaos-piano-backup.conf")
            self.assertEqual(res["active_entry"], "chromaos-piano.conf")
            self.assertTrue(res["os_updated"])

            # Verify backup preserves old kernel & entry
            self.assertIn(b"OLD_KERNEL", (esp / "chromaos-backup" / "Image").read_bytes())
            self.assertIn(b"OLD_DTB", (esp / "chromaos-backup" / "board.dtb").read_bytes())
            b_ent = rec_core.parse_bls_entry(esp / "loader" / "entries" / "chromaos-piano-backup.conf")
            self.assertEqual(b_ent.linux, "/chromaos-backup/Image")
            self.assertEqual(b_ent.version, "7.4.0-rc6-piano-chromaos")

            # Verify primary ESP & OS rootfs got new kernel and modules
            self.assertIn(b"NEW_KERNEL_741", (esp / "chromaos" / "Image").read_bytes())
            self.assertIn(b"NEW_DTB_741", (esp / "chromaos" / "board.dtb").read_bytes())
            a_ent = rec_core.parse_bls_entry(esp / "loader" / "entries" / "chromaos-piano.conf")
            self.assertEqual(a_ent.version, new_kver)
            self.assertTrue((os_root / "usr" / "lib" / "modules" / new_kver / "modules.dep").is_file())
            self.assertTrue((os_root / "boot" / f"vmlinuz-{new_kver}").is_file())

            # Now test create_new_entry mode with another kernel version
            ksrc2 = root / "new_kernel_2"
            ksrc2.mkdir()
            kver2 = "7.5.0-piano-chromaos"
            (ksrc2 / "Image").write_bytes(_fake_arm64_image(b"NEW_KERNEL_750"))
            (ksrc2 / "board.dtb").write_bytes(_fake_dtb(b"NEW_DTB_750"))
            _make_modules_tar_zst(ksrc2 / "modules.tar.zst", kver2)

            res2 = rec_core.update_kernel(
                esp,
                "piano",
                board_name="Xiaomi Pad 8 Pro",
                source_mode="local_dir",
                source_path=ksrc2,
                os_rootfs=os_root,
                new_entry_mode="create_new_entry",
            )
            self.assertEqual(res2["active_entry"], f"chromaos-piano-{kver2}.conf")
            self.assertTrue((esp / "loader" / "entries" / f"chromaos-piano-{kver2}.conf").is_file())
            self.assertIn(b"NEW_KERNEL_750", (esp / f"chromaos-{kver2}" / "Image").read_bytes())
            # Previous active entry untouched!
            self.assertIn(b"NEW_KERNEL_741", (esp / "chromaos" / "Image").read_bytes())

    def test_update_kernel_rejects_corrupt_image_and_dtb(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = pathlib.Path(td)
            esp = root / "esp"
            bad = root / "bad_kernel"
            self._seed_esp(esp)
            bad.mkdir()
            (bad / "Image").write_bytes(b"NOT_AN_ARM64_IMAGE" * 10)
            (bad / "board.dtb").write_bytes(_fake_dtb(b"OK"))

            with self.assertRaises(ValueError):
                rec_core.update_kernel(esp, "piano", source_mode="local_dir", source_path=bad)
            # Original ESP untouched
            self.assertIn(b"OLD_KERNEL", (esp / "chromaos" / "Image").read_bytes())
            self.assertFalse((esp / "loader" / "entries" / "chromaos-piano-backup.conf").exists())

            (bad / "Image").write_bytes(_fake_arm64_image(b"OK"))
            (bad / "board.dtb").write_bytes(b"BAD_DTB")
            with self.assertRaises(ValueError):
                rec_core.update_kernel(esp, "piano", source_mode="local_dir", source_path=bad)
            self.assertIn(b"OLD_KERNEL", (esp / "chromaos" / "Image").read_bytes())


if __name__ == "__main__":
    unittest.main()
