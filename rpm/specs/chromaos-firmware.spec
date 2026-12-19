%global debug_package %{nil}
%define _binaries_in_noarch_packages_terminate_build 0

%{!?board: %global board xiaomi-piano}
%{!?fwver: %global fwver 20261219}

Name:           chromaos-firmware-%{board}
Version:        %{fwver}
Release:        1%{?dist}
Summary:        Device-specific hardware firmware pool for ChromaOS (%{board})
License:        Redistributable, no modification permitted
URL:            https://github.com/Project-ChromaOS/firmware
BuildArch:      noarch

Source0:        firmware-stage.tar.gz

AutoReqProv:    no
Provides:       chromaos-firmware = %{fwver}-%{release}

%description
Board, wireless, and SoC firmware staged from Project-ChromaOS/firmware into
/usr/lib/firmware/updates so it takes kernel precedence without conflicting
with Fedora's linux-firmware package.

%install
rm -rf %{buildroot}
mkdir -p %{buildroot}%{_prefix}/lib/firmware/updates
tar -xzf %{SOURCE0} -C %{buildroot}%{_prefix}/lib/firmware/updates

%files
%{_prefix}/lib/firmware/updates
