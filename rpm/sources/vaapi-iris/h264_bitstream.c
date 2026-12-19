#include "iris_va.h"
#include <string.h>

typedef struct bs_writer {
    uint8_t *buf;
    size_t cap;
    size_t byte_pos;
    uint8_t bit_buf;
    int bit_cnt;
} bs_writer_t;

static void bs_init(bs_writer_t *w, uint8_t *buf, size_t cap)
{
    w->buf = buf;
    w->cap = cap;
    w->byte_pos = 0;
    w->bit_buf = 0;
    w->bit_cnt = 0;
}

static void bs_put_byte(bs_writer_t *w, uint8_t b)
{
    if (w->byte_pos < w->cap)
        w->buf[w->byte_pos++] = b;
}

static void bs_write_bit(bs_writer_t *w, uint32_t bit)
{
    w->bit_buf = (uint8_t)((w->bit_buf << 1) | (bit & 1U));
    w->bit_cnt++;
    if (w->bit_cnt == 8) {
        bs_put_byte(w, w->bit_buf);
        w->bit_buf = 0;
        w->bit_cnt = 0;
    }
}

static void bs_write_bits(bs_writer_t *w, uint32_t val, int n)
{
    for (int i = n - 1; i >= 0; i--)
        bs_write_bit(w, (val >> i) & 1U);
}

static void bs_write_ue(bs_writer_t *w, uint32_t val)
{
    uint32_t code = val + 1U;
    int bits = 0;
    uint32_t tmp = code;
    while (tmp) {
        bits++;
        tmp >>= 1;
    }
    int zeros = bits - 1;
    if (zeros > 0)
        bs_write_bits(w, 0, zeros);
    bs_write_bits(w, code, bits);
}

static void bs_write_se(bs_writer_t *w, int32_t val)
{
    uint32_t code = (val <= 0) ? (uint32_t)(-2 * val) : (uint32_t)(2 * val - 1);
    bs_write_ue(w, code);
}

static void bs_write_rbsp_trailing(bs_writer_t *w)
{
    bs_write_bit(w, 1);
    while (w->bit_cnt != 0)
        bs_write_bit(w, 0);
}

static size_t nal_emit_annexb(uint8_t nal_hdr, const uint8_t *rbsp, size_t rbsp_len,
                              uint8_t *out, size_t cap)
{
    size_t pos = 0;
    if (pos + 5 > cap)
        return 0;
    out[pos++] = 0x00;
    out[pos++] = 0x00;
    out[pos++] = 0x00;
    out[pos++] = 0x01;
    out[pos++] = nal_hdr;

    int zeros = 0;
    for (size_t i = 0; i < rbsp_len; i++) {
        uint8_t b = rbsp[i];
        if (zeros == 2 && b <= 0x03) {
            if (pos >= cap)
                return 0;
            out[pos++] = 0x03;
            zeros = 0;
        }
        if (pos >= cap)
            return 0;
        out[pos++] = b;
        if (b == 0x00)
            zeros++;
        else
            zeros = 0;
    }
    return pos;
}

static uint8_t pick_h264_level_idc(uint32_t width_mbs, uint32_t height_mbs)
{
    uint32_t mb_per_frame = width_mbs * height_mbs;
    if (mb_per_frame <= 1620)
        return 31; /* 720p */
    if (mb_per_frame <= 8192)
        return 41; /* 1080p */
    if (mb_per_frame <= 36864)
        return 51; /* 4K */
    return 60;     /* 8K */
}

static void write_scaling_list(bs_writer_t *w, const uint8_t *raster, int size)
{
    static const uint8_t zz4x4[16] = {
        0, 1, 4, 8, 5, 2, 3, 6, 9, 12, 13, 10, 7, 11, 14, 15
    };
    static const uint8_t zz8x8[64] = {
         0,  1,  8, 16,  9,  2,  3, 10,
        17, 24, 32, 25, 18, 11,  4,  5,
        12, 19, 26, 33, 40, 48, 41, 34,
        27, 20, 13,  6,  7, 14, 21, 28,
        35, 42, 49, 56, 57, 50, 43, 36,
        29, 22, 15, 23, 30, 37, 44, 51,
        58, 59, 52, 45, 38, 31, 39, 46,
        53, 60, 61, 54, 47, 55, 62, 63
    };
    const uint8_t *zz = (size == 16) ? zz4x4 : zz8x8;
    int last_scale = 8;
    int next_scale = 8;
    for (int j = 0; j < size; j++) {
        if (next_scale != 0) {
            int val = (int)raster[zz[j]];
            int delta_scale = val - last_scale;
            if (delta_scale > 127)
                delta_scale -= 256;
            else if (delta_scale < -128)
                delta_scale += 256;
            bs_write_se(w, delta_scale);
            next_scale = (last_scale + delta_scale + 256) & 0xff;
        }
        last_scale = (next_scale == 0) ? last_scale : next_scale;
    }
}

