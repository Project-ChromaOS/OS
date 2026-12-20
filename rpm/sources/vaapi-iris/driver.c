#include "iris_va.h"
#include <stdlib.h>
#include <string.h>
#include <unistd.h>
#include <fcntl.h>
#include <errno.h>
#include <sys/ioctl.h>
#include <linux/videodev2.h>

int iris_xioctl(int fd, unsigned long req, void *arg)
{
    int r;
    do {
        r = ioctl(fd, req, arg);
    } while (r == -1 && errno == EINTR);
    return r;
}

static uint32_t get_idx(VAGenericID id, uint32_t expected_tag, uint32_t max_n)
{
    if ((id & ~IRIS_TAG_MASK) != expected_tag)
        return UINT32_MAX;
    uint32_t idx = (id & IRIS_TAG_MASK) - 1U;
    return (idx < max_n) ? idx : UINT32_MAX;
}

iris_config_t *iris_get_config(iris_driver_data_t *d, VAConfigID id)
{
    uint32_t idx = get_idx(id, IRIS_TAG_CONFIG, IRIS_MAX_CONFIGS);
    return (idx != UINT32_MAX && d->configs[idx].in_use) ? &d->configs[idx] : NULL;
}

iris_context_t *iris_get_context(iris_driver_data_t *d, VAContextID id)
{
    uint32_t idx = get_idx(id, IRIS_TAG_CONTEXT, IRIS_MAX_CONTEXTS);
    return (idx != UINT32_MAX && d->contexts[idx].in_use) ? &d->contexts[idx] : NULL;
}

iris_surface_t *iris_get_surface(iris_driver_data_t *d, VASurfaceID id)
{
    uint32_t idx = get_idx(id, IRIS_TAG_SURFACE, IRIS_MAX_SURFACES);
    return (idx != UINT32_MAX && d->surfaces[idx].in_use) ? &d->surfaces[idx] : NULL;
}

iris_buffer_t *iris_get_buffer(iris_driver_data_t *d, VABufferID id)
{
    uint32_t idx = get_idx(id, IRIS_TAG_BUFFER, IRIS_MAX_BUFFERS);
    return (idx != UINT32_MAX && d->buffers[idx].in_use) ? &d->buffers[idx] : NULL;
}

iris_image_t *iris_get_image(iris_driver_data_t *d, VAImageID id)
{
    uint32_t idx = get_idx(id, IRIS_TAG_IMAGE, IRIS_MAX_IMAGES);
    return (idx != UINT32_MAX && d->images[idx].in_use) ? &d->images[idx] : NULL;
}

static void probe_v4l2_caps(iris_driver_data_t *d)
{
    struct v4l2_fmtdesc fdesc;

    int dfd = open(IRIS_VDEC_DEV, O_RDWR | O_NONBLOCK | O_CLOEXEC);
    if (dfd >= 0) {
        d->has_vdec = true;
        for (uint32_t i = 0;; i++) {
            memset(&fdesc, 0, sizeof(fdesc));
            fdesc.index = i;
            fdesc.type = V4L2_BUF_TYPE_VIDEO_OUTPUT_MPLANE;
            if (iris_xioctl(dfd, VIDIOC_ENUM_FMT, &fdesc) < 0)
                break;
            if (fdesc.pixelformat == V4L2_PIX_FMT_H264)
                d->has_h264_dec = true;
            else if (fdesc.pixelformat == V4L2_PIX_FMT_HEVC)
                d->has_hevc_dec = true;
            else if (fdesc.pixelformat == V4L2_PIX_FMT_VP9)
                d->has_vp9_dec = true;
        }
        close(dfd);
    }

    int efd = open(IRIS_VENC_DEV, O_RDWR | O_NONBLOCK | O_CLOEXEC);
    if (efd >= 0) {
        d->has_venc = true;
        for (uint32_t i = 0;; i++) {
            memset(&fdesc, 0, sizeof(fdesc));
            fdesc.index = i;
            fdesc.type = V4L2_BUF_TYPE_VIDEO_CAPTURE_MPLANE;
            if (iris_xioctl(efd, VIDIOC_ENUM_FMT, &fdesc) < 0)
                break;
            if (fdesc.pixelformat == V4L2_PIX_FMT_H264)
                d->has_h264_enc = true;
            else if (fdesc.pixelformat == V4L2_PIX_FMT_HEVC)
                d->has_hevc_enc = true;
        }
        close(efd);
    }
}

static bool is_h264_profile(VAProfile p)
{
#pragma GCC diagnostic push
#pragma GCC diagnostic ignored "-Wdeprecated-declarations"
    return p == VAProfileH264ConstrainedBaseline ||
           p == VAProfileH264Main ||
           p == VAProfileH264High ||
           p == VAProfileH264Baseline;
#pragma GCC diagnostic pop
}

static bool is_10bit_profile(VAProfile p)
{
    return p == VAProfileHEVCMain10 || p == VAProfileVP9Profile2;
}

static uint32_t expected_rt_format(VAProfile p)
{
    if (p == VAProfileNone)
        return VA_RT_FORMAT_YUV420 | VA_RT_FORMAT_YUV420_10 | VA_RT_FORMAT_RGB32;
    return is_10bit_profile(p) ? VA_RT_FORMAT_YUV420_10 : VA_RT_FORMAT_YUV420;
}

static bool profile_supported(iris_driver_data_t *d, VAProfile p)
{
    if (p == VAProfileNone)
        return true;
    if (is_h264_profile(p))
        return d->has_h264_dec || d->has_h264_enc;
    if (p == VAProfileVP9Profile0 || p == VAProfileVP9Profile2)
        return d->has_vp9_dec;
    if (p == VAProfileHEVCMain)
        return d->has_hevc_dec || d->has_hevc_enc;
    if (p == VAProfileHEVCMain10)
        return d->has_hevc_dec;
    return false;
}

