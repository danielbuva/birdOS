/* states core rom make T S folder: play T frames, save a state every S frames into folder.
 * states core rom load N M state log: run N frames, load the state, run M more, a line a frame.
 * DUMP=frame DUMPTO=file writes that picture. Never writes a save. */
#include <dlfcn.h>
#include <stdarg.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "libretro.h"
static int format = 0; static unsigned long long vh; static int frame; static int live;
static void say(enum retro_log_level l, const char* f, ...) { if (l < RETRO_LOG_WARN) return; va_list a; va_start(a, f); vfprintf(stderr, f, a); va_end(a); }
static bool env(unsigned c, void* d) {
	switch (c) {
	case RETRO_ENVIRONMENT_SET_PIXEL_FORMAT: format = *(int*) d; return true;
	case RETRO_ENVIRONMENT_GET_SYSTEM_DIRECTORY: *(const char**) d = getenv("BIOSDIR") ? getenv("BIOSDIR") : "/tmp/arq-states-empty"; return true;
	case RETRO_ENVIRONMENT_GET_SAVE_DIRECTORY: *(const char**) d = "/tmp/arq-states-empty"; return true;
	case RETRO_ENVIRONMENT_GET_LOG_INTERFACE: ((struct retro_log_callback*) d)->log = say; return true;
	case RETRO_ENVIRONMENT_SET_MESSAGE: fprintf(stderr, "MESSAGE %s\n", ((struct retro_message*) d)->msg); return true;
	case RETRO_ENVIRONMENT_GET_CAN_DUPE: *(bool*) d = true; return true;
	default: return false;
	}
}
static void video(const void* d, unsigned w, unsigned h, size_t pitch) {
	if (!d) return;
	int bpp = format == RETRO_PIXEL_FORMAT_XRGB8888 ? 4 : 2;
	vh = 1469598103934665603ULL;
	const char* dump = getenv("DUMP");
	FILE* out = dump && live && frame == atoi(dump) ? fopen(getenv("DUMPTO"), "wb") : NULL;
	if (out) fprintf(out, "P6 %u %u 255\n", w, h);
	for (unsigned y = 0; y < h; ++y) {
		const unsigned char* p = (const unsigned char*) d + y * pitch;
		for (unsigned x = 0; x < w; ++x) {
			unsigned v;
			if (bpp == 4) { unsigned u; memcpy(&u, p + 4 * x, 4); v = ((u >> 19 & 31) << 10) | ((u >> 11 & 31) << 5) | (u >> 3 & 31); }
			else { unsigned short u; memcpy(&u, p + 2 * x, 2); v = format == RETRO_PIXEL_FORMAT_RGB565 ? ((u >> 11) << 10) | ((u >> 6 & 31) << 5) | (u & 31) : u & 0x7FFF; }
			if (out) { fputc((v >> 10) << 3, out); fputc((v >> 5 & 31) << 3, out); fputc((v & 31) << 3, out); }
			vh = (vh ^ v) * 1099511628211ULL;
		}
	}
	if (out) fclose(out);
}
static unsigned long long sum, samples;   /* mean absolute value of the sound, for LOUD */
static size_t audios(const int16_t* d, size_t n) { if (live) for (size_t i = 0; i < 2 * n; ++i, ++samples) sum += abs(d[i]); return n; }
static void audio1(int16_t l, int16_t r) { int16_t s[2] = { l, r }; audios(s, 1); }
static void poll_(void) {}
static int16_t input(unsigned port, unsigned device, unsigned index, unsigned id) {
	(void) index;
	if (port || device != RETRO_DEVICE_JOYPAD) return 0;
	int f = frame < 0 ? 0 : frame;
	unsigned held = 0;
	if (f % 90 < 6) held |= 1 << (f / 90 % 3 ? RETRO_DEVICE_ID_JOYPAD_A : RETRO_DEVICE_ID_JOYPAD_START);
	if (f > 2400) {
		held |= 1 << ((f / 240) % 4 == 3 ? RETRO_DEVICE_ID_JOYPAD_LEFT : RETRO_DEVICE_ID_JOYPAD_RIGHT);
		if ((f / 35) % 3) held |= 1 << RETRO_DEVICE_ID_JOYPAD_A;
		if ((f / 130) % 5 == 4) held |= 1 << RETRO_DEVICE_ID_JOYPAD_B;
	}
	if (id == RETRO_DEVICE_ID_JOYPAD_MASK) return held;
	return (held >> id) & 1;
}
#define SYM(n) __typeof__(&n) n##_ = (__typeof__(&n)) dlsym(core, #n)
int main(int argc, char** argv) {
	if (argc < 7) return 2;
	void* core = dlopen(argv[1], RTLD_NOW | RTLD_LOCAL);
	if (!core) { puts(dlerror()); return 2; }
	SYM(retro_set_environment); SYM(retro_set_video_refresh); SYM(retro_set_audio_sample); SYM(retro_set_audio_sample_batch); SYM(retro_set_input_poll); SYM(retro_set_input_state);
	SYM(retro_init); SYM(retro_load_game); SYM(retro_run); SYM(retro_serialize_size); SYM(retro_serialize); SYM(retro_unserialize); SYM(retro_get_memory_data); SYM(retro_get_memory_size);
	retro_set_environment_(env); retro_set_video_refresh_(video); retro_set_audio_sample_(audio1); retro_set_audio_sample_batch_(audios); retro_set_input_poll_(poll_); retro_set_input_state_(input);
	retro_init_();
	static unsigned char rom[1 << 25]; FILE* f = fopen(argv[2], "rb"); size_t n = fread(rom, 1, sizeof(rom), f); fclose(f);
	struct retro_game_info game = { argv[2], rom, n, NULL };
	if (!retro_load_game_(&game)) { puts("no load"); return 2; }
	if (!strcmp(argv[3], "make")) {
		int T = atoi(argv[4]), S = atoi(argv[5]);
		size_t s = retro_serialize_size_(); void* d = malloc(s);
		for (frame = 0; frame < T; ++frame) {
			retro_run_();
			if ((frame + 1) % S == 0) {
				char to[1024]; snprintf(to, sizeof(to), "%s/%06d.state", argv[6], frame + 1);
				if (retro_serialize_(d, s)) { f = fopen(to, "wb"); fwrite(d, 1, s, f); fclose(f); }
			}
		}
		return 0;
	}
	if (argc < 8) return 2;
	int load = !strcmp(argv[3], "load"), N = atoi(argv[4]), M = atoi(argv[5]);
	frame = -1000;
	unsigned char* sram = retro_get_memory_data_(RETRO_MEMORY_SAVE_RAM);
	if (!load) {
		for (int i = 0; i < N; ++i) { frame = i - N; retro_run_(); }
		size_t s = retro_serialize_size_(); void* d = malloc(s);
		if (!retro_serialize_(d, s)) { puts("no serialize"); return 1; }
		f = fopen(argv[6], "wb"); fwrite(d, 1, s, f); fclose(f);
	} else {
		for (int i = 0; i < N; ++i) { if (getenv("NOLOAD")) frame = i; retro_run_(); }   /* NOLOAD: play there instead, as make did */
		static unsigned char d[1 << 22]; f = fopen(argv[6], "rb"); size_t s = fread(d, 1, sizeof(d), f); fclose(f);
		if (sram) sram[100] = 0x5A;
		if (!getenv("NOLOAD") && !retro_unserialize_(d, s)) { puts("refused"); return 1; }
		if (sram && sram[100] != 0x5A) puts("SAVE CHANGED");
	}
	f = fopen(argv[7], "w"); live = 1;
	for (frame = 0; frame < M; ++frame) { retro_run_(); fprintf(f, "%016llx\n", vh); }
	fclose(f);
	printf("LOUD %llu\n", samples ? sum / samples : 0);
	return 0;
}
