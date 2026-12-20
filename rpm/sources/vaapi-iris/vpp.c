#include "iris_va.h"
#include <stdlib.h>
#include <string.h>

static uint8_t clamp_u8(int v)
{
    if (v < 0) return 0;
    if (v > 255) return 255;
    return (uint8_t)v;
}

static uint32_t sample_rgba_from_surface(const iris_surface_t *s, uint32_t x, uint32_t y)
{
    if (x >= s->width) x = s->width - 1U;
    if (y >= s->height) y = s->height - 1U;
    const uint8_t *base = (const uint8_t *)s->cpu_ptr;

    if (s->fourcc == VA_FOURCC_BGRA || s->fourcc == VA_FOURCC_BGRX) {
        const uint8_t *p = base + (size_t)y * s->stride + (size_t)x * 4U;
        uint8_t a = (s->fourcc == VA_FOURCC_BGRA) ? p[3] : 255U;
        return ((uint32_t)a << 24) | ((uint32_t)p[2] << 16) | ((uint32_t)p[1] << 8) | p[0];
    }
    if (s->fourcc == VA_FOURCC_RGBA || s->fourcc == VA_FOURCC_RGBX) {
        const uint8_t *p = base + (size_t)y * s->stride + (size_t)x * 4U;
        uint8_t a = (s->fourcc == VA_FOURCC_RGBA) ? p[3] : 255U;
        return ((uint32_t)a << 24) | ((uint32_t)p[0] << 16) | ((uint32_t)p[1] << 8) | p[2];
    }

    int yv, cb, cr;
    if (s->fourcc == VA_FOURCC_P010) {
        const uint16_t *yp = (const uint16_t *)(base + (size_t)y * s->stride);
        const uint16_t *uvp = (const uint16_t *)(base + s->uv_offset + (size_t)(y / 2U) * s->stride);
        yv = (int)(yp[x] >> 8);
        uint32_t cx = (x & ~1U);
        cb = (int)(uvp[cx] >> 8);
        cr = (int)(uvp[cx + 1U] >> 8);
    } else {
        const uint8_t *yp = base + (size_t)y * s->stride;
        const uint8_t *uvp = base + s->uv_offset + (size_t)(y / 2U) * s->stride;
        yv = yp[x];
        uint32_t cx = (x & ~1U);
        cb = uvp[cx];
        cr = uvp[cx + 1U];
    }

    /* BT.601 limited-range YCbCr -> ARGB */
    int c = yv - 16;
    int d = cb - 128;
    int e = cr - 128;
    uint8_t r = clamp_u8((298 * c + 409 * e + 128) >> 8);
    uint8_t g = clamp_u8((298 * c - 100 * d - 208 * e + 128) >> 8);
    uint8_t b = clamp_u8((298 * c + 516 * d + 128) >> 8);
    return 0xFF000000U | ((uint32_t)r << 16) | ((uint32_t)g << 8) | b;
}

static void write_rgb_pixel(iris_surface_t *s, uint32_t x, uint32_t y, uint32_t argb)
{
    uint8_t *p = (uint8_t *)s->cpu_ptr + (size_t)y * s->stride + (size_t)x * 4U;
    uint8_t a = (uint8_t)(argb >> 24);
    uint8_t r = (uint8_t)(argb >> 16);
    uint8_t g = (uint8_t)(argb >> 8);
    uint8_t b = (uint8_t)argb;
    if (s->fourcc == VA_FOURCC_BGRA || s->fourcc == VA_FOURCC_BGRX) {
        p[0] = b; p[1] = g; p[2] = r;
        p[3] = (s->fourcc == VA_FOURCC_BGRA) ? a : 255U;
    } else {
        p[0] = r; p[1] = g; p[2] = b;
        p[3] = (s->fourcc == VA_FOURCC_RGBA) ? a : 255U;
    }
}

static bool is_yuv_fourcc(uint32_t fc)
{
    return fc == VA_FOURCC_NV12 || fc == VA_FOURCC_P010;
}

