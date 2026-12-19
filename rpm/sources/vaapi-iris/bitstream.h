#ifndef IRIS_BITSTREAM_H
#define IRIS_BITSTREAM_H

#include <stdint.h>
#include <stddef.h>

typedef struct bs_writer {
    uint8_t *buf;
    size_t cap;
    size_t byte_pos;
    uint8_t bit_buf;
    int bit_cnt;
} bs_writer_t;

static inline void bs_init(bs_writer_t *w, uint8_t *buf, size_t cap)
{
    w->buf = buf;
    w->cap = cap;
    w->byte_pos = 0;
    w->bit_buf = 0;
    w->bit_cnt = 0;
}

static inline void bs_put_byte(bs_writer_t *w, uint8_t b)
{
    if (w->byte_pos < w->cap)
        w->buf[w->byte_pos++] = b;
}

static inline void bs_write_bit(bs_writer_t *w, uint32_t bit)
{
    w->bit_buf = (uint8_t)((w->bit_buf << 1) | (bit & 1U));
    w->bit_cnt++;
    if (w->bit_cnt == 8) {
        bs_put_byte(w, w->bit_buf);
        w->bit_buf = 0;
        w->bit_cnt = 0;
    }
}

static inline void bs_write_bits(bs_writer_t *w, uint32_t val, int n)
{
    for (int i = n - 1; i >= 0; i--)
        bs_write_bit(w, (val >> i) & 1U);
}

static inline void bs_write_ue(bs_writer_t *w, uint32_t val)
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

static inline void bs_write_se(bs_writer_t *w, int32_t val)
{
    uint32_t code = (val <= 0) ? (uint32_t)(-2 * val) : (uint32_t)(2 * val - 1);
    bs_write_ue(w, code);
}

static inline void bs_write_rbsp_trailing(bs_writer_t *w)
{
    bs_write_bit(w, 1);
    while (w->bit_cnt != 0)
        bs_write_bit(w, 0);
}

static inline size_t bs_emit_annexb_nal(
    const uint8_t *nal_hdr, size_t hdr_len,
    const uint8_t *rbsp, size_t rbsp_len,
    uint8_t *out, size_t cap)
{
    size_t pos = 0;
    if (pos + 4 + hdr_len > cap)
        return 0;
    out[pos++] = 0x00;
    out[pos++] = 0x00;
    out[pos++] = 0x00;
    out[pos++] = 0x01;
    for (size_t i = 0; i < hdr_len; i++)
        out[pos++] = nal_hdr[i];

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
        zeros = (b == 0x00) ? (zeros + 1) : 0;
    }
    return pos;
}

#endif /* IRIS_BITSTREAM_H */
