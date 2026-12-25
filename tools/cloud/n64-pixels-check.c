/* For check-n64-pixels.py: GLideN64's picture copies to and from the console's memory, sixteen pixels at a time against one by one,
 * and the depth of triangles it draws there, eight against one.
 * argv: how many pictures each way and triangles times 20. The one by one versions are the same files, renamed (one_...). */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "Types.h"
#include "VI.h"
#include "gli_rdram_write.h"
#include "gli_rdram_to_color.h"
#include "gDP.h"
#include "DepthBufferRender/DepthBufferRender.h"

#define MEMORY (1u << 20)
#define PIXELS (700 * 600)

u8 *RDRAM;
u32 RDRAMSize = MEMORY - 1;
VIInfo VI;
struct gDPInfo gDP;
static u16 depths[0x40000];
const u16 *gli_depth_zlut(void) { return depths; }

void one_gli_rdram_write_rgba16(const u32 *_src, const gli_rdram_write *_w);
int one_gli_r2c_copy_image(u32 _address, u32 _size, u32 *_dst, u32 _width, u32 _height, int _fullAlpha);

static u32 any(void)
{
	static unsigned long long s = 88172645463325252ull;
	s ^= s << 13; s ^= s >> 7; s ^= s << 17;
	return (u32)(s >> 16);
}

void one_gli_Rasterize(vertexi *vtx, int vertices, int dzdx, const u16 *zLUT, u32 depthBufferWidth);

/* As in DepthBuffer.c */
static void make_depths(void)
{
	u32 i;
	for (i = 0; i < 0x40000; i++) {
		u32 exponent = 0, testbit = 1 << 17;
		while ((i & testbit) && exponent < 7) {
			exponent++;
			testbit = 1 << (17 - exponent);
		}
		depths[i] = (u16)((exponent << 11 | (i >> (6 - (6 < exponent ? 6 : exponent)) & 0x7ff)) << 2);
	}
}

/* A triangle somewhere on a picture 320 wide and a little beside it, mostly far away, sometimes nearer than the front. */
static int triangle(vertexi *v)
{
	const int size = any() % 3 ? 40 : 400;
	const int x = any() % 320, y = any() % 240, far = any() % 3 ? 0x7fff0000 : any() & 0x7fffffff, deep = any() % 2 ? 0x2000000 : 0x100000;
	double area, dzdx;
	int i;

	for (i = 0; i < 3; ++i) {
		v[i].x = (int)((x + (int)(any() % size) - size / 2) * 65536 + (any() & 0xffff));
		v[i].y = (int)((y + (int)(any() % size) - size / 2) * 65536 + (any() & 0xffff));
		v[i].z = far - (int)(any() % deep) - (any() % 40 ? 0 : 0x10000000);
	}
	area = ((double)v[0].x - v[2].x) * ((double)v[1].y - v[2].y) - ((double)v[1].x - v[2].x) * ((double)v[0].y - v[2].y);
	if (area == 0)
		return 0;
	dzdx = (((double)v[0].z - v[2].z) * ((double)v[1].y - v[2].y) - ((double)v[1].z - v[2].z) * ((double)v[0].y - v[2].y)) / area * 65536;
	if (area > 0) {
		const vertexi t = v[0];
		v[0] = v[1]; v[1] = t;
	}
	return dzdx > 2e9 || dzdx < -2e9 ? 0 : (int)dzdx;
}

