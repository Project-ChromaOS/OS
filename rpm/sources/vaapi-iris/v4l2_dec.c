#include "iris_va.h"
#include <stdlib.h>
#include <string.h>
#include <unistd.h>
#include <fcntl.h>
#include <errno.h>
#include <poll.h>
#include <sys/ioctl.h>
#include <sys/mman.h>
#include <linux/videodev2.h>

static uint32_t crc32_simple(const void *data, size_t len)
{
    const uint8_t *p = (const uint8_t *)data;
    uint32_t h = 0x811C9DC5U;
    for (size_t i = 0; i < len; i++) {
        h ^= p[i];
        h *= 0x01000193U;
    }
    return h;
}

static void free_v4l2_slots(iris_v4l2_buf_slot_t *slots, uint32_t count)
{
    for (uint32_t i = 0; i < count; i++) {
        if (slots[i].ptr) {
            munmap(slots[i].ptr, slots[i].length);
            slots[i].ptr = NULL;
        }
        if (slots[i].expbuf_fd >= 0) {
            close(slots[i].expbuf_fd);
            slots[i].expbuf_fd = -1;
        }
        slots[i].length = 0;
    }
}

void iris_dec_destroy(iris_driver_data_t *d, iris_context_t *c)
{
    for (int i = 0; i < IRIS_MAX_SURFACES; i++) {
        if (d->surfaces[i].in_use && d->surfaces[i].pending_ctx == c) {
            d->surfaces[i].pending_ctx = NULL;
            d->surfaces[i].status = VASurfaceReady;
        }
    }

    if (c->vfd >= 0) {
        if (c->out_streaming) {
            int t = V4L2_BUF_TYPE_VIDEO_OUTPUT_MPLANE;
            iris_xioctl(c->vfd, VIDIOC_STREAMOFF, &t);
            c->out_streaming = false;
        }
        if (c->cap_streaming) {
            int t = V4L2_BUF_TYPE_VIDEO_CAPTURE_MPLANE;
            iris_xioctl(c->vfd, VIDIOC_STREAMOFF, &t);
            c->cap_streaming = false;
        }
        free_v4l2_slots(c->out_slots, c->out_count);
        free_v4l2_slots(c->cap_slots, c->cap_count);
        close(c->vfd);
        c->vfd = -1;
    }
    c->out_count = 0;
    c->cap_count = 0;
}

