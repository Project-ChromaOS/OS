%global debug_package %{nil}
%global _lto_cflags %{nil}
%global __meson_auto_features auto
%global mesa_commit 2cb8e8d37358242a068e7449ced9058890141538

Name:           chromaos-mesa
Version:        27.0.0
Release:        10.chromaos%{?dist}
Summary:        ChromaOS Mesa 27.0 graphics stack with ChromaVK Adreno Vulkan driver
License:        MIT AND BSD-3-Clause AND SGI-B-2.0
URL:            https://www.mesa3d.org
ExclusiveArch:  aarch64

Source0:        mesa-%{mesa_commit}.tar.bz2
Patch0:         0001-chromavk-27.0.patch

BuildRequires:  bison
BuildRequires:  bzip2
BuildRequires:  flex
BuildRequires:  gcc
BuildRequires:  gcc-c++
BuildRequires:  glslang
BuildRequires:  libglvnd-core-devel
BuildRequires:  libglvnd-devel >= 1:1.3.2
BuildRequires:  llvm-devel
BuildRequires:  lm_sensors-devel
BuildRequires:  meson
BuildRequires:  ninja-build
BuildRequires:  patch
BuildRequires:  python3
BuildRequires:  python3-mako
BuildRequires:  python3-packaging
BuildRequires:  python3-pyyaml
BuildRequires:  vulkan-headers
BuildRequires:  pkgconfig(expat)
BuildRequires:  pkgconfig(glproto)
BuildRequires:  pkgconfig(libdisplay-info)
BuildRequires:  pkgconfig(libdrm)
BuildRequires:  pkgconfig(libelf)
BuildRequires:  pkgconfig(libglvnd)
BuildRequires:  pkgconfig(libudev)
BuildRequires:  pkgconfig(libunwind)
BuildRequires:  pkgconfig(libzstd)
BuildRequires:  pkgconfig(ncurses)
BuildRequires:  pkgconfig(SPIRV-Tools)
BuildRequires:  pkgconfig(wayland-client)
BuildRequires:  pkgconfig(wayland-egl-backend)
BuildRequires:  pkgconfig(wayland-protocols)
BuildRequires:  pkgconfig(wayland-scanner)
BuildRequires:  pkgconfig(wayland-server)
BuildRequires:  pkgconfig(x11)
BuildRequires:  pkgconfig(x11-xcb)
BuildRequires:  pkgconfig(xcb)
BuildRequires:  pkgconfig(xcb-dri3)
BuildRequires:  pkgconfig(xcb-glx)
BuildRequires:  pkgconfig(xcb-keysyms)
BuildRequires:  pkgconfig(xcb-present)
BuildRequires:  pkgconfig(xcb-randr)
BuildRequires:  pkgconfig(xcb-shm)
BuildRequires:  pkgconfig(xcb-sync)
BuildRequires:  pkgconfig(xcb-xfixes)
BuildRequires:  pkgconfig(xext)
BuildRequires:  pkgconfig(xrandr)
BuildRequires:  pkgconfig(xshmfence)
BuildRequires:  pkgconfig(xxf86vm)
BuildRequires:  pkgconfig(zlib)

%description
Mesa 27.0 3D graphics library and ChromaVK Vulkan stack for ChromaOS.

%package -n mesa-filesystem
Summary:        Mesa driver filesystem directories
Provides:       mesa-dri-filesystem = %{version}-%{release}
Obsoletes:      mesa-libd3d < %{version}-%{release}
Obsoletes:      mesa-libd3d-devel < %{version}-%{release}
Obsoletes:      mesa-omx-drivers < %{version}-%{release}
Obsoletes:      mesa-vdpau-drivers < %{version}-%{release}

%description -n mesa-filesystem
Base directories for Mesa DRI/Gallium and drirc configuration files.

%package -n mesa-libgbm
Summary:        Mesa Generic Buffer Management runtime library
Provides:       libgbm = %{version}-%{release}
Provides:       libgbm%{?_isa} = %{version}-%{release}
Requires:       (mesa-dri-drivers%{?_isa} = %{version}-%{release} if mesa-dri-drivers%{?_isa})