static VAStatus iris_QueryConfigProfiles(
    VADriverContextP ctx, VAProfile *profile_list, int *num_profiles)
{
    iris_driver_data_t *d = iris_drv(ctx);
    static const VAProfile all_profiles[] = {
        VAProfileH264ConstrainedBaseline,
        VAProfileH264Main,
        VAProfileH264High,
        VAProfileVP9Profile0,
        VAProfileVP9Profile2,
        VAProfileHEVCMain,
        VAProfileHEVCMain10,
        VAProfileNone,
    };
    int count = 0;
    for (size_t i = 0; i < sizeof(all_profiles) / sizeof(all_profiles[0]); i++) {
        if (profile_supported(d, all_profiles[i])) {
            if (profile_list)
                profile_list[count] = all_profiles[i];
            count++;
        }
    }
    if (num_profiles)
        *num_profiles = count;
    return VA_STATUS_SUCCESS;
}

static VAStatus iris_QueryConfigEntrypoints(
    VADriverContextP ctx, VAProfile profile,
    VAEntrypoint *entrypoint_list, int *num_entrypoints)
{
    iris_driver_data_t *d = iris_drv(ctx);
    int count = 0;

    if (is_h264_profile(profile)) {
        if (d->has_h264_dec) {
            if (entrypoint_list)
                entrypoint_list[count] = VAEntrypointVLD;
            count++;
        }
        if (d->has_h264_enc) {
            if (entrypoint_list)
                entrypoint_list[count] = VAEntrypointEncSlice;
            count++;
        }
    } else if ((profile == VAProfileVP9Profile0 || profile == VAProfileVP9Profile2) && d->has_vp9_dec) {
        if (entrypoint_list)
            entrypoint_list[count] = VAEntrypointVLD;
        count++;
    } else if (profile == VAProfileHEVCMain10 && d->has_hevc_dec) {
        if (entrypoint_list)
            entrypoint_list[count] = VAEntrypointVLD;
        count++;
    } else if (profile == VAProfileNone) {
        if (entrypoint_list)
            entrypoint_list[count] = VAEntrypointVideoProc;
        count++;
    } else if (profile == VAProfileHEVCMain && (d->has_hevc_dec || d->has_hevc_enc)) {
        if (d->has_hevc_dec) {
            if (entrypoint_list)
                entrypoint_list[count] = VAEntrypointVLD;
            count++;
        }
        if (d->has_hevc_enc) {
            if (entrypoint_list)
                entrypoint_list[count] = VAEntrypointEncSlice;
            count++;
        }
    }

    if (count == 0)
        return VA_STATUS_ERROR_UNSUPPORTED_PROFILE;
    if (num_entrypoints)
        *num_entrypoints = count;
    return VA_STATUS_SUCCESS;
}

static bool entrypoint_supported(iris_driver_data_t *d, VAProfile p, VAEntrypoint ep)
{
    if (ep == VAEntrypointVLD) {
        if (is_h264_profile(p))
            return d->has_h264_dec;
        if (p == VAProfileHEVCMain || p == VAProfileHEVCMain10)
            return d->has_hevc_dec;
        if (p == VAProfileVP9Profile0 || p == VAProfileVP9Profile2)
            return d->has_vp9_dec;
    } else if (ep == VAEntrypointEncSlice) {
        if (is_h264_profile(p))
            return d->has_h264_enc;
        if (p == VAProfileHEVCMain)
            return d->has_hevc_enc;
    } else if (ep == VAEntrypointVideoProc) {
        return p == VAProfileNone;
    }
    return false;
}

static VAStatus iris_GetConfigAttributes(
    VADriverContextP ctx, VAProfile profile, VAEntrypoint entrypoint,
    VAConfigAttrib *attrib_list, int num_attribs)
{
    iris_driver_data_t *d = iris_drv(ctx);
    if (!profile_supported(d, profile))
        return VA_STATUS_ERROR_UNSUPPORTED_PROFILE;
    if (!entrypoint_supported(d, profile, entrypoint))
        return VA_STATUS_ERROR_UNSUPPORTED_ENTRYPOINT;

    for (int i = 0; i < num_attribs; i++) {
        switch (attrib_list[i].type) {
        case VAConfigAttribRTFormat:
            attrib_list[i].value = expected_rt_format(profile);
            break;
        case VAConfigAttribRateControl:
            attrib_list[i].value = (entrypoint == VAEntrypointEncSlice)
                ? (VA_RC_CBR | VA_RC_VBR | VA_RC_CQP)
                : VA_ATTRIB_NOT_SUPPORTED;
            break;
        case VAConfigAttribDecSliceMode:
            attrib_list[i].value = (entrypoint == VAEntrypointVLD)
                ? VA_DEC_SLICE_MODE_NORMAL
                : VA_ATTRIB_NOT_SUPPORTED;
            break;
        case VAConfigAttribEncPackedHeaders:
            attrib_list[i].value = (entrypoint == VAEntrypointEncSlice)
                ? VA_ENC_PACKED_HEADER_NONE
                : VA_ATTRIB_NOT_SUPPORTED;
            break;
        case VAConfigAttribEncMaxRefFrames:
            attrib_list[i].value = (entrypoint == VAEntrypointEncSlice)
                ? 1U /* 1 L0 reference, 0 L1 */
                : VA_ATTRIB_NOT_SUPPORTED;
            break;
        case VAConfigAttribEncMaxSlices:
            attrib_list[i].value = (entrypoint == VAEntrypointEncSlice)
                ? 1U
                : VA_ATTRIB_NOT_SUPPORTED;
            break;
        case VAConfigAttribEncSliceStructure:
            attrib_list[i].value = (entrypoint == VAEntrypointEncSlice)
                ? VA_ENC_SLICE_STRUCTURE_ARBITRARY_MACROBLOCKS
                : VA_ATTRIB_NOT_SUPPORTED;
            break;
        case VAConfigAttribEncInterlaced:
            attrib_list[i].value = (entrypoint == VAEntrypointEncSlice)
                ? VA_ENC_INTERLACED_NONE
                : VA_ATTRIB_NOT_SUPPORTED;
            break;
        case VAConfigAttribEncQualityRange:
            attrib_list[i].value = (entrypoint == VAEntrypointEncSlice)
                ? 1U
                : VA_ATTRIB_NOT_SUPPORTED;
            break;
        case VAConfigAttribMaxPictureWidth:
            attrib_list[i].value = IRIS_MAX_WIDTH;
            break;
        case VAConfigAttribMaxPictureHeight:
            attrib_list[i].value = IRIS_MAX_HEIGHT;
            break;
        default:
            attrib_list[i].value = VA_ATTRIB_NOT_SUPPORTED;
            break;
        }
    }
    return VA_STATUS_SUCCESS;
}