static void vpp_blit_general(
    const iris_surface_t *src, uint32_t sx, uint32_t sy, uint32_t sw, uint32_t sh,
    iris_surface_t *dst, uint32_t dx, uint32_t dy, uint32_t dw, uint32_t dh)
{
    /* Fast 1:1 NV12 -> NV12 or P010 -> P010 */
    if (src->fourcc == dst->fourcc && sw == dw && sh == dh &&
        is_yuv_fourcc(src->fourcc) &&
        sx == 0 && sy == 0 && dx == 0 && dy == 0) {
        uint32_t bpp = (src->fourcc == VA_FOURCC_P010) ? 2U : 1U;
        uint32_t row_bytes = sw * bpp;
        const uint8_t *sy_p = (const uint8_t *)src->cpu_ptr;
        const uint8_t *suv_p = sy_p + src->uv_offset;
        uint8_t *dy_p = (uint8_t *)dst->cpu_ptr;
        uint8_t *duv_p = dy_p + dst->uv_offset;
        for (uint32_t r = 0; r < sh; r++)
            memcpy(dy_p + (size_t)r * dst->stride, sy_p + (size_t)r * src->stride, row_bytes);
        for (uint32_t r = 0; r < sh / 2U; r++)
            memcpy(duv_p + (size_t)r * dst->stride, suv_p + (size_t)r * src->stride, row_bytes);
        return;
    }

    if (!is_yuv_fourcc(dst->fourcc)) {
        for (uint32_t row = 0; row < dh; row++) {
            uint32_t src_y = sy + (uint32_t)(((uint64_t)row * sh) / dh);
            for (uint32_t col = 0; col < dw; col++) {
                uint32_t src_x = sx + (uint32_t)(((uint64_t)col * sw) / dw);
                uint32_t argb = sample_rgba_from_surface(src, src_x, src_y);
                write_rgb_pixel(dst, dx + col, dy + row, argb);
            }
        }
        return;
    }

    /* Destination is YUV (NV12 or P010): convert RGB or scale YUV cleanly */
    uint8_t *dst_y = (uint8_t *)dst->cpu_ptr;
    uint8_t *dst_uv = dst_y + dst->uv_offset;
    const uint8_t *src_base = (const uint8_t *)src->cpu_ptr;
    bool dst10 = (dst->fourcc == VA_FOURCC_P010);
    bool src_yuv = is_yuv_fourcc(src->fourcc);

    for (uint32_t row = 0; row < dh; row++) {
        uint32_t src_y = sy + (uint32_t)(((uint64_t)row * sh) / dh);
        if (src_y >= src->height) src_y = src->height - 1U;
        uint32_t dst_row = dy + row;

        for (uint32_t col = 0; col < dw; col++) {
            uint32_t src_x = sx + (uint32_t)(((uint64_t)col * sw) / dw);
            if (src_x >= src->width) src_x = src->width - 1U;
            uint32_t dst_col = dx + col;

            int yval, cbval = 128, crval = 128;
            int shift10 = 0;
            if (src_yuv) {
                if (src->fourcc == VA_FOURCC_P010) {
                    const uint16_t *yp = (const uint16_t *)(src_base + (size_t)src_y * src->stride);
                    const uint16_t *uvp = (const uint16_t *)(src_base + src->uv_offset + (size_t)(src_y / 2U) * src->stride);
                    yval = (int)(yp[src_x] >> 6); /* 10-bit */
                    uint32_t cx = src_x & ~1U;
                    cbval = (int)(uvp[cx] >> 6);
                    crval = (int)(uvp[cx + 1U] >> 6);
                    shift10 = 1;
                } else {
                    const uint8_t *yp = src_base + (size_t)src_y * src->stride;
                    const uint8_t *uvp = src_base + src->uv_offset + (size_t)(src_y / 2U) * src->stride;
                    yval = yp[src_x];
                    uint32_t cx = src_x & ~1U;
                    cbval = uvp[cx];
                    crval = uvp[cx + 1U];
                }
            } else {
                uint32_t argb = sample_rgba_from_surface(src, src_x, src_y);
                int r = (int)((argb >> 16) & 0xFFU);
                int g = (int)((argb >> 8) & 0xFFU);
                int b = (int)(argb & 0xFFU);
                yval = clamp_u8(((66 * r + 129 * g + 25 * b + 128) >> 8) + 16);
                cbval = clamp_u8(((-38 * r - 74 * g + 112 * b + 128) >> 8) + 128);
                crval = clamp_u8(((112 * r - 94 * g - 18 * b + 128) >> 8) + 128);
            }

            if (dst10) {
                uint16_t *out_y = (uint16_t *)(dst_y + (size_t)dst_row * dst->stride);
                out_y[dst_col] = (uint16_t)(shift10 ? (yval << 6) : (yval << 8));
                if ((row & 1U) == 0U && (col & 1U) == 0U) {
                    uint16_t *out_uv = (uint16_t *)(dst_uv + (size_t)(dst_row / 2U) * dst->stride);
                    uint32_t dc = dst_col & ~1U;
                    out_uv[dc] = (uint16_t)(shift10 ? (cbval << 6) : (cbval << 8));
                    out_uv[dc + 1U] = (uint16_t)(shift10 ? (crval << 6) : (crval << 8));
                }
            } else {
                dst_y[(size_t)dst_row * dst->stride + dst_col] =
                    (uint8_t)(shift10 ? (yval >> 2) : yval);
                if ((row & 1U) == 0U && (col & 1U) == 0U) {
                    uint32_t dc = dst_col & ~1U;
                    uint8_t *out_uv = dst_uv + (size_t)(dst_row / 2U) * dst->stride;
                    out_uv[dc] = (uint8_t)(shift10 ? (cbval >> 2) : cbval);
                    out_uv[dc + 1U] = (uint8_t)(shift10 ? (crval >> 2) : crval);
                }
            }
        }
    }
}