%description -n mesa-libgbm
Mesa gbm runtime library for buffer allocation and Wayland/DRM scanout.

%package -n mesa-libgbm-devel
Summary:        Mesa Generic Buffer Management development files
Requires:       mesa-libgbm%{?_isa} = %{version}-%{release}
Provides:       libgbm-devel = %{version}-%{release}
Provides:       libgbm-devel%{?_isa} = %{version}-%{release}

%description -n mesa-libgbm-devel
Headers and pkg-config metadata for Mesa libgbm.

%package -n mesa-libEGL
Summary:        Mesa libEGL runtime library
Requires:       libglvnd-egl%{?_isa} >= 1:1.3.2
Requires:       mesa-libgbm%{?_isa} = %{version}-%{release}
Requires:       mesa-dri-drivers%{?_isa} = %{version}-%{release}

%description -n mesa-libEGL
Mesa EGL runtime implementation for GLVND.

%package -n mesa-libEGL-devel
Summary:        Mesa libEGL extension headers
Requires:       (mesa-libEGL%{?_isa} = %{version}-%{release} if mesa-libEGL%{?_isa})
Requires:       libglvnd-devel%{?_isa} >= 1:1.3.2
Provides:       libEGL-devel = %{version}-%{release}
Provides:       libEGL-devel%{?_isa} = %{version}-%{release}

%description -n mesa-libEGL-devel
Mesa EGL extension headers.

%package -n mesa-libGL
Summary:        Mesa libGL/GLX runtime library
Requires:       libglvnd-glx%{?_isa} >= 1:1.3.2
Requires:       mesa-dri-drivers%{?_isa} = %{version}-%{release}
Obsoletes:      mesa-libOSMesa < 25.1.0~rc2-1

%description -n mesa-libGL
Mesa GLX/OpenGL runtime implementation for GLVND.

%package -n mesa-libGL-devel
Summary:        Mesa DRI interface development files
Requires:       (mesa-libGL%{?_isa} = %{version}-%{release} if mesa-libGL%{?_isa})
Requires:       libglvnd-devel%{?_isa} >= 1:1.3.2
Provides:       libGL-devel = %{version}-%{release}
Provides:       libGL-devel%{?_isa} = %{version}-%{release}

%description -n mesa-libGL-devel
DRI interface headers and pkg-config files.

%package -n mesa-dri-drivers
Summary:        Mesa Gallium and DRI drivers (Freedreno, Zink, llvmpipe, virgl)
Requires:       mesa-filesystem%{?_isa} = %{version}-%{release}
Requires:       mesa-libgbm%{?_isa} = %{version}-%{release}
Provides:       mesa-va-drivers = %{version}-%{release}
Provides:       mesa-va-drivers%{?_isa} = %{version}-%{release}
Obsoletes:      mesa-va-drivers < %{version}-%{release}
Obsoletes:      mesa-vaapi-drivers < 22.2.0-5
Obsoletes:      mesa-libglapi < 25.0.0~rc2-1

%description -n mesa-dri-drivers
Mesa 27.0 Gallium/DRI drivers including Freedreno/Adreno, Zink, virgl, and llvmpipe.

%package -n mesa-vulkan-drivers
Summary:        ChromaVK (Adreno) and Lavapipe Vulkan drivers
Requires:       mesa-filesystem%{?_isa} = %{version}-%{release}
Requires:       vulkan%{?_isa}
Obsoletes:      VK_hdr_layer < 1
Obsoletes:      mesa-vulkan-devel < %{version}-%{release}

%description -n mesa-vulkan-drivers
Mesa 27.0 Vulkan ICD drivers including ChromaVK for Qualcomm Adreno GPUs and Lavapipe.

%prep
%setup -T -c -n %{name}-%{version}
python3 -c "import os, shutil, tarfile
tf = tarfile.open('%{SOURCE0}')
tf.extractall('.', filter='tar')
dirs = [d for d in os.listdir('.') if os.path.isdir(d)]
assert len(dirs) == 1, f'Expected single root directory in archive, got {dirs}'
top = dirs[0]
for p in os.listdir(top):
    shutil.move(os.path.join(top, p), p)
