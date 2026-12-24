// The sound chip's channels: bench play|cold N, or bench fuzz SEED N
#include VOICES
__attribute__((noinline)) void AICA_Sample();
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

static u8 ram[10 << 20] __attribute__((aligned(4096)));
VArray2 aica_ram;
u8 aica_reg[0x8000] __attribute__((aligned(4096)));
dsp_t dsp;
u32 ARAM_MASK = (2 << 20) - 1, ARAM_SIZE = 2 << 20;
settings_t settings;
CommonData_struct *CommonData = (CommonData_struct *)&aica_reg[0x2800];
DSPData_struct *DSPData = (DSPData_struct *)&aica_reg[0x3000];
static bool music;
static u64 sum = 14695981039346656037ull;
static inline void eat(u64 v) { sum = (sum ^ v) * 0x100000001b3ull; }
void WriteSample(s16 r, s16 l) { eat((u16)r | (u32)(u16)l << 16); }
static u64 luck = 88172645463325252ull;
static u32 rnd(u32 n) { luck ^= luck << 13; luck ^= luck >> 7; luck ^= luck << 17; return (luck >> 11) % n; }
void libCore_CDDA_Sector(s16 *p) { for (int i = 0; i < 1176; i++) p[i] = music ? rnd(65536) : 0; }
void dsp_init() {}
void dsp_term() {}
void dsp_step() { for (int i = 0; i < 16; i++) { eat(dsp.MIXS[i]); DSPData->EFREG[i] = dsp.MIXS[i] >> 4; } }
void GenericLog(LogTypes::LOG_LEVELS, LogTypes::LOG_TYPE, const char *, int, const char *, ...) {}
bool ra_serialize(const void *src, unsigned int n, void **data, unsigned int *total) { memcpy(*data, src, n); *data = (u8 *)*data + n; *total += n; return true; }
bool ra_unserialize(void *dst, unsigned int n, void **data, unsigned int *total) { memcpy(dst, *data, n); *data = (u8 *)*data + n; *total += n; return true; }

static void reg(u32 ch, u32 r, u32 v)
{
	*(u16 *)&aica_reg[ch * 0x80 + r] = v;
	WriteChannelReg(ch, r, 2);
}
static void state(bool load)
{
	static u8 room[65536];
	void *p = room;
	unsigned int n = 0;
	channel_serialize(&p, &n);
	for (u32 i = 0; i < n; i++) eat(room[i]);
	for (u32 i = 0; i < 0x2000; i += 8) eat(*(u64 *)&aica_reg[i]);
	for (u32 i = 0; i < 16; i++) eat(dsp.MIXS[i]);
	if (load) { p = room; channel_unserialize(&p, &n, VCUR_LIBRETRO); }
}
// Notes and effects as a game plays them: most sounds are ADPCM, some with the filter
static void note(u32 ch, bool stream)
{
	u32 kind = stream ? 3 : "\2\2\2\2\2\0\0\1"[rnd(8)], sa = rnd(0x1f0000 - 65536) & ~3u, len = stream ? 16384 : 3000 + rnd(40000), loop = stream || rnd(2);
	reg(ch, 0x00, 0);
	reg(ch, 0x04, sa & 0xffff);
	reg(ch, 0x08, loop && !stream ? (len / 2) & ~3 : 0);
	reg(ch, 0x0c, len & ~3);
	reg(ch, 0x10, stream ? 0x1f : 0x1f | rnd(12) << 6 | rnd(8) << 11);
	reg(ch, 0x14, 0x0f | rnd(8) << 5 | 0xf << 10);
	reg(ch, 0x18, stream ? rnd(2) << 14 | (rnd(2) ? 0 : 0x7800) : (rnd(3) ? 0x7800 : 0) | rnd(1024));
	reg(ch, 0x1c, 0);
	reg(ch, 0x20, rnd(4) ? 0 : 0x30 | rnd(4));
	reg(ch, 0x24, (12 + rnd(4)) << 8 | rnd(32));
	reg(ch, 0x28, rnd(64) << 8 | (rnd(5) ? 0x24 : 4));
	for (int r = 0x2c; r <= 0x3c; r += 4) reg(ch, r, 0x1000 + rnd(0x1000));
	reg(ch, 0x40, 0x0a0a); reg(ch, 0x44, 0x0a0a);
	reg(ch, 0x00, 0xc000 | loop << 9 | kind << 7 | sa >> 16);
}