VAStatus iris_QueryVideoProcFilters(
    VADriverContextP ctx, VAContextID context,
    VAProcFilterType *filters, unsigned int *num_filters)
{
    iris_driver_data_t *d = iris_drv(ctx);
    pthread_mutex_lock(&d->lock);
    iris_context_t *c = iris_get_context(d, context);
    pthread_mutex_unlock(&d->lock);
    if (!c)
        return VA_STATUS_ERROR_INVALID_CONTEXT;

    (void)filters;
    if (num_filters)
        *num_filters = 0;
    return VA_STATUS_SUCCESS;
}

VAStatus iris_QueryVideoProcFilterCaps(
    VADriverContextP ctx, VAContextID context,
    VAProcFilterType type, void *filter_caps, unsigned int *num_filter_caps)
{
    (void)ctx;
    (void)context;
    (void)type;
    (void)filter_caps;
    if (num_filter_caps)
        *num_filter_caps = 0;
    return VA_STATUS_SUCCESS;
}

VAStatus iris_QueryVideoProcPipelineCaps(
    VADriverContextP ctx, VAContextID context,
    VABufferID *filters, unsigned int num_filters,
    VAProcPipelineCaps *pipeline_caps)
{
    (void)filters;
    (void)num_filters;
    iris_driver_data_t *d = iris_drv(ctx);
    if (!pipeline_caps)
        return VA_STATUS_ERROR_INVALID_PARAMETER;

    pthread_mutex_lock(&d->lock);
    iris_context_t *c = iris_get_context(d, context);
    pthread_mutex_unlock(&d->lock);
    if (!c)
        return VA_STATUS_ERROR_INVALID_CONTEXT;

    static VAProcColorStandardType color_stds[] = {
        VAProcColorStandardBT601,
        VAProcColorStandardBT709,
    };
    static uint32_t pix_fmts[] = {
        VA_FOURCC_NV12,
        VA_FOURCC_P010,
        VA_FOURCC_BGRA,
        VA_FOURCC_RGBA,
        VA_FOURCC_BGRX,
        VA_FOURCC_RGBX,
    };

    memset(pipeline_caps, 0, sizeof(*pipeline_caps));
    pipeline_caps->pipeline_flags = 0;
    pipeline_caps->filter_flags = VA_FILTER_SCALING_DEFAULT | VA_FILTER_SCALING_FAST;
    pipeline_caps->num_forward_references = 0;
    pipeline_caps->num_backward_references = 0;
    pipeline_caps->rotation_flags = 0;
    pipeline_caps->blend_flags = 0;
    pipeline_caps->mirror_flags = 0;
    pipeline_caps->num_additional_outputs = 0;

    /*
     * Note: callers such as FFmpeg pass an uninitialized VAProcPipelineCaps on
     * the stack and expect the driver to populate static pointer arrays rather
     * than dereference existing pointers.
     */
    pipeline_caps->input_color_standards = color_stds;
    pipeline_caps->num_input_color_standards =
        (uint32_t)(sizeof(color_stds) / sizeof(color_stds[0]));
    pipeline_caps->output_color_standards = color_stds;
    pipeline_caps->num_output_color_standards =
        (uint32_t)(sizeof(color_stds) / sizeof(color_stds[0]));
    pipeline_caps->input_pixel_format = pix_fmts;
    pipeline_caps->num_input_pixel_formats =
        (uint32_t)(sizeof(pix_fmts) / sizeof(pix_fmts[0]));
    pipeline_caps->output_pixel_format = pix_fmts;
    pipeline_caps->num_output_pixel_formats =
        (uint32_t)(sizeof(pix_fmts) / sizeof(pix_fmts[0]));

    pipeline_caps->min_input_width = 16;
    pipeline_caps->min_input_height = 16;
    pipeline_caps->max_input_width = IRIS_MAX_WIDTH;
    pipeline_caps->max_input_height = IRIS_MAX_HEIGHT;
    pipeline_caps->min_output_width = 16;
    pipeline_caps->min_output_height = 16;
    pipeline_caps->max_output_width = IRIS_MAX_WIDTH;
    pipeline_caps->max_output_height = IRIS_MAX_HEIGHT;

    return VA_STATUS_SUCCESS;
}

