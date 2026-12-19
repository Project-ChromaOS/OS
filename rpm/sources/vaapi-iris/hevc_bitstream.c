#include "iris_va.h"
#include "bitstream.h"
#include <string.h>

static uint8_t pick_hevc_level_idc(uint32_t width, uint32_t height)
{
    uint32_t px = width * height;
    if (px <= 983040U)    /* <= 1280x768 */
        return 93;        /* Level 3.1 */
    if (px <= 2228224U)   /* <= 1920x1088 */
        return 123;       /* Level 4.1 */
    if (px <= 8912896U)   /* <= 4096x2176 */
        return 153;       /* Level 5.1 */
    return 183;           /* Level 6.1 */
}

static void write_hevc_ptl(bs_writer_t *w, uint8_t profile_idc, uint8_t level_idc)
{
    bs_write_bits(w, 0, 2); /* general_profile_space */
    bs_write_bit(w, 0);     /* general_tier_flag */
    bs_write_bits(w, profile_idc, 5);
    /* general_profile_compatibility_flag[0..31] */
    uint32_t compat = (1U << (31 - profile_idc));
    if (profile_idc == 1)
        compat |= (1U << (31 - 2)); /* Main also compatible with Main10 syntax */
    bs_write_bits(w, compat, 32);
    bs_write_bit(w, 1); /* general_progressive_source_flag */
    bs_write_bit(w, 0); /* general_interlaced_source_flag */
    bs_write_bit(w, 1); /* general_non_packed_constraint_flag */
    bs_write_bit(w, 1); /* general_frame_only_constraint_flag */
    bs_write_bits(w, 0, 32);
    bs_write_bits(w, 0, 12); /* 44-bit reserved constraint flags */
    bs_write_bits(w, level_idc, 8);
}

static void write_hevc_scaling_list(bs_writer_t *w, const VAIQMatrixBufferHEVC *iq)
{
    /* ScanOrder up-right diagonal 4x4 (16) and 8x8 (64) */
    static const uint8_t diag4[16] = {
        0, 4, 1, 8, 5, 2, 12, 9, 6, 3, 13, 10, 7, 14, 11, 15
    };
    static const uint8_t diag8[64] = {
         0,  8,  1, 16,  9,  2, 24, 17,
        10,  3, 32, 25, 18, 11,  4, 40,
        33, 26, 19, 12,  5, 48, 41, 34,
        27, 20, 13,  6, 56, 49, 42, 35,
        28, 21, 14,  7, 57, 50, 43, 36,
        29, 22, 15, 58, 51, 44, 37, 30,
        23, 59, 52, 45, 38, 31, 60, 53,
        46, 39, 61, 54, 47, 62, 55, 63
    };

    for (int size_id = 0; size_id < 4; size_id++) {
        int step = (size_id == 3) ? 3 : 1;
        for (int matrix_id = 0; matrix_id < 6; matrix_id += step) {
            bs_write_bit(w, 1); /* scaling_list_pred_mode_flag = explicit */
            int next_coef = 8;
            if (size_id >= 2) {
                int dc_val = (size_id == 2)
                    ? iq->ScalingListDC16x16[matrix_id]
                    : iq->ScalingListDC32x32[matrix_id / 3];
                bs_write_se(w, dc_val - 8);
                next_coef = dc_val;
            }
            const uint8_t *src = NULL;
            int coef_num = (size_id == 0) ? 16 : 64;
            const uint8_t *scan = (size_id == 0) ? diag4 : diag8;
            if (size_id == 0)
                src = iq->ScalingList4x4[matrix_id];
            else if (size_id == 1)
                src = iq->ScalingList8x8[matrix_id];
            else if (size_id == 2)
                src = iq->ScalingList16x16[matrix_id];
            else
                src = iq->ScalingList32x32[matrix_id / 3];

            for (int i = 0; i < coef_num; i++) {
                int val = (int)src[scan[i]];
                int delta = val - next_coef;
                if (delta > 127)
                    delta -= 256;
                else if (delta < -128)
                    delta += 256;
                bs_write_se(w, delta);
                next_coef = (next_coef + delta + 256) & 0xff;
            }
        }
    }
}

