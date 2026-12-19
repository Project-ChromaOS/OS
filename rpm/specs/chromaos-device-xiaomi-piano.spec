%global debug_package %{nil}
%undefine _missing_build_ids_terminate_build

Name:           chromaos-device-xiaomi-piano
Version:        1.0
Release:        1%{?dist}
Summary:        Xiaomi Pad 8 Pro (piano / SM8750) systemd services, touch daemon, and UCM2
License:        MIT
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

AutoReqProv:    no
Requires:       systemd
Requires:       alsa-ucm
Requires:       kmod

%description
Hardware enablement package for Xiaomi Pad 8 Pro (piano / Qualcomm SM8750)
on ChromaOS (Fedora 45): early DRM bring-up, Novatek NT36532E THP touchscreen
daemon, IRQ affinity & thermal tuning, Zikway gamepad remap, udev rules, and
ALSA UCM2 quad-speaker audio topology.

%install
rm -rf %{buildroot}
install -Dpm 0755 %{SOURCE0} %{buildroot}%{_sbindir}/piano-touchd
install -Dpm 0755 %{SOURCE1} %{buildroot}%{_sbindir}/i2c-diag
install -Dpm 0755 %{SOURCE2} %{buildroot}%{_bindir}/zikway-xbox-remap
install -Dpm 0755 %{SOURCE3} %{buildroot}%{_libexecdir}/chromaos/piano-early-drm
install -Dpm 0755 %{SOURCE4} %{buildroot}%{_libexecdir}/chromaos/piano-irq-affinity
install -Dpm 0755 %{SOURCE5} %{buildroot}%{_libexecdir}/chromaos/piano-perf-tune

install -Dpm 0644 %{SOURCE6}  %{buildroot}%{_unitdir}/piano-early-drm.service
install -Dpm 0644 %{SOURCE7}  %{buildroot}%{_unitdir}/piano-touchd.service
install -Dpm 0644 %{SOURCE8}  %{buildroot}%{_unitdir}/piano-irq-affinity.service
install -Dpm 0644 %{SOURCE9}  %{buildroot}%{_unitdir}/piano-perf-tune.service
install -Dpm 0644 %{SOURCE10} %{buildroot}%{_unitdir}/zikway-xbox-remap.service

install -Dpm 0644 %{SOURCE11} %{buildroot}%{_modulesloaddir}/chromaos-piano.conf
install -Dpm 0644 %{SOURCE12} %{buildroot}%{_udevrulesdir}/60-chromaos-piano.rules
install -Dpm 0644 %{SOURCE13} %{buildroot}%{_sysctldir}/99-chromaos-netbuf.conf

mkdir -p %{buildroot}%{_datadir}/alsa
tar -xzf %{SOURCE14} -C %{buildroot}%{_datadir}/alsa

%post
%systemd_post piano-early-drm.service piano-touchd.service piano-irq-affinity.service piano-perf-tune.service zikway-xbox-remap.service

%preun
%systemd_preun piano-early-drm.service piano-touchd.service piano-irq-affinity.service piano-perf-tune.service zikway-xbox-remap.service

%postun
%systemd_postun_with_restart piano-touchd.service zikway-xbox-remap.service

%files
%{_sbindir}/piano-touchd
%{_sbindir}/i2c-diag
%{_bindir}/zikway-xbox-remap
%{_libexecdir}/chromaos/
%{_unitdir}/piano-early-drm.service
%{_unitdir}/piano-touchd.service
%{_unitdir}/piano-irq-affinity.service
%{_unitdir}/piano-perf-tune.service
%{_unitdir}/zikway-xbox-remap.service
%{_modulesloaddir}/chromaos-piano.conf
%{_udevrulesdir}/60-chromaos-piano.rules
%{_sysctldir}/99-chromaos-netbuf.conf
%{_datadir}/alsa/