static bool init_vdec_device(iris_context_t *c)
{
    if (c->vfd >= 0)
        return true;

    int fd = open(IRIS_VDEC_DEV, O_RDWR | O_NONBLOCK | O_CLOEXEC);
    if (fd < 0)
        return false;

    for (int i = 0; i < IRIS_V4L2_POOL_SIZE; i++) {
        c->out_slots[i].expbuf_fd = -1;
        c->cap_slots[i].expbuf_fd = -1;
    }

    struct v4l2_event_subscription sub = { .type = V4L2_EVENT_SOURCE_CHANGE };
    if (iris_xioctl(fd, VIDIOC_SUBSCRIBE_EVENT, &sub) == 0)
        c->src_change_subscribed = true;

    /*
     * VA-API clients (FFmpeg, GStreamer, mpv) pass frames in decode order and
     * perform display reordering themselves; request zero display delay so
     * qcom_iris outputs each decoded frame immediately without stalling sync.
     */
    struct v4l2_control c_delay_en = {
        .id = V4L2_CID_MPEG_VIDEO_DEC_DISPLAY_DELAY_ENABLE,
        .value = 1,
    };
    struct v4l2_control c_delay = {
        .id = V4L2_CID_MPEG_VIDEO_DEC_DISPLAY_DELAY,
        .value = 0,
    };
    iris_xioctl(fd, VIDIOC_S_CTRL, &c_delay_en);
    iris_xioctl(fd, VIDIOC_S_CTRL, &c_delay);

    struct v4l2_format out_fmt = {0};
    out_fmt.type = V4L2_BUF_TYPE_VIDEO_OUTPUT_MPLANE;
    out_fmt.fmt.pix_mp.width = c->width;
    out_fmt.fmt.pix_mp.height = c->height;
    out_fmt.fmt.pix_mp.pixelformat = c->v4l2_fourcc;
    out_fmt.fmt.pix_mp.num_planes = 1;
    uint32_t out_sz = c->width * c->height * 2U;
    if (out_sz < 2U * 1024U * 1024U)
        out_sz = 2U * 1024U * 1024U;
    out_fmt.fmt.pix_mp.plane_fmt[0].sizeimage = out_sz;
    if (iris_xioctl(fd, VIDIOC_S_FMT, &out_fmt) < 0) {
        close(fd);
        return false;
    }

    uint32_t want_pixfmt = (c->config.rt_format == VA_RT_FORMAT_YUV420_10)
        ? V4L2_PIX_FMT_P010
        : V4L2_PIX_FMT_NV12;
    struct v4l2_format cap_fmt = {0};
    cap_fmt.type = V4L2_BUF_TYPE_VIDEO_CAPTURE_MPLANE;
    cap_fmt.fmt.pix_mp.width = c->width;
    cap_fmt.fmt.pix_mp.height = c->height;
    cap_fmt.fmt.pix_mp.pixelformat = want_pixfmt;
    cap_fmt.fmt.pix_mp.num_planes = 1;
    if (iris_xioctl(fd, VIDIOC_S_FMT, &cap_fmt) < 0) {
        close(fd);
        return false;
    }

    struct v4l2_requestbuffers ro = {
        .count = IRIS_V4L2_POOL_SIZE,
        .type = V4L2_BUF_TYPE_VIDEO_OUTPUT_MPLANE,
        .memory = V4L2_MEMORY_MMAP,
    };
    if (iris_xioctl(fd, VIDIOC_REQBUFS, &ro) < 0 || ro.count == 0) {
        close(fd);
        return false;
    }
    c->out_count = ro.count;
    if (c->out_count > IRIS_V4L2_POOL_SIZE)
        c->out_count = IRIS_V4L2_POOL_SIZE;

    for (uint32_t i = 0; i < c->out_count; i++) {
        struct v4l2_plane pl = {0};
        struct v4l2_buffer b = {
            .type = V4L2_BUF_TYPE_VIDEO_OUTPUT_MPLANE,
            .memory = V4L2_MEMORY_MMAP,
            .index = i,
            .length = 1,
            .m.planes = &pl,
        };
        if (iris_xioctl(fd, VIDIOC_QUERYBUF, &b) < 0) {
            free_v4l2_slots(c->out_slots, c->out_count);
            close(fd);
            return false;
        }
        void *p = mmap(NULL, pl.length, PROT_READ | PROT_WRITE, MAP_SHARED, fd,
                       (off_t)pl.m.mem_offset);
        if (p == MAP_FAILED) {
            free_v4l2_slots(c->out_slots, c->out_count);
            close(fd);
            return false;
        }
        c->out_slots[i].ptr = p;
        c->out_slots[i].length = pl.length;
    }

    int type = V4L2_BUF_TYPE_VIDEO_OUTPUT_MPLANE;
    if (iris_xioctl(fd, VIDIOC_STREAMON, &type) < 0) {
        free_v4l2_slots(c->out_slots, c->out_count);
        close(fd);
        return false;
    }
    c->out_streaming = true;
    c->vfd = fd;
    return true;
}

