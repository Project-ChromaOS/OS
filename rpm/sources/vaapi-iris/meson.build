project(
    'chromaos-vaapi-iris',
    'c',
    version: '1.0.0',
    license: 'MIT',
    default_options: [
        'c_std=gnu11',
        'warning_level=2',
    ],
)

cc = meson.get_compiler('c')

dep_libva = dependency('libva', version: '>= 1.20.0')
dep_libdrm = dependency('libdrm')
dep_threads = dependency('threads')

driverdir = get_option('driverdir')
if driverdir == ''
    driverdir = dep_libva.get_variable(pkgconfig: 'driverdir', default_value: get_option('libdir') / 'dri')
endif

shared_module(
    'msm_drv_video',
    sources: [
        'driver.c',
        'surface.c',
        'h264_bitstream.c',
        'hevc_bitstream.c',
        'v4l2_dec.c',
        'v4l2_enc.c',
        'vpp.c',
    ],
    name_prefix: '',
    dependencies: [dep_libva, dep_libdrm, dep_threads],
    gnu_symbol_visibility: 'hidden',
    install: true,
    install_dir: driverdir,
)
