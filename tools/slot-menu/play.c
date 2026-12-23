/* SPDX-License-Identifier: GPL-3.0-or-later
 * Plays an input script through the menu's own scene and rasteriser, without a device.
 * usage: play UI.PACK CARTS.PACK SCRIPT [-c] [-d draws.txt] [-v frames.bgrx] [-2] [-h N]
 *   -h N helpers draw along (at most 2)
 *   -c follow the original's input timing exactly   -2 two buffers in turn, as on the display
 * Prints the time and the pixels each frame took.
 */
#include <fcntl.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/mman.h>
#include <sys/stat.h>
#include <time.h>
#include <pthread.h>
#include <linux/futex.h>
#include <sys/syscall.h>
#include <unistd.h>
#define SLOT_WAKE(word) syscall(SYS_futex, word, FUTEX_WAKE_PRIVATE, 9, 0, 0, 0)
#define SLOT_SLEEP(word, value) syscall(SYS_futex, word, FUTEX_WAIT_PRIVATE, value, 0, 0, 0)
#include "../../launcher/slot-menu/slot-scene.h"

static const uint8_t *cards;
static struct tex faces[MAX_CARTS][3];
static const struct tex *face(void *ctx, int c, int kind) { (void)ctx; return &faces[c][kind]; }
static const uint8_t *load(const char *p, size_t *n)
{
	struct stat st;
	int fd = open(p, O_RDONLY);
	if (fd < 0 || fstat(fd, &st)) { perror(p); exit(1); }
	*n = (size_t)st.st_size;
	return mmap(0, *n, PROT_READ, MAP_PRIVATE | MAP_POPULATE, fd, 0);
}
static const char *const keys[] = { "up", "down", "left", "right", "a", "b", "x", "y", "l1", "r1", "l2", "r2", "start", "select", "menu", "power" };
#define PICS
static double ms(void) { struct timespec t; clock_gettime(CLOCK_MONOTONIC, &t); return (double)t.tv_sec * 1e3 + (double)t.tv_nsec / 1e6; }

static void describe(FILE *o, const struct scene *s)
{
	for (int i = 0; i < s->list.n; i++) {
		const struct draw *d = &s->list.d[i];
		if (d->op == OP_RECT) {
			fprintf(o, "R %g %g %g %g %06x %g\n", d->x, d->y, d->w, d->h, d->ink, d->alpha);
			continue;
		}
		fprintf(o, "%c ", d->op == OP_TURN ? 'U' : 'T');
		if (d->tex >= s->ui && d->tex < s->ui + P_COUNT)
			fprintf(o, "ui%d", (int)(d->tex - s->ui));
		else if (d->tex >= s->text && d->tex < s->text + 3)
			fprintf(o, "text%d", (int)(d->tex - s->text));
		else {
			int k = (int)(d->tex - &faces[0][0]);
			fprintf(o, "cart%d.%d", k / 3, k % 3);
		}
		fprintf(o, " %g %g %g %g %g %g\n", d->x, d->y, d->w, d->h, d->alpha, d->turn);
	}
}

static struct raster *shared;
static void *help(void *hand)
{
	uint32_t seen = 0;
	for (;;) {
		uint32_t now = __atomic_load_n(&shared->picture, __ATOMIC_ACQUIRE);
		if (now == seen) {
			syscall(SYS_futex, &shared->picture, FUTEX_WAIT_PRIVATE, seen, 0, 0, 0);
			continue;
		}
		seen = now;
		draw_rows(shared, &shared->w[(long)hand], now);
	}
	return 0;
}

int main(int argc, char **argv)
{
	static struct scene s;
	static struct raster r;
	static uint8_t buf[2][SW * SH * 4];
	size_t n, un;
	const uint8_t *ui;
	FILE *script, *draws = 0, *video = 0;
	long hand = 0;
	int two = 0, frame = 0;
	char line[128], a[32], b[32];
	double sum = 0, worst = 0;
	uint64_t px = 0;
	if (argc < 4) return 2;
	ui = load(argv[1], &un), cards = load(argv[2], &n), script = fopen(argv[3], "r");
	scene_init(&s);
	for (int i = 4; i < argc; i++) {
		if (!strcmp(argv[i], "-c")) s.compat = 1;
		if (!strcmp(argv[i], "-2")) two = 1;
		if (!strcmp(argv[i], "-h"))
			for (shared = &r, r.helpers = atoi(argv[++i]); hand < r.helpers;) {
				pthread_t t;
				pthread_create(&t, 0, help, (void *)++hand);
			}
		if (!strcmp(argv[i], "-d")) draws = fopen(argv[++i], "w");
		if (!strcmp(argv[i], "-v")) video = fopen(argv[++i], "w");
	}
	if (pack_open(&s, ui, un) || !script) { fprintf(stderr, "bad pack\n"); return 1; }
	{
		const struct cart_rec *c = (const void *)(cards + 16);
		int count = *(const int *)(cards + 4);
		for (int i = 0; i < count; i++)
			for (int k = 0; k < 3; k++) {
				uint32_t at = k == 0 ? c[i].face : k == 1 ? c[i].lid : c[i].guts;
				faces[i][k] = (struct tex){ .px = cards + at, .w = c[i].shell ? 312 : 360, .h = c[i].shell ? 337 : 212 };
				cart_core(&c[i], k, &faces[i][k]);
			}
		s.face = face;
		scene_carts(&s, c, count);
		for (int i = 0; i < count; i++) s.seat[i] = c[i].seat;
	}
	scene_status(&s, 1790784000, 100, 1);
	s.title = rack_title[s.at], s.title_at = 1;
	while (fgets(line, sizeof line, script)) {
		int got = sscanf(line, "%31s %31s", a, b);
		if (got < 1) continue;
		if (!strcmp(a, "down") || !strcmp(a, "up"))
			for (int k = 0; k < K_COUNT; k++)
				if (!strcmp(keys[k], b)) scene_key(&s, k, *a == 'd');
		if (!strcmp(a, "corefail")) scene_eject(&s, 1);
		if (!strcmp(a, "eject")) scene_eject(&s, 0);
		if (!strcmp(a, "mark")) printf("mark %s %d\n", b, frame + 1);
		if (strcmp(a, "wait")) continue;
		for (int k = atoi(b); k > 0; k--) {
			uint64_t now = (uint64_t)++frame * 1000 / 60, was = (uint64_t)(frame - 1) * 1000 / 60;
			uint8_t *o = buf[two && (frame & 1)];
			double t;
			scene_step(&s, now, (float)(now - was) / 1000);
			t = ms();
			scene_draw(&s);
			raster_frame(&r, &s.list, two && (frame & 1), o, SW * 4);
			t = ms() - t;
			sum += t, worst = t > worst ? t : worst, px += r.pixels;
			if (getenv("TIMES")) printf("%d %.3f %u\n", frame, t, r.pixels);
			if (draws) fprintf(draws, "F %d\n", frame), describe(draws, &s);
			if (video) fwrite(o, 1, SW * SH * 4, video);
		}
	}
	printf("frames %d mean %.3f ms worst %.3f ms pixels %.0f\n", frame, sum / frame, worst, (double)px / frame);
	return 0;
}
