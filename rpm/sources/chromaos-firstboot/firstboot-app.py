#!/usr/bin/env python3
"""ChromaOS First-Boot Out-of-Box Setup Wizard (Light Animated Edition)."""
from __future__ import annotations

import json
import os
import pathlib
import re
import subprocess
import sys

from PyQt6.QtCore import (
    QEasingCurve,
    QParallelAnimationGroup,
    QPoint,
    QPropertyAnimation,
    Qt,
    QThread,
    pyqtSignal,
)
from PyQt6.QtGui import QColor, QFont, QPixmap
from PyQt6.QtWidgets import (
    QApplication,
    QCheckBox,
    QComboBox,
    QFrame,
    QGraphicsDropShadowEffect,
    QGraphicsOpacityEffect,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMainWindow,
    QMessageBox,
    QPlainTextEdit,
    QProgressBar,
    QPushButton,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

EDITIONS_JSON = pathlib.Path("/usr/share/chromaos-firstboot/editions.json")
LOGO_PATH = pathlib.Path("/usr/share/pixmaps/chromaos-logo.png")
DONE_MARKER = pathlib.Path("/etc/chromaos-oobe-done")

MIRRORS = [
    ("aliyun", "Aliyun Direct (阿里云直连)", "https://mirrors.aliyun.com/fedora"),
    ("tuna", "Tsinghua TUNA (清华大学)", "https://mirrors.tuna.tsinghua.edu.cn/fedora"),
    ("nju", "Nanjing Univ NJU (南京大学)", "https://mirrors.nju.edu.cn/fedora"),
    ("official", "Fedora Official (官方源)", ""),
]

TIMEZONES = [
    "Asia/Shanghai",
    "Asia/Tokyo",
    "Asia/Singapore",
    "UTC",
    "America/Los_Angeles",
    "America/New_York",
    "Europe/London",
    "Europe/Berlin",
]

STRINGS = {
    "zh": {
        "steps": ["欢迎", "网络", "账户", "桌面", "安装"],
        "welcome_title": "你好，欢迎使用 ChromaOS",
        "welcome_sub": "选择系统语言与所在时区，轻触继续开始个性化设置。",
        "tz_label": "所在时区",
        "net_title": "连接无线网络",
        "net_sub": "选择 Wi-Fi 并配置软件下载源，稍后将在线安装你的桌面环境。",
        "scan_btn": "重新扫描",
        "pw_placeholder": "输入 Wi-Fi 密码（点击即可使用触控键盘）",
        "connect_btn": "加入网络",
        "mirror_label": "下载镜像源",
        "acct_title": "创建你的个人账户",
        "acct_sub": "用于桌面登录、系统管理员权限与局域网设备名。",
        "user_label": "用户名",
        "pass_label": "登录密码",
        "host_label": "设备名称",
        "autologin_chk": "开机免密自动进入桌面",
        "de_title": "选择桌面环境",
        "de_sub": "不同桌面将按需在线下载，可随时通过软件包管理器扩展。",
        "kde_title": "KDE Plasma 6",
        "kde_tag": "推荐",
        "kde_desc": "兼具平板触控与完整生产力，含系统信息、截图与硬件加速（约 900 MiB）",
        "gnome_title": "GNOME",
        "gnome_tag": "手势触控",
        "gnome_desc": "简洁现代的全屏概览与平板手势体验（约 750 MiB）",
        "min_title": "极简命令行模式",
        "min_tag": "0 MiB",
        "min_desc": "仅保留核心系统与 SSH 终端，不下载图形桌面",
        "gaming_chk": "附加 Gaming 游戏增强套件（Gamescope · MangoHud · Waydroid · FEX-Emu）",
        "fcitx_chk": "安装中文拼音输入法（Fcitx5）",
        "inst_title": "正在为你安装 ChromaOS",
        "inst_sub": "正在写入系统配置并拉取所选桌面组件，请勿关闭电源。",
        "back": "返回",
        "next": "继续",
        "start_install": "开始安装",
        "reboot_btn": "立即重启进入桌面",
        "finish_msg": "一切准备就绪，重启即可进入新桌面！",
        "net_online": "已连接",
        "net_offline": "未连接网络",
        "bad_user": "用户名需以小写字母开头，仅支持小写字母、数字、- 和 _。",
        "empty_pass": "密码不能为空。",
        "need_net": "安装 KDE / GNOME 需要先连接网络，或改选极简命令行模式。",
    },
    "en": {
        "steps": ["Welcome", "Network", "Account", "Desktop", "Install"],
        "welcome_title": "Hello, welcome to ChromaOS",
        "welcome_sub": "Choose your language and timezone to begin setting up your device.",
        "tz_label": "Timezone",
        "net_title": "Connect to Wi-Fi",
        "net_sub": "Connect to a network and choose your package mirror to install your desktop.",
        "scan_btn": "Rescan",
        "pw_placeholder": "Wi-Fi password (tap for on-screen keyboard)",
        "connect_btn": "Connect",
        "mirror_label": "Download Mirror",
        "acct_title": "Create Your Account",
        "acct_sub": "Set your login credentials and device hostname.",
        "user_label": "Username",
        "pass_label": "Password",
        "host_label": "Device Hostname",
        "autologin_chk": "Sign in automatically on startup",
        "de_title": "Choose Your Desktop",
        "de_sub": "Your selected environment will be downloaded and configured cleanly.",
        "kde_title": "KDE Plasma 6",
        "kde_tag": "Recommended",
        "kde_desc": "Rich tablet & desktop workspace with Info Center and Vulkan support (~900 MiB)",
        "gnome_title": "GNOME",
        "gnome_tag": "Touch Gestures",
        "gnome_desc": "Clean distraction-free gesture workflow (~750 MiB)",
        "min_title": "Minimal Console / SSH",
        "min_tag": "0 MiB",
        "min_desc": "Core base system & SSH only, zero extra download",
        "gaming_chk": "Add Gaming Suite (Gamescope · MangoHud · Waydroid · FEX-Emu)",
        "fcitx_chk": "Add Chinese Pinyin Input Method (Fcitx5)",
        "inst_title": "Installing ChromaOS",
        "inst_sub": "Configuring system settings and installing selected packages...",
        "back": "Back",
        "next": "Continue",
        "start_install": "Install Now",
        "reboot_btn": "Restart into Desktop",
        "finish_msg": "Everything is ready. Restart to enter your desktop!",
        "net_online": "Connected",
        "net_offline": "Not connected",
        "bad_user": "Username must start with a-z and contain only lowercase letters, digits, - or _.",
        "empty_pass": "Password cannot be empty.",
        "need_net": "Network access is required to install KDE or GNOME, or select Minimal.",
    },
}

LIGHT_QSS = """
QMainWindow, QWidget#Canvas {
    background-color: #F4F6FA;
    color: #111827;
    font-family: "Noto Sans CJK SC", "Noto Sans", sans-serif;
    font-size: 14px;
}
QFrame#Sheet {
    background-color: #FFFFFF;
    border: 1px solid #E5E9F0;
    border-radius: 22px;
}
QFrame#OptionCard {
    background-color: #FAFBFC;
    border: 1.5px solid #E2E8F0;
    border-radius: 14px;
}
QFrame#OptionCard:hover {
    background-color: #F1F5F9;
    border-color: #CBD5E1;
}
QFrame#OptionCard[selected="true"] {
    background-color: #EFF6FF;
    border: 2px solid #2563EB;
}
QLabel {
    background: transparent;
    color: #111827;
}
QLabel#Headline {
    font-size: 25px;
    font-weight: 700;
    color: #0F172A;
}
QLabel#Subtext {
    font-size: 14px;
    color: #64748B;
}
QLabel#FieldLabel {
    font-size: 13px;
    font-weight: 600;
    color: #475569;
}
QLabel#TagPill {
    background-color: #E0E7FF;
    color: #1D4ED8;
    border-radius: 9px;
    padding: 2px 10px;
    font-size: 12px;
    font-weight: 600;
}
QLabel#StepDot {
    color: #94A3B8;
    font-size: 13px;
    font-weight: 600;
    padding: 4px 10px;
    border-radius: 11px;
}
QLabel#StepDot[state="active"] {
    background-color: #EFF6FF;
    color: #2563EB;
}
QLabel#StepDot[state="done"] {
    color: #10B981;
}
QPushButton {
    background-color: #FFFFFF;
    color: #1E293B;
    border: 1px solid #CBD5E1;
    border-radius: 11px;
    padding: 10px 22px;
    font-weight: 600;
    font-size: 14px;
}
QPushButton:hover {
    background-color: #F8FAFC;
    border-color: #94A3B8;
}
QPushButton:pressed {
    background-color: #E2E8F0;
}
QPushButton#Primary {
    background-color: #2563EB;
    color: #FFFFFF;
    border: none;
}
QPushButton#Primary:hover {
    background-color: #1D4ED8;
}
QPushButton#Primary:pressed {
    background-color: #1E40AF;
}
QPushButton:disabled {
    background-color: #F1F5F9;
    color: #94A3B8;
    border-color: #E2E8F0;
}
QLineEdit, QComboBox, QListWidget, QPlainTextEdit {
    background-color: #F8FAFC;
    color: #0F172A;
    border: 1.5px solid #E2E8F0;
    border-radius: 11px;
    padding: 10px 12px;
    font-size: 14px;
}
QLineEdit:focus, QComboBox:focus {
    background-color: #FFFFFF;
    border-color: #2563EB;
}
QListWidget::item {
    padding: 11px 12px;
    border-radius: 8px;
}
QListWidget::item:selected {
    background-color: #EFF6FF;
    color: #1D4ED8;
    font-weight: 600;
}
QCheckBox {
    color: #334155;
    spacing: 10px;
    font-size: 14px;
    padding: 4px 2px;
}
QProgressBar {
    background-color: #E2E8F0;
    border: none;
    border-radius: 6px;
    min-height: 10px;
    max-height: 10px;
    text-align: center;
    color: transparent;
}
QProgressBar::chunk {
    background-color: #2563EB;
    border-radius: 6px;
}
QWidget#KeyboardTray {
    background-color: #E8ECF2;
    border-top: 1px solid #D5DCE6;
    border-bottom-left-radius: 22px;
    border-bottom-right-radius: 22px;
}
QPushButton#KeyBtn {
    background-color: #FFFFFF;
    color: #0F172A;
    border: 1px solid #D1D8E2;
    border-radius: 8px;
    padding: 7px 4px;
    font-size: 14px;
    font-weight: 500;
    min-width: 28px;
}
QPushButton#KeyBtn:pressed {
    background-color: #DBEAFE;
}
QPushButton#KeySpecial {
    background-color: #D7DEE8;
    color: #1E293B;
    border: none;
    border-radius: 8px;
    padding: 7px 10px;
    font-size: 13px;
    font-weight: 600;
}
"""


def run_cmd(cmd: list[str], *, check: bool = True) -> subprocess.CompletedProcess[str]:
    return subprocess.run(cmd, check=check, text=True, capture_output=True)


def add_soft_shadow(widget: QWidget, blur: int = 36, dy: int = 10, alpha: int = 24) -> None:
    eff = QGraphicsDropShadowEffect(widget)
    eff.setBlurRadius(blur)
    eff.setOffset(0, dy)
    eff.setColor(QColor(15, 23, 42, alpha))
    widget.setGraphicsEffect(eff)


def current_network_summary() -> tuple[bool, str]:
    res = run_cmd(["nmcli", "-t", "-f", "DEVICE,TYPE,STATE,CONNECTION", "dev"], check=False)
    for line in res.stdout.splitlines():
        parts = line.split(":")
        if len(parts) >= 4 and parts[2] == "connected":
            dev, conn = parts[0], parts[3]
            ip_res = run_cmd(["nmcli", "-g", "IP4.ADDRESS", "dev", "show", dev], check=False)
            ip = ip_res.stdout.strip().splitlines()[0] if ip_res.stdout.strip() else ""
            return True, f"{conn} ({ip or dev})"
    return False, ""


def apply_mirror_url(mirror_base: str) -> None:
    for repo_dir in (
        pathlib.Path("/etc/yum.repos.d"),
        pathlib.Path("/etc/distro.repos.d"),
        pathlib.Path("/usr/share/dnf5/repos.d"),
    ):
        if not repo_dir.is_dir():
            continue
        for repo in repo_dir.glob("fedora*.repo"):
            txt = repo.read_text(encoding="utf-8", errors="ignore")
            if "cisco" in repo.name:
                repo.write_text(re.sub(r"enabled\s*=\s*1", "enabled=0", txt), encoding="utf-8")
                continue
            out: list[str] = []
            for line in txt.splitlines():
                if mirror_base:
                    if line.startswith("metalink="):
                        out.append(f"# {line}")
                        if "fedora-updates" in repo.name:
                            out.append(f"baseurl={mirror_base}/updates/$releasever/Everything/$basearch/")
                        else:
                            out.append(f"baseurl={mirror_base}/releases/$releasever/Everything/$basearch/os/")
                    elif line.startswith("baseurl=") and ("updates/" in line or "releases/" in line):
                        continue
                    else:
                        out.append(line)
                else:
                    if line.startswith("# metalink="):
                        out.append(line[2:])
                    elif line.startswith("baseurl=") and ("updates/" in line or "releases/" in line):
                        continue
                    else:
                        out.append(line)
            repo.write_text("\n".join(out) + "\n", encoding="utf-8")


class OptionCard(QFrame):
    clicked = pyqtSignal(str)

    def __init__(self, key: str, title: str = "", subtitle: str = "", tag: str = "") -> None:
        super().__init__()
        self.key = key
        self.setObjectName("OptionCard")
        self.setCursor(Qt.CursorShape.PointingHandCursor)

        lay = QHBoxLayout(self)
        lay.setContentsMargins(16, 13, 16, 13)
        lay.setSpacing(12)

        text_col = QVBoxLayout()
        text_col.setSpacing(3)
        top_row = QHBoxLayout()
        top_row.setSpacing(8)
        self.title_lbl = QLabel(title)
        self.title_lbl.setFont(QFont("Noto Sans CJK SC", 14, QFont.Weight.DemiBold))
        top_row.addWidget(self.title_lbl)

        self.tag_lbl = QLabel(tag)
        self.tag_lbl.setObjectName("TagPill")
        self.tag_lbl.setVisible(bool(tag))
        top_row.addWidget(self.tag_lbl)
        top_row.addStretch()
        text_col.addLayout(top_row)

        self.sub_lbl = QLabel(subtitle)
        self.sub_lbl.setObjectName("Subtext")
        self.sub_lbl.setWordWrap(True)
        self.sub_lbl.setVisible(bool(subtitle))
        text_col.addWidget(self.sub_lbl)
        lay.addLayout(text_col, 1)

        self.check_lbl = QLabel("●")
        self.check_lbl.setStyleSheet("color: #CBD5E1; font-size: 16px;")
        lay.addWidget(self.check_lbl)

    def set_texts(self, title: str, subtitle: str = "", tag: str = "") -> None:
        self.title_lbl.setText(title)
        self.sub_lbl.setText(subtitle)
        self.sub_lbl.setVisible(bool(subtitle))
        self.tag_lbl.setText(tag)
        self.tag_lbl.setVisible(bool(tag))

    def set_selected(self, selected: bool) -> None:
        self.setProperty("selected", "true" if selected else "false")
        self.check_lbl.setText("✓" if selected else "○")
        self.check_lbl.setStyleSheet(
            f"color: {'#2563EB' if selected else '#CBD5E1'}; font-size: 17px; font-weight: bold;"
        )
        self.style().unpolish(self)
        self.style().polish(self)

    def mousePressEvent(self, event) -> None:
        self.clicked.emit(self.key)
        super().mousePressEvent(event)


class AnimatedStack(QStackedWidget):
    def __init__(self) -> None:
        super().__init__()
        self._anim_running = False
        self._group: QParallelAnimationGroup | None = None

    def slide_to(self, target_idx: int) -> None:
        cur_idx = self.currentIndex()
        if target_idx == cur_idx or self._anim_running:
            self.setCurrentIndex(target_idx)
            return
        cur_w = self.currentWidget()
        next_w = self.widget(target_idx)
        if not cur_w or not next_w:
            self.setCurrentIndex(target_idx)
            return

        direction = 1 if target_idx > cur_idx else -1
        offset = 38 * direction
        next_w.setGeometry(0, 0, self.width(), self.height())
        eff = QGraphicsOpacityEffect(next_w)
        next_w.setGraphicsEffect(eff)
        eff.setOpacity(0.0)

        self.setCurrentIndex(target_idx)

        anim_pos = QPropertyAnimation(next_w, b"pos", self)
        anim_pos.setDuration(240)
        anim_pos.setStartValue(QPoint(offset, 0))
        anim_pos.setEndValue(QPoint(0, 0))
        anim_pos.setEasingCurve(QEasingCurve.Type.OutCubic)

        anim_op = QPropertyAnimation(eff, b"opacity", self)
        anim_op.setDuration(240)
        anim_op.setStartValue(0.0)
        anim_op.setEndValue(1.0)
        anim_op.setEasingCurve(QEasingCurve.Type.OutCubic)

        self._anim_running = True
        self._group = QParallelAnimationGroup(self)
        self._group.addAnimation(anim_pos)
        self._group.addAnimation(anim_op)

        def _done() -> None:
            next_w.setGraphicsEffect(None)
            self._anim_running = False

        self._group.finished.connect(_done)
        self._group.start()


class TouchKeyboard(QWidget):
    """Collapsible Wayland-safe on-screen QWERTY keyboard drawer."""

    ROWS_LOWER = [
        list("1234567890"),
        list("qwertyuiop"),
        list("asdfghjkl"),
        ["SHIFT", *list("zxcvbnm"), "BS"],
    ]
    ROWS_SYM = [
        list("!@#$%^&*()"),
        list("-_=+[]{}\\|"),
        list(";:'\",.<>/?"),
        ["ABC", *list("~`"), "BS"],
    ]

    def __init__(self) -> None:
        super().__init__()
        self.setObjectName("KeyboardTray")
        self.target: QLineEdit | None = None
        self.shifted = False
        self.sym_mode = False
        self.setMaximumHeight(0)
        self._anim: QPropertyAnimation | None = None

        self.root = QVBoxLayout(self)
        self.root.setContentsMargins(14, 10, 14, 12)
        self.root.setSpacing(6)
        self.grid_widget = QWidget()
        self.grid = QVBoxLayout(self.grid_widget)
        self.grid.setContentsMargins(0, 0, 0, 0)
        self.grid.setSpacing(6)
        self.root.addWidget(self.grid_widget)
        self._rebuild_keys()

    def _clear_layout(self, layout) -> None:
        while layout.count():
            item = layout.takeAt(0)
            if item.widget():
                item.widget().deleteLater()
            elif item.layout():
                self._clear_layout(item.layout())

    def _rebuild_keys(self) -> None:
        self._clear_layout(self.grid)
        rows = self.ROWS_SYM if self.sym_mode else self.ROWS_LOWER
        for row in rows:
            hl = QHBoxLayout()
            hl.setSpacing(5)
            for k in row:
                btn = QPushButton()
                btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
                if k in ("SHIFT", "BS", "ABC"):
                    btn.setObjectName("KeySpecial")
                    label = "⇧" if k == "SHIFT" else ("⌫" if k == "BS" else "ABC")
                    btn.setText(label)
                    btn.clicked.connect(lambda _, act=k: self._on_special(act))
                else:
                    ch = k.upper() if (self.shifted and not self.sym_mode) else k
                    btn.setObjectName("KeyBtn")
                    btn.setText(ch)
                    btn.clicked.connect(lambda _, c=ch: self._insert(c))
                hl.addWidget(btn)
            self.grid.addLayout(hl)

        bottom = QHBoxLayout()
        bottom.setSpacing(6)
        sym_btn = QPushButton("?123" if not self.sym_mode else "ABC")
        sym_btn.setObjectName("KeySpecial")
        sym_btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        sym_btn.clicked.connect(lambda: self._on_special("SYM"))
        space_btn = QPushButton("Space")
        space_btn.setObjectName("KeyBtn")
        space_btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        space_btn.clicked.connect(lambda: self._insert(" "))
        done_btn = QPushButton("完成")
        done_btn.setObjectName("Primary")
        done_btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        done_btn.clicked.connect(self.slide_hide)
        bottom.addWidget(sym_btn, 1)
        bottom.addWidget(space_btn, 4)
        bottom.addWidget(done_btn, 1)
        self.grid.addLayout(bottom)

    def _insert(self, ch: str) -> None:
        if self.target:
            self.target.insert(ch)
            if self.shifted:
                self.shifted = False
                self._rebuild_keys()

    def _on_special(self, act: str) -> None:
        if act == "BS" and self.target:
            self.target.backspace()
        elif act == "SHIFT":
            self.shifted = not self.shifted
            self._rebuild_keys()
        elif act in ("SYM", "ABC"):
            self.sym_mode = not self.sym_mode
            self._rebuild_keys()

    def slide_show(self, target: QLineEdit) -> None:
        self.target = target
        if self.maximumHeight() > 10:
            return
        self._animate_height(0, 205)

    def slide_hide(self) -> None:
        if self.target:
            self.target.clearFocus()
            self.target = None
        if self.maximumHeight() == 0:
            return
        self._animate_height(self.height(), 0)

    def _animate_height(self, start: int, end: int) -> None:
        self._anim = QPropertyAnimation(self, b"maximumHeight", self)
        self._anim.setDuration(200)
        self._anim.setStartValue(start)
        self._anim.setEndValue(end)
        self._anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._anim.start()


class WifiWorker(QThread):
    scanned = pyqtSignal(list)
    connected = pyqtSignal(bool, str)

    def __init__(self, mode: str, ssid: str = "", password: str = "") -> None:
        super().__init__()
        self.mode = mode
        self.ssid = ssid
        self.password = password

    def run(self) -> None:
        if self.mode == "scan":
            res = run_cmd(
                ["nmcli", "-t", "-f", "IN-USE,SSID,SIGNAL,SECURITY", "dev", "wifi", "list", "--rescan", "yes"],
                check=False,
            )
            seen: set[str] = set()
            items: list[tuple[str, str, str, str]] = []
            for line in res.stdout.splitlines():
                parts = line.split(":")
                if len(parts) < 4:
                    continue
                in_use, ssid, sig, sec = parts[0], parts[1].strip(), parts[2], parts[3]
                if not ssid or ssid in seen:
                    continue
                seen.add(ssid)
                items.append((in_use, ssid, sig, sec))
            self.scanned.emit(items)
        elif self.mode == "connect":
            cmd = ["nmcli", "dev", "wifi", "connect", self.ssid]
            if self.password:
                cmd += ["password", self.password]
            res = run_cmd(cmd, check=False)
            ok = res.returncode == 0
            msg = res.stdout.strip() or res.stderr.strip() or ("OK" if ok else "Failed")
            self.connected.emit(ok, msg)


class InstallWorker(QThread):
    log_line = pyqtSignal(str)
    progress = pyqtSignal(int)
    finished_ok = pyqtSignal(bool, str)

    def __init__(self, cfg: dict) -> None:
        super().__init__()
        self.cfg = cfg

    def _run_stream(self, cmd: list[str], base_pct: int, span_pct: int) -> int:
        self.log_line.emit(f"$ {' '.join(cmd)}")
        proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, bufsize=1)
        assert proc.stdout is not None
        for raw in proc.stdout:
            line = raw.rstrip()
            if line:
                self.log_line.emit(line)
            m = re.search(r"\[\s*(\d+)\s*/\s*(\d+)\s*\]", line)
            if m:
                cur, tot = int(m.group(1)), max(1, int(m.group(2)))
                self.progress.emit(min(98, base_pct + int(span_pct * cur / tot)))
        return proc.wait()

    def run(self) -> None:
        try:
            self.progress.emit(5)
            lang = self.cfg["lang"]
            tz = self.cfg["timezone"]
            user = self.cfg["username"]
            pw = self.cfg["password"]
            host = self.cfg["hostname"]
            desktop = self.cfg["desktop"]
            gaming = self.cfg["gaming"]
            fcitx = self.cfg["fcitx"]
            autologin = self.cfg["autologin"]
            mirror = self.cfg["mirror"]

            self.log_line.emit(f"Setting locale={lang}, timezone={tz}, hostname={host}...")
            pathlib.Path("/etc/locale.conf").write_text(f"LANG={lang}\n", encoding="utf-8")
            run_cmd(["timedatectl", "set-timezone", tz], check=False)
            pathlib.Path("/etc/hostname").write_text(f"{host}\n", encoding="utf-8")
            run_cmd(["hostnamectl", "set-hostname", host], check=False)

            self.progress.emit(10)
            self.log_line.emit(f"Configuring user '{user}'...")
            if run_cmd(["id", "-u", user], check=False).returncode != 0:
                run_cmd(["useradd", "-m", "-G", "wheel,video,render,audio,input", "-s", "/bin/bash", user])
            subprocess.run(["chpasswd"], input=f"{user}:{pw}\n", text=True, check=True)

            if mirror is not None:
                self.log_line.emit(f"Applying DNF5 mirror: {mirror or 'official'}")
                apply_mirror_url(mirror)

            self.progress.emit(15)
            if desktop != "minimal":
                editions = json.loads(EDITIONS_JSON.read_text(encoding="utf-8"))
                ed = editions[desktop]
                pkgs = list(ed["packages"])
                opt_pkgs = list(ed.get("optional_packages", []))
                if lang.startswith("zh"):
                    pkgs.append("glibc-langpack-zh")
                if fcitx:
                    opt_pkgs.extend(["fcitx5", "fcitx5-chinese-addons", "fcitx5-autostart"])
                if gaming and "gaming" in editions:
                    opt_pkgs.extend(editions["gaming"].get("optional_packages", []))

                rc = self._run_stream(["dnf5", "install", "-y", "--allowerasing", *pkgs], base_pct=15, span_pct=65)
                if rc != 0:
                    self.finished_ok.emit(False, f"dnf5 install failed with code {rc}")
                    return

                if opt_pkgs:
                    self._run_stream(
                        ["dnf5", "install", "-y", "--skip-unavailable", "--setopt=install_weak_deps=False", *opt_pkgs],
                        base_pct=80,
                        span_pct=12,
                    )

                for unit in ed.get("systemd_enable", []):
                    run_cmd(["systemctl", "enable", f"{unit}.service"], check=False)
                run_cmd(["systemctl", "set-default", ed.get("default_target", "graphical.target")], check=False)

                if autologin:
                    if desktop == "kde":
                        d = pathlib.Path("/etc/sddm.conf.d")
                        d.mkdir(parents=True, exist_ok=True)
                        (d / "20-chromaos-autologin.conf").write_text(
                            f"[Autologin]\nUser={user}\nSession=plasma\nRelogin=false\n",
                            encoding="utf-8",
                        )
                    elif desktop == "gnome":
                        g = pathlib.Path("/etc/gdm/custom.conf")
                        g.parent.mkdir(parents=True, exist_ok=True)
                        g.write_text(f"[daemon]\nAutomaticLoginEnable=True\nAutomaticLogin={user}\n", encoding="utf-8")

            self.progress.emit(95)
            DONE_MARKER.write_text("completed\n", encoding="utf-8")
            run_cmd(["systemctl", "disable", "chromaos-firstboot.service"], check=False)
            self.progress.emit(100)
            self.finished_ok.emit(True, "OK")
        except Exception as exc:
            self.log_line.emit(f"ERROR: {exc}")
            self.finished_ok.emit(False, str(exc))


