#include "iris_va.h"
#include <stdlib.h>
#include <string.h>
#include <unistd.h>
#include <fcntl.h>
#include <errno.h>
#include <sys/ioctl.h>
#include <sys/mman.h>
#include <xf86drm.h>
#include <drm/drm.h>
#include <drm/drm_fourcc.h>
#include <drm/msm_drm.h>
#include <linux/dma-buf.h>

static const VAImageFormat g_image_formats[] = {
    {
        .fourcc = VA_FOURCC_NV12,
        .byte_order = VA_LSB_FIRST,
        .bits_per_pixel = 12,
    },
    {
        .fourcc = VA_FOURCC_I420,
        .byte_order = VA_LSB_FIRST,
        .bits_per_pixel = 12,
    },
    {
        .fourcc = VA_FOURCC_YV12,
        .byte_order = VA_LSB_FIRST,
        .bits_per_pixel = 12,
    },
    {
        .fourcc = VA_FOURCC_P010,
        .byte_order = VA_LSB_FIRST,
        .bits_per_pixel = 24,
    },
    {
        .fourcc = VA_FOURCC_BGRA,
        .byte_order = VA_LSB_FIRST,
        .bits_per_pixel = 32,
        .depth = 32,
        .red_mask = 0x00ff0000,
        .green_mask = 0x0000ff00,
        .blue_mask = 0x000000ff,
        .alpha_mask = 0xff000000,
    },
    {
        .fourcc = VA_FOURCC_RGBA,
        .byte_order = VA_LSB_FIRST,
        .bits_per_pixel = 32,
        .depth = 32,
        .red_mask = 0x000000ff,
        .green_mask = 0x0000ff00,
        .blue_mask = 0x00ff0000,
        .alpha_mask = 0xff000000,
    },
    {
        .fourcc = VA_FOURCC_BGRX,
        .byte_order = VA_LSB_FIRST,
        .bits_per_pixel = 32,
        .depth = 24,
        .red_mask = 0x00ff0000,
        .green_mask = 0x0000ff00,
        .blue_mask = 0x000000ff,
    },
    {
        .fourcc = VA_FOURCC_RGBX,
        .byte_order = VA_LSB_FIRST,
        .bits_per_pixel = 32,
        .depth = 24,
        .red_mask = 0x000000ff,
        .green_mask = 0x0000ff00,
        .blue_mask = 0x00ff0000,
    },
};

static bool is_rgb32_fourcc(uint32_t fc)
{
    return fc == VA_FOURCC_BGRA || fc == VA_FOURCC_RGBA ||
           fc == VA_FOURCC_BGRX || fc == VA_FOURCC_RGBX;
}

static const VAImageFormat *find_image_format(uint32_t fc)
{
    size_t n = sizeof(g_image_formats) / sizeof(g_image_formats[0]);
    for (size_t i = 0; i < n; i++) {
        if (g_image_formats[i].fourcc == fc)
            return &g_image_formats[i];
    }
    return &g_image_formats[0];
}

int iris_dmabuf_sync(int fd, bool start, bool write)
{
    if (fd < 0)
        return 0;
    struct dma_buf_sync sync = {0};
    sync.flags = (start ? DMA_BUF_SYNC_START : DMA_BUF_SYNC_END) |
                 (write ? DMA_BUF_SYNC_RW : DMA_BUF_SYNC_READ);
    return iris_xioctl(fd, DMA_BUF_IOCTL_SYNC, &sync);
}

static bool alloc_surface_storage(iris_driver_data_t *d, iris_surface_t *s)
{
    s->gem_handle = 0;
    s->prime_fd = -1;
    s->cpu_ptr = NULL;
    s->owns_storage = true;
    s->drm_modifier = DRM_FORMAT_MOD_LINEAR;

    if (d->drm_fd >= 0) {
        struct drm_msm_gem_new req = {
            .size = s->size,
            .flags = MSM_BO_CACHED,
        };
        if (drmIoctl(d->drm_fd, DRM_IOCTL_MSM_GEM_NEW, &req) < 0) {
            req.flags = MSM_BO_WC;
            if (drmIoctl(d->drm_fd, DRM_IOCTL_MSM_GEM_NEW, &req) < 0)
                req.handle = 0;
        }
        if (req.handle != 0) {
            struct drm_prime_handle ph = {
                .handle = req.handle,
                .flags = DRM_CLOEXEC | DRM_RDWR,
            };
            if (drmIoctl(d->drm_fd, DRM_IOCTL_PRIME_HANDLE_TO_FD, &ph) == 0) {
                struct drm_msm_gem_info info = {
                    .handle = req.handle,
                    .info = MSM_INFO_GET_OFFSET,
                };
                if (drmIoctl(d->drm_fd, DRM_IOCTL_MSM_GEM_INFO, &info) == 0) {
                    void *p = mmap(NULL, s->size, PROT_READ | PROT_WRITE,
                                   MAP_SHARED, d->drm_fd, (off_t)info.value);
                    if (p != MAP_FAILED) {
                        s->gem_handle = req.handle;
                        s->prime_fd = ph.fd;
                        s->cpu_ptr = p;
                        return true;
                    }
                }
                close(ph.fd);
            }
            struct drm_gem_close cl = { .handle = req.handle };
            drmIoctl(d->drm_fd, DRM_IOCTL_GEM_CLOSE, &cl);
        }
    }

    /* Fallback: anonymous CPU buffer if DRM render node is unavailable */
    s->cpu_ptr = calloc(1, s->size);
    return s->cpu_ptr != NULL;
}

void iris_surface_free_slot(iris_driver_data_t *d, iris_surface_t *s)
{
    if (!s->in_use)
        return;

    if (s->cpu_ptr) {
        if (s->gem_handle || !s->owns_storage)
            munmap(s->cpu_ptr, s->size);
        else
            free(s->cpu_ptr);
        s->cpu_ptr = NULL;
    }
    if (s->prime_fd >= 0) {
        close(s->prime_fd);
        s->prime_fd = -1;
    }
    if (s->gem_handle && d->drm_fd >= 0) {
        struct drm_gem_close cl = { .handle = s->gem_handle };
        drmIoctl(d->drm_fd, DRM_IOCTL_GEM_CLOSE, &cl);
        s->gem_handle = 0;
    }
    memset(s, 0, sizeof(*s));
    s->prime_fd = -1;
}

