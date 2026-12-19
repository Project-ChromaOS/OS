%global debug_package %{nil}

Name:           chromaos-desktop-config
Version:        45
Release:        1%{?dist}
Summary:        Tablet Wayland, Adreno Turnip, zram, and Wi-Fi defaults for ChromaOS
License:        MIT
URL:            https://code002.xyz
BuildArch:      noarch

Source0:        10-chromaos-wayland.conf
Source1:        10-chromaos-wifi.conf
Source2:        50-chromaos-adreno.conf
Source3:        50-chromaos-wheel.rules
Source4:        zram-generator.conf

%description
Desktop ergonomics and hardware tuning defaults for ChromaOS on high-DPI
ARM64 tablets (SDDM Wayland HiDPI + virtual keyboard, Adreno TU_DEBUG, zram,
NetworkManager Wi-Fi powersave tuning, and Polkit wheel rule).

%install
rm -rf %{buildroot}
install -Dpm 0644 %{SOURCE0} %{buildroot}%{_sysconfdir}/sddm.conf.d/10-chromaos-wayland.conf
install -Dpm 0644 %{SOURCE1} %{buildroot}%{_sysconfdir}/NetworkManager/conf.d/10-chromaos-wifi.conf
install -Dpm 0644 %{SOURCE2} %{buildroot}%{_sysconfdir}/environment.d/50-chromaos-adreno.conf
install -Dpm 0644 %{SOURCE3} %{buildroot}%{_sysconfdir}/polkit-1/rules.d/50-chromaos-wheel.rules
install -Dpm 0644 %{SOURCE4} %{buildroot}%{_sysconfdir}/systemd/zram-generator.conf

%files
%config(noreplace) %{_sysconfdir}/sddm.conf.d/10-chromaos-wayland.conf
%config(noreplace) %{_sysconfdir}/NetworkManager/conf.d/10-chromaos-wifi.conf
%config(noreplace) %{_sysconfdir}/environment.d/50-chromaos-adreno.conf
%config(noreplace) %{_sysconfdir}/polkit-1/rules.d/50-chromaos-wheel.rules
%config(noreplace) %{_sysconfdir}/systemd/zram-generator.conf
