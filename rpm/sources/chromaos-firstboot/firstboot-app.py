#!/usr/bin/env python3
"""ChromaOS First-Boot Out-of-Box Setup Backend (Qt6 QML GPU-accelerated)."""
from __future__ import annotations

import json
import os
import pathlib
import pwd
import re
import shutil
import subprocess
import sys

from PyQt6.QtCore import QObject, QThread, QUrl, pyqtProperty, pyqtSignal, pyqtSlot
from PyQt6.QtGui import QGuiApplication
from PyQt6.QtQml import QQmlApplicationEngine

EDITIONS_JSON = pathlib.Path("/usr/share/chromaos-firstboot/editions.json")
QML_PATH = pathlib.Path(__file__).resolve().parent / "ui.qml"
if not QML_PATH.is_file():
    QML_PATH = pathlib.Path(__file__).resolve().parent / "firstboot-ui.qml"
LOGO_PATH = pathlib.Path("/usr/share/pixmaps/chromaos-logo.png")
DONE_MARKER = pathlib.Path("/etc/chromaos-oobe-done")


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
    override_dir = pathlib.Path("/etc/dnf/repos.override.d")
    override_file = override_dir / "99-chromaos-mirror.repo"
    if mirror_base:
        override_dir.mkdir(parents=True, exist_ok=True)
        override_file.write_text(
            "[fedora]\n"
            "metalink=\n"
            f"baseurl={mirror_base}/releases/$releasever/Everything/$basearch/os/\n\n"
            "[updates]\n"
            "metalink=\n"
            f"baseurl={mirror_base}/updates/$releasever/Everything/$basearch/\n",
            encoding="utf-8",
        )
    else:
        override_file.unlink(missing_ok=True)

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
            items: list[dict] = []
            for line in res.stdout.splitlines():
                parts = line.split(":")
                if len(parts) < 4:
                    continue
                in_use, ssid, sig, sec = parts[0], parts[1].strip(), parts[2], parts[3]
                if not ssid or ssid in seen:
                    continue
                seen.add(ssid)
                items.append(
                    {
                        "inUse": (in_use == "*"),
                        "ssid": ssid,
                        "signal": sig,
                        "security": sec or "Open",
                    }
                )
            self.scanned.emit(items)
        elif self.mode == "connect":
            cmd = ["nmcli", "dev", "wifi", "connect", self.ssid]
            if self.password:
                cmd += ["password", self.password]
            res = run_cmd(cmd, check=False)
            ok = res.returncode == 0
            msg = res.stdout.strip() or res.stderr.strip() or ("OK" if ok else "Failed")
            self.connected.emit(ok, msg)


def apply_system_locale(lang: str) -> None:
    is_zh = lang.startswith("zh")
    lang_list = "zh_CN:zh" if is_zh else "en_US:en"
    pathlib.Path("/etc/locale.conf").write_text(
        f"LANG={lang}\nLANGUAGE={lang_list}\nLC_MESSAGES={lang}\n",
        encoding="utf-8",
    )
    run_cmd(["localectl", "set-locale", f"LANG={lang}", f"LANGUAGE={lang_list}"], check=False)


