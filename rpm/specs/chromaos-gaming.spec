%global debug_package %{nil}

Name:           chromaos-gaming
Version:        1.4.2
Release:        1.chromaos%{?dist}
Summary:        Chroma Gaming control panel for PRISM K2.5 Temporal-SR, PRISM-FG K2 neural 2x/3x/4x FG, Track B FSR3 hijack, and FEX
License:        GPL-3.0-or-later
URL:            https://github.com/Project-ChromaOS
BuildArch:      noarch

Requires:       python3
Requires:       python3-pyqt6
Recommends:     chromaos-prism >= 2.1.0
Recommends:     chromaos-prism-ffx >= 1.1.0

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
* Tue Dec 29 2026 ChromaOS Team <dev@code002.xyz> - 1.4.2-1.chromaos
- Update PRISM-FG K2 grid selector defaults to match ChromaVK 27.0.6 fast
  256x160 (2x) / 224x144 (3x/4x) default and add 384x256 / 224x144 presets

* Mon Dec 28 2026 ChromaOS Team <dev@code002.xyz> - 1.4.1-1.chromaos
- Isolate PRISM / VKD3D / FEX environment variables to the child game after
  gamescope `-- env ...` so gamescope itself never runs double-PRISM on the
  3200x2136 compositor swapchain

* Mon Dec 28 2026 ChromaOS Team <dev@code002.xyz> - 1.4.0-1.chromaos
- Add PRISM K2.5 Temporal-SR (PRSN v8, 12ch 2x2 HR-subpixel history) as top
  default SR model and filter prism_fg_*.bin out of the SR model selector
- Add PRISM-FG K2 (PRFG v1) neural 2x/3x/4x frame generation toggle
  (PRISM_NN_FG=1/0) and grid resolution selector (PRISM_FG_RES: Auto 384x256,
  288x192, 480x320, 256x160)
- Add one-click K2.5 Temporal-SR + Neural 3x / 2x 1280p flagship presets

* Sun Dec 27 2026 ChromaOS Team <dev@code002.xyz> - 1.3.1-1.chromaos
- Explicitly pass VKD3D_CONFIG=nodxr when DXR 1.2 toggle is unchecked so
  vkd3d-proton does not auto-enable DXR on Adreno 830 and crash UE4/DX12
  RTX games such as Bright Memory on startup

* Sun Dec 27 2026 ChromaOS Team <dev@code002.xyz> - 1.3.0-1.chromaos
- Add one-click PRISM Track B FSR 3 hijack toggle (auto-detects games with
  amd_fidelityfx_framegeneration_dx12.dll, backs up .orig, injects/restores
  chromaos-prism-ffx shim automatically on launch)
- Add Recommends: chromaos-prism-ffx >= 1.0.0 and chromaos-prism >= 2.0.0
- Add K2-Flash 1280p 3x MFG preset and 576x384 NN SR resolution option
- Include FEX_MULTIBLOCK=1, FEX_X87REDUCEDPRECISION=1, FEX_VECTORTSOENABLED=0,
  and FEX_MEMCPYSETTSOENABLED=0 in EVMD fast-CPU profile

* Sun Dec 27 2026 ChromaOS Team <dev@code002.xyz> - 1.2.0-1.chromaos
- Package Chroma Gaming panel with PRISM K2-Flash (PRSN v7) and K2 Pro 600K (PRSN v6) selectors
- Add PRISM_NN_RES resolution control and one-click K2-Flash / K2 Pro 1280p 2x presets
- Fix Cyberpunk2077.e stop handling and remove obsolete K1 test warning text
