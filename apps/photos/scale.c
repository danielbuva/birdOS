#include "decode.h"
#include <stdlib.h>
#include <string.h>

/* What an EXIF orientation becomes after one more quarter turn to the right. */
static const uint8_t turned[9] = { 0, 6, 7, 8, 5, 2, 3, 4, 1 };

static int all_turns(const struct job *job, int orientation)
{
    if (orientation < 1 || orientation > 8)
        orientation = 1;
    for (int i = 0; i < (job->turn & 3); i++)
        orientation = turned[orientation];
    return orientation;
}

/* The size before turning that fits in the box after it. */
static void size_turned(const struct job *job, int full_w, int full_h, bool side, int *w, int *h)
{
    int64_t box_w = side ? job->box_h : job->box_w, box_h = side ? job->box_w : job->box_h;
    *w = full_w;
    *h = full_h;
    if (full_w <= box_w && full_h <= box_h)
        return;
    if (box_w * full_h <= box_h * full_w) {
        *w = (int)box_w;
        *h = (int)((full_h * box_w + full_w / 2) / full_w);
    } else {
        *h = (int)box_h;
        *w = (int)((full_w * box_h + full_h / 2) / full_h);
    }
    *w = *w ? *w : 1;
    *h = *h ? *h : 1;
}

void scaler_size(const struct job *job, int full_w, int full_h, int orientation, int *w, int *h)
{
    size_turned(job, full_w, full_h, all_turns(job, orientation) > 4, w, h);
}

bool scaler_open(struct scaler *s, const struct job *job, int full_w, int full_h, int in_w, int in_h, int orientation)
{
    struct picture *out = job->out;
    memset(s, 0, sizeof(*s));
    s->orientation = all_turns(job, orientation);
    bool side = s->orientation > 4;
    size_turned(job, full_w, full_h, side, &s->out_w, &s->out_h);
    s->job = job;
    s->in_w = in_w;
    s->in_h = in_h;
    /* If dimensions already agree, deliver RGB directly to the oriented output. */
    if (in_w != s->out_w || in_h != s->out_h) {
        s->sum = calloc((size_t)s->out_w * 3, sizeof(*s->sum));
        s->across = malloc((size_t)s->out_w * 3 * sizeof(*s->across));
        if (!s->sum || !s->across)
            return false;
    }
    out->w = side ? s->out_h : s->out_w;
    out->h = side ? s->out_w : s->out_h;
    out->full_w = side ? full_h : full_w;
    out->full_h = side ? full_w : full_h;
    return true;
}

static inline uint32_t *row_start(const struct scaler *s, int *step)
{
    int w = s->out_w, h = s->out_h, y = s->line, stride = s->job->out->w;
    uint32_t *to = s->job->out->pixel;
    switch (s->orientation) {   /* where the row starts, and which way it runs */
    default: to += y * stride; *step = 1; break;
    case 2: to += y * stride + w - 1; *step = -1; break;
    case 3: to += (h - 1 - y) * stride + w - 1; *step = -1; break;
    case 4: to += (h - 1 - y) * stride; *step = 1; break;
    case 5: to += y; *step = stride; break;
    case 6: to += h - 1 - y; *step = stride; break;
    case 7: to += (w - 1) * stride + h - 1 - y; *step = -stride; break;
    case 8: to += (w - 1) * stride + y; *step = -stride; break;
    }
    return to;
}

static void put(struct scaler *s, int64_t weight)
{
    int w = s->out_w, step;
    uint32_t *to = row_start(s, &step);
    /* A sum is 8.8 fixed point times the weight. */
    /* Divide numerator and denominator by 256; the discarded half-bit
     * cannot change the integer quotient for a positive whole weight. */
    uint64_t by = ((UINT64_C(1) << 24) + (uint64_t)weight / 2) / (uint64_t)weight;
    for (int x = 0; x < w; x++, to += step) {
        const uint32_t *p = s->sum + x * 3;
        uint64_t r = (p[0] * by + (UINT64_C(1) << 31)) >> 32;
        uint64_t g = (p[1] * by + (UINT64_C(1) << 31)) >> 32;
        uint64_t b = (p[2] * by + (UINT64_C(1) << 31)) >> 32;
        *to = (uint32_t)(r > 255 ? 255 : r) << 16 |
              (uint32_t)(g > 255 ? 255 : g) << 8 |
              (uint32_t)(b > 255 ? 255 : b);
    }
}

/* Every output pixel is the average of exactly the area it covers, in 1/256 pixels. */
void scaler_row(struct scaler *s, const uint8_t *rgb)
{
    int w = s->out_w;
    if (s->line >= s->out_h || s->row >= s->in_h)
        return;
    if (w == s->in_w) {
        if (s->in_h == s->out_h) {
            int step;
            uint32_t *to = row_start(s, &step);
            for (int x = 0; x < w; x++, rgb += 3, to += step)
                *to = (uint32_t)rgb[0] << 16 | (uint32_t)rgb[1] << 8 | rgb[2];
            s->row++;
            s->line++;
            return;
        }
        for (int i = 0; i < w * 3; i++)
            s->across[i] = (uint16_t)(rgb[i] << 8);
    } else
        for (int x = 0; x < w; x++) {
            int64_t from = (int64_t)x * s->in_w * 256 / w, to = (int64_t)(x + 1) * s->in_w * 256 / w;
            to = to > from ? to : from + 1;
            int first = (int)(from >> 8), last = (int)((to - 1) >> 8);
            uint32_t r = 0, g = 0, b = 0;
            for (int i = first; i <= last; i++) {
                uint32_t part = (uint32_t)(((int64_t)(i + 1) << 8 < to ? (int64_t)(i + 1) << 8 : to) -
                                           ((int64_t)i << 8 > from ? (int64_t)i << 8 : from));
                r += rgb[i * 3] * part;
                g += rgb[i * 3 + 1] * part;
                b += rgb[i * 3 + 2] * part;
            }
            uint32_t all = (uint32_t)(to - from);
            s->across[x * 3] = (uint16_t)((uint64_t)r * 256 / all);
            s->across[x * 3 + 1] = (uint16_t)((uint64_t)g * 256 / all);
            s->across[x * 3 + 2] = (uint16_t)((uint64_t)b * 256 / all);
        }
    /* This row covers [top, bottom). It may end one output row and begin others. */
    int64_t top = (int64_t)s->row * 256, bottom = top + 256;
    s->row++;
    while (s->line < s->out_h) {
        /* The previous output row's exact end is this row's start. */
        int64_t from = s->bound;
        int64_t to = (int64_t)(s->line + 1) * s->in_h * 256 / s->out_h;
        uint32_t part = (uint32_t)((bottom < to ? bottom : to) - (top > from ? top : from));
        for (int i = 0; i < w * 3; i++)
            s->sum[i] += s->across[i] * part;
        if (bottom < to)
            return;
        put(s, to - from);
        memset(s->sum, 0, (size_t)w * 3 * sizeof(*s->sum));
        s->line++;
        s->bound = to;
        if (bottom == to)
            return;
        top = to;
    }
}

void scaler_close(struct scaler *s)
{
    free(s->sum);
    free(s->across);
}
