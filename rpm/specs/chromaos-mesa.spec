%global debug_package %{nil}
%global _lto_cflags %{nil}
%global __meson_auto_features auto
%global mesa_commit c2d46a57663d350251897cd992104dee64c81ff7

Name:           chromaos-mesa
Version:        27.0.7
Release:        1.chromaos%{?dist}
Summary:        ChromaOS Mesa 27.0 graphics stack with ChromaVK Adreno Vulkan driver
License:        GPL-3.0-or-later AND MIT AND BSD-3-Clause AND SGI-B-2.0
URL:            https://github.com/Project-ChromaOS/Mesa-Chromaos
ExclusiveArch:  aarch64

Source0:        mesa-%{mesa_commit}.tar.bz2
Source1:        chromaos-mesa-rust-crates.tar.gz
Patch0:         0001-chromavk-27.0.patch

BuildRequires:  bindgen-cli
BuildRequires:  bison
BuildRequires:  bzip2
BuildRequires:  clang-devel
BuildRequires:  flex
BuildRequires:  gcc
BuildRequires:  gcc-c++
BuildRequires:  glslang
BuildRequires:  libclc
BuildRequires:  libclc-spirv
BuildRequires:  libglvnd-core-devel
BuildRequires:  libglvnd-devel >= 1:1.3.2
BuildRequires:  llvm-devel
BuildRequires:  lm_sensors-devel
BuildRequires:  meson
BuildRequires:  ninja-build
BuildRequires:  opencl-headers
BuildRequires:  patch
BuildRequires:  python3
BuildRequires:  python3-mako
BuildRequires:  python3-packaging
BuildRequires:  python3-pyyaml
BuildRequires:  rust
BuildRequires:  rust-std-static
BuildRequires:  spirv-llvm-translator-devel
BuildRequires:  vulkan-headers
BuildRequires:  pkgconfig(OpenCL)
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

%package -n mesa-libOpenCL
Summary:        Mesa RustiCL OpenCL 3.1 runtime driver for ChromaOS
Requires:       mesa-dri-drivers%{?_isa} = %{version}-%{release}
Requires:       libOpenCL.so.1()(64bit)
Requires:       libclc
Requires:       libclc-spirv

%description -n mesa-libOpenCL
Mesa 27.0 RustiCL OpenCL 3.1 runtime implementation for Qualcomm Adreno GPUs
with freedreno enabled by default.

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
tar -xf %{SOURCE1} -C subprojects

%build
if ! pkg-config --exists libclc; then
  _clc_pc_dir="$PWD/clc-pkgconfig"
  mkdir -p "$_clc_pc_dir"
  _res_dir="$(clang --print-resource-dir)"
  _clc_ver="$(rpm -q --qf '%%{VERSION}' libclc 2>/dev/null || echo 23.1.6)"
  cat > "$_clc_pc_dir/libclc.pc" <<EOF
prefix=%{_prefix}
libexecdir=${_res_dir}/lib

Name: libclc
Description: Library requirements of the OpenCL C programming language
Version: ${_clc_ver}
EOF
  export PKG_CONFIG_PATH="${_clc_pc_dir}${PKG_CONFIG_PATH:+:$PKG_CONFIG_PATH}"
fi
%meson \
  -Db_ndebug=true \
  -Dplatforms=x11,wayland \
  -Dgallium-drivers=freedreno,llvmpipe,virgl,zink \
  -Dvulkan-drivers=freedreno,swrast \
  -Dvulkan-layers=device-select \
  -Dgallium-rusticl=true \
  -Dgallium-rusticl-enable-drivers=freedreno \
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
rm -f %{buildroot}%{_libdir}/libRusticlOpenCL.so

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

%files -n mesa-libOpenCL
%dir %{_sysconfdir}/OpenCL
%dir %{_sysconfdir}/OpenCL/vendors
%{_sysconfdir}/OpenCL/vendors/rusticl.icd
%{_libdir}/libRusticlOpenCL.so.1*

