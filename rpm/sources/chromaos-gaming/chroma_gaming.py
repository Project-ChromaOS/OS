#!/usr/bin/env python3
"""Chroma Gaming — per-game launcher & PRISM/FG/NPU control panel for ChromaOS."""
from __future__ import annotations

import glob
import json
import os
import pathlib
import re
import shlex
import shutil
import signal
import subprocess
import sys
import time
from typing import Any

os.environ.setdefault("QT_QPA_PLATFORM", "wayland")

from PyQt6.QtCore import Qt, QTimer
from PyQt6.QtGui import QColor, QFont
from PyQt6.QtWidgets import (
    QApplication,
    QCheckBox,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFileDialog,
    QFormLayout,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QSlider,
    QSpinBox,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

HOME = pathlib.Path.home()
STEAM_DIR = HOME / ".local/share/Steam"
STEAMAPPS_DIR = STEAM_DIR / "steamapps"
PRISM_MODEL_DIR = pathlib.Path("/usr/share/chromaos/prism")
PRISM_FFX_SHIM = pathlib.Path("/usr/share/chromaos/prism-ffx/amd_fidelityfx_framegeneration_dx12.dll")
FFX_FG_DLL_NAME = "amd_fidelityfx_framegeneration_dx12.dll"
CONFIG_DIR = HOME / ".config/chroma-gaming"
PROFILES_PATH = CONFIG_DIR / "profiles.json"

SKIP_APPIDS = {
    "228980",   # Steamworks Common Redistributables
    "1493710",  # Proton Experimental
    "3127680",  # FEX
    "4183110",  # Steam Linux Runtime 4.0
    "4185400",  # Steam Linux Runtime 4.0 - Arm64
    "4427310",  # Proton Experimental (ARM64)
}

KNOWN_GAME_DEFAULTS = {
    "1091500": {
        "exe_rel": "bin/x64/Cyberpunk2077.exe",
        "args": "--launcher-skip",
    },
}

DEFAULT_PROFILE: dict[str, Any] = {
    "use_gamescope": True,
    "render_res": "1080x720",
    "scale_mode": "fit",
    "scale_filter": "linear",
    "prism_enabled": True,
    "prism_mode": "inplace",
    "prism_custom_res": "1600x1068",
    "prism_fg": 2,
    "prism_nn_fg": True,
    "prism_fg_res": "",
    "prism_sharp": 0.0,
    "prism_npu": False,
    "prism_nn_sr": False,
    "prism_sr_model": "",
    "prism_nn_res": "",
    "prism_nn_interval": 1,
    "prism_enh": False,
    "prism_enh_strength": 0.85,
    "trackb_ffx": True,
    "dxr12": False,
    "auto_hud": True,
    "hud_corner": "top-left",
    "hud_scale": 1.0,
    "gpu_freq": "keep",
    "fex_mode": "off",
    "extra_env": "",
    "args": "",
}

PRESETS: dict[str, tuple[str, dict[str, Any]]] = {
    "k25_temporal_1280p_3x": (
        "K2.5 时序·神经3×",
        {
            "use_gamescope": True,
            "render_res": "960x640",
            "scale_filter": "linear",
            "prism_enabled": True,
            "prism_mode": "1280p",
            "prism_fg": 3,
            "prism_nn_fg": True,
            "prism_fg_res": "",
            "prism_sharp": 0.0,
            "prism_npu": False,
            "prism_nn_sr": True,
            "prism_sr_model": "/usr/share/chromaos/prism/prism_k2_temporal_sr_fp16.bin",
            "prism_nn_res": "576x384",
            "prism_nn_interval": 1,
            "prism_enh": False,
            "trackb_ffx": True,
            "dxr12": False,
            "auto_hud": True,
            "gpu_freq": "1100000000",
        },
    ),
    "k25_temporal_1280p_2x": (
        "K2.5 时序·神经2×",
        {
            "use_gamescope": True,
            "render_res": "960x640",
            "scale_filter": "linear",
            "prism_enabled": True,
            "prism_mode": "1280p",
            "prism_fg": 2,
            "prism_nn_fg": True,
            "prism_fg_res": "",
            "prism_sharp": 0.0,
            "prism_npu": False,
            "prism_nn_sr": True,
            "prism_sr_model": "/usr/share/chromaos/prism/prism_k2_temporal_sr_fp16.bin",
            "prism_nn_res": "576x384",
            "prism_nn_interval": 1,
            "prism_enh": False,
            "trackb_ffx": True,
            "dxr12": False,
            "auto_hud": True,
            "gpu_freq": "1100000000",
        },
    ),
    "k2_flash_1280p": (
        "K2-Flash 1280p·2×",
        {
            "use_gamescope": True,
            "render_res": "960x640",
            "scale_filter": "linear",
            "prism_enabled": True,
            "prism_mode": "1280p",
            "prism_fg": 2,
            "prism_nn_fg": True,
            "prism_fg_res": "",
            "prism_sharp": 0.0,
            "prism_npu": False,
            "prism_nn_sr": True,
            "prism_sr_model": "/usr/share/chromaos/prism/prism_k2_flash_fp16.bin",
            "prism_nn_res": "576x384",
            "prism_nn_interval": 2,
            "prism_enh": False,
            "trackb_ffx": True,
            "dxr12": False,
            "auto_hud": True,
            "gpu_freq": "1100000000",
        },
    ),
    "k2_pro_1280p": (
        "K2 Pro 1280p·2×",
        {
            "use_gamescope": True,
            "render_res": "960x640",
            "scale_filter": "linear",
            "prism_enabled": True,
            "prism_mode": "1280p",
            "prism_fg": 2,
            "prism_nn_fg": True,
            "prism_fg_res": "",
            "prism_sharp": 0.0,
            "prism_npu": False,
            "prism_nn_sr": True,
            "prism_sr_model": "/usr/share/chromaos/prism/prism_k2_pro_600k_fp16.bin",
            "prism_nn_res": "480x320",
            "prism_nn_interval": 2,
            "prism_enh": False,
            "dxr12": False,
            "auto_hud": True,
            "gpu_freq": "1100000000",
        },
    ),
    "eco_fg2": (
        "低温流畅 720p·2×",
        {
            "use_gamescope": True,
            "render_res": "1080x720",
            "scale_filter": "linear",
            "prism_enabled": True,
            "prism_mode": "inplace",
            "prism_fg": 2,
            "prism_nn_fg": True,
            "prism_fg_res": "288x192",
            "prism_sharp": 0.0,
            "prism_npu": False,
            "prism_nn_sr": False,
            "prism_nn_res": "",
            "prism_enh": False,
            "dxr12": False,
            "auto_hud": True,
            "gpu_freq": "734000000",
        },
    ),
    "native_fg2": (
        "原生无超分 720p·2×",
        {
            "use_gamescope": True,
            "render_res": "1080x720",
            "scale_filter": "linear",
            "prism_enabled": True,
            "prism_mode": "inplace",
            "prism_fg": 2,
            "prism_nn_fg": True,
            "prism_fg_res": "",
            "prism_sharp": 0.0,
            "prism_npu": False,
            "prism_nn_sr": False,
            "prism_nn_res": "",
            "prism_enh": False,
            "dxr12": False,
            "auto_hud": True,
            "gpu_freq": "1100000000",
        },
    ),
}

STYLE_QSS = """
QMainWindow, QWidget#root, QDialog {
    background-color: #0b0e14;
    color: #e6ecf5;
    font-family: "Noto Sans CJK SC", "Noto Sans", sans-serif;
    font-size: 12px;
}
QWidget {
    color: #e6ecf5;
}
QLabel {
    color: #dbe4f0;
    background: transparent;
}
QLabel:disabled, QCheckBox:disabled {
    color: #5f6d84;
}
QFrame#sidebar {
    background-color: #10151f;
    border-right: 1px solid #202838;
}
QFrame#card {
    background-color: #131924;
    border: 1px solid #232c3d;
    border-radius: 10px;
}
QFrame#statusCard {
    background-color: #0e131b;
    border: 1px solid #263044;
    border-radius: 8px;
}
QLabel#brand {
    color: #ff9a3c;
    font-size: 17px;
    font-weight: 800;
    letter-spacing: 0.5px;
}
QLabel#subtitle {
    color: #8292ab;
    font-size: 11px;
}
QLabel#sectionTitle {
    color: #ff9a3c;
    font-size: 13px;
    font-weight: 700;
}
QLabel#gameHeader {
    color: #f3f7fc;
    font-size: 19px;
    font-weight: 800;
}
QLabel#muted {
    color: #8b9bb4;
    font-size: 12px;
}
QListWidget#gameList {
    background: transparent;
    border: none;
    outline: none;
}
QListWidget#gameList::item {
    background: #151c29;
    border: 1px solid #222c3d;
    border-radius: 8px;
    padding: 10px 12px;
    margin: 3px 0px;
    color: #dbe4f0;
}
QListWidget#gameList::item:selected {
    background: #1f2a3d;
    border: 1px solid #ff8c2a;
    color: #ffffff;
}
QPushButton {
    background-color: #1d2636;
    border: 1px solid #2d3a52;
    border-radius: 7px;
    color: #e6ecf5;
    padding: 7px 14px;
    font-weight: 600;
}
QPushButton:hover {
    background-color: #263247;
    border-color: #ff8c2a;
}
QPushButton:pressed {
    background-color: #161d29;
}
QPushButton#primaryBtn {
    background-color: #ff8c2a;
    border: none;
    color: #0b0e14;
    font-size: 14px;
    font-weight: 800;
    padding: 10px 22px;
    border-radius: 8px;
}
QPushButton#primaryBtn:hover {
    background-color: #ffa24d;
}
QPushButton#dangerBtn {
    background-color: #2a181a;
    border: 1px solid #8a3438;
    color: #ff8e86;
    font-weight: 700;
    padding: 10px 16px;
    border-radius: 8px;
}
QPushButton#dangerBtn:hover {
    background-color: #3d1f23;
    border-color: #ff5a52;
}
QPushButton#presetBtn {
    background-color: #17202f;
    border: 1px solid #2a374e;
    border-radius: 7px;
    padding: 6px 11px;
    font-size: 12px;
    color: #cfd9e8;
}
QPushButton#presetBtn:hover {
    border-color: #4fc3f7;
    color: #ffffff;
}
QComboBox, QLineEdit, QSpinBox, QTextEdit {
    background-color: #0e131b;
    border: 1px solid #293449;
    border-radius: 6px;
    padding: 5px 9px;
    color: #eef3fa;
}
QComboBox:focus, QLineEdit:focus, QSpinBox:focus, QTextEdit:focus {
    border-color: #ff8c2a;
}
QComboBox::drop-down {
    border: none;
    width: 22px;
}
QComboBox QAbstractItemView {
    background-color: #131924;
    border: 1px solid #2d3a52;
    selection-background-color: #26354d;
    color: #eef3fa;
}
QCheckBox {
    spacing: 8px;
    color: #e2e8f0;
}
QCheckBox::indicator {
    width: 18px;
    height: 18px;
    border-radius: 4px;
    border: 1px solid #3c4b66;
    background: #0e131b;
}
QCheckBox::indicator:checked {
    background: #ff8c2a;
    border-color: #ff8c2a;
}
QSlider::groove:horizontal {
    height: 6px;
    background: #232c3d;
    border-radius: 3px;
}
QSlider::sub-page:horizontal {
    background: #ff8c2a;
    border-radius: 3px;
}
QSlider::handle:horizontal {
    background: #f8fafc;
    border: 2px solid #ff8c2a;
    width: 16px;
    height: 16px;
    margin: -6px 0;
    border-radius: 9px;
}
QScrollArea {
    border: none;
    background: transparent;
}
QScrollArea > QWidget > QWidget {
    background: transparent;
}
QScrollBar:vertical {
    background: #0e131b;
    width: 8px;
    border-radius: 4px;
}
QScrollBar::handle:vertical {
    background: #2f3b52;
    border-radius: 4px;
    min-height: 24px;
}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {
    height: 0px;
}
"""


def read_text(path: str, default: str = "") -> str:
    try:
        return pathlib.Path(path).read_text(encoding="utf-8").strip()
    except OSError:
        return default


def parse_acf(path: pathlib.Path) -> dict[str, str]:
    txt = path.read_text(encoding="utf-8", errors="ignore")
    out: dict[str, str] = {}
    for m in re.finditer(r'"(appid|name|installdir)"\s+"([^"]*)"', txt):
        out[m.group(1)] = m.group(2)
    return out


def find_game_exe(game_dir: pathlib.Path, appid: str) -> str:
    known = KNOWN_GAME_DEFAULTS.get(appid, {})
    if known.get("exe_rel"):
        cand = game_dir / known["exe_rel"]
        if cand.is_file():
            return str(cand)
    exes: list[tuple[int, str]] = []
    skip_words = ("crash", "reporter", "unins", "setup", "redist", "vc_", "launcher", "update")
    for root, dirs, files in os.walk(game_dir):
        depth = pathlib.Path(root).relative_to(game_dir).parts
        if len(depth) > 3:
            dirs[:] = []
            continue
        for fn in files:
            low = fn.lower()
            if not low.endswith(".exe"):
                continue
            if any(w in low for w in skip_words):
                continue
            fp = pathlib.Path(root) / fn
            try:
                exes.append((fp.stat().st_size, str(fp)))
            except OSError:
                pass
    if exes:
        exes.sort(reverse=True)
        return exes[0][1]
    return str(game_dir)


def discover_steam_games() -> list[dict[str, str]]:
    games: list[dict[str, str]] = []
    if not STEAMAPPS_DIR.is_dir():
        return games
    for acf in sorted(STEAMAPPS_DIR.glob("appmanifest_*.acf")):
        info = parse_acf(acf)
        appid = info.get("appid", "")
        name = info.get("name", "")
        installdir = info.get("installdir", "")
        if not appid or appid in SKIP_APPIDS or not installdir:
            continue
        gdir = STEAMAPPS_DIR / "common" / installdir
        if not gdir.is_dir():
            continue
        exe = find_game_exe(gdir, appid)
        games.append(
            {
                "id": f"steam:{appid}",
                "appid": appid,
                "name": name or installdir,
                "kind": "steam-proton",
                "exe": exe,
                "cwd": str(gdir),
                "default_args": KNOWN_GAME_DEFAULTS.get(appid, {}).get("args", ""),
            }
        )
    return games


def discover_prism_models() -> list[tuple[str, str]]:
    models: list[tuple[str, str]] = [("", "驱动默认 (自动优先 PRISM K2.5 Temporal-SR)")]
    priority = [
        ("prism_k2_temporal_sr_fp16.bin", "PRISM K2.5 Temporal-SR (PRSN v8 · 12ch 时序推荐)"),
        ("prism_k2_flash_fp16.bin", "Prism K2 Flash-400K (PRSN v7 · 单帧高帧)"),
        ("prism_k2_pro_600k_fp16.bin", "Prism K2 Pro-600k (PRSN v6 · 593K 单帧)"),
        ("prism_k1_flash_fp16.bin", "PRISM K1 Flash (401K · PRSN v5 · 旧版)"),
    ]
    seen: set[str] = set()
    if PRISM_MODEL_DIR.is_dir():
        for fname, label in priority:
            p = PRISM_MODEL_DIR / fname
            if p.is_file():
                models.append((str(p), label))
                seen.add(fname)
        for p in sorted(PRISM_MODEL_DIR.glob("*.bin")):
            if p.name in seen or p.name.startswith("prism_fg_"):
                continue
            models.append((str(p), p.name))
    return models


def detect_panel_size() -> tuple[int, int]:
    # Prefer exact physical panel mode from DRM sysfs over fractional-scaled Qt logical geometry
    for mpath in sorted(glob.glob("/sys/class/drm/card*-DSI-*/modes")):
        first = read_text(mpath).splitlines()
        if first:
            m = re.match(r"^(\d+)x(\d+)$", first[0].strip())
            if m:
                return int(m.group(1)), int(m.group(2))
    app = QApplication.instance()
    if app and app.primaryScreen():
        sz = app.primaryScreen().size()
        dpr = app.primaryScreen().devicePixelRatio()
        w = int(round(sz.width() * dpr))
        h = int(round(sz.height() * dpr))
        if w >= 640 and h >= 480:
            return w, h
    return 3200, 2136


def proc_running(name: str) -> bool:
    for p in glob.glob("/proc/[0-9]*/comm"):
        if read_text(p) == name:
            return True
    return False


class AddGameDialog(QDialog):
    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        self.setWindowTitle("添加自定义游戏")
        self.resize(480, 240)
        lay = QVBoxLayout(self)
        form = QFormLayout()

        self.name_edit = QLineEdit()
        self.name_edit.setPlaceholderText("例如：黑神话 / 原神 / 原生 Linux 游戏")
        self.kind_combo = QComboBox()
        self.kind_combo.addItem("Windows (.exe · Proton ARM64)", "proton")
        self.kind_combo.addItem("Linux 原生 / AppImage / 脚本", "native")

        exe_row = QHBoxLayout()
        self.exe_edit = QLineEdit()
        browse = QPushButton("浏览…")
        browse.clicked.connect(self._browse)
        exe_row.addWidget(self.exe_edit, 1)
        exe_row.addWidget(browse)

        self.args_edit = QLineEdit()
        self.args_edit.setPlaceholderText("可选启动参数，例如 --launcher-skip")

        form.addRow("名称：", self.name_edit)
        form.addRow("类型：", self.kind_combo)
        form.addRow("可执行文件：", exe_row)
        form.addRow("参数：", self.args_edit)
        lay.addLayout(form)

        btns = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        btns.accepted.connect(self.accept)
        btns.rejected.connect(self.reject)
        lay.addWidget(btns)

    def _browse(self) -> None:
        fp, _ = QFileDialog.getOpenFileName(self, "选择游戏可执行文件", str(HOME))
        if fp:
            self.exe_edit.setText(fp)
            if not self.name_edit.text().strip():
                self.name_edit.setText(pathlib.Path(fp).stem)

    def result_game(self) -> dict[str, str] | None:
        name = self.name_edit.text().strip()
        exe = self.exe_edit.text().strip()
        if not name or not exe:
            return None
        gid = f"custom:{re.sub(r'[^a-zA-Z0-9_-]+', '_', name.lower())}_{int(time.time())}"
        return {
            "id": gid,
            "appid": re.sub(r"[^0-9]", "", gid)[-6:] or "999999",
            "name": name,
            "kind": self.kind_combo.currentData(),
            "exe": exe,
            "cwd": str(pathlib.Path(exe).parent),
            "default_args": self.args_edit.text().strip(),
        }


class ChromaGamingWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Chroma Gaming · PRISM 游戏控制面板")
        self.resize(980, 620)
        self.panel_w, self.panel_h = detect_panel_size()

        self.store = self._load_store()
        self.games: list[dict[str, str]] = []
        self.current_game: dict[str, str] | None = None
        self._loading_ui = False
        self._thermal_map = self._init_thermal_map()

        self._build_ui()
        self._refresh_games()

        self.status_timer = QTimer(self)
        self.status_timer.timeout.connect(self._update_status)
        self.status_timer.start(1500)
        self._update_status()

    def _init_thermal_map(self) -> list[tuple[str, str]]:
        out: list[tuple[str, str]] = []
        for t in sorted(glob.glob("/sys/class/thermal/thermal_zone*/type")):
            zt = read_text(t)
            tp = os.path.join(os.path.dirname(t), "temp")
            if zt and os.path.exists(tp):
                out.append((zt, tp))
        return out

    def _load_store(self) -> dict[str, Any]:
        if PROFILES_PATH.is_file():
            try:
                data = json.loads(PROFILES_PATH.read_text(encoding="utf-8"))
                if isinstance(data, dict):
                    data.setdefault("profiles", {})
                    data.setdefault("custom_games", [])
                    return data
            except Exception:
                pass
        return {"profiles": {}, "custom_games": []}

    def _save_store(self) -> None:
        CONFIG_DIR.mkdir(parents=True, exist_ok=True)
        PROFILES_PATH.write_text(
            json.dumps(self.store, indent=2, ensure_ascii=False) + "\n",
            encoding="utf-8",
        )

    def _profile_for(self, game: dict[str, str]) -> dict[str, Any]:
        prof = dict(DEFAULT_PROFILE)
        if game.get("default_args"):
            prof["args"] = game["default_args"]
        saved = self.store["profiles"].get(game["id"])
        if isinstance(saved, dict):
            prof.update(saved)
        return prof

    def _build_ui(self) -> None:
        root = QWidget()
        root.setObjectName("root")
        self.setCentralWidget(root)
        main_lay = QHBoxLayout(root)
        main_lay.setContentsMargins(0, 0, 0, 0)
        main_lay.setSpacing(0)

        # Left sidebar
        sidebar = QFrame()
        sidebar.setObjectName("sidebar")
        sidebar.setFixedWidth(272)
        sb_lay = QVBoxLayout(sidebar)
        sb_lay.setContentsMargins(16, 18, 16, 16)
        sb_lay.setSpacing(10)

        brand = QLabel("CHROMA GAMING")
        brand.setObjectName("brand")
        sub = QLabel(f"PRISM 控制面板 · {self.panel_w}×{self.panel_h}")
        sub.setObjectName("subtitle")
        sb_lay.addWidget(brand)
        sb_lay.addWidget(sub)

        list_hdr = QHBoxLayout()
        lbl_g = QLabel("游戏库")
        lbl_g.setObjectName("muted")
        btn_refresh = QPushButton("刷新")
        btn_refresh.clicked.connect(self._refresh_games)
        list_hdr.addWidget(lbl_g)
        list_hdr.addStretch()
        list_hdr.addWidget(btn_refresh)
        sb_lay.addLayout(list_hdr)

        self.game_list = QListWidget()
        self.game_list.setObjectName("gameList")
        self.game_list.currentRowChanged.connect(self._on_game_selected)
        sb_lay.addWidget(self.game_list, 1)

        add_row = QHBoxLayout()
        btn_add = QPushButton("+ 添加游戏")
        btn_add.clicked.connect(self._add_game)
        self.btn_del = QPushButton("移除")
        self.btn_del.clicked.connect(self._remove_custom_game)
        add_row.addWidget(btn_add, 1)
        add_row.addWidget(self.btn_del)
        sb_lay.addLayout(add_row)

        # Hardware mini card
        st_card = QFrame()
        st_card.setObjectName("statusCard")
        st_lay = QVBoxLayout(st_card)
        st_lay.setContentsMargins(12, 10, 12, 10)
        st_lay.setSpacing(5)
        self.lbl_st_gpu = QLabel("GPU: --")
        self.lbl_st_bat = QLabel("BAT: --")
        self.lbl_st_svc = QLabel("prismd: --  |  HUD: --")
        self.lbl_st_svc.setObjectName("muted")
        for l in (self.lbl_st_gpu, self.lbl_st_bat, self.lbl_st_svc):
            l.setFont(QFont("Noto Sans Mono", 10))
            st_lay.addWidget(l)
        sb_lay.addWidget(st_card)

        # Right panel
        right = QWidget()
        r_lay = QVBoxLayout(right)
        r_lay.setContentsMargins(20, 18, 20, 16)
        r_lay.setSpacing(12)

        # Header + Presets
        hdr_lay = QHBoxLayout()
        title_box = QVBoxLayout()
        self.lbl_game_name = QLabel("未选择游戏")
        self.lbl_game_name.setObjectName("gameHeader")
        self.lbl_game_path = QLabel("")
        self.lbl_game_path.setObjectName("subtitle")
        title_box.addWidget(self.lbl_game_name)
        title_box.addWidget(self.lbl_game_path)
        hdr_lay.addLayout(title_box, 1)
        r_lay.addLayout(hdr_lay)

        preset_row = QHBoxLayout()
        plbl = QLabel("预设：")
        plbl.setObjectName("muted")
        preset_row.addWidget(plbl)
        for key, (label, _cfg) in PRESETS.items():
            b = QPushButton(label)
            b.setObjectName("presetBtn")
            b.clicked.connect(lambda _c, k=key: self._apply_preset(k))
            preset_row.addWidget(b)
        preset_row.addStretch()
        r_lay.addLayout(preset_row)

        # Scrollable cards
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        cards_wrap = QWidget()
        cards_lay = QVBoxLayout(cards_wrap)
        cards_lay.setContentsMargins(0, 0, 8, 0)
        cards_lay.setSpacing(12)

        # Card 1: Display & Gamescope
        c_disp, f_disp = self._make_card("显示与 Gamescope 缩放")
        self.chk_gs = QCheckBox("启用 Gamescope 全屏容器缩放")
        f_disp.addWidget(self.chk_gs, 0, 0, 1, 4)

        self.cmb_res = QComboBox()
        self.cmb_res.setEditable(True)
        for r in ("1080x720", "960x640", "1152x768", "1280x800", "1350x900", "1600x1068", "1920x1280"):
            self.cmb_res.addItem(r)
        self.cmb_scale_mode = QComboBox()
        for val, lbl in (("fit", "保持比例 (fit)"), ("stretch", "铺满 (stretch)"), ("integer", "整数倍 (integer)")):
            self.cmb_scale_mode.addItem(lbl, val)
        self.cmb_scale_filter = QComboBox()
        for val, lbl in (("linear", "线性 (linear)"), ("fsr", "FSR"), ("nis", "NIS"), ("pixel", "像素 (pixel)")):
            self.cmb_scale_filter.addItem(lbl, val)

        f_disp.addWidget(QLabel("游戏渲染分辨率"), 1, 0)
        f_disp.addWidget(self.cmb_res, 1, 1)
        f_disp.addWidget(QLabel("缩放模式"), 1, 2)
        f_disp.addWidget(self.cmb_scale_mode, 1, 3)
        f_disp.addWidget(QLabel("Gamescope 滤波"), 2, 0)
        f_disp.addWidget(self.cmb_scale_filter, 2, 1)
        self.lbl_panel_out = QLabel(f"面板输出：{self.panel_w}×{self.panel_h}")
        self.lbl_panel_out.setObjectName("muted")
        f_disp.addWidget(self.lbl_panel_out, 2, 2, 1, 2)
        cards_lay.addWidget(c_disp)

        # Card 2: PRISM SR & Frame Gen
        c_prism, f_prism = self._make_card("Chroma PRISM · 超分与帧生成")
        self.chk_prism = QCheckBox("启用 ChromaVK PRISM 驱动接管")
        f_prism.addWidget(self.chk_prism, 0, 0, 1, 4)

        self.cmb_prism_mode = QComboBox()
        modes = [
            ("inplace", "关闭超分 · 同分辨率 (inplace)"),
            ("1068p", "1600×1068 (3:2 半原生)"),
            ("1280p", "1920×1280 (3:2 NS2 默认)"),
            ("1440p32", "2160×1440 (3:2 高清)"),
            ("2136p", "3200×2136 (面板原生)"),
            ("900p", "1600×900 (16:9)"),
            ("1080p", "1920×1080 (16:9)"),
            ("1440p", "2560×1440 (16:9)"),
            ("custom", "自定义分辨率…"),
        ]
        for v, lbl in modes:
            self.cmb_prism_mode.addItem(lbl, v)

        self.edt_prism_custom = QLineEdit("1600x1068")
        self.edt_prism_custom.setPlaceholderText("例如 1800x1200")

        self.cmb_fg = QComboBox()
        for v, lbl in ((1, "1× 关闭"), (2, "2× 插帧"), (3, "3× 插帧"), (4, "4× 插帧")):
            self.cmb_fg.addItem(lbl, v)

        self.sld_sharp = QSlider(Qt.Orientation.Horizontal)
        self.sld_sharp.setRange(0, 100)
        self.lbl_sharp = QLabel("0.00")
        self.lbl_sharp.setFixedWidth(40)

        f_prism.addWidget(QLabel("超分目标 (CHROMAPRISM)"), 1, 0)
        f_prism.addWidget(self.cmb_prism_mode, 1, 1)
        f_prism.addWidget(QLabel("自定义目标"), 1, 2)
        f_prism.addWidget(self.edt_prism_custom, 1, 3)
        f_prism.addWidget(QLabel("帧生成倍率 (FG)"), 2, 0)
        f_prism.addWidget(self.cmb_fg, 2, 1)
        sharp_row = QHBoxLayout()
        sharp_row.addWidget(self.sld_sharp, 1)
        sharp_row.addWidget(self.lbl_sharp)
        f_prism.addWidget(QLabel("RCAS 锐化"), 2, 2)
        f_prism.addLayout(sharp_row, 2, 3)
        self.chk_trackb = QCheckBox("劫持游戏 FSR 3 帧生成 (PRISM Track B · 真引擎 MV/无 UI)")
        self.lbl_trackb_status = QLabel("")
        self.lbl_trackb_status.setObjectName("muted")
        f_prism.addWidget(self.chk_trackb, 3, 0, 1, 2)
        f_prism.addWidget(self.lbl_trackb_status, 3, 2, 1, 2)
        self.chk_nn_fg = QCheckBox("启用 PRISM-FG K2 神经帧生成 (PRFG v1 · 2×/3×/4× 去鬼影补全)")
        self.cmb_fg_res = QComboBox()
        for val, lbl in (
            ("", "自动 (256×160 / 3×自动224×144 · 疾速均衡)"),
            ("224x144", "224×144 (极限高帧)"),
            ("288x192", "288×192 (平衡高画质)"),
            ("384x256", "384×256 (旗舰超清)"),
            ("480x320", "480×320 (极致超清)"),
        ):
            self.cmb_fg_res.addItem(lbl, val)
        f_prism.addWidget(self.chk_nn_fg, 4, 0, 1, 2)
        f_prism.addWidget(QLabel("神经 FG 网格"), 4, 2)
        f_prism.addWidget(self.cmb_fg_res, 4, 3)
        cards_lay.addWidget(c_prism)

        # Card 3: PRISM K2.5 Neural SR & NPU Enhance
        c_npu, f_npu = self._make_card("PRISM K2.5 时序神经网络超分 · Hexagon NPU 画质增强")
        self.chk_nn_sr = QCheckBox("启用 PRISM K2.5 神经网络超分 (PRISM_NN_SR=1 · 12ch 2×2 时序 HR)")
        self.chk_npu = QCheckBox("启用 NPU HVX 后端 (PRISM_NPU=1，启动时自动拉起 prismd)")
        self.chk_enh = QCheckBox("画质增强 (PRISM_ENH=1 · 依赖 prismd)")
        f_npu.addWidget(self.chk_nn_sr, 0, 0, 1, 4)
        f_npu.addWidget(self.chk_npu, 1, 0, 1, 2)
        f_npu.addWidget(self.chk_enh, 1, 2, 1, 2)

        self.cmb_model = QComboBox()
        for path, label in discover_prism_models():
            self.cmb_model.addItem(label, path)
        self.cmb_nn_res = QComboBox()
        for val, lbl in (
            ("", "自动 (≥640p 自动 576×384)"),
            ("576x384", "576×384 (3:2 K2-Flash 黄金均衡)"),
            ("640x432", "640×432 (3:2 高清)"),
            ("480x320", "480×320 (3:2 极速 · K2 Pro 推荐)"),
            ("480x272", "480×272 (16:9 极速)"),
        ):
            self.cmb_nn_res.addItem(lbl, val)
        self.spn_nn_int = QSpinBox()
        self.spn_nn_int.setRange(1, 4)
        self.spn_nn_int.setSuffix(" 帧/次")

        self.sld_enh = QSlider(Qt.Orientation.Horizontal)
        self.sld_enh.setRange(0, 150)
        self.lbl_enh = QLabel("0.85")
        self.lbl_enh.setFixedWidth(40)
        enh_row = QHBoxLayout()
        enh_row.addWidget(self.sld_enh, 1)
        enh_row.addWidget(self.lbl_enh)

        f_npu.addWidget(QLabel("超分权重模型"), 2, 0)
        f_npu.addWidget(self.cmb_model, 2, 1, 1, 3)
        f_npu.addWidget(QLabel("NN 推理分辨率"), 3, 0)
        f_npu.addWidget(self.cmb_nn_res, 3, 1)
        f_npu.addWidget(QLabel("推理复用间隔"), 3, 2)
        f_npu.addWidget(self.spn_nn_int, 3, 3)
        f_npu.addWidget(QLabel("增强强度"), 4, 0)
        f_npu.addLayout(enh_row, 4, 1, 1, 3)
        cards_lay.addWidget(c_npu)

        # Card 4: Driver, HUD & Power
        c_sys, f_sys = self._make_card("驱动特性 · 监控 HUD · 性能档")
        self.chk_dxr = QCheckBox("启用 DXR 1.2 光追 (关闭时自动 nodxr，防 UE4/DX12 崩溃)")
        self.chk_hud = QCheckBox("启动时自动开启 Chroma HUD 小飞机")
        f_sys.addWidget(self.chk_dxr, 0, 0, 1, 2)
        f_sys.addWidget(self.chk_hud, 0, 2, 1, 2)

        self.cmb_gpu = QComboBox()
        for val, lbl in (
            ("keep", "保持当前系统频率上限"),
            ("734000000", "734 MHz · 低温省电"),
            ("900000000", "900 MHz · 均衡"),
            ("1100000000", "1100 MHz · 满血性能 (建议插电)"),
        ):
            self.cmb_gpu.addItem(lbl, val)

        self.cmb_hud_corner = QComboBox()
        for val, lbl in (
            ("top-left", "左上角"),
            ("top-right", "右上角"),
            ("bottom-left", "左下角"),
            ("bottom-right", "右下角"),
        ):
            self.cmb_hud_corner.addItem(lbl, val)

        self.edt_args = QLineEdit()
        self.edt_args.setPlaceholderText("游戏参数，例如 --launcher-skip")
        self.edt_env = QLineEdit()
        self.edt_env.setPlaceholderText("额外环境变量，例如 PROTON_LOG=1 MESA_VK_WSI_PRESENT_MODE=immediate")

        f_sys.addWidget(QLabel("GPU 频率上限"), 1, 0)
        f_sys.addWidget(self.cmb_gpu, 1, 1)
        f_sys.addWidget(QLabel("HUD 位置"), 1, 2)
        f_sys.addWidget(self.cmb_hud_corner, 1, 3)
        self.cmb_fex = QComboBox()
        for val, lbl in (
            ("off", "默认 (Proton ARM64)"),
            ("safe", "安全加速 (MaxInst 5000 + 去SMC/统计 · 动态L1省内存)"),
            ("evmd", "2077 激进加速 (EVMD 局部去 TSO · 实验性)"),
        ):
            self.cmb_fex.addItem(lbl, val)
        f_sys.addWidget(QLabel("FEX CPU 优化"), 2, 0)
        f_sys.addWidget(self.cmb_fex, 2, 1, 1, 3)
        f_sys.addWidget(QLabel("启动参数"), 3, 0)
        f_sys.addWidget(self.edt_args, 3, 1, 1, 3)
        f_sys.addWidget(QLabel("额外环境变量"), 4, 0)
        f_sys.addWidget(self.edt_env, 4, 1, 1, 3)
        cards_lay.addWidget(c_sys)

        # Card 5: Command Preview
        c_prev, f_prev = self._make_card("启动命令预览（兼容 Steam 启动选项）")
        self.txt_preview = QTextEdit()
        self.txt_preview.setReadOnly(True)
        self.txt_preview.setFixedHeight(78)
        self.txt_preview.setFont(QFont("Noto Sans Mono", 10))
        f_prev.addWidget(self.txt_preview, 0, 0, 1, 4)
        cards_lay.addWidget(c_prev)
        cards_lay.addStretch()

        scroll.setWidget(cards_wrap)
        r_lay.addWidget(scroll, 1)

        # Bottom action bar
        act_lay = QHBoxLayout()
        btn_copy = QPushButton("复制 Steam 启动项")
        btn_copy.clicked.connect(self._copy_steam_opts)
        btn_save = QPushButton("保存配置")
        btn_save.clicked.connect(self._save_current_profile)
        btn_stop = QPushButton("■ 停止游戏")
        btn_stop.setObjectName("dangerBtn")
        btn_stop.clicked.connect(self._stop_game)
        btn_launch = QPushButton("▶ 启动游戏")
        btn_launch.setObjectName("primaryBtn")
        btn_launch.clicked.connect(self._launch_game)

        act_lay.addWidget(btn_copy)
        act_lay.addWidget(btn_save)
        act_lay.addStretch()
        act_lay.addWidget(btn_stop)
        act_lay.addWidget(btn_launch)
        r_lay.addLayout(act_lay)

        main_lay.addWidget(sidebar)
        main_lay.addWidget(right, 1)

        # Wire live preview updates
        for w in (
            self.chk_gs, self.chk_prism, self.chk_trackb, self.chk_nn_fg, self.chk_npu, self.chk_nn_sr,
            self.chk_enh, self.chk_dxr, self.chk_hud,
        ):
            w.toggled.connect(self._on_control_changed)
        for w in (
            self.cmb_res, self.cmb_scale_mode, self.cmb_scale_filter,
            self.cmb_prism_mode, self.cmb_fg, self.cmb_fg_res, self.cmb_model, self.cmb_nn_res,
            self.cmb_gpu, self.cmb_hud_corner, self.cmb_fex,
        ):
            w.currentIndexChanged.connect(self._on_control_changed)
        self.cmb_res.currentTextChanged.connect(self._on_control_changed)
        self.edt_prism_custom.textChanged.connect(self._on_control_changed)
        self.edt_args.textChanged.connect(self._on_control_changed)
        self.edt_env.textChanged.connect(self._on_control_changed)
        self.spn_nn_int.valueChanged.connect(self._on_control_changed)
        self.sld_sharp.valueChanged.connect(self._on_control_changed)
        self.sld_enh.valueChanged.connect(self._on_control_changed)

    def _make_card(self, title: str) -> tuple[QFrame, QGridLayout]:
        card = QFrame()
        card.setObjectName("card")
        outer = QVBoxLayout(card)
        outer.setContentsMargins(14, 12, 14, 12)
        outer.setSpacing(8)
        t = QLabel(title)
        t.setObjectName("sectionTitle")
        outer.addWidget(t)
        grid = QGridLayout()
        grid.setHorizontalSpacing(12)
        grid.setVerticalSpacing(8)
        outer.addLayout(grid)
        return card, grid

    def _refresh_games(self) -> None:
        self.games = discover_steam_games() + list(self.store.get("custom_games", []))
        cur_id = self.current_game["id"] if self.current_game else None
        self.game_list.blockSignals(True)
        self.game_list.clear()
        sel_idx = 0
        for idx, g in enumerate(self.games):
            tag = "Steam" if g["kind"] == "steam-proton" else ("Proton" if g["kind"] == "proton" else "Native")
            item = QListWidgetItem(f"{g['name']}\n[{tag}]")
            self.game_list.addItem(item)
            if cur_id and g["id"] == cur_id:
                sel_idx = idx
        self.game_list.blockSignals(False)
        if self.games:
            self.game_list.setCurrentRow(sel_idx)
            self._on_game_selected(sel_idx)
        else:
            self.current_game = None
            self.lbl_game_name.setText("未检测到游戏")
            self.lbl_game_path.setText("请点击左下角「+ 添加游戏」")

    def _on_game_selected(self, row: int) -> None:
        if row < 0 or row >= len(self.games):
            return
        self.current_game = self.games[row]
        self.lbl_game_name.setText(self.current_game["name"])
        self.lbl_game_path.setText(self.current_game["exe"])
        self.btn_del.setEnabled(self.current_game["id"].startswith("custom:"))
        self._load_profile_into_ui(self._profile_for(self.current_game))

    def _set_combo_data(self, combo: QComboBox, value: Any) -> None:
        for i in range(combo.count()):
            if combo.itemData(i) == value:
                combo.setCurrentIndex(i)
                return

    def _load_profile_into_ui(self, p: dict[str, Any]) -> None:
        self._loading_ui = True
        self.chk_gs.setChecked(bool(p.get("use_gamescope", True)))
        self.cmb_res.setCurrentText(str(p.get("render_res", "1080x720")))
        self._set_combo_data(self.cmb_scale_mode, p.get("scale_mode", "fit"))
        self._set_combo_data(self.cmb_scale_filter, p.get("scale_filter", "linear"))

        self.chk_prism.setChecked(bool(p.get("prism_enabled", True)))
        self._set_combo_data(self.cmb_prism_mode, p.get("prism_mode", "inplace"))
        self.edt_prism_custom.setText(str(p.get("prism_custom_res", "1600x1068")))
        self._set_combo_data(self.cmb_fg, int(p.get("prism_fg", 2)))
        self.chk_nn_fg.setChecked(bool(p.get("prism_nn_fg", True)))
        self._set_combo_data(self.cmb_fg_res, p.get("prism_fg_res", ""))
        self.sld_sharp.setValue(int(round(float(p.get("prism_sharp", 0.0)) * 100)))

        self.chk_npu.setChecked(bool(p.get("prism_npu", False)))
        self.chk_nn_sr.setChecked(bool(p.get("prism_nn_sr", False)))
        self.chk_trackb.setChecked(bool(p.get("trackb_ffx", True)))
        self._set_combo_data(self.cmb_model, p.get("prism_sr_model", ""))
        self._set_combo_data(self.cmb_nn_res, p.get("prism_nn_res", ""))
        self.spn_nn_int.setValue(int(p.get("prism_nn_interval", 1)))
        self.chk_enh.setChecked(bool(p.get("prism_enh", False)))
        self.sld_enh.setValue(int(round(float(p.get("prism_enh_strength", 0.85)) * 100)))

        self.chk_dxr.setChecked(bool(p.get("dxr12", False)))
        self.chk_hud.setChecked(bool(p.get("auto_hud", True)))
        self._set_combo_data(self.cmb_gpu, str(p.get("gpu_freq", "keep")))
        self._set_combo_data(self.cmb_fex, str(p.get("fex_mode", "off")))
        self._set_combo_data(self.cmb_hud_corner, str(p.get("hud_corner", "top-left")))
        self.edt_args.setText(str(p.get("args", "")))
        self.edt_env.setText(str(p.get("extra_env", "")))
        self._loading_ui = False
        self._on_control_changed()

    def _collect_profile(self) -> dict[str, Any]:
        return {
            "use_gamescope": self.chk_gs.isChecked(),
            "render_res": self.cmb_res.currentText().strip() or "1080x720",
            "scale_mode": self.cmb_scale_mode.currentData() or "fit",
            "scale_filter": self.cmb_scale_filter.currentData() or "linear",
            "prism_enabled": self.chk_prism.isChecked(),
            "prism_mode": self.cmb_prism_mode.currentData() or "inplace",
            "prism_custom_res": self.edt_prism_custom.text().strip() or "1600x1068",
            "prism_fg": int(self.cmb_fg.currentData() or 1),
            "prism_nn_fg": self.chk_nn_fg.isChecked(),
            "prism_fg_res": self.cmb_fg_res.currentData() or "",
            "prism_sharp": round(self.sld_sharp.value() / 100.0, 2),
            "prism_npu": self.chk_npu.isChecked(),
            "prism_nn_sr": self.chk_nn_sr.isChecked(),
            "prism_sr_model": self.cmb_model.currentData() or "",
            "prism_nn_res": self.cmb_nn_res.currentData() or "",
            "prism_nn_interval": int(self.spn_nn_int.value()),
            "prism_enh": self.chk_enh.isChecked(),
            "prism_enh_strength": round(self.sld_enh.value() / 100.0, 2),
            "trackb_ffx": self.chk_trackb.isChecked(),
            "dxr12": self.chk_dxr.isChecked(),
            "auto_hud": self.chk_hud.isChecked(),
            "hud_corner": self.cmb_hud_corner.currentData() or "top-left",
            "hud_scale": 1.0,
            "gpu_freq": self.cmb_gpu.currentData() or "keep",
            "fex_mode": self.cmb_fex.currentData() or "off",
            "args": self.edt_args.text().strip(),
            "extra_env": self.edt_env.text().strip(),
        }

    def _build_env_dict(self, p: dict[str, Any]) -> dict[str, str]:
        env: dict[str, str] = {}
        if p["prism_enabled"]:
            mode = p["prism_mode"]
            if mode == "custom":
                mode = p["prism_custom_res"]
            env["CHROMAPRISM"] = mode
            env["CHROMAPRISM_FG"] = str(p["prism_fg"])
            if int(p["prism_fg"]) > 1:
                env["PRISM_NN_FG"] = "1" if p.get("prism_nn_fg", True) else "0"
                if p.get("prism_nn_fg", True) and p.get("prism_fg_res"):
                    env["PRISM_FG_RES"] = p["prism_fg_res"]
            env["CHROMAPRISM_SHARP"] = f"{p['prism_sharp']:.2f}"
            if p["prism_npu"]:
                env["PRISM_NPU"] = "1"
            if p["prism_nn_sr"]:
                env["PRISM_NN_SR"] = "1"
                env["PRISM_NN_INTERVAL"] = str(p["prism_nn_interval"])
                if p["prism_sr_model"]:
                    env["PRISM_SR_MODEL"] = p["prism_sr_model"]
                if p.get("prism_nn_res"):
                    env["PRISM_NN_RES"] = p["prism_nn_res"]
            if p["prism_enh"]:
                env["PRISM_ENH"] = "1"
                env["PRISM_ENH_STRENGTH"] = f"{p['prism_enh_strength']:.2f}"
        if p["dxr12"]:
            env["VKD3D_CONFIG"] = "dxr12,dxr11"
        else:
            env["VKD3D_CONFIG"] = "nodxr"
        fex_mode = p.get("fex_mode", "off")
        if fex_mode in ("safe", "evmd"):
            env["FEX_PROFILESTATS"] = "0"
            env["FEX_MAXINST"] = "5000"
            env["FEX_SMCCHECKS"] = "0"
        if fex_mode == "evmd":
            env["FEX_MULTIBLOCK"] = "1"
            env["FEX_X87REDUCEDPRECISION"] = "1"
            env["FEX_VECTORTSOENABLED"] = "0"
            env["FEX_MEMCPYSETTSOENABLED"] = "0"
            gid = self.current_game.get("appid", "") if self.current_game else ""
            if gid == "1091500":
                env["FEX_VOLATILEMETADATA"] = "1"
                env["FEX_EXTENDEDVOLATILEMETADATA"] = (
                    "Cyberpunk2077.exe;1000-fa0000,fc0000-425ee7f:"
                    "PhysX3_x64.dll:PhysX3Common_x64.dll:"
                    "PhysX3CharacterKinematic_x64.dll:oo2ext_7_win64.dll:"
                    "bink2w64.dll:libxess.dll"
                )
        if p["extra_env"]:
            for tok in shlex.split(p["extra_env"]):
                if "=" in tok:
                    k, v = tok.split("=", 1)
                    env[k] = v
        return env

    def _steam_launch_opts(self, p: dict[str, Any]) -> str:
        env = self._build_env_dict(p)
        env_s = " ".join(f"{k}={shlex.quote(v)}" for k, v in env.items())
        args_s = p["args"]
        parts = [x for x in (env_s, "%command%", args_s) if x]
        return " ".join(parts)

    def _on_control_changed(self) -> None:
        if self._loading_ui:
            return
        self.lbl_sharp.setText(f"{self.sld_sharp.value() / 100.0:.2f}")
        self.lbl_enh.setText(f"{self.sld_enh.value() / 100.0:.2f}")

        pe = self.chk_prism.isChecked()
        fg_on = pe and int(self.cmb_fg.currentData() or 1) > 1
        for w in (
            self.cmb_prism_mode, self.cmb_fg, self.sld_sharp,
            self.chk_trackb, self.chk_nn_fg, self.cmb_fg_res,
            self.chk_npu, self.chk_nn_sr, self.chk_enh,
            self.cmb_model, self.cmb_nn_res, self.spn_nn_int, self.sld_enh,
        ):
            w.setEnabled(pe)
        self.chk_nn_fg.setEnabled(fg_on)
        self.cmb_fg_res.setEnabled(fg_on and self.chk_nn_fg.isChecked())
        self._refresh_trackb_status()
        self.edt_prism_custom.setEnabled(pe and self.cmb_prism_mode.currentData() == "custom")
        self.cmb_model.setEnabled(pe and self.chk_nn_sr.isChecked())
        self.cmb_nn_res.setEnabled(pe and self.chk_nn_sr.isChecked())
        self.spn_nn_int.setEnabled(pe and self.chk_nn_sr.isChecked())
        self.sld_enh.setEnabled(pe and self.chk_enh.isChecked())

        gs = self.chk_gs.isChecked()
        for w in (self.cmb_res, self.cmb_scale_mode, self.cmb_scale_filter):
            w.setEnabled(gs)
        self.cmb_hud_corner.setEnabled(self.chk_hud.isChecked())

        self.txt_preview.setPlainText(self._steam_launch_opts(self._collect_profile()))

    def _apply_preset(self, key: str) -> None:
        if not self.current_game:
            return
        _, patch = PRESETS[key]
        prof = self._collect_profile()
        prof.update(patch)
        self._load_profile_into_ui(prof)

    def _save_current_profile(self, silent: bool = False) -> None:
        if not self.current_game:
            return
        self.store["profiles"][self.current_game["id"]] = self._collect_profile()
        self._save_store()
        if not silent:
            QMessageBox.information(self, "已保存", f"已保存「{self.current_game['name']}」的配置。")

    def _copy_steam_opts(self) -> None:
        txt = self._steam_launch_opts(self._collect_profile())
        QApplication.clipboard().setText(txt)
        QMessageBox.information(self, "已复制", "Steam 启动选项已复制到剪贴板。")

    def _add_game(self) -> None:
        dlg = AddGameDialog(self)
        if dlg.exec() == QDialog.DialogCode.Accepted:
            g = dlg.result_game()
            if g:
                self.store["custom_games"].append(g)
                self._save_store()
                self._refresh_games()

    def _remove_custom_game(self) -> None:
        if not self.current_game or not self.current_game["id"].startswith("custom:"):
            return
        gid = self.current_game["id"]
        self.store["custom_games"] = [g for g in self.store["custom_games"] if g["id"] != gid]
        self.store["profiles"].pop(gid, None)
        self._save_store()
        self._refresh_games()

    def _apply_gpu_freq(self, freq: str) -> None:
        if freq == "keep":
            return
        target = pathlib.Path("/sys/class/devfreq/3d00000.gpu/max_freq")
        if not target.exists():
            return
        try:
            target.write_text(f"{freq}\n", encoding="utf-8")
            return
        except OSError:
            pass
        for cmd in (
            ["sudo", "-n", "sh", "-c", f"echo {freq} > {target}"],
            ["pkexec", "sh", "-c", f"echo {freq} > {target}"],
        ):
            if shutil.which(cmd[0]):
                res = subprocess.run(cmd, check=False, capture_output=True)
                if res.returncode == 0:
                    return

    def _ensure_prismd(self) -> None:
        if proc_running("prismd"):
            return
        if pathlib.Path("/usr/bin/prismd").is_file():
            subprocess.Popen(
                ["/usr/bin/prismd"],
                stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                start_new_session=True,
            )
            time.sleep(0.4)

    def _stop_game(self) -> None:
        procs = (
            "Cyberpunk2077.e", "GameThread", "REDEngineErrorR", "CrashReporter.e",
            "gamescope", "gamescope-wl", "wineserver",
        )
        for p in procs:
            subprocess.run(["pkill", "-TERM", "-x", p], check=False)
        time.sleep(0.8)
        for p in procs:
            subprocess.run(["pkill", "-KILL", "-x", p], check=False)
        QMessageBox.information(self, "已停止", "已发送停止信号关闭当前游戏与 Gamescope。")

    def _find_ffx_fg_dir(self, game: dict[str, Any] | None) -> pathlib.Path | None:
        if not game:
            return None
        exe = pathlib.Path(game.get("exe", ""))
        candidates: list[pathlib.Path] = []
        if exe.parent.is_dir():
            candidates.append(exe.parent)
        root = pathlib.Path(game.get("install_dir", "")) if game.get("install_dir") else (exe.parent.parent if exe.parent.parent.is_dir() else None)
        if root and root.is_dir():
            for rel in ("bin/x64", "Engine/Binaries/Win64", "x64", "."):
                d = root / rel
                if d.is_dir() and d not in candidates:
                    candidates.append(d)
        for d in candidates:
            if (d / FFX_FG_DLL_NAME).is_file() or (d / f"{FFX_FG_DLL_NAME}.orig").is_file():
                return d
        return None

    def _refresh_trackb_status(self) -> None:
        d = self._find_ffx_fg_dir(self.current_game)
        if not d:
            self.lbl_trackb_status.setText("未检测到 FSR 3 FG DLL（自动走 Track A 光流）")
            return
        if not PRISM_FFX_SHIM.is_file():
            self.lbl_trackb_status.setText("未安装 chromaos-prism-ffx（dnf install chromaos-prism-ffx）")
            return
        bak = d / f"{FFX_FG_DLL_NAME}.orig"
        if bak.is_file():
            self.lbl_trackb_status.setText("✓ 已劫持 FSR 3 FG（游戏内请开启 AMD FSR 3 帧生成）")
        elif self.chk_trackb.isChecked():
            self.lbl_trackb_status.setText("启动时自动备份 .orig 并注入 Track B 垫片")
        else:
            self.lbl_trackb_status.setText("使用游戏原版 FSR 3 DLL（未劫持）")

    def _apply_trackb_shim(self, game: dict[str, Any], enable: bool) -> None:
        d = self._find_ffx_fg_dir(game)
        if not d:
            return
        dst = d / FFX_FG_DLL_NAME
        bak = d / f"{FFX_FG_DLL_NAME}.orig"
        try:
            if enable:
                if not PRISM_FFX_SHIM.is_file():
                    return
                if dst.is_file() and not bak.is_file():
                    shutil.copy2(dst, bak)
                shutil.copy2(PRISM_FFX_SHIM, dst)
                os.chmod(dst, 0o755)
            else:
                if bak.is_file():
                    shutil.copy2(bak, dst)
                    bak.unlink(missing_ok=True)
        except OSError:
            pass
        self._refresh_trackb_status()

    def _launch_game(self) -> None:
        if not self.current_game:
            return
        p = self._collect_profile()
        self._save_current_profile(silent=True)

        if p["prism_enabled"]:
            self._apply_trackb_shim(self.current_game, bool(p.get("trackb_ffx", True)))

        if p["gpu_freq"] != "keep":
            self._apply_gpu_freq(p["gpu_freq"])

        if p["prism_enabled"] and p["prism_npu"]:
            self._ensure_prismd()

        if p["auto_hud"] and shutil.which("chroma-hud"):
            subprocess.run(
                ["chroma-hud", "--corner", p["hud_corner"]],
                check=False,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )

        base_env = os.environ.copy()
        for k in (
            "VK_ICD_FILENAMES", "VK_DRIVER_FILES", "PRESSURE_VESSEL_FILESYSTEMS_RO",
            "VKD3D_CONFIG", "CHROMAPRISM", "CHROMAPRISM_FG", "CHROMAPRISM_SHARP",
            "PRISM_NPU", "PRISM_NN_SR", "PRISM_NN_INTERVAL", "PRISM_SR_MODEL", "PRISM_NN_RES",
            "PRISM_NN_FG", "PRISM_FG_RES", "PRISM_FG_MODEL",
            "PRISM_ENH", "PRISM_ENH_STRENGTH",
            "FEX_PROFILESTATS", "FEX_DYNAMICL1CACHE", "FEX_MAXINST",
            "FEX_SMCCHECKS", "FEX_VOLATILEMETADATA", "FEX_EXTENDEDVOLATILEMETADATA",
        ):
            base_env.pop(k, None)

        extra_env = self._build_env_dict(p)
        child_only_env = dict(extra_env)
        child_only_env.setdefault("PROTON_LOG", "0")
        child_only_env.setdefault("WINEDEBUG", "-all")

        appid = self.current_game["appid"]
        exe = self.current_game["exe"]
        extra_args = shlex.split(p["args"]) if p["args"] else []

        inner_cmd: list[str]
        if self.current_game["kind"] in ("steam-proton", "proton"):
            runtime = STEAMAPPS_DIR / "common/SteamLinuxRuntime_4-arm64/_v2-entry-point"
            proton = STEAMAPPS_DIR / "common/Proton Experimental (ARM64)/proton"
            if not runtime.is_file() or not proton.is_file():
                QMessageBox.critical(
                    self, "缺少运行环境",
                    "未找到 SteamLinuxRuntime_4-arm64 或 Proton Experimental (ARM64)。",
                )
                return
            compat = STEAMAPPS_DIR / "compatdata" / appid
            compat.mkdir(parents=True, exist_ok=True)
            child_only_env["STEAM_COMPAT_DATA_PATH"] = str(compat)
            child_only_env["STEAM_COMPAT_CLIENT_INSTALL_PATH"] = str(STEAM_DIR)
            child_only_env["SteamAppId"] = appid
            child_only_env["SteamGameId"] = appid
            inner_cmd = [
                str(runtime), "--verb=waitforexitandrun", "--",
                str(proton), "waitforexitandrun", exe, *extra_args,
            ]
        else:
            inner_cmd = [exe, *extra_args]

        cmd: list[str]
        if p["use_gamescope"] and shutil.which("gamescope"):
            m = re.match(r"^(\d+)x(\d+)$", p["render_res"])
            sw, sh = (m.group(1), m.group(2)) if m else ("1080", "720")
            # Pass PRISM / VKD3D / FEX env ONLY to the child game (via `env ...`),
            # never to gamescope itself, preventing double-PRISM on the 3200x2136 compositor!
            env_wrap = ["env", *(f"{k}={v}" for k, v in child_only_env.items())]
            cmd = [
                "gamescope",
                "-W", str(self.panel_w),
                "-H", str(self.panel_h),
                "-w", sw,
                "-h", sh,
                "-f",
                "-S", p["scale_mode"],
                "-F", p["scale_filter"],
                "--",
                *env_wrap,
                *inner_cmd,
            ]
            spawn_env = base_env
        else:
            cmd = inner_cmd
            spawn_env = dict(base_env)
            spawn_env.update(child_only_env)

        # Name log /tmp/prism_game_<appid>.log so chromaos-hud 1.0.0-1 auto-detects live FPS!
        log_path = f"/tmp/prism_game_{appid}.log"
        log_f = open(log_path, "wb")
        subprocess.Popen(
            cmd,
            cwd=self.current_game.get("cwd") or str(HOME),
            env=spawn_env,
            stdin=subprocess.DEVNULL,
            stdout=log_f,
            stderr=subprocess.STDOUT,
            start_new_session=True,
        )
        log_f.close()
        self.lbl_st_svc.setText(f"已启动 → {pathlib.Path(log_path).name}")

    def _update_status(self) -> None:
        cur_mhz = 0.0
        max_mhz = 0.0
        try:
            cur_mhz = int(read_text("/sys/class/devfreq/3d00000.gpu/cur_freq", "0")) / 1e6
            max_mhz = int(read_text("/sys/class/devfreq/3d00000.gpu/max_freq", "0")) / 1e6
        except ValueError:
            pass
        gpu_t = 0.0
        bat_t = 0.0
        for zt, tp in self._thermal_map:
            try:
                v = int(read_text(tp, "0")) / 1000.0
            except ValueError:
                continue
            if zt == "gpuss0-thermal":
                gpu_t = v
            elif "battery" in zt:
                bat_t = v
        cap = read_text("/sys/class/power_supply/bq27z561-0/capacity", "?")
        st = "CHG" if read_text("/sys/class/power_supply/xiaomi-mca-usb/online", "0") == "1" else "DSC"
        prism_s = "ON" if proc_running("prismd") else "OFF"
        hud_s = "ON" if proc_running("chroma-hud") else "OFF"
        if hud_s == "OFF":
            # Also detect python3 chroma_hud.py
            for p in glob.glob("/proc/[0-9]*/cmdline"):
                try:
                    raw = pathlib.Path(p).read_bytes()
                    if b"chroma_hud.py" in raw:
                        hud_s = "ON"
                        break
                except OSError:
                    pass
        self.lbl_st_gpu.setText(f"GPU: {cur_mhz:.0f}/{max_mhz:.0f}MHz  {gpu_t:.1f}°C")
        self.lbl_st_bat.setText(f"BAT: {cap}% {st}  {bat_t:.1f}°C")
        if "已启动" not in self.lbl_st_svc.text():
            self.lbl_st_svc.setText(f"prismd: {prism_s}  |  HUD: {hud_s}")


def main() -> int:
    signal.signal(signal.SIGINT, signal.SIG_DFL)
    app = QApplication(sys.argv)
    app.setStyleSheet(STYLE_QSS)
    win = ChromaGamingWindow()
    win.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