def configure_user_desktop_env(user: str, lang: str, desktop: str, fcitx: bool) -> None:
    is_zh = lang.startswith("zh")
    lang_code = "zh_CN" if is_zh else "en_US"
    try:
        pw = pwd.getpwnam(user)
    except KeyError:
        return
    home = pathlib.Path(pw.pw_dir)
    cfg_dir = home / ".config"
    local_dir = home / ".local"
    cfg_dir.mkdir(parents=True, exist_ok=True)
    local_dir.mkdir(parents=True, exist_ok=True)

    if desktop == "kde":
        (cfg_dir / "plasma-localerc").write_text(
            f"[Formats]\nLANG={lang}\n\n[Translations]\nLANGUAGE={lang_code}\n",
            encoding="utf-8",
        )

    if fcitx:
        env_dir = cfg_dir / "environment.d"
        env_dir.mkdir(parents=True, exist_ok=True)
        (env_dir / "60-chromaos-im.conf").write_text(
            "XMODIFIERS=@im=fcitx\n",
            encoding="utf-8",
        )
        if desktop == "denial-mobile":
            fcitx_dir = cfg_dir / "fcitx5"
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
            rime_dir = local_dir / "share" / "fcitx5" / "rime"
            rime_dir.mkdir(parents=True, exist_ok=True)
            (rime_dir / "default.custom.yaml").write_text(
                "patch:\n"
                "  schema_list:\n"
                "    - schema: pinyin_simp\n"
                "    - schema: luna_pinyin_simp\n",
                encoding="utf-8",
            )

    if desktop == "kde":
        (cfg_dir / "kwinrc").write_text(
            "[Input]\nTabletMode=auto\n\n"
            "[Wayland]\nInputMethod[$e]=/usr/share/applications/org.kde.plasma.keyboard.desktop\n"
            "VirtualKeyboardEnabled=true\nVirtualKeyboardMode=1\n",
            encoding="utf-8",
        )
        (cfg_dir / "plasmakeyboardrc").write_text(
            "[General]\nenabledLocales=en_US,zh_CN\npanelFillScreenWidth=true\nvibrationEnabled=true\n",
            encoding="utf-8",
        )

    for base_dir in (cfg_dir, local_dir):
        for root, dirs, files in os.walk(base_dir):
            os.chown(root, pw.pw_uid, pw.pw_gid)
            for d in dirs:
                os.chown(os.path.join(root, d), pw.pw_uid, pw.pw_gid)
            for f in files:
                os.chown(os.path.join(root, f), pw.pw_uid, pw.pw_gid)

    acct_dir = pathlib.Path("/var/lib/AccountsService/users")
    acct_dir.mkdir(parents=True, exist_ok=True)
        (acct_dir / user).write_text(
            f"[User]\nLanguage={lang}\nSystemAccount=false\n",
            encoding="utf-8",
        )


