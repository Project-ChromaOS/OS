#ifndef IRIS_VA_H
#define IRIS_VA_H

#define _GNU_SOURCE
#include <stdbool.h>
#include <stdint.h>
#include <stddef.h>
#include <pthread.h>
#include <va/va.h>
#include <va/va_backend.h>
#include <va/va_drmcommon.h>
#include <va/va_dec_vp9.h>
#include <va/va_dec_hevc.h>
#include <va/va_vpp.h>
#include <va/va_backend_vpp.h>
#include <va/va_enc_h264.h>
#include <va/va_enc_hevc.h>

#define IRIS_ALIGN(x, a) (((x) + (a) - 1) & ~((a) - 1))

#define IRIS_STRIDE_ALIGN      128U
#define IRIS_P010_STRIDE_ALIGN 256U
#define IRIS_HEIGHT_ALIGN      32U

#define IRIS_MAX_WIDTH      8192U
#define IRIS_MAX_HEIGHT     8192U
#define IRIS_MIN_WIDTH      96U
#define IRIS_MIN_HEIGHT     96U

#define IRIS_VDEC_DEV       "/dev/video0"
#define IRIS_VENC_DEV       "/dev/video1"
#define IRIS_DRM_RENDER_DEV "/dev/dri/renderD128"

#define IRIS_MAX_CONFIGS    64
#define IRIS_MAX_CONTEXTS   64
#define IRIS_MAX_SURFACES   256
#define IRIS_MAX_BUFFERS    2048
#define IRIS_MAX_IMAGES     256

#define IRIS_TAG_SHIFT      24
#define IRIS_TAG_MASK       0x00FFFFFFU
#define IRIS_TAG_CONFIG     0x01000000U
#define IRIS_TAG_CONTEXT    0x02000000U
#define IRIS_TAG_SURFACE    0x03000000U
#define IRIS_TAG_BUFFER     0x04000000U
#define IRIS_TAG_IMAGE      0x05000000U

#define IRIS_V4L2_POOL_SIZE 12
#define IRIS_ENC_OUT_SLOTS  8

typedef struct iris_config {
    bool in_use;
    VAProfile profile;
    VAEntrypoint entrypoint;
    uint32_t rt_format;
    uint32_t rc_mode;
} iris_config_t;

struct iris_context;

typedef struct iris_surface {
    bool in_use;
    VASurfaceID id;
    uint32_t width;
    uint32_t height;
    uint32_t stride;
    uint32_t aligned_height;
    uint32_t uv_offset;
    uint32_t size;
    uint32_t fourcc;
    uint32_t rt_format;

    uint32_t gem_handle;
    int prime_fd;
    void *cpu_ptr;
    bool owns_storage;
    uint64_t drm_modifier;

    VASurfaceStatus status;
    uint64_t pending_ticket;
    struct iris_context *pending_ctx;
    int export_count;
} iris_surface_t;

typedef struct iris_buffer {
    bool in_use;
    VABufferID id;
    VAContextID context;
    VABufferType type;
    uint32_t size;
    uint32_t num_elements;
    uint32_t alloc_size;
    void *data;
    bool mapped;

    /* For VAEncCodedBufferType */
    uint32_t coded_offset;
    uint32_t coded_bytes;
    uint32_t coded_status;

    /* For derived VAImage buffer sharing a VASurface */
    VASurfaceID derived_surface;
} iris_buffer_t;

typedef struct iris_image {
    bool in_use;
    VAImageID id;
    VAImage va_image;
    bool is_derived;
    VASurfaceID derived_surface;
} iris_image_t;

typedef struct iris_v4l2_buf_slot {
    void *ptr;
    uint32_t length;
    int expbuf_fd;
} iris_v4l2_buf_slot_t;

typedef struct iris_ticket_entry {
    bool active;
    uint64_t ticket;
    VASurfaceID surf_id;
} iris_ticket_entry_t;

