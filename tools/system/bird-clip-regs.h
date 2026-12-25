/* SPDX-License-Identifier: GPL-2.0 */
/*
 * One picture through the H616 and H700 video engine's H.264 encoder: every
 * register, in order. No Linux in here, so a computer can run it against a
 * pretend encoder (kernel/rocknix/tests/clip-host.c). The includer gives ve_write, ve_read and
 * ve_wait.
 *
 * The order and the names come from Bootlin's Cedrus encoder for the V3s
 * (Paul Kocialkowski), and what the H616 wants beyond that from Klebiano's
 * and gilankpam's work on it (docs/CLIPS.md). All GPL-2.0.
 */
#ifndef BIRD_CLIP_REGS_H
#define BIRD_CLIP_REGS_H

#define VE_MODE			0x000
#define  VE_MODE_REC_2MB	(1u << 20)
#define  VE_MODE_DDR_128	(3u << 16)
#define  VE_MODE_ENCODER	(1u << 7)
#define  VE_MODE_ISP		(1u << 6)
#define  VE_MODE_NO_DECODER	(7u << 0)
#define VE_RESET		0x004
#define  VE_RESET_ENCODER	(1u << 24)
#define  VE_RESET_IDLE		(3u << 8)

#define VE_ISP_SIZE		0xa00
#define VE_ISP_STRIDE		0xa04
#define VE_ISP_CTRL		0xa08
#define VE_ISP_SCALER_SIZE	0xa2c
#define VE_ISP_LUMA		0xa78
#define VE_ISP_CHROMA		0xa7c

#define VE_AVC_SIZE		0xb00
#define VE_AVC_PARA0		0xb04
#define  VE_AVC_PARA0_NO_EPB	(1u << 31)
#define  VE_AVC_PARA0_P		(1u << 4)
#define VE_AVC_PARA1		0xb08
#define  VE_AVC_PARA1_NO_8X8	(1u << 27)
#define VE_AVC_PARA2		0xb0c
#define VE_AVC_ME		0xb10
#define  VE_AVC_ME_NO_MV_OUT	(1u << 16)
#define VE_AVC_INT		0xb14
#define VE_AVC_TRIGGER		0xb18
#define  VE_AVC_PUT_BITS	1u
#define  VE_AVC_START		8u
#define VE_AVC_STATUS		0xb1c
#define  VE_AVC_STATUS_READY	(1u << 9)
#define  VE_AVC_STATUS_ALL	0xfu
#define  VE_AVC_STATUS_FINISH	1u
#define VE_AVC_BITS		0xb20
#define VE_AVC_OVERTIME		0xb24
#define VE_AVC_REFRESH		0xb28
#define VE_AVC_RC_FIRST		0xb2c
#define VE_AVC_RC_LAST		0xb3c
#define VE_AVC_DYNAMIC_ME0	0xb48
#define VE_AVC_DYNAMIC_ME1	0xb4c
#define VE_AVC_MAD		0xb50
#define VE_AVC_RESIDUAL_BITS	0xb54
#define VE_AVC_HEADER_BITS	0xb58
#define VE_AVC_ME_INFO		0xb5c
#define VE_AVC_MV		0xb60
#define VE_AVC_OUT_START	0xb80
#define VE_AVC_OUT_END		0xb84
#define VE_AVC_OUT_OFFSET	0xb88
#define VE_AVC_OUT_MAX		0xb8c
#define VE_AVC_OUT_LENGTH	0xb90
#define VE_AVC_CLASSIFY		0xb9c
#define VE_AVC_REF_Y		0xba0
#define VE_AVC_REF_C		0xba4
#define VE_AVC_REC_Y		0xbb0
#define VE_AVC_REC_C		0xbb4
#define VE_AVC_SUBPIX_LAST	0xbb8
#define VE_AVC_SUBPIX_NEW	0xbbc
#define VE_AVC_MB_INFO		0xbc0
#define VE_AVC_DEBLOCK		0xbc4

/* The memory the encoder keeps for itself, all bus addresses. The picture it
 * just wrote is the next one's reference, so there are two of those. */
struct clip_plan {
	u32 mbs_x, mbs_y;
	u32 mb_info, mv, deblock, classify;
	u32 rec[2], subpix[2], rec_luma;
	u32 out, out_size;
};

