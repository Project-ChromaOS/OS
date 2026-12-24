%global debug_package %{nil}

Name:           chromaos-desktop-config
Version:        45
Release:        10%{?dist}
Summary:        Tablet Wayland, Adreno Turnip, zram, and Wi-Fi defaults for ChromaOS
License:        LicenseRef-MITNC-1.0
URL:            https://code002.xyz
BuildArch:      noarch
Requires:       systemd

Source0:        10-chromaos-wayland.conf
Source1:        10-chromaos-wifi.conf
Source2:        50-chromaos-adreno.conf
Source3:        50-chromaos-wheel.rules
Source4:        zram-generator.conf
Source5:        99-chromaos-gaming.conf
Source6:        99-chromaos-realtime.conf
Source7:        60-chromaos-iosched.rules
Source8:        99-chromaos-journald.conf
Source9:        10-chromaos-sleep.conf
Source10:       10-chromaos-power.conf
Source11:       ksplashrc
Source12:       99-chromaos-vaapi.js
Source13:       60-chromaos-browser.conf
Source14:       flatpak-global.override
Source15:       kwinrc
Source16:       plasmakeyboardrc
Source17:       powerdevilrc
Source18:       chromium-chromaos.json
Source19:       chromaos-binderfs-guard
Source20:       chromaos-mirror
Source21:       chromaos-setup-flathub
Source22:       chromaos-flatpak-flathub.service
Source23:       99-chromaos-im.sh
Source24:       zz-chromaos-kde-im.sh

%description
Desktop ergonomics and hardware tuning defaults for ChromaOS on high-DPI
ARM64 tablets (SDDM Wayland HiDPI + virtual keyboard, Adreno UBWC defaults, zram,
NetworkManager Wi-Fi powersave tuning, and Polkit wheel rule).

%install
rm -rf %{buildroot}
install -Dpm 0644 %{SOURCE0} %{buildroot}%{_sysconfdir}/sddm.conf.d/10-chromaos-wayland.conf
install -Dpm 0644 %{SOURCE1} %{buildroot}%{_sysconfdir}/NetworkManager/conf.d/10-chromaos-wifi.conf
install -Dpm 0644 %{SOURCE2} %{buildroot}%{_sysconfdir}/environment.d/50-chromaos-adreno.conf
install -Dpm 0644 %{SOURCE3} %{buildroot}%{_sysconfdir}/polkit-1/rules.d/50-chromaos-wheel.rules
install -Dpm 0644 %{SOURCE4} %{buildroot}%{_sysconfdir}/systemd/zram-generator.conf
install -Dpm 0644 %{SOURCE5} %{buildroot}%{_sysctldir}/99-chromaos-gaming.conf
install -Dpm 0644 %{SOURCE6} %{buildroot}%{_sysconfdir}/security/limits.d/99-chromaos-realtime.conf
install -Dpm 0644 %{SOURCE7} %{buildroot}%{_udevrulesdir}/60-chromaos-iosched.rules
install -Dpm 0644 %{SOURCE8} %{buildroot}%{_sysconfdir}/systemd/journald.conf.d/99-chromaos-journald.conf
install -Dpm 0644 %{SOURCE9} %{buildroot}%{_sysconfdir}/systemd/sleep.conf.d/10-chromaos-sleep.conf
install -Dpm 0644 %{SOURCE10} %{buildroot}%{_sysconfdir}/systemd/logind.conf.d/10-chromaos-power.conf
install -Dpm 0644 %{SOURCE11} %{buildroot}%{_sysconfdir}/xdg/ksplashrc
install -Dpm 0644 %{SOURCE12} %{buildroot}%{_sysconfdir}/firefox/pref/99-chromaos-vaapi.js
install -Dpm 0644 %{SOURCE13} %{buildroot}%{_sysconfdir}/environment.d/60-chromaos-browser.conf
install -Dpm 0644 %{SOURCE14} %{buildroot}%{_sharedstatedir}/flatpak/overrides/global
install -Dpm 0644 %{SOURCE15} %{buildroot}%{_sysconfdir}/xdg/kwinrc
install -Dpm 0644 %{SOURCE16} %{buildroot}%{_sysconfdir}/xdg/plasmakeyboardrc
install -Dpm 0644 %{SOURCE17} %{buildroot}%{_sysconfdir}/xdg/powerdevilrc
install -Dpm 0644 %{SOURCE18} %{buildroot}%{_sysconfdir}/chromium/policies/managed/chromaos-defaults.json
install -Dpm 0755 %{SOURCE19} %{buildroot}%{_prefix}/lib/systemd/system-generators/chromaos-binderfs-guard
install -Dpm 0755 %{SOURCE20} %{buildroot}%{_bindir}/chromaos-mirror
install -Dpm 0755 %{SOURCE21} %{buildroot}%{_libexecdir}/chromaos/chromaos-setup-flathub
install -Dpm 0644 %{SOURCE22} %{buildroot}%{_unitdir}/chromaos-flatpak-flathub.service
install -Dpm 0755 %{SOURCE23} %{buildroot}%{_sysconfdir}/xdg/plasma-workspace/env/99-chromaos-im.sh
install -Dpm 0644 %{SOURCE24} %{buildroot}%{_sysconfdir}/profile.d/zz-chromaos-kde-im.sh