static bool configure_capture_stream(iris_context_t *c)
{
    if (c->cap_streaming) {
        int t = V4L2_BUF_TYPE_VIDEO_CAPTURE_MPLANE;
        iris_xioctl(c->vfd, VIDIOC_STREAMOFF, &t);
        c->cap_streaming = false;
        free_v4l2_slots(c->cap_slots, c->cap_count);
        struct v4l2_requestbuffers zero = {
            .count = 0,
            .type = V4L2_BUF_TYPE_VIDEO_CAPTURE_MPLANE,
            .memory = V4L2_MEMORY_MMAP,
        };
        iris_xioctl(c->vfd, VIDIOC_REQBUFS, &zero);
        c->cap_count = 0;
    }

    struct v4l2_format cap_fmt = {0};
    cap_fmt.type = V4L2_BUF_TYPE_VIDEO_CAPTURE_MPLANE;
    if (iris_xioctl(c->vfd, VIDIOC_G_FMT, &cap_fmt) < 0)
        return false;

    uint32_t want_pixfmt = (c->config.rt_format == VA_RT_FORMAT_YUV420_10)
        ? V4L2_PIX_FMT_P010
        : V4L2_PIX_FMT_NV12;
    if (cap_fmt.fmt.pix_mp.pixelformat != want_pixfmt) {
        cap_fmt.fmt.pix_mp.pixelformat = want_pixfmt;
        cap_fmt.fmt.pix_mp.num_planes = 1;
        if (iris_xioctl(c->vfd, VIDIOC_S_FMT, &cap_fmt) < 0)
            return false;
        iris_xioctl(c->vfd, VIDIOC_G_FMT, &cap_fmt);
    }

    c->cap_width = cap_fmt.fmt.pix_mp.width;
    c->cap_height = cap_fmt.fmt.pix_mp.height;
    c->cap_bpl = cap_fmt.fmt.pix_mp.plane_fmt[0].bytesperline;
    c->cap_sizeimage = cap_fmt.fmt.pix_mp.plane_fmt[0].sizeimage;
    if (c->cap_bpl == 0)
        c->cap_bpl = c->cap_width;

    struct v4l2_requestbuffers rc = {
        .count = IRIS_V4L2_POOL_SIZE,
        .type = V4L2_BUF_TYPE_VIDEO_CAPTURE_MPLANE,
        .memory = V4L2_MEMORY_MMAP,
    };
    if (iris_xioctl(c->vfd, VIDIOC_REQBUFS, &rc) < 0 || rc.count == 0)
        return false;

    c->cap_count = rc.count;
    if (c->cap_count > IRIS_V4L2_POOL_SIZE)
        c->cap_count = IRIS_V4L2_POOL_SIZE;

    for (uint32_t i = 0; i < c->cap_count; i++) {
        struct v4l2_plane cpl = {0};
        struct v4l2_buffer cb = {
            .type = V4L2_BUF_TYPE_VIDEO_CAPTURE_MPLANE,
            .memory = V4L2_MEMORY_MMAP,
            .index = i,
            .length = 1,
            .m.planes = &cpl,
        };
        if (iris_xioctl(c->vfd, VIDIOC_QUERYBUF, &cb) < 0) {
            free_v4l2_slots(c->cap_slots, c->cap_count);
            return false;
        }
        void *p = mmap(NULL, cpl.length, PROT_READ | PROT_WRITE, MAP_SHARED,
                       c->vfd, (off_t)cpl.m.mem_offset);
        if (p == MAP_FAILED) {
            free_v4l2_slots(c->cap_slots, c->cap_count);
            return false;
        }
        c->cap_slots[i].ptr = p;
        c->cap_slots[i].length = cpl.length;

        if (iris_xioctl(c->vfd, VIDIOC_QBUF, &cb) < 0) {
            free_v4l2_slots(c->cap_slots, c->cap_count);
            return false;
        }
    }

    int ct = V4L2_BUF_TYPE_VIDEO_CAPTURE_MPLANE;
    if (iris_xioctl(c->vfd, VIDIOC_STREAMON, &ct) < 0) {
        free_v4l2_slots(c->cap_slots, c->cap_count);
        return false;
    }
    c->cap_streaming = true;
    return true;
}