VAStatus iris_QuerySurfaceAttributes(
    VADriverContextP ctx, VAConfigID config,
    VASurfaceAttrib *attrib_list, unsigned int *num_attribs)
{
    iris_driver_data_t *d = iris_drv(ctx);
    pthread_mutex_lock(&d->lock);
    iris_config_t *cfg = iris_get_config(d, config);
    pthread_mutex_unlock(&d->lock);
    if (!cfg)
        return VA_STATUS_ERROR_INVALID_CONFIG;

    if (cfg->entrypoint == VAEntrypointVideoProc) {
        static const uint32_t vpp_fmts[] = {
            VA_FOURCC_NV12,
            VA_FOURCC_P010,
            VA_FOURCC_BGRA,
            VA_FOURCC_RGBA,
            VA_FOURCC_BGRX,
            VA_FOURCC_RGBX,
        };
        const unsigned int nf = (unsigned int)(sizeof(vpp_fmts) / sizeof(vpp_fmts[0]));
        const unsigned int total = nf + 5U;
        if (!attrib_list) {
            *num_attribs = total;
            return VA_STATUS_SUCCESS;
        }
        if (*num_attribs < total) {
            *num_attribs = total;
            return VA_STATUS_ERROR_MAX_NUM_EXCEEDED;
        }
        unsigned int k = 0;
        for (unsigned int i = 0; i < nf; i++) {
            attrib_list[k++] = (VASurfaceAttrib){
                .type = VASurfaceAttribPixelFormat,
                .flags = VA_SURFACE_ATTRIB_GETTABLE | VA_SURFACE_ATTRIB_SETTABLE,
                .value = { .type = VAGenericValueTypeInteger, .value.i = (int)vpp_fmts[i] },
            };
        }
        attrib_list[k++] = (VASurfaceAttrib){
            .type = VASurfaceAttribMemoryType,
            .flags = VA_SURFACE_ATTRIB_GETTABLE | VA_SURFACE_ATTRIB_SETTABLE,
            .value = {
                .type = VAGenericValueTypeInteger,
                .value.i = VA_SURFACE_ATTRIB_MEM_TYPE_VA |
                           VA_SURFACE_ATTRIB_MEM_TYPE_DRM_PRIME |
                           VA_SURFACE_ATTRIB_MEM_TYPE_DRM_PRIME_2,
            },
        };
        attrib_list[k++] = (VASurfaceAttrib){
            .type = VASurfaceAttribMinWidth,
            .flags = VA_SURFACE_ATTRIB_GETTABLE,
            .value = { .type = VAGenericValueTypeInteger, .value.i = IRIS_MIN_WIDTH },
        };
        attrib_list[k++] = (VASurfaceAttrib){
            .type = VASurfaceAttribMaxWidth,
            .flags = VA_SURFACE_ATTRIB_GETTABLE,
            .value = { .type = VAGenericValueTypeInteger, .value.i = IRIS_MAX_WIDTH },
        };
        attrib_list[k++] = (VASurfaceAttrib){
            .type = VASurfaceAttribMinHeight,
            .flags = VA_SURFACE_ATTRIB_GETTABLE,
            .value = { .type = VAGenericValueTypeInteger, .value.i = IRIS_MIN_HEIGHT },
        };
        attrib_list[k++] = (VASurfaceAttrib){
            .type = VASurfaceAttribMaxHeight,
            .flags = VA_SURFACE_ATTRIB_GETTABLE,
            .value = { .type = VAGenericValueTypeInteger, .value.i = IRIS_MAX_HEIGHT },
        };
        *num_attribs = k;
        return VA_STATUS_SUCCESS;
    }

    uint32_t pixfmt = (cfg->rt_format == VA_RT_FORMAT_YUV420_10) ? VA_FOURCC_P010 : VA_FOURCC_NV12;
    const VASurfaceAttrib attrs[] = {
        {
            .type = VASurfaceAttribPixelFormat,
            .flags = VA_SURFACE_ATTRIB_GETTABLE | VA_SURFACE_ATTRIB_SETTABLE,
            .value = { .type = VAGenericValueTypeInteger, .value.i = (int)pixfmt },
        },
        {
            .type = VASurfaceAttribMemoryType,
            .flags = VA_SURFACE_ATTRIB_GETTABLE | VA_SURFACE_ATTRIB_SETTABLE,
            .value = {
                .type = VAGenericValueTypeInteger,
                .value.i = VA_SURFACE_ATTRIB_MEM_TYPE_VA |
                           VA_SURFACE_ATTRIB_MEM_TYPE_DRM_PRIME |
                           VA_SURFACE_ATTRIB_MEM_TYPE_DRM_PRIME_2,
            },
        },
        {
            .type = VASurfaceAttribMinWidth,
            .flags = VA_SURFACE_ATTRIB_GETTABLE,
            .value = { .type = VAGenericValueTypeInteger, .value.i = IRIS_MIN_WIDTH },
        },
        {
            .type = VASurfaceAttribMaxWidth,
            .flags = VA_SURFACE_ATTRIB_GETTABLE,
            .value = { .type = VAGenericValueTypeInteger, .value.i = IRIS_MAX_WIDTH },
        },
        {
            .type = VASurfaceAttribMinHeight,
            .flags = VA_SURFACE_ATTRIB_GETTABLE,
            .value = { .type = VAGenericValueTypeInteger, .value.i = IRIS_MIN_HEIGHT },
        },
        {
            .type = VASurfaceAttribMaxHeight,
            .flags = VA_SURFACE_ATTRIB_GETTABLE,
            .value = { .type = VAGenericValueTypeInteger, .value.i = IRIS_MAX_HEIGHT },
        },
    };
    unsigned int total = (unsigned int)(sizeof(attrs) / sizeof(attrs[0]));

    if (!attrib_list) {
        *num_attribs = total;
        return VA_STATUS_SUCCESS;
    }
    if (*num_attribs < total) {
        *num_attribs = total;
        return VA_STATUS_ERROR_MAX_NUM_EXCEEDED;
    }
    memcpy(attrib_list, attrs, sizeof(attrs));
    *num_attribs = total;
    return VA_STATUS_SUCCESS;
}

