/* The in-game menu in bird-kiosk (docs/GAME_MENU.md): the kiosk's own lines, cut out by
 * test-kiosk-menu.py, with a real child as the game and another one as the menu. The
 * display and the event loop are pretended. */
#define _GNU_SOURCE
#undef NDEBUG
#include <assert.h>
#include <limits.h>
#include <stdint.h>
#include <stdlib.h>
#include <sys/mman.h>
#include <sys/prctl.h>
#include <sys/stat.h>

#define MENU_HOST
#include "game-menu.h"
#include "bird-pick.h"
#define MENU_LOOK_MS 100
#define MENU_LEAVING_MS 4
#define PSP_SLOTS 5
#define WL_EVENT_READABLE 1
#define WLR_ERROR 0
#define wlr_log(level, ...) ((void)0)

typedef struct { uint32_t encoder_id, crtc_id; } drmModeConnector, drmModeEncoder;
#define drmModeGetConnectorCurrent(fd, id) ((void)(fd), &(drmModeConnector){ .encoder_id = (id) })
#define drmModeGetEncoder(fd, id) ((void)(fd), &(drmModeEncoder){ .crtc_id = (id) })
#define drmModeFreeEncoder(e) ((void)(e))
#define drmModeFreeConnector(c) ((void)(c))

struct wl_event_source { int fd; };
struct wlr_output { void *backend; };
struct wlr_surface { void *resource; };
struct wlr_seat { struct { struct wlr_surface *focused_surface; } keyboard_state; };
struct pointer { int hidden, ready; };
struct kiosk {
	struct wlr_seat *seat;
	struct pointer *pointer;
	struct wlr_output *panel;
	void *loop;
	int width, height;
	const char *game, *game_kind;
	struct menu_host menu;
	pid_t menu_pid;
	bool menu_seen;
	bool menu_leaving;
	int menu_slot;
	struct bird_pick *pick;
	struct wl_event_source *menu_source, *menu_timer;
};

static pid_t game, client;
static bool planes = true, plane_open;
static int part_seen[4], timer = -1;
static struct wl_event_source source;
#define wl_resource_get_client(resource) (resource)
static void wl_client_get_credentials(void *c, pid_t *pid, uid_t *u, gid_t *g) { (void)c; (void)u; (void)g; *pid = client; }
static bool wlr_output_is_drm(struct wlr_output *o) { (void)o; return true; }
static uint32_t wlr_drm_connector_get_id(struct wlr_output *o) { (void)o; return 7; }
static int wlr_backend_get_drm_fd(void *b) { (void)b; return 0; }
static struct wl_event_source *wl_event_loop_add_fd(void *loop, int fd, int mask,
		int (*call)(int, uint32_t, void *), void *data) {
	(void)loop; (void)mask; (void)call; (void)data;
	source.fd = fd;
	return &source;
}
static void wl_event_source_remove(struct wl_event_source *s) { s->fd = -1; }
static void wl_event_source_timer_update(struct wl_event_source *s, int ms) { (void)s; timer = ms; }
static int bird_menu_plane_open(int fd, uint32_t crtc, int w, int h) {
	assert(!fd && crtc == 7 && w == 720 && h == 480);
	plane_open = planes;
	return planes ? memfd_create("panel", MFD_CLOEXEC) : -1;
}
static bool bird_menu_plane_show(int x, int y, int w, int h) {
	memcpy(part_seen, (int[4]){ x, y, w, h }, sizeof(part_seen));
	return plane_open;
}
static void bird_menu_plane_close(void) { plane_open = false; }

static void pointer_hide(struct pointer *p) { p->hidden++; }
static void pointer_ready(struct kiosk *k) {
	assert(!k->menu_pid);
	k->pointer->ready++;
}

#include "kiosk-menu.h"

static char state(pid_t pid) {
	char path[40], line[256], c = 0;
	snprintf(path, sizeof(path), "/proc/%d/stat", (int)pid);
	FILE *f = fopen(path, "r");
	if (f && fgets(line, sizeof(line), f))
		c = strrchr(line, ')')[2];
	if (f)
		fclose(f);
	return c;
}
static void becomes(pid_t pid, bool still) {
	for (int i = 0; i < 1000 && (state(pid) == 'T') != still; i++)
		usleep(1000);
	assert((state(pid) == 'T') == still);
}
static void new_game(void) {
	if (!(game = fork())) {
		prctl(PR_SET_PDEATHSIG, SIGKILL);
		for (;;)
			pause();
	}
	client = game;
}
static void say(const char *text) {
	unlink("heard");
	FILE *f = fopen("say", "w");
	assert(f && fputs(text, f) >= 0 && !fclose(f));
}
static void heard(char *text, size_t size, const char *want) {
	for (int i = 0; i < 2000; i++, usleep(1000)) {
		FILE *f = fopen("heard", "r");
		size_t n = f ? fread(text, 1, size - 1, f) : 0;
		text[n] = 0;
		if (f)
			fclose(f);
		if (strstr(text, want))
			return;
	}
	fprintf(stderr, "no \"%s\" in:\n%s", want, text);
	abort();
}