struct clip_job {
	u32 luma, chroma, isp, isp_stride;
	u32 qp, frame; /* frame counts from the last IDR, which is 0 */
	u32 now; /* which rec and subpix this picture writes */
};

struct clip_sizes {
	u32 mb_info, mv, deblock, classify, rec, rec_luma, subpix;
};

#define CLIP_UP(v, a) (((v) + (a) - 1) / (a) * (a))

static inline struct clip_sizes clip_sizes(u32 x, u32 y)
{
	struct clip_sizes s = {
		.mb_info = CLIP_UP(x, 32) / 32 * 4096,
		.mv = CLIP_UP(x * y * 32, 4096),
		.deblock = CLIP_UP(x * 256 > 65536 ? x * 256 : 65536, 4096),
		.classify = CLIP_UP(x * y * 32 > 262144 ? x * y * 32 : 262144, 4096),
		.rec_luma = CLIP_UP(x, 2) * 16 * CLIP_UP(y + 1, 4) * 16,
		.subpix = CLIP_UP(((x + 47) * 2 / 3 / 32 * 32 + CLIP_UP(x, 32) * 2) *
				  ((y * 16 + 72) / 8), 4096),
	};

	s.rec = CLIP_UP(s.rec_luma + CLIP_UP(x, 2) * 16 *
			CLIP_UP((y + 1) / 2, 4) * 16, 4096);
	return s;
}

static inline void clip_put(struct ve *ve, u32 value, u32 count)
{
	ve_wait(ve, VE_AVC_STATUS, VE_AVC_STATUS_READY);
	ve_write(ve, VE_AVC_BITS, value);
	ve_write(ve, VE_AVC_TRIGGER, count << 8 | VE_AVC_PUT_BITS);
}

static inline void clip_put_ue(struct ve *ve, u32 value)
{
	u32 bits = 0;

	while ((value + 1) >> (bits + 1))
		bits++;
	clip_put(ve, value + 1, 2 * bits + 1);
}

static inline void clip_put_se(struct ve *ve, s32 value)
{
	clip_put_ue(ve, value > 0 ? 2 * value - 1 : -2 * value);
}

static inline void clip_slice_header(struct ve *ve, const struct clip_job *j)
{
	bool idr = !j->frame;

	/* A start code. The recorder puts the unit's length in its place. */
	ve_write(ve, VE_AVC_PARA0, VE_AVC_PARA0_NO_EPB);
	clip_put(ve, 0, 16);
	clip_put(ve, 1, 16);
	ve_wait(ve, VE_AVC_STATUS, VE_AVC_STATUS_READY);
	ve_write(ve, VE_AVC_PARA0, 0);
	clip_put(ve, 2 << 5 | (idr ? 5 : 1), 8);
	clip_put_ue(ve, 0);			/* first_mb_in_slice */
	clip_put_ue(ve, idr ? 2 : 0);		/* slice_type: I or P */
	clip_put_ue(ve, 0);			/* pic_parameter_set_id */
	clip_put(ve, j->frame, BIRD_CLIP_FRAME_NUM_BITS);
	if (idr)
		clip_put_ue(ve, j->now);	/* idr_pic_id: two in a row differ */
	clip_put(ve, 2 * j->frame, BIRD_CLIP_ORDER_BITS);
	/* IDR: no_output_of_prior_pics, long_term_reference. P: the number of
	 * references and their order as usual, no marking. */
	clip_put(ve, 0, idr ? 2 : 3);
	clip_put_se(ve, (s32)j->qp - BIRD_CLIP_PPS_QP);
	clip_put_ue(ve, 0);			/* deblocking on */
	clip_put_se(ve, 0);
	clip_put_se(ve, 0);
	ve_wait(ve, VE_AVC_STATUS, VE_AVC_STATUS_READY);
}