static int find_free_surface_slot(iris_driver_data_t *d)
{
    for (int i = 0; i < IRIS_MAX_SURFACES; i++) {
        if (!d->surfaces[i].in_use)
            return i;
    }
    return -1;
}

VAStatus iris_CreateSurfaces2(
    VADriverContextP ctx, unsigned int format,
    unsigned int width, unsigned int height,
    VASurfaceID *surfaces, unsigned int num_surfaces,
    VASurfaceAttrib *attrib_list, unsigned int num_attribs)
{
    iris_driver_data_t *d = iris_drv(ctx);
    if (!surfaces || num_surfaces == 0)
        return VA_STATUS_ERROR_INVALID_PARAMETER;
    if (width == 0 || height == 0 || width > IRIS_MAX_WIDTH || height > IRIS_MAX_HEIGHT)
        return VA_STATUS_ERROR_RESOLUTION_NOT_SUPPORTED;
    if (format != VA_RT_FORMAT_YUV420 &&
        format != VA_RT_FORMAT_YUV420_10 &&
        format != VA_RT_FORMAT_RGB32)
        return VA_STATUS_ERROR_UNSUPPORTED_RT_FORMAT;

    uint32_t pixfmt = VA_FOURCC_NV12;
    if (format == VA_RT_FORMAT_YUV420_10)
        pixfmt = VA_FOURCC_P010;
    else if (format == VA_RT_FORMAT_RGB32)
        pixfmt = VA_FOURCC_BGRA;
    uint32_t mem_type = VA_SURFACE_ATTRIB_MEM_TYPE_VA;
    void *ext_desc = NULL;

    for (unsigned int i = 0; i < num_attribs; i++) {
        const VASurfaceAttrib *a = &attrib_list[i];
        switch (a->type) {
        case VASurfaceAttribPixelFormat:
            pixfmt = (uint32_t)a->value.value.i;
            if (pixfmt != VA_FOURCC_NV12 && pixfmt != VA_FOURCC_P010 &&
                !is_rgb32_fourcc(pixfmt))
                return VA_STATUS_ERROR_UNSUPPORTED_RT_FORMAT;
            break;
        case VASurfaceAttribMemoryType:
            mem_type = (uint32_t)a->value.value.i;
            break;
        case VASurfaceAttribExternalBufferDescriptor:
            ext_desc = a->value.value.p;
            break;
        default:
            break;
        }
    }

    pthread_mutex_lock(&d->lock);
    unsigned int created = 0;
    for (unsigned int n = 0; n < num_surfaces; n++) {
        int idx = find_free_surface_slot(d);
        if (idx < 0) {
            for (unsigned int k = 0; k < created; k++) {
                iris_surface_t *rs = iris_get_surface(d, surfaces[k]);
                if (rs)
                    iris_surface_free_slot(d, rs);
            }
            pthread_mutex_unlock(&d->lock);
            return VA_STATUS_ERROR_ALLOCATION_FAILED;
        }

        iris_surface_t *s = &d->surfaces[idx];
        memset(s, 0, sizeof(*s));
        s->in_use = true;
        s->id = IRIS_TAG_SURFACE | (uint32_t)(idx + 1);
        s->width = width;
        s->height = height;
        s->fourcc = pixfmt;
        s->rt_format = format;
        s->prime_fd = -1;
        s->status = VASurfaceReady;

        if (ext_desc && (mem_type == VA_SURFACE_ATTRIB_MEM_TYPE_DRM_PRIME_2 ||
                         mem_type == VA_SURFACE_ATTRIB_MEM_TYPE_DRM_PRIME_3)) {
            const VADRMPRIMESurfaceDescriptor *desc =
                (const VADRMPRIMESurfaceDescriptor *)ext_desc;
            if (desc->num_objects < 1 || desc->num_layers < 1 ||
                desc->objects[0].fd < 0) {
                memset(s, 0, sizeof(*s));
                for (unsigned int k = 0; k < created; k++) {
                    iris_surface_t *rs = iris_get_surface(d, surfaces[k]);
                    if (rs)
                        iris_surface_free_slot(d, rs);
                }
                pthread_mutex_unlock(&d->lock);
                return VA_STATUS_ERROR_INVALID_PARAMETER;
            }
            s->prime_fd = fcntl(desc->objects[0].fd, F_DUPFD_CLOEXEC, 3);
            if (s->prime_fd < 0) {
                memset(s, 0, sizeof(*s));
                for (unsigned int k = 0; k < created; k++) {
                    iris_surface_t *rs = iris_get_surface(d, surfaces[k]);
                    if (rs)
                        iris_surface_free_slot(d, rs);
                }
                pthread_mutex_unlock(&d->lock);
                return VA_STATUS_ERROR_ALLOCATION_FAILED;
            }
            s->owns_storage = false;
            s->drm_modifier = desc->objects[0].drm_format_modifier;
            if (is_rgb32_fourcc(pixfmt)) {
                s->stride = desc->layers[0].pitch[0] ? desc->layers[0].pitch[0] : IRIS_ALIGN(width * 4U, IRIS_STRIDE_ALIGN);
                s->uv_offset = 0;
                s->aligned_height = height;
                s->size = desc->objects[0].size ? desc->objects[0].size : (s->stride * s->aligned_height);
            } else {
                s->stride = desc->layers[0].pitch[0] ? desc->layers[0].pitch[0] : IRIS_ALIGN(width, IRIS_STRIDE_ALIGN);
                s->uv_offset = (desc->layers[0].num_planes > 1)
                    ? desc->layers[0].offset[1]
                    : (s->stride * IRIS_ALIGN(height, IRIS_HEIGHT_ALIGN));
                s->aligned_height = s->stride ? (s->uv_offset / s->stride) : IRIS_ALIGN(height, IRIS_HEIGHT_ALIGN);
                s->size = desc->objects[0].size ? desc->objects[0].size : (s->stride * s->aligned_height * 3U / 2U);
            }
            s->cpu_ptr = mmap(NULL, s->size, PROT_READ | PROT_WRITE, MAP_SHARED, s->prime_fd, 0);
            if (s->cpu_ptr == MAP_FAILED)
                s->cpu_ptr = NULL;
        } else {
            if (is_rgb32_fourcc(pixfmt)) {
                s->stride = IRIS_ALIGN(width * 4U, IRIS_STRIDE_ALIGN);
                s->aligned_height = height;
                s->uv_offset = 0;
                s->size = s->stride * s->aligned_height;
            } else {
                uint32_t w_al = IRIS_ALIGN(width, IRIS_STRIDE_ALIGN);
                s->stride = (pixfmt == VA_FOURCC_P010)
                    ? IRIS_ALIGN(w_al * 2U, IRIS_P010_STRIDE_ALIGN)
                    : w_al;
                s->aligned_height = IRIS_ALIGN(height, IRIS_HEIGHT_ALIGN);
                s->uv_offset = s->stride * s->aligned_height;
                s->size = s->uv_offset + (s->stride * s->aligned_height) / 2U;
            }
            if (!alloc_surface_storage(d, s)) {
                iris_surface_free_slot(d, s);
                for (unsigned int k = 0; k < created; k++) {
                    iris_surface_t *rs = iris_get_surface(d, surfaces[k]);
                    if (rs)
                        iris_surface_free_slot(d, rs);
                }
                pthread_mutex_unlock(&d->lock);
                return VA_STATUS_ERROR_ALLOCATION_FAILED;
            }
        }

        surfaces[created++] = s->id;
    }

    pthread_mutex_unlock(&d->lock);
    return VA_STATUS_SUCCESS;
}