static VAStatus iris_CreateConfig(
    VADriverContextP ctx, VAProfile profile, VAEntrypoint entrypoint,
    VAConfigAttrib *attrib_list, int num_attribs, VAConfigID *config_id)
{
    iris_driver_data_t *d = iris_drv(ctx);
    if (!config_id)
        return VA_STATUS_ERROR_INVALID_PARAMETER;
    if (!profile_supported(d, profile))
        return VA_STATUS_ERROR_UNSUPPORTED_PROFILE;
    if (!entrypoint_supported(d, profile, entrypoint))
        return VA_STATUS_ERROR_UNSUPPORTED_ENTRYPOINT;

    uint32_t rt_format = expected_rt_format(profile);
    uint32_t rc_mode = VA_RC_VBR;

    for (int i = 0; i < num_attribs; i++) {
        if (attrib_list[i].type == VAConfigAttribRTFormat) {
            if ((attrib_list[i].value & rt_format) == 0)
                return VA_STATUS_ERROR_UNSUPPORTED_RT_FORMAT;
        } else if (attrib_list[i].type == VAConfigAttribRateControl) {
            rc_mode = attrib_list[i].value;
        }
    }

    pthread_mutex_lock(&d->lock);
    for (int i = 0; i < IRIS_MAX_CONFIGS; i++) {
        if (!d->configs[i].in_use) {
            d->configs[i].in_use = true;
            d->configs[i].profile = profile;
            d->configs[i].entrypoint = entrypoint;
            d->configs[i].rt_format = rt_format;
            d->configs[i].rc_mode = rc_mode;
            *config_id = IRIS_TAG_CONFIG | (uint32_t)(i + 1);
            pthread_mutex_unlock(&d->lock);
            return VA_STATUS_SUCCESS;
        }
    }
    pthread_mutex_unlock(&d->lock);
    return VA_STATUS_ERROR_ALLOCATION_FAILED;
}

static VAStatus iris_DestroyConfig(VADriverContextP ctx, VAConfigID config_id)
{
    iris_driver_data_t *d = iris_drv(ctx);
    pthread_mutex_lock(&d->lock);
    iris_config_t *cfg = iris_get_config(d, config_id);
    if (!cfg) {
        pthread_mutex_unlock(&d->lock);
        return VA_STATUS_ERROR_INVALID_CONFIG;
    }
    memset(cfg, 0, sizeof(*cfg));
    pthread_mutex_unlock(&d->lock);
    return VA_STATUS_SUCCESS;
}

static VAStatus iris_QueryConfigAttributes(
    VADriverContextP ctx, VAConfigID config_id,
    VAProfile *profile, VAEntrypoint *entrypoint,
    VAConfigAttrib *attrib_list, int *num_attribs)
{
    iris_driver_data_t *d = iris_drv(ctx);
    pthread_mutex_lock(&d->lock);
    iris_config_t *cfg = iris_get_config(d, config_id);
    if (!cfg) {
        pthread_mutex_unlock(&d->lock);
        return VA_STATUS_ERROR_INVALID_CONFIG;
    }
    if (profile)
        *profile = cfg->profile;
    if (entrypoint)
        *entrypoint = cfg->entrypoint;
    int n = 0;
    if (attrib_list) {
        attrib_list[n].type = VAConfigAttribRTFormat;
        attrib_list[n].value = cfg->rt_format;
        n++;
        if (cfg->entrypoint == VAEntrypointEncSlice) {
            attrib_list[n].type = VAConfigAttribRateControl;
            attrib_list[n].value = cfg->rc_mode;
            n++;
        }
    }
    if (num_attribs)
        *num_attribs = n;
    pthread_mutex_unlock(&d->lock);
    return VA_STATUS_SUCCESS;
}