def configure_denial_mobile_system(user: str, autologin: bool) -> None:
    session_conf = pathlib.Path("/etc/denial/session.conf")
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

    if not pathlib.Path("/usr/lib/systemd/system/denial-mobile.service").is_file():
        unit_file = pathlib.Path("/etc/systemd/system/denial-mobile.service")
        unit_file.parent.mkdir(parents=True, exist_ok=True)
        unit_file.write_text(
            "[Unit]\n"
            "Description=Denial Mobile graphical session\n"
            "ConditionPathExists=/etc/systemd/system/denial-mobile.service.d/user.conf\n"
            "After=systemd-logind.service systemd-user-sessions.service dbus.service systemd-udev-trigger.service plymouth-quit-wait.service\n"
            "After=getty@tty1.service kmsconvt@tty1.service\n"
            "Conflicts=getty@tty1.service kmsconvt@tty1.service\n"
            "StartLimitIntervalSec=120\n"
            "StartLimitBurst=5\n\n"
            "[Service]\n"
            "Type=simple\n"
            "PAMName=login\n"
            "TTYPath=/dev/tty1\n"
            "TTYReset=yes\n"
            "TTYVHangup=yes\n"
            "TTYVTDisallocate=yes\n"
            "StandardInput=tty-fail\n"
            "StandardOutput=journal\n"
            "StandardError=journal\n"
            "UtmpIdentifier=tty1\n"
            "UtmpMode=user\n"
            "WorkingDirectory=~\n"
            "Environment=XDG_SESSION_TYPE=wayland\n"
            "Environment=XDG_SESSION_CLASS=user\n"
            "Environment=XDG_SESSION_DESKTOP=Denial\n"
            "Environment=XDG_CURRENT_DESKTOP=Denial\n"
            "Environment=LIBSEAT_BACKEND=logind\n"
            "EnvironmentFile=-/etc/denial/session.conf\n"
            "CacheDirectory=denial\n"
            "CacheDirectoryMode=0700\n"
            "Environment=DENIAL_GPU_CACHE_DIR=/var/cache/denial\n"
            "ExecStart=/usr/bin/denial-session\n"
            "AmbientCapabilities=CAP_SYS_NICE\n"
            "LimitRTPRIO=10\n"
            "Restart=on-failure\n"
            "RestartSec=1\n"
            "TimeoutStopSec=15\n\n"
            "[Install]\n"
            "WantedBy=graphical.target\n"
            "Alias=display-manager.service\n",
            encoding="utf-8",
        )

    dropin_dir = pathlib.Path("/etc/systemd/system/denial-mobile.service.d")
    dropin_dir.mkdir(parents=True, exist_ok=True)
    exec_cmd = "/usr/bin/denial-session" if autologin else "/usr/bin/denial-session --start-locked"
    (dropin_dir / "user.conf").write_text(
        f"[Service]\nUser={user}\nExecStart=\nExecStart={exec_cmd}\n",
        encoding="utf-8",
    )
    run_cmd(["systemctl", "disable", "greetd.service"], check=False)
    run_cmd(["systemctl", "daemon-reload"], check=False)
    run_cmd(["systemctl", "enable", "--force", "denial-mobile.service"], check=False)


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
            apply_system_locale(lang)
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
                    pkgs.extend(["glibc-langpack-zh", "google-noto-sans-cjk-vf-fonts"])
                    opt_pkgs.append("langpacks-zh_CN")
                else:
                    pkgs.append("glibc-langpack-en")
                    opt_pkgs.append("langpacks-en")
                if fcitx:
                    if desktop == "denial-mobile":
                        opt_pkgs.extend(["fcitx5", "fcitx5-rime", "fcitx5-gtk", "fcitx5-autostart"])
                    else:
                        opt_pkgs.extend(["fcitx5", "fcitx5-chinese-addons", "fcitx5-configtool", "fcitx5-qt", "fcitx5-gtk"])
                        if desktop != "kde":
                            opt_pkgs.append("fcitx5-autostart")
                if desktop == "denial-mobile" and pathlib.Path("/etc/pki/rpm-gpg/RPM-GPG-KEY-denial").is_file():
                    run_cmd(["rpm", "--import", "/etc/pki/rpm-gpg/RPM-GPG-KEY-denial"], check=False)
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

                if shutil.which("flatpak"):
                    self.log_line.emit("Configuring Flathub remote...")
                    try:
                        subprocess.run(
                            ["flatpak", "remote-add", "--if-not-exists", "--system", "flathub", "https://dl.flathub.org/repo/flathub.flatpakrepo"],
                            check=False, text=True, capture_output=True, timeout=20,
                        )
                        if mirror and any(k in mirror for k in ("tuna.tsinghua", "ustc.edu.cn", "mirror.sjtu")):
                            subprocess.run(
                                ["flatpak", "remote-modify", "--system", "--url=https://mirror.sjtu.edu.cn/flathub", "flathub"],
                                check=False, text=True, capture_output=True, timeout=10,
                            )
                    except Exception:
                        pass

                if desktop == "denial-mobile":
                    configure_denial_mobile_system(user, autologin)
                elif autologin:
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

            configure_user_desktop_env(user, lang, desktop, fcitx)
            self.progress.emit(95)
            DONE_MARKER.write_text("completed\n", encoding="utf-8")
            run_cmd(["systemctl", "disable", "chromaos-firstboot.service"], check=False)
            self.progress.emit(100)
            self.finished_ok.emit(True, "OK")
        except Exception as exc:
            self.log_line.emit(f"ERROR: {exc}")
            self.finished_ok.emit(False, str(exc))


