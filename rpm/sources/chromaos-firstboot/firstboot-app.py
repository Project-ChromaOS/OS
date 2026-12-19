#!/usr/bin/env python3
"""ChromaOS First-Boot Out-of-Box Experience (OOBE) & Desktop Environment Installer."""
from __future__ import annotations

import json
import os
import pathlib
import re
import shutil
import subprocess
import sys

os.environ.setdefault("QT_IM_MODULE", "qtvirtualkeyboard")

from PyQt6.QtCore import Qt, QThread, pyqtSignal
from PyQt6.QtGui import QFont, QPixmap
from PyQt6.QtWidgets import (
    QApplication,
    QButtonGroup,
    QCheckBox,
    QComboBox,
    QFrame,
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
    QRadioButton,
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
    ("official", "Fedora Official Metalink (官方源)", ""),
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
        "welcome_title": "欢迎使用 ChromaOS 45",
        "welcome_sub": "选择系统语言与时区，几步即可完成首次初始化与桌面环境安装。",
        "lang_label": "系统语言 / System Language",
        "tz_label": "时区 / Timezone",
        "net_title": "连接网络与软件源",
        "net_sub": "在线安装 KDE Plasma / GNOME 桌面需要网络连接；点击输入框即可呼出屏幕键盘。",
        "scan_btn": "刷新 Wi-Fi",
        "pw_placeholder": "输入 Wi-Fi 密码（无密码可留空）",
        "connect_btn": "连接 Wi-Fi",
        "mirror_label": "软件包下载镜像源",
        "acct_title": "创建用户与设备设置",
        "acct_sub": "设置默认登录账号与主机名。",
        "user_label": "用户名",
        "pass_label": "登录密码（同时用于 sudo）",
        "host_label": "设备主机名",
        "autologin_chk": "开机自动登录桌面（推荐平板 / 掌机开启）",
        "de_title": "选择桌面环境",
        "de_sub": "按需在线拉取并安装最适合你设备形态的桌面环境：",
        "kde_title": "KDE Plasma 6 (Wayland) — 推荐",
        "kde_desc": "功能完整的触控/键鼠桌面，含系统信息、截图、分区工具与硬件加速（约 900 MiB）",
        "gnome_title": "GNOME (Wayland)",
        "gnome_desc": "简洁现代、原生平板手势交互体验（约 750 MiB）",
        "min_title": "Minimal 极简模式（不装桌面）",
        "min_desc": "仅保留基础系统与 SSH 终端，免下载立即可用（0 MiB）",
        "gaming_chk": "附加安装 Gaming 游戏增强套件（Gamescope / MangoHud / Waydroid / FEX-Emu）",
        "fcitx_chk": "附加安装中文拼音输入法（Fcitx5）",
        "inst_title": "正在配置并安装 ChromaOS",
        "inst_sub": "请保持网络与供电稳定，完成后将自动切换至你的新系统。",
        "back": "上一步",
        "next": "下一步",
        "start_install": "开始安装",
        "reboot_btn": "立即重启进入系统",
        "finish_msg": "初始化与系统配置全部完成！",
        "net_online": "网络已连接",
        "net_offline": "未检测到活动网络连接",
        "bad_user": "用户名必须以小写字母开头，仅含小写字母、数字、- 或 _。",
        "empty_pass": "登录密码不能为空。",
        "need_net": "安装 KDE / GNOME 需要先连接网络，或返回选择 Minimal 极简模式。",
    },
    "en": {
        "welcome_title": "Welcome to ChromaOS 45",
        "welcome_sub": "Configure language, Wi-Fi, account, and install your preferred desktop environment.",
        "lang_label": "System Language / 系统语言",
        "tz_label": "Timezone / 时区",
        "net_title": "Network & Download Mirror",
        "net_sub": "Internet access is required to download KDE Plasma or GNOME; tap any field for touch keyboard.",
        "scan_btn": "Rescan Wi-Fi",
        "pw_placeholder": "Enter Wi-Fi passphrase (leave empty if open)",
        "connect_btn": "Connect",
        "mirror_label": "Fedora Package Mirror",
        "acct_title": "User Account & Hostname",
        "acct_sub": "Create your user account and device identity.",
        "user_label": "Username",
        "pass_label": "Password (also used for sudo)",
        "host_label": "Device Hostname",
        "autologin_chk": "Enable automatic desktop login (recommended on tablets/handhelds)",
        "de_title": "Choose Desktop Environment",
        "de_sub": "Select the environment to download and configure on first boot:",
        "kde_title": "KDE Plasma 6 (Wayland) — Recommended",
        "kde_desc": "Full tablet & desktop workspace with Info Center, Spectacle, hardware Vulkan (~900 MiB)",
        "gnome_title": "GNOME (Wayland)",
        "gnome_desc": "Clean gesture-driven tablet and laptop workspace (~750 MiB)",
        "min_title": "Minimal CLI / SSH Only",
        "min_desc": "Skip graphical desktop download and boot straight to console/SSH (0 MiB)",
        "gaming_chk": "Include Gaming Add-on (Gamescope, MangoHud, Waydroid, FEX-Emu)",
        "fcitx_chk": "Include Chinese Pinyin Input Method (Fcitx5)",
        "inst_title": "Installing & Finalizing ChromaOS",
        "inst_sub": "Please keep power and network connected until setup finishes.",
        "back": "Back",
        "next": "Next",
        "start_install": "Install Now",
        "reboot_btn": "Reboot into System",
        "finish_msg": "Setup and installation completed successfully!",
        "net_online": "Connected",
        "net_offline": "Not connected",
        "bad_user": "Username must start with a lowercase letter and contain only a-z, 0-9, - or _.",
        "empty_pass": "Password cannot be empty.",
        "need_net": "Please connect to Wi-Fi first before installing KDE or GNOME, or select Minimal.",
    },
}