static VAStatus iris_CreateContext(
    VADriverContextP ctx, VAConfigID config_id,
    int picture_width, int picture_height, int flag,
    VASurfaceID *render_targets, int num_render_targets, VAContextID *context)
{
    (void)flag;
    (void)render_targets;
    (void)num_render_targets;
    iris_driver_data_t *d = iris_drv(ctx);
    if (!context || picture_width <= 0 || picture_height <= 0)
        return VA_STATUS_ERROR_INVALID_PARAMETER;
    if (picture_width > (int)IRIS_MAX_WIDTH || picture_height > (int)IRIS_MAX_HEIGHT)
        return VA_STATUS_ERROR_RESOLUTION_NOT_SUPPORTED;

    pthread_mutex_lock(&d->lock);
    iris_config_t *cfg = iris_get_config(d, config_id);
    if (!cfg) {
        pthread_mutex_unlock(&d->lock);
        return VA_STATUS_ERROR_INVALID_CONFIG;
    }

    for (int i = 0; i < IRIS_MAX_CONTEXTS; i++) {
        if (!d->contexts[i].in_use) {
            iris_context_t *c = &d->contexts[i];
            memset(c, 0, sizeof(*c));
            c->in_use = true;
            c->id = IRIS_TAG_CONTEXT | (uint32_t)(i + 1);
            c->config = *cfg;
            c->width = (uint32_t)picture_width;
            c->height = (uint32_t)picture_height;
            c->is_encode = (cfg->entrypoint == VAEntrypointEncSlice);
            c->is_vpp = (cfg->entrypoint == VAEntrypointVideoProc);
            c->vfd = -1;
            if (is_h264_profile(cfg->profile))
                c->v4l2_fourcc = V4L2_PIX_FMT_H264;
            else if (cfg->profile == VAProfileVP9Profile0 || cfg->profile == VAProfileVP9Profile2)
                c->v4l2_fourcc = V4L2_PIX_FMT_VP9;
            else if (cfg->profile == VAProfileHEVCMain || cfg->profile == VAProfileHEVCMain10)
                c->v4l2_fourcc = V4L2_PIX_FMT_HEVC;
            *context = c->id;
            pthread_mutex_unlock(&d->lock);
            return VA_STATUS_SUCCESS;
        }
    }
    pthread_mutex_unlock(&d->lock);
    return VA_STATUS_ERROR_ALLOCATION_FAILED;
}

static VAStatus iris_DestroyContext(VADriverContextP ctx, VAContextID context)
{
    iris_driver_data_t *d = iris_drv(ctx);
    pthread_mutex_lock(&d->lock);
    iris_context_t *c = iris_get_context(d, context);
    if (!c) {
        pthread_mutex_unlock(&d->lock);
        return VA_STATUS_ERROR_INVALID_CONTEXT;
    }
    if (c->is_encode)
        iris_enc_destroy(d, c);
    else if (!c->is_vpp)
        iris_dec_destroy(d, c);

    free(c->render_bufs);
    memset(c, 0, sizeof(*c));
    c->vfd = -1;
    pthread_mutex_unlock(&d->lock);
    return VA_STATUS_SUCCESS;
}

static VAStatus iris_CreateBuffer(
    VADriverContextP ctx, VAContextID context, VABufferType type,
    unsigned int size, unsigned int num_elements, void *data, VABufferID *buf_id)
{
    iris_driver_data_t *d = iris_drv(ctx);
    if (!buf_id || num_elements == 0 || size == 0)
        return VA_STATUS_ERROR_INVALID_PARAMETER;

    pthread_mutex_lock(&d->lock);
    if (context != VA_INVALID_ID && !iris_get_context(d, context)) {
        pthread_mutex_unlock(&d->lock);
        return VA_STATUS_ERROR_INVALID_CONTEXT;
    }

    int slot = -1;
    for (int i = 0; i < IRIS_MAX_BUFFERS; i++) {
        if (!d->buffers[i].in_use) {
            slot = i;
            break;
        }
    }
    if (slot < 0) {
        pthread_mutex_unlock(&d->lock);
        return VA_STATUS_ERROR_ALLOCATION_FAILED;
    }

    uint64_t total = (uint64_t)size * (uint64_t)num_elements;
    uint32_t hdr_off = 0;
    if (type == VAEncCodedBufferType) {
        hdr_off = (uint32_t)((sizeof(VACodedBufferSegment) + 15U) & ~15U);
        total += hdr_off;
    }
    if (total > (64ULL * 1024ULL * 1024ULL)) {
        pthread_mutex_unlock(&d->lock);
        return VA_STATUS_ERROR_ALLOCATION_FAILED;
    }

    void *mem = calloc(1, (size_t)total);
    if (!mem) {
        pthread_mutex_unlock(&d->lock);
        return VA_STATUS_ERROR_ALLOCATION_FAILED;
    }

    if (data && type != VAEncCodedBufferType)
        memcpy(mem, data, (size_t)(size * num_elements));

    if (type == VAEncCodedBufferType) {
        VACodedBufferSegment *seg = (VACodedBufferSegment *)mem;
        seg->buf = (uint8_t *)mem + hdr_off;
        seg->size = 0;
        seg->bit_offset = 0;
        seg->status = 0;
        seg->next = NULL;
    }

    iris_buffer_t *b = &d->buffers[slot];
    memset(b, 0, sizeof(*b));
    b->in_use = true;
    b->id = IRIS_TAG_BUFFER | (uint32_t)(slot + 1);
    b->context = context;
    b->type = type;
    b->size = size * num_elements;
    b->num_elements = num_elements;
    b->alloc_size = (uint32_t)total;
    b->data = mem;
    b->coded_offset = hdr_off;

    *buf_id = b->id;
    pthread_mutex_unlock(&d->lock);
    return VA_STATUS_SUCCESS;
}

static VAStatus iris_CreateBuffer2(
    VADriverContextP ctx, VAContextID context, VABufferType type,
    unsigned int width, unsigned int height, unsigned int *unit_size,
    unsigned int *pitch, VABufferID *buf_id)
{
    unsigned int sz = width * height;
    if (unit_size)
        *unit_size = 1;
    if (pitch)
        *pitch = width;
    return iris_CreateBuffer(ctx, context, type, sz ? sz : 1U, 1U, NULL, buf_id);
}

