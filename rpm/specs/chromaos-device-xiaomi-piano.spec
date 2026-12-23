%global debug_package %{nil}
%undefine _missing_build_ids_terminate_build

Name:           chromaos-device-xiaomi-piano
Version:        1.0
Release:        18%{?dist}
Summary:        Xiaomi Pad 8 Pro (piano / SM8750) systemd services, touch daemon, and UCM2
License:        LicenseRef-MITNC-1.0
URL:            https://github.com/Project-ChromaOS/device-xiaomi-piano
ExclusiveArch:  aarch64

Source0:        piano-touchd
Source1:        i2c-diag
Source2:        zikway-xbox-remap
Source3:        piano-early-drm
Source4:        piano-irq-affinity
Source5:        piano-perf-tune
Source6:        piano-early-drm.service
Source7:        piano-touchd.service
Source8:        piano-irq-affinity.service
Source9:        piano-perf-tune.service
Source10:       zikway-xbox-remap.service
Source11:       chromaos-piano.conf
Source12:       60-chromaos-piano.rules
Source13:       99-chromaos-netbuf.conf
Source14:       ucm-stage.tar.gz
Source15:       piano-rtc-sync
Source16:       piano-rtc-sync.service
Source17:       piano-bt-addr
Source18:       piano-bt-addr.service
Source19:       chromaos-bluetooth.conf
Source20:       chromaos-wifi-sleep
Source21:       s5kjn1.yaml
Source22:       ov32d40.yaml
Source23:       piano-backlight-floor
Source24:       piano-backlight-floor.service
Source25:       piano-wifi-mac
Source26:       piano-wifi-mac.service
Source27:       piano-adsp-sensors
Source28:       piano-adsp-sensors.service
Source29:       81-chromaos-piano-sensors.rules
Source30:       piano-apply-power-profile
Source31:       piano-apply-ppd
Source32:       tuned-piano-powersave.conf
Source33:       tuned-piano-powersave.sh
Source34:       tuned-piano-balanced.conf
Source35:       tuned-piano-balanced.sh
Source36:       tuned-piano-performance.conf
Source37:       tuned-piano-performance.sh
Source38:       chromaos-xiaomi-piano.repo
Source39:       10-chromaos-piano-denial-outputs.conf
Source40:       denial-settings-piano.json
Source41:       denial-mobile.service
Source42:       piano-perfd.tar.gz
Source43:       piano-perfd.service

AutoReqProv:    no
Requires:       systemd
Requires:       alsa-ucm
Requires:       kmod
Requires:       bluez
Requires:       util-linux
Requires:       chromaos-hexagonrpc

%description
Hardware enablement package for Xiaomi Pad 8 Pro (piano / Qualcomm SM8750)
on ChromaOS (Fedora 45): early DRM bring-up, Novatek NT36532E THP touchscreen
daemon, IRQ affinity & thermal tuning, Zikway gamepad remap, udev rules, and
ALSA UCM2 quad-speaker audio topology, and native C dynamic performance & thermal scheduler (piano-perfd).

%prep
%setup -q -c -T -n %{name}-%{version}
mkdir -p piano-perfd
%{__tar} -xzf %{SOURCE42} -C piano-perfd

%build
%make_build -C piano-perfd CFLAGS="%{optflags} -Wall -Wextra -Werror -D_GNU_SOURCE" LDFLAGS="%{?build_ldflags}"