size_t iris_hevc_emit_vps_sps_pps(
    const VAPictureParameterBufferHEVC *pic,
    const VAIQMatrixBufferHEVC *iq,
    VAProfile profile,
    uint32_t disp_w,
    uint32_t disp_h,
    uint8_t *out,
    size_t cap)
{
    uint8_t rbsp[1024];
    bs_writer_t w;
    size_t total = 0;

    uint8_t profile_idc = (profile == VAProfileHEVCMain10) ? 2 : 1;
    uint8_t level_idc = pick_hevc_level_idc(pic->pic_width_in_luma_samples,
                                            pic->pic_height_in_luma_samples);
    uint32_t max_reorder = pic->pic_fields.bits.NoPicReorderingFlag
        ? 0U
        : pic->sps_max_dec_pic_buffering_minus1;

    /* ---- 1. VPS (NAL type 32 -> 0x40 0x01) ---- */
    bs_init(&w, rbsp, sizeof(rbsp));
    bs_write_bits(&w, 0, 4);      /* vps_video_parameter_set_id */
    bs_write_bit(&w, 1);          /* vps_base_layer_internal_flag */
    bs_write_bit(&w, 1);          /* vps_base_layer_available_flag */
    bs_write_bits(&w, 0, 6);      /* vps_max_layers_minus1 */
    bs_write_bits(&w, 0, 3);      /* vps_max_sub_layers_minus1 */
    bs_write_bit(&w, 1);          /* vps_temporal_id_nesting_flag */
    bs_write_bits(&w, 0xFFFF, 16);/* vps_reserved_0xffff_16bits */
    write_hevc_ptl(&w, profile_idc, level_idc);
    bs_write_bit(&w, 1);          /* vps_sub_layer_ordering_info_present_flag */
    bs_write_ue(&w, pic->sps_max_dec_pic_buffering_minus1);
    bs_write_ue(&w, max_reorder);
    bs_write_ue(&w, 0);           /* vps_max_latency_increase_plus1[0] */
    bs_write_bits(&w, 0, 6);      /* vps_max_layer_id */
    bs_write_ue(&w, 0);           /* vps_num_layer_sets_minus1 */
    bs_write_bit(&w, 0);          /* vps_timing_info_present_flag */
    bs_write_bit(&w, 0);          /* vps_extension_flag */
    bs_write_rbsp_trailing(&w);

    const uint8_t vps_hdr[2] = { (32 << 1), 1 };
    size_t n = bs_emit_annexb_nal(vps_hdr, 2, rbsp, w.byte_pos, out + total, cap - total);
    if (n == 0)
        return 0;
    total += n;

    /* ---- 2. SPS (NAL type 33 -> 0x42 0x01) ---- */
    bs_init(&w, rbsp, sizeof(rbsp));
    bs_write_bits(&w, 0, 4);      /* sps_video_parameter_set_id */
    bs_write_bits(&w, 0, 3);      /* sps_max_sub_layers_minus1 */
    bs_write_bit(&w, 1);          /* sps_temporal_id_nesting_flag */
    write_hevc_ptl(&w, profile_idc, level_idc);
    bs_write_ue(&w, 0);           /* sps_seq_parameter_set_id */
    bs_write_ue(&w, pic->pic_fields.bits.chroma_format_idc);
    if (pic->pic_fields.bits.chroma_format_idc == 3)
        bs_write_bit(&w, pic->pic_fields.bits.separate_colour_plane_flag);
    bs_write_ue(&w, pic->pic_width_in_luma_samples);
    bs_write_ue(&w, pic->pic_height_in_luma_samples);

    uint32_t sub_w = (pic->pic_fields.bits.chroma_format_idc == 1 ||
                      pic->pic_fields.bits.chroma_format_idc == 2) ? 2U : 1U;
    uint32_t sub_h = (pic->pic_fields.bits.chroma_format_idc == 1) ? 2U : 1U;
    uint32_t cw_right = (disp_w > 0 && disp_w < pic->pic_width_in_luma_samples)
        ? ((pic->pic_width_in_luma_samples - disp_w) / sub_w) : 0U;
    uint32_t cw_bottom = (disp_h > 0 && disp_h < pic->pic_height_in_luma_samples)
        ? ((pic->pic_height_in_luma_samples - disp_h) / sub_h) : 0U;
    if (cw_right || cw_bottom) {
        bs_write_bit(&w, 1);
        bs_write_ue(&w, 0);
        bs_write_ue(&w, cw_right);
        bs_write_ue(&w, 0);
        bs_write_ue(&w, cw_bottom);
    } else {
        bs_write_bit(&w, 0);
    }

    bs_write_ue(&w, pic->bit_depth_luma_minus8);
    bs_write_ue(&w, pic->bit_depth_chroma_minus8);
    bs_write_ue(&w, pic->log2_max_pic_order_cnt_lsb_minus4);
    bs_write_bit(&w, 1);          /* sps_sub_layer_ordering_info_present_flag */
    bs_write_ue(&w, pic->sps_max_dec_pic_buffering_minus1);
    bs_write_ue(&w, max_reorder);
    bs_write_ue(&w, 0);           /* sps_max_latency_increase_plus1[0] */
    bs_write_ue(&w, pic->log2_min_luma_coding_block_size_minus3);
    bs_write_ue(&w, pic->log2_diff_max_min_luma_coding_block_size);
    bs_write_ue(&w, pic->log2_min_transform_block_size_minus2);
    bs_write_ue(&w, pic->log2_diff_max_min_transform_block_size);
    bs_write_ue(&w, pic->max_transform_hierarchy_depth_inter);
    bs_write_ue(&w, pic->max_transform_hierarchy_depth_intra);
    bs_write_bit(&w, pic->pic_fields.bits.scaling_list_enabled_flag);
    if (pic->pic_fields.bits.scaling_list_enabled_flag) {
        if (iq) {
            bs_write_bit(&w, 1);  /* sps_scaling_list_data_present_flag */
            write_hevc_scaling_list(&w, iq);
        } else {
            bs_write_bit(&w, 0);
        }
    }
    bs_write_bit(&w, pic->pic_fields.bits.amp_enabled_flag);
    bs_write_bit(&w, pic->slice_parsing_fields.bits.sample_adaptive_offset_enabled_flag);
    bs_write_bit(&w, pic->pic_fields.bits.pcm_enabled_flag);
    if (pic->pic_fields.bits.pcm_enabled_flag) {
        bs_write_bits(&w, pic->pcm_sample_bit_depth_luma_minus1, 4);
        bs_write_bits(&w, pic->pcm_sample_bit_depth_chroma_minus1, 4);
        bs_write_ue(&w, pic->log2_min_pcm_luma_coding_block_size_minus3);
        bs_write_ue(&w, pic->log2_diff_max_min_pcm_luma_coding_block_size);
        bs_write_bit(&w, pic->pic_fields.bits.pcm_loop_filter_disabled_flag);
    }

    /* Short-term reference picture sets */
    uint32_t num_st = pic->num_short_term_ref_pic_sets;
    bs_write_ue(&w, num_st);
    for (uint32_t i = 0; i < num_st; i++) {
        if (i > 0)
            bs_write_bit(&w, 0);  /* inter_ref_pic_set_prediction_flag */
        bs_write_ue(&w, 1);       /* num_negative_pics */
        bs_write_ue(&w, 0);       /* num_positive_pics */
        bs_write_ue(&w, 0);       /* delta_poc_s0_minus1[0] = -1 */
        bs_write_bit(&w, 1);      /* used_by_curr_pic_s0_flag[0] */
    }

    bs_write_bit(&w, pic->slice_parsing_fields.bits.long_term_ref_pics_present_flag);
    if (pic->slice_parsing_fields.bits.long_term_ref_pics_present_flag)
        bs_write_ue(&w, 0);       /* num_long_term_ref_pics_sps (inline in slice if needed) */
    bs_write_bit(&w, pic->slice_parsing_fields.bits.sps_temporal_mvp_enabled_flag);
    bs_write_bit(&w, pic->pic_fields.bits.strong_intra_smoothing_enabled_flag);
    bs_write_bit(&w, 0);          /* vui_parameters_present_flag */
    bs_write_bit(&w, 0);          /* sps_extension_present_flag */
    bs_write_rbsp_trailing(&w);

    const uint8_t sps_hdr[2] = { (33 << 1), 1 };
    n = bs_emit_annexb_nal(sps_hdr, 2, rbsp, w.byte_pos, out + total, cap - total);
    if (n == 0)
        return 0;
    total += n;

    /* ---- 3. PPS (NAL type 34 -> 0x44 0x01) ---- */
    bs_init(&w, rbsp, sizeof(rbsp));
    bs_write_ue(&w, 0);           /* pps_pic_parameter_set_id */
    bs_write_ue(&w, 0);           /* pps_seq_parameter_set_id */
    bs_write_bit(&w, pic->slice_parsing_fields.bits.dependent_slice_segments_enabled_flag);
    bs_write_bit(&w, pic->slice_parsing_fields.bits.output_flag_present_flag);
    bs_write_bits(&w, pic->num_extra_slice_header_bits, 3);
    bs_write_bit(&w, pic->pic_fields.bits.sign_data_hiding_enabled_flag);
    bs_write_bit(&w, pic->slice_parsing_fields.bits.cabac_init_present_flag);
    bs_write_ue(&w, pic->num_ref_idx_l0_default_active_minus1);
    bs_write_ue(&w, pic->num_ref_idx_l1_default_active_minus1);
    bs_write_se(&w, pic->init_qp_minus26);
    bs_write_bit(&w, pic->pic_fields.bits.constrained_intra_pred_flag);
    bs_write_bit(&w, pic->pic_fields.bits.transform_skip_enabled_flag);
    bs_write_bit(&w, pic->pic_fields.bits.cu_qp_delta_enabled_flag);
    if (pic->pic_fields.bits.cu_qp_delta_enabled_flag)
        bs_write_ue(&w, pic->diff_cu_qp_delta_depth);
    bs_write_se(&w, pic->pps_cb_qp_offset);
    bs_write_se(&w, pic->pps_cr_qp_offset);
    bs_write_bit(&w, pic->slice_parsing_fields.bits.pps_slice_chroma_qp_offsets_present_flag);
    bs_write_bit(&w, pic->pic_fields.bits.weighted_pred_flag);
    bs_write_bit(&w, pic->pic_fields.bits.weighted_bipred_flag);
    bs_write_bit(&w, pic->pic_fields.bits.transquant_bypass_enabled_flag);
    bs_write_bit(&w, pic->pic_fields.bits.tiles_enabled_flag);
    bs_write_bit(&w, pic->pic_fields.bits.entropy_coding_sync_enabled_flag);
    if (pic->pic_fields.bits.tiles_enabled_flag) {
        bs_write_ue(&w, pic->num_tile_columns_minus1);
        bs_write_ue(&w, pic->num_tile_rows_minus1);
        bs_write_bit(&w, 0); /* uniform_spacing_flag = 0 (use explicit tables) */
        for (uint32_t i = 0; i < pic->num_tile_columns_minus1; i++)
            bs_write_ue(&w, pic->column_width_minus1[i]);
        for (uint32_t i = 0; i < pic->num_tile_rows_minus1; i++)
            bs_write_ue(&w, pic->row_height_minus1[i]);
        bs_write_bit(&w, pic->pic_fields.bits.loop_filter_across_tiles_enabled_flag);
    }
    bs_write_bit(&w, pic->pic_fields.bits.pps_loop_filter_across_slices_enabled_flag);
    bool df_ctrl = pic->slice_parsing_fields.bits.deblocking_filter_override_enabled_flag ||
                   pic->slice_parsing_fields.bits.pps_disable_deblocking_filter_flag ||
                   pic->pps_beta_offset_div2 != 0 ||
                   pic->pps_tc_offset_div2 != 0;
    bs_write_bit(&w, df_ctrl ? 1 : 0);
    if (df_ctrl) {
        bs_write_bit(&w, pic->slice_parsing_fields.bits.deblocking_filter_override_enabled_flag);
        bs_write_bit(&w, pic->slice_parsing_fields.bits.pps_disable_deblocking_filter_flag);
        if (!pic->slice_parsing_fields.bits.pps_disable_deblocking_filter_flag) {
            bs_write_se(&w, pic->pps_beta_offset_div2);
            bs_write_se(&w, pic->pps_tc_offset_div2);
        }
    }
    bs_write_bit(&w, 0); /* pps_scaling_list_data_present_flag */
    bs_write_bit(&w, pic->slice_parsing_fields.bits.lists_modification_present_flag);
    bs_write_ue(&w, pic->log2_parallel_merge_level_minus2);
    bs_write_bit(&w, pic->slice_parsing_fields.bits.slice_segment_header_extension_present_flag);
    bs_write_bit(&w, 0); /* pps_extension_present_flag */
    bs_write_rbsp_trailing(&w);

    const uint8_t pps_hdr[2] = { (34 << 1), 1 };
    n = bs_emit_annexb_nal(pps_hdr, 2, rbsp, w.byte_pos, out + total, cap - total);
    if (n == 0)
        return 0;
    total += n;

    return total;
}