STYLESHEET = """
QMainWindow, QWidget {
    background-color: #0d1117;
    color: #e6edf3;
    font-family: "Noto Sans CJK SC", "Noto Sans", sans-serif;
    font-size: 14px;
}
QFrame#Card {
    background-color: #161b22;
    border: 1px solid #30363d;
    border-radius: 14px;
}
QLabel#Title {
    font-size: 24px;
    font-weight: bold;
    color: #ffffff;
}
QLabel#Subtitle {
    font-size: 14px;
    color: #8b949e;
}
QPushButton {
    background-color: #21262d;
    border: 1px solid #30363d;
    border-radius: 8px;
    padding: 10px 18px;
    font-weight: bold;
    min-height: 22px;
}
QPushButton:hover {
    background-color: #30363d;
}
QPushButton#Primary {
    background-color: #1f6feb;
    border-color: #388bfd;
    color: #ffffff;
}
QPushButton#Primary:hover {
    background-color: #388bfd;
}
QPushButton:disabled {
    background-color: #161b22;
    color: #484f58;
}
QLineEdit, QComboBox, QListWidget, QPlainTextEdit {
    background-color: #0d1117;
    border: 1px solid #30363d;
    border-radius: 8px;
    padding: 8px 10px;
    color: #e6edf3;
}
QListWidget::item {
    padding: 10px;
    border-radius: 6px;
}
QListWidget::item:selected {
    background-color: #1f6feb;
    color: #ffffff;
}
QRadioButton, QCheckBox {
    spacing: 10px;
    padding: 6px;
    font-size: 14px;
}
QProgressBar {
    background-color: #0d1117;
    border: 1px solid #30363d;
    border-radius: 8px;
    text-align: center;
    min-height: 24px;
}
QProgressBar::chunk {
    background-color: #2ea043;
    border-radius: 7px;
}
"""