VAStatus iris_vpp_end_picture(
    iris_driver_data_t *d, iris_context_t *c, iris_surface_t *dst)
{
    const VAProcPipelineParameterBuffer *pp = NULL;
    for (uint32_t i = 0; i < c->num_render_bufs; i++) {
        iris_buffer_t *b = iris_get_buffer(d, c->render_bufs[i]);
        if (b && b->type == VAProcPipelineParameterBufferType &&
            b->data && b->size >= sizeof(*pp)) {
            pp = (const VAProcPipelineParameterBuffer *)b->data;
            break;
        }
    }
    if (!pp)
        return VA_STATUS_ERROR_INVALID_BUFFER;

    iris_surface_t *src = iris_get_surface(d, pp->surface);
    if (!src)
        return VA_STATUS_ERROR_INVALID_SURFACE;

    if (src->status == VASurfaceRendering && src->pending_ctx)
        iris_dec_sync_surface(d, src->pending_ctx, src, 2000000000ULL);

    if (!src->cpu_ptr || !dst->cpu_ptr)
        return VA_STATUS_ERROR_OPERATION_FAILED;

    uint32_t sx = 0, sy = 0, sw = src->width, sh = src->height;
    if (pp->surface_region) {
        if (pp->surface_region->x >= 0)
            sx = (uint32_t)pp->surface_region->x;
        if (pp->surface_region->y >= 0)
            sy = (uint32_t)pp->surface_region->y;
        if (pp->surface_region->width > 0)
            sw = pp->surface_region->width;
        if (pp->surface_region->height > 0)
            sh = pp->surface_region->height;
        if (sx + sw > src->width) sw = src->width - sx;
        if (sy + sh > src->height) sh = src->height - sy;
    }

    uint32_t dx = 0, dy = 0, dw = dst->width, dh = dst->height;
    if (pp->output_region) {
        if (pp->output_region->x >= 0)
            dx = (uint32_t)pp->output_region->x;
        if (pp->output_region->y >= 0)
            dy = (uint32_t)pp->output_region->y;
        if (pp->output_region->width > 0)
            dw = pp->output_region->width;
        if (pp->output_region->height > 0)
            dh = pp->output_region->height;
        if (dx + dw > dst->width) dw = dst->width - dx;
        if (dy + dh > dst->height) dh = dst->height - dy;
    }

    if (sw == 0 || sh == 0 || dw == 0 || dh == 0)
        return VA_STATUS_ERROR_INVALID_PARAMETER;

    iris_dmabuf_sync(src->prime_fd, true, false);
    iris_dmabuf_sync(dst->prime_fd, true, true);
    vpp_blit_general(src, sx, sy, sw, sh, dst, dx, dy, dw, dh);
    iris_dmabuf_sync(dst->prime_fd, false, true);
    iris_dmabuf_sync(src->prime_fd, false, false);

    dst->status = VASurfaceReady;
    dst->pending_ctx = NULL;
    return VA_STATUS_SUCCESS;
}
