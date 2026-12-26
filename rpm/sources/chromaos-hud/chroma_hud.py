#!/usr/bin/env python3
import argparse
import ctypes
import glob
import os
import re
import signal
import sys
import time
from collections import deque

# Must be set before QApplication is created so QtWayland picks wlr-layer-shell.
os.environ.setdefault("QT_QPA_PLATFORM", "wayland")
os.environ.setdefault("QT_WAYLAND_SHELL_INTEGRATION", "layer-shell")

from PyQt6 import sip
from PyQt6.QtCore import QPointF, Qt, QTimer
from PyQt6.QtGui import (
    QColor,
    QFont,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPen,
)
from PyQt6.QtWidgets import QApplication, QWidget

# LayerShellQt::Window enums (matching zwlr_layer_shell_v1 / KDE LayerShellQt 6)
ANCHOR_NONE = 0
ANCHOR_TOP = 1
ANCHOR_BOTTOM = 2
ANCHOR_LEFT = 4
ANCHOR_RIGHT = 8
LAYER_OVERLAY = 3
KBD_NONE = 0

PRISM_RE = re.compile(
    r"frame=(\d+)\s+gen=(\d+)\s+(\d+x\d+)->(\d+x\d+)\s+fg=(\d+)x"
)


def configure_layer_shell(widget: QWidget, corner: str, margin: int) -> bool:
    """Pin widget to LayerOverlay above fullscreen gamescope via LayerShellQt."""
    try:
        lib = ctypes.CDLL("libLayerShellQtInterface.so.6")
        lib._ZN12LayerShellQt6Window3getEP7QWindow.restype = ctypes.c_void_p
        lib._ZN12LayerShellQt6Window3getEP7QWindow.argtypes = [ctypes.c_void_p]
        lib._ZN12LayerShellQt6Window8setLayerENS0_5LayerE.argtypes = [
            ctypes.c_void_p,
            ctypes.c_int,
        ]
        lib._ZN12LayerShellQt6Window10setAnchorsE6QFlagsINS0_6AnchorEE.argtypes = [
            ctypes.c_void_p,
            ctypes.c_int,
        ]
        lib._ZN12LayerShellQt6Window10setMarginsERK8QMargins.argtypes = [
            ctypes.c_void_p,
            ctypes.c_void_p,
        ]
        lib._ZN12LayerShellQt6Window16setExclusiveZoneEi.argtypes = [
            ctypes.c_void_p,
            ctypes.c_int,
        ]
        lib._ZN12LayerShellQt6Window24setKeyboardInteractivityENS0_21KeyboardInteractivityE.argtypes = [
            ctypes.c_void_p,
            ctypes.c_int,
        ]

        qwin = widget.windowHandle()
        if qwin is None:
            widget.create()
            qwin = widget.windowHandle()
        if qwin is None:
            return False

        ptr = sip.unwrapinstance(qwin)
        lw = lib._ZN12LayerShellQt6Window3getEP7QWindow(ctypes.c_void_p(ptr))
        if not lw:
            return False

        anchor_map = {
            "top-left": ANCHOR_TOP | ANCHOR_LEFT,
            "top-right": ANCHOR_TOP | ANCHOR_RIGHT,
            "bottom-left": ANCHOR_BOTTOM | ANCHOR_LEFT,
            "bottom-right": ANCHOR_BOTTOM | ANCHOR_RIGHT,
        }
        anchors = anchor_map.get(corner, ANCHOR_TOP | ANCHOR_LEFT)
        margins = (ctypes.c_int * 4)(margin, margin, margin, margin)

        lib._ZN12LayerShellQt6Window8setLayerENS0_5LayerE(lw, LAYER_OVERLAY)
        lib._ZN12LayerShellQt6Window10setAnchorsE6QFlagsINS0_6AnchorEE(lw, anchors)
        lib._ZN12LayerShellQt6Window10setMarginsERK8QMargins(lw, ctypes.byref(margins))
        lib._ZN12LayerShellQt6Window16setExclusiveZoneEi(lw, -1)
        lib._ZN12LayerShellQt6Window24setKeyboardInteractivityENS0_21KeyboardInteractivityE(
            lw, KBD_NONE
        )
        return True
    except Exception as exc:
        print(f"[chroma-hud] LayerShellQt fallback: {exc}", file=sys.stderr, flush=True)
        return False