class ChromaFirstBoot(QMainWindow):
    def __init__(self) -> None:
        super().__init__()
        self.lang_code = "zh"
        self.selected_de = "kde"
        self.wifi_worker: WifiWorker | None = None
        self.install_worker: InstallWorker | None = None
        self._pbar_anim: QPropertyAnimation | None = None
        self.setWindowTitle("ChromaOS 45 Setup")

        canvas = QWidget()
        canvas.setObjectName("Canvas")
        self.setCentralWidget(canvas)
        outer = QVBoxLayout(canvas)
        outer.setContentsMargins(42, 26, 42, 26)
        outer.setAlignment(Qt.AlignmentFlag.AlignCenter)

        self.sheet = QFrame()
        self.sheet.setObjectName("Sheet")
        self.sheet.setMaximumWidth(780)
        self.sheet.setMinimumWidth(640)
        add_soft_shadow(self.sheet)
        sheet_v = QVBoxLayout(self.sheet)
        sheet_v.setContentsMargins(0, 0, 0, 0)
        sheet_v.setSpacing(0)

        body = QWidget()
        body_v = QVBoxLayout(body)
        body_v.setContentsMargins(36, 28, 36, 24)
        body_v.setSpacing(18)

        # Clean top header + step indicators
        hdr = QHBoxLayout()
        hdr.setSpacing(10)
        if LOGO_PATH.is_file():
            pix = QPixmap(str(LOGO_PATH)).scaled(
                36, 36, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation
            )
            logo = QLabel()
            logo.setPixmap(pix)
            hdr.addWidget(logo)
        brand = QLabel("ChromaOS")
        brand.setFont(QFont("Noto Sans CJK SC", 16, QFont.Weight.Bold))
        hdr.addWidget(brand)
        hdr.addStretch()

        self.step_pills: list[QLabel] = []
        for i in range(5):
            pill = QLabel()
            pill.setObjectName("StepDot")
            self.step_pills.append(pill)
            hdr.addWidget(pill)
        body_v.addLayout(hdr)

        self.stack = AnimatedStack()
        body_v.addWidget(self.stack, 1)

        self._build_page_welcome()
        self._build_page_network()
        self._build_page_account()
        self._build_page_desktop()
        self._build_page_install()

        # Footer buttons
        nav = QHBoxLayout()
        self.back_btn = QPushButton()
        self.back_btn.clicked.connect(self._go_back)
        self.next_btn = QPushButton()
        self.next_btn.setObjectName("Primary")
        self.next_btn.clicked.connect(self._go_next)
        nav.addWidget(self.back_btn)
        nav.addStretch()
        nav.addWidget(self.next_btn)
        body_v.addLayout(nav)

        sheet_v.addWidget(body, 1)
        self.kbd = TouchKeyboard()
        sheet_v.addWidget(self.kbd)
        outer.addWidget(self.sheet, 1)

        app = QApplication.instance()
        if isinstance(app, QApplication):
            app.focusChanged.connect(self._on_focus_changed)

        self._apply_strings()
        self._update_nav()
        self._refresh_net_status()

    def _tr(self, key: str):
        return STRINGS[self.lang_code][key]

    def _on_focus_changed(self, _old, new) -> None:
        if isinstance(new, QLineEdit) and not new.isReadOnly():
            self.kbd.slide_show(new)

    def _build_page_welcome(self) -> None:
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setSpacing(14)

        if LOGO_PATH.is_file():
            hero = QLabel()
            hero.setPixmap(
                QPixmap(str(LOGO_PATH)).scaled(
                    84, 84, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation
                )
            )
            lay.addWidget(hero)

        self.w_title = QLabel()
        self.w_title.setObjectName("Headline")
        self.w_sub = QLabel()
        self.w_sub.setObjectName("Subtext")
        self.w_sub.setWordWrap(True)
        lay.addWidget(self.w_title)
        lay.addWidget(self.w_sub)

        lang_row = QHBoxLayout()
        lang_row.setSpacing(12)
        self.card_zh = OptionCard("zh", "简体中文", "zh_CN.UTF-8", "默认")
        self.card_en = OptionCard("en", "English", "en_US.UTF-8", "")
        self.card_zh.clicked.connect(self._select_lang)
        self.card_en.clicked.connect(self._select_lang)
        self.card_zh.set_selected(True)
        self.card_en.set_selected(False)
        lang_row.addWidget(self.card_zh)
        lang_row.addWidget(self.card_en)
        lay.addLayout(lang_row)

        self.lbl_tz = QLabel()
        self.lbl_tz.setObjectName("FieldLabel")
        self.tz_combo = QComboBox()
        self.tz_combo.addItems(TIMEZONES)
        lay.addWidget(self.lbl_tz)
        lay.addWidget(self.tz_combo)
        lay.addStretch()
        self.stack.addWidget(w)

    def _build_page_network(self) -> None:
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setSpacing(12)

        self.n_title = QLabel()
        self.n_title.setObjectName("Headline")
        self.n_sub = QLabel()
        self.n_sub.setObjectName("Subtext")
        self.n_sub.setWordWrap(True)
        lay.addWidget(self.n_title)
        lay.addWidget(self.n_sub)

        top = QHBoxLayout()
        self.net_status_lbl = QLabel()
        self.scan_btn = QPushButton()
        self.scan_btn.clicked.connect(self._scan_wifi)
        top.addWidget(self.net_status_lbl)
        top.addStretch()
        top.addWidget(self.scan_btn)
        lay.addLayout(top)

        self.wifi_list = QListWidget()
        lay.addWidget(self.wifi_list, 1)

        pw_row = QHBoxLayout()
        self.wifi_pw = QLineEdit()
        self.wifi_pw.setEchoMode(QLineEdit.EchoMode.Password)
        self.conn_btn = QPushButton()
        self.conn_btn.clicked.connect(self._connect_wifi)
        pw_row.addWidget(self.wifi_pw, 1)
        pw_row.addWidget(self.conn_btn)
        lay.addLayout(pw_row)

        self.lbl_mirror = QLabel()
        self.lbl_mirror.setObjectName("FieldLabel")
        self.mirror_combo = QComboBox()
        for _, label, url in MIRRORS:
            self.mirror_combo.addItem(label, url)
        lay.addWidget(self.lbl_mirror)
        lay.addWidget(self.mirror_combo)
        self.stack.addWidget(w)

    def _build_page_account(self) -> None:
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setSpacing(12)

        self.a_title = QLabel()
        self.a_title.setObjectName("Headline")
        self.a_sub = QLabel()
        self.a_sub.setObjectName("Subtext")
        lay.addWidget(self.a_title)
        lay.addWidget(self.a_sub)

        self.lbl_user = QLabel()
        self.lbl_user.setObjectName("FieldLabel")
        self.in_user = QLineEdit("chroma")
        self.lbl_pass = QLabel()
        self.lbl_pass.setObjectName("FieldLabel")
        self.in_pass = QLineEdit("chromaos")
        self.in_pass.setEchoMode(QLineEdit.EchoMode.Password)
        self.lbl_host = QLabel()
        self.lbl_host.setObjectName("FieldLabel")
        default_host = "chromaos-piano"
        hp = pathlib.Path("/etc/hostname")
        if hp.is_file() and hp.read_text(encoding="utf-8").strip():
            default_host = hp.read_text(encoding="utf-8").strip()
        self.in_host = QLineEdit(default_host)
        self.chk_autologin = QCheckBox()
        self.chk_autologin.setChecked(True)

        for item in (self.lbl_user, self.in_user, self.lbl_pass, self.in_pass, self.lbl_host, self.in_host, self.chk_autologin):
            lay.addWidget(item)
        lay.addStretch()
        self.stack.addWidget(w)

    def _build_page_desktop(self) -> None:
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setSpacing(10)

        self.d_title = QLabel()
        self.d_title.setObjectName("Headline")
        self.d_sub = QLabel()
        self.d_sub.setObjectName("Subtext")
        lay.addWidget(self.d_title)
        lay.addWidget(self.d_sub)

        self.de_cards: dict[str, OptionCard] = {}
        for key in ("kde", "gnome", "minimal"):
            card = OptionCard(key)
            card.clicked.connect(self._select_de)
            self.de_cards[key] = card
            lay.addWidget(card)
        self._select_de("kde")

        self.chk_gaming = QCheckBox()
        self.chk_fcitx = QCheckBox()
        self.chk_fcitx.setChecked(True)
        lay.addWidget(self.chk_gaming)
        lay.addWidget(self.chk_fcitx)
        lay.addStretch()
        self.stack.addWidget(w)

    def _build_page_install(self) -> None:
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setSpacing(14)

        self.i_title = QLabel()
        self.i_title.setObjectName("Headline")
        self.i_sub = QLabel()
        self.i_sub.setObjectName("Subtext")
        lay.addWidget(self.i_title)
        lay.addWidget(self.i_sub)

        self.pbar = QProgressBar()
        self.pbar.setRange(0, 100)
        lay.addWidget(self.pbar)

        self.log_view = QPlainTextEdit()
        self.log_view.setReadOnly(True)
        self.log_view.setFont(QFont("monospace", 11))
        lay.addWidget(self.log_view, 1)

        self.reboot_btn = QPushButton()
        self.reboot_btn.setObjectName("Primary")
        self.reboot_btn.setVisible(False)
        self.reboot_btn.clicked.connect(lambda: run_cmd(["systemctl", "reboot"], check=False))
        lay.addWidget(self.reboot_btn)
        self.stack.addWidget(w)

    def _select_lang(self, code: str) -> None:
        self.lang_code = code
        self.card_zh.set_selected(code == "zh")
        self.card_en.set_selected(code == "en")
        self.chk_fcitx.setChecked(code == "zh")
        self._apply_strings()

    def _select_de(self, key: str) -> None:
        self.selected_de = key
        for k, card in self.de_cards.items():
            card.set_selected(k == key)

    def _apply_strings(self) -> None:
        steps = self._tr("steps")
        for i, pill in enumerate(self.step_pills):
            pill.setText(steps[i])
        self.w_title.setText(self._tr("welcome_title"))
        self.w_sub.setText(self._tr("welcome_sub"))
        self.lbl_tz.setText(self._tr("tz_label"))
        self.n_title.setText(self._tr("net_title"))
        self.n_sub.setText(self._tr("net_sub"))
        self.scan_btn.setText(self._tr("scan_btn"))
        self.wifi_pw.setPlaceholderText(self._tr("pw_placeholder"))
        self.conn_btn.setText(self._tr("connect_btn"))
        self.lbl_mirror.setText(self._tr("mirror_label"))
        self.a_title.setText(self._tr("acct_title"))
        self.a_sub.setText(self._tr("acct_sub"))
        self.lbl_user.setText(self._tr("user_label"))
        self.lbl_pass.setText(self._tr("pass_label"))
        self.lbl_host.setText(self._tr("host_label"))
        self.chk_autologin.setText(self._tr("autologin_chk"))
        self.d_title.setText(self._tr("de_title"))
        self.d_sub.setText(self._tr("de_sub"))
        self.de_cards["kde"].set_texts(self._tr("kde_title"), self._tr("kde_desc"), self._tr("kde_tag"))
        self.de_cards["gnome"].set_texts(self._tr("gnome_title"), self._tr("gnome_desc"), self._tr("gnome_tag"))
        self.de_cards["minimal"].set_texts(self._tr("min_title"), self._tr("min_desc"), self._tr("min_tag"))
        self.chk_gaming.setText(self._tr("gaming_chk"))
        self.chk_fcitx.setText(self._tr("fcitx_chk"))
        self.i_title.setText(self._tr("inst_title"))
        self.i_sub.setText(self._tr("inst_sub"))
        self.back_btn.setText(self._tr("back"))
        self.reboot_btn.setText(self._tr("reboot_btn"))
        self._update_nav()

    def _refresh_net_status(self) -> None:
        ok, desc = current_network_summary()
        if ok:
            self.net_status_lbl.setText(f"<span style='color:#059669;font-weight:600;'>● {self._tr('net_online')}: {desc}</span>")
        else:
            self.net_status_lbl.setText(f"<span style='color:#DC2626;font-weight:600;'>● {self._tr('net_offline')}</span>")

    def _scan_wifi(self) -> None:
        self.scan_btn.setEnabled(False)
        self.wifi_worker = WifiWorker("scan")
        self.wifi_worker.scanned.connect(self._on_wifi_scanned)
        self.wifi_worker.start()

    def _on_wifi_scanned(self, items: list) -> None:
        self.wifi_list.clear()
        for in_use, ssid, sig, sec in items:
            mark = "✓  " if in_use == "*" else "    "
            it = QListWidgetItem(f"{mark}{ssid}   ·   {sig}%   ·   {sec or 'Open'}")
            it.setData(Qt.ItemDataRole.UserRole, ssid)
            self.wifi_list.addItem(it)
        self.scan_btn.setEnabled(True)

    def _connect_wifi(self) -> None:
        item = self.wifi_list.currentItem()
        if not item:
            return
        ssid = item.data(Qt.ItemDataRole.UserRole)
        self.conn_btn.setEnabled(False)
        self.kbd.slide_hide()
        self.wifi_worker = WifiWorker("connect", ssid, self.wifi_pw.text())
        self.wifi_worker.connected.connect(self._on_wifi_connected)
        self.wifi_worker.start()

    def _on_wifi_connected(self, ok: bool, msg: str) -> None:
        self.conn_btn.setEnabled(True)
        self._refresh_net_status()
        if not ok:
            QMessageBox.warning(self, "Wi-Fi", msg)

    def _update_nav(self) -> None:
        idx = self.stack.currentIndex()
        for i, pill in enumerate(self.step_pills):
            st = "done" if i < idx else ("active" if i == idx else "todo")
            pill.setProperty("state", st)
            pill.style().unpolish(pill)
            pill.style().polish(pill)
        self.back_btn.setEnabled(0 < idx < 4)
        self.back_btn.setVisible(idx < 4)
        self.next_btn.setVisible(idx < 4)
        self.next_btn.setText(self._tr("start_install") if idx == 3 else self._tr("next"))
        if idx == 1 and self.wifi_list.count() == 0:
            self._scan_wifi()

    def _go_back(self) -> None:
        self.kbd.slide_hide()
        self.stack.slide_to(max(0, self.stack.currentIndex() - 1))
        self._update_nav()

    def _go_next(self) -> None:
        self.kbd.slide_hide()
        idx = self.stack.currentIndex()
        if idx == 2:
            user = self.in_user.text().strip()
            if not re.match(r"^[a-z_][a-z0-9_-]{0,31}$", user):
                QMessageBox.warning(self, "ChromaOS", self._tr("bad_user"))
                return
            if not self.in_pass.text():
                QMessageBox.warning(self, "ChromaOS", self._tr("empty_pass"))
                return
        elif idx == 3:
            online, _ = current_network_summary()
            if self.selected_de != "minimal" and not online:
                QMessageBox.warning(self, "ChromaOS", self._tr("need_net"))
                return
            self.stack.slide_to(4)
            self._update_nav()
            self._start_install(self.selected_de)
            return

        self.stack.slide_to(idx + 1)
        self._update_nav()

    def _animate_progress(self, target: int) -> None:
        self._pbar_anim = QPropertyAnimation(self.pbar, b"value", self)
        self._pbar_anim.setDuration(260)
        self._pbar_anim.setStartValue(self.pbar.value())
        self._pbar_anim.setEndValue(target)
        self._pbar_anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._pbar_anim.start()

    def _start_install(self, desktop: str) -> None:
        locale_val = "zh_CN.UTF-8" if self.lang_code == "zh" else "en_US.UTF-8"
        cfg = {
            "lang": locale_val,
            "timezone": self.tz_combo.currentText(),
            "username": self.in_user.text().strip(),
            "password": self.in_pass.text(),
            "hostname": self.in_host.text().strip() or "chromaos",
            "autologin": self.chk_autologin.isChecked(),
            "desktop": desktop,
            "gaming": self.chk_gaming.isChecked(),
            "fcitx": self.chk_fcitx.isChecked(),
            "mirror": self.mirror_combo.currentData(),
        }
        self.install_worker = InstallWorker(cfg)
        self.install_worker.log_line.connect(self.log_view.appendPlainText)
        self.install_worker.progress.connect(self._animate_progress)
        self.install_worker.finished_ok.connect(self._on_install_done)
        self.install_worker.start()

    def _on_install_done(self, ok: bool, msg: str) -> None:
        if ok:
            self.i_sub.setText(self._tr("finish_msg"))
            self.reboot_btn.setVisible(True)
        else:
            QMessageBox.critical(self, "Install Failed", msg)
            self.back_btn.setVisible(True)
            self.back_btn.setEnabled(True)


def main() -> int:
    app = QApplication(sys.argv)
    app.setStyleSheet(LIGHT_QSS)
    win = ChromaFirstBoot()
    if os.environ.get("CHROMAOS_OOBE_WINDOWED") == "1":
        win.resize(920, 680)
        win.show()
    else:
        win.showFullScreen()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
