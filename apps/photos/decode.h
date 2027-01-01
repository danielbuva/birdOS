/* Pictures of any size to the size they are shown in (apps/photos/README.md).
 * Runs in a process of its own: a broken file can end that one, never the viewer. */
#ifndef PHOTOS_DECODE_H
#define PHOTOS_DECODE_H
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

enum state {
    EMPTY, WORKING,
    PREVIEW,                    /* the small picture inside the file, enlarged later */
    DONE,
    DAMAGED = -1, UNKNOWN = -2, TOO_BIG = -3
};
/* Lives in memory shared with the viewer. */
struct picture {
    volatile int state;
    int w, h;                   /* what pixel[] holds, upright */
    int full_w, full_h;         /* the picture itself, upright */
    uint32_t pixel[];           /* 0xRRGGBB */
};
struct job {
    struct picture *out;
    int box_w, box_h;           /* it has to fit in here, and is never enlarged */
    int turn;                   /* quarter turns to the right the person asked for */
    bool small;                 /* a thumbnail: the preview is good enough */
    void (*tell)(void);         /* out changed */
};

/* data stays mapped. HEIC isn't known here: see heic.c. */
void decode(const uint8_t *data, size_t size, const struct job *job);
bool is_heic(const uint8_t *data, size_t size);

/* Rows in, averaged down and upright pixels out. */
struct scaler {
    const struct job *job;
    int in_w, in_h, out_w, out_h, orientation;
    int row, line;
    int64_t bound;               /* input-area start of the current output row */
    uint32_t *sum;              /* 3 for each column */
    uint16_t *across;
};
/* full: the picture's size. in: what will arrive, for example an eighth of it. */
bool scaler_open(struct scaler *s, const struct job *job, int full_w, int full_h, int in_w, int in_h,
                 int orientation);
void scaler_size(const struct job *job, int full_w, int full_h, int orientation, int *w, int *h);
void scaler_row(struct scaler *s, const uint8_t *rgb);
void scaler_close(struct scaler *s);

#endif