static VAStatus iris_BufferSetNumElements(
    VADriverContextP ctx, VABufferID buf_id, unsigned int num_elements)
{
    iris_driver_data_t *d = iris_drv(ctx);
    pthread_mutex_lock(&d->lock);
    iris_buffer_t *b = iris_get_buffer(d, buf_id);
    if (!b) {
        pthread_mutex_unlock(&d->lock);
        return VA_STATUS_ERROR_INVALID_BUFFER;
    }
    b->num_elements = num_elements;
    pthread_mutex_unlock(&d->lock);
    return VA_STATUS_SUCCESS;
}

static VAStatus iris_MapBuffer2(
    VADriverContextP ctx, VABufferID buf_id, void **pbuf, uint32_t flags)
{
    iris_driver_data_t *d = iris_drv(ctx);
    if (!pbuf)
        return VA_STATUS_ERROR_INVALID_PARAMETER;

    pthread_mutex_lock(&d->lock);
    iris_buffer_t *b = iris_get_buffer(d, buf_id);
    if (!b) {
        pthread_mutex_unlock(&d->lock);
        return VA_STATUS_ERROR_INVALID_BUFFER;
    }

    if (b->derived_surface) {
        iris_surface_t *s = iris_get_surface(d, b->derived_surface);
        if (!s || !s->cpu_ptr) {
            pthread_mutex_unlock(&d->lock);
            return VA_STATUS_ERROR_OPERATION_FAILED;
        }
        iris_dmabuf_sync(s->prime_fd, true, (flags & VA_MAPBUFFER_FLAG_WRITE) != 0);
        b->mapped = true;
        *pbuf = s->cpu_ptr;
        pthread_mutex_unlock(&d->lock);
        return VA_STATUS_SUCCESS;
    }

    if (b->type == VAEncCodedBufferType && b->data) {
        VACodedBufferSegment *seg = (VACodedBufferSegment *)b->data;
        seg->buf = (uint8_t *)b->data + b->coded_offset;
        seg->size = b->coded_bytes;
        seg->status = b->coded_status;
        seg->next = NULL;
    }

    b->mapped = true;
    *pbuf = b->data;
    pthread_mutex_unlock(&d->lock);
    return VA_STATUS_SUCCESS;
}

static VAStatus iris_MapBuffer(VADriverContextP ctx, VABufferID buf_id, void **pbuf)
{
    return iris_MapBuffer2(ctx, buf_id, pbuf, VA_MAPBUFFER_FLAG_READ | VA_MAPBUFFER_FLAG_WRITE);
}

static VAStatus iris_UnmapBuffer(VADriverContextP ctx, VABufferID buf_id)
{
    iris_driver_data_t *d = iris_drv(ctx);
    pthread_mutex_lock(&d->lock);
    iris_buffer_t *b = iris_get_buffer(d, buf_id);
    if (!b) {
        pthread_mutex_unlock(&d->lock);
        return VA_STATUS_ERROR_INVALID_BUFFER;
    }
    if (b->derived_surface && b->mapped) {
        iris_surface_t *s = iris_get_surface(d, b->derived_surface);
        if (s)
            iris_dmabuf_sync(s->prime_fd, false, true);
    }
    b->mapped = false;
    pthread_mutex_unlock(&d->lock);
    return VA_STATUS_SUCCESS;
}

static VAStatus iris_DestroyBuffer(VADriverContextP ctx, VABufferID buffer_id)
{
    iris_driver_data_t *d = iris_drv(ctx);
    pthread_mutex_lock(&d->lock);
    iris_buffer_t *b = iris_get_buffer(d, buffer_id);
    if (!b) {
        pthread_mutex_unlock(&d->lock);
        return VA_STATUS_ERROR_INVALID_BUFFER;
    }
    if (!b->derived_surface && b->data)
        free(b->data);
    memset(b, 0, sizeof(*b));
    pthread_mutex_unlock(&d->lock);
    return VA_STATUS_SUCCESS;
}

static VAStatus iris_BufferInfo(
    VADriverContextP ctx, VABufferID buf_id,
    VABufferType *type, unsigned int *size, unsigned int *num_elements)
{
    iris_driver_data_t *d = iris_drv(ctx);
    pthread_mutex_lock(&d->lock);
    iris_buffer_t *b = iris_get_buffer(d, buf_id);
    if (!b) {
        pthread_mutex_unlock(&d->lock);
        return VA_STATUS_ERROR_INVALID_BUFFER;
    }
    if (type)
        *type = b->type;
    if (size)
        *size = b->num_elements ? (b->size / b->num_elements) : b->size;
    if (num_elements)
        *num_elements = b->num_elements;
    pthread_mutex_unlock(&d->lock);
    return VA_STATUS_SUCCESS;
}

static VAStatus iris_BeginPicture(
    VADriverContextP ctx, VAContextID context, VASurfaceID render_target)
{
    iris_driver_data_t *d = iris_drv(ctx);
    pthread_mutex_lock(&d->lock);
    iris_context_t *c = iris_get_context(d, context);
    iris_surface_t *s = iris_get_surface(d, render_target);
    if (!c || !s) {
        pthread_mutex_unlock(&d->lock);
        return !c ? VA_STATUS_ERROR_INVALID_CONTEXT : VA_STATUS_ERROR_INVALID_SURFACE;
    }
    c->in_picture = true;
    c->current_target = render_target;
    c->num_render_bufs = 0;
    pthread_mutex_unlock(&d->lock);
    return VA_STATUS_SUCCESS;
}

