/* SPDX-License-Identifier: GPL-2.0-or-later WITH Linux-syscall-note */
/* /dev/bird-clip: the H700's H.264 encoder, one picture a call (docs/CLIPS.md). */
#ifndef BIRD_CLIP_VE_H
#define BIRD_CLIP_VE_H
#include <linux/ioctl.h>
#include <linux/types.h>

#define BIRD_CLIP_NV12 0x3231564e /* DRM's names for the layouts */
#define BIRD_CLIP_XRGB 0x34325258

struct bird_clip_size {
	__u16 width, height; /* multiples of 16, up to 1920x1088 */
};

struct bird_clip_picture {
	__u64 out;	/* where the coded picture goes */
	__u32 room;	/* bytes there */
	__s32 fd;	/* the picture, a dma-buf in one piece */
	__u32 offset, stride, format;
	__u16 qp;	/* 1 to 51 */
	__u16 idr;	/* in: start anew. out: it did */
	__u32 isp, isp_stride;	/* a trial's own input words, 0 for the driver's */
	__u32 size;	/* out: bytes written. Four of prefix, then one NAL unit */
	__u32 usec;	/* out: what the encoder took */
};

#define BIRD_CLIP_SIZE _IOW('b', 1, struct bird_clip_size)
#define BIRD_CLIP_PICTURE _IOWR('b', 2, struct bird_clip_picture)

/* What the slice headers assume. The file's own headers must say the same. */
#define BIRD_CLIP_FRAME_NUM_BITS 8
#define BIRD_CLIP_ORDER_BITS 8
#define BIRD_CLIP_PPS_QP 26
#define BIRD_CLIP_GROUP_MAX 120 /* pictures from one IDR to the next, at most */
#endif
