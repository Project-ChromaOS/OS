%global debug_package %{nil}

Name:           chromaos-hexagonrpc
Version:        0.5.0
Release:        2%{?dist}
Summary:        Qualcomm Hexagon FastRPC reverse tunnel daemon (hexagonrpcd)
License:        GPL-3.0-or-later
URL:            https://github.com/linux-msm/hexagonrpc
ExclusiveArch:  aarch64

Source0:        hexagonrpc-%{version}.tar.gz
Patch0:         hexagonrpc-0.5.0-overlay-odm.patch

BuildRequires:  gcc
BuildRequires:  meson
BuildRequires:  ninja-build
BuildRequires:  patch

%description
Qualcomm Hexagon FastRPC reverse tunnel daemon (hexagonrpcd) and libhexagonrpc,
serving ADSP/SDSP sensor registry and configuration requests via HexagonFS
with writable overlay and /odm/etc/sensors/config support.

%prep
%setup -T -c -n hexagonrpc-%{version}
python3 -c "import os, shutil, tarfile; d = 'hexagonrpc-main'; tarfile.open('%{SOURCE0}').extractall('.'); [shutil.move(os.path.join(d, p), p) for p in os.listdir(d)]; os.rmdir(d)"
patch -p1 < %{PATCH0}

%build
%meson --libdir=%{_libdir}
%meson_build

%check
%meson_test

%install
rm -rf %{buildroot}
%meson_install
mkdir -p %{buildroot}%{_sharedstatedir}/hexagonrpcd
rm -rf %{buildroot}%{_libdir}/systemd \
       %{buildroot}%{_unitdir}/hexagonrpcd-*.service \
       %{buildroot}%{_libdir}/libhexagonrpc.so

%files
%license COPYING
%{_bindir}/hexagonrpcd
%{_libdir}/libhexagonrpc.so.*
%{_libexecdir}/hexagonrpc/chrecd
%{_mandir}/man1/hexagonrpcd.1*
%dir %{_sharedstatedir}/hexagonrpcd
