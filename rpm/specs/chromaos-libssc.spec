%global debug_package %{nil}

Name:           chromaos-libssc
Version:        0.4.4
Release:        1%{?dist}
Summary:        Library and CLI for Qualcomm Sensor Core (SSC/ADSP) over QRTR/QMI
License:        GPL-3.0-or-later
URL:            https://gitlab.freedesktop.org/sdm845-mainline/libssc
ExclusiveArch:  aarch64

Source0:        libssc-%{version}.tar.gz

BuildRequires:  gcc
BuildRequires:  meson
BuildRequires:  ninja-build
BuildRequires:  pkgconfig(glib-2.0) >= 2.56
BuildRequires:  pkgconfig(gio-2.0)
BuildRequires:  pkgconfig(gio-unix-2.0)
BuildRequires:  pkgconfig(gobject-2.0)
BuildRequires:  pkgconfig(qmi-glib) >= 1.33.4
BuildRequires:  pkgconfig(libprotobuf-c)
BuildRequires:  protobuf-compiler
BuildRequires:  protobuf-c-compiler

Provides:       libssc = %{version}-%{release}

%description
libssc exposes accelerometers, ambient light sensors, gyroscopes, and
magnetometers attached to the Qualcomm Hexagon ADSP Sensor Core via QMI/QRTR.

%package devel
Summary:        Development headers and pkg-config files for chromaos-libssc
Requires:       %{name}%{?_isa} = %{version}-%{release}
Provides:       libssc-devel = %{version}-%{release}

%description devel
Headers, library symlink, and pkg-config metadata for building clients such as
iio-sensor-proxy against libssc.

%prep
%setup -T -c -n libssc
python3 -c "import os, shutil, tarfile; tarfile.open('%{SOURCE0}').extractall('.'); [shutil.move(os.path.join('libssc', p), p) for p in os.listdir('libssc')]; os.rmdir('libssc')"
sed -i -e "/subdir('mocking')/d" -e "/subdir('tests')/d" meson.build

%build
%meson --libdir=%{_libdir}
%meson_build

%install
rm -rf %{buildroot}
%meson_install
# Drop test/mocking python server artifacts to keep image lean
rm -rf %{buildroot}%{_libexecdir}/installed-tests \
       %{buildroot}%{_datadir}/installed-tests \
       %{buildroot}/usr/lib/python* \
       %{buildroot}%{_libdir}/python* \
       %{buildroot}%{_datadir}/gir-1.0 \
       %{buildroot}%{_libdir}/girepository-1.0 \
       %{buildroot}%{_datadir}/vala

%files
%license LICENSE
%{_bindir}/ssccli
%{_libdir}/libssc.so.*

%files devel
%{_includedir}/libssc/
%{_libdir}/libssc.so
%{_libdir}/pkgconfig/libssc.pc