%install
rm -rf %{buildroot}
install -Dpm 0755 piano-perfd/piano-perfd %{buildroot}%{_sbindir}/piano-perfd
install -Dpm 0755 piano-perfd/piano-perfctl %{buildroot}%{_bindir}/piano-perfctl
install -Dpm 0755 %{SOURCE0} %{buildroot}%{_sbindir}/piano-touchd
install -Dpm 0755 %{SOURCE1} %{buildroot}%{_sbindir}/i2c-diag
install -Dpm 0755 %{SOURCE2} %{buildroot}%{_bindir}/zikway-xbox-remap
install -Dpm 0755 %{SOURCE3} %{buildroot}%{_libexecdir}/chromaos/piano-early-drm
install -Dpm 0755 %{SOURCE4} %{buildroot}%{_libexecdir}/chromaos/piano-irq-affinity
install -Dpm 0755 %{SOURCE5} %{buildroot}%{_libexecdir}/chromaos/piano-perf-tune
install -Dpm 0755 %{SOURCE15} %{buildroot}%{_libexecdir}/chromaos/piano-rtc-sync
install -Dpm 0755 %{SOURCE17} %{buildroot}%{_libexecdir}/chromaos/piano-bt-addr
install -Dpm 0755 %{SOURCE23} %{buildroot}%{_libexecdir}/chromaos/piano-backlight-floor
install -Dpm 0755 %{SOURCE25} %{buildroot}%{_libexecdir}/chromaos/piano-wifi-mac
install -Dpm 0755 %{SOURCE27} %{buildroot}%{_libexecdir}/chromaos/piano-adsp-sensors
install -Dpm 0755 %{SOURCE30} %{buildroot}%{_libexecdir}/chromaos/piano-apply-power-profile
install -Dpm 0755 %{SOURCE31} %{buildroot}%{_libexecdir}/chromaos/piano-apply-ppd
install -Dpm 0755 %{SOURCE20} %{buildroot}%{_prefix}/lib/systemd/system-sleep/chromaos-wifi-sleep

install -Dpm 0644 %{SOURCE32} %{buildroot}%{_prefix}/lib/tuned/profiles/piano-powersave/tuned.conf
install -Dpm 0755 %{SOURCE33} %{buildroot}%{_prefix}/lib/tuned/profiles/piano-powersave/script.sh
install -Dpm 0644 %{SOURCE34} %{buildroot}%{_prefix}/lib/tuned/profiles/piano-balanced/tuned.conf
install -Dpm 0755 %{SOURCE35} %{buildroot}%{_prefix}/lib/tuned/profiles/piano-balanced/script.sh
install -Dpm 0644 %{SOURCE36} %{buildroot}%{_prefix}/lib/tuned/profiles/piano-performance/tuned.conf
install -Dpm 0755 %{SOURCE37} %{buildroot}%{_prefix}/lib/tuned/profiles/piano-performance/script.sh

install -Dpm 0644 %{SOURCE6}  %{buildroot}%{_unitdir}/piano-early-drm.service
install -Dpm 0644 %{SOURCE7}  %{buildroot}%{_unitdir}/piano-touchd.service
install -Dpm 0644 %{SOURCE8}  %{buildroot}%{_unitdir}/piano-irq-affinity.service
install -Dpm 0644 %{SOURCE9}  %{buildroot}%{_unitdir}/piano-perf-tune.service
install -Dpm 0644 %{SOURCE10} %{buildroot}%{_unitdir}/zikway-xbox-remap.service
install -Dpm 0644 %{SOURCE16} %{buildroot}%{_unitdir}/piano-rtc-sync.service
install -Dpm 0644 %{SOURCE18} %{buildroot}%{_unitdir}/piano-bt-addr.service
install -Dpm 0644 %{SOURCE24} %{buildroot}%{_unitdir}/piano-backlight-floor.service
install -Dpm 0644 %{SOURCE26} %{buildroot}%{_unitdir}/piano-wifi-mac.service
install -Dpm 0644 %{SOURCE28} %{buildroot}%{_unitdir}/piano-adsp-sensors.service

install -Dpm 0644 %{SOURCE11} %{buildroot}%{_modulesloaddir}/chromaos-piano.conf
install -Dpm 0644 %{SOURCE12} %{buildroot}%{_udevrulesdir}/60-chromaos-piano.rules
install -Dpm 0644 %{SOURCE29} %{buildroot}%{_udevrulesdir}/81-chromaos-piano-sensors.rules
install -Dpm 0644 %{SOURCE13} %{buildroot}%{_sysctldir}/99-chromaos-netbuf.conf
install -Dpm 0644 %{SOURCE19} %{buildroot}%{_prefix}/lib/tmpfiles.d/chromaos-bluetooth.conf
install -Dpm 0644 %{SOURCE21} %{buildroot}%{_datadir}/libcamera/ipa/simple/s5kjn1.yaml
install -Dpm 0644 %{SOURCE22} %{buildroot}%{_datadir}/libcamera/ipa/simple/ov32d40.yaml
install -Dpm 0644 %{SOURCE38} %{buildroot}%{_sysconfdir}/yum.repos.d/chromaos-xiaomi-piano.repo
install -Dpm 0644 %{SOURCE39} %{buildroot}%{_sysconfdir}/denial/outputs.conf.d/10-chromaos-piano.conf
install -Dpm 0644 %{SOURCE40} %{buildroot}%{_sysconfdir}/xdg/denial/settings.json
install -Dpm 0644 %{SOURCE41} %{buildroot}%{_unitdir}/denial-mobile.service
install -Dpm 0644 %{SOURCE43} %{buildroot}%{_unitdir}/piano-perfd.service

