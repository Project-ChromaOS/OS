%global debug_package %{nil}
%global __strip /bin/true
%undefine _missing_build_ids_terminate_build

%{!?kver: %global kver 7.4.0-rc6-piano-chromaos}
%{!?rpmver: %global rpmver 7.4.0~rc6}
%{!?dtb_rel: %global dtb_rel qcom/sm8750-xiaomi-piano-desktop.dtb}

Name:           kernel-chromaos
Version:        %{rpmver}
Release:        2%{?dist}
Summary:        Near-mainline ARM64 Linux kernel and modules for ChromaOS (%{kver})
License:        GPL-2.0-only
URL:            https://github.com/Project-ChromaOS/linux-chromaos
ExclusiveArch:  aarch64

Source0:        Image
Source1:        board.dtb
Source2:        modules.tar.zst

AutoReqProv:    no
Provides:       kernel = %{rpmver}-%{release}
Provides:       kernel-core = %{rpmver}-%{release}
Provides:       kernel-modules = %{rpmver}-%{release}
Provides:       installonlypkg(kernel)
Provides:       kernel-uname-r = %{rpmver}-%{release}

%description
Pre-compiled near-mainline ARM64 Linux kernel Image, device tree blob, and
loadable kernel modules packaged for ChromaOS Fedora 45 hardware targets.

%install
rm -rf %{buildroot}
install -Dpm 0644 %{SOURCE0} %{buildroot}/boot/vmlinuz-%{kver}
install -Dpm 0644 %{SOURCE1} %{buildroot}/boot/dtb-%{kver}/%{dtb_rel}
mkdir -p %{buildroot}%{_prefix}/lib/modules
tar --zstd -xf %{SOURCE2} -C %{buildroot}%{_prefix}/lib/modules
if [ -d %{buildroot}%{_prefix}/lib/modules/lib/modules ]; then
  mv %{buildroot}%{_prefix}/lib/modules/lib/modules/* %{buildroot}%{_prefix}/lib/modules/
  rm -rf %{buildroot}%{_prefix}/lib/modules/lib
elif [ -d %{buildroot}%{_prefix}/lib/modules/modules ]; then
  mv %{buildroot}%{_prefix}/lib/modules/modules/* %{buildroot}%{_prefix}/lib/modules/
  rm -rf %{buildroot}%{_prefix}/lib/modules/modules
fi
install -Dpm 0644 %{SOURCE0} %{buildroot}%{_prefix}/lib/modules/%{kver}/vmlinuz

%files
/boot/vmlinuz-%{kver}
/boot/dtb-%{kver}
%{_prefix}/lib/modules/%{kver}