def read_text(path: str, default: str = "") -> str:
    try:
        with open(path, "r", encoding="utf-8") as f:
            return f.read().strip()
    except OSError:
        return default


def read_int(path: str, default: int = 0) -> int:
    s = read_text(path, "")
    try:
        return int(s)
    except ValueError:
        return default


class TelemetryCollector:
    def __init__(self, forced_log: str | None = None):
        self.forced_log = forced_log
        self.log_path: str | None = None
        self.log_offset = 0
        self.log_scan_ts = 0.0
        self.prism_obs: deque[tuple[float, int, int]] = deque(maxlen=40)
        self.last_frame = -1
        self.last_gen = -1
        self.last_prism_ts = 0.0
        self.src_res = ""
        self.dst_res = ""
        self.fg_mult = 1

        self.prev_cpu_total = 0
        self.prev_cpu_idle = 0
        self.prev_proc_ticks = 0
        self.prev_proc_ts = 0.0
        self.prev_proc_pid = 0
        self.prev_gpu_ns = -1
        self.prev_gpu_ts = 0.0
        self.prev_gpu_pid = 0
        self.clk_tck = os.sysconf("SC_CLK_TCK")

        self.hist_out_fps: deque[float] = deque(maxlen=60)
        self.hist_real_fps: deque[float] = deque(maxlen=60)

        self.thermal_map: list[tuple[str, str]] = []
        self._init_thermal_zones()

    def _init_thermal_zones(self) -> None:
        self.thermal_map.clear()
        for tpath in sorted(glob.glob("/sys/class/thermal/thermal_zone*/type")):
            ztype = read_text(tpath)
            temp_path = os.path.join(os.path.dirname(tpath), "temp")
            if ztype and os.path.exists(temp_path):
                self.thermal_map.append((ztype, temp_path))

    def _find_gamethread_pid(self) -> int:
        best_pid = 0
        for p in glob.glob("/proc/[0-9]*/comm"):
            name = read_text(p)
            if name == "GameThread":
                try:
                    best_pid = int(p.split("/")[2])
                    break
                except (IndexError, ValueError):
                    pass
        return best_pid

    def _pick_log(self, now: float) -> str | None:
        if self.forced_log:
            return self.forced_log if os.path.exists(self.forced_log) else None
        if self.log_path and os.path.exists(self.log_path) and (now - self.log_scan_ts) < 2.5:
            return self.log_path
        self.log_scan_ts = now
        candidates = (
            glob.glob("/tmp/cp2077_*.log")
            + glob.glob("/tmp/dxr12*.log")
            + glob.glob("/tmp/prism*.log")
        )
        candidates = [c for c in candidates if os.path.isfile(c)]
        if not candidates:
            return None
        candidates.sort(key=lambda p: os.path.getmtime(p), reverse=True)
        for path in candidates[:4]:
            try:
                sz = os.path.getsize(path)
                with open(path, "rb") as f:
                    if sz > 16384:
                        f.seek(sz - 16384)
                    tail = f.read().decode("utf-8", errors="ignore")
                if "ChromaVK PRISM" in tail:
                    return path
            except OSError:
                continue
        return None

    def _poll_prism(self, now: float) -> tuple[float, float, float, bool]:
        path = self._pick_log(now)
        if not path:
            self.log_path = None
            return 0.0, 0.0, 0.0, False

        if path != self.log_path:
            self.log_path = path
            self.log_offset = 0
            self.prism_obs.clear()
            self.last_frame = -1
            self.last_gen = -1
            try:
                sz = os.path.getsize(path)
                # Seek near the end so startup only parses recent samples.
                self.log_offset = max(0, sz - 32768)
            except OSError:
                return 0.0, 0.0, 0.0, False

        try:
            sz = os.path.getsize(path)
            if sz < self.log_offset:
                self.log_offset = 0
                self.prism_obs.clear()
                self.last_frame = -1
            if sz > self.log_offset:
                with open(path, "rb") as f:
                    f.seek(self.log_offset)
                    chunk = f.read()
                    self.log_offset = f.tell()
                text = chunk.decode("utf-8", errors="ignore")
                matches = list(PRISM_RE.finditer(text))
                if matches:
                    m = matches[-1]
                    frame = int(m.group(1))
                    gen = int(m.group(2))
                    self.src_res = m.group(3)
                    self.dst_res = m.group(4)
                    self.fg_mult = int(m.group(5))
                    if frame < self.last_frame:
                        self.prism_obs.clear()
                    if frame != self.last_frame or gen != self.last_gen:
                        self.prism_obs.append((now, frame, gen))
                        self.last_frame = frame
                        self.last_gen = gen
                        self.last_prism_ts = now
        except OSError:
            pass

        # Drop stale observations older than 12s
        while self.prism_obs and (now - self.prism_obs[0][0]) > 12.0:
            if len(self.prism_obs) <= 2:
                break
            self.prism_obs.popleft()

        active = len(self.prism_obs) >= 2 and (now - self.last_prism_ts) < 6.0
        if not active:
            return 0.0, 0.0, 0.0, False

        # Compute FPS over a smooth ~3-6s window from oldest useful anchor in last 5s
        anchor = self.prism_obs[0]
        for obs in self.prism_obs:
            if (self.prism_obs[-1][0] - obs[0]) <= 5.5:
                anchor = obs
                break
        latest = self.prism_obs[-1]
        dt = latest[0] - anchor[0]
        if dt < 0.2:
            return 0.0, 0.0, 0.0, False
        real_fps = max(0.0, (latest[1] - anchor[1]) / dt)
        gen_fps = max(0.0, (latest[2] - anchor[2]) / dt)
        return real_fps + gen_fps, real_fps, gen_fps, True

    def _poll_cpu_total(self) -> float:
        line = read_text("/proc/stat").splitlines()
        if not line:
            return 0.0
        parts = line[0].split()
        if len(parts) < 5 or parts[0] != "cpu":
            return 0.0
        vals = [int(v) for v in parts[1:]]
        idle = vals[3] + (vals[4] if len(vals) > 4 else 0)
        total = sum(vals)
        if self.prev_cpu_total == 0:
            self.prev_cpu_total = total
            self.prev_cpu_idle = idle
            return 0.0
        dtot = total - self.prev_cpu_total
        didle = idle - self.prev_cpu_idle
        self.prev_cpu_total = total
        self.prev_cpu_idle = idle
        if dtot <= 0:
            return 0.0
        return max(0.0, min(100.0, 100.0 * (dtot - didle) / dtot))

    def _poll_proc_cpu(self, pid: int, now: float) -> float:
        if pid <= 0:
            self.prev_proc_pid = 0
            return 0.0
        stat = read_text(f"/proc/{pid}/stat")
        if not stat:
            return 0.0
        rparen = stat.rfind(")")
        if rparen < 0:
            return 0.0
        fields = stat[rparen + 2 :].split()
        if len(fields) < 13:
            return 0.0
        ticks = int(fields[11]) + int(fields[12])
        if pid != self.prev_proc_pid or self.prev_proc_ts == 0.0:
            self.prev_proc_pid = pid
            self.prev_proc_ticks = ticks
            self.prev_proc_ts = now
            return 0.0
        dt = now - self.prev_proc_ts
        dticks = ticks - self.prev_proc_ticks
        self.prev_proc_ticks = ticks
        self.prev_proc_ts = now
        if dt <= 0.05 or dticks < 0:
            return 0.0
        return 100.0 * (dticks / self.clk_tck) / dt

    def _poll_gpu_fdinfo(self, pid: int, now: float) -> tuple[float | None, float]:
        if pid <= 0:
            self.prev_gpu_pid = 0
            self.prev_gpu_ns = -1
            return None, 0.0
        seen: set[str] = set()
        tot_ns = 0
        tot_mem_kib = 0
        for p in glob.glob(f"/proc/{pid}/fdinfo/*"):
            try:
                txt = read_text(p)
            except OSError:
                continue
            if "drm-driver:\tmsm" not in txt:
                continue
            kv: dict[str, str] = {}
            for line in txt.splitlines():
                if ":\t" in line:
                    k, v = line.split(":\t", 1)
                    kv[k] = v
            cid = kv.get("drm-client-id")
            if not cid or cid in seen:
                continue
            seen.add(cid)
            ns_tok = kv.get("drm-engine-gpu", "0").split()
            mem_tok = kv.get("drm-total-memory", "0").split()
            try:
                tot_ns += int(ns_tok[0])
            except ValueError:
                pass
            try:
                tot_mem_kib += int(mem_tok[0])
            except ValueError:
                pass

        mem_gb = tot_mem_kib / (1024.0 * 1024.0)
        if pid != self.prev_gpu_pid or self.prev_gpu_ns < 0:
            self.prev_gpu_pid = pid
            self.prev_gpu_ns = tot_ns
            self.prev_gpu_ts = now
            return None, mem_gb
        dt_ns = (now - self.prev_gpu_ts) * 1e9
        dns = tot_ns - self.prev_gpu_ns
        self.prev_gpu_ns = tot_ns
        self.prev_gpu_ts = now
        if dt_ns <= 1e7 or dns < 0:
            return None, mem_gb
        util = max(0.0, min(100.0, 100.0 * dns / dt_ns))
        return util, mem_gb

    def _poll_temps(self) -> tuple[float, float, float]:
        gpu_max = 0.0
        cpu_max = 0.0
        bat_max = 0.0
        for ztype, tpath in self.thermal_map:
            raw = read_int(tpath, -1)
            if raw < 0:
                continue
            c = raw / 1000.0
            if ztype.startswith("gpuss"):
                if c > gpu_max:
                    gpu_max = c
            elif ztype.startswith("cpu-") or ztype.startswith("cpuss"):
                if c > cpu_max:
                    cpu_max = c
            elif "battery" in ztype:
                if c > bat_max:
                    bat_max = c
        return gpu_max, cpu_max, bat_max

    def _poll_ram(self) -> tuple[float, float]:
        total_kb = 0
        avail_kb = 0
        for line in read_text("/proc/meminfo").splitlines():
            if line.startswith("MemTotal:"):
                total_kb = int(line.split()[1])
            elif line.startswith("MemAvailable:"):
                avail_kb = int(line.split()[1])
        used_gb = max(0.0, (total_kb - avail_kb) / (1024.0 * 1024.0))
        total_gb = total_kb / (1024.0 * 1024.0)
        return used_gb, total_gb

    def _poll_battery(self) -> tuple[float, int, str, bool]:
        watts = 0.0
        caps: list[int] = []
        status = "UNK"
        for d in sorted(glob.glob("/sys/class/power_supply/bq27z561-*")):
            v_uv = read_int(os.path.join(d, "voltage_now"), 0)
            i_ua = read_int(os.path.join(d, "current_now"), 0)
            watts += (v_uv * i_ua) / 1e12
            cap = read_int(os.path.join(d, "capacity"), -1)
            if cap >= 0:
                caps.append(cap)
            st = read_text(os.path.join(d, "status"))
            if st:
                status = st
        usb_on = read_int("/sys/class/power_supply/xiaomi-mca-usb/online", 0) == 1
        avg_cap = round(sum(caps) / len(caps)) if caps else 0
        return watts, avg_cap, status, usb_on

    def sample(self) -> dict:
        now = time.monotonic()
        pid = self._find_gamethread_pid()
        out_fps, real_fps, gen_fps, prism_ok = self._poll_prism(now)
        if not prism_ok and pid <= 0:
            self.src_res = ""
            self.dst_res = ""
        gpu_util, gpu_mem_gb = self._poll_gpu_fdinfo(pid, now)
        gpu_mhz = read_int("/sys/class/devfreq/3d00000.gpu/cur_freq", 0) / 1e6
        gpu_max_mhz = read_int("/sys/class/devfreq/3d00000.gpu/max_freq", 0) / 1e6
        cpu_total = self._poll_cpu_total()
        proc_cpu = self._poll_proc_cpu(pid, now)
        gpu_temp, cpu_temp, bat_temp = self._poll_temps()
        ram_used, ram_total = self._poll_ram()
        bat_w, bat_pct, bat_status, usb_on = self._poll_battery()

        self.hist_out_fps.append(out_fps if prism_ok else 0.0)
        self.hist_real_fps.append(real_fps if prism_ok else 0.0)

        return {
            "pid": pid,
            "prism_ok": prism_ok,
            "out_fps": out_fps,
            "real_fps": real_fps,
            "gen_fps": gen_fps,
            "src_res": self.src_res,
            "dst_res": self.dst_res,
            "fg_mult": self.fg_mult,
            "gpu_util": gpu_util,
            "gpu_mhz": gpu_mhz,
            "gpu_max_mhz": gpu_max_mhz,
            "gpu_mem_gb": gpu_mem_gb,
            "gpu_temp": gpu_temp,
            "cpu_total": cpu_total,
            "proc_cpu": proc_cpu,
            "cpu_temp": cpu_temp,
            "ram_used": ram_used,
            "ram_total": ram_total,
            "bat_w": bat_w,
            "bat_pct": bat_pct,
            "bat_temp": bat_temp,
            "bat_status": bat_status,
            "usb_on": usb_on,
        }


