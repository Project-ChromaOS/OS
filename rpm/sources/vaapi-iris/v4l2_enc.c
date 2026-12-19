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

static void free_enc_slots(iris_v4l2_buf_slot_t *slots, uint32_t count)
{
    for (uint32_t i = 0; i < count; i++) {
        if (slots[i].ptr) {
            munmap(slots[i].ptr, slots[i].length);
            slots[i].ptr = NULL;
        }
        slots[i].length = 0;
    }
}

void iris_enc_destroy(iris_driver_data_t *d, iris_context_t *c)
{
    (void)d;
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
        if (!c->enc_out_is_dmabuf)
            free_enc_slots(c->out_slots, c->out_count);
        free_enc_slots(c->cap_slots, c->cap_count);
        close(c->vfd);
        c->vfd = -1;
    }
    c->out_count = 0;
    c->cap_count = 0;
    c->enc_configured = false;
}

static void set_ctrl(int fd, uint32_t id, int32_t val)
{
    struct v4l2_control ctrl = { .id = id, .value = val };
    iris_xioctl(fd, VIDIOC_S_CTRL, &ctrl);
}

static int32_t map_h264_profile(VAProfile p)
{
    switch (p) {
    case VAProfileH264ConstrainedBaseline:
        return V4L2_MPEG_VIDEO_H264_PROFILE_CONSTRAINED_BASELINE;
#pragma GCC diagnostic push
#pragma GCC diagnostic ignored "-Wdeprecated-declarations"
    case VAProfileH264Baseline:
        return V4L2_MPEG_VIDEO_H264_PROFILE_BASELINE;
#pragma GCC diagnostic pop
    case VAProfileH264Main:
        return V4L2_MPEG_VIDEO_H264_PROFILE_MAIN;
    case VAProfileH264High:
    default:
        return V4L2_MPEG_VIDEO_H264_PROFILE_HIGH;
    }
}

static int32_t map_h264_level(uint8_t level_idc)
{
    switch (level_idc) {
    case 10: return V4L2_MPEG_VIDEO_H264_LEVEL_1_0;
    case 11: return V4L2_MPEG_VIDEO_H264_LEVEL_1_1;
    case 12: return V4L2_MPEG_VIDEO_H264_LEVEL_1_2;
    case 13: return V4L2_MPEG_VIDEO_H264_LEVEL_1_3;
    case 20: return V4L2_MPEG_VIDEO_H264_LEVEL_2_0;
    case 21: return V4L2_MPEG_VIDEO_H264_LEVEL_2_1;
    case 22: return V4L2_MPEG_VIDEO_H264_LEVEL_2_2;
    case 30: return V4L2_MPEG_VIDEO_H264_LEVEL_3_0;
    case 31: return V4L2_MPEG_VIDEO_H264_LEVEL_3_1;
    case 32: return V4L2_MPEG_VIDEO_H264_LEVEL_3_2;
    case 40: return V4L2_MPEG_VIDEO_H264_LEVEL_4_0;
    case 41: return V4L2_MPEG_VIDEO_H264_LEVEL_4_1;
    case 42: return V4L2_MPEG_VIDEO_H264_LEVEL_4_2;
    case 50: return V4L2_MPEG_VIDEO_H264_LEVEL_5_0;
    case 51: return V4L2_MPEG_VIDEO_H264_LEVEL_5_1;
    case 52: return V4L2_MPEG_VIDEO_H264_LEVEL_5_2;
    default: return V4L2_MPEG_VIDEO_H264_LEVEL_4_2;
    }
}

static int32_t map_hevc_level(uint8_t general_level_idc)
{
    switch (general_level_idc) {
    case 30: return V4L2_MPEG_VIDEO_HEVC_LEVEL_1;
    case 60: return V4L2_MPEG_VIDEO_HEVC_LEVEL_2;
    case 63: return V4L2_MPEG_VIDEO_HEVC_LEVEL_2_1;
    case 90: return V4L2_MPEG_VIDEO_HEVC_LEVEL_3;
    case 93: return V4L2_MPEG_VIDEO_HEVC_LEVEL_3_1;
    case 120: return V4L2_MPEG_VIDEO_HEVC_LEVEL_4;
    case 123: return V4L2_MPEG_VIDEO_HEVC_LEVEL_4_1;
    case 150: return V4L2_MPEG_VIDEO_HEVC_LEVEL_5;
    case 153: return V4L2_MPEG_VIDEO_HEVC_LEVEL_5_1;
    case 156: return V4L2_MPEG_VIDEO_HEVC_LEVEL_5_2;
    default: return V4L2_MPEG_VIDEO_HEVC_LEVEL_5;
    }
}

