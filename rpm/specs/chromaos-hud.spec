Name:           chromaos-hud
Version:        1.0.0
Release:        1.chromaos%{?dist}
Summary:        Afterburner-style real-time Wayland FPS and thermal overlay for ChromaOS
License:        GPL-3.0-or-later
URL:            https://github.com/Project-ChromaOS/OS
BuildArch:      noarch

Source0:        chroma_hud.py
Source1:        chroma-hud
Source2:        chromaos-hud.desktop

Requires:       python3
Requires:       python3-pyqt6
Requires:       qt6-qtwayland
Requires:       layer-shell-qt

%description
Lightweight always-on-top, click-through wlr-layer-shell HUD overlay inspired
by MSI Afterburner / RTSS for ChromaOS devices on Wayland (KWin).

Displays live total output FPS alongside native rendered vs. PRISM 2x frame
generation breakdown (from ChromaVK PRISM logs), dual-series scrolling FPS
graph, Adreno GPU utilization/frequency/memory/temperature (via DRM fdinfo),
CPU and GameThread utilization/temperature, RAM usage, and dual-cell battery
wattage/percentage/temperature with thermal warning highlights.

%prep
# Sources are installed directly in %install

%build
# No build step required

%install
install -D -m 0755 %{SOURCE0} %{buildroot}%{_datadir}/chromaos-hud/chroma_hud.py
install -D -m 0755 %{SOURCE1} %{buildroot}%{_bindir}/chroma-hud
install -D -m 0644 %{SOURCE2} %{buildroot}%{_datadir}/applications/chromaos-hud.desktop

%files
%{_datadir}/chromaos-hud/chroma_hud.py
%{_bindir}/chroma-hud
%{_datadir}/applications/chromaos-hud.desktop

%changelog
* Sat Dec 26 2026 ChromaOS Team <dev@code002.xyz> - 1.0.0-1.chromaos
- Initial release: Afterburner-style wlr-layer-shell Wayland overlay
- Live total/REAL/FG FPS from ChromaVK PRISM logs with dual-line sparkline
- DRM fdinfo GPU utilization and memory, CPU/GameThread, RAM, and dual-cell battery telemetry
- Click-through LayerOverlay positioning with automatic thermal alert highlighting
