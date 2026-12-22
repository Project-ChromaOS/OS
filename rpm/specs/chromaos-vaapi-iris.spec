%global debug_package %{nil}

Name:           chromaos-vaapi-iris
Version:        1.1.0
Release:        4%{?dist}
Summary:        Userspace VA-API driver for Qualcomm Iris V4L2 video codec (SM8750)
License:        LicenseRef-MITNC-1.0
URL:            https://code002.xyz
ExclusiveArch:  aarch64

Source0:        vaapi-iris.tar.gz
Source1:        50-chromaos-vaapi.conf

BuildRequires:  gcc
BuildRequires:  meson
BuildRequires:  ninja-build
BuildRequires:  pkgconfig(libva)
BuildRequires:  pkgconfig(libdrm)
Requires:       libva >= 2.20
Requires:       libdrm

%description
ChromaOS userspace VA-API driver (msm_drv_video.so) bridging libva DRM/Wayland
to Qualcomm qcom_iris V4L2 stateful M2M hardware video decode and encode
(/dev/video0, /dev/video1) on Snapdragon 8 Elite (SM8750) / Xiaomi Pad 8 Pro.

Supports H.264 decode & encode, HEVC Main/Main10 decode & Main encode,
VP9 Profile 0/2 (8/10-bit) decode, VAEntrypointVideoProc (VPP scaling/CSC
between NV12/P010/BGRA/RGBA/BGRX/RGBX), and zero-copy DRM PRIME_2/3 export.

%prep
%setup -q -c -n vaapi-iris-%{version}

%build
%meson --libdir=%{_libdir}
%meson_build

%install
rm -rf %{buildroot}
%meson_install
install -Dpm 0644 %{SOURCE1} %{buildroot}%{_sysconfdir}/environment.d/50-chromaos-vaapi.conf

%files
%{_libdir}/dri/msm_drv_video.so
%config(noreplace) %{_sysconfdir}/environment.d/50-chromaos-vaapi.conf
