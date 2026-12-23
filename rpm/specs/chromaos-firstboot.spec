%global debug_package %{nil}

Name:           chromaos-firstboot
Version:        1.0
Release:        9%{?dist}
Summary:        ChromaOS touchscreen Wayland out-of-box setup wizard and DE installer
License:        LicenseRef-MITNC-1.0
URL:            https://github.com/Project-ChromaOS/OS
BuildArch:      noarch

Source0:        chromaos-firstboot.service
Source1:        chromaos-firstboot-launch
Source2:        firstboot-app.py
Source3:        editions.json
Source4:        firstboot-ui.qml

AutoReqProv:    no
Requires:       cage
Requires:       python3-pyqt6
Requires:       qt6-qtwayland
Requires:       NetworkManager
Requires:       dnf5
Requires:       systemd

%description
Touch-friendly Wayland first-boot wizard (Cage + Qt6 QML GPU-accelerated)
for ChromaOS that configures language, timezone, Wi-Fi, DNF mirror, user
account, and installs the user's chosen desktop environment (KDE Plasma 6,
GNOME, Denial Mobile, or Minimal).

%install
rm -rf %{buildroot}
install -Dpm 0644 %{SOURCE0} %{buildroot}%{_unitdir}/chromaos-firstboot.service
install -Dpm 0755 %{SOURCE1} %{buildroot}%{_libexecdir}/chromaos/chromaos-firstboot-launch
install -Dpm 0644 %{SOURCE2} %{buildroot}%{_datadir}/chromaos-firstboot/app.py
install -Dpm 0644 %{SOURCE3} %{buildroot}%{_datadir}/chromaos-firstboot/editions.json
install -Dpm 0644 %{SOURCE4} %{buildroot}%{_datadir}/chromaos-firstboot/ui.qml

%post
%systemd_post chromaos-firstboot.service

%preun
%systemd_preun chromaos-firstboot.service

%files
%{_unitdir}/chromaos-firstboot.service
%{_libexecdir}/chromaos/chromaos-firstboot-launch
%{_datadir}/chromaos-firstboot/app.py
%{_datadir}/chromaos-firstboot/ui.qml
%{_datadir}/chromaos-firstboot/editions.json
