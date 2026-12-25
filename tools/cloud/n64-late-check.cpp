/* For check-n64-late.py: GLideN64's own ColorBufferToRDRAM.cpp with a stand-in for the graphics chip that finishes late, and a game that writes in between.
 * argv: how many pictures. Two memories: the core's, and a console's, where a picture is there the moment it is finished. */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <array>
#include <memory>
#include <vector>
#include "BufferCopy/ColorBufferToRDRAM.h"
#include "FrameBuffer.h"
#include "FrameBufferInfo.h"
#include "Config.h"
#include "N64.h"
#include "VI.h"
#include "gDP.h"
#include "DisplayWindow.h"
#include "Graphics/Context.h"
#include "gli_rdram_write.h"

static const u32 MEMORY = 1u << 20, PIECE = GLI_RDRAM_PIECE, WIDE = 640;
u8 * RDRAM;
u32 RDRAMSize = MEMORY - 1;

/* what the file needs from the rest of the core */
VIInfo VI;
gDPInfo gDP;
Config gliden64Config;
gli_context gli_ctx;
graphics::ObjectHandle graphics::ObjectHandle::defaultFramebuffer(0u);
static struct { alignas(FrameBuffer) u8 room[sizeof(FrameBuffer)]; } place;
static FrameBuffer * const drawnTo = reinterpret_cast<FrameBuffer *>(&place);
FrameBufferList & FrameBufferList::get() { alignas(FrameBufferList) static u8 list[sizeof(FrameBufferList)]; return *reinterpret_cast<FrameBufferList *>(list); }
void FrameBufferList::setCurrentDrawBuffer() const {}
FrameBuffer * FrameBufferList::findBuffer(u32) { return nullptr; }
void FrameBuffer::copyRdram() {}
extern "C" bool gli_FBInfo_supported(void) { return false; }
extern "C" u16 gli_VI_GetMaxBufferHeight(u16 _width) { return _width > 320 ? 480 : 240; }
extern "C" u32 cutHeight(u32 _address, u32 _height, u32 _stride) { return _address + _stride * _height > MEMORY ? (MEMORY - _address) / _stride : _height; }
extern "C" const u16 * gli_depth_zlut(void) { static u16 none[0x40000]; return none; }

static u32 any()
{
	static unsigned long long s = 88172645463325252ull;
	s ^= s << 13; s ^= s >> 7; s ^= s << 17;
	return (u32)(s >> 16);
}

/* the graphics chip: a read is done when it says so */
static std::vector<u32> picture(WIDE * 480), slots[3];
static u32 slow;
static void chip_none(gli_cbr *) {}
static void chip_read(gli_cbr *, u32 _slot, s32, s32, u32, u32) { slots[_slot] = picture; }
static int chip_ready(gli_cbr *, u32, int _wait) { return _wait || any() % 100 >= slow; }
static const u8 * chip_rows(gli_cbr *, u32 _slot, u32, u32, u32 * _stride) { *_stride = WIDE; return (const u8 *)slots[_slot].data(); }
static const gli_cbr_ops chip = { chip_none, nullptr, chip_none, chip_read, chip_ready, chip_rows };

/* loose: the game wrote to this piece while a copy to it was under way, so the picture need not be there. What the game wrote (byGame) must be. */
static std::vector<u8> loose(MEMORY), byGame(MEMORY);
static u8 * mine, * console;

/* Bytes that change: a piece in which nothing changes can't be told from one the game left alone. */
static void game_writes(const ColorBufferToRDRAM & _copy, u32 _at, u32 _n)
{
	for (u32 i = 0; i < _n; ++i)
		mine[_at + i] = console[_at + i] = mine[_at + i] ^ (1 + any() % 255), byGame[_at + i] = 1;
	for (u32 i = 0; i < 3; ++i) {
		const ColorCopyGeometry & g = _copy.m_readback.m_geometry[i];
		const u32 stop = g.startAddress + (g.numPixels << g.size >> 1);
		if (!_copy.m_readback.pending(i))
			continue;
		for (u32 p = g.startAddress; p < stop; p += PIECE) {
			const u32 end = std::min(p + PIECE, stop);
			if (_at < end && p < _at + _n)
				memset(&loose[p], 1, end - p);
		}
	}
}

static u32 wrong(u32 & _first)
{
	u32 bad = 0;
	for (u32 i = 0; i < MEMORY; ++i)
		if (mine[i] != console[i] && (!loose[i] || byGame[i]) && bad++ == 0)
			_first = i;
	return bad;
}