%changelog
* Tue Dec 29 2026 ChromaOS Team <dev@code002.xyz> - 27.0.7-1.chromaos
- Release ChromaVK 27.0.7 (VK_MAKE_VERSION(27, 0, 7)) cutting 1080p neural SR
  inference time nearly 2x (11.14 ms -> 5.75 ms full / 3.26 ms @ INTERVAL=2)
  with zero neural backbone changes:
  - prism_conv (v7): sliding 4-element row register window for k==3, s==1
    (cuts smem LDS reads from 36 -> 16 per input layer, 2.25x less LDS traffic)
    and batched 8-layer cooperative LDS weight caching for k==1 pointwise+
    upsample+concat layers (64x fewer global SSBO weight reads)
  - tu_prism: aspect-preserving mobile neural SR grid cap (~184K px: 576x320
    for 16:9 480p/540p/720p, 528x352 for 3:2 640p/720p; overridable via
    PRISM_NN_RES) pairing with PRSN v8's 2x2 Sub-Pixel HR decoder (>1152x640 HR)
  - Verified on Adreno 830 @ 1100 MHz (540p->1080p, 400f sustained, NO_GPU_FAULTS):
    1x SR 5.75 ms (P99 5.85 ms, 4.93 W), 2x MFG 7.48 ms (FG 1.73 ms, 6.41 W),
    3x MFG 8.89 ms (FG 1.57 ms/sub, 6.19 W), 4x MFG 10.45 ms (FG 1.56 ms/sub, 7.54 W)

* Tue Dec 29 2026 ChromaOS Team <dev@code002.xyz> - 27.0.6-1.chromaos
- Release ChromaVK 27.0.6 (VK_MAKE_VERSION(27, 0, 6)) with full P0+P1 PRISM
  pipeline parity upgrade (unchanged PRSN v8 + PRFG v1 neural backbones):
  - True cross-frame dual-depth anti-disocclusion (u_currDepth vs u_prevDepth)
    and 3x3 closest-foreground-depth MV dilation (reverse-Z DEPTH_INVERTED
    aware) in prism_tsr_sr (v9), prism_nn_in_temporal (v2), and
    prism_fg_neural_comp (v2)
  - Adaptive per-pixel history accumulation & luma-instability weighting stored
    in hi_hist.a (SDR A2B10G10R10 2-bit-safe & HDR RGBA16F compatible)
  - Built-in auto-reactive translucency / emissive / particle mask suppressing
    rain, spark, smoke, and hologram trails with zero extra compute passes
  - Native Track B independent Alpha UI overlay composite (slot 3,
    PRISM_FLAG_UI_OVERLAY) with HUD-less fallback and Track A static-HUD lock
  - Zero-reset Dynamic Resolution Scaling (DRS) preserving HR temporal history
    across arbitrary sw<=max_src_w, sh<=max_src_h resolution changes
  - PRFG v1 2.5x-3x GPU speedup via training-matched default grid (256x160 for
    2x, 224x144 for 3x/4x) and tighter compute-to-compute conv barriers, plus
    automatic gamescope process self-guard in tu_prism_device_init

* Mon Dec 28 2026 ChromaOS Team <dev@code002.xyz> - 27.0.5-1.chromaos
- Release ChromaVK 27.0.5 (VK_MAKE_VERSION(27, 0, 5)) with GPU-fence-synchronized
  glass-smooth PRISM-FG display pacing and low-contrast motion flow fix:
  - tu_prism: wait for GPU completion fence BEFORE starting display pacing clock
    in async pacer thread (eliminates 20-30ms Wayland drm_syncobj clumping and
    1:3 judder), force VK_PRESENT_MODE_FIFO_KHR when CHROMAPRISM_PACE=1 so
    kwin_wayland never drops paced FG frames via MAILBOX, add glass-to-glass
    cadence telemetry (glass=avg(min..max))
  - prism_flow / prism_fg_neural_comp: restrict staticHint lock to textured
    static HUD blocks (varC > 0.0008, zeroAvg < 0.010) and verify per-pixel
    invariance before bypassing neural FG composite so low-contrast walls/sand/
    roads interpolate smoothly instead of snapping at native FPS

