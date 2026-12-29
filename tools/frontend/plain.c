/* SPDX-License-Identifier: GPL-2.0-or-later
 * The smallest menu that keeps the frontend contract (docs/FRONTENDS.md). It is in no build: it
 * shows that the contract can be kept without our launcher, and what a new one has to do. Rows are
 * bars, one shade a row. Lists from the card are not opened, because it reads no library.
 *
 *   plain                       the menu. Built with -DEARLY it starts before the card is there
 *   plain --rows ROOT LISTS     prints every page of the tree on the card under ROOT; LISTS is a
 *                               bit for each list (MENU_LIST_*) that has something in it
 */
#include <errno.h>
#include <fcntl.h>
#include <linux/fb.h>
#include <linux/input.h>
#include <poll.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/ioctl.h>
#include <sys/mman.h>
#include <unistd.h>

typedef unsigned char u8;
typedef unsigned int u32;
typedef unsigned long u64;
#include "../../launcher/menu.generated.h"
#include "../../launcher/bird-menu-tree.h"

#define PLACE "plain-place" /* its own file: another menu can't read ours */
/* /run/bird. Opened once, because the root moves away under the early menu and takes every path
 * with it. An open folder stays good. */
static int run = -1;

static const char *card = "";
static u32 lists;
static int card_known;
static u32 page, selected, count, muted;
static u8 row[MENU_ROWS_MAX];

static u64 string_length(const char *text) { return strlen(text); }
static int string_starts_with(const char *text, const char *prefix) { return !strncmp(text, prefix, strlen(prefix)); }
static void log_text(const char *text) { fputs(text, stderr); }
static u32 list_count(u32 list) { return lists >> list & 1U; }
static int list_known(u32 list) { (void)list; return card_known; }
static long read_small_file(const char *path, char *text, u64 size)
{
	char at[256];
	long got;
	int fd;
	text[0] = 0;
	snprintf(at, sizeof at, "%s%s", card, path);
	if ((fd = open(at, O_RDONLY | O_CLOEXEC)) < 0) return -errno;
	got = read(fd, text, size - 1);
	close(fd);
	text[got >= 0 ? got : 0] = 0;
	return got;
}

/* A file in /run/bird. A reader never sees half of it. */
static int publish(const char *name, const char *text)
{
	char temp[128];
	int fd, ok;
	snprintf(temp, sizeof temp, "%s.tmp", name);
	if ((fd = openat(run, temp, O_WRONLY | O_CREAT | O_TRUNC | O_CLOEXEC, 0600)) < 0) return 0;
	ok = write(fd, text, strlen(text)) == (long)strlen(text);
	return !close(fd) && ok && !renameat(run, temp, run, name);
}

static u32 *screen;
static u32 stride;
static void draw(void)
{
	for (u32 y = 0; y < 480; y++)
		for (u32 x = 0; x < 720; x++) {
			u32 r = (y - 40) / 32, shade = 0;
			if (y >= 40 && r < count && x >= 40 && x < 680 && (y - 40) % 32 < 28)
				shade = r == selected ? 0xffd040 : page || !(muted >> r & 1) ? 0x202020 + row[r] * 0x020101 : 0x101010;
			screen[y * stride + x] = shade;
		}
}

static void go(u32 to, u32 node)
{
	while (to && !menu_node_leads_somewhere(to)) node = to, to = menu_parent(to);
	page = to;
	count = menu_page_rows(page, row, &muted);
	selected = menu_row_for(page, row, count, node);
}

/* Leave: what to do next is the exit status. */
static void leave(int action)
{
	char text[32];
	snprintf(text, sizeof text, "%u %u\n", page, row[selected]);
	publish(PLACE, text);
#ifdef EARLY
	/* Nobody waits for this program yet, so the status goes into a file too. */
	snprintf(text, sizeof text, "%d\n", action);
	if (!publish("bird-launch-action", text)) return;
#endif
	exit(action);
}