int main(int argc, char ** argv)
{
	const u32 pictures = argc > 1 ? atoi(argv[1]) : 3000;
	u32 bad = 0, first = 0, copies = 0, writes = 0, loads = 0;
	mine = (u8 *)malloc(MEMORY + 64); console = (u8 *)malloc(MEMORY + 64); RDRAM = mine;
	gli_tex texture = {};
	gli_cbr reader = { &chip, &texture, nullptr, 3 };
	ColorBufferToRDRAM & copy = ColorBufferToRDRAM::get();
	texture.realWidth = texture.width = WIDE; texture.realHeight = 480; texture.textureBytes = WIDE * 480 * 4;
	copy.m_pTexture = &texture; copy.m_bufferReader = &reader; copy.m_pCurFrameBuffer = drawnTo;
	gli_ctx.formats.colorFormatBytes = 4;
	for (u32 i = 0; i < MEMORY; ++i)
		mine[i] = console[i] = (u8)any();

	for (u32 round = 0; round < pictures / 20 && bad == 0; ++round) {
		/* a page of the game: its size, its two or three buffers, how far the chip lags */
		const u32 widths[] = { 256, 320, 400, 512, 640 }, width = widths[any() % 5], height = 20 + any() % 100;
		const u32 size = any() % 4 == 0 ? 3 : 2, stride = width << size >> 1, buffers = 1 + any() % 3;
		u32 at[3];
		reader.numSlots = 2 + any() % 2;
		copy.m_readback.reset(reader.numSlots);
		slow = any() % 3 * 45;
		for (u32 i = 0; i < 3; ++i)     /* apart, or a few rows into each other */
			at[i] = i && any() % 3 == 0 ? std::min(at[0] + stride * (any() % height), MEMORY - stride * height) : any() % (MEMORY - stride * height) & ~63u;
		for (u32 n = 0; n < 20 && bad == 0; ++n) {
			const u32 start = at[n % buffers], bytes = stride * height;
			const bool sync = any() % 16 == 0, black = any() % 4 == 0;
			if (any() % 8 == 0)
				game_writes(copy, start + any() % (bytes - 64), 1 + any() % 64);
			drawnTo->m_startAddress = start; drawnTo->m_width = width; drawnTo->m_height = height; drawnTo->m_size = size;
			for (u32 i = 0; i < WIDE * height; ++i)
				picture[i] = black ? 0xFF000000u : any() % 16 ? any() | 0xFF000000u : 0;
			/* the console has it at once */
			gli_rdram_write w = { WIDE, width, height, width * height, start, start, size };
			copy._copy(start, start + bytes, sync);
			RDRAM = console;
			if (size == 3) gli_rdram_write_rgba32(picture.data(), &w); else gli_rdram_write_rgba16(picture.data(), &w);
			RDRAM = mine;
			++copies;
			for (u32 i = 0; i < width * height; ++i)        /* an empty pixel leaves what was there */
				if (picture[i % width + i / width * WIDE]) {
					const u32 to = start + ((size == 3 ? i : i ^ 1) << size >> 1);
					memset(&loose[to], 0, 1u << size >> 1); memset(&byGame[to], 0, 1u << size >> 1);
				}
			/* the game gives memory to something else, a header or a whole file, or writes what was there */
			for (u32 k = any() % 3; k > 0; --k, ++writes) {
				const u32 many = any() % 3 == 0 ? 1 + any() % 20000 : 4 * (1 + any() % 4);
				const u32 to = (start + any() % bytes) & ~3u;
				game_writes(copy, to, std::min(many, MEMORY - to));
			}
			if (any() % 40 == 0) {          /* another position is loaded */
				const bool other = any() % 2;   /* or the one just made, without the pictures still on their way */
				copy.forget(); ++loads;
				for (u32 i = 0; i < MEMORY; ++i)
					console[i] = other ? mine[i] = (u8)any() : mine[i];
				memset(&loose[0], 0, MEMORY);
			}
		}
		copy.m_readback.drain((DeferredReadback<ColorCopyGeometry>::Ops &)copy);
		bad = wrong(first);
		memset(&loose[0], 0, MEMORY); memset(&byGame[0], 0, MEMORY); memcpy(console, mine, MEMORY);
	}
	copy.m_bufferReader = nullptr; copy.m_pTexture = nullptr;
	printf("%u pictures, %u writes by the game, %u positions loaded: %s", copies, writes, loads, bad ? "" : "nothing of the game's is lost, and every other picture is there\n");
	if (bad)
		printf("%u wrong bytes, the first at %x\n", bad, first);
	fflush(stdout);
	_Exit(bad != 0);
}