static VAStatus iris_RenderPicture(
    VADriverContextP ctx, VAContextID context, VABufferID *buffers, int num_buffers)
{
    iris_driver_data_t *d = iris_drv(ctx);
    if (!buffers || num_buffers < 0)
        return VA_STATUS_ERROR_INVALID_PARAMETER;

    pthread_mutex_lock(&d->lock);
    iris_context_t *c = iris_get_context(d, context);
    if (!c) {
        pthread_mutex_unlock(&d->lock);
        return VA_STATUS_ERROR_INVALID_CONTEXT;
    }
    if (!c->in_picture) {
        pthread_mutex_unlock(&d->lock);
        return VA_STATUS_ERROR_OPERATION_FAILED;
    }

    uint32_t needed = c->num_render_bufs + (uint32_t)num_buffers;
    if (needed > c->cap_render_bufs) {
        uint32_t new_cap = needed + 16U;
        VABufferID *arr = realloc(c->render_bufs, new_cap * sizeof(VABufferID));
        if (!arr) {
            pthread_mutex_unlock(&d->lock);
            return VA_STATUS_ERROR_ALLOCATION_FAILED;
        }
        c->render_bufs = arr;
        c->cap_render_bufs = new_cap;
    }
    for (int i = 0; i < num_buffers; i++)
        c->render_bufs[c->num_render_bufs++] = buffers[i];

    pthread_mutex_unlock(&d->lock);
    return VA_STATUS_SUCCESS;
}

static VAStatus iris_EndPicture(VADriverContextP ctx, VAContextID context)
{
    iris_driver_data_t *d = iris_drv(ctx);
    pthread_mutex_lock(&d->lock);
    iris_context_t *c = iris_get_context(d, context);
    if (!c || !c->in_picture) {
        pthread_mutex_unlock(&d->lock);
        return !c ? VA_STATUS_ERROR_INVALID_CONTEXT : VA_STATUS_ERROR_OPERATION_FAILED;
    }
    iris_surface_t *target = iris_get_surface(d, c->current_target);
    if (!target) {
        c->in_picture = false;
        pthread_mutex_unlock(&d->lock);
        return VA_STATUS_ERROR_INVALID_SURFACE;
    }

    VAStatus st;
    if (c->is_vpp)
        st = iris_vpp_end_picture(d, c, target);
    else if (c->is_encode)
        st = iris_enc_end_picture(d, c, target);
    else
        st = iris_dec_end_picture(d, c, target);

    c->in_picture = false;
    c->num_render_bufs = 0;
    pthread_mutex_unlock(&d->lock);
    return st;
}

/* Stubs required by libva */
static VAStatus iris_PutSurface(
    VADriverContextP ctx, VASurfaceID surface, void *draw,
    short srcx, short srcy, unsigned short srcw, unsigned short srch,
    short destx, short desty, unsigned short destw, unsigned short desth,
    VARectangle *cliprects, unsigned int number_cliprects, unsigned int flags)
{
    (void)ctx; (void)surface; (void)draw; (void)srcx; (void)srcy;
    (void)srcw; (void)srch; (void)destx; (void)desty; (void)destw; (void)desth;
    (void)cliprects; (void)number_cliprects; (void)flags;
    return VA_STATUS_ERROR_UNIMPLEMENTED;
}

static VAStatus iris_QuerySubpictureFormats(
    VADriverContextP ctx, VAImageFormat *format_list,
    unsigned int *flags, unsigned int *num_formats)
{
    (void)ctx; (void)format_list; (void)flags;
    if (num_formats)
        *num_formats = 0;
    return VA_STATUS_SUCCESS;
}

static VAStatus iris_CreateSubpicture(
    VADriverContextP ctx, VAImageID image, VASubpictureID *subpicture)
{
    (void)ctx; (void)image; (void)subpicture;
    return VA_STATUS_ERROR_UNIMPLEMENTED;
}

static VAStatus iris_DestroySubpicture(VADriverContextP ctx, VASubpictureID subpicture)
{
    (void)ctx; (void)subpicture;
    return VA_STATUS_ERROR_UNIMPLEMENTED;
}

static VAStatus iris_SetSubpictureImage(
    VADriverContextP ctx, VASubpictureID subpicture, VAImageID image)
{
    (void)ctx; (void)subpicture; (void)image;
    return VA_STATUS_ERROR_UNIMPLEMENTED;
}

static VAStatus iris_SetSubpictureChromakey(
    VADriverContextP ctx, VASubpictureID subpicture,
    unsigned int chromakey_min, unsigned int chromakey_max, unsigned int chromakey_mask)
{
    (void)ctx; (void)subpicture; (void)chromakey_min;
    (void)chromakey_max; (void)chromakey_mask;
    return VA_STATUS_ERROR_UNIMPLEMENTED;
}

static VAStatus iris_SetSubpictureGlobalAlpha(
    VADriverContextP ctx, VASubpictureID subpicture, float global_alpha)
{
    (void)ctx; (void)subpicture; (void)global_alpha;
    return VA_STATUS_ERROR_UNIMPLEMENTED;
}

static VAStatus iris_AssociateSubpicture(
    VADriverContextP ctx, VASubpictureID subpicture,
    VASurfaceID *target_surfaces, int num_surfaces,
    int16_t src_x, int16_t src_y, uint16_t src_width, uint16_t src_height,
    int16_t dest_x, int16_t dest_y, uint16_t dest_width, uint16_t dest_height,
    uint32_t flags)
{
    (void)ctx; (void)subpicture; (void)target_surfaces; (void)num_surfaces;
    (void)src_x; (void)src_y; (void)src_width; (void)src_height;
    (void)dest_x; (void)dest_y; (void)dest_width; (void)dest_height; (void)flags;
    return VA_STATUS_ERROR_UNIMPLEMENTED;
}