VAStatus iris_CreateSurfaces(
    VADriverContextP ctx, int width, int height, int format,
    int num_surfaces, VASurfaceID *surfaces)
{
    if (width <= 0 || height <= 0 || num_surfaces <= 0)
        return VA_STATUS_ERROR_INVALID_PARAMETER;
    return iris_CreateSurfaces2(ctx, (unsigned int)format,
                                (unsigned int)width, (unsigned int)height,
                                surfaces, (unsigned int)num_surfaces,
                                NULL, 0);
}

VAStatus iris_DestroySurfaces(
    VADriverContextP ctx, VASurfaceID *surface_list, int num_surfaces)
{
    iris_driver_data_t *d = iris_drv(ctx);
    if (!surface_list || num_surfaces < 0)
        return VA_STATUS_ERROR_INVALID_PARAMETER;

    pthread_mutex_lock(&d->lock);
    for (int i = 0; i < num_surfaces; i++) {
        iris_surface_t *s = iris_get_surface(d, surface_list[i]);
        if (s)
            iris_surface_free_slot(d, s);
    }
    pthread_mutex_unlock(&d->lock);
    return VA_STATUS_SUCCESS;
}

VAStatus iris_SyncSurface2(
    VADriverContextP ctx, VASurfaceID surface, uint64_t timeout_ns)
{
    iris_driver_data_t *d = iris_drv(ctx);
    pthread_mutex_lock(&d->lock);
    iris_surface_t *s = iris_get_surface(d, surface);
    if (!s) {
        pthread_mutex_unlock(&d->lock);
        return VA_STATUS_ERROR_INVALID_SURFACE;
    }

    VAStatus st = VA_STATUS_SUCCESS;
    if (s->status == VASurfaceRendering && s->pending_ctx) {
        st = iris_dec_sync_surface(d, s->pending_ctx, s, timeout_ns);
    }
    pthread_mutex_unlock(&d->lock);
    return st;
}

VAStatus iris_SyncSurface(VADriverContextP ctx, VASurfaceID render_target)
{
    return iris_SyncSurface2(ctx, render_target, 2000000000ULL);
}

VAStatus iris_QuerySurfaceStatus(
    VADriverContextP ctx, VASurfaceID render_target, VASurfaceStatus *status)
{
    iris_driver_data_t *d = iris_drv(ctx);
    if (!status)
        return VA_STATUS_ERROR_INVALID_PARAMETER;

    pthread_mutex_lock(&d->lock);
    iris_surface_t *s = iris_get_surface(d, render_target);
    if (!s) {
        pthread_mutex_unlock(&d->lock);
        return VA_STATUS_ERROR_INVALID_SURFACE;
    }
    if (s->status == VASurfaceRendering && s->pending_ctx)
        iris_dec_sync_surface(d, s->pending_ctx, s, 0);
    *status = s->status;
    pthread_mutex_unlock(&d->lock);
    return VA_STATUS_SUCCESS;
}

VAStatus iris_QuerySurfaceError(
    VADriverContextP ctx, VASurfaceID render_target,
    VAStatus error_status, void **error_info)
{
    (void)ctx;
    (void)render_target;
    (void)error_status;
    if (error_info)
        *error_info = NULL;
    return VA_STATUS_SUCCESS;
}

VAStatus iris_QueryImageFormats(
    VADriverContextP ctx, VAImageFormat *format_list, int *num_formats)
{
    (void)ctx;
    int n = (int)(sizeof(g_image_formats) / sizeof(g_image_formats[0]));
    if (format_list)
        memcpy(format_list, g_image_formats, sizeof(g_image_formats));
    if (num_formats)
        *num_formats = n;
    return VA_STATUS_SUCCESS;
}

static bool image_format_supported(uint32_t fourcc)
{
    return fourcc == VA_FOURCC_NV12 ||
           fourcc == VA_FOURCC_I420 ||
           fourcc == VA_FOURCC_YV12 ||
           fourcc == VA_FOURCC_P010 ||
           is_rgb32_fourcc(fourcc);
}