static void record_ticket(iris_context_t *c, uint64_t ticket, VASurfaceID surf_id)
{
    for (int i = 0; i < IRIS_MAX_PENDING_TICKETS; i++) {
        if (!c->tickets[i].active) {
            c->tickets[i].active = true;
            c->tickets[i].ticket = ticket;
            c->tickets[i].surf_id = surf_id;
            return;
        }
    }
    /* Evict oldest if full */
    c->tickets[0].active = true;
    c->tickets[0].ticket = ticket;
    c->tickets[0].surf_id = surf_id;
}

static VASurfaceID consume_ticket(iris_context_t *c, uint64_t ticket)
{
    for (int i = 0; i < IRIS_MAX_PENDING_TICKETS; i++) {
        if (c->tickets[i].active && c->tickets[i].ticket == ticket) {
            c->tickets[i].active = false;
            return c->tickets[i].surf_id;
        }
    }
    return VA_INVALID_SURFACE;
}

static void copy_capture_to_surface(iris_context_t *c, uint32_t cap_idx, iris_surface_t *s)
{
    if (!s->cpu_ptr || cap_idx >= c->cap_count || !c->cap_slots[cap_idx].ptr)
        return;

    const uint8_t *src = (const uint8_t *)c->cap_slots[cap_idx].ptr;
    const uint8_t *src_uv = src + (size_t)c->cap_bpl * c->cap_height;
    uint32_t bpp = (s->fourcc == VA_FOURCC_P010) ? 2U : 1U;
    uint32_t copy_bytes = s->width * bpp;
    if (copy_bytes > c->cap_bpl)
        copy_bytes = c->cap_bpl;
    uint32_t copy_h = s->height < c->cap_height ? s->height : c->cap_height;

    iris_dmabuf_sync(s->prime_fd, true, true);
    uint8_t *dst_y = (uint8_t *)s->cpu_ptr;
    uint8_t *dst_uv = dst_y + s->uv_offset;

    if (s->stride == c->cap_bpl) {
        size_t y_bytes = (size_t)copy_h * s->stride;
        size_t uv_bytes = (size_t)(copy_h / 2U) * s->stride;
        if (y_bytes <= s->uv_offset)
            memcpy(dst_y, src, y_bytes);
        if (s->uv_offset + uv_bytes <= s->size)
            memcpy(dst_uv, src_uv, uv_bytes);
    } else {
        for (uint32_t row = 0; row < copy_h; row++)
            memcpy(dst_y + (size_t)row * s->stride, src + (size_t)row * c->cap_bpl, copy_bytes);
        for (uint32_t row = 0; row < copy_h / 2U; row++)
            memcpy(dst_uv + (size_t)row * s->stride, src_uv + (size_t)row * c->cap_bpl, copy_bytes);
    }
    iris_dmabuf_sync(s->prime_fd, false, true);
}

static void drain_vdec_once(iris_driver_data_t *d, iris_context_t *c, int timeout_ms)
{
    struct pollfd pfd = { .fd = c->vfd, .events = POLLPRI | POLLIN };
    if (poll(&pfd, 1, timeout_ms) < 0)
        return;

    /* Drain finished OUTPUT buffers silently */
    for (;;) {
        struct v4l2_plane opl = {0};
        struct v4l2_buffer ob = {
            .type = V4L2_BUF_TYPE_VIDEO_OUTPUT_MPLANE,
            .memory = V4L2_MEMORY_MMAP,
            .length = 1,
            .m.planes = &opl,
        };
        if (iris_xioctl(c->vfd, VIDIOC_DQBUF, &ob) < 0)
            break;
    }

    if (c->src_change_subscribed) {
        struct v4l2_event ev = {0};
        while (iris_xioctl(c->vfd, VIDIOC_DQEVENT, &ev) == 0) {
            if (ev.type == V4L2_EVENT_SOURCE_CHANGE &&
                (ev.u.src_change.changes & V4L2_EVENT_SRC_CH_RESOLUTION)) {
                configure_capture_stream(c);
            }
        }
    }

    if (c->cap_streaming) {
        for (;;) {
            struct v4l2_plane cpl = {0};
            struct v4l2_buffer cb = {
                .type = V4L2_BUF_TYPE_VIDEO_CAPTURE_MPLANE,
                .memory = V4L2_MEMORY_MMAP,
                .length = 1,
                .m.planes = &cpl,
            };
            if (iris_xioctl(c->vfd, VIDIOC_DQBUF, &cb) < 0)
                break;

            if (cpl.bytesused > 0) {
                uint64_t ts = ((uint64_t)(uint32_t)cb.timestamp.tv_sec << 32) |
                              (uint64_t)(uint32_t)cb.timestamp.tv_usec;
                VASurfaceID sid = consume_ticket(c, ts);
                iris_surface_t *s = (sid != VA_INVALID_SURFACE) ? iris_get_surface(d, sid) : NULL;
                if (s) {
                    copy_capture_to_surface(c, cb.index, s);
                    s->status = VASurfaceReady;
                    s->pending_ctx = NULL;
                }
            }
            iris_xioctl(c->vfd, VIDIOC_QBUF, &cb);
        }
    }
}