static void press(int code)
{
	const struct menu_node *node = &menu_node[row[selected]];
	if (code == BTN_DPAD_DOWN) selected = (selected + 1) % count;
	if (code == BTN_DPAD_UP) selected = (selected + count - 1) % count;
	if (code == BTN_SOUTH && page) go(menu_parent(page), page); /* B */
	if (code == BTN_EAST) { /* A */
		if (node->kind == MENU_KIND_PAGE && menu_node_leads_somewhere(row[selected])) go(row[selected], 0);
		if (node->kind == MENU_KIND_OPEN || node->kind == MENU_KIND_POWER) {
			if (!card_known) return;
			if (node->target == ACTION_OPEN_APP) {
				char line[64];
				snprintf(line, sizeof line, "%s\n", node->app + 4);
				if (!publish("bird-launch-request", line)) return;
			}
			leave(node->target);
		}
	}
	draw();
}

static void print_rows(u32 at, int depth)
{
	u8 own[MENU_ROWS_MAX];
	u32 quiet, rows = menu_page_rows(at, own, &quiet);
	for (u32 i = 0; i < rows; i++) {
		const struct menu_node *node = &menu_node[own[i]];
		printf("%*s%s%s\n", depth * 2, "", node->label, quiet >> i & 1 ? " (quiet)" : "");
		if (node->kind == MENU_KIND_PAGE) print_rows(own[i], depth + 1);
	}
}

int main(int argc, char **argv)
{
	struct pollfd wait[2] = { { .events = POLLIN }, { .fd = -1, .events = POLLIN } };
	struct fb_fix_screeninfo fix;
	struct input_event event;
	int fb, from = 0, node = 0;
	FILE *place;
	if (argc == 4 && !strcmp(argv[1], "--rows")) {
		card = argv[2], lists = strtoul(argv[3], 0, 0), card_known = 1;
		menu_lock = read_menu_lock();
		read_menu_from_card();
		print_rows(0, 0);
		return 0;
	}
	if ((run = open("/run/bird", O_RDONLY | O_DIRECTORY | O_CLOEXEC)) < 0) return 1;
	if ((fb = open("/dev/fb0", O_RDWR | O_CLOEXEC)) < 0 || ioctl(fb, FBIOGET_FSCREENINFO, &fix)) return 1;
	screen = mmap(0, fix.smem_len, PROT_READ | PROT_WRITE, MAP_SHARED, fb, 0);
	if (screen == MAP_FAILED) return 1;
	stride = fix.line_length / 4;
#ifdef EARLY
	wait[1].fd = openat(run, "bird-storage-ready", O_RDONLY | O_NONBLOCK | O_CLOEXEC);
#else
	card_known = 1, lists = 1U << MENU_LIST_SYSTEMS;
	menu_lock = read_menu_lock();
		read_menu_from_card();
#endif
	if ((place = fdopen(openat(run, PLACE, O_RDONLY | O_CLOEXEC), "r"))) {
		if (fscanf(place, "%d %d", &from, &node) != 2 || from < 0 || node < 0 ||
		    from >= (int)menu_node_count || node >= (int)menu_node_count ||
		    menu_node[from].kind != MENU_KIND_PAGE) from = node = 0;
		fclose(place);
	}
	go((u32)from, (u32)node);
	draw();
	/* The picture may come first. The marker says that the buttons work too. */
	for (int i = 0; (wait[0].fd = open("/dev/input/event4", O_RDONLY | O_NONBLOCK | O_CLOEXEC)) < 0; i++) {
		if (i == 4000) return 1;
		usleep(5000);
	}
	if (!publish("bird-first-frame-ready", "plain\n")) return 1;
	for (;;) {
		if (poll(wait, 2, -1) < 0) {
			if (errno == EINTR) continue;
			return 1;
		}
		/* Everything from the card is read here. After the answer below /storage moves. */
		if (wait[1].fd >= 0 && wait[1].revents) {
			close(wait[1].fd), wait[1].fd = -1;
			card_known = 1, lists = 1U << MENU_LIST_SYSTEMS;
			menu_lock = read_menu_lock();
		read_menu_from_card();
			publish("bird-storage-anchor-ready", "ready\n");
			go(page, row[selected]);
			draw();
		}
		if (wait[0].revents & (POLLERR | POLLHUP)) return 1;
		while (read(wait[0].fd, &event, sizeof event) == sizeof event)
			if (event.type == EV_KEY && event.value == 1) press(event.code);
	}
}