static VAStatus iris_DeassociateSubpicture(
    VADriverContextP ctx, VASubpictureID subpicture,
    VASurfaceID *target_surfaces, int num_surfaces)
{
    (void)ctx; (void)subpicture; (void)target_surfaces; (void)num_surfaces;
    return VA_STATUS_ERROR_UNIMPLEMENTED;
}

static VAStatus iris_QueryDisplayAttributes(
    VADriverContextP ctx, VADisplayAttribute *attr_list, int *num_attributes)
{
    (void)ctx; (void)attr_list;
    if (num_attributes)
        *num_attributes = 0;
    return VA_STATUS_SUCCESS;
}

static VAStatus iris_GetDisplayAttributes(
    VADriverContextP ctx, VADisplayAttribute *attr_list, int num_attributes)
{
    (void)ctx; (void)attr_list; (void)num_attributes;
    return VA_STATUS_SUCCESS;
}

static VAStatus iris_SetDisplayAttributes(
    VADriverContextP ctx, VADisplayAttribute *attr_list, int num_attributes)
{
    (void)ctx; (void)attr_list; (void)num_attributes;
    return VA_STATUS_SUCCESS;
}

static VAStatus iris_SetImagePalette(
    VADriverContextP ctx, VAImageID image, unsigned char *palette)
{
    (void)ctx; (void)image; (void)palette;
    return VA_STATUS_ERROR_UNIMPLEMENTED;
}

static VAStatus iris_LockSurface(
    VADriverContextP ctx, VASurfaceID surface, unsigned int *fourcc,
    unsigned int *luma_stride, unsigned int *chroma_u_stride,
    unsigned int *chroma_v_stride, unsigned int *luma_offset,
    unsigned int *chroma_u_offset, unsigned int *chroma_v_offset,
    unsigned int *buffer_name, void **buffer)
{
    (void)ctx; (void)surface; (void)fourcc; (void)luma_stride;
    (void)chroma_u_stride; (void)chroma_v_stride; (void)luma_offset;
    (void)chroma_u_offset; (void)chroma_v_offset; (void)buffer_name; (void)buffer;
    return VA_STATUS_ERROR_UNIMPLEMENTED;
}

static VAStatus iris_UnlockSurface(VADriverContextP ctx, VASurfaceID surface)
{
    (void)ctx; (void)surface;
    return VA_STATUS_ERROR_UNIMPLEMENTED;
}

static VAStatus iris_AcquireBufferHandle(
    VADriverContextP ctx, VABufferID buf_id, VABufferInfo *buf_info)
{
    (void)ctx; (void)buf_id; (void)buf_info;
    return VA_STATUS_ERROR_UNIMPLEMENTED;
}

static VAStatus iris_ReleaseBufferHandle(VADriverContextP ctx, VABufferID buf_id)
{
    (void)ctx; (void)buf_id;
    return VA_STATUS_ERROR_UNIMPLEMENTED;
}

static VAStatus iris_Terminate(VADriverContextP ctx)
{
    iris_driver_data_t *d = iris_drv(ctx);
    if (!d)
        return VA_STATUS_SUCCESS;

    pthread_mutex_lock(&d->lock);
    for (int i = 0; i < IRIS_MAX_CONTEXTS; i++) {
        if (d->contexts[i].in_use) {
            if (d->contexts[i].is_encode)
                iris_enc_destroy(d, &d->contexts[i]);
            else if (!d->contexts[i].is_vpp)
                iris_dec_destroy(d, &d->contexts[i]);
            free(d->contexts[i].render_bufs);
        }
    }
    for (int i = 0; i < IRIS_MAX_IMAGES; i++) {
        if (d->images[i].in_use)
            memset(&d->images[i], 0, sizeof(d->images[i]));
    }
    for (int i = 0; i < IRIS_MAX_BUFFERS; i++) {
        if (d->buffers[i].in_use) {
            if (!d->buffers[i].derived_surface && d->buffers[i].data)
                free(d->buffers[i].data);
        }
    }
    for (int i = 0; i < IRIS_MAX_SURFACES; i++) {
        if (d->surfaces[i].in_use)
            iris_surface_free_slot(d, &d->surfaces[i]);
    }
    if (d->owns_drm_fd && d->drm_fd >= 0) {
        close(d->drm_fd);
        d->drm_fd = -1;
    }
    pthread_mutex_unlock(&d->lock);
    pthread_mutex_destroy(&d->lock);
    free(d);
    ctx->pDriverData = NULL;
    return VA_STATUS_SUCCESS;
}

