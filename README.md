# ChromaOS (Fedora 45 ARM64 Edition)

[![CI](https://github.com/Project-ChromaOS/OS/actions/workflows/ci.yml/badge.svg)](https://github.com/Project-ChromaOS/OS/actions/workflows/ci.yml)
[![License: GPL-3.0](https://img.shields.io/badge/License-GPL--3.0-blue.svg)](LICENSE)
![Base: Fedora 45](https://img.shields.io/badge/Base-Fedora%2045%20aarch64-51A2DA)

**ChromaOS 45** is an independent, true ARM64 Linux distribution built on **Fedora 45** (`dnf5` + RPM), utilizing Project ChromaOS's near-mainline `Linux 7.4` kernel, non-destructive `UEFI-ChromaOS` (`Mu-Silicium` + Visor) dual-boot, and modular hardware RPM packages for unlocked Android tablets and smartphones.

Part of [**Project ChromaOS**](https://github.com/Project-ChromaOS) · [**Website**](https://code002.xyz) · [**Porting Handbook**](https://github.com/Project-ChromaOS/docs)

## Highlights

- **Pure Open-Source Fedora 45 Base**: Bootstrapped directly from official Fedora 45 `aarch64` repositories with `dnf5` and standard `.rpm` packages (`dnf upgrade` ready).
- **Selectable Desktop Environments**: Supports **KDE Plasma 6 Wayland** (`DESKTOP=kde`, default), **GNOME Wayland** (`DESKTOP=gnome`), and **Denial Mobile** (`DESKTOP=denial-mobile`, Rust + Flutter touch shell), plus optional `PROFILE=gaming` (`vulkan-tools`, `mangohud`, `gamemode`, `gamescope`, `waydroid`, `fex-emu`).
- **Hardware Packaged as Standard RPMs**:
  - `chromaos-release` — OS branding (`/usr/lib/chromaos-release`), systemd presets, DNF integration
  - `kernel-chromaos` — `vmlinuz`, device tree `.dtb`, and modules
  - `chromaos-firmware-<board>` — board/WLAN/SoC firmware installed under `/usr/lib/firmware/updates`
  - `chromaos-device-<board>` — systemd hardware units (`piano-early-drm`, `piano-touchd`, `piano-irq-affinity`, `piano-perf-tune`, `piano-perfd`, `zikway-xbox-remap`), udev rules, and ALSA UCM2
  - `chromaos-desktop-config` — SDDM Wayland HiDPI (`scale=2`), Adreno UBWC defaults, `zram`, Wi-Fi powersave tuning, Firefox Wayland/VA-API + Flatpak defaults
  - `chromaos-vaapi-iris` — native Qualcomm Iris VA-API driver (`msm_drv_video.so`: H.264/HEVC/VP9 dec/enc + VPP)
  - `chromaos-libssc` & `chromaos-iio-sensor-proxy` — Qualcomm ADSP Sensor Core (`Service 400`) auto-rotate & ambient light integration
- **Universal Boot (`loopback` & `raw`)**:
  - **`loopback`**: Clean single-ext4 image (`chromaos-fedora.img` on `userdata`/`win_data`) alongside stock Android/HyperOS via Visor.
  - **`raw`**: Standalone GPT disk image (`ESP` + `chromaos-root`) ready for USB/NVMe/SD.

## Quick Build (Ubuntu 24.04 / WSL2)

Required companion repos alongside `OS/` (or managed via workspace): `device_xiaomi/` (board subdir `piano/`) and `firmware/`.

```bash
# List supported boards and editions
./build.sh --list-boards
./build.sh --list-editions

# 1. Validate board & assets
./build.sh BOARD=xiaomi-piano DESKTOP=kde TASK=validate

# 2. Build local ChromaOS RPMs + createrepo_c DNF repo
./build.sh BOARD=xiaomi-piano TASK=rpm

# 3. Bootstrap Fedora 45 aarch64 rootfs with KDE Plasma 6 (or DESKTOP=gnome / DESKTOP=denial-mobile)
sudo ./build.sh BOARD=xiaomi-piano DESKTOP=kde TASK=rootfs

# 4. Pack flashable Visor dual-boot release (or MODE=raw for GPT disk image)
sudo ./build.sh BOARD=xiaomi-piano DESKTOP=kde MODE=loopback --gzip TASK=image

# 5. Offline verification
sudo ./build.sh BOARD=xiaomi-piano DESKTOP=kde TASK=verify
```

Default login credentials in freshly built images (`boards/xiaomi-piano.yaml`):
- User: `chroma` (password: `chromaos`, `wheel` sudo enabled)
- Root: `root` (password: `chromaos`)

## Sponsors

Special thanks to [**Jtti**](https://www.jtti.cc) for generously sponsoring the Hong Kong cloud server infrastructure powering the official ChromaOS 45 DNF package repositories ([`repo.code002.xyz`](https://repo.code002.xyz)).

## Community

- **Website**: [https://code002.xyz](https://code002.xyz)
- **QQ Group (交流群)**: `1092274657`