mkdir -p %{buildroot}%{_datadir}/alsa
%{__tar} -xzf %{SOURCE14} -C %{buildroot}%{_datadir}/alsa

%post
%systemd_post piano-early-drm.service piano-rtc-sync.service piano-bt-addr.service piano-wifi-mac.service piano-adsp-sensors.service piano-backlight-floor.service piano-touchd.service piano-irq-affinity.service piano-perf-tune.service piano-perfd.service zikway-xbox-remap.service
if [ "$1" -ge 2 ] && command -v systemctl >/dev/null 2>&1; then
    systemctl --no-reload preset piano-perfd.service >/dev/null 2>&1 || true
fi
systemd-tmpfiles --create %{_prefix}/lib/tmpfiles.d/chromaos-bluetooth.conf >/dev/null 2>&1 || true
udevadm control --reload-rules >/dev/null 2>&1 || true
if [ -d /run/systemd/system ]; then
    %{_libexecdir}/chromaos/piano-apply-ppd >/dev/null 2>&1 || true
    if systemctl is-enabled --quiet piano-perfd.service 2>/dev/null; then
        systemctl restart piano-perfd.service >/dev/null 2>&1 || true
    fi
fi

%triggerin -- tuned-ppd
if [ -d /run/systemd/system ]; then
    %{_libexecdir}/chromaos/piano-apply-ppd >/dev/null 2>&1 || true
fi

%preun
%systemd_preun piano-early-drm.service piano-rtc-sync.service piano-bt-addr.service piano-wifi-mac.service piano-adsp-sensors.service piano-backlight-floor.service piano-touchd.service piano-irq-affinity.service piano-perf-tune.service piano-perfd.service zikway-xbox-remap.service

%postun
%systemd_postun_with_restart piano-touchd.service piano-perfd.service zikway-xbox-remap.service

%files
%{_sbindir}/piano-perfd
%{_sbindir}/piano-touchd
%{_sbindir}/i2c-diag
%{_bindir}/piano-perfctl
%{_bindir}/zikway-xbox-remap
%{_libexecdir}/chromaos/
%{_unitdir}/piano-early-drm.service
%{_unitdir}/piano-touchd.service
%{_unitdir}/piano-irq-affinity.service
%{_unitdir}/piano-perf-tune.service
%{_unitdir}/piano-perfd.service
%{_unitdir}/zikway-xbox-remap.service
%{_unitdir}/piano-rtc-sync.service
%{_unitdir}/piano-bt-addr.service
%{_unitdir}/piano-wifi-mac.service
%{_unitdir}/piano-adsp-sensors.service
%{_unitdir}/piano-backlight-floor.service
%{_unitdir}/denial-mobile.service
%{_prefix}/lib/systemd/system-sleep/chromaos-wifi-sleep
%{_prefix}/lib/tmpfiles.d/chromaos-bluetooth.conf
%{_modulesloaddir}/chromaos-piano.conf
%{_udevrulesdir}/60-chromaos-piano.rules
%{_udevrulesdir}/81-chromaos-piano-sensors.rules
%{_sysctldir}/99-chromaos-netbuf.conf
%{_datadir}/alsa/
%{_prefix}/lib/tuned/profiles/piano-powersave/
%{_prefix}/lib/tuned/profiles/piano-balanced/
%{_prefix}/lib/tuned/profiles/piano-performance/
%{_datadir}/libcamera/ipa/simple/s5kjn1.yaml
%{_datadir}/libcamera/ipa/simple/ov32d40.yaml
%config(noreplace) %{_sysconfdir}/yum.repos.d/chromaos-xiaomi-piano.repo
%{_sysconfdir}/denial/outputs.conf.d/10-chromaos-piano.conf
%config(noreplace) %{_sysconfdir}/xdg/denial/settings.json