class OobeBackend(QObject):
    langChanged = pyqtSignal()
    netChanged = pyqtSignal()
    wifiScanned = pyqtSignal(list)
    progressChanged = pyqtSignal()
    logChanged = pyqtSignal()
    doneChanged = pyqtSignal()

    def __init__(self) -> None:
        super().__init__()
        self._lang = "zh"
        self._net_online, self._net_desc = current_network_summary()
        self._progress = 0
        self._log_lines: list[str] = []
        self._done = False
        self._wifi_worker: WifiWorker | None = None
        self._inst_worker: InstallWorker | None = None

    @pyqtProperty(str, notify=langChanged)
    def lang(self) -> str:
        return self._lang

    @lang.setter
    def lang(self, val: str) -> None:
        if val != self._lang:
            self._lang = val
            self.langChanged.emit()

    @pyqtProperty(str, constant=True)
    def logoUrl(self) -> str:
        return QUrl.fromLocalFile(str(LOGO_PATH)).toString() if LOGO_PATH.is_file() else ""

    @pyqtProperty(str, constant=True)
    def defaultHostname(self) -> str:
        hp = pathlib.Path("/etc/hostname")
        if hp.is_file() and hp.read_text(encoding="utf-8").strip():
            return hp.read_text(encoding="utf-8").strip()
        return "chromaos-piano"

    @pyqtProperty(bool, notify=netChanged)
    def netOnline(self) -> bool:
        return self._net_online

    @pyqtProperty(str, notify=netChanged)
    def netDesc(self) -> str:
        return self._net_desc

    @pyqtProperty(int, notify=progressChanged)
    def installProgress(self) -> int:
        return self._progress

    @pyqtProperty(str, notify=logChanged)
    def installLog(self) -> str:
        return "\n".join(self._log_lines[-120:])

    @pyqtProperty(bool, notify=doneChanged)
    def installDone(self) -> bool:
        return self._done

    @pyqtSlot(str, str, result=bool)
    def validateAccount(self, user: str, pw: str) -> bool:
        return bool(re.match(r"^[a-z_][a-z0-9_-]{0,31}$", user.strip()) and pw)

    @pyqtSlot()
    def scanWifi(self) -> None:
        self._wifi_worker = WifiWorker("scan")
        self._wifi_worker.scanned.connect(self.wifiScanned.emit)
        self._wifi_worker.start()

    @pyqtSlot(str, str)
    def connectWifi(self, ssid: str, password: str) -> None:
        self._wifi_worker = WifiWorker("connect", ssid, password)
        self._wifi_worker.connected.connect(self._on_connected)
        self._wifi_worker.start()

    def _on_connected(self, _ok: bool, _msg: str) -> None:
        self._net_online, self._net_desc = current_network_summary()
        self.netChanged.emit()

    @pyqtSlot(str, str, str, str, str, bool, str, bool, bool, str)
    def startInstall(
        self,
        lang: str,
        timezone: str,
        username: str,
        password: str,
        hostname: str,
        autologin: bool,
        desktop: str,
        gaming: bool,
        fcitx: bool,
        mirror: str,
    ) -> None:
        cfg = {
            "lang": lang,
            "timezone": timezone,
            "username": username.strip(),
            "password": password,
            "hostname": hostname.strip() or "chromaos",
            "autologin": autologin,
            "desktop": desktop,
            "gaming": gaming,
            "fcitx": fcitx,
            "mirror": mirror,
        }
        self._inst_worker = InstallWorker(cfg)
        self._inst_worker.log_line.connect(self._append_log)
        self._inst_worker.progress.connect(self._set_progress)
        self._inst_worker.finished_ok.connect(self._on_finished)
        self._inst_worker.start()

    def _append_log(self, line: str) -> None:
        self._log_lines.append(line)
        self.logChanged.emit()

    def _set_progress(self, pct: int) -> None:
        self._progress = pct
        self.progressChanged.emit()

    def _on_finished(self, ok: bool, msg: str) -> None:
        if not ok:
            self._append_log(f"FAILED: {msg}")
        self._done = ok
        self.doneChanged.emit()

    @pyqtSlot()
    def enterDesktopNow(self) -> None:
        run_cmd(["systemctl", "start", "--no-block", "display-manager.service"], check=False)
        QGuiApplication.quit()

    @pyqtSlot()
    def rebootNow(self) -> None:
        run_cmd(["systemctl", "reboot"], check=False)


def main() -> int:
    app = QGuiApplication(sys.argv)
    engine = QQmlApplicationEngine()
    backend = OobeBackend()
    engine.rootContext().setContextProperty("backend", backend)
    engine.load(QUrl.fromLocalFile(str(QML_PATH)))
    if not engine.rootObjects():
        return 1
    win = engine.rootObjects()[0]
    if os.environ.get("CHROMAOS_OOBE_WINDOWED") != "1":
        win.showFullScreen()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