size_t iris_h264_emit_sps_pps(
    const VAPictureParameterBufferH264 *pic,
    const VAIQMatrixBufferH264 *iq,
    VAProfile profile,
    uint32_t disp_w,
    uint32_t disp_h,
    uint8_t *out,
    size_t cap)
{
    uint8_t rbsp[512];
    bs_writer_t w;
    size_t total = 0;

    uint8_t profile_idc = 100; /* High */
    uint8_t constraint_flags = 0;
#pragma GCC diagnostic push
#pragma GCC diagnostic ignored "-Wdeprecated-declarations"
    if (profile == VAProfileH264ConstrainedBaseline || profile == VAProfileH264Baseline) {
        profile_idc = 66;
        constraint_flags = (profile == VAProfileH264ConstrainedBaseline) ? 0xC0 : 0x80;
    } else if (profile == VAProfileH264Main) {
        profile_idc = 77;
        constraint_flags = 0x40;
    }
#pragma GCC diagnostic pop

    uint32_t w_mbs = (uint32_t)pic->picture_width_in_mbs_minus1 + 1U;
    uint32_t h_mbs = (uint32_t)pic->picture_height_in_mbs_minus1 + 1U;
    uint32_t coded_w = w_mbs * 16U;
    uint32_t coded_h = h_mbs * 16U;
    uint8_t level_idc = pick_h264_level_idc(w_mbs, h_mbs);

    /* ---- Build SPS (NAL unit type 7, nal_ref_idc 3 -> 0x67) ---- */
    bs_init(&w, rbsp, sizeof(rbsp));
    bs_write_bits(&w, profile_idc, 8);
    bs_write_bits(&w, constraint_flags, 8);
    bs_write_bits(&w, level_idc, 8);
    bs_write_ue(&w, 0); /* seq_parameter_set_id = 0 */

    if (profile_idc == 100 || profile_idc == 110 || profile_idc == 122 || profile_idc == 244) {
        bs_write_ue(&w, pic->seq_fields.bits.chroma_format_idc);
        if (pic->seq_fields.bits.chroma_format_idc == 3)
            bs_write_bit(&w, pic->seq_fields.bits.residual_colour_transform_flag);
        bs_write_ue(&w, pic->bit_depth_luma_minus8);
        bs_write_ue(&w, pic->bit_depth_chroma_minus8);
        bs_write_bit(&w, 0); /* qpprime_y_zero_transform_bypass_flag */
        bs_write_bit(&w, 0); /* seq_scaling_matrix_present_flag (lists go in PPS if present) */
    }

    bs_write_ue(&w, pic->seq_fields.bits.log2_max_frame_num_minus4);
    bs_write_ue(&w, pic->seq_fields.bits.pic_order_cnt_type);
    if (pic->seq_fields.bits.pic_order_cnt_type == 0) {
        bs_write_ue(&w, pic->seq_fields.bits.log2_max_pic_order_cnt_lsb_minus4);
    } else if (pic->seq_fields.bits.pic_order_cnt_type == 1) {
        bs_write_bit(&w, pic->seq_fields.bits.delta_pic_order_always_zero_flag);
        bs_write_se(&w, 0); /* offset_for_non_ref_pic */
        bs_write_se(&w, 0); /* offset_for_top_to_bottom_field */
        bs_write_ue(&w, 0); /* num_ref_frames_in_pic_order_cnt_cycle */
    }

    bs_write_ue(&w, pic->num_ref_frames);
    bs_write_bit(&w, pic->seq_fields.bits.gaps_in_frame_num_value_allowed_flag);
    bs_write_ue(&w, pic->picture_width_in_mbs_minus1);
    /* pic_height_in_map_units_minus1 */
    uint32_t height_map_units_minus1 = pic->seq_fields.bits.frame_mbs_only_flag
        ? pic->picture_height_in_mbs_minus1
        : (((h_mbs + 1U) / 2U) - 1U);
    bs_write_ue(&w, height_map_units_minus1);
    bs_write_bit(&w, pic->seq_fields.bits.frame_mbs_only_flag);
    if (!pic->seq_fields.bits.frame_mbs_only_flag)
        bs_write_bit(&w, pic->seq_fields.bits.mb_adaptive_frame_field_flag);
    bs_write_bit(&w, pic->seq_fields.bits.direct_8x8_inference_flag);

    uint32_t crop_unit_x = (pic->seq_fields.bits.chroma_format_idc == 0) ? 1U : 2U;
    uint32_t crop_unit_y = (pic->seq_fields.bits.chroma_format_idc == 0 ? 1U : 2U) *
                           (pic->seq_fields.bits.frame_mbs_only_flag ? 1U : 2U);
    uint32_t crop_right = (disp_w > 0 && disp_w < coded_w) ? ((coded_w - disp_w) / crop_unit_x) : 0U;
    uint32_t crop_bottom = (disp_h > 0 && disp_h < coded_h) ? ((coded_h - disp_h) / crop_unit_y) : 0U;
    if (crop_right || crop_bottom) {
        bs_write_bit(&w, 1); /* frame_cropping_flag */
        bs_write_ue(&w, 0); /* frame_crop_left_offset */
        bs_write_ue(&w, crop_right);
        bs_write_ue(&w, 0); /* frame_crop_top_offset */
        bs_write_ue(&w, crop_bottom);
    } else {
        bs_write_bit(&w, 0); /* frame_cropping_flag */
    }
    bs_write_bit(&w, 0); /* vui_parameters_present_flag */
    bs_write_rbsp_trailing(&w);

    size_t n = nal_emit_annexb(0x67, rbsp, w.byte_pos, out + total, cap - total);
    if (n == 0)
        return 0;
    total += n;

    /* ---- Build PPS (NAL unit type 8, nal_ref_idc 3 -> 0x68) ---- */
    bs_init(&w, rbsp, sizeof(rbsp));
    bs_write_ue(&w, 0); /* pic_parameter_set_id = 0 */
    bs_write_ue(&w, 0); /* seq_parameter_set_id = 0 */
    bs_write_bit(&w, pic->pic_fields.bits.entropy_coding_mode_flag);
    bs_write_bit(&w, pic->pic_fields.bits.pic_order_present_flag);
    bs_write_ue(&w, 0); /* num_slice_groups_minus1 */
    /* Derive default num_ref_idx_l0/l1_default_active_minus1 */
    bs_write_ue(&w, (pic->num_ref_frames > 0) ? (pic->num_ref_frames - 1) : 0);
    bs_write_ue(&w, 0);
    bs_write_bit(&w, pic->pic_fields.bits.weighted_pred_flag);
    bs_write_bits(&w, pic->pic_fields.bits.weighted_bipred_idc, 2);
    bs_write_se(&w, pic->pic_init_qp_minus26);
    bs_write_se(&w, pic->pic_init_qs_minus26);
    bs_write_se(&w, pic->chroma_qp_index_offset);
    bs_write_bit(&w, pic->pic_fields.bits.deblocking_filter_control_present_flag);
    bs_write_bit(&w, pic->pic_fields.bits.constrained_intra_pred_flag);
    bs_write_bit(&w, pic->pic_fields.bits.redundant_pic_cnt_present_flag);

    if (profile_idc >= 100 && (pic->pic_fields.bits.transform_8x8_mode_flag ||
                               iq != NULL ||
                               pic->second_chroma_qp_index_offset != pic->chroma_qp_index_offset)) {
        bs_write_bit(&w, pic->pic_fields.bits.transform_8x8_mode_flag);
        if (iq != NULL) {
            bs_write_bit(&w, 1); /* pic_scaling_matrix_present_flag */
            int num_lists = pic->pic_fields.bits.transform_8x8_mode_flag ? 8 : 6;
            for (int i = 0; i < num_lists; i++) {
                bs_write_bit(&w, 1);
                if (i < 6)
                    write_scaling_list(&w, iq->ScalingList4x4[i], 16);
                else
                    write_scaling_list(&w, iq->ScalingList8x8[i - 6], 64);
            }
        } else {
            bs_write_bit(&w, 0); /* pic_scaling_matrix_present_flag */
        }
        bs_write_se(&w, pic->second_chroma_qp_index_offset);
    }
    bs_write_rbsp_trailing(&w);

    n = nal_emit_annexb(0x68, rbsp, w.byte_pos, out + total, cap - total);
    if (n == 0)
        return 0;
    total += n;

    return total;
}