static bool has_annexb_start_code(const uint8_t *p, uint32_t len)
{
    if (len >= 3 && p[0] == 0x00 && p[1] == 0x00 && p[2] == 0x01)
        return true;
    if (len >= 4 && p[0] == 0x00 && p[1] == 0x00 && p[2] == 0x00 && p[3] == 0x01)
        return true;
    return false;
}

static VAStatus build_h264_au(
    iris_driver_data_t *d, iris_context_t *c,
    uint8_t *dst, size_t cap, size_t *out_len)
{
    const VAPictureParameterBufferH264 *pic = NULL;
    const VAIQMatrixBufferH264 *iq = NULL;

    for (uint32_t i = 0; i < c->num_render_bufs; i++) {
        iris_buffer_t *b = iris_get_buffer(d, c->render_bufs[i]);
        if (!b || !b->data)
            continue;
        if (b->type == VAPictureParameterBufferType && b->size >= sizeof(*pic))
            pic = (const VAPictureParameterBufferH264 *)b->data;
        else if (b->type == VAIQMatrixBufferType && b->size >= sizeof(*iq))
            iq = (const VAIQMatrixBufferH264 *)b->data;
    }
    if (!pic)
        return VA_STATUS_ERROR_INVALID_BUFFER;

    /* Check if any slice is IDR or slice NAL type == 5 */
    bool need_sps_pps = !c->h264_sps_pps_sent;
    uint32_t sps_sig[6] = {
        pic->picture_width_in_mbs_minus1,
        pic->picture_height_in_mbs_minus1,
        pic->num_ref_frames,
        pic->seq_fields.value,
        pic->pic_fields.value,
        (uint32_t)pic->pic_init_qp_minus26,
    };
    uint32_t sig_crc = crc32_simple(sps_sig, sizeof(sps_sig));
    if (iq)
        sig_crc ^= crc32_simple(iq, sizeof(*iq));
    if (sig_crc != c->last_sps_crc)
        need_sps_pps = true;

    for (uint32_t i = 0; i < c->num_render_bufs && !need_sps_pps; i++) {
        iris_buffer_t *b = iris_get_buffer(d, c->render_bufs[i]);
        if (!b || !b->data || b->type != VASliceParameterBufferType)
            continue;
        const VASliceParameterBufferH264 *sp = (const VASliceParameterBufferH264 *)b->data;
        for (uint32_t j = 0; j < b->num_elements; j++) {
            if ((sp[j].slice_type % 5U) == 2U) {
                need_sps_pps = true;
                break;
            }
        }
    }

    size_t pos = 0;
    if (need_sps_pps) {
        size_t hdr_len = iris_h264_emit_sps_pps(
            pic, iq, c->config.profile, c->width, c->height,
            dst + pos, cap - pos);
        if (hdr_len == 0)
            return VA_STATUS_ERROR_ALLOCATION_FAILED;
        pos += hdr_len;
        c->h264_sps_pps_sent = true;
        c->last_sps_crc = sig_crc;
    }

    /* Emit slices: pair VASliceParameterBufferType with its following VASliceDataBufferType */
    for (uint32_t i = 0; i < c->num_render_bufs; i++) {
        iris_buffer_t *sp_buf = iris_get_buffer(d, c->render_bufs[i]);
        if (!sp_buf || !sp_buf->data)
            continue;

        if (sp_buf->type == VASliceParameterBufferType) {
            iris_buffer_t *sd_buf = NULL;
            for (uint32_t k = i + 1; k < c->num_render_bufs; k++) {
                iris_buffer_t *cand = iris_get_buffer(d, c->render_bufs[k]);
                if (cand && cand->type == VASliceDataBufferType) {
                    sd_buf = cand;
                    break;
                }
                if (cand && cand->type == VASliceParameterBufferType)
                    break;
            }
            if (!sd_buf || !sd_buf->data)
                continue;

            const uint8_t *sd = (const uint8_t *)sd_buf->data;
            const VASliceParameterBufferH264 *sp =
                (const VASliceParameterBufferH264 *)sp_buf->data;
            for (uint32_t j = 0; j < sp_buf->num_elements; j++) {
                uint32_t off = sp[j].slice_data_offset;
                uint32_t sz = sp[j].slice_data_size;
                if (off >= sd_buf->size || sz == 0)
                    continue;
                if (off + sz > sd_buf->size)
                    sz = sd_buf->size - off;
                const uint8_t *slice_ptr = sd + off;
                if (!has_annexb_start_code(slice_ptr, sz)) {
                    if (pos + 4 + sz > cap)
                        return VA_STATUS_ERROR_ALLOCATION_FAILED;
                    dst[pos++] = 0x00;
                    dst[pos++] = 0x00;
                    dst[pos++] = 0x00;
                    dst[pos++] = 0x01;
                } else {
                    if (pos + sz > cap)
                        return VA_STATUS_ERROR_ALLOCATION_FAILED;
                }
                memcpy(dst + pos, slice_ptr, sz);
                pos += sz;
            }
        }
    }

    if (pos == 0)
        return VA_STATUS_ERROR_INVALID_BUFFER;
    *out_len = pos;
    return VA_STATUS_SUCCESS;
}