* Mon Dec 28 2026 ChromaOS Team <dev@code002.xyz> - 27.0.4-1.chromaos
- Release ChromaVK 27.0.4 (VK_MAKE_VERSION(27, 0, 4)) with PRISM K2.5 Temporal-SR
  (PRSN v8) + Route F3 Dual-Mode Neural 2x/3x/4x MFG (PRFG v1):
  - prism_nn_in_temporal (v1): 12ch lossless 2x2 HR-subpixel temporal history
    packer (3x f16vec4) for PRSN v8 (368K params, 0.70 MB FP16)
  - prism_fg_flow_in / prism_fg_synth_in / prism_fg_neural_comp (v1): unified
    PRFG v1 neural frame generation (9L cached Track-A FlowHead + 11L SynthHead
    + single fused full-res composite with Track B HR HUD-less UI fast-path),
    natively supporting 2x / 3x / 4x MFG (+5.03 dB Track B, +3.68 dB Track A)

* Sun Dec 27 2026 ChromaOS Team <dev@code002.xyz> - 27.0.3-1.chromaos
- Release ChromaVK 27.0.3 (VK_MAKE_VERSION(27, 0, 3)) with 3x/4x Multi-Frame
  Generation (MFG) quality & efficiency overhaul:
  - prism_fg_warp (v5): fuse Track B HUD-less 1:1 HR UI stamping directly into
    the warp pass (eliminates separate full-res pipe_fg_ui pass + barrier per
    generated frame), add 3x/4x alpha-aware asymmetric anti-ghosting, temporally-
    nearer disocclusion anchor, and zero-bandwidth Wave64 2x2 quad micro-contrast
    restoration with neighbor gating (eliminates 3x sharpness pulsing)
  - prism_fg_dilate (v2): extend Wave64 subgroupShuffle dilation to 3x3 + +-2
    cross (12 neighbors, +-32 dst px coverage) and reuse flow_dilated across all
    3x/4x sub-frames of the same real frame
  - tu_prism: batch-submit all FG sub-frames back-to-back before present, add
    Track B hard scene-cut guard (zero warped cut frames), auto-resolve PRISM
    model paths inside Steam Pressure Vessel containers (/run/host/usr/... and
    ~/.local/share/chromaos/prism/), and lower automatic NN SR 576x384 threshold
    to >= 960x640
  - 00-turnip-defaults.conf: remove default tu_split_indexed_draws WFI stalls on
    Cyberpunk2077.exe (remains opt-in via TU_DIAGNOSTIC_SPLIT_INDEXED=1)