os.rmdir(top)"
patch -p1 < %{PATCH0}

%build
%meson \
  -Db_ndebug=true \
  -Dplatforms=x11,wayland \
  -Dgallium-drivers=freedreno,llvmpipe,virgl,zink \
  -Dvulkan-drivers=freedreno,swrast \
  -Dvulkan-layers=device-select \
  -Dgallium-va=disabled \
  -Dgallium-mediafoundation=disabled \
  -Dgles1=enabled \
  -Dgles2=enabled \
  -Dopengl=true \
  -Dgbm=enabled \
  -Dglx=dri \
  -Degl=enabled \
  -Dglvnd=enabled \
  -Dllvm=enabled \
  -Dshared-llvm=enabled \
  -Dspirv-tools=enabled \
  -Ddisplay-info=enabled \
  -Dlibunwind=enabled \
  -Dlmsensors=enabled \
  -Dvalgrind=disabled \
  -Dandroid-libbacktrace=disabled \
  -Dbuild-tests=false \
  -Dshader-cache=enabled
%meson_build

%install
rm -rf %{buildroot}
%meson_install
ln -sf libGLX_mesa.so.0 %{buildroot}%{_libdir}/libGLX_system.so.0
rm -f %{buildroot}%{_libdir}/libEGL_mesa.so
rm -f %{buildroot}%{_libdir}/libGLX_mesa.so

%files -n mesa-filesystem
%license licenses/MIT docs/license.rst
%dir %{_libdir}/dri
%dir %{_datadir}/drirc.d

%files -n mesa-libgbm
%{_libdir}/libgbm.so.1*

%files -n mesa-libgbm-devel
%{_includedir}/gbm.h
%{_includedir}/gbm_backend_abi.h
%{_libdir}/libgbm.so
%{_libdir}/pkgconfig/gbm.pc

%files -n mesa-libEGL
%{_datadir}/glvnd/egl_vendor.d/50_mesa.json
%{_libdir}/libEGL_mesa.so.0*

%files -n mesa-libEGL-devel
%{_includedir}/EGL/eglext_angle.h
%{_includedir}/EGL/eglmesaext.h

%files -n mesa-libGL
%{_libdir}/libGLX_mesa.so.0*
%{_libdir}/libGLX_system.so.0

%files -n mesa-libGL-devel
%{_includedir}/GL/internal/dri_interface.h
%{_libdir}/pkgconfig/dri.pc

%files -n mesa-dri-drivers
%{_libdir}/libgallium-*.so
%{_libdir}/gbm/dri_gbm.so
%{_libdir}/dri/*.so
%{_datadir}/drirc.d/00-mesa-defaults.conf
%{_datadir}/drirc.d/00-msm-defaults.conf
%{_datadir}/drirc.d/00-virtio_gpu-defaults.conf
%{_datadir}/drirc.d/00-zink-defaults.conf

%files -n mesa-vulkan-drivers
%{_libdir}/libvulkan_chromavk.so
%{_libdir}/libvulkan_lvp.so
%{_libdir}/libVkLayer_MESA_device_select.so
%{_datadir}/drirc.d/00-lavapipe-defaults.conf
%{_datadir}/drirc.d/00-turnip-defaults.conf
%{_datadir}/vulkan/icd.d/chromavk_icd.%{_arch}.json
%{_datadir}/vulkan/icd.d/lvp_icd.%{_arch}.json
%{_datadir}/vulkan/implicit_layer.d/VkLayer_MESA_device_select.json

%changelog
* Sun Dec 20 2026 ChromaOS Team <dev@code002.xyz> - 27.0.0-10.chromaos
- Sync Mesa to 27.0.0-devel and brand Adreno Vulkan driver as ChromaVK
- Enable shaderFloat64, float32 atomics, EXT_shader_atomic_float2,
  EXT_depth_bias_control, KHR_maintenance11, KHR_copy_memory_indirect,
  and MESA_image_alignment_control