def run_cmd(cmd: list[str], *, check: bool = True) -> subprocess.CompletedProcess[str]:
    return subprocess.run(cmd, check=check, text=True, capture_output=True)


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
    """Point Fedora DNF5 repos to chosen mirror or restore metalink."""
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
        proc = subprocess.Popen(
            cmd,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            bufsize=1,
        )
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
            self.log_line.emit(f"Configuring user account '{user}'...")
            if run_cmd(["id", "-u", user], check=False).returncode != 0:
                run_cmd(["useradd", "-m", "-G", "wheel,video,render,audio,input", "-s", "/bin/bash", user])
            subprocess.run(["chpasswd"], input=f"{user}:{pw}\n", text=True, check=True)

            if mirror is not None:
                self.log_line.emit(f"Configuring DNF5 mirror: {mirror or 'official metalink'}")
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

                rc = self._run_stream(
                    ["dnf5", "install", "-y", "--allowerasing", *pkgs],
                    base_pct=15,
                    span_pct=65,
                )
                if rc != 0:
                    self.finished_ok.emit(False, f"dnf5 install failed with exit code {rc}")
                    return

                if opt_pkgs:
                    self._run_stream(
                        [
                            "dnf5",
                            "install",
                            "-y",
                            "--skip-unavailable",
                            "--setopt=install_weak_deps=False",
                            *opt_pkgs,
                        ],
                        base_pct=80,
                        span_pct=12,
                    )

                for unit in ed.get("systemd_enable", []):
                    run_cmd(["systemctl", "enable", f"{unit}.service"], check=False)
                run_cmd(["systemctl", "set-default", ed.get("default_target", "graphical.target")], check=False)

                if autologin:
                    if desktop == "kde":
                        sddm_d = pathlib.Path("/etc/sddm.conf.d")
                        sddm_d.mkdir(parents=True, exist_ok=True)
                        (sddm_d / "20-chromaos-autologin.conf").write_text(
                            f"[Autologin]\nUser={user}\nSession=plasma\nRelogin=false\n",
                            encoding="utf-8",
                        )
                    elif desktop == "gnome":
                        gdm_conf = pathlib.Path("/etc/gdm/custom.conf")
                        gdm_conf.parent.mkdir(parents=True, exist_ok=True)
                        gdm_conf.write_text(
                            f"[daemon]\nAutomaticLoginEnable=True\nAutomaticLogin={user}\n",
                            encoding="utf-8",
                        )

            self.progress.emit(95)
            DONE_MARKER.write_text("completed\n", encoding="utf-8")
            run_cmd(["systemctl", "disable", "chromaos-firstboot.service"], check=False)
            self.progress.emit(100)
            self.log_line.emit("All done!")
            self.finished_ok.emit(True, "OK")
        except Exception as exc:
            self.log_line.emit(f"ERROR: {exc}")
            self.finished_ok.emit(False, str(exc))