static bool init_venc_device(
    iris_context_t *c, iris_surface_t *src,
    uint32_t level_idc, bool entropy_cabac)
{
    int fd = open(IRIS_VENC_DEV, O_RDWR | O_NONBLOCK | O_CLOEXEC);
    if (fd < 0)
        return false;

    struct v4l2_format out_fmt = {0};
    out_fmt.type = V4L2_BUF_TYPE_VIDEO_OUTPUT_MPLANE;
    out_fmt.fmt.pix_mp.width = c->width;
    out_fmt.fmt.pix_mp.height = c->height;
    out_fmt.fmt.pix_mp.pixelformat = V4L2_PIX_FMT_NV12;
    out_fmt.fmt.pix_mp.num_planes = 1;
    if (iris_xioctl(fd, VIDIOC_S_FMT, &out_fmt) < 0) {
        close(fd);
        return false;
    }

    c->cap_width = out_fmt.fmt.pix_mp.width;
    c->cap_height = out_fmt.fmt.pix_mp.height;
    c->cap_bpl = out_fmt.fmt.pix_mp.plane_fmt[0].bytesperline;
    c->cap_sizeimage = out_fmt.fmt.pix_mp.plane_fmt[0].sizeimage;

    struct v4l2_format cap_fmt = {0};
    cap_fmt.type = V4L2_BUF_TYPE_VIDEO_CAPTURE_MPLANE;
    cap_fmt.fmt.pix_mp.width = c->width;
    cap_fmt.fmt.pix_mp.height = c->height;
    cap_fmt.fmt.pix_mp.pixelformat = c->v4l2_fourcc;
    cap_fmt.fmt.pix_mp.num_planes = 1;
    uint32_t bs_sz = c->width * c->height * 2U;
    if (bs_sz < 2U * 1024U * 1024U)
        bs_sz = 2U * 1024U * 1024U;
    cap_fmt.fmt.pix_mp.plane_fmt[0].sizeimage = bs_sz;
    if (iris_xioctl(fd, VIDIOC_S_FMT, &cap_fmt) < 0) {
        close(fd);
        return false;
    }

    struct v4l2_streamparm parm = {0};
    parm.type = V4L2_BUF_TYPE_VIDEO_OUTPUT_MPLANE;
    parm.parm.output.timeperframe.numerator = c->enc_fps_den ? c->enc_fps_den : 1;
    parm.parm.output.timeperframe.denominator = c->enc_fps_num ? c->enc_fps_num : 30;
    iris_xioctl(fd, VIDIOC_S_PARM, &parm);

    set_ctrl(fd, V4L2_CID_MPEG_VIDEO_HEADER_MODE, V4L2_MPEG_VIDEO_HEADER_MODE_JOINED_WITH_1ST_FRAME);
    set_ctrl(fd, V4L2_CID_MPEG_VIDEO_PREPEND_SPSPPS_TO_IDR, 1);
    set_ctrl(fd, V4L2_CID_MPEG_VIDEO_B_FRAMES, 0);
    set_ctrl(fd, V4L2_CID_MPEG_VIDEO_GOP_SIZE, c->enc_gop ? (int32_t)c->enc_gop : 60);
    set_ctrl(fd, V4L2_CID_MPEG_VIDEO_BITRATE_MODE,
             (c->config.rc_mode == VA_RC_CBR)
                 ? V4L2_MPEG_VIDEO_BITRATE_MODE_CBR
                 : V4L2_MPEG_VIDEO_BITRATE_MODE_VBR);
    uint32_t br = c->enc_bitrate ? c->enc_bitrate : 4000000U;
    set_ctrl(fd, V4L2_CID_MPEG_VIDEO_BITRATE, (int32_t)br);
    set_ctrl(fd, V4L2_CID_MPEG_VIDEO_BITRATE_PEAK, (int32_t)(br + br / 4U));

    if (c->v4l2_fourcc == V4L2_PIX_FMT_H264) {
        set_ctrl(fd, V4L2_CID_MPEG_VIDEO_H264_PROFILE, map_h264_profile(c->config.profile));
        if (level_idc)
            set_ctrl(fd, V4L2_CID_MPEG_VIDEO_H264_LEVEL, map_h264_level((uint8_t)level_idc));
        set_ctrl(fd, V4L2_CID_MPEG_VIDEO_H264_ENTROPY_MODE,
                 (c->config.profile == VAProfileH264ConstrainedBaseline || !entropy_cabac)
                     ? V4L2_MPEG_VIDEO_H264_ENTROPY_MODE_CAVLC
                     : V4L2_MPEG_VIDEO_H264_ENTROPY_MODE_CABAC);
        if (c->enc_init_qp >= 1 && c->enc_init_qp <= 51) {
            set_ctrl(fd, V4L2_CID_MPEG_VIDEO_H264_I_FRAME_QP, (int32_t)c->enc_init_qp);
            set_ctrl(fd, V4L2_CID_MPEG_VIDEO_H264_P_FRAME_QP, (int32_t)c->enc_init_qp);
        }
    } else {
        set_ctrl(fd, V4L2_CID_MPEG_VIDEO_HEVC_PROFILE, V4L2_MPEG_VIDEO_HEVC_PROFILE_MAIN);
        if (level_idc)
            set_ctrl(fd, V4L2_CID_MPEG_VIDEO_HEVC_LEVEL, map_hevc_level((uint8_t)level_idc));
        if (c->enc_init_qp >= 1 && c->enc_init_qp <= 51) {
            set_ctrl(fd, V4L2_CID_MPEG_VIDEO_HEVC_I_FRAME_QP, (int32_t)c->enc_init_qp);
            set_ctrl(fd, V4L2_CID_MPEG_VIDEO_HEVC_P_FRAME_QP, (int32_t)c->enc_init_qp);
        }
    }

    bool can_dmabuf = (src && src->prime_fd >= 0 &&
                       src->stride == c->cap_bpl &&
                       src->uv_offset == c->cap_bpl * c->cap_height &&
                       src->size >= c->cap_sizeimage);

    struct v4l2_requestbuffers ro = {
        .count = 4,
        .type = V4L2_BUF_TYPE_VIDEO_OUTPUT_MPLANE,
        .memory = can_dmabuf ? V4L2_MEMORY_DMABUF : V4L2_MEMORY_MMAP,
    };
    if (iris_xioctl(fd, VIDIOC_REQBUFS, &ro) < 0 || ro.count == 0) {
        can_dmabuf = false;
        ro.memory = V4L2_MEMORY_MMAP;
        if (iris_xioctl(fd, VIDIOC_REQBUFS, &ro) < 0 || ro.count == 0) {
            close(fd);
            return false;
        }
    }
    c->enc_out_is_dmabuf = can_dmabuf;
    c->out_count = ro.count;
    if (c->out_count > IRIS_V4L2_POOL_SIZE)
        c->out_count = IRIS_V4L2_POOL_SIZE;

    if (!can_dmabuf) {
        for (uint32_t i = 0; i < c->out_count; i++) {
            struct v4l2_plane opl = {0};
            struct v4l2_buffer ob = {
                .type = V4L2_BUF_TYPE_VIDEO_OUTPUT_MPLANE,
                .memory = V4L2_MEMORY_MMAP,
                .index = i,
                .length = 1,
                .m.planes = &opl,
            };
            if (iris_xioctl(fd, VIDIOC_QUERYBUF, &ob) < 0) {
                free_enc_slots(c->out_slots, c->out_count);
                close(fd);
                return false;
            }
            void *p = mmap(NULL, opl.length, PROT_READ | PROT_WRITE, MAP_SHARED,
                           fd, (off_t)opl.m.mem_offset);
            if (p == MAP_FAILED) {
                free_enc_slots(c->out_slots, c->out_count);
                close(fd);
                return false;
            }
            c->out_slots[i].ptr = p;
            c->out_slots[i].length = opl.length;
        }
    }

    struct v4l2_requestbuffers rc = {
        .count = 4,
        .type = V4L2_BUF_TYPE_VIDEO_CAPTURE_MPLANE,
        .memory = V4L2_MEMORY_MMAP,
    };
    if (iris_xioctl(fd, VIDIOC_REQBUFS, &rc) < 0 || rc.count == 0) {
        if (!can_dmabuf)
            free_enc_slots(c->out_slots, c->out_count);
        close(fd);
        return false;
    }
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
        if (iris_xioctl(fd, VIDIOC_QUERYBUF, &cb) < 0) {
            free_enc_slots(c->cap_slots, c->cap_count);
            if (!can_dmabuf)
                free_enc_slots(c->out_slots, c->out_count);
            close(fd);
            return false;
        }
        void *p = mmap(NULL, cpl.length, PROT_READ | PROT_WRITE, MAP_SHARED,
                       fd, (off_t)cpl.m.mem_offset);
        if (p == MAP_FAILED) {
            free_enc_slots(c->cap_slots, c->cap_count);
            if (!can_dmabuf)
                free_enc_slots(c->out_slots, c->out_count);
            close(fd);
            return false;
        }
        c->cap_slots[i].ptr = p;
        c->cap_slots[i].length = cpl.length;

        if (iris_xioctl(fd, VIDIOC_QBUF, &cb) < 0) {
            free_enc_slots(c->cap_slots, c->cap_count);
            if (!can_dmabuf)
                free_enc_slots(c->out_slots, c->out_count);
            close(fd);
            return false;
        }
    }

    int ot = V4L2_BUF_TYPE_VIDEO_OUTPUT_MPLANE;
    int ct = V4L2_BUF_TYPE_VIDEO_CAPTURE_MPLANE;
    if (iris_xioctl(fd, VIDIOC_STREAMON, &ot) < 0 ||
        iris_xioctl(fd, VIDIOC_STREAMON, &ct) < 0) {
        iris_xioctl(fd, VIDIOC_STREAMOFF, &ot);
        free_enc_slots(c->cap_slots, c->cap_count);
        if (!can_dmabuf)
            free_enc_slots(c->out_slots, c->out_count);
        close(fd);
        return false;
    }

    c->out_streaming = true;
    c->cap_streaming = true;
    c->vfd = fd;
    c->enc_configured = true;
    return true;
}