VAStatus iris_CreateImage(
    VADriverContextP ctx, VAImageFormat *format,
    int width, int height, VAImage *image)
{
    iris_driver_data_t *d = iris_drv(ctx);
    if (!format || !image || width <= 0 || height <= 0)
        return VA_STATUS_ERROR_INVALID_PARAMETER;
    if (!image_format_supported(format->fourcc))
        return VA_STATUS_ERROR_UNSUPPORTED_RT_FORMAT;

    pthread_mutex_lock(&d->lock);

    int img_idx = -1;
    for (int i = 0; i < IRIS_MAX_IMAGES; i++) {
        if (!d->images[i].in_use) {
            img_idx = i;
            break;
        }
    }
    int buf_idx = -1;
    for (int i = 0; i < IRIS_MAX_BUFFERS; i++) {
        if (!d->buffers[i].in_use) {
            buf_idx = i;
            break;
        }
    }
    if (img_idx < 0 || buf_idx < 0) {
        pthread_mutex_unlock(&d->lock);
        return VA_STATUS_ERROR_ALLOCATION_FAILED;
    }

    uint32_t w_aligned = IRIS_ALIGN((uint32_t)width, 2U);
    uint32_t h_aligned = IRIS_ALIGN((uint32_t)height, 2U);
    uint32_t y_size = 0;
    uint32_t uv_size = 0;
    uint32_t total_size;
    if (is_rgb32_fourcc(format->fourcc)) {
        total_size = (uint32_t)width * 4U * (uint32_t)height;
    } else {
        y_size = (format->fourcc == VA_FOURCC_P010)
            ? (w_aligned * 2U * h_aligned)
            : (w_aligned * h_aligned);
        uv_size = y_size / 2U;
        total_size = y_size + uv_size;
    }

    void *mem = calloc(1, total_size);
    if (!mem) {
        pthread_mutex_unlock(&d->lock);
        return VA_STATUS_ERROR_ALLOCATION_FAILED;
    }

    iris_buffer_t *b = &d->buffers[buf_idx];
    memset(b, 0, sizeof(*b));
    b->in_use = true;
    b->id = IRIS_TAG_BUFFER | (uint32_t)(buf_idx + 1);
    b->type = VAImageBufferType;
    b->size = total_size;
    b->num_elements = 1;
    b->alloc_size = total_size;
    b->data = mem;

    iris_image_t *im = &d->images[img_idx];
    memset(im, 0, sizeof(*im));
    im->in_use = true;
    im->id = IRIS_TAG_IMAGE | (uint32_t)(img_idx + 1);
    im->va_image.image_id = im->id;
    im->va_image.format = *format;
    im->va_image.buf = b->id;
    im->va_image.width = (uint16_t)width;
    im->va_image.height = (uint16_t)height;
    im->va_image.data_size = total_size;

    if (is_rgb32_fourcc(format->fourcc)) {
        im->va_image.num_planes = 1;
        im->va_image.pitches[0] = (uint32_t)width * 4U;
        im->va_image.offsets[0] = 0;
    } else if (format->fourcc == VA_FOURCC_NV12 || format->fourcc == VA_FOURCC_P010) {
        uint32_t pitch = (format->fourcc == VA_FOURCC_P010) ? (w_aligned * 2U) : w_aligned;
        im->va_image.num_planes = 2;
        im->va_image.pitches[0] = pitch;
        im->va_image.pitches[1] = pitch;
        im->va_image.offsets[0] = 0;
        im->va_image.offsets[1] = y_size;
    } else {
        uint32_t uv_plane = uv_size / 2U;
        im->va_image.num_planes = 3;
        im->va_image.pitches[0] = w_aligned;
        im->va_image.pitches[1] = w_aligned / 2U;
        im->va_image.pitches[2] = w_aligned / 2U;
        im->va_image.offsets[0] = 0;
        im->va_image.offsets[1] = y_size;
        im->va_image.offsets[2] = y_size + uv_plane;
    }

    *image = im->va_image;
    pthread_mutex_unlock(&d->lock);
    return VA_STATUS_SUCCESS;
}

VAStatus iris_DeriveImage(
    VADriverContextP ctx, VASurfaceID surface, VAImage *image)
{
    iris_driver_data_t *d = iris_drv(ctx);
    if (!image)
        return VA_STATUS_ERROR_INVALID_PARAMETER;

    iris_SyncSurface(ctx, surface);

    pthread_mutex_lock(&d->lock);
    iris_surface_t *s = iris_get_surface(d, surface);
    if (!s || !s->cpu_ptr) {
        pthread_mutex_unlock(&d->lock);
        return s ? VA_STATUS_ERROR_OPERATION_FAILED : VA_STATUS_ERROR_INVALID_SURFACE;
    }

    int img_idx = -1;
    for (int i = 0; i < IRIS_MAX_IMAGES; i++) {
        if (!d->images[i].in_use) {
            img_idx = i;
            break;
        }
    }
    int buf_idx = -1;
    for (int i = 0; i < IRIS_MAX_BUFFERS; i++) {
        if (!d->buffers[i].in_use) {
            buf_idx = i;
            break;
        }
    }
    if (img_idx < 0 || buf_idx < 0) {
        pthread_mutex_unlock(&d->lock);
        return VA_STATUS_ERROR_ALLOCATION_FAILED;
    }

    iris_buffer_t *b = &d->buffers[buf_idx];
    memset(b, 0, sizeof(*b));
    b->in_use = true;
    b->id = IRIS_TAG_BUFFER | (uint32_t)(buf_idx + 1);
    b->type = VAImageBufferType;
    b->size = s->size;
    b->num_elements = 1;
    b->derived_surface = s->id;

    iris_image_t *im = &d->images[img_idx];
    memset(im, 0, sizeof(*im));
    im->in_use = true;
    im->id = IRIS_TAG_IMAGE | (uint32_t)(img_idx + 1);
    im->is_derived = true;
    im->derived_surface = s->id;
    im->va_image.image_id = im->id;
    im->va_image.format = *find_image_format(s->fourcc);
    im->va_image.buf = b->id;
    im->va_image.width = (uint16_t)s->width;
    im->va_image.height = (uint16_t)s->height;
    im->va_image.data_size = s->size;
    if (is_rgb32_fourcc(s->fourcc)) {
        im->va_image.num_planes = 1;
        im->va_image.pitches[0] = s->stride;
        im->va_image.offsets[0] = 0;
    } else {
        im->va_image.num_planes = 2;
        im->va_image.pitches[0] = s->stride;
        im->va_image.pitches[1] = s->stride;
        im->va_image.offsets[0] = 0;
        im->va_image.offsets[1] = s->uv_offset;
    }

    *image = im->va_image;
    pthread_mutex_unlock(&d->lock);
    return VA_STATUS_SUCCESS;
}

