%global debug_package %{nil}

Name:           chromaos-recovery
Version:        1.0
Release:        1%{?dist}
Summary:        Chroma Recovery RAM-resident mini-OS (kernel updater, Visor BLS manager, online dnf5 installer)
License:        GPL-3.0-or-later
URL:            https://github.com/Project-ChromaOS/OS
BuildArch:      noarch

Source0:        chromaos-recovery.service
Source1:        chromaos-recovery-launch
Source2:        recovery_core.py
Source3:        recovery-app.py
Source4:        recovery-ui.qml
Source5:        chroma-recovery-ctl
Source6:        editions.json
Source7:        board.json

AutoReqProv:    no
Requires:       cage
Requires:       python3-pyqt6
Requires:       qt6-qtwayland
Requires:       qt6-qtdeclarative
Requires:       NetworkManager
Requires:       dnf5
Requires:       e2fsprogs
Requires:       btrfs-progs
Requires:       dosfstools
Requires:       parted
Requires:       zstd
Requires:       systemd

%description
Standalone touch-friendly Wayland recovery mini-OS (Cage + GPU-accelerated
Qt6 QML with automatic software fallback) running entirely from RAM SquashFS
on the Visor ESP. Supports one-tap kernel updates with automatic old boot-entry
backup, Visor BLS entry management, online dnf5 OS assembly, Wi-Fi/mirror tools,
and wireless SSH diagnostics.

%install
rm -rf %{buildroot}
install -Dpm 0644 %{SOURCE0} %{buildroot}%{_unitdir}/chromaos-recovery.service
install -Dpm 0755 %{SOURCE1} %{buildroot}%{_libexecdir}/chromaos/chromaos-recovery-launch
install -Dpm 0644 %{SOURCE2} %{buildroot}%{_datadir}/chromaos-recovery/recovery_core.py
install -Dpm 0644 %{SOURCE3} %{buildroot}%{_datadir}/chromaos-recovery/app.py
install -Dpm 0644 %{SOURCE4} %{buildroot}%{_datadir}/chromaos-recovery/ui.qml
install -Dpm 0755 %{SOURCE5} %{buildroot}%{_sbindir}/chroma-recovery-ctl
install -Dpm 0644 %{SOURCE6} %{buildroot}%{_datadir}/chromaos-recovery/editions.json
install -Dpm 0644 %{SOURCE7} %{buildroot}%{_datadir}/chromaos-recovery/board.json

%post
%systemd_post chromaos-recovery.service

%preun
%systemd_preun chromaos-recovery.service

%files
%{_unitdir}/chromaos-recovery.service
%{_libexecdir}/chromaos/chromaos-recovery-launch
%{_sbindir}/chroma-recovery-ctl
%{_datadir}/chromaos-recovery/recovery_core.py
%{_datadir}/chromaos-recovery/app.py
%{_datadir}/chromaos-recovery/ui.qml
%{_datadir}/chromaos-recovery/editions.json
%{_datadir}/chromaos-recovery/board.json