static VAStatus build_hevc_au(
    iris_driver_data_t *d, iris_context_t *c,
    uint8_t *dst, size_t cap, size_t *out_len)
{
    const VAPictureParameterBufferHEVC *pic = NULL;
    const VAIQMatrixBufferHEVC *iq = NULL;

    for (uint32_t i = 0; i < c->num_render_bufs; i++) {
        iris_buffer_t *b = iris_get_buffer(d, c->render_bufs[i]);
        if (!b || !b->data)
            continue;
        if (b->type == VAPictureParameterBufferType && b->size >= sizeof(*pic))
            pic = (const VAPictureParameterBufferHEVC *)b->data;
        else if (b->type == VAIQMatrixBufferType && b->size >= sizeof(*iq))
            iq = (const VAIQMatrixBufferHEVC *)b->data;
    }
    if (!pic)
        return VA_STATUS_ERROR_INVALID_BUFFER;

    uint32_t sps_sig[7] = {
        pic->pic_width_in_luma_samples,
        pic->pic_height_in_luma_samples,
        pic->pic_fields.value,
        pic->slice_parsing_fields.value & ~(7U << 11), /* ignore per-pic RAP/IDR/Intra bits */
        ((uint32_t)pic->sps_max_dec_pic_buffering_minus1 << 16) |
            ((uint32_t)pic->bit_depth_luma_minus8 << 8) |
            pic->bit_depth_chroma_minus8,
        ((uint32_t)pic->log2_min_luma_coding_block_size_minus3 << 16) |
            ((uint32_t)pic->log2_diff_max_min_luma_coding_block_size << 8) |
            pic->num_short_term_ref_pic_sets,
        (uint32_t)pic->init_qp_minus26,
    };
    uint32_t sig_crc = crc32_simple(sps_sig, sizeof(sps_sig));
    if (iq)
        sig_crc ^= crc32_simple(iq, sizeof(*iq));

    bool need_hdrs = !c->h264_sps_pps_sent ||
                     (sig_crc != c->last_sps_crc) ||
                     pic->slice_parsing_fields.bits.RapPicFlag ||
                     pic->slice_parsing_fields.bits.IdrPicFlag;

    size_t pos = 0;
    if (need_hdrs) {
        size_t hdr_len = iris_hevc_emit_vps_sps_pps(
            pic, iq, c->config.profile, c->width, c->height,
            dst + pos, cap - pos);
        if (hdr_len == 0)
            return VA_STATUS_ERROR_ALLOCATION_FAILED;
        pos += hdr_len;
        c->h264_sps_pps_sent = true;
        c->last_sps_crc = sig_crc;
    }

    for (uint32_t i = 0; i < c->num_render_bufs; i++) {
        iris_buffer_t *sp_buf = iris_get_buffer(d, c->render_bufs[i]);
        if (!sp_buf || !sp_buf->data || sp_buf->type != VASliceParameterBufferType)
            continue;

        iris_buffer_t *sd_buf = NULL;
        for (uint32_t k = i + 1; k < c->num_render_bufs; k++) {
            iris_buffer_t *cand = iris_get_buffer(d, c->render_bufs[k]);
            if (cand && cand->type == VASliceDataBufferType) {
                sd_buf = cand;
                break;
            }
            if (cand && cand->type == VASliceParameterBufferType)
                break;
        }
        if (!sd_buf || !sd_buf->data)
            continue;

        const uint8_t *sd = (const uint8_t *)sd_buf->data;
        const VASliceParameterBufferHEVC *sp =
            (const VASliceParameterBufferHEVC *)sp_buf->data;
        for (uint32_t j = 0; j < sp_buf->num_elements; j++) {
            uint32_t off = sp[j].slice_data_offset;
            uint32_t sz = sp[j].slice_data_size;
            if (off >= sd_buf->size || sz == 0)
                continue;
            if (off + sz > sd_buf->size)
                sz = sd_buf->size - off;
            const uint8_t *slice_ptr = sd + off;
            if (!has_annexb_start_code(slice_ptr, sz)) {
                if (pos + 4 + sz > cap)
                    return VA_STATUS_ERROR_ALLOCATION_FAILED;
                dst[pos++] = 0x00;
                dst[pos++] = 0x00;
                dst[pos++] = 0x00;
                dst[pos++] = 0x01;
            } else {
                if (pos + sz > cap)
                    return VA_STATUS_ERROR_ALLOCATION_FAILED;
            }
            memcpy(dst + pos, slice_ptr, sz);
            pos += sz;
        }
    }

    if (pos == 0)
        return VA_STATUS_ERROR_INVALID_BUFFER;
    *out_len = pos;
    return VA_STATUS_SUCCESS;
}

