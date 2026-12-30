#!/usr/bin/env python3
"""PyQt6 + QML backend bridge for Chroma Recovery."""
from __future__ import annotations

import pathlib
import subprocess
import sys
import threading
from typing import Any

HERE = pathlib.Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import recovery_core as core  # noqa: E402

from PyQt6.QtCore import QObject, QUrl, pyqtProperty, pyqtSignal, pyqtSlot  # noqa: E402
from PyQt6.QtGui import QGuiApplication  # noqa: E402
from PyQt6.QtQml import QQmlApplicationEngine  # noqa: E402


class RecoveryBackend(QObject):
    stateChanged = pyqtSignal()
    toastMessage = pyqtSignal(str)
    logAppended = pyqtSignal(str)

    def __init__(self) -> None:
        super().__init__()
        self._board = core.load_json_if_exists(
            HERE / "board.json",
            {
                "board": "xiaomi-piano",
                "name": "Xiaomi Pad 8 Pro",
                "codename": "piano",
                "soc": "sm8750",
                "distro": {"fedora_release": "45"},
                "boot": {"esp_subdir": "chromaos", "partlabel": "linux"},
                "kernel": {"version": "7.4.0-rc6-piano-chromaos", "dtb": "sm8750-xiaomi-piano-desktop.dtb"},
                "image": {"label": "chromaos-root"},
                "device_assets": {"rpm_name": "chromaos-device-xiaomi-piano"},
            },
        )
        self._editions = core.load_json_if_exists(HERE / "editions.json", {})
        self._esp_dir = core.discover_esp()
        self._busy = False
        self._progress = 0
        self._status_text = "就绪"
        self._log_text = ""
        self._entries: list[dict[str, Any]] = []
        self._wifi_list: list[dict[str, Any]] = []
        self._mirrors: list[dict[str, Any]] = [{**m, "ok": True, "latency_ms": 0} for m in core.MIRRORS]
        self._ssh_enabled = False
        self._ssh_pin = ""
        self._refresh_entries_sync()

    # -- Properties --

    @pyqtProperty(str, notify=stateChanged)
    def boardName(self) -> str:
        return str(self._board.get("name", "ChromaOS Device"))

    @pyqtProperty(str, notify=stateChanged)
    def boardMeta(self) -> str:
        soc = str(self._board.get("soc", "arm64")).upper()
        code = str(self._board.get("codename", "device"))
        return f"{soc} · {code}"

    @pyqtProperty(str, notify=stateChanged)
    def espStatus(self) -> str:
        return str(self._esp_dir) if self._esp_dir else "未挂载"

    @pyqtProperty(bool, notify=stateChanged)
    def busy(self) -> bool:
        return self._busy

    @pyqtProperty(int, notify=stateChanged)
    def progress(self) -> int:
        return self._progress

    @pyqtProperty(str, notify=stateChanged)
    def statusText(self) -> str:
        return self._status_text

    @pyqtProperty(str, notify=stateChanged)
    def logText(self) -> str:
        return self._log_text

    @pyqtProperty("QVariantList", notify=stateChanged)
    def entries(self) -> list[dict[str, Any]]:
        return self._entries

    @pyqtProperty("QVariantList", notify=stateChanged)
    def wifiList(self) -> list[dict[str, Any]]:
        return self._wifi_list

    @pyqtProperty("QVariantList", notify=stateChanged)
    def mirrors(self) -> list[dict[str, Any]]:
        return self._mirrors

    @pyqtProperty(bool, notify=stateChanged)
    def sshEnabled(self) -> bool:
        return self._ssh_enabled

    @pyqtProperty(str, notify=stateChanged)
    def sshPin(self) -> str:
        return self._ssh_pin

    # -- Internal helpers --

    def _refresh_entries_sync(self) -> None:
        if self._esp_dir is None:
            self._esp_dir = core.discover_esp()
        if self._esp_dir is not None:
            self._entries = [e.to_dict() for e in core.list_boot_entries(self._esp_dir)]
        else:
            self._entries = []

    def _set_progress(self, pct: int, msg: str) -> None:
        self._progress = pct
        self._status_text = msg
        self._log_text = (self._log_text + f"\n[{pct:3d}%] {msg}").strip()
        self.logAppended.emit(msg)
        self.stateChanged.emit()

    def _run_bg(self, fn) -> None:
        if self._busy:
            self.toastMessage.emit("当前有任务正在执行，请稍候")
            return
        self._busy = True
        self._progress = 0
        self._log_text = ""
        self.stateChanged.emit()

        def worker() -> None:
            try:
                fn()
            except Exception as exc:  # noqa: BLE001
                self._status_text = f"失败: {exc}"
                self._log_text = (self._log_text + f"\n[ERR] {exc}").strip()
                self.toastMessage.emit(f"操作失败: {exc}")
            finally:
                self._busy = False
                self._refresh_entries_sync()
                self.stateChanged.emit()

        threading.Thread(target=worker, daemon=True).start()

    # -- Slots: Boot entries --

    @pyqtSlot()
    def refreshEntries(self) -> None:
        self._refresh_entries_sync()
        self.stateChanged.emit()

    @pyqtSlot(str)
    def setDefaultEntry(self, filename: str) -> None:
        if not self._esp_dir:
            self.toastMessage.emit("未找到 ESP 分区")
            return
        try:
            core.set_default_entry(self._esp_dir, filename)
            self._refresh_entries_sync()
            self.toastMessage.emit(f"已设为默认启动项：{filename}")
            self.stateChanged.emit()
        except Exception as exc:  # noqa: BLE001
            self.toastMessage.emit(f"设置失败：{exc}")

    @pyqtSlot(str)
    def backupEntry(self, filename: str) -> None:
        if not self._esp_dir:
            self.toastMessage.emit("未找到 ESP 分区")
            return
        try:
            b = core.backup_boot_entry(self._esp_dir, filename, copy_assets=True)
            self._refresh_entries_sync()
            self.toastMessage.emit(f"已备份为：{b.filename}")
            self.stateChanged.emit()
        except Exception as exc:  # noqa: BLE001
            self.toastMessage.emit(f"备份失败：{exc}")

    @pyqtSlot(str, str)
    def restoreEntry(self, backup_filename: str, target_filename: str) -> None:
        if not self._esp_dir:
            self.toastMessage.emit("未找到 ESP 分区")
            return
        try:
            r = core.restore_backup_entry(self._esp_dir, backup_filename, target_filename)
            self._refresh_entries_sync()
            self.toastMessage.emit(f"已还原引导项：{r.filename}")
            self.stateChanged.emit()
        except Exception as exc:  # noqa: BLE001
            self.toastMessage.emit(f"还原失败：{exc}")

    @pyqtSlot(str)
    def deleteEntry(self, filename: str) -> None:
        if not self._esp_dir:
            self.toastMessage.emit("未找到 ESP 分区")
            return
        try:
            core.delete_boot_entry(self._esp_dir, filename)
            self._refresh_entries_sync()
            self.toastMessage.emit(f"已删除：{filename}")
            self.stateChanged.emit()
        except Exception as exc:  # noqa: BLE001
            self.toastMessage.emit(f"无法删除：{exc}")

    # -- Slots: Standard kernel update --

    @pyqtSlot(str, str, str)
    def updateKernel(self, source_mode: str, source_path: str, entry_mode: str) -> None:
        def job() -> None:
            esp = self._esp_dir or core.discover_esp()
            if esp is None:
                raise RuntimeError("未检测到 ESP 分区")
            codename = str(self._board.get("codename", "piano"))
            res = core.update_kernel(
                esp,
                codename,
                board_name=str(self._board.get("name", codename)),
                source_mode=source_mode,
                source_path=pathlib.Path(source_path) if source_path else None,
                new_entry_mode=entry_mode,
                progress_cb=self._set_progress,
            )
            self.toastMessage.emit(f"内核已更新至 {res['new_version']}（旧项已备份为 {res['backup_entry']}）")

        self._run_bg(job)

    # -- Slots: Online OS assembly --

    @pyqtSlot(str, bool, str, str, str, str)
    def installOsOnline(
        self,
        desktop: str,
        gaming: bool,
        mirror_id: str,
        mode: str,
        username: str,
        password: str,
    ) -> None:
        def job() -> None:
            esp = self._esp_dir or core.discover_esp()
            if esp is None:
                raise RuntimeError("未检测到 ESP 分区")
            target = pathlib.Path("/mnt/chroma-target")
            res = core.assemble_os_online(
                target,
                esp,
                self._board,
                self._editions,
                desktop=desktop,
                gaming=gaming,
                mirror_id=mirror_id,
                username=username or "chroma",
                password=password or "chromaos",
                mode=mode,
                progress_cb=self._set_progress,
            )
            self.toastMessage.emit(f"组装完成：{res['entry']} ({res['packages_count']} 个包)")

        self._run_bg(job)

    # -- Slots: Network & tools --

    @pyqtSlot()
    def scanWifi(self) -> None:
        def job() -> None:
            self._set_progress(30, "正在扫描周边无线网络…")
            self._wifi_list = core.scan_wifi()
            self._set_progress(100, f"发现 {len(self._wifi_list)} 个网络")

        self._run_bg(job)

    @pyqtSlot(str, str)
    def connectWifi(self, ssid: str, password: str) -> None:
        def job() -> None:
            self._set_progress(40, f"正在连接 {ssid}…")
            ok, msg = core.connect_wifi(ssid, password)
            if not ok:
                raise RuntimeError(msg or "连接失败")
            self._set_progress(100, f"已连接 {ssid}")
            self.toastMessage.emit(f"已连接 {ssid}")

        self._run_bg(job)

    @pyqtSlot()
    def testMirrors(self) -> None:
        def job() -> None:
            self._set_progress(30, "正在测速软件源镜像…")
            self._mirrors = core.benchmark_mirrors()
            self._set_progress(100, "镜像测速完成")
            self.toastMessage.emit("镜像测速完成")

        self._run_bg(job)

    @pyqtSlot(bool)
    def setSsh(self, enable: bool) -> None:
        info = core.toggle_ssh(enable)
        self._ssh_enabled = bool(info["enabled"])
        self._ssh_pin = str(info["pin"])
        self.toastMessage.emit(f"SSH 已开启（PIN: {self._ssh_pin}）" if self._ssh_enabled else "SSH 已关闭")
        self.stateChanged.emit()

    @pyqtSlot()
    def exportLogs(self) -> None:
        def job() -> None:
            self._set_progress(50, "正在收集系统与启动诊断日志…")
            out = core.export_diagnostic_logs(pathlib.Path("/tmp"))
            self._set_progress(100, f"已导出：{out}")
            self.toastMessage.emit(f"日志已打包：{out.name}")

        self._run_bg(job)

    @pyqtSlot(str)
    def powerAction(self, action: str) -> None:
        if action == "reboot":
            subprocess.Popen(["systemctl", "reboot"])
        elif action == "fastboot":
            subprocess.Popen(["systemctl", "reboot", "bootloader"])
        elif action == "poweroff":
            subprocess.Popen(["systemctl", "poweroff"])


def main() -> int:
    app = QGuiApplication(sys.argv)
    app.setApplicationName("Chroma Recovery")
    backend = RecoveryBackend()
    engine = QQmlApplicationEngine()
    engine.rootContext().setContextProperty("backend", backend)
    qml_path = HERE / "ui.qml"
    if not qml_path.is_file():
        qml_path = HERE / "recovery-ui.qml"
    engine.load(QUrl.fromLocalFile(str(qml_path)))
    if not engine.rootObjects():
        return 1
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