#define IRIS_MAX_PENDING_TICKETS 64

typedef struct iris_context {
    bool in_use;
    VAContextID id;
    iris_config_t config;
    uint32_t width;
    uint32_t height;
    bool is_encode;
    bool is_vpp;
    uint32_t v4l2_fourcc;

    int vfd;
    bool out_streaming;
    bool cap_streaming;
    bool src_change_subscribed;

    uint32_t out_count;
    uint32_t cap_count;
    iris_v4l2_buf_slot_t out_slots[IRIS_V4L2_POOL_SIZE];
    iris_v4l2_buf_slot_t cap_slots[IRIS_V4L2_POOL_SIZE];
    uint32_t out_next_idx;

    /* Decoder capture geometry discovered from G_FMT + G_SELECTION */
    uint32_t cap_width;
    uint32_t cap_height;
    uint32_t cap_bpl;
    uint32_t cap_sizeimage;

    /* Ticket tracking for picture <-> V4L2 timestamp matching */
    uint64_t next_ticket;
    iris_ticket_entry_t tickets[IRIS_MAX_PENDING_TICKETS];

    /* Decoder H.264 cached SPS/PPS signature to detect parameter changes */
    bool h264_sps_pps_sent;
    uint32_t last_sps_crc;

    /* Encoder cached state */
    bool enc_configured;
    bool enc_out_is_dmabuf;
    uint32_t enc_bitrate;
    uint32_t enc_gop;
    uint32_t enc_fps_num;
    uint32_t enc_fps_den;
    uint32_t enc_init_qp;

    /* Active picture submission accumulation */
    bool in_picture;
    VASurfaceID current_target;
    VABufferID *render_bufs;
    uint32_t num_render_bufs;
    uint32_t cap_render_bufs;
} iris_context_t;

typedef struct iris_driver_data {
    pthread_mutex_t lock;
    int drm_fd;
    bool owns_drm_fd;
    bool has_vdec;
    bool has_venc;
    bool has_h264_dec;
    bool has_hevc_dec;
    bool has_vp9_dec;
    bool has_h264_enc;
    bool has_hevc_enc;

    iris_config_t configs[IRIS_MAX_CONFIGS];
    iris_context_t contexts[IRIS_MAX_CONTEXTS];
    iris_surface_t surfaces[IRIS_MAX_SURFACES];
    iris_buffer_t buffers[IRIS_MAX_BUFFERS];
    iris_image_t images[IRIS_MAX_IMAGES];
} iris_driver_data_t;

static inline iris_driver_data_t *iris_drv(VADriverContextP ctx)
{
    return (iris_driver_data_t *)ctx->pDriverData;
}

int iris_xioctl(int fd, unsigned long req, void *arg);
int iris_dmabuf_sync(int fd, bool start, bool write);

iris_config_t *iris_get_config(iris_driver_data_t *d, VAConfigID id);
iris_context_t *iris_get_context(iris_driver_data_t *d, VAContextID id);
iris_surface_t *iris_get_surface(iris_driver_data_t *d, VASurfaceID id);
iris_buffer_t *iris_get_buffer(iris_driver_data_t *d, VABufferID id);
iris_image_t *iris_get_image(iris_driver_data_t *d, VAImageID id);

/* surface.c */
void iris_surface_free_slot(iris_driver_data_t *d, iris_surface_t *s);
VAStatus iris_QuerySurfaceAttributes(
    VADriverContextP ctx, VAConfigID config,
    VASurfaceAttrib *attrib_list, unsigned int *num_attribs);
VAStatus iris_CreateSurfaces2(
    VADriverContextP ctx, unsigned int format,
    unsigned int width, unsigned int height,
    VASurfaceID *surfaces, unsigned int num_surfaces,
    VASurfaceAttrib *attrib_list, unsigned int num_attribs);
VAStatus iris_CreateSurfaces(
    VADriverContextP ctx, int width, int height, int format,
    int num_surfaces, VASurfaceID *surfaces);