VAStatus iris_DestroyImage(VADriverContextP ctx, VAImageID image)
{
    iris_driver_data_t *d = iris_drv(ctx);
    pthread_mutex_lock(&d->lock);
    iris_image_t *im = iris_get_image(d, image);
    if (!im) {
        pthread_mutex_unlock(&d->lock);
        return VA_STATUS_ERROR_INVALID_IMAGE;
    }
    iris_buffer_t *b = iris_get_buffer(d, im->va_image.buf);
    if (b) {
        if (!b->derived_surface && b->data)
            free(b->data);
        memset(b, 0, sizeof(*b));
    }
    memset(im, 0, sizeof(*im));
    pthread_mutex_unlock(&d->lock);
    return VA_STATUS_SUCCESS;
}

VAStatus iris_GetImage(
    VADriverContextP ctx, VASurfaceID surface,
    int x, int y, unsigned int width, unsigned int height, VAImageID image)
{
    iris_driver_data_t *d = iris_drv(ctx);
    if (x < 0 || y < 0)
        return VA_STATUS_ERROR_INVALID_PARAMETER;

    iris_SyncSurface(ctx, surface);

    pthread_mutex_lock(&d->lock);
    iris_surface_t *s = iris_get_surface(d, surface);
    iris_image_t *im = iris_get_image(d, image);
    if (!s || !im) {
        pthread_mutex_unlock(&d->lock);
        return !s ? VA_STATUS_ERROR_INVALID_SURFACE : VA_STATUS_ERROR_INVALID_IMAGE;
    }
    iris_buffer_t *b = iris_get_buffer(d, im->va_image.buf);
    uint8_t *dst_base = (im->is_derived || !b) ? NULL : (uint8_t *)b->data;
    if (!s->cpu_ptr || !dst_base) {
        pthread_mutex_unlock(&d->lock);
        return VA_STATUS_ERROR_OPERATION_FAILED;
    }

    if ((unsigned int)x + width > s->width || (unsigned int)y + height > s->height ||
        width > im->va_image.width || height > im->va_image.height) {
        pthread_mutex_unlock(&d->lock);
        return VA_STATUS_ERROR_INVALID_PARAMETER;
    }

    iris_dmabuf_sync(s->prime_fd, true, false);
    const uint8_t *src_y = (const uint8_t *)s->cpu_ptr;
    const uint8_t *src_uv = src_y + s->uv_offset;
    uint32_t fourcc = im->va_image.format.fourcc;

    if (is_rgb32_fourcc(s->fourcc)) {
        if (!is_rgb32_fourcc(fourcc)) {
            iris_dmabuf_sync(s->prime_fd, false, false);
            pthread_mutex_unlock(&d->lock);
            return VA_STATUS_ERROR_UNSUPPORTED_RT_FORMAT;
        }
        unsigned int row_bytes = width * 4U;
        unsigned int x_bytes = (unsigned int)x * 4U;
        for (unsigned int row = 0; row < height; row++) {
            memcpy(dst_base + im->va_image.offsets[0] + row * im->va_image.pitches[0],
                   src_y + ((unsigned int)y + row) * s->stride + x_bytes,
                   row_bytes);
        }
    } else if (s->fourcc == VA_FOURCC_P010) {
        if (fourcc != VA_FOURCC_P010) {
            iris_dmabuf_sync(s->prime_fd, false, false);
            pthread_mutex_unlock(&d->lock);
            return VA_STATUS_ERROR_UNSUPPORTED_RT_FORMAT;
        }
        unsigned int row_bytes = width * 2U;
        unsigned int x_bytes = (unsigned int)x * 2U;
        unsigned int ch = height / 2U;
        for (unsigned int row = 0; row < height; row++) {
            memcpy(dst_base + im->va_image.offsets[0] + row * im->va_image.pitches[0],
                   src_y + ((unsigned int)y + row) * s->stride + x_bytes,
                   row_bytes);
        }
        for (unsigned int row = 0; row < ch; row++) {
            memcpy(dst_base + im->va_image.offsets[1] + row * im->va_image.pitches[1],
                   src_uv + ((unsigned int)(y / 2) + row) * s->stride + (x_bytes & ~3U),
                   row_bytes);
        }
    } else {
        for (unsigned int row = 0; row < height; row++) {
            memcpy(dst_base + im->va_image.offsets[0] + row * im->va_image.pitches[0],
                   src_y + ((unsigned int)y + row) * s->stride + (unsigned int)x,
                   width);
        }

        unsigned int ch = height / 2U;
        unsigned int cw = width / 2U;
        if (fourcc == VA_FOURCC_NV12) {
            for (unsigned int row = 0; row < ch; row++) {
                memcpy(dst_base + im->va_image.offsets[1] + row * im->va_image.pitches[1],
                       src_uv + ((unsigned int)(y / 2) + row) * s->stride + ((unsigned int)x & ~1U),
                       width);
            }
        } else {
            uint8_t *dst_u = dst_base + im->va_image.offsets[fourcc == VA_FOURCC_YV12 ? 2 : 1];
            uint8_t *dst_v = dst_base + im->va_image.offsets[fourcc == VA_FOURCC_YV12 ? 1 : 2];
            uint32_t up = im->va_image.pitches[fourcc == VA_FOURCC_YV12 ? 2 : 1];
            uint32_t vp = im->va_image.pitches[fourcc == VA_FOURCC_YV12 ? 1 : 2];
            for (unsigned int row = 0; row < ch; row++) {
                const uint8_t *sp = src_uv + ((unsigned int)(y / 2) + row) * s->stride + ((unsigned int)x & ~1U);
                uint8_t *du = dst_u + row * up;
                uint8_t *dv = dst_v + row * vp;
                for (unsigned int col = 0; col < cw; col++) {
                    du[col] = sp[col * 2U];
                    dv[col] = sp[col * 2U + 1U];
                }
            }
        }
    }
    iris_dmabuf_sync(s->prime_fd, false, false);

    pthread_mutex_unlock(&d->lock);
    return VA_STATUS_SUCCESS;
}