static VAStatus build_vp9_au(
    iris_driver_data_t *d, iris_context_t *c,
    uint8_t *dst, size_t cap, size_t *out_len)
{
    size_t pos = 0;
    for (uint32_t i = 0; i < c->num_render_bufs; i++) {
        iris_buffer_t *b = iris_get_buffer(d, c->render_bufs[i]);
        if (!b || !b->data || b->type != VASliceDataBufferType)
            continue;
        if (pos + b->size > cap)
            return VA_STATUS_ERROR_ALLOCATION_FAILED;
        memcpy(dst + pos, b->data, b->size);
        pos += b->size;
    }
    if (pos == 0)
        return VA_STATUS_ERROR_INVALID_BUFFER;
    *out_len = pos;
    return VA_STATUS_SUCCESS;
}

VAStatus iris_dec_end_picture(
    iris_driver_data_t *d, iris_context_t *c, iris_surface_t *target)
{
    if (!init_vdec_device(c))
        return VA_STATUS_ERROR_OPERATION_FAILED;

    /* Reclaim any finished slots before acquiring an OUTPUT buffer */
    drain_vdec_once(d, c, 0);

    uint32_t slot_idx = c->out_next_idx % c->out_count;
    c->out_next_idx++;

    uint8_t *dst = (uint8_t *)c->out_slots[slot_idx].ptr;
    size_t cap = c->out_slots[slot_idx].length;
    size_t au_len = 0;
    VAStatus st;

    if (c->v4l2_fourcc == V4L2_PIX_FMT_H264)
        st = build_h264_au(d, c, dst, cap, &au_len);
    else if (c->v4l2_fourcc == V4L2_PIX_FMT_HEVC)
        st = build_hevc_au(d, c, dst, cap, &au_len);
    else if (c->v4l2_fourcc == V4L2_PIX_FMT_VP9)
        st = build_vp9_au(d, c, dst, cap, &au_len);
    else
        st = VA_STATUS_ERROR_UNSUPPORTED_PROFILE;

    if (st != VA_STATUS_SUCCESS)
        return st;

    uint64_t ticket = ++c->next_ticket;
    if (ticket == 0)
        ticket = ++c->next_ticket;

    record_ticket(c, ticket, target->id);
    target->status = VASurfaceRendering;
    target->pending_ticket = ticket;
    target->pending_ctx = c;

    struct v4l2_plane opl = { .bytesused = (uint32_t)au_len };
    struct v4l2_buffer ob = {
        .type = V4L2_BUF_TYPE_VIDEO_OUTPUT_MPLANE,
        .memory = V4L2_MEMORY_MMAP,
        .index = slot_idx,
        .length = 1,
        .m.planes = &opl,
    };
    ob.timestamp.tv_sec = (time_t)(ticket >> 32);
    ob.timestamp.tv_usec = (suseconds_t)(ticket & 0xFFFFFFFFU);

    /* If queue happened to be busy, poll briefly for OUTPUT space */
    for (int tries = 0; tries < 20; tries++) {
        if (iris_xioctl(c->vfd, VIDIOC_QBUF, &ob) == 0)
            break;
        if (errno != EAGAIN && errno != EBUSY)
            return VA_STATUS_ERROR_OPERATION_FAILED;
        drain_vdec_once(d, c, 10);
    }

    drain_vdec_once(d, c, c->cap_streaming ? 1 : 50);
    return VA_STATUS_SUCCESS;
}