VAStatus iris_DestroySurfaces(
    VADriverContextP ctx, VASurfaceID *surface_list, int num_surfaces);
VAStatus iris_SyncSurface(VADriverContextP ctx, VASurfaceID render_target);
VAStatus iris_SyncSurface2(
    VADriverContextP ctx, VASurfaceID surface, uint64_t timeout_ns);
VAStatus iris_QuerySurfaceStatus(
    VADriverContextP ctx, VASurfaceID render_target, VASurfaceStatus *status);
VAStatus iris_QuerySurfaceError(
    VADriverContextP ctx, VASurfaceID render_target,
    VAStatus error_status, void **error_info);
VAStatus iris_QueryImageFormats(
    VADriverContextP ctx, VAImageFormat *format_list, int *num_formats);
VAStatus iris_CreateImage(
    VADriverContextP ctx, VAImageFormat *format,
    int width, int height, VAImage *image);
VAStatus iris_DeriveImage(
    VADriverContextP ctx, VASurfaceID surface, VAImage *image);
VAStatus iris_DestroyImage(VADriverContextP ctx, VAImageID image);
VAStatus iris_GetImage(
    VADriverContextP ctx, VASurfaceID surface,
    int x, int y, unsigned int width, unsigned int height, VAImageID image);
VAStatus iris_PutImage(
    VADriverContextP ctx, VASurfaceID surface, VAImageID image,
    int src_x, int src_y, unsigned int src_width, unsigned int src_height,
    int dest_x, int dest_y, unsigned int dest_width, unsigned int dest_height);
VAStatus iris_ExportSurfaceHandle(
    VADriverContextP ctx, VASurfaceID surface_id,
    uint32_t mem_type, uint32_t flags, void *descriptor);

/* h264_bitstream.c */
size_t iris_h264_emit_sps_pps(
    const VAPictureParameterBufferH264 *pic,
    const VAIQMatrixBufferH264 *iq,
    VAProfile profile,
    uint32_t disp_w,
    uint32_t disp_h,
    uint8_t *out,
    size_t cap);

/* v4l2_dec.c */

/* hevc_bitstream.c */
size_t iris_hevc_emit_vps_sps_pps(
    const VAPictureParameterBufferHEVC *pic,
    const VAIQMatrixBufferHEVC *iq,
    VAProfile profile,
    uint32_t disp_w,
    uint32_t disp_h,
    uint8_t *out,
    size_t cap);

/* v4l2_dec.c */
void iris_dec_destroy(iris_driver_data_t *d, iris_context_t *c);
VAStatus iris_dec_end_picture(
    iris_driver_data_t *d, iris_context_t *c, iris_surface_t *target);
VAStatus iris_dec_sync_surface(
    iris_driver_data_t *d, iris_context_t *c,
    iris_surface_t *target, uint64_t timeout_ns);

/* v4l2_enc.c */
void iris_enc_destroy(iris_driver_data_t *d, iris_context_t *c);
VAStatus iris_enc_end_picture(
    iris_driver_data_t *d, iris_context_t *c, iris_surface_t *src);

/* vpp.c */
VAStatus iris_QueryVideoProcFilters(
    VADriverContextP ctx, VAContextID context,
    VAProcFilterType *filters, unsigned int *num_filters);
VAStatus iris_QueryVideoProcFilterCaps(
    VADriverContextP ctx, VAContextID context,
    VAProcFilterType type, void *filter_caps, unsigned int *num_filter_caps);
VAStatus iris_QueryVideoProcPipelineCaps(
    VADriverContextP ctx, VAContextID context,
    VABufferID *filters, unsigned int num_filters,
    VAProcPipelineCaps *pipeline_caps);
VAStatus iris_vpp_end_picture(
    iris_driver_data_t *d, iris_context_t *c, iris_surface_t *dst);

#endif /* IRIS_VA_H */