* Sun Dec 27 2026 ChromaOS Team <dev@code002.xyz> - 27.0.2-1.chromaos
- Release ChromaVK 27.0.2 (VK_MAKE_VERSION(27, 0, 2)) synced to upstream Mesa
  c2d46a57663d350251897cd992104dee64c81ff7 (267 upstream commits) plus 17
  curated Adreno 830 / UE5 / IR3 / memory fixes ported from Droid-Deck/Drivers:
  - tu/a830: split long indexed triangle-list draws (6144-index chunks + WFI)
    for Cyberpunk2077.exe to fix Adreno 830 RBBM/GPC GPU hang (Mesa #17166)
  - tu/a8xx: RB_RESOLVE_CR_CNTL=1, VS/PS SP hysteresis, GRAS_LRZ_COLOR_COMP_MASK,
    GRAS_LRZ_CNTL reset after flush, SP_GFX/CS_BINDLESS_INVALIDATE, cube map
    direction sanitization
  - nir/tu/ir3: 32-bit offset wrap in nir_lower_explicit_io (UE5 Nanite SSBOs),
    flush before suspended dynamic render pass chains (UE5 Nanite/VSM),
    uniform subgroupShuffle broadcast + mixed divergent lowering, re-emit
    dynamic draw state after static pipelines, early-Z for safe FragDepth
    directions without LRZ
  - tu/memory: serialize retained LTO NIR, release oversized CS BOs on reset,
    100ms MemAvailable cache + 1/8 RAM system reserve, return unused pipeline/
    shader suballocator tail memory
  - upstream c2d46a57: userspace IOVA allocation / FD_BO_NO_VMA / coarse-grain
    SVM, SSBO range emulation (TLOU2 Remastered / AC Syndicate / Ubisoft Anvil),
    VS state invalidation for indirect driver_params UBO, QCTDD04741152 fix,
    rusticl SPV_KHR_float_controls2 & SPV_INTEL_fp_fast_math_mode

* Sun Dec 27 2026 ChromaOS Team <dev@code002.xyz> - 27.0.0-34.chromaos
- Add PRISM K2 neural super-resolution support: PRSN v6 (PRISM K2 Pro 600K, 19L)
  and PRSN v7 (PRISM K2-Flash 367K, 16L, 4.85x lower FLOPs) with True 2x2
  Sub-Pixel HR residual decoder (PRISM_FLAG_NN_SUBPIXEL_HR, 3 fetches vs 10-14)
- Optimize prism_conv.comp (v6): low-register 16x16 WG + cooperative LDS weight
  caching + branch-free k==1 pointwise+upsample fast path (-24% Adreno 830 ms)
- Fix Track B HUD-less HR pipeline in prism_tsr_sr.comp (v8) & prism_fg_ui.comp
  (v2): keep 100% K2+TSR HR in hi_hist (only substitute Catmull-Rom5 hudless
  under UI pixels), skip hudless history blend on UI pixels, and stamp 1:1 HR
  super-resolved UI onto FG frames instead of raw LR bilinear
- Fix GPU hang / use-after-free sync races: drain active PRISM/FG fences in
  tu_prism_on_destroy_image and tu_prism_DestroySwapchainKHR, call ResetFences
  in prism_wait_all_slots_locked, and upgrade hi_hist/depth_hist barriers to
  ALL_COMMANDS_BIT
- Prioritize prism_k2_flash_fp16.bin -> prism_k2_pro_600k_fp16.bin ->
  prism_k1_flash_fp16.bin in default model lookup

* Sat Dec 26 2026 ChromaOS Team <dev@code002.xyz> - 27.0.0-33.chromaos
- Replace unconditional PACE=2 inline clock_nanosleep with adaptive cap-locked pacing that drops sleep to 0 ms immediately on CPU/GPU-bound or drifting frames (preventing synchronous sleep from compounding crowded-scene drops)
- Log actual per-frame inline sleep duration (sleep=%.1fms) in PRISM stats

* Sat Dec 26 2026 ChromaOS Team <dev@code002.xyz> - 27.0.0-32.chromaos
- Add PRISM Track B HUD-less interpolation and UI diff overlay
  (prism_fg_ui.comp: zero imageLoad, zero extra VRAM, zero game image
  layout transitions; copies pure HUD-less history into hi_hist[cur] and
  stamps crisp UI pixels where |withHud - hudless| > 0.025 onto FG output)

* Sat Dec 26 2026 ChromaOS Team <dev@code002.xyz> - 27.0.0-31.chromaos
- Add PRISM Track B zero-copy sentinel tag bridge (tu_CmdCopyImage2
  2041x1 tag hook + tu_DestroyImage deferred view cleanup) so DX12 FFX
  FG shim feeds real engine motion vectors and inverted depth straight
  into ChromaVK PRISM (skips optical flow; CP2077 GPU 85% -> 73%,
  CPU 103.8C -> 98.4C, skip=1/2580)
- Add PRISM_FLAG_DEPTH_INVERTED support in prism_fg_dilate.comp and
  prism_fg_warp.comp for reverse-Z [1..0] games like Cyberpunk 2077

* Sat Dec 26 2026 ChromaOS Team <dev@code002.xyz> - 27.0.0-30.chromaos
- Fix PRISM FG drop rate (53%-76% -> 100%, skip=0): reserve extra spare
  swapchain images (auto_fg + 1, capped at 8) and use 6ms AcquireNextImage
  timeout instead of 0
- Double-buffer PRISM auto submit command buffers, fences, and FG semaphores
  to eliminate per-frame synchronous CPU fence stalls (chromart-bench 63.7 -> 72.0 FPS)
- Add frame pacing between generated and real frames (CHROMAPRISM_PACE=2
  default inline clock_nanosleep for deadlock-free X11/gamescope pacing;
  =1 async pacer thread for Wayland; =0 disabled) and log skip/pace/dt stats
- Port AMD FidelityFX SDK FSR 3.1 (MIT) optical flow and frame interpolation
  algorithms into PRISM shaders: wide multi-scale search with symmetric bias,
  4-neighbor coarse competition with dense 4x4 fine refine, static-HUD lock,
  exact 3x3 geometric medoid filter, sub-pixel dilation noise floor,
  NormalizedDot3 similarity, and single-sided OOB disocclusion handling

* Sat Dec 26 2026 ChromaOS Team <dev@code002.xyz> - 27.0.0-29.chromaos
- Fix 231x-284x morton_sort regression on Adreno 830: use subgroupShuffleXor
  in runtime morton_sort.comp and fold shuffle(val, gl_SubgroupInvocationID ^
  uniform_mask) to shuffle_xor in ir3_lower_subgroups.c (single-cycle shfl.xor
  instead of 64-iteration make_shuffle_uniform loop)
- Subgroup-reduce min_bounds/max_bounds in runtime BVH leaf.h (128x fewer
  serialized global atomics)
- Pack encode.comp internal node writes into uvec4 stores and replace spin-loop
  AcquireRelease barrier with atomicLoad(Acquire|MakeVisible) and Release publish
- Bump MAX_STACK_DEPTH_RT from 4 to 8 and guard find_lsb(0) underflow in
  tu_nir_lower_ray_query.cc (Cyberpunk 2077 1280x800 DXR 1.2 @ 734 MHz:
  avg 4.55 -> 9.76 FPS, min 1.16 -> 4.81 FPS, outdoor RT ~800 -> 173 ms)
* Sat Dec 26 2026 ChromaOS Team <dev@code002.xyz> - 27.0.0-28.chromaos
- Add early low-IOVA fsr_shadow_bo (< 0x108000000) and CP_MEMCPY relocation in
  tu_renderpass_begin for all FSR attachments to eliminate Adreno 830 UCHE PLVL=1
  read translation faults (0x12cxxxxxx and >= 0x140000000)
- Fix BVH copy.comp bvh_ptr/self_ptr relocation on TU_COPY_MODE_COPY, header.comp
  serialization_size, and tu_query_pool.cc CP_MEM_TO_MEM cache flush before ME read
- Default compress_leaves to off (TU_COMPRESS_LEAVES=1 opt-in) and remove in-place
  replace_self parent-child race in compress_leaves.comp (avoids rb 2 hangchecks)
- Fix DXR 1.2 monolithic RT compilation OOM/crashes (tu_rt_compile_mtx,
  malloc_trim, descriptor-heap layout, stage NIR release, local-first library
  indexing, load_global_constant*, nir_deref guards, O(B) ir3_legalize opt_jump)
- Fix tu_prism AcquireNextImage/QueuePresent VK_SUBOPTIMAL_KHR handling and
  cleanup wait on auto_fg_fence for proxy swapchains
* Fri Dec 25 2026 ChromaOS Team <dev@code002.xyz> - 27.0.0-27.chromaos
- Wire CHROMAPRISM_FG (2x/3x/4x) into tu_prism_QueuePresentKHR for both
  cross-resolution swapchain proxy and same-resolution modes
- Auto-bump swapchain minImageCount, acquire spare frames non-blocking
  (timeout=0), use per-swapchain-image present semaphores (auto_pres_sem[8]),
  and use SDR A2B10G10R10 (RGBA16F for HDR) for auto-intercept buffers
* Fri Dec 25 2026 ChromaOS Team <dev@code002.xyz> - 27.0.0-26.chromaos
- Switch default PRISM neural model lookup to PRISM K1 Flash
  (/usr/share/chromaos/prism/prism_k1_flash_fp16.bin, fallback to multi_400k)
* Fri Dec 25 2026 ChromaOS Team <dev@code002.xyz> - 27.0.0-25.chromaos
- Upgrade VK_CHROMA_prism frame generation to FSR 3.0-inspired FG v2:
  2-level hierarchical optical flow with static-HUD block lock, 64-bin
  Gaussian-smoothed luma histogram scene-cut detector, Wave64 shuffle
  texelFetch MV dilation, dual-candidate reverse-MV disocclusion handling,
  and indirect tile-only multi-level inpainting pyramid
- Fix PRISM_FLAG_MV_FLIP_Y / PRISM_FLAG_MV_IN_PIXELS handling in fg_warp
- Optimize fg_warp to Wave64 ballot-only single-lane pyr0 store (6 full regs,
  32 max_waves, 0 loops), parallel Track A fetches, Track B flat-MV skip,
  FP16-safe pixel-center snapping, DEVICE_LOCAL indirect buffer, merged
  barriers, and automatic SDR A2B10G10R10/RGBA8 internal buffers (RGBA16F HDR)
* Fri Dec 25 2026 ChromaOS Team <dev@code002.xyz> - 27.0.0-24.chromaos
- Add A8xx HYBRID_Z FlexRender mode (depth/stencil in GMEM, color in SYSMEM
  with 128 KiB/CCU color CCU and full SYSMEM VPC; FurMark 1080p 2103 -> 2566)
- Default A8xx autotune to PROFILED and bypass legacy trig workaround on gen >= 8
- Optimize nir_atan via Estrin's scheme (FMA depth 5 -> 3)
- Add compute ray-query zero-bank-conflict SoA LDS stack retry and packed TLAS
  instance bit forwarding in BVH copy/encode/refit
* Thu Dec 24 2026 ChromaOS Team <dev@code002.xyz> - 27.0.0-23.chromaos
- Add built-in VK_CHROMA_prism extension (TSR, 2x/4x MFG, async prismd NPU hook)
- Support PRSN v2-v5 FP16 neural GI residual weights with 5-tap depth+RGB bilateral
- Default model lookup includes /usr/share/chromaos/prism/prism_dlss5_multi_400k_fp16.bin
* Thu Dec 24 2026 ChromaOS Team <dev@code002.xyz> - 27.0.0-22.chromaos
- Add fast 1-workgroup shared-memory in-place TLAS AABB refit (tlas_refit.comp)
  for TLAS MODE_UPDATE (<= 512 instances, src==dst), preserving PLOC tree topology
  and skipping unchanged static instances (36.5x faster TLAS refit: 0.95 -> 0.026 ms,
  PSNR 101.09 dB vs full rebuild, TU_NO_TLAS_REFIT=1 opt-out)
- Use MAX_STACK_DEPTH_RT=4 for RT pipeline traceRay calls (+8.4% PathTrace speed,
  bit-exact SHA256) while keeping MAX_STACK_DEPTH=8 for inline rayQuery
- Merge TLAS instance descriptor bvh_ptr + custom_instance_index +
  sbt_offset_and_flags into a single 128-bit uvec4 load during traversal
* Thu Dec 24 2026 ChromaOS Team <dev@code002.xyz> - 27.0.0-21.chromaos
- Implement clean-room 2/3/4-triangle lossless compressed BLAS leaf encoder
  (compress_leaves.comp post-encode pass, shared-edge strip chaining, single emit site)
- Pack (geometry_id << 24) | primitive_id in BLAS leaf IDs via TU_INSTANCE_PACKED_ID
  to eliminate per-hit geometry_id global memory loads on non-OMM/non-data-access BLASes
- Verified bit-exact SHA256 renders, 0 VVL errors, 0 GPU faults, and up to 4x leaf
  ray-triangle throughput on Adreno 830 silicon (TU_NO_COMPRESS_LEAVES=1 opt-out)
* Thu Dec 24 2026 ChromaOS Team <dev@code002.xyz> - 27.0.0-20.chromaos
- Deduplicate RT traversal to single shared trav_pc across traceRay and SER hit objects
- Eliminate OMM branch/decode overhead when KHR_opacity_micromap is not enabled
- Tune ray_query MAX_STACK_DEPTH=8 (optimal 16 full / 12 max_waves on Adreno 830)
- Remove dead function_temp variables before explicit IO in tu_preprocess_rt_stage (16x-130x smaller RT stack)
- Pack SER ho_trace_res from 16 to 11 scalars (dropping unused tlas_u and padding)
* Thu Dec 24 2026 ChromaOS Team <dev@code002.xyz> - 27.0.0-19.chromaos
- Implement shaderSharedInt64Atomics via LDS striped spinlock lowering
  (deadlock-free SIMT cmpxchg loop covering all 10 64-bit shared atomic ops)
- Implement sparseResidencyImage3D across FDL/TU (cpp=1/2/4/8/16 block shapes,
  3D mip tails, Z-slice sparse binds); keep sparseResidencyStandard3DBlockShape
  honestly false due to Adreno TILE6_3 4 KiB macrotile geometry
- Implement fullyCoveredFragmentShaderInputVariable (SPV_EXT_fragment_fully_covered)
  using entry-block hoisted noperspective barycentric fine derivatives
- Enable VK_EXT_fragment_shader_interlock (pixel/sample ordered & unordered) via
  FLUSH_PER_OVERLAP_AND_OVERWRITE (sysmem), FLUSH_PER_OVERLAP (GMEM), and forced
  LRZ disable (270 device extensions without MSM_PARAM_USERPTR; 271 with it)
- Report ChromaVK Vulkan driverVersion as 27.0.1 (VK_MAKE_VERSION(27, 0, 1))
  instead of Mesa -devel fallback 26.99.99

* Thu Dec 24 2026 ChromaOS Team <dev@code002.xyz> - 27.0.0-18.chromaos
- Fix VK_KHR_ray_tracing_pipeline and SER rt_ho_execute_shader ignoring
  SpvRayFlagsSkipClosestHitShaderKHRMask, which caused shadow-ray infinite
  recursion, fiber-stack overflow, GPU hangs, and BR_SP page faults
- Promote hoisted RT stage system values via nir_lower_vars_to_ssa before
  nir_lower_vars_to_explicit_types to eliminate unnecessary global scratch spills
- Add ACCESS_CAN_REORDER, exact struct alignment hints, and coalesced SBT/raygen
  table loads across tu_pipeline_rt.cc and tu_nir_lower_ray_query.cc

* Tue Dec 22 2026 ChromaOS Team <dev@code002.xyz> - 27.0.0-17.chromaos
- Implement VK_EXT_shader_long_vector (SPV_EXT_long_vector, maxVectorComponents = 1024)
- Implement VK_EXT_shader_subgroup_partitioned and VK_NV_shader_subgroup_partitioned
  (VK_SUBGROUP_FEATURE_PARTITIONED_BIT_EXT)
- Implement VK_NV_raw_access_chains (SPV_NV_raw_access_chains) with power-of-two aligned
  SSBO lowering and unaligned 8-bit access splitting (270 device extensions on Adreno 830)

* Mon Dec 21 2026 ChromaOS Team <dev@code002.xyz> - 27.0.0-16.chromaos
- Implement VK_EXT_device_generated_commands on Adreno 830 (compute dispatch,
  graphics draw/drawCount/VB/IB/PC/IES, conditional rendering, and A830 Mesh/Task DGC)
- Implement VK_KHR_fragment_shader_barycentric, VK_KHR_opacity_micromap, and
  VK_EXT/NV_ray_tracing_invocation_reorder on Adreno 830
- Complete Mesh shader derivatives, FSR, and multiview; enable storageInputOutput16,
  independentResolve/independentResolveNone, and A830 32-wave compute limit

* Mon Dec 21 2026 ChromaOS Team <dev@code002.xyz> - 27.0.0-15.chromaos
- Implement native Adreno 830 AQE VK_EXT_mesh_shader (task/mesh, perprimitiveEXT,
  custom/auto gl_PrimitiveID, gl_Layer/ViewportIndex/CullPrimitive, indirect, queries, GPL)
- Enable VK_KHR_ray_tracing_pipeline, VK_KHR_ray_tracing_position_fetch, and
  VK_EXT_pipeline_library_group_handles (261 device extensions on Adreno 830)
- Add VK_CODE002_chromavk_origin and Option B authorship provenance markers

* Sun Dec 20 2026 ChromaOS Team <dev@code002.xyz> - 27.0.0-14.chromaos
- Implement Batch 1-4 Vulkan 1.4 extensions (256 device extensions on Adreno 830)
- Fix VK_EXT_shader_tile_image draw-to-draw CCU-to-GMEM coherency and static RP D/S handling
- Fix VK_EXT_depth_range_unrestricted A8XX hardware viewport Z-clamp override
- Clamp vkGetDeviceFaultDebugInfoKHR output writes cleanly and point URL to Mesa-Chromaos

* Sun Dec 20 2026 ChromaOS Team <dev@code002.xyz> - 27.0.0-13.chromaos
- Enable RustiCL software cl_khr_fp64 by default on soft-fp64 Gallium drivers
  without requiring RUSTICL_FEATURES=fp64

* Sun Dec 20 2026 ChromaOS Team <dev@code002.xyz> - 27.0.0-12.chromaos
- Enable VK_KHR_shader_bfloat16, VK_KHR_cooperative_matrix (including
  shaderBFloat16CooperativeMatrix), and VK_EXT_descriptor_heap on ChromaVK
- Fix Wayland XB30 (R10G10B10X2_UNORM) UBWC presentation and resolve path
- Enable software cl_khr_fp64 (single-rounded IEEE-754 fma) and report
  CL_LOCAL local memory type in RustiCL OpenCL 3.1

* Sun Dec 20 2026 ChromaOS Team <dev@code002.xyz> - 27.0.0-11.chromaos
- Enable EXT_external_memory_host (with msm GEM userptr zero-copy),
  EXT_post_depth_coverage, EXT_blend_operation_advanced, KHR_maintenance10,
  and KHR_copy_memory_indirect on ChromaVK (Adreno 830)
- Enable RustiCL OpenCL 3.1 (mesa-libOpenCL subpackage, freedreno default)

* Sun Dec 20 2026 ChromaOS Team <dev@code002.xyz> - 27.0.0-10.chromaos
- Sync Mesa to 27.0.0-devel and brand Adreno Vulkan driver as ChromaVK
- Enable shaderFloat64, float32 atomics, EXT_shader_atomic_float2,
  EXT_depth_bias_control, KHR_maintenance11, KHR_copy_memory_indirect,
  and MESA_image_alignment_control