int main(void) {
	alarm(40);
	struct wlr_surface window = { NULL };
	struct wlr_seat seat = { { &window } };
	struct wlr_output panel = { NULL };
	struct pointer pointer = { 0 };
	struct kiosk k = { .seat = &seat, .pointer = &pointer, .panel = &panel, .width = 720, .height = 480,
		.game = "/storage/roms/psp/A Game.iso", .game_kind = "psp", .menu_slot = -1 };
	char text[8192], id[28];
	unsigned seen = 0;
	new_game();

	/* No window, no plane: the game never stays still. */
	seat.keyboard_state.focused_surface = NULL;
	game_menu_open(&k, false);
	assert(!k.menu_pid);
	seat.keyboard_state.focused_surface = &window;
	planes = false;
	game_menu_open(&k, false);
	assert(!k.menu_pid);
	becomes(game, false);
	planes = true;

	/* The emulator says where its states are and which place it is at. */
	struct bird_pick *emulator = bird_pick_open();
	strcpy(emulator->states, "100%_%d.ppst");
	emulator->slot = 1;
	__atomic_store_n(&emulator->ready, 1, __ATOMIC_RELEASE);
	FILE *f = fopen("100%_2.ppst", "w");
	fputs("state", f);
	fclose(f);

	say("show\t140\t40\t440\t400|right\tsave|pick\tload");
	game_menu_open(&k, true);
	assert(k.menu_pid == game && timer == 100);
	becomes(game, true);
	game_menu_open(&k, false);      /* a second tap changes nothing */
	assert(pointer.hidden == 1);         /* only by the tap that opened it */
	assert(!pointer.ready);
	heard(text, sizeof(text), "go\n");
	assert(strstr(text, "game\t/storage/roms/psp/A Game.iso\nguide\n"));
	assert(strstr(text, "paused\t"));
	assert(strstr(text, "row\tsave\tSAVE STATE\t2\tk<\tTHIS SLOT IS EMPTY\n"));
	assert(strstr(text, "row\tload\tLOAD STATE\t2\tk<x\tTHIS SLOT IS EMPTY\n"));
	assert(!strstr(text, "row\tfast"));      /* an emulator from before that row */
	game_menu_hear(k.menu.socket, 1, &k);
	assert(k.menu_seen && part_seen[0] == 140 && part_seen[3] == 400);
	game_menu_hear(k.menu.socket, 1, &k);
	heard(text, sizeof(text), "row\tload\tLOAD STATE\t3\tk<\tSAVED JUST NOW\n");
	becomes(game, true);
	assert(!bird_pick_new(emulator, &seen, id));
	game_menu_hear(k.menu.socket, 1, &k);
	becomes(game, false);
	assert(!k.menu_pid && !plane_open && bird_pick_new(emulator, &seen, id) && !strcmp(id, "load 2"));
	assert(pointer.ready == 1);
	assert(!bird_pick_new(emulator, &seen, id));

	/* A menu that ends without a word, and one that sends nonsense. */
	const char *const ends[] = { "end", "show\t0\t0\t9999\t10" };
	for (int i = 0; i < 2; i++) {
		say(ends[i]);
		emulator->fast = i ? BIRD_FAST_ON : BIRD_FAST_OFF;
		game_menu_open(&k, false);
		heard(text, sizeof(text), "go\n");
		const char *fast = strstr(text, i ? "row\tfast\tFAST FORWARD\tON\tk\tGAME SHORTCUT: MENU + R2\n"
			: "row\tfast\tFAST FORWARD\tOFF\tk\tGAME SHORTCUT: MENU + R2\n");
		assert(fast && fast > strstr(text, "row\tload") && fast < strstr(text, "row\treset"));
		game_menu_hear(k.menu.socket, 1, &k);
		becomes(game, false);
		assert(!k.menu_pid && !plane_open && !bird_pick_new(emulator, &seen, id));
		assert(pointer.ready == i + 2);
	}

	/* DraStic has its own menu, a port has none. */
	k.game_kind = "ds";
	say("pick\tsettings");
	emulator->fast = BIRD_FAST_UNSAID;
	game_menu_open(&k, false);
	heard(text, sizeof(text), "go\n");
	assert(strstr(text, "row\tsettings") && !strstr(text, "row\tsave"));
	assert(strstr(text, "row\tfast\tFAST FORWARD\t\tk\t"));
	game_menu_hear(k.menu.socket, 1, &k);
	assert(bird_pick_new(emulator, &seen, id) && !strcmp(id, "settings"));
	k.game_kind = "port";
	emulator->fast = 0;
	say("end");
	game_menu_open(&k, false);
	heard(text, sizeof(text), "go\n");
	assert(!strstr(text, "row\t"));
	game_menu_hear(k.menu.socket, 1, &k);
	becomes(game, false);

	/* Power off with the menu open: the game gets its signal and ends by itself. */
	say("wait");
	game_menu_open(&k, false);
	becomes(game, true);
	game_menu_look(&k);
	assert(k.menu_pid);
	kill(game, SIGTERM);
	game_menu_look(&k);
	int status;
	assert(!k.menu_pid && waitpid(game, &status, 0) == game && WTERMSIG(status) == SIGTERM);
	/* A game that is gone closes the menu too. */
	new_game();
	game_menu_open(&k, false);
	kill(game, SIGKILL);
	waitpid(game, &status, 0);
	game_menu_look(&k);
	assert(!k.menu_pid && !plane_open);
	puts("PASS the kiosk's in-game menu");
	return 0;
}