VAStatus iris_PutImage(
    VADriverContextP ctx, VASurfaceID surface, VAImageID image,
    int src_x, int src_y, unsigned int src_width, unsigned int src_height,
    int dest_x, int dest_y, unsigned int dest_width, unsigned int dest_height)
{
    iris_driver_data_t *d = iris_drv(ctx);
    if (src_x < 0 || src_y < 0 || dest_x < 0 || dest_y < 0)
        return VA_STATUS_ERROR_INVALID_PARAMETER;

    iris_SyncSurface(ctx, surface);

    pthread_mutex_lock(&d->lock);
    iris_surface_t *s = iris_get_surface(d, surface);
    iris_image_t *im = iris_get_image(d, image);
    if (!s || !im) {
        pthread_mutex_unlock(&d->lock);
        return !s ? VA_STATUS_ERROR_INVALID_SURFACE : VA_STATUS_ERROR_INVALID_IMAGE;
    }
    iris_buffer_t *b = iris_get_buffer(d, im->va_image.buf);
    if (!s->cpu_ptr || (!im->is_derived && (!b || !b->data))) {
        pthread_mutex_unlock(&d->lock);
        return VA_STATUS_ERROR_OPERATION_FAILED;
    }
    if (im->is_derived && im->derived_surface == s->id) {
        pthread_mutex_unlock(&d->lock);
        return VA_STATUS_SUCCESS;
    }

    unsigned int cw_px = src_width < dest_width ? src_width : dest_width;
    unsigned int ch_px = src_height < dest_height ? src_height : dest_height;
    if ((unsigned int)dest_x + cw_px > s->width || (unsigned int)dest_y + ch_px > s->height ||
        (unsigned int)src_x + cw_px > im->va_image.width ||
        (unsigned int)src_y + ch_px > im->va_image.height) {
        pthread_mutex_unlock(&d->lock);
        return VA_STATUS_ERROR_INVALID_PARAMETER;
    }

    const uint8_t *src_base = (const uint8_t *)b->data;
    uint8_t *dst_y = (uint8_t *)s->cpu_ptr;
    uint8_t *dst_uv = dst_y + s->uv_offset;
    uint32_t fourcc = im->va_image.format.fourcc;

    iris_dmabuf_sync(s->prime_fd, true, true);
    if (is_rgb32_fourcc(s->fourcc)) {
        if (!is_rgb32_fourcc(fourcc)) {
            iris_dmabuf_sync(s->prime_fd, false, true);
            pthread_mutex_unlock(&d->lock);
            return VA_STATUS_ERROR_UNSUPPORTED_RT_FORMAT;
        }
        unsigned int row_bytes = cw_px * 4U;
        for (unsigned int row = 0; row < ch_px; row++) {
            memcpy(dst_y + ((unsigned int)dest_y + row) * s->stride + (unsigned int)dest_x * 4U,
                   src_base + im->va_image.offsets[0] +
                       ((unsigned int)src_y + row) * im->va_image.pitches[0] +
                       (unsigned int)src_x * 4U,
                   row_bytes);
        }
    } else {
        for (unsigned int row = 0; row < ch_px; row++) {
            memcpy(dst_y + ((unsigned int)dest_y + row) * s->stride + (unsigned int)dest_x,
                   src_base + im->va_image.offsets[0] +
                       ((unsigned int)src_y + row) * im->va_image.pitches[0] + (unsigned int)src_x,
                   cw_px);
        }

        unsigned int ch = ch_px / 2U;
        unsigned int cw = cw_px / 2U;
        if (fourcc == VA_FOURCC_NV12) {
            for (unsigned int row = 0; row < ch; row++) {
                memcpy(dst_uv + ((unsigned int)(dest_y / 2) + row) * s->stride + ((unsigned int)dest_x & ~1U),
                       src_base + im->va_image.offsets[1] +
                           ((unsigned int)(src_y / 2) + row) * im->va_image.pitches[1] +
                           ((unsigned int)src_x & ~1U),
                       cw_px);
            }
        } else {
            const uint8_t *su = src_base + im->va_image.offsets[fourcc == VA_FOURCC_YV12 ? 2 : 1];
            const uint8_t *sv = src_base + im->va_image.offsets[fourcc == VA_FOURCC_YV12 ? 1 : 2];
            uint32_t up = im->va_image.pitches[fourcc == VA_FOURCC_YV12 ? 2 : 1];
            uint32_t vp = im->va_image.pitches[fourcc == VA_FOURCC_YV12 ? 1 : 2];
            for (unsigned int row = 0; row < ch; row++) {
                const uint8_t *pu = su + ((unsigned int)(src_y / 2) + row) * up + (unsigned int)(src_x / 2);
                const uint8_t *pv = sv + ((unsigned int)(src_y / 2) + row) * vp + (unsigned int)(src_x / 2);
                uint8_t *dp = dst_uv + ((unsigned int)(dest_y / 2) + row) * s->stride + ((unsigned int)dest_x & ~1U);
                for (unsigned int col = 0; col < cw; col++) {
                    dp[col * 2U] = pu[col];
                    dp[col * 2U + 1U] = pv[col];
                }
            }
        }
    }
    iris_dmabuf_sync(s->prime_fd, false, true);

    pthread_mutex_unlock(&d->lock);
    return VA_STATUS_SUCCESS;
}