%post
%systemd_post chromaos-flatpak-flathub.service
if [ -f %{_sysconfdir}/bluetooth/main.conf ]; then
  sed -i -E 's/^#?[[:space:]]*AutoEnable[[:space:]]*=.*/AutoEnable=true/' %{_sysconfdir}/bluetooth/main.conf >/dev/null 2>&1 || true
fi

%preun
%systemd_preun chromaos-flatpak-flathub.service

%triggerin -- bluez
if [ -f %{_sysconfdir}/bluetooth/main.conf ]; then
  sed -i -E 's/^#?[[:space:]]*AutoEnable[[:space:]]*=.*/AutoEnable=true/' %{_sysconfdir}/bluetooth/main.conf >/dev/null 2>&1 || true
fi

%files
%config(noreplace) %{_sysconfdir}/sddm.conf.d/10-chromaos-wayland.conf
%config(noreplace) %{_sysconfdir}/NetworkManager/conf.d/10-chromaos-wifi.conf
%config(noreplace) %{_sysconfdir}/environment.d/50-chromaos-adreno.conf
%config(noreplace) %{_sysconfdir}/polkit-1/rules.d/50-chromaos-wheel.rules
%config(noreplace) %{_sysconfdir}/systemd/zram-generator.conf
%config(noreplace) %{_sysctldir}/99-chromaos-gaming.conf
%config(noreplace) %{_sysconfdir}/security/limits.d/99-chromaos-realtime.conf
%{_udevrulesdir}/60-chromaos-iosched.rules
%config(noreplace) %{_sysconfdir}/systemd/journald.conf.d/99-chromaos-journald.conf
%config(noreplace) %{_sysconfdir}/systemd/sleep.conf.d/10-chromaos-sleep.conf
%config(noreplace) %{_sysconfdir}/systemd/logind.conf.d/10-chromaos-power.conf
%config(noreplace) %{_sysconfdir}/xdg/ksplashrc
%config(noreplace) %{_sysconfdir}/firefox/pref/99-chromaos-vaapi.js
%config(noreplace) %{_sysconfdir}/environment.d/60-chromaos-browser.conf
%config(noreplace) %{_sysconfdir}/xdg/kwinrc
%config(noreplace) %{_sysconfdir}/xdg/plasmakeyboardrc
%config(noreplace) %{_sysconfdir}/xdg/powerdevilrc
%config(noreplace) %{_sysconfdir}/chromium/policies/managed/chromaos-defaults.json
%{_prefix}/lib/systemd/system-generators/chromaos-binderfs-guard
%{_bindir}/chromaos-mirror
%{_libexecdir}/chromaos/chromaos-setup-flathub
%{_unitdir}/chromaos-flatpak-flathub.service
%config(noreplace) %{_sysconfdir}/xdg/plasma-workspace/env/99-chromaos-im.sh
%config(noreplace) %{_sysconfdir}/profile.d/zz-chromaos-kde-im.sh
%dir %{_sharedstatedir}/flatpak
%dir %{_sharedstatedir}/flatpak/overrides
%config(noreplace) %{_sharedstatedir}/flatpak/overrides/global