class ChromaHudWidget(QWidget):
    def __init__(self, collector: TelemetryCollector, scale: float = 1.0, interval_ms: int = 750):
        super().__init__()
        self.col = collector
        self.s = scale
        self.data: dict = {}

        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating, True)
        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.WindowTransparentForInput
            | Qt.WindowType.WindowDoesNotAcceptFocus
            | Qt.WindowType.Tool
        )
        self.setFixedSize(int(348 * self.s), int(236 * self.s))

        self.timer = QTimer(self)
        self.timer.timeout.connect(self._tick)
        self.timer.start(interval_ms)
        self._tick()

    def _font(self, size: float, weight: QFont.Weight = QFont.Weight.DemiBold) -> QFont:
        f = QFont("Noto Sans Mono")
        f.setStyleHint(QFont.StyleHint.Monospace)
        f.setPixelSize(max(8, int(size * self.s)))
        f.setWeight(weight)
        return f

    def _tick(self) -> None:
        self.data = self.col.sample()
        self.update()

    def paintEvent(self, _event) -> None:
        d = self.data
        if not d:
            return
        s = self.s
        w, h = self.width(), self.height()

        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        p.setRenderHint(QPainter.RenderHint.TextAntialiasing, True)

        # Panel backdrop
        panel = QPainterPath()
        panel.addRoundedRect(0.5, 0.5, w - 1, h - 1, 9 * s, 9 * s)
        bg = QLinearGradient(0, 0, 0, h)
        bg.setColorAt(0.0, QColor(12, 15, 22, 206))
        bg.setColorAt(1.0, QColor(8, 10, 14, 194))
        p.fillPath(panel, bg)

        hot_alert = d["bat_temp"] >= 55.0 or d["gpu_temp"] >= 95.0
        border_col = QColor(255, 68, 32, 155) if hot_alert else QColor(255, 140, 42, 105)
        p.setPen(QPen(border_col, max(1.0, 1.1 * s)))
        p.drawPath(panel)

        # Left accent bar (Afterburner orange)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(255, 140, 42, 235))
        p.drawRoundedRect(int(1 * s), int(12 * s), int(3 * s), int(h - 24 * s), 1.5 * s, 1.5 * s)

        pad_x = int(14 * s)
        right_x = w - int(12 * s)

        # Header
        p.setFont(self._font(10.5, QFont.Weight.Bold))
        p.setPen(QColor(255, 158, 68))
        p.drawText(pad_x, int(19 * s), "CHROMA HUD")

        if d["prism_ok"]:
            badge = f"{d['dst_res']} · FG {d['fg_mult']}×"
            badge_col = QColor(118, 255, 110)
        elif d["pid"] > 0:
            badge = "GAME RUNNING"
            badge_col = QColor(255, 213, 79)
        else:
            badge = "IDLE"
            badge_col = QColor(150, 162, 178)
        p.setFont(self._font(9.5, QFont.Weight.Bold))
        p.setPen(badge_col)
        p.drawText(pad_x, int(7 * s), right_x - pad_x, int(16 * s),
                   Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter, badge)

        # Divider
        p.setPen(QPen(QColor(255, 255, 255, 28), 1.0))
        p.drawLine(pad_x, int(25 * s), right_x, int(25 * s))

        # Hero FPS row
        if d["prism_ok"]:
            fps_txt = f"{d['out_fps']:4.1f}"
            fps_col = QColor(124, 255, 88) if d["out_fps"] >= 50 else (
                QColor(255, 214, 64) if d["out_fps"] >= 30 else QColor(255, 92, 64)
            )
        else:
            fps_txt = "  --"
            fps_col = QColor(135, 145, 160)

        p.setFont(self._font(32, QFont.Weight.Bold))
        p.setPen(fps_col)
        p.drawText(pad_x, int(60 * s), fps_txt)

        p.setFont(self._font(10.5, QFont.Weight.Bold))
        p.setPen(QColor(175, 190, 208))
        p.drawText(int(100 * s), int(59 * s), "FPS")

        # Right side REAL + GEN breakdown
        p.setFont(self._font(10.5, QFont.Weight.Bold))
        if d["prism_ok"]:
            real_s = f"REAL  {d['real_fps']:4.1f}"
            gen_s = f"FG    {d['gen_fps']:4.1f}"
        else:
            real_s = "REAL    --"
            gen_s = "FG      --"
        p.setPen(QColor(255, 166, 77))
        p.drawText(int(166 * s), int(32 * s), right_x - int(166 * s), int(16 * s),
                   Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter, real_s)
        p.setPen(QColor(79, 216, 255))
        p.drawText(int(166 * s), int(49 * s), right_x - int(166 * s), int(16 * s),
                   Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter, gen_s)

        # Sparkline graph
        gx, gy = pad_x, int(71 * s)
        gw, gh = right_x - pad_x, int(60 * s)
        p.setPen(QPen(QColor(255, 255, 255, 30), 1.0))
        p.setBrush(QColor(4, 6, 10, 175))
        p.drawRoundedRect(gx, gy, gw, gh, 4 * s, 4 * s)

        peak = max(60.0, max(self.col.hist_out_fps, default=60.0))
        y_max = 90.0 if peak <= 88.0 else (120.0 if peak <= 118.0 else peak * 1.15)
        grid_pen = QPen(QColor(255, 255, 255, 24), 1.0, Qt.PenStyle.DashLine)
        p.setFont(self._font(8.0, QFont.Weight.Normal))
        for mark in (30.0, 60.0, 90.0):
            if mark >= y_max:
                continue
            yy = gy + gh - (mark / y_max) * (gh - 4 * s) - 2 * s
            p.setPen(grid_pen)
            p.drawLine(gx + 2, int(yy), gx + gw - 2, int(yy))
            p.setPen(QColor(140, 152, 168, 150))
            p.drawText(gx + int(4 * s), int(yy - 2 * s), f"{int(mark)}")

        def draw_series(vals: deque[float], color: QColor, fill_alpha: int = 0) -> None:
            pts = list(vals)
            if len(pts) < 2:
                return
            path = QPainterPath()
            n = vals.maxlen or len(pts)
            x0 = gx + (n - len(pts)) / max(1, n - 1) * (gw - 2) + 1
            dx = (gw - 2) / max(1, n - 1)
            for i, v in enumerate(pts):
                px = x0 + i * dx
                py = gy + gh - min(1.0, max(0.0, v / y_max)) * (gh - 6 * s) - 3 * s
                if i == 0:
                    path.moveTo(px, py)
                else:
                    path.lineTo(px, py)
            if fill_alpha > 0:
                fill_path = QPainterPath(path)
                last_x = x0 + (len(pts) - 1) * dx
                fill_path.lineTo(last_x, gy + gh - 1)
                fill_path.lineTo(x0, gy + gh - 1)
                fill_path.closeSubpath()
                fc = QColor(color)
                fc.setAlpha(fill_alpha)
                p.fillPath(fill_path, fc)
            p.setPen(QPen(color, max(1.2, 1.6 * s)))
            p.drawPath(path)

        draw_series(self.col.hist_out_fps, QColor(124, 255, 88), fill_alpha=36)
        draw_series(self.col.hist_real_fps, QColor(255, 140, 42), fill_alpha=0)

        # Telemetry rows
        def draw_row(y_top: float, label: str, label_col: QColor, segments: list[tuple[str, QColor]]) -> None:
            y = int(y_top * s)
            p.setFont(self._font(11.0, QFont.Weight.Bold))
            p.setPen(label_col)
            p.drawText(pad_x, y, label)
            x = pad_x + int(42 * s)
            p.setFont(self._font(10.8, QFont.Weight.DemiBold))
            fm = p.fontMetrics()
            for txt, col in segments:
                p.setPen(col)
                p.drawText(x, y, txt)
                x += fm.horizontalAdvance(txt)

        white = QColor(232, 238, 245)
        dim = QColor(162, 174, 190)
        red = QColor(255, 72, 48)
        amber = QColor(255, 213, 79)
        green = QColor(124, 255, 110)

        g_util = f"{d['gpu_util']:3.0f}%" if d["gpu_util"] is not None else " --%"
        g_temp_c = red if d["gpu_temp"] >= 92.0 else (amber if d["gpu_temp"] >= 80.0 else white)
        g_mem = f"  {d['gpu_mem_gb']:.1f}G" if d["gpu_mem_gb"] > 0.01 else ""
        draw_row(
            154,
            "GPU",
            QColor(255, 140, 42),
            [
                (f"{g_util}  ", white),
                (f"{d['gpu_mhz']:4.0f}MHz  ", white),
                (f"{d['gpu_temp']:4.1f}°C", g_temp_c),
                (g_mem, dim),
            ],
        )

        c_temp_c = red if d["cpu_temp"] >= 92.0 else (amber if d["cpu_temp"] >= 80.0 else white)
        gt_str = f"  GT {d['proc_cpu']:3.0f}%" if d["pid"] > 0 else ""
        draw_row(
            176,
            "CPU",
            QColor(79, 195, 247),
            [
                (f"{d['cpu_total']:3.0f}%  ", white),
                (f"{d['cpu_temp']:4.1f}°C", c_temp_c),
                (gt_str, dim),
            ],
        )

        draw_row(
            198,
            "RAM",
            QColor(179, 157, 219),
            [
                (f"{d['ram_used']:4.1f} / {d['ram_total']:.1f} GB", white),
            ],
        )

        b_temp_c = red if d["bat_temp"] >= 54.0 else (amber if d["bat_temp"] >= 46.0 else white)
        pwr_w = abs(d["bat_w"])
        sign_str = "CHG" if d["usb_on"] else "DSC"
        sign_col = green if d["usb_on"] else amber
        draw_row(
            220,
            "BAT",
            amber,
            [
                (f"{pwr_w:4.1f}W  ", white),
                (f"{d['bat_pct']:2d}%  ", white),
                (f"{d['bat_temp']:4.1f}°C  ", b_temp_c),
                (sign_str, sign_col),
            ],
        )


def main() -> int:
    parser = argparse.ArgumentParser(description="Chroma HUD (Afterburner-style Wayland overlay)")
    parser.add_argument("--corner", default="top-left", choices=["top-left", "top-right", "bottom-left", "bottom-right"])
    parser.add_argument("--margin", type=int, default=18)
    parser.add_argument("--scale", type=float, default=1.0)
    parser.add_argument("--interval", type=int, default=750)
    parser.add_argument("--log", default=None)
    args = parser.parse_args()

    signal.signal(signal.SIGINT, signal.SIG_DFL)
    signal.signal(signal.SIGTERM, signal.SIG_DFL)

    app = QApplication(sys.argv)
    collector = TelemetryCollector(forced_log=args.log)
    hud = ChromaHudWidget(collector, scale=args.scale, interval_ms=args.interval)
    hud.create()
    ok = configure_layer_shell(hud, args.corner, args.margin)
    print(f"[chroma-hud] started layer_shell={ok} corner={args.corner} scale={args.scale}", flush=True)
    hud.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