__attribute__((visibility("default")))
VAStatus __vaDriverInit_1_24(VADriverContextP ctx)
{
    if (!ctx || !ctx->vtable)
        return VA_STATUS_ERROR_INVALID_PARAMETER;

    iris_driver_data_t *d = calloc(1, sizeof(*d));
    if (!d)
        return VA_STATUS_ERROR_ALLOCATION_FAILED;

    pthread_mutex_init(&d->lock, NULL);
    d->drm_fd = -1;

    /* Prefer DRM fd provided by libva-drm when running under VA_DISPLAY_DRM */
    if ((ctx->display_type & VA_DISPLAY_MAJOR_MASK) == VA_DISPLAY_DRM && ctx->drm_state) {
        const struct drm_state *drm = (const struct drm_state *)ctx->drm_state;
        if (drm->fd >= 0) {
            d->drm_fd = fcntl(drm->fd, F_DUPFD_CLOEXEC, 3);
            if (d->drm_fd >= 0)
                d->owns_drm_fd = true;
        }
    }
    if (d->drm_fd < 0) {
        d->drm_fd = open(IRIS_DRM_RENDER_DEV, O_RDWR | O_CLOEXEC);
        if (d->drm_fd >= 0)
            d->owns_drm_fd = true;
    }

    probe_v4l2_caps(d);
    if (!d->has_vdec && !d->has_venc) {
        if (d->owns_drm_fd && d->drm_fd >= 0)
            close(d->drm_fd);
        pthread_mutex_destroy(&d->lock);
        free(d);
        return VA_STATUS_ERROR_OPERATION_FAILED;
    }

    ctx->pDriverData = d;
    ctx->version_major = VA_MAJOR_VERSION;
    ctx->version_minor = VA_MINOR_VERSION;
    ctx->max_profiles = 16;
    ctx->max_entrypoints = 4;
    ctx->max_attributes = 16;
    ctx->max_image_formats = 8;
    ctx->max_subpic_formats = 1;
    ctx->max_display_attributes = 1;
    ctx->str_vendor = "ChromaOS Iris VA-API Driver 1.0 (Qualcomm SM8750 VPU)";

    struct VADriverVTable *vt = ctx->vtable;
    vt->vaTerminate = iris_Terminate;
    vt->vaQueryConfigProfiles = iris_QueryConfigProfiles;
    vt->vaQueryConfigEntrypoints = iris_QueryConfigEntrypoints;
    vt->vaGetConfigAttributes = iris_GetConfigAttributes;
    vt->vaCreateConfig = iris_CreateConfig;
    vt->vaDestroyConfig = iris_DestroyConfig;
    vt->vaQueryConfigAttributes = iris_QueryConfigAttributes;
    vt->vaCreateSurfaces = iris_CreateSurfaces;
    vt->vaCreateSurfaces2 = iris_CreateSurfaces2;
    vt->vaDestroySurfaces = iris_DestroySurfaces;
    vt->vaQuerySurfaceAttributes = iris_QuerySurfaceAttributes;
    vt->vaCreateContext = iris_CreateContext;
    vt->vaDestroyContext = iris_DestroyContext;
    vt->vaCreateBuffer = iris_CreateBuffer;
    vt->vaCreateBuffer2 = iris_CreateBuffer2;
    vt->vaBufferSetNumElements = iris_BufferSetNumElements;
    vt->vaMapBuffer = iris_MapBuffer;
    vt->vaMapBuffer2 = iris_MapBuffer2;
    vt->vaUnmapBuffer = iris_UnmapBuffer;
    vt->vaDestroyBuffer = iris_DestroyBuffer;
    vt->vaBufferInfo = iris_BufferInfo;
    vt->vaBeginPicture = iris_BeginPicture;
    vt->vaRenderPicture = iris_RenderPicture;
    vt->vaEndPicture = iris_EndPicture;
    vt->vaSyncSurface = iris_SyncSurface;
    vt->vaSyncSurface2 = iris_SyncSurface2;
    vt->vaQuerySurfaceStatus = iris_QuerySurfaceStatus;
    vt->vaQuerySurfaceError = iris_QuerySurfaceError;
    vt->vaPutSurface = iris_PutSurface;
    vt->vaQueryImageFormats = iris_QueryImageFormats;
    vt->vaCreateImage = iris_CreateImage;
    vt->vaDeriveImage = iris_DeriveImage;
    vt->vaDestroyImage = iris_DestroyImage;
    vt->vaGetImage = iris_GetImage;
    vt->vaPutImage = iris_PutImage;
    vt->vaQuerySubpictureFormats = iris_QuerySubpictureFormats;
    vt->vaCreateSubpicture = iris_CreateSubpicture;
    vt->vaDestroySubpicture = iris_DestroySubpicture;
    vt->vaSetSubpictureImage = iris_SetSubpictureImage;
    vt->vaSetSubpictureChromakey = iris_SetSubpictureChromakey;
    vt->vaSetSubpictureGlobalAlpha = iris_SetSubpictureGlobalAlpha;
    vt->vaAssociateSubpicture = iris_AssociateSubpicture;
    vt->vaDeassociateSubpicture = iris_DeassociateSubpicture;
    vt->vaQueryDisplayAttributes = iris_QueryDisplayAttributes;
    vt->vaGetDisplayAttributes = iris_GetDisplayAttributes;
    vt->vaSetDisplayAttributes = iris_SetDisplayAttributes;
    vt->vaSetImagePalette = iris_SetImagePalette;
    vt->vaLockSurface = iris_LockSurface;
    vt->vaUnlockSurface = iris_UnlockSurface;
    vt->vaAcquireBufferHandle = iris_AcquireBufferHandle;
    vt->vaReleaseBufferHandle = iris_ReleaseBufferHandle;
    vt->vaExportSurfaceHandle = iris_ExportSurfaceHandle;

    if (ctx->vtable_vpp) {
        ctx->vtable_vpp->version = VA_DRIVER_VTABLE_VPP_VERSION;
        ctx->vtable_vpp->vaQueryVideoProcFilters = iris_QueryVideoProcFilters;
        ctx->vtable_vpp->vaQueryVideoProcFilterCaps = iris_QueryVideoProcFilterCaps;
        ctx->vtable_vpp->vaQueryVideoProcPipelineCaps = iris_QueryVideoProcPipelineCaps;
    }

    return VA_STATUS_SUCCESS;
}
