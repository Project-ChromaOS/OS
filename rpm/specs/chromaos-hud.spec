Name:           chromaos-hud
Version:        1.1.1
Release:        1.chromaos%{?dist}
Summary:        Afterburner-style real-time Wayland FPS, frametime, 1%% low, and DDR overlay
License:        GPL-3.0-or-later
URL:            https://github.com/Project-ChromaOS/OS

Source0:        chroma_hud.py
Source1:        chroma-hud
Source2:        chromaos-hud.desktop
Source3:        chroma_hud_layer.c
Source4:        VkLayer_chroma_hud.json
Source5:        chromaos-ddr-stats
Source6:        chromaos-hud.sudoers

BuildRequires:  gcc
BuildRequires:  vulkan-headers
Requires:       python3
Requires:       python3-pyqt6
Requires:       qt6-qtwayland
Requires:       layer-shell-qt
Requires:       vulkan-loader
Requires:       sudo

%description
Lightweight always-on-top, click-through wlr-layer-shell HUD overlay inspired
by MSI Afterburner / RTSS for ChromaOS devices on Wayland (KWin).

Includes an implicit Vulkan frametime layer (VK_LAYER_CHROMA_hud) that emits
per-present timestamps over loopback UDP while the HUD is active, enabling live
FPS, frame time (ms), and 1% low FPS for any Vulkan game with or without PRISM.
Also displays PRISM FG breakdown when enabled, live LPDDR5X frequency via
qcom_stats/ddr_stats, GPU fdinfo utilization/frequency/memory/temperature,
CPU/GameThread, RAM, and dual-cell battery telemetry.

%prep
# Sources are compiled directly in %build

%build
gcc %{optflags} -std=gnu11 -Wall -Wextra -fPIC -shared \
    -o libVkLayer_chroma_hud.so %{SOURCE3} -lpthread

%install
install -D -m 0755 %{SOURCE0} %{buildroot}%{_datadir}/chromaos-hud/chroma_hud.py
install -D -m 0755 %{SOURCE1} %{buildroot}%{_bindir}/chroma-hud
install -D -m 0644 %{SOURCE2} %{buildroot}%{_datadir}/applications/chromaos-hud.desktop
install -D -m 0755 libVkLayer_chroma_hud.so %{buildroot}%{_libdir}/chromaos-hud/libVkLayer_chroma_hud.so
install -D -m 0644 %{SOURCE4} %{buildroot}%{_datadir}/vulkan/implicit_layer.d/VkLayer_chroma_hud.json
install -D -m 0755 %{SOURCE5} %{buildroot}%{_libexecdir}/chromaos/chromaos-ddr-stats
install -D -m 0440 %{SOURCE6} %{buildroot}%{_sysconfdir}/sudoers.d/chromaos-hud

%files
%{_datadir}/chromaos-hud/chroma_hud.py
%{_bindir}/chroma-hud
%{_datadir}/applications/chromaos-hud.desktop
%{_libdir}/chromaos-hud/libVkLayer_chroma_hud.so
%{_datadir}/vulkan/implicit_layer.d/VkLayer_chroma_hud.json
%{_libexecdir}/chromaos/chromaos-ddr-stats
%config(noreplace) %{_sysconfdir}/sudoers.d/chromaos-hud

%changelog
* Mon Dec 28 2026 ChromaOS Team <dev@code002.xyz> - 1.1.1-1.chromaos
- Also scan ~/.local/share/savagewind/savagewind.log for live ChromaVK PRISM
  telemetry so native games that redirect stderr still display real+FG FPS and
  PRISM upscale resolution instead of falling back to NATIVE

* Sat Dec 26 2026 ChromaOS Team <dev@code002.xyz> - 1.1.0-2.chromaos
- Fix PRISM log regex to handle skip= field emitted by Mesa -30+ so HUD displays FG output FPS and mode badge accurately

* Sat Dec 26 2026 ChromaOS Team <dev@code002.xyz> - 1.1.0-1.chromaos
- Add implicit Vulkan layer VK_LAYER_CHROMA_hud for PRISM-independent live FPS, frame time (ms), and 1% low FPS
- Add live LPDDR5X DDR frequency readout via fixed read-only helper chromaos-ddr-stats
- Fix sparkline Y-axis label overlap during loading FPS spikes

* Sat Dec 26 2026 ChromaOS Team <dev@code002.xyz> - 1.0.0-1.chromaos
- Initial release: Afterburner-style wlr-layer-shell Wayland overlay