static inline void clip_start(struct ve *ve, const struct clip_plan *p,
			      const struct clip_job *j)
{
	u32 size = p->mbs_x * 2 << 16 | p->mbs_y * 2; /* in blocks of 8 */
	u32 ref = j->frame ? j->now ^ 1 : j->now;
	u32 reset, reg;

	ve_write(ve, VE_MODE, VE_MODE_NO_DECODER);
	reset = ve_read(ve, VE_RESET);
	ve_write(ve, VE_RESET, reset | VE_RESET_ENCODER);
	ve_write(ve, VE_RESET, reset & ~VE_RESET_ENCODER);
	ve_write(ve, VE_MODE, VE_MODE_REC_2MB | VE_MODE_DDR_128 |
		 VE_MODE_ENCODER | VE_MODE_ISP | VE_MODE_NO_DECODER);

	/* The input takes whole addresses, the encoder units of 256 bytes. */
	ve_write(ve, VE_ISP_SIZE, size);
	ve_write(ve, VE_ISP_SCALER_SIZE, p->mbs_y * 2 << 16 | p->mbs_x * 2);
	ve_write(ve, VE_AVC_SIZE, size);
	ve_write(ve, VE_ISP_STRIDE, j->isp_stride << 16);
	ve_write(ve, VE_ISP_CTRL, j->isp);
	ve_write(ve, VE_ISP_LUMA, j->luma);
	ve_write(ve, VE_ISP_CHROMA, j->chroma);

	ve_write(ve, VE_AVC_INT, 0);
	ve_write(ve, VE_AVC_TRIGGER, 0);
	ve_write(ve, VE_AVC_OUT_OFFSET, 0);
	ve_write(ve, VE_AVC_OUT_START, p->out >> 8);
	ve_write(ve, VE_AVC_OUT_END, (p->out + p->out_size - 1) >> 8);
	ve_write(ve, VE_AVC_OUT_MAX, p->out_size * 8);
	ve_write(ve, VE_AVC_OUT_LENGTH, 0);
	ve_write(ve, VE_AVC_HEADER_BITS, 0);
	ve_write(ve, VE_AVC_RESIDUAL_BITS, 0);
	clip_slice_header(ve, j);
	ve_wait(ve, VE_RESET, VE_RESET_IDLE);

	ve_write(ve, VE_AVC_MB_INFO, p->mb_info >> 8);
	ve_write(ve, VE_AVC_MV, p->mv >> 8);
	ve_write(ve, VE_AVC_DEBLOCK, p->deblock >> 8);
	ve_write(ve, VE_AVC_CLASSIFY, p->classify >> 8);
	ve_write(ve, VE_AVC_REC_Y, p->rec[j->now] >> 8);
	ve_write(ve, VE_AVC_REC_C, (p->rec[j->now] + p->rec_luma) >> 8);
	ve_write(ve, VE_AVC_REF_Y, p->rec[ref] >> 8);
	ve_write(ve, VE_AVC_REF_C, (p->rec[ref] + p->rec_luma) >> 8);
	ve_write(ve, VE_AVC_SUBPIX_NEW, p->subpix[j->now] >> 8);
	ve_write(ve, VE_AVC_SUBPIX_LAST, p->subpix[ref] >> 8);
	ve_write(ve, VE_AVC_REFRESH, 0);

	ve_write(ve, VE_AVC_PARA0, j->frame ? VE_AVC_PARA0_P : 0);
	ve_write(ve, VE_AVC_PARA1, VE_AVC_PARA1_NO_8X8 |
		 CLIP_UP(p->mbs_x, 48) / 48 << 10 | j->qp);
	ve_write(ve, VE_AVC_PARA2, 0);
	ve_write(ve, VE_AVC_DYNAMIC_ME0, 0);
	ve_write(ve, VE_AVC_DYNAMIC_ME1, 0);
	for (reg = VE_AVC_RC_FIRST; reg <= VE_AVC_RC_LAST; reg += 4)
		ve_write(ve, reg, 0);
	ve_write(ve, VE_AVC_ME, VE_AVC_ME_NO_MV_OUT | 2 << 1);
	ve_write(ve, VE_AVC_MAD, 0);
	ve_write(ve, VE_AVC_OVERTIME, 0);
	ve_write(ve, VE_AVC_ME_INFO, 0);

	ve_write(ve, VE_AVC_STATUS, VE_AVC_STATUS_ALL);
	ve_write(ve, VE_AVC_INT, 3);
	ve_write(ve, VE_AVC_TRIGGER, VE_AVC_START);
}
#endif
