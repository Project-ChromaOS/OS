%global debug_package %{nil}

Name:           chromaos-iio-sensor-proxy
Epoch:          1
Version:        3.9
Release:        11%{?dist}
Summary:        IIO and Qualcomm ADSP (libssc) sensor proxy for ChromaOS
License:        GPL-3.0-or-later
URL:            https://gitlab.freedesktop.org/hadess/iio-sensor-proxy
ExclusiveArch:  aarch64

Source0:        iio-sensor-proxy-%{version}.tar.gz
Patch0:         0001-chromaos-ssc-fixes.patch

BuildRequires:  gcc
BuildRequires:  meson
BuildRequires:  ninja-build
BuildRequires:  pkgconfig(gio-2.0) >= 2.76
BuildRequires:  pkgconfig(gudev-1.0) >= 237
BuildRequires:  pkgconfig(polkit-gobject-1) >= 0.91
BuildRequires:  pkgconfig(libssc) >= 0.2.1
BuildRequires:  systemd-rpm-macros

Requires:       chromaos-libssc%{?_isa} >= 0.4.4
Requires:       systemd
Provides:       iio-sensor-proxy = %{epoch}:%{version}-%{release}
Provides:       iio-sensor-proxy%{?_isa} = %{epoch}:%{version}-%{release}
Obsoletes:      iio-sensor-proxy < %{epoch}:%{version}-%{release}
Conflicts:      iio-sensor-proxy

%description
D-Bus proxy reading accelerometer, ambient light, proximity, and orientation
sensors from both kernel IIO devices and Qualcomm ADSP Sensor Core via libssc.

%prep
%setup -T -c -n iio-sensor-proxy-%{version}
python3 -c "import os, shutil, tarfile; d = 'iio-sensor-proxy-%{version}'; tarfile.open('%{SOURCE0}').extractall('.'); [shutil.move(os.path.join(d, p), p) for p in os.listdir(d)]; os.rmdir(d)"
%patch -P0 -p1

%build
%meson -Dssc-support=enabled -Dtests=false -Dgtk-tests=false -Dgtk_doc=false -Dudevrulesdir=%{_udevrulesdir} -Dsystemdsystemunitdir=%{_unitdir}
%meson_build

%install
rm -rf %{buildroot}
%meson_install

%post
%systemd_post iio-sensor-proxy.service

%preun
%systemd_preun iio-sensor-proxy.service

%postun
%systemd_postun_with_restart iio-sensor-proxy.service

%files
%license COPYING
%{_bindir}/monitor-sensor
%{_libexecdir}/iio-sensor-proxy
%{_unitdir}/iio-sensor-proxy.service
%{_udevrulesdir}/80-iio-sensor-proxy.rules
%{_datadir}/dbus-1/system.d/net.hadess.SensorProxy.conf
%{_datadir}/polkit-1/actions/net.hadess.SensorProxy.policy
