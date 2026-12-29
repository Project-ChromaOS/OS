%global debug_package %{nil}
%global __os_install_post %{nil}

Name:           chromaos-prism-ffx
Version:        1.1.0
Release:        1.chromaos%{?dist}
Summary:        FidelityFX Frame Generation DX12 shim for ChromaVK PRISM Track B
License:        GPL-3.0-or-later AND MIT
URL:            https://github.com/Project-ChromaOS/OS
BuildArch:      noarch

Source0:        amd_fidelityfx_framegeneration_dx12.dll
Source1:        chromaos-prism-ffx
Source2:        prism_ffx_fg.cpp
Source3:        prism_ffx_fg.def
Source4:        Makefile

Requires:       bash

%description
Installs a lightweight x86_64 Windows DX12 shim replacing
amd_fidelityfx_framegeneration_dx12.dll in Wine/Proton games. Captures real
engine motion vectors, hardware depth (including reverse-Z), and HUD-less
color buffers via the ChromaVK PRISM Track B zero-copy sentinel tag protocol,
bypassing AMD's async-compute queue hangs on Adreno 830.

Use 'chromaos-prism-ffx install <game_bin_x64_dir>' to enable (with automatic
.orig backup) and 'chromaos-prism-ffx restore <game_bin_x64_dir>' to revert.

%prep
# Prebuilt cross-compiled PE DLL and sources are installed directly

%build
# Cross-compiled from Source2/Source3 via Makefile (x86_64-w64-mingw32-g++)

%install
install -D -m 0644 %{SOURCE0} %{buildroot}%{_datadir}/chromaos/prism-ffx/amd_fidelityfx_framegeneration_dx12.dll
install -D -m 0755 %{SOURCE1} %{buildroot}%{_bindir}/chromaos-prism-ffx
install -D -m 0644 %{SOURCE2} %{buildroot}%{_datadir}/chromaos/prism-ffx/src/prism_ffx_fg.cpp
install -D -m 0644 %{SOURCE3} %{buildroot}%{_datadir}/chromaos/prism-ffx/src/prism_ffx_fg.def
install -D -m 0644 %{SOURCE4} %{buildroot}%{_datadir}/chromaos/prism-ffx/src/Makefile

%files
%{_bindir}/chromaos-prism-ffx
%{_datadir}/chromaos/prism-ffx/amd_fidelityfx_framegeneration_dx12.dll
%{_datadir}/chromaos/prism-ffx/src/prism_ffx_fg.cpp
%{_datadir}/chromaos/prism-ffx/src/prism_ffx_fg.def
%{_datadir}/chromaos/prism-ffx/src/Makefile

%changelog
* Tue Dec 29 2026 ChromaOS Team <dev@code002.xyz> - 1.1.0-1.chromaos
- Tag FFX registered independent Alpha UI overlay resource (FFX_CONFIG_FGSC_REG_UI_DX12)
  onto ChromaVK PRISM Track B sentinel slot 3 for zero-halo native UI compositing
- Log zero-reset DRS renderSize transitions when PRISM_FFX_LOG=1

* Sat Dec 26 2026 ChromaOS Team <dev@code002.xyz> - 1.0.0-1.chromaos
- Initial release: FidelityFX FG DX12 shim for ChromaVK PRISM Track B
- Passes true engine motion vectors, inverted depth, and HUD-less color via
  2041x1 zero-copy sentinel tag hook (zero Wine/Proton/vkd3d-proton patches)
- Includes chromaos-prism-ffx install/restore/status CLI helper