static void copy_surface_to_enc_mmap(iris_context_t *c, iris_surface_t *src, uint32_t out_idx)
{
    uint8_t *dst = (uint8_t *)c->out_slots[out_idx].ptr;
    uint8_t *dst_uv = dst + (size_t)c->cap_bpl * c->cap_height;
    const uint8_t *sy = (const uint8_t *)src->cpu_ptr;
    const uint8_t *suv = sy + src->uv_offset;
    uint32_t copy_w = src->width < c->cap_bpl ? src->width : c->cap_bpl;
    uint32_t copy_h = src->height < c->cap_height ? src->height : c->cap_height;

    iris_dmabuf_sync(src->prime_fd, true, false);
    for (uint32_t row = 0; row < copy_h; row++)
        memcpy(dst + (size_t)row * c->cap_bpl, sy + (size_t)row * src->stride, copy_w);
    for (uint32_t row = 0; row < copy_h / 2U; row++)
        memcpy(dst_uv + (size_t)row * c->cap_bpl, suv + (size_t)row * src->stride, copy_w);
    iris_dmabuf_sync(src->prime_fd, false, false);
}

VAStatus iris_enc_end_picture(
    iris_driver_data_t *d, iris_context_t *c, iris_surface_t *src)
{
    VABufferID coded_id = VA_INVALID_ID;
    bool force_idr = false;
    uint32_t level_idc = 0;
    bool entropy_cabac = true;

    for (uint32_t i = 0; i < c->num_render_bufs; i++) {
        iris_buffer_t *b = iris_get_buffer(d, c->render_bufs[i]);
        if (!b || !b->data)
            continue;

        if (b->type == VAEncSequenceParameterBufferType) {
            if (c->v4l2_fourcc == V4L2_PIX_FMT_H264 &&
                b->size >= sizeof(VAEncSequenceParameterBufferH264)) {
                const VAEncSequenceParameterBufferH264 *seq =
                    (const VAEncSequenceParameterBufferH264 *)b->data;
                level_idc = seq->level_idc;
                if (seq->intra_idr_period)
                    c->enc_gop = seq->intra_idr_period;
                else if (seq->intra_period)
                    c->enc_gop = seq->intra_period;
                if (seq->bits_per_second)
                    c->enc_bitrate = seq->bits_per_second;
            } else if (c->v4l2_fourcc == V4L2_PIX_FMT_HEVC &&
                       b->size >= sizeof(VAEncSequenceParameterBufferHEVC)) {
                const VAEncSequenceParameterBufferHEVC *seq =
                    (const VAEncSequenceParameterBufferHEVC *)b->data;
                level_idc = seq->general_level_idc;
                if (seq->intra_idr_period)
                    c->enc_gop = seq->intra_idr_period;
                else if (seq->intra_period)
                    c->enc_gop = seq->intra_period;
                if (seq->bits_per_second)
                    c->enc_bitrate = seq->bits_per_second;
            }
        } else if (b->type == VAEncPictureParameterBufferType) {
            if (c->v4l2_fourcc == V4L2_PIX_FMT_H264 &&
                b->size >= sizeof(VAEncPictureParameterBufferH264)) {
                const VAEncPictureParameterBufferH264 *pic =
                    (const VAEncPictureParameterBufferH264 *)b->data;
                coded_id = pic->coded_buf;
                if (pic->pic_fields.bits.idr_pic_flag)
                    force_idr = true;
                entropy_cabac = pic->pic_fields.bits.entropy_coding_mode_flag != 0;
                if (pic->pic_init_qp)
                    c->enc_init_qp = pic->pic_init_qp;
            } else if (c->v4l2_fourcc == V4L2_PIX_FMT_HEVC &&
                       b->size >= sizeof(VAEncPictureParameterBufferHEVC)) {
                const VAEncPictureParameterBufferHEVC *pic =
                    (const VAEncPictureParameterBufferHEVC *)b->data;
                coded_id = pic->coded_buf;
                if (pic->pic_fields.bits.coding_type == 0)
                    force_idr = true;
                if (pic->pic_init_qp)
                    c->enc_init_qp = pic->pic_init_qp;
            }
        } else if (b->type == VAEncMiscParameterBufferType &&
                   b->size >= sizeof(VAEncMiscParameterBuffer)) {
            const VAEncMiscParameterBuffer *misc =
                (const VAEncMiscParameterBuffer *)b->data;
            if (misc->type == VAEncMiscParameterTypeRateControl &&
                b->size >= sizeof(VAEncMiscParameterBuffer) + sizeof(VAEncMiscParameterRateControl)) {
                const VAEncMiscParameterRateControl *rc =
                    (const VAEncMiscParameterRateControl *)misc->data;
                if (rc->bits_per_second) {
                    uint32_t target_bps = rc->bits_per_second;
                    if (rc->target_percentage > 0 && rc->target_percentage < 100 &&
                        c->config.rc_mode != VA_RC_CBR) {
                        target_bps = (uint32_t)(((uint64_t)rc->bits_per_second * rc->target_percentage) / 100ULL);
                    }
                    c->enc_bitrate = target_bps;
                    if (c->enc_configured) {
                        set_ctrl(c->vfd, V4L2_CID_MPEG_VIDEO_BITRATE, (int32_t)c->enc_bitrate);
                        set_ctrl(c->vfd, V4L2_CID_MPEG_VIDEO_BITRATE_PEAK, (int32_t)rc->bits_per_second);
                    }
                }
            } else if (misc->type == VAEncMiscParameterTypeFrameRate &&
                       b->size >= sizeof(VAEncMiscParameterBuffer) + sizeof(VAEncMiscParameterFrameRate)) {
                const VAEncMiscParameterFrameRate *fr =
                    (const VAEncMiscParameterFrameRate *)misc->data;
                uint32_t fps_num = fr->framerate & 0xFFFFU;
                uint32_t fps_den = (fr->framerate >> 16) & 0xFFFFU;
                if (fps_num) {
                    c->enc_fps_num = fps_num;
                    c->enc_fps_den = fps_den ? fps_den : 1U;
                }
            }
        }
    }

    iris_buffer_t *coded_buf = iris_get_buffer(d, coded_id);
    if (!coded_buf || coded_buf->type != VAEncCodedBufferType)
        return VA_STATUS_ERROR_INVALID_BUFFER;

    if (!c->enc_configured) {
        if (!init_venc_device(c, src, level_idc, entropy_cabac))
            return VA_STATUS_ERROR_OPERATION_FAILED;
        force_idr = true;
    }

    if (force_idr)
        set_ctrl(c->vfd, V4L2_CID_MPEG_VIDEO_FORCE_KEY_FRAME, 1);

    uint32_t out_idx = c->out_next_idx % c->out_count;
    c->out_next_idx++;

    struct v4l2_plane opl = {0};
    struct v4l2_buffer ob = {
        .type = V4L2_BUF_TYPE_VIDEO_OUTPUT_MPLANE,
        .memory = c->enc_out_is_dmabuf ? V4L2_MEMORY_DMABUF : V4L2_MEMORY_MMAP,
        .index = out_idx,
        .length = 1,
        .m.planes = &opl,
    };

    if (c->enc_out_is_dmabuf) {
        opl.m.fd = src->prime_fd;
        opl.length = src->size;
        opl.bytesused = c->cap_sizeimage ? c->cap_sizeimage : src->size;
    } else {
        copy_surface_to_enc_mmap(c, src, out_idx);
        opl.bytesused = c->cap_sizeimage;
    }

    if (iris_xioctl(c->vfd, VIDIOC_QBUF, &ob) < 0)
        return VA_STATUS_ERROR_OPERATION_FAILED;

    struct pollfd pfd = { .fd = c->vfd, .events = POLLIN };
    if (poll(&pfd, 1, 1000) <= 0)
        return VA_STATUS_ERROR_OPERATION_FAILED;

    struct v4l2_plane cpl = {0};
    struct v4l2_buffer cb = {
        .type = V4L2_BUF_TYPE_VIDEO_CAPTURE_MPLANE,
        .memory = V4L2_MEMORY_MMAP,
        .length = 1,
        .m.planes = &cpl,
    };
    if (iris_xioctl(c->vfd, VIDIOC_DQBUF, &cb) < 0)
        return VA_STATUS_ERROR_OPERATION_FAILED;

    uint32_t encoded_bytes = cpl.bytesused;
    const uint8_t *bs = (const uint8_t *)c->cap_slots[cb.index].ptr;

    uint32_t needed = coded_buf->coded_offset + encoded_bytes;
    if (needed > coded_buf->alloc_size) {
        void *grown = realloc(coded_buf->data, needed);
        if (!grown) {
            iris_xioctl(c->vfd, VIDIOC_QBUF, &cb);
            return VA_STATUS_ERROR_ALLOCATION_FAILED;
        }
        coded_buf->data = grown;
        coded_buf->alloc_size = needed;
    }

    uint8_t *payload = (uint8_t *)coded_buf->data + coded_buf->coded_offset;
    memcpy(payload, bs, encoded_bytes);
    coded_buf->coded_bytes = encoded_bytes;
    coded_buf->coded_status = (cb.flags & V4L2_BUF_FLAG_KEYFRAME) ? 0U : 0U;

    VACodedBufferSegment *seg = (VACodedBufferSegment *)coded_buf->data;
    memset(seg, 0, sizeof(*seg));
    seg->size = encoded_bytes;
    seg->bit_offset = 0;
    seg->status = coded_buf->coded_status;
    seg->buf = payload;
    seg->next = NULL;

    iris_xioctl(c->vfd, VIDIOC_QBUF, &cb);

    /* Reclaim the OUTPUT buffer immediately so caller can overwrite src */
    struct v4l2_plane done_opl = {0};
    struct v4l2_buffer done_ob = {
        .type = V4L2_BUF_TYPE_VIDEO_OUTPUT_MPLANE,
        .memory = c->enc_out_is_dmabuf ? V4L2_MEMORY_DMABUF : V4L2_MEMORY_MMAP,
        .length = 1,
        .m.planes = &done_opl,
    };
    for (int i = 0; i < 20; i++) {
        if (iris_xioctl(c->vfd, VIDIOC_DQBUF, &done_ob) == 0)
            break;
        if (errno != EAGAIN)
            break;
        struct pollfd opfd = { .fd = c->vfd, .events = POLLOUT };
        poll(&opfd, 1, 10);
    }

    return VA_STATUS_SUCCESS;
}