VAStatus iris_dec_sync_surface(
    iris_driver_data_t *d, iris_context_t *c,
    iris_surface_t *target, uint64_t timeout_ns)
{
    if (!c || c->vfd < 0) {
        target->status = VASurfaceReady;
        target->pending_ctx = NULL;
        return VA_STATUS_SUCCESS;
    }

    int total_ms = (int)(timeout_ns / 1000000ULL);
    if (timeout_ns > 0 && total_ms < 50)
        total_ms = 50;
    if (total_ms > 500)
        total_ms = 500;

    int elapsed = 0;
    while (target->status == VASurfaceRendering && elapsed <= total_ms) {
        drain_vdec_once(d, c, total_ms == 0 ? 0 : 10);
        if (total_ms == 0 || target->status != VASurfaceRendering)
            break;
        elapsed += 10;
    }

    /*
     * If still in-flight after initial wait (e.g. end-of-stream buffered frame
     * or IPP frame taking slightly longer), trigger drain via V4L2_DEC_CMD_STOP
     * when polling specifically waited >0ms, or keep ready if flushed.
     */
    if (timeout_ns > 0 && target->status == VASurfaceRendering) {
        for (int extra = 0; extra < 40 && target->status == VASurfaceRendering; extra++)
            drain_vdec_once(d, c, 10);
    }

    return VA_STATUS_SUCCESS;
}
