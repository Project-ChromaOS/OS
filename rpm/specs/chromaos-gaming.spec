%global debug_package %{nil}

Name:           chromaos-gaming
Version:        1.2.0
Release:        1.chromaos%{?dist}
Summary:        Chroma Gaming control panel for PRISM K2 super-resolution, FG, and FEX
License:        GPL-3.0-or-later
URL:            https://github.com/Project-ChromaOS
BuildArch:      noarch

Requires:       python3
Requires:       python3-pyqt6

%description
Per-game launcher and PRISM K2-Flash / K2 Pro 600K neural super-resolution,
frame generation, NPU enhancement, FEX optimization, and Chroma HUD control
panel for ChromaOS.

%install
rm -rf %{buildroot}
install -D -m 0755 %{_sourcedir}/chroma-gaming %{buildroot}%{_bindir}/chroma-gaming
install -D -m 0755 %{_sourcedir}/chroma_gaming.py %{buildroot}%{_datadir}/chromaos/chroma-gaming/chroma_gaming.py
install -D -m 0644 %{_sourcedir}/chromaos-gaming.desktop %{buildroot}%{_datadir}/applications/chromaos-gaming.desktop

%files
%{_bindir}/chroma-gaming
%dir %{_datadir}/chromaos
%dir %{_datadir}/chromaos/chroma-gaming
%{_datadir}/chromaos/chroma-gaming/chroma_gaming.py
%{_datadir}/applications/chromaos-gaming.desktop

%changelog
* Sun Dec 27 2026 ChromaOS Team <dev@code002.xyz> - 1.2.0-1.chromaos
- Package Chroma Gaming panel with PRISM K2-Flash (PRSN v7) and K2 Pro 600K (PRSN v6) selectors
- Add PRISM_NN_RES resolution control and one-click K2-Flash / K2 Pro 1280p 2x presets
- Fix Cyberpunk2077.e stop handling and remove obsolete K1 test warning text