class ChromaFirstBoot(QMainWindow):
    def __init__(self) -> None:
        super().__init__()
        self.lang_code = "zh"
        self.wifi_worker: WifiWorker | None = None
        self.install_worker: InstallWorker | None = None
        self.setWindowTitle("ChromaOS Setup")

        root = QWidget()
        self.setCentralWidget(root)
        outer = QVBoxLayout(root)
        outer.setContentsMargins(48, 32, 48, 32)
        outer.setSpacing(18)

        # Header with ChromaOS Prism Logo
        hdr = QHBoxLayout()
        if LOGO_PATH.is_file():
            pix = QPixmap(str(LOGO_PATH)).scaled(56, 56, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation)
            logo_lbl = QLabel()
            logo_lbl.setPixmap(pix)
            hdr.addWidget(logo_lbl)
        brand = QLabel("ChromaOS 45")
        brand.setFont(QFont("Noto Sans", 20, QFont.Weight.Bold))
        hdr.addWidget(brand)
        hdr.addStretch()
        outer.addLayout(hdr)

        self.card = QFrame()
        self.card.setObjectName("Card")
        card_layout = QVBoxLayout(self.card)
        card_layout.setContentsMargins(28, 24, 28, 24)
        card_layout.setSpacing(16)

        self.stack = QStackedWidget()
        card_layout.addWidget(self.stack)
        outer.addWidget(self.card, 1)

        self._build_page_welcome()
        self._build_page_network()
        self._build_page_account()
        self._build_page_desktop()
        self._build_page_install()

        # Footer navigation
        nav = QHBoxLayout()
        self.back_btn = QPushButton()
        self.back_btn.clicked.connect(self._go_back)
        self.next_btn = QPushButton()
        self.next_btn.setObjectName("Primary")
        self.next_btn.clicked.connect(self._go_next)
        nav.addWidget(self.back_btn)
        nav.addStretch()
        nav.addWidget(self.next_btn)
        outer.addLayout(nav)

        self._apply_strings()
        self._update_nav()
        self._refresh_net_status()

    def _tr(self, key: str) -> str:
        return STRINGS[self.lang_code][key]

    def _build_page_welcome(self) -> None:
        w = QWidget()
        lay = QVBoxLayout(w)
        self.w_title = QLabel()
        self.w_title.setObjectName("Title")
        self.w_sub = QLabel()
        self.w_sub.setObjectName("Subtitle")
        self.w_sub.setWordWrap(True)
        lay.addWidget(self.w_title)
        lay.addWidget(self.w_sub)
        lay.addSpacing(12)

        self.lbl_lang = QLabel()
        lay.addWidget(self.lbl_lang)
        self.lang_combo = QComboBox()
        self.lang_combo.addItem("简体中文 (zh_CN.UTF-8)", ("zh", "zh_CN.UTF-8"))
        self.lang_combo.addItem("English (en_US.UTF-8)", ("en", "en_US.UTF-8"))
        self.lang_combo.currentIndexChanged.connect(self._on_lang_changed)
        lay.addWidget(self.lang_combo)

        self.lbl_tz = QLabel()
        lay.addWidget(self.lbl_tz)
        self.tz_combo = QComboBox()
        self.tz_combo.addItems(TIMEZONES)
        lay.addWidget(self.tz_combo)
        lay.addStretch()
        self.stack.addWidget(w)

    def _build_page_network(self) -> None:
        w = QWidget()
        lay = QVBoxLayout(w)
        self.n_title = QLabel()
        self.n_title.setObjectName("Title")
        self.n_sub = QLabel()
        self.n_sub.setObjectName("Subtitle")
        self.n_sub.setWordWrap(True)
        lay.addWidget(self.n_title)
        lay.addWidget(self.n_sub)

        top_row = QHBoxLayout()
        self.net_status_lbl = QLabel()
        self.scan_btn = QPushButton()
        self.scan_btn.clicked.connect(self._scan_wifi)
        top_row.addWidget(self.net_status_lbl)
        top_row.addStretch()
        top_row.addWidget(self.scan_btn)
        lay.addLayout(top_row)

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
        lay.addWidget(self.lbl_mirror)
        self.mirror_combo = QComboBox()
        for _, label, url in MIRRORS:
            self.mirror_combo.addItem(label, url)
        lay.addWidget(self.mirror_combo)
        self.stack.addWidget(w)

    def _build_page_account(self) -> None:
        w = QWidget()
        lay = QVBoxLayout(w)
        self.a_title = QLabel()
        self.a_title.setObjectName("Title")
        self.a_sub = QLabel()
        self.a_sub.setObjectName("Subtitle")
        lay.addWidget(self.a_title)
        lay.addWidget(self.a_sub)
        lay.addSpacing(8)

        self.lbl_user = QLabel()
        self.in_user = QLineEdit("chroma")
        self.lbl_pass = QLabel()
        self.in_pass = QLineEdit("chromaos")
        self.in_pass.setEchoMode(QLineEdit.EchoMode.Password)
        self.lbl_host = QLabel()
        default_host = "chromaos-piano"
        hp = pathlib.Path("/etc/hostname")
        if hp.is_file() and hp.read_text(encoding="utf-8").strip():
            default_host = hp.read_text(encoding="utf-8").strip()
        self.in_host = QLineEdit(default_host)
        self.chk_autologin = QCheckBox()
        self.chk_autologin.setChecked(True)

        for widget in (self.lbl_user, self.in_user, self.lbl_pass, self.in_pass, self.lbl_host, self.in_host, self.chk_autologin):
            lay.addWidget(widget)
        lay.addStretch()
        self.stack.addWidget(w)

    def _build_page_desktop(self) -> None:
        w = QWidget()
        lay = QVBoxLayout(w)
        self.d_title = QLabel()
        self.d_title.setObjectName("Title")
        self.d_sub = QLabel()
        self.d_sub.setObjectName("Subtitle")
        lay.addWidget(self.d_title)
        lay.addWidget(self.d_sub)

        self.de_group = QButtonGroup(self)
        self.rb_kde = QRadioButton()
        self.rb_kde.setChecked(True)
        self.lbl_kde_desc = QLabel()
        self.lbl_kde_desc.setObjectName("Subtitle")
        self.rb_gnome = QRadioButton()
        self.lbl_gnome_desc = QLabel()
        self.lbl_gnome_desc.setObjectName("Subtitle")
        self.rb_min = QRadioButton()
        self.lbl_min_desc = QLabel()
        self.lbl_min_desc.setObjectName("Subtitle")

        for i, (rb, desc) in enumerate(
            [(self.rb_kde, self.lbl_kde_desc), (self.rb_gnome, self.lbl_gnome_desc), (self.rb_min, self.lbl_min_desc)]
        ):
            self.de_group.addButton(rb, i)
            lay.addWidget(rb)
            desc.setContentsMargins(28, 0, 0, 8)
            lay.addWidget(desc)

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
        self.i_title = QLabel()
        self.i_title.setObjectName("Title")
        self.i_sub = QLabel()
        self.i_sub.setObjectName("Subtitle")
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

    def _apply_strings(self) -> None:
        self.w_title.setText(self._tr("welcome_title"))
        self.w_sub.setText(self._tr("welcome_sub"))
        self.lbl_lang.setText(self._tr("lang_label"))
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
        self.rb_kde.setText(self._tr("kde_title"))
        self.lbl_kde_desc.setText(self._tr("kde_desc"))
        self.rb_gnome.setText(self._tr("gnome_title"))
        self.lbl_gnome_desc.setText(self._tr("gnome_desc"))
        self.rb_min.setText(self._tr("min_title"))
        self.lbl_min_desc.setText(self._tr("min_desc"))
        self.chk_gaming.setText(self._tr("gaming_chk"))
        self.chk_fcitx.setText(self._tr("fcitx_chk"))
        self.i_title.setText(self._tr("inst_title"))
        self.i_sub.setText(self._tr("inst_sub"))
        self.back_btn.setText(self._tr("back"))
        self.reboot_btn.setText(self._tr("reboot_btn"))
        self._update_nav()

    def _on_lang_changed(self) -> None:
        code, _ = self.lang_combo.currentData()
        self.lang_code = code
        self.chk_fcitx.setChecked(code == "zh")
        self._apply_strings()

    def _refresh_net_status(self) -> None:
        ok, desc = current_network_summary()
        if ok:
            self.net_status_lbl.setText(f"<span style='color:#3fb950;'>● {self._tr('net_online')}: {desc}</span>")
        else:
            self.net_status_lbl.setText(f"<span style='color:#f85149;'>● {self._tr('net_offline')}</span>")

    def _scan_wifi(self) -> None:
        self.scan_btn.setEnabled(False)
        self.wifi_worker = WifiWorker("scan")
        self.wifi_worker.scanned.connect(self._on_wifi_scanned)
        self.wifi_worker.start()

    def _on_wifi_scanned(self, items: list) -> None:
        self.wifi_list.clear()
        for in_use, ssid, sig, sec in items:
            mark = "✓ " if in_use == "*" else "   "
            it = QListWidgetItem(f"{mark}{ssid}    ({sig}% · {sec or 'Open'})")
            it.setData(Qt.ItemDataRole.UserRole, ssid)
            self.wifi_list.addItem(it)
        self.scan_btn.setEnabled(True)

    def _connect_wifi(self) -> None:
        item = self.wifi_list.currentItem()
        if not item:
            return
        ssid = item.data(Qt.ItemDataRole.UserRole)
        self.conn_btn.setEnabled(False)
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
        self.back_btn.setEnabled(0 < idx < 4)
        self.next_btn.setVisible(idx < 4)
        self.back_btn.setVisible(idx < 4)
        self.next_btn.setText(self._tr("start_install") if idx == 3 else self._tr("next"))
        if idx == 1 and self.wifi_list.count() == 0:
            self._scan_wifi()

    def _go_back(self) -> None:
        self.stack.setCurrentIndex(max(0, self.stack.currentIndex() - 1))
        self._update_nav()

    def _go_next(self) -> None:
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
            de_id = self.de_group.checkedId()
            desktop = {0: "kde", 1: "gnome", 2: "minimal"}[de_id]
            online, _ = current_network_summary()
            if desktop != "minimal" and not online:
                QMessageBox.warning(self, "ChromaOS", self._tr("need_net"))
                return
            self.stack.setCurrentIndex(4)
            self._update_nav()
            self._start_install(desktop)
            return

        self.stack.setCurrentIndex(idx + 1)
        self._update_nav()

    def _start_install(self, desktop: str) -> None:
        _, locale_val = self.lang_combo.currentData()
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
        self.install_worker.progress.connect(self.pbar.setValue)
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
    app.setStyleSheet(STYLESHEET)
    win = ChromaFirstBoot()
    if os.environ.get("CHROMAOS_OOBE_WINDOWED") == "1":
        win.resize(960, 640)
        win.show()
    else:
        win.showFullScreen()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
