%global debug_package %{nil}
%global __brp_strip %{nil}
%global __brp_check_rpaths %{nil}

Name:           chromaos-prism
Version:        2.1.0
Release:        1.chromaos%{?dist}
Summary:        PRISM Hexagon V79 NPU daemon and PRISM K2.5 Temporal-SR + PRISM-FG K2 neural weights
License:        GPL-3.0-or-later
URL:            https://github.com/Project-ChromaOS/Prism
ExclusiveArch:  aarch64
AutoReqProv:    no

Requires:       systemd
Recommends:     chromaos-gaming >= 1.2.0

%description
Async Hexagon V79 4T HVX 128B CDSP daemon (prismd), GPL-3.0 PRISM K2-Temporal
SR (PRSN v8, 368K FP16, 12ch lossless 2x2 HR-subpixel temporal history),
PRISM-FG K2 (PRFG v1, 231K FP16, Route F3 dual-mode 2x/3x/4x neural multi-frame
generation), plus PRISM K2-Flash (PRSN v7), K2 Pro 600K (PRSN v6), and K1 Flash
(PRSN v5) weights for VK_CHROMA_prism, and persistent msm GPU hangcheck tuning.

%install
rm -rf %{buildroot}
install -D -m 0755 %{_sourcedir}/prismd %{buildroot}%{_bindir}/prismd
install -D -m 0755 %{_sourcedir}/libprism_npu_skel.so %{buildroot}%{_libdir}/chromaos-prism/libprism_npu_skel.so
install -d %{buildroot}%{_datadir}/chromaos/prism
install -m 0644 %{_sourcedir}/prism_k2_temporal_sr_fp16.bin %{buildroot}%{_datadir}/chromaos/prism/prism_k2_temporal_sr_fp16.bin
install -m 0644 %{_sourcedir}/prism_fg_k2_fp16.bin %{buildroot}%{_datadir}/chromaos/prism/prism_fg_k2_fp16.bin
install -m 0644 %{_sourcedir}/prism_k2_flash_fp16.bin %{buildroot}%{_datadir}/chromaos/prism/prism_k2_flash_fp16.bin
install -m 0644 %{_sourcedir}/prism_k2_pro_600k_fp16.bin %{buildroot}%{_datadir}/chromaos/prism/prism_k2_pro_600k_fp16.bin
install -m 0644 %{_sourcedir}/prism_k1_flash_fp16.bin %{buildroot}%{_datadir}/chromaos/prism/prism_k1_flash_fp16.bin
install -D -m 0644 %{_sourcedir}/chromaos-gpu-hangcheck.service %{buildroot}%{_unitdir}/chromaos-gpu-hangcheck.service
install -D -m 0644 %{_sourcedir}/README.md %{buildroot}%{_docdir}/chromaos-prism/README.md

%post
systemctl daemon-reload >/dev/null 2>&1 || :
systemctl enable --now chromaos-gpu-hangcheck.service >/dev/null 2>&1 || :

%files
%{_bindir}/prismd
%dir %{_libdir}/chromaos-prism
%{_libdir}/chromaos-prism/libprism_npu_skel.so
%dir %{_datadir}/chromaos
%dir %{_datadir}/chromaos/prism
%{_datadir}/chromaos/prism/prism_k2_temporal_sr_fp16.bin
%{_datadir}/chromaos/prism/prism_fg_k2_fp16.bin
%{_datadir}/chromaos/prism/prism_k2_flash_fp16.bin
%{_datadir}/chromaos/prism/prism_k2_pro_600k_fp16.bin
%{_datadir}/chromaos/prism/prism_k1_flash_fp16.bin
%{_unitdir}/chromaos-gpu-hangcheck.service
%doc %{_docdir}/chromaos-prism/README.md

%changelog
* Mon Dec 28 2026 ChromaOS Team <dev@code002.xyz> - 2.1.0-1.chromaos
- Ship PRISM K2-Temporal SR (PRSN v8, 368K, 0.70 MB FP16, 12ch 2x2 HR-subpixel temporal SR) as default
- Ship PRISM-FG K2 (PRFG v1, 231K, 0.44 MB FP16, Route F3 dual-mode 2x/3x/4x neural MFG)
- Retain PRISM K2-Flash (PRSN v7), K2 Pro 600K (PRSN v6), and K1 Flash (PRSN v5) for instant A/B override

* Sun Dec 27 2026 ChromaOS Team <dev@code002.xyz> - 2.0.0-1.chromaos
- Ship PRISM K2-Flash (PRSN v7, 367K, 0.70 MB FP16, True 2x2 Sub-Pixel HR) as default
- Ship PRISM K2 Pro 600K (PRSN v6, 593K, 1.13 MB FP16, flagship quality)
- Keep PRISM K1 Flash (PRSN v5) for legacy comparison
- Add chromaos-gpu-hangcheck.service (raises msm hangcheck_period_ms from 250ms to 2000ms)