VAStatus iris_ExportSurfaceHandle(
    VADriverContextP ctx, VASurfaceID surface_id,
    uint32_t mem_type, uint32_t flags, void *descriptor)
{
    iris_driver_data_t *d = iris_drv(ctx);
    if (!descriptor)
        return VA_STATUS_ERROR_INVALID_PARAMETER;

    if (mem_type != VA_SURFACE_ATTRIB_MEM_TYPE_DRM_PRIME_2 &&
        mem_type != VA_SURFACE_ATTRIB_MEM_TYPE_DRM_PRIME_3) {
        return VA_STATUS_ERROR_UNSUPPORTED_MEMORY_TYPE;
    }

    iris_SyncSurface(ctx, surface_id);

    pthread_mutex_lock(&d->lock);
    iris_surface_t *s = iris_get_surface(d, surface_id);
    if (!s) {
        pthread_mutex_unlock(&d->lock);
        return VA_STATUS_ERROR_INVALID_SURFACE;
    }
    if (s->prime_fd < 0) {
        pthread_mutex_unlock(&d->lock);
        return VA_STATUS_ERROR_OPERATION_FAILED;
    }

    int dup_fd = fcntl(s->prime_fd, F_DUPFD_CLOEXEC, 3);
    if (dup_fd < 0) {
        pthread_mutex_unlock(&d->lock);
        return VA_STATUS_ERROR_ALLOCATION_FAILED;
    }

    uint32_t va_fc = s->fourcc;
    uint32_t drm_fc = DRM_FORMAT_NV12;
    uint32_t num_planes = 2;
    bool separate = ((flags & VA_EXPORT_SURFACE_SEPARATE_LAYERS) != 0) &&
                    !is_rgb32_fourcc(s->fourcc);
    if (s->fourcc == VA_FOURCC_P010) {
        drm_fc = DRM_FORMAT_P010;
    } else if (s->fourcc == VA_FOURCC_BGRA) {
        drm_fc = DRM_FORMAT_ARGB8888;
        num_planes = 1;
    } else if (s->fourcc == VA_FOURCC_RGBA) {
        drm_fc = DRM_FORMAT_ABGR8888;
        num_planes = 1;
    } else if (s->fourcc == VA_FOURCC_BGRX) {
        drm_fc = DRM_FORMAT_XRGB8888;
        num_planes = 1;
    } else if (s->fourcc == VA_FOURCC_RGBX) {
        drm_fc = DRM_FORMAT_XBGR8888;
        num_planes = 1;
    }

    uint32_t l0_fc = (s->fourcc == VA_FOURCC_P010) ? DRM_FORMAT_R16 : DRM_FORMAT_R8;
    uint32_t l1_fc = (s->fourcc == VA_FOURCC_P010) ? DRM_FORMAT_GR1616 : DRM_FORMAT_GR88;

    if (mem_type == VA_SURFACE_ATTRIB_MEM_TYPE_DRM_PRIME_2) {
        VADRMPRIMESurfaceDescriptor *desc = (VADRMPRIMESurfaceDescriptor *)descriptor;
        memset(desc, 0, sizeof(*desc));
        desc->fourcc = va_fc;
        desc->width = s->width;
        desc->height = s->height;
        desc->num_objects = 1;
        desc->objects[0].fd = dup_fd;
        desc->objects[0].size = s->size;
        desc->objects[0].drm_format_modifier = s->drm_modifier;
        if (separate) {
            desc->num_layers = 2;
            desc->layers[0].drm_format = l0_fc;
            desc->layers[0].num_planes = 1;
            desc->layers[0].object_index[0] = 0;
            desc->layers[0].offset[0] = 0;
            desc->layers[0].pitch[0] = s->stride;
            desc->layers[1].drm_format = l1_fc;
            desc->layers[1].num_planes = 1;
            desc->layers[1].object_index[0] = 0;
            desc->layers[1].offset[0] = s->uv_offset;
            desc->layers[1].pitch[0] = s->stride;
        } else {
            desc->num_layers = 1;
            desc->layers[0].drm_format = drm_fc;
            desc->layers[0].num_planes = num_planes;
            desc->layers[0].object_index[0] = 0;
            desc->layers[0].offset[0] = 0;
            desc->layers[0].pitch[0] = s->stride;
            if (num_planes > 1) {
                desc->layers[0].object_index[1] = 0;
                desc->layers[0].offset[1] = s->uv_offset;
                desc->layers[0].pitch[1] = s->stride;
            }
        }
    } else {
        VADRMPRIME3SurfaceDescriptor *desc = (VADRMPRIME3SurfaceDescriptor *)descriptor;
        memset(desc, 0, sizeof(*desc));
        desc->fourcc = va_fc;
        desc->width = s->width;
        desc->height = s->height;
        desc->num_objects = 1;
        desc->objects[0].fd = dup_fd;
        desc->objects[0].size = s->size;
        desc->objects[0].drm_format_modifier = s->drm_modifier;
        if (separate) {
            desc->num_layers = 2;
            desc->layers[0].drm_format = l0_fc;
            desc->layers[0].num_planes = 1;
            desc->layers[0].object_index[0] = 0;
            desc->layers[0].offset[0] = 0;
            desc->layers[0].pitch[0] = s->stride;
            desc->layers[1].drm_format = l1_fc;
            desc->layers[1].num_planes = 1;
            desc->layers[1].object_index[0] = 0;
            desc->layers[1].offset[0] = s->uv_offset;
            desc->layers[1].pitch[0] = s->stride;
        } else {
            desc->num_layers = 1;
            desc->layers[0].drm_format = drm_fc;
            desc->layers[0].num_planes = num_planes;
            desc->layers[0].object_index[0] = 0;
            desc->layers[0].offset[0] = 0;
            desc->layers[0].pitch[0] = s->stride;
            if (num_planes > 1) {
                desc->layers[0].object_index[1] = 0;
                desc->layers[0].offset[1] = s->uv_offset;
                desc->layers[0].pitch[1] = s->stride;
            }
        }
        desc->flags = 0;
    }

    pthread_mutex_unlock(&d->lock);
    return VA_STATUS_SUCCESS;
}