int main(int argc, char **argv)
{
	aica_ram.data = ram; aica_ram.size = 2 << 20;
	bool fuzz = !strcmp(argv[1], "fuzz"), cold = !strcmp(argv[1], "cold");
	u32 n = atoi(argv[fuzz ? 3 : 2]);
	if (fuzz) for (int i = atoi(argv[2]); i--;) luck = luck * 6364136223846793005ull + 1442695040888963407ull;
	for (u32 i = 0; i < sizeof ram; i += 8) *(u64 *)&ram[i] = (rnd(1), luck * 0x9E3779B97F4A7C15ull);
	settings.aica.NoBatch = 1;
	sgc_Init();
	CommonData->MVOL = 15;
	if (!fuzz) {
		static u8 other[65536];
		u32 junk = 0;
		*(u16 *)&aica_reg[0x2040] = 0xf0f; *(u16 *)&aica_reg[0x2044] = 0xf1f;
		for (int c = 0; c < 2; c++) note(c, true);
		for (u32 i = 0; i < n; i++) {
			if (i % 2200 == 0) for (int k = 0; k < 3; k++) note(2 + rnd(18), false);
			if (cold && i % 32 == 0) for (u32 k = 0; k < sizeof other; k += 64) junk += *(volatile u8 *)&other[k];
			AICA_Sample();
		}
		eat(junk);
	} else for (u32 i = 0; i < n; i++) {
		if (!rnd(40)) switch (rnd(12)) {
		case 0: settings.aica.DSPEnabled = !rnd(3); music = rnd(2); settings.aica.CDDAMute = !rnd(4); break;
		case 1: CommonData->MVOL = rnd(16); CommonData->Mono = !rnd(6); CommonData->DAC18B = !rnd(6);
			for (int k = 0; k < 18; k++) *(u16 *)&aica_reg[0x2000 + 4 * k] = rnd(65536); break;
		case 2: state(rnd(2)); break;
		case 3: { u32 c = rnd(64); CommonData->MSLC = c; ReadCommonReg(0x2810 + 4 * rnd(2) + rnd(2), rnd(2)); eat(CommonData->EG | CommonData->LP << 13 | (u64)CommonData->CA << 16 | (u64)CommonData->SGC << 40); break; }
		case 4: case 5: { u32 c = rnd(64); reg(c, 0, aica_reg[c * 0x80 + 1] << 8 & 0x3f00 | 0x8000 | rnd(2) << 14 | rnd(256)); break; }
		case 6: { u32 a = rnd(64) * 0x80 + rnd(18) * 4 + rnd(2); aica_reg[a] = rnd(256); WriteChannelReg(a >> 7, a & 0x7f, 1); break; }
		case 7: note(rnd(64), rnd(2)); break;
		case 8: { u32 c = rnd(64); reg(c, 8, rnd(200)); reg(c, 12, rnd(300)); break; }
		default: { u32 c = rnd(64), r = rnd(18) * 4; reg(c, r, r == 0x14 && rnd(2) ? rnd(65536) | 0x3c00 : rnd(65536)); break; }
		}
		if (rnd(50000) == 0) { sgc_Init(); }
		ram[rnd(sizeof ram)] = rnd(256);
		AICA_Sample();
	}
	state(false);
	printf("%016llx\n", (unsigned long long)sum);
	int at = fuzz ? 4 : 3;
	return argc > at && strtoull(argv[at], 0, 16) != sum;
}