/* gives how many of the pictures differ */
static int check_depth(int triangles, u8 *one, u8 *many, long *drawn)
{
	int n, wrong = 0;
	u32 i;

	make_depths();
	for (n = 0; n < triangles; ++n) {
		vertexi a[3], b[3];
		const int dzdx = triangle(a);

		memcpy(b, a, sizeof a);
		if (n % 500 == 0) {
			for (i = 0; i < MEMORY / 2; ++i)
				((u16 *)one)[i] = any() % 4 ? 0xfffc : any();
			memcpy(many, one, MEMORY);
			gDP.depthImageAddress = 0x8000 + (any() % 0x1000 & ~7u);
			gDP.scissor.ulx = any() % 3 ? 0 : any() % 100;
			gDP.scissor.uly = any() % 3 ? 0 : any() % 100;
			gDP.scissor.lrx = any() % 3 ? 320 : 100 + any() % 220;
			gDP.scissor.lry = any() % 3 ? 240 : 100 + any() % 140;
		}
		RDRAM = one; one_gli_Rasterize(a, 3, dzdx, depths, 320);
		RDRAM = many; gli_Rasterize(b, 3, dzdx, depths, 320);
		if (n % 500 == 499 || n + 1 == triangles) {
			wrong += memcmp(one, many, MEMORY) != 0;
			for (i = 0; i < 320 * 240; ++i)
				*drawn += ((u16 *)(many + gDP.depthImageAddress))[i] < 0xfffc;
		}
	}
	return wrong;
}

int main(int argc, char **argv)
{
	const int pictures = argc > 1 ? atoi(argv[1]) : 4000;
	u8 *was = malloc(MEMORY), *one = malloc(MEMORY), *many = malloc(MEMORY);
	u32 *drawn = malloc(PIXELS * 4), *a = malloc(PIXELS * 4), *b = malloc(PIXELS * 4);
	long pixels = 0, drawn_depths = 0;
	int n, wrong = 0, wrong_depths;
	u32 i;

	/* empty ones, black ones that are not empty, black without the last bit, any */
	for (i = 0; i < PIXELS; ++i) {
		const u32 kind = any() & 7;
		drawn[i] = kind == 0 ? 0 : kind == 1 ? any() & 0x00FFFFFF : kind == 2 ? any() & 0xFF000000 : kind == 3 ? any() & 0x07070707 : any();
	}
	for (n = 0; n < pictures; ++n) {
		gli_rdram_write w;
		u32 address, height, first, r1, r2;
		int full;
		for (i = 0; i < MEMORY / 4; ++i)
			((u32 *)was)[i] = any();
		w.size = 2;
		w.width = any() % 3 == 0 ? 320 : 2 + any() % 400;
		if (any() % 4)
			w.width &= ~1u;
		w.height = 1 + any() % 60;
		w.srcStride = w.width + any() % 20;
		w.bufferAddress = (any() % (MEMORY / 2) & ~7u) + 8;
		first = any() % 2 ? 0 : any() % (w.width * 2);
		w.startAddress = w.bufferAddress + first * 2;
		w.numPixels = 1 + any() % (w.width * w.height);
		i = any() % 50;
		memcpy(one, was, MEMORY); RDRAM = one; one_gli_rdram_write_rgba16(drawn + i, &w);
		memcpy(many, was, MEMORY); RDRAM = many; gli_rdram_write_rgba16(drawn + i, &w);
		pixels += w.numPixels;
		if (memcmp(one, many, MEMORY) != 0)
			++wrong;

		/* and back: also past the end of the memory, and pictures that are empty */
		address = (any() % 3 ? any() % (MEMORY / 2) : MEMORY - 8 - any() % 40000) & ~7u;
		height = 1 + any() % 80;
		full = any() & 1;
		RDRAM = was;
		if (any() % 8 == 0)
			memset(was + address, 0, MEMORY - address);
		memset(a, 0x55, PIXELS * 4); r1 = one_gli_r2c_copy_image(address, 2, a, w.width, height, full);
		memset(b, 0x55, PIXELS * 4); r2 = gli_r2c_copy_image(address, 2, b, w.width, height, full);
		pixels += w.width * height;
		if (r1 != r2 || memcmp(a, b, PIXELS * 4) != 0)
			++wrong;
	}
	wrong_depths = check_depth(pictures * 20, one, many, &drawn_depths);
	printf("%d pictures each way, %ld pixels, %d pictures different; %d triangles, %ld depths, %d pictures different\n",
			pictures, pixels, wrong, pictures * 20, drawn_depths, wrong_depths);
	return wrong != 0 || wrong_depths != 0;
}
