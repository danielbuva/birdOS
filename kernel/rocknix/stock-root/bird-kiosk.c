// SPDX-License-Identifier: GPL-2.0-or-later
// birdOS kiosk compositor for the fixed RG34XX-SP panel.
//
// Replaces Sway for providers that need a Wayland (or X11) display server:
// standalone emulators, MPV, PortMaster and native ports. It shows exactly one
// fullscreen application on DSI-1, forwards keyboards, starts Xwayland only
// when an X11 client connects, and draws Bird's volume/brightness message
// itself. There is no configuration file, IPC protocol, bar, cursor, or
// window management. RetroArch does not use this: it drives KMS directly.
//
// Readiness: the compositor creates READY_PATH only after the DRM output is
// committed and the Wayland socket is listening. The content runner removes
// it before start and waits for it. An owner can instead pass a listening
// socket in BIRD_KIOSK_LISTEN and start its Wayland client at the same time:
// the kernel queues the connection until the display runs.
//
// OSD: one datagram "<Label> <percent>" on the abstract unix socket
// "@bird-kiosk-osd" shows a bar and label for OSD_TIMEOUT_MS. "NEXT <title>"
// and "STAY <title>" show that line alone (docs/GAME_SWITCH.md), "SAY <text>"
// the text alone (docs/DPAD_STICK.md). "MENU" and
// "GUIDE" stop the game and open the in-game menu over it (docs/GAME_MENU.md).
//
// Structure follows wlroots' tinywl example (CC0).

#define _GNU_SOURCE
#define WLR_USE_UNSTABLE 1

#include <errno.h>
#include <fcntl.h>
#include <limits.h>
#include <linux/input-event-codes.h>
#include <signal.h>
#include <stddef.h>
#include <stdbool.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/prctl.h>
#include <sys/socket.h>
#include <sys/stat.h>
#include <sys/un.h>
#include <time.h>
#include <unistd.h>
#include <wayland-server-core.h>
#include <wlr/backend.h>
#include <wlr/backend/multi.h>
#include <wlr/render/allocator.h>
#include <wlr/render/wlr_renderer.h>
#include <wlr/types/wlr_compositor.h>
#include <wlr/types/wlr_data_device.h>
#include <wlr/types/wlr_input_device.h>
#include <wlr/types/wlr_keyboard.h>
#include <wlr/types/wlr_output.h>
#include <wlr/types/wlr_output_layout.h>
#include <wlr/types/wlr_scene.h>
#include <wlr/types/wlr_seat.h>
#include <wlr/types/wlr_subcompositor.h>
#include <wlr/types/wlr_presentation_time.h>
#include <wlr/types/wlr_viewporter.h>
#include <wlr/types/wlr_xdg_shell.h>
#include <wlr/util/log.h>
#include <wlr/xwayland.h>
#include <xkbcommon/xkbcommon.h>

#define MENU_HOST
#include "game-menu.h"
#include "bird-menu-plane.h"
#include "bird-level-draw.h"
#include "bird-pick.h"
#include "bird-kiosk-keys.h"
#include "bird-kiosk-pace.h"

#define PANEL_OUTPUT "DSI-1"
#define WAYLAND_SOCKET "wayland-1"
#define READY_PATH "/run/bird/kiosk-ready"
#define OSD_SOCKET_NAME "bird-kiosk-osd"
#define OSD_TIMEOUT_MS 1200
#define KEYBOARDS_MS 1000
#define MENU_LOOK_MS 100
#define MENU_LEAVING_MS 4 /* another game was asked for: its end is coming */
#define MENU_FIRST "/run/bird/menu-first"
#define LEFT_FRAME_MS 16
#define PSP_SLOTS 5

#define OSD_SCALE 3
#define OSD_GLYPH_W 5
#define OSD_GLYPH_H 7
#define OSD_PAD 12

struct kiosk {
	struct wl_display *display;
	struct wl_event_loop *loop;
	struct wlr_backend *backend;
	struct wlr_session *session;
	struct wlr_renderer *renderer;
	struct wlr_allocator *allocator;
	struct wlr_compositor *compositor;
	struct wlr_scene *scene;
	struct wlr_scene_output_layout *scene_layout;
	struct wlr_output_layout *output_layout;
	struct wlr_scene_tree *app_layer;
	struct wlr_scene_tree *osd_layer;
	struct wlr_xdg_shell *xdg_shell;
	struct wlr_xwayland *xwayland;
	struct wlr_seat *seat;
	struct wlr_output *panel;
	int width;
	int height;
	int commit_lead_ms;
	bool ready_published;
	const char *panel_name;
	const char *ready_path;

	struct wl_list keyboards;

	struct wl_listener new_output;
	struct wl_listener new_input;
	struct wl_listener new_toplevel;
	struct wl_listener new_popup;
	struct wl_listener xwayland_ready;
	struct wl_listener new_xwayland_surface;

	struct wl_event_source *keyboards_timer;
	bool window;	/* one has opened */
	struct wl_event_source *osd_source;
	struct wl_event_source *osd_timer;
	int osd_fd;

	/* The in-game menu, for a game that bird-run names in BIRD_GAME. */
	const char *game;
	const char *game_kind;	/* psp, ds or port */
	struct menu_host menu;
	pid_t menu_pid;		/* the game that stands still, or 0: no menu */
	bool menu_seen;
	bool menu_leaving;
	int menu_slot;		/* of a PSP game, -1 before the first menu */
	struct bird_pick *pick;
	struct wl_event_source *menu_source;
	struct wl_event_source *menu_timer;

	/* The menu first: what the panel showed before our first picture. */
	drmModeCrtc *before;
	enum { SHOWN, LEAVING, LEFT } left;
	unsigned frames;	/* the game drew since */
	struct sockaddr_un asked;	/* who waits for the panel */
	socklen_t asked_length;
	struct wl_event_source *left_timer;
};

struct kiosk_output {
	struct kiosk *kiosk;
	struct wlr_output *output;
	struct wl_listener frame;
	struct wl_listener present;
	struct wl_listener request_state;
	struct wl_listener destroy;
	struct wl_event_source *deadline_timer;
	int64_t last_present_ns;
	int64_t refresh_ns;
	struct kiosk_pace pace;
};

struct kiosk_keyboard {
	struct wl_list link;
	struct kiosk *kiosk;
	struct wlr_keyboard *keyboard;
	struct wl_listener modifiers;
	struct wl_listener key;
	struct wl_listener destroy;
};

struct kiosk_toplevel {
	struct kiosk *kiosk;
	struct wlr_xdg_toplevel *toplevel;
	struct wlr_scene_tree *tree;
	struct wl_listener map;
	struct wl_listener commit;
	struct wl_listener request_fullscreen;
	struct wl_listener destroy;
};

struct kiosk_popup {
	struct wlr_xdg_popup *popup;
	struct wl_listener commit;
	struct wl_listener destroy;
};

struct kiosk_xsurface {
	struct kiosk *kiosk;
	struct wlr_xwayland_surface *xsurface;
	struct wlr_scene_tree *tree;
	struct wl_listener associate;
	struct wl_listener dissociate;
	struct wl_listener map;
	struct wl_listener unmap;
	struct wl_listener request_configure;
	struct wl_listener request_fullscreen;
	struct wl_listener destroy;
	bool mapped_listeners;
};

/* From libinput.h, wlr/backend/libinput.h and wlr/backend/drm.h, which this file's own sysroot lacks. */
struct libinput_device;
bool wlr_output_is_drm(struct wlr_output *output);
uint32_t wlr_drm_connector_get_id(struct wlr_output *output);
struct wlr_backend *wlr_libinput_backend_create(struct wlr_session *session);
bool wlr_input_device_is_libinput(struct wlr_input_device *device);
struct libinput_device *wlr_libinput_get_device_handle(struct wlr_input_device *device);
int libinput_device_keyboard_has_key(struct libinput_device *device, uint32_t code);

/* Finding and opening the keyboards costs time that every program would wait
 * for before its first picture. Pads don't come this way, programs read them
 * from the kernel. So keyboards start once the first window is on the panel,
 * or a second after the panel for a program that wants one before that. */
static int keyboards_start(void *data) {
	struct kiosk *kiosk = data;
	if (!kiosk->keyboards_timer)
		return 0;
	wl_event_source_remove(kiosk->keyboards_timer);
	kiosk->keyboards_timer = NULL;
	struct wlr_backend *input = wlr_libinput_backend_create(kiosk->session);
	if (!input || !wlr_multi_backend_add(kiosk->backend, input) ||
			!wlr_backend_start(input))
		wlr_log(WLR_ERROR, "bird-kiosk: no keyboards");
	return 0;
}

static void game_menu_close(struct kiosk *kiosk, const char *picked);
static uint32_t panel_crtc(struct wlr_output *panel, int fd);

static void focus_surface(struct kiosk *kiosk, struct wlr_surface *surface) {
	kiosk->window = true;
	struct wlr_keyboard *keyboard = wlr_seat_get_keyboard(kiosk->seat);
	if (keyboard)
		wlr_seat_keyboard_notify_enter(kiosk->seat, surface,
			keyboard->keycodes, keyboard->num_keycodes,
			&keyboard->modifiers);
	else
		wlr_seat_keyboard_notify_enter(kiosk->seat, surface, NULL, 0, NULL);
}

static void publish_ready(struct kiosk *kiosk) {
	if (kiosk->ready_published || !kiosk->panel)
		return;
	char temporary[256];
	snprintf(temporary, sizeof(temporary), "%s.tmp", kiosk->ready_path);
	int fd = open(temporary, O_WRONLY | O_CREAT | O_TRUNC | O_CLOEXEC, 0644);
	if (fd < 0)
		return;
	(void)!write(fd, "ready\n", 6);
	close(fd);
	if (rename(temporary, kiosk->ready_path) == 0)
		kiosk->ready_published = true;
}

/* ---- the menu first (docs/RETURN_PATH.md) ----------------------------- */

static void left_answer(struct kiosk *kiosk) {
	char text[PATH_MAX + 64];
	int length = snprintf(text, sizeof(text), "left %d %u %s\n", (int)getpid(),
		kiosk->frames, kiosk->game);
	if (length < (int)sizeof(text))
		(void)sendto(kiosk->osd_fd, text, (size_t)length, MSG_DONTWAIT,
			(const struct sockaddr *)&kiosk->asked, kiosk->asked_length);
}

/* The menu's picture back on the panel, and the panel back to the kernel. While
 * a picture of ours is still on its way out the kernel refuses, so the frame
 * event that ends it calls this again, or at the latest the timer. */
static void leave_panel(struct kiosk *kiosk) {
	if (wlr_output_is_drm(kiosk->panel)) {
		int fd = wlr_backend_get_drm_fd(kiosk->panel->backend);
		drmModeCrtc *before = kiosk->before;
		uint32_t connector = wlr_drm_connector_get_id(kiosk->panel);
		int result = before->x || before->y ? -EINVAL :
			drmModePageFlip(fd, before->crtc_id, before->buffer_id, 0, NULL);
		if (result == -EBUSY) {
			wl_event_source_timer_update(kiosk->left_timer, LEFT_FRAME_MS);
			return;
		}
		/* Another pixel format can't be flipped to. This waits for a refresh. */
		if (result && drmModeSetCrtc(fd, before->crtc_id, before->buffer_id,
				before->x, before->y, &connector, 1, &before->mode)) {
			wlr_log(WLR_ERROR, "bird-kiosk: no way back to the menu's picture");
			kiosk->left = SHOWN;
			wlr_output_schedule_frame(kiosk->panel);
			return;
		}
		drmDropMaster(fd);
	}
	/* Whoever asked ends us. Our owner goes back to the menu now. */
	prctl(PR_SET_PDEATHSIG, 0);
	kiosk->left = LEFT;
	kiosk->frames = 0;
	left_answer(kiosk);
	wl_event_source_timer_update(kiosk->left_timer, 1);
}

/* The game goes on being told that its pictures were shown. It would wait for
 * that in its next one instead of saving. */
static int left_frame(void *data) {
	struct kiosk *kiosk = data;
	struct wlr_scene_output *scene_output = kiosk->panel ?
		wlr_scene_get_scene_output(kiosk->scene, kiosk->panel) : NULL;
	struct timespec now;
	if (kiosk->left == LEAVING && kiosk->panel)
		leave_panel(kiosk);
	if (kiosk->left != LEFT || !scene_output)
		return 0;
	clock_gettime(CLOCK_MONOTONIC, &now);
	wlr_scene_output_send_frame_done(scene_output, &now);
	wl_event_source_timer_update(kiosk->left_timer, LEFT_FRAME_MS);
	return 0;
}

/* "LEAVE": asked again later, it says how many pictures the game has drawn since. */
static void leave(struct kiosk *kiosk, const struct sockaddr_un *from, socklen_t length) {
	if (!kiosk->game || !kiosk->panel || length <= sizeof(sa_family_t) ||
			(strcmp(kiosk->game_kind, "port") && strcmp(kiosk->game_kind, "psp")) ||
			(wlr_output_is_drm(kiosk->panel) &&
			(!kiosk->before || !kiosk->before->buffer_id)))
		return;
	kiosk->asked = *from;
	kiosk->asked_length = length;
	if (kiosk->left == LEFT) {
		left_answer(kiosk);
		return;
	}
	game_menu_close(kiosk, "");
	kiosk->left = LEAVING;
	leave_panel(kiosk);
}

/* ---- output ---------------------------------------------------------- */

/* Commit what changed. False when nothing did, so no flip will follow. */
static bool output_commit(struct kiosk_output *output,
		struct wlr_scene_output *scene_output) {
	uint32_t before = output->output->commit_seq;
	wlr_scene_output_commit(scene_output, NULL);
	return output->output->commit_seq != before;
}

/* The deadline for the coming refresh (bird-kiosk-pace.h). A picture that
 * misses it is committed as soon as it arrives. */
static int output_deadline(void *data) {
	struct kiosk_output *output = data;
	struct wlr_scene_output *scene_output =
		wlr_scene_get_scene_output(output->kiosk->scene, output->output);
	if (output->kiosk->left)
		return 0;
	if (output->pace.waits) {
		output->output->frame_pending = false;
		output->pace.target_ns = output->last_present_ns + output->refresh_ns;
		if (scene_output)
			wlr_scene_output_commit(scene_output, NULL);
	} else if (scene_output) {
		kiosk_pace_note(&output->pace,
			wlr_scene_output_needs_frame(scene_output));
	}
	return 0;
}

/* The flip that ended tells clients to draw. A buffer drawn before the
 * deadline is shown one refresh sooner than when the kiosk commits here. */
static void output_frame(struct wl_listener *listener, void *data) {
	(void)data;
	struct kiosk_output *output = wl_container_of(listener, output, frame);
	struct wlr_scene_output *scene_output =
		wlr_scene_get_scene_output(output->kiosk->scene, output->output);
	if (output->kiosk->left == LEAVING)
		leave_panel(output->kiosk);
	if (output->kiosk->left || !scene_output)
		return;
	struct timespec now;
	clock_gettime(CLOCK_MONOTONIC, &now);
	int delay = output->deadline_timer ? kiosk_commit_delay_ms(
		kiosk_pace_ns(&now), output->last_present_ns, output->refresh_ns,
		output->kiosk->commit_lead_ms) : 0;
	if (delay > 0 && output->pace.waits) {
		/* Client commits meanwhile join this frame, not an idle one. */
		output->output->frame_pending = true;
	} else if (output_commit(output, scene_output) && delay > 0 &&
			kiosk_pace_start(&output->pace)) {
		wl_event_source_timer_update(output->deadline_timer, 0);
		return;
	}
	if (delay > 0)
		wl_event_source_timer_update(output->deadline_timer, delay);
	wlr_scene_output_send_frame_done(scene_output, &now);
}

static void output_present(struct wl_listener *listener, void *data) {
	struct kiosk_output *output = wl_container_of(listener, output, present);
	const struct wlr_output_event_present *event = data;
	if (!event->presented)
		return;
	output->last_present_ns = kiosk_pace_ns(&event->when);
	if (event->refresh > 0)
		output->refresh_ns = event->refresh;
	else if (output->output->refresh > 0)
		output->refresh_ns = 1000000000000LL / output->output->refresh;
	else
		output->refresh_ns = 0;
	kiosk_pace_shown(&output->pace, output->last_present_ns,
		output->refresh_ns);
	if (output->kiosk->window && output->kiosk->keyboards_timer)
		wl_event_source_timer_update(output->kiosk->keyboards_timer, 1);
}

static void output_request_state(struct wl_listener *listener, void *data) {
	struct kiosk_output *output =
		wl_container_of(listener, output, request_state);
	const struct wlr_output_event_request_state *event = data;
	if (!output->kiosk->left)
		wlr_output_commit_state(output->output, event->state);
}

static void output_destroy(struct wl_listener *listener, void *data) {
	(void)data;
	struct kiosk_output *output = wl_container_of(listener, output, destroy);
	if (output->kiosk->panel == output->output)
		output->kiosk->panel = NULL;
	if (output->deadline_timer)
		wl_event_source_remove(output->deadline_timer);
	wl_list_remove(&output->frame.link);
	wl_list_remove(&output->present.link);
	wl_list_remove(&output->request_state.link);
	wl_list_remove(&output->destroy.link);
	free(output);
}

static void new_output(struct wl_listener *listener, void *data) {
	struct kiosk *kiosk = wl_container_of(listener, kiosk, new_output);
	struct wlr_output *wlr_output = data;

	/* Fixed device: only the internal panel is a content display. */
	if (strcmp(wlr_output->name, kiosk->panel_name) != 0 || kiosk->panel)
		return;

	if (kiosk->game && wlr_output_is_drm(wlr_output) && access(MENU_FIRST, F_OK) == 0) {
		int fd = wlr_backend_get_drm_fd(wlr_output->backend);
		kiosk->before = drmModeGetCrtc(fd, panel_crtc(wlr_output, fd));
	}
	wlr_output_init_render(wlr_output, kiosk->allocator, kiosk->renderer);
	struct wlr_output_state state;
	wlr_output_state_init(&state);
	wlr_output_state_set_enabled(&state, true);
	struct wlr_output_mode *mode = wlr_output_preferred_mode(wlr_output);
	if (mode)
		wlr_output_state_set_mode(&state, mode);
	bool committed = wlr_output_commit_state(wlr_output, &state);
	wlr_output_state_finish(&state);
	if (!committed) {
		wlr_log(WLR_ERROR, "bird-kiosk: cannot enable %s", wlr_output->name);
		return;
	}

	struct kiosk_output *output = calloc(1, sizeof(*output));
	if (!output)
		return;
	output->kiosk = kiosk;
	output->output = wlr_output;
	output->pace.needed = KIOSK_PACE_FIRST;
	output->frame.notify = output_frame;
	wl_signal_add(&wlr_output->events.frame, &output->frame);
	output->present.notify = output_present;
	wl_signal_add(&wlr_output->events.present, &output->present);
	output->deadline_timer = wl_event_loop_add_timer(kiosk->loop,
		output_deadline, output);
	output->request_state.notify = output_request_state;
	wl_signal_add(&wlr_output->events.request_state, &output->request_state);
	output->destroy.notify = output_destroy;
	wl_signal_add(&wlr_output->events.destroy, &output->destroy);

	struct wlr_output_layout_output *layout_output =
		wlr_output_layout_add_auto(kiosk->output_layout, wlr_output);
	struct wlr_scene_output *scene_output =
		wlr_scene_output_create(kiosk->scene, wlr_output);
	wlr_scene_output_layout_add_output(kiosk->scene_layout, layout_output,
		scene_output);
	kiosk->panel = wlr_output;
	kiosk->width = wlr_output->width;
	kiosk->height = wlr_output->height;
}

/* ---- keyboards ------------------------------------------------------- */

static void keyboard_modifiers(struct wl_listener *listener, void *data) {
	(void)data;
	struct kiosk_keyboard *keyboard =
		wl_container_of(listener, keyboard, modifiers);
	wlr_seat_set_keyboard(keyboard->kiosk->seat, keyboard->keyboard);
	wlr_seat_keyboard_notify_modifiers(keyboard->kiosk->seat,
		&keyboard->keyboard->modifiers);
}

static void keyboard_key(struct wl_listener *listener, void *data) {
	struct kiosk_keyboard *keyboard = wl_container_of(listener, keyboard, key);
	struct wlr_keyboard_key_event *event = data;
	wlr_seat_set_keyboard(keyboard->kiosk->seat, keyboard->keyboard);
	wlr_seat_keyboard_notify_key(keyboard->kiosk->seat, event->time_msec,
		event->keycode, event->state);
}

static void keyboard_destroy(struct wl_listener *listener, void *data) {
	(void)data;
	struct kiosk_keyboard *keyboard =
		wl_container_of(listener, keyboard, destroy);
	wl_list_remove(&keyboard->modifiers.link);
	wl_list_remove(&keyboard->key.link);
	wl_list_remove(&keyboard->destroy.link);
	wl_list_remove(&keyboard->link);
	free(keyboard);
}

static struct xkb_keymap *keymaps[2];	/* the few keys, all of them */

static struct xkb_keymap *keymap_get(bool all) {
	if (keymaps[all])
		return keymaps[all];
	struct xkb_context *context = xkb_context_new(XKB_CONTEXT_NO_FLAGS);
	if (context)
		keymaps[all] = all ?
			xkb_keymap_new_from_names(context, NULL,
				XKB_KEYMAP_COMPILE_NO_FLAGS) :
			xkb_keymap_new_from_string(context, few_keys,
				XKB_KEYMAP_FORMAT_TEXT_V1, XKB_KEYMAP_COMPILE_NO_FLAGS);
	xkb_context_unref(context);
	return keymaps[all];
}

/* Does the keyboard have a key that the short keymap leaves out? */
static bool needs_all(struct wlr_input_device *device) {
	struct xkb_keymap *few = keymap_get(false);
	if (!few || !wlr_input_device_is_libinput(device))
		return true;
	struct libinput_device *keys = wlr_libinput_get_device_handle(device);
	/* An X keycode is the kernel's plus 8, up to 255. */
	for (uint32_t key = KEY_ESC; key + 8 <= 255; key++)
		if (libinput_device_keyboard_has_key(keys, key) == 1 &&
				!xkb_keymap_key_get_name(few, key + 8))
			return true;
	return false;
}

static void new_input(struct wl_listener *listener, void *data) {
	struct kiosk *kiosk = wl_container_of(listener, kiosk, new_input);
	struct wlr_input_device *device = data;
	if (device->type != WLR_INPUT_DEVICE_KEYBOARD)
		return;

	struct kiosk_keyboard *keyboard = calloc(1, sizeof(*keyboard));
	if (!keyboard)
		return;
	keyboard->kiosk = kiosk;
	keyboard->keyboard = wlr_keyboard_from_input_device(device);

	struct xkb_keymap *keymap = keymap_get(needs_all(device));
	if (keymap)
		wlr_keyboard_set_keymap(keyboard->keyboard, keymap);
	wlr_keyboard_set_repeat_info(keyboard->keyboard, 25, 600);

	keyboard->modifiers.notify = keyboard_modifiers;
	wl_signal_add(&keyboard->keyboard->events.modifiers, &keyboard->modifiers);
	keyboard->key.notify = keyboard_key;
	wl_signal_add(&keyboard->keyboard->events.key, &keyboard->key);
	keyboard->destroy.notify = keyboard_destroy;
	wl_signal_add(&device->events.destroy, &keyboard->destroy);

	wlr_seat_set_keyboard(kiosk->seat, keyboard->keyboard);
	wl_list_insert(&kiosk->keyboards, &keyboard->link);
	wlr_seat_set_capabilities(kiosk->seat, WL_SEAT_CAPABILITY_KEYBOARD);
}

/* ---- xdg-shell ------------------------------------------------------- */

static void toplevel_map(struct wl_listener *listener, void *data) {
	(void)data;
	struct kiosk_toplevel *view = wl_container_of(listener, view, map);
	wlr_scene_node_raise_to_top(&view->tree->node);
	focus_surface(view->kiosk, view->toplevel->base->surface);
	wlr_xdg_toplevel_set_activated(view->toplevel, true);
}

static void toplevel_commit(struct wl_listener *listener, void *data) {
	(void)data;
	struct kiosk_toplevel *view = wl_container_of(listener, view, commit);
	view->kiosk->frames++;
	if (!view->toplevel->base->initial_commit)
		return;
	wlr_xdg_toplevel_set_fullscreen(view->toplevel, true);
	wlr_xdg_toplevel_set_size(view->toplevel, view->kiosk->width,
		view->kiosk->height);
}

static void toplevel_request_fullscreen(struct wl_listener *listener,
		void *data) {
	(void)data;
	struct kiosk_toplevel *view =
		wl_container_of(listener, view, request_fullscreen);
	/* Everything stays fullscreen; just acknowledge the request. */
	if (view->toplevel->base->initialized)
		wlr_xdg_surface_schedule_configure(view->toplevel->base);
}

static void toplevel_destroy(struct wl_listener *listener, void *data) {
	(void)data;
	struct kiosk_toplevel *view = wl_container_of(listener, view, destroy);
	wl_list_remove(&view->map.link);
	wl_list_remove(&view->commit.link);
	wl_list_remove(&view->request_fullscreen.link);
	wl_list_remove(&view->destroy.link);
	free(view);
}

static void new_toplevel(struct wl_listener *listener, void *data) {
	struct kiosk *kiosk = wl_container_of(listener, kiosk, new_toplevel);
	struct wlr_xdg_toplevel *toplevel = data;
	struct kiosk_toplevel *view = calloc(1, sizeof(*view));
	if (!view)
		return;
	view->kiosk = kiosk;
	view->toplevel = toplevel;
	view->tree = wlr_scene_xdg_surface_create(kiosk->app_layer,
		toplevel->base);
	toplevel->base->data = view->tree;

	view->map.notify = toplevel_map;
	wl_signal_add(&toplevel->base->surface->events.map, &view->map);
	view->commit.notify = toplevel_commit;
	wl_signal_add(&toplevel->base->surface->events.commit, &view->commit);
	view->request_fullscreen.notify = toplevel_request_fullscreen;
	wl_signal_add(&toplevel->events.request_fullscreen,
		&view->request_fullscreen);
	view->destroy.notify = toplevel_destroy;
	wl_signal_add(&toplevel->events.destroy, &view->destroy);
}

static void popup_commit(struct wl_listener *listener, void *data) {
	(void)data;
	struct kiosk_popup *popup = wl_container_of(listener, popup, commit);
	if (popup->popup->base->initial_commit)
		wlr_xdg_surface_schedule_configure(popup->popup->base);
}

static void popup_destroy(struct wl_listener *listener, void *data) {
	(void)data;
	struct kiosk_popup *popup = wl_container_of(listener, popup, destroy);
	wl_list_remove(&popup->commit.link);
	wl_list_remove(&popup->destroy.link);
	free(popup);
}

static void new_popup(struct wl_listener *listener, void *data) {
	(void)listener;
	struct wlr_xdg_popup *xdg_popup = data;
	struct wlr_xdg_surface *parent =
		wlr_xdg_surface_try_from_wlr_surface(xdg_popup->parent);
	if (!parent || !parent->data)
		return;
	struct kiosk_popup *popup = calloc(1, sizeof(*popup));
	if (!popup)
		return;
	popup->popup = xdg_popup;
	xdg_popup->base->data =
		wlr_scene_xdg_surface_create(parent->data, xdg_popup->base);
	popup->commit.notify = popup_commit;
	wl_signal_add(&xdg_popup->base->surface->events.commit, &popup->commit);
	popup->destroy.notify = popup_destroy;
	wl_signal_add(&xdg_popup->events.destroy, &popup->destroy);
}

/* ---- Xwayland (lazy) ------------------------------------------------- */

static void xsurface_fill(struct kiosk_xsurface *view) {
	struct wlr_xwayland_surface *xs = view->xsurface;
	if (xs->override_redirect)
		return;
	wlr_xwayland_surface_configure(xs, 0, 0, view->kiosk->width,
		view->kiosk->height);
	wlr_xwayland_surface_set_fullscreen(xs, true);
}

static void xsurface_map(struct wl_listener *listener, void *data) {
	(void)data;
	struct kiosk_xsurface *view = wl_container_of(listener, view, map);
	struct wlr_xwayland_surface *xs = view->xsurface;
	view->tree = wlr_scene_tree_create(view->kiosk->app_layer);
	if (!view->tree)
		return;
	wlr_scene_surface_create(view->tree, xs->surface);
	if (xs->override_redirect) {
		wlr_scene_node_set_position(&view->tree->node, xs->x, xs->y);
		return;
	}
	xsurface_fill(view);
	wlr_scene_node_raise_to_top(&view->tree->node);
	wlr_xwayland_surface_activate(xs, true);
	focus_surface(view->kiosk, xs->surface);
}

static void xsurface_unmap(struct wl_listener *listener, void *data) {
	(void)data;
	struct kiosk_xsurface *view = wl_container_of(listener, view, unmap);
	if (view->tree) {
		wlr_scene_node_destroy(&view->tree->node);
		view->tree = NULL;
	}
}

static void xsurface_associate(struct wl_listener *listener, void *data) {
	(void)data;
	struct kiosk_xsurface *view = wl_container_of(listener, view, associate);
	view->map.notify = xsurface_map;
	wl_signal_add(&view->xsurface->surface->events.map, &view->map);
	view->unmap.notify = xsurface_unmap;
	wl_signal_add(&view->xsurface->surface->events.unmap, &view->unmap);
	view->mapped_listeners = true;
}

static void xsurface_dissociate(struct wl_listener *listener, void *data) {
	(void)data;
	struct kiosk_xsurface *view = wl_container_of(listener, view, dissociate);
	if (!view->mapped_listeners)
		return;
	wl_list_remove(&view->map.link);
	wl_list_remove(&view->unmap.link);
	view->mapped_listeners = false;
}

static void xsurface_request_configure(struct wl_listener *listener,
		void *data) {
	struct kiosk_xsurface *view =
		wl_container_of(listener, view, request_configure);
	struct wlr_xwayland_surface_configure_event *event = data;
	if (view->xsurface->override_redirect) {
		wlr_xwayland_surface_configure(view->xsurface, event->x, event->y,
			event->width, event->height);
		return;
	}
	xsurface_fill(view);
}

static void xsurface_request_fullscreen(struct wl_listener *listener,
		void *data) {
	(void)data;
	struct kiosk_xsurface *view =
		wl_container_of(listener, view, request_fullscreen);
	xsurface_fill(view);
}

static void xsurface_destroy(struct wl_listener *listener, void *data) {
	(void)data;
	struct kiosk_xsurface *view = wl_container_of(listener, view, destroy);
	if (view->mapped_listeners) {
		wl_list_remove(&view->map.link);
		wl_list_remove(&view->unmap.link);
	}
	wl_list_remove(&view->associate.link);
	wl_list_remove(&view->dissociate.link);
	wl_list_remove(&view->request_configure.link);
	wl_list_remove(&view->request_fullscreen.link);
	wl_list_remove(&view->destroy.link);
	free(view);
}

static void new_xwayland_surface(struct wl_listener *listener, void *data) {
	struct kiosk *kiosk =
		wl_container_of(listener, kiosk, new_xwayland_surface);
	struct wlr_xwayland_surface *xs = data;
	struct kiosk_xsurface *view = calloc(1, sizeof(*view));
	if (!view)
		return;
	view->kiosk = kiosk;
	view->xsurface = xs;
	view->associate.notify = xsurface_associate;
	wl_signal_add(&xs->events.associate, &view->associate);
	view->dissociate.notify = xsurface_dissociate;
	wl_signal_add(&xs->events.dissociate, &view->dissociate);
	view->request_configure.notify = xsurface_request_configure;
	wl_signal_add(&xs->events.request_configure, &view->request_configure);
	view->request_fullscreen.notify = xsurface_request_fullscreen;
	wl_signal_add(&xs->events.request_fullscreen, &view->request_fullscreen);
	view->destroy.notify = xsurface_destroy;
	wl_signal_add(&xs->events.destroy, &view->destroy);
}

static void xwayland_ready(struct wl_listener *listener, void *data) {
	(void)data;
	struct kiosk *kiosk = wl_container_of(listener, kiosk, xwayland_ready);
	wlr_xwayland_set_seat(kiosk->xwayland, kiosk->seat);
}

/* ---- the in-game menu (docs/GAME_MENU.md) ----------------------------- */

/* The process whose window has the focus. */
static pid_t game_pid(struct kiosk *kiosk) {
	struct wlr_surface *surface = kiosk->seat->keyboard_state.focused_surface;
	pid_t pid = 0;
	if (!surface)
		return 0;
	struct wlr_xwayland_surface *xs =
		wlr_xwayland_surface_try_from_wlr_surface(surface);
	if (xs)
		pid = xs->pid;
	else
		wl_client_get_credentials(wl_resource_get_client(surface->resource),
			&pid, NULL, NULL);
	return pid > 1 && pid != getpid() ? pid : 0;
}

/* The display controller that shows the panel, or 0. */
static uint32_t panel_crtc(struct wlr_output *panel, int fd) {
	uint32_t crtc = 0;
	drmModeConnector *connector =
		drmModeGetConnectorCurrent(fd, wlr_drm_connector_get_id(panel));
	drmModeEncoder *encoder = connector ?
		drmModeGetEncoder(fd, connector->encoder_id) : NULL;
	if (encoder)
		crtc = encoder->crtc_id;
	drmModeFreeEncoder(encoder);
	drmModeFreeConnector(connector);
	return crtc;
}

static void menu_rows(struct kiosk *kiosk) {
	const struct menu_host *m = &kiosk->menu;
	bool psp = !strcmp(kiosk->game_kind, "psp");
	bool runs = psp && kiosk->pick && __atomic_load_n(&kiosk->pick->ready, __ATOMIC_ACQUIRE);
	if (runs) {
		if (kiosk->menu_slot < 0)
			kiosk->menu_slot = (unsigned)kiosk->pick->slot < PSP_SLOTS ?
				kiosk->pick->slot : 0;
		char path[PATH_MAX], slot[16], old[64], note[64];
		struct stat st;
		const char *states = kiosk->pick->states, *at = strstr(states, "%d");
		int before = at ? (int)(at - states) : 0;
		bool exists = at && snprintf(path, sizeof(path), "%.*s%d%s", before, states,
			kiosk->menu_slot, at + 2) < (int)sizeof(path) &&
			!stat(path, &st) && st.st_size;
		snprintf(slot, sizeof(slot), "%d", kiosk->menu_slot + 1);
		if (exists) {
			menu_replaces(old, sizeof(old), st.st_mtime);
			menu_age(note, sizeof(note), "SAVED", st.st_mtime);
		}
		menu_row(m, "save", "SAVE STATE", slot, "k<",
			exists ? old : "THIS SLOT IS EMPTY");
		menu_row(m, "load", "LOAD STATE", slot, exists ? "k<" : "k<x",
			exists ? note : "NOTHING SAVED HERE");
	}
	if (kiosk->pick && kiosk->pick->fast)
		menu_row(m, "fast", "FAST FORWARD", kiosk->pick->fast == BIRD_FAST_ON ? "ON" :
			kiosk->pick->fast == BIRD_FAST_OFF ? "OFF" : "", "k", "GAME SHORTCUT: MENU + R2");
	if (runs)
		menu_row(m, "reset", "RESTART GAME", "", "!",
			"UNSAVED PROGRESS WILL BE LOST");
	if (kiosk->pick && strcmp(kiosk->game_kind, "port"))
		menu_row(m, "settings", "ALL SETTINGS", "", "", psp ?
			"PICTURE, BUTTONS, CHEATS, THIS GAME'S OPTIONS" :
			"DRASTIC'S MENU: SAVE STATES, SCREENS, BUTTONS");
	menu_send(m, "go");
}

/* The game goes on. picked is empty for a menu that was only closed. */
static void game_menu_close(struct kiosk *kiosk, const char *picked) {
	char id[28];
	if (!kiosk->menu_pid)
		return;
	if (*picked && kiosk->pick) {
		if (!strcmp(picked, "save") || !strcmp(picked, "load")) {
			snprintf(id, sizeof(id), "%s %d", picked, kiosk->menu_slot);
			picked = id;
		}
		bird_pick_send(kiosk->pick, picked);
	}
	wl_event_source_remove(kiosk->menu_source);
	wl_event_source_timer_update(kiosk->menu_timer, 0);
	menu_end(&kiosk->menu);
	bird_menu_plane_close();
	menu_hold(false);
	kill(kiosk->menu_pid, SIGCONT);
	kiosk->menu_pid = 0;
}

/* A program that stands still doesn't hear that it should end, and a power off
 * would lose what it has to save. */
static int game_menu_look(void *data) {
	struct kiosk *kiosk = data;
	char path[40], line[128];
	unsigned long long waits = 0, all;
	bool there = false;
	if (!kiosk->menu_pid)
		return 0;
	snprintf(path, sizeof(path), "/proc/%d/status", (int)kiosk->menu_pid);
	FILE *file = fopen(path, "re");
	while (file && fgets(line, sizeof(line), file)) {
		if (sscanf(line, "SigPnd: %llx", &all) == 1 ||
				sscanf(line, "ShdPnd: %llx", &all) == 1) {
			waits |= all;
			there = true;
		}
	}
	if (file)
		fclose(file);
	if (!there || waits & (1ull << (SIGTERM - 1) | 1ull << (SIGINT - 1) |
			1ull << (SIGHUP - 1)))
		game_menu_close(kiosk, "");
	else
		wl_event_source_timer_update(kiosk->menu_timer,
			kiosk->menu_leaving ? MENU_LEAVING_MS : MENU_LOOK_MS);
	return 0;
}

static int game_menu_hear(int fd, uint32_t mask, void *data) {
	struct kiosk *kiosk = data;
	char text[MENU_MESSAGE], *id;
	int part[4];
	(void)fd;
	(void)mask;
	if (!menu_hear(&kiosk->menu, text, sizeof(text), &id)) {
		game_menu_close(kiosk, "");
	} else if (!strcmp(text, "show")) {
		if (!kiosk->menu_seen)
			menu_hold(true);
		kiosk->menu_seen = true;
		if (!menu_part(id, part) ||
				!bird_menu_plane_show(part[0], part[1], part[2], part[3]))
			game_menu_close(kiosk, "");
	} else if (!strcmp(text, "left") || !strcmp(text, "right")) {
		kiosk->menu_slot = (kiosk->menu_slot + (*text == 'l' ? PSP_SLOTS - 1 : 1)) %
			PSP_SLOTS;
		menu_rows(kiosk);
	} else if (!strcmp(text, "leaving")) {
		kiosk->menu_leaving = true;
		wl_event_source_timer_update(kiosk->menu_timer, MENU_LEAVING_MS);
	} else if (!strcmp(text, "pick")) {
		game_menu_close(kiosk, id);
	}
	return 0;
}

static void game_menu_open(struct kiosk *kiosk, bool guide) {
	char text[MENU_MESSAGE];
	int panel;
	pid_t pid;
	if (!kiosk->game || kiosk->menu_pid || !kiosk->panel ||
			!wlr_output_is_drm(kiosk->panel) ||
			!(pid = game_pid(kiosk)))
		return;
	int fd = wlr_backend_get_drm_fd(kiosk->panel->backend);
	/* Still first: what is seen around the menu is what the game is at. */
	if (kill(pid, SIGSTOP))
		return;
	panel = bird_menu_plane_open(fd, panel_crtc(kiosk->panel, fd),
		kiosk->width, kiosk->height);
	bool ok = panel >= 0 && menu_start(&kiosk->menu, panel);
	if (panel >= 0)
		close(panel);
	if (ok)
		kiosk->menu_source = wl_event_loop_add_fd(kiosk->loop,
			kiosk->menu.socket, WL_EVENT_READABLE, game_menu_hear, kiosk);
	if (!ok || !kiosk->menu_source) {
		if (ok)
			menu_end(&kiosk->menu);
		bird_menu_plane_close();
		kill(pid, SIGCONT);
		wlr_log(WLR_ERROR, "bird-kiosk: no in-game menu");
		return;
	}
	kiosk->menu_pid = pid;
	kiosk->menu_seen = false;
	kiosk->menu_leaving = false;
	if (!kiosk->pick)
		kiosk->pick = bird_pick_open();
	snprintf(text, sizeof(text), "paused\t%d", (int)pid);
	menu_send(&kiosk->menu, text);
	if (snprintf(text, sizeof(text), "game\t%s", kiosk->game) < (int)sizeof(text))
		menu_send(&kiosk->menu, text);
	if (guide)
		menu_send(&kiosk->menu, "guide");
	menu_rows(kiosk);
	wl_event_source_timer_update(kiosk->menu_timer, MENU_LOOK_MS);
}

/* ---- OSD ------------------------------------------------------------- */

/* 5x7 glyphs for the only strings Bird sends: labels, digits, '%', and the
 * capitals of a game's name, which look as they do in the menu. */
struct glyph {
	char c;
	unsigned char rows[OSD_GLYPH_H];
};

static const struct glyph glyphs[] = {
	{'0', {0x0e, 0x11, 0x13, 0x15, 0x19, 0x11, 0x0e}},
	{'1', {0x04, 0x0c, 0x04, 0x04, 0x04, 0x04, 0x0e}},
	{'2', {0x0e, 0x11, 0x01, 0x02, 0x04, 0x08, 0x1f}},
	{'3', {0x1f, 0x02, 0x04, 0x02, 0x01, 0x11, 0x0e}},
	{'4', {0x02, 0x06, 0x0a, 0x12, 0x1f, 0x02, 0x02}},
	{'5', {0x1f, 0x10, 0x1e, 0x01, 0x01, 0x11, 0x0e}},
	{'6', {0x06, 0x08, 0x10, 0x1e, 0x11, 0x11, 0x0e}},
	{'7', {0x1f, 0x01, 0x02, 0x04, 0x08, 0x08, 0x08}},
	{'8', {0x0e, 0x11, 0x11, 0x0e, 0x11, 0x11, 0x0e}},
	{'9', {0x0e, 0x11, 0x11, 0x0f, 0x01, 0x02, 0x0c}},
	{'%', {0x18, 0x19, 0x02, 0x04, 0x08, 0x13, 0x03}},
	{'B', {0x1e, 0x11, 0x11, 0x1e, 0x11, 0x11, 0x1e}},
	{'V', {0x11, 0x11, 0x11, 0x11, 0x11, 0x0a, 0x04}},
	{'e', {0x00, 0x00, 0x0e, 0x11, 0x1f, 0x10, 0x0e}},
	{'g', {0x00, 0x0f, 0x11, 0x11, 0x0f, 0x01, 0x0e}},
	{'h', {0x10, 0x10, 0x16, 0x19, 0x11, 0x11, 0x11}},
	{'i', {0x04, 0x00, 0x0c, 0x04, 0x04, 0x04, 0x0e}},
	{'l', {0x0c, 0x04, 0x04, 0x04, 0x04, 0x04, 0x0e}},
	{'m', {0x00, 0x00, 0x1a, 0x15, 0x15, 0x11, 0x11}},
	{'n', {0x00, 0x00, 0x16, 0x19, 0x11, 0x11, 0x11}},
	{'o', {0x00, 0x00, 0x0e, 0x11, 0x11, 0x11, 0x0e}},
	{'r', {0x00, 0x00, 0x16, 0x19, 0x10, 0x10, 0x10}},
	{'s', {0x00, 0x00, 0x0e, 0x10, 0x0e, 0x01, 0x1e}},
	{'t', {0x08, 0x08, 0x1c, 0x08, 0x08, 0x09, 0x06}},
	{'u', {0x00, 0x00, 0x11, 0x11, 0x11, 0x13, 0x0d}},
	{'!', {0x04, 0x04, 0x04, 0x04, 0x04, 0x00, 0x04}},
	{'&', {0x0c, 0x12, 0x14, 0x08, 0x15, 0x12, 0x0d}},
	{'\'', {0x04, 0x04, 0x00, 0x00, 0x00, 0x00, 0x00}},
	{'(', {0x02, 0x04, 0x08, 0x08, 0x08, 0x04, 0x02}},
	{')', {0x08, 0x04, 0x02, 0x02, 0x02, 0x04, 0x08}},
	{',', {0x00, 0x00, 0x00, 0x00, 0x00, 0x04, 0x08}},
	{'-', {0x00, 0x00, 0x00, 0x1f, 0x00, 0x00, 0x00}},
	{'.', {0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x04}},
	{':', {0x00, 0x04, 0x00, 0x00, 0x04, 0x00, 0x00}},
	{'?', {0x0e, 0x11, 0x01, 0x02, 0x04, 0x00, 0x04}},
	{'A', {0x0e, 0x11, 0x11, 0x1f, 0x11, 0x11, 0x11}},
	{'C', {0x0e, 0x11, 0x10, 0x10, 0x10, 0x11, 0x0e}},
	{'D', {0x1e, 0x11, 0x11, 0x11, 0x11, 0x11, 0x1e}},
	{'E', {0x1f, 0x10, 0x10, 0x1e, 0x10, 0x10, 0x1f}},
	{'F', {0x1f, 0x10, 0x10, 0x1e, 0x10, 0x10, 0x10}},
	{'G', {0x0e, 0x11, 0x10, 0x17, 0x11, 0x11, 0x0f}},
	{'H', {0x11, 0x11, 0x11, 0x1f, 0x11, 0x11, 0x11}},
	{'I', {0x0e, 0x04, 0x04, 0x04, 0x04, 0x04, 0x0e}},
	{'J', {0x07, 0x02, 0x02, 0x02, 0x02, 0x12, 0x0c}},
	{'K', {0x11, 0x12, 0x14, 0x18, 0x14, 0x12, 0x11}},
	{'L', {0x10, 0x10, 0x10, 0x10, 0x10, 0x10, 0x1f}},
	{'M', {0x11, 0x1b, 0x15, 0x15, 0x11, 0x11, 0x11}},
	{'N', {0x11, 0x19, 0x15, 0x13, 0x11, 0x11, 0x11}},
	{'O', {0x0e, 0x11, 0x11, 0x11, 0x11, 0x11, 0x0e}},
	{'P', {0x1e, 0x11, 0x11, 0x1e, 0x10, 0x10, 0x10}},
	{'Q', {0x0e, 0x11, 0x11, 0x11, 0x15, 0x12, 0x0d}},
	{'R', {0x1e, 0x11, 0x11, 0x1e, 0x14, 0x12, 0x11}},
	{'S', {0x0f, 0x10, 0x10, 0x0e, 0x01, 0x01, 0x1e}},
	{'T', {0x1f, 0x04, 0x04, 0x04, 0x04, 0x04, 0x04}},
	{'U', {0x11, 0x11, 0x11, 0x11, 0x11, 0x11, 0x0e}},
	{'W', {0x11, 0x11, 0x11, 0x15, 0x15, 0x15, 0x0a}},
	{'X', {0x11, 0x11, 0x0a, 0x04, 0x0a, 0x11, 0x11}},
	{'Y', {0x11, 0x11, 0x0a, 0x04, 0x04, 0x04, 0x04}},
	{'Z', {0x1f, 0x01, 0x02, 0x04, 0x08, 0x10, 0x1f}},
	{'+', {0x00, 0x04, 0x04, 0x1f, 0x04, 0x04, 0x00}},
};

static const struct glyph *find_glyph(char c) {
	for (size_t i = 0; i < sizeof(glyphs) / sizeof(glyphs[0]); i++)
		if (glyphs[i].c == c)
			return &glyphs[i];
	return NULL;
}

static const float osd_panel_color[4] = {0.0f, 0.0f, 0.0f, 0.75f};
static const float osd_fg_color[4] = {1.0f, 1.0f, 1.0f, 1.0f};

/* Draw one glyph as horizontal runs: a handful of rects per row. */
static void osd_draw_text(struct wlr_scene_tree *tree, const char *text,
		int x, int y) {
	for (; *text; text++, x += (OSD_GLYPH_W + 1) * OSD_SCALE) {
		const struct glyph *glyph = find_glyph(*text);
		if (!glyph)
			continue;
		for (int row = 0; row < OSD_GLYPH_H; row++) {
			int col = 0;
			while (col < OSD_GLYPH_W) {
				unsigned bit = 1u << (OSD_GLYPH_W - 1 - col);
				if (!(glyph->rows[row] & bit)) {
					col++;
					continue;
				}
				int start = col;
				while (col < OSD_GLYPH_W &&
						(glyph->rows[row] & (1u << (OSD_GLYPH_W - 1 - col))))
					col++;
				struct wlr_scene_rect *run = wlr_scene_rect_create(tree,
					(col - start) * OSD_SCALE, OSD_SCALE, osd_fg_color);
				if (run)
					wlr_scene_node_set_position(&run->node,
						x + start * OSD_SCALE, y + row * OSD_SCALE);
			}
		}
	}
}

static void osd_hide(struct kiosk *kiosk) {
	struct wlr_scene_node *node, *tmp;
	wl_list_for_each_safe(node, tmp, &kiosk->osd_layer->children, link)
		wlr_scene_node_destroy(node);
}

static int osd_timeout(void *data) {
	osd_hide(data);
	return 0;
}

/* Volume and brightness: the same bar as over the menu and over RetroArch. */
static void osd_level_rect(void *tree, int x, int y, int w, int h, unsigned colour) {
	const float rgba[4] = {(colour >> 16 & 255) / 255.0f, (colour >> 8 & 255) / 255.0f,
		(colour & 255) / 255.0f, 1.0f};
	struct wlr_scene_rect *rect = wlr_scene_rect_create(tree, w, h, rgba);
	if (rect)
		wlr_scene_node_set_position(&rect->node, x, y);
}

static void osd_level(struct kiosk *kiosk, int brightness, int percent) {
	static const struct bird_level_colours colours = {BIRD_LEVEL_GAME_COLOURS};
	if (!kiosk->width || !kiosk->height)
		return;
	osd_hide(kiosk);
	struct wlr_scene_tree *tree = wlr_scene_tree_create(kiosk->osd_layer);
	if (!tree)
		return;
	wlr_scene_node_set_position(&tree->node, (kiosk->width - BIRD_LEVEL_W) / 2, BIRD_LEVEL_TOP);
	bird_level_draw(osd_level_rect, tree, 0, 0,
		brightness ? BIRD_LEVEL_BRIGHTNESS : BIRD_LEVEL_VOLUME, (unsigned)percent, &colours);
	wl_event_source_timer_update(kiosk->osd_timer, OSD_TIMEOUT_MS);
}

/* A line of text: what plays next (the radio and TV apps). */
static void osd_show(struct kiosk *kiosk, const char *label) {
	if (!kiosk->width || !kiosk->height)
		return;
	osd_hide(kiosk);

	char text[64];
	int fits = (kiosk->width - 4 * OSD_PAD) / ((OSD_GLYPH_W + 1) * OSD_SCALE);
	snprintf(text, sizeof(text), "%.*s", fits > 0 ? fits : 0, label);
	int text_w = (int)strlen(text) * (OSD_GLYPH_W + 1) * OSD_SCALE;
	int text_h = OSD_GLYPH_H * OSD_SCALE;
	int panel_w = kiosk->width / 2;
	if (panel_w < text_w + 2 * OSD_PAD)
		panel_w = text_w + 2 * OSD_PAD;
	int panel_h = OSD_PAD + text_h + OSD_PAD;
	int panel_x = (kiosk->width - panel_w) / 2;
	int panel_y = kiosk->height - panel_h - 24;

	struct wlr_scene_tree *tree = wlr_scene_tree_create(kiosk->osd_layer);
	if (!tree)
		return;
	wlr_scene_node_set_position(&tree->node, panel_x, panel_y);
	(void)wlr_scene_rect_create(tree, panel_w, panel_h, osd_panel_color);
	osd_draw_text(tree, text, (panel_w - text_w) / 2, OSD_PAD);
	wl_event_source_timer_update(kiosk->osd_timer, OSD_TIMEOUT_MS);
}

static int osd_readable(int fd, uint32_t mask, void *data) {
	struct kiosk *kiosk = data;
	(void)mask;
	char buffer[64];
	ssize_t length;
	struct sockaddr_un from;
	socklen_t from_length = sizeof(from);
	while ((length = recvfrom(fd, buffer, sizeof(buffer) - 1, MSG_DONTWAIT,
			(struct sockaddr *)&from, &from_length)) > 0) {
		buffer[length] = '\0';
		char label[16];
		int percent;
		if (!strcmp(buffer, "LEAVE\n"))
			leave(kiosk, &from, from_length);
		else if (kiosk->left)
			; /* the menu has the panel */
		else if (sscanf(buffer, "%15s %d", label, &percent) == 2 &&
				(strcmp(label, "Volume") == 0 ||
				 strcmp(label, "Brightness") == 0))
			osd_level(kiosk, *label == 'B', percent < 0 ? 0 : percent);
		else if (strncmp(buffer, "NEXT ", 5) == 0 || strncmp(buffer, "STAY ", 5) == 0) {
			buffer[strcspn(buffer, "\n")] = '\0';
			osd_show(kiosk, buffer);
		} else if (strncmp(buffer, "SAY ", 4) == 0) {
			buffer[strcspn(buffer, "\n")] = '\0';
			osd_show(kiosk, buffer + 4);
		} else if (!strcmp(buffer, "MENU\n") || !strcmp(buffer, "GUIDE\n"))
			game_menu_open(kiosk, *buffer == 'G');
		from_length = sizeof(from);
	}
	return 0;
}

static int osd_open(void) {
	int fd = socket(AF_UNIX, SOCK_DGRAM | SOCK_CLOEXEC | SOCK_NONBLOCK, 0);
	if (fd < 0)
		return -1;
	struct sockaddr_un address = {.sun_family = AF_UNIX};
	/* Abstract namespace: nothing to clean up after a crash. */
	memcpy(address.sun_path + 1, OSD_SOCKET_NAME, strlen(OSD_SOCKET_NAME));
	socklen_t length = (socklen_t)(offsetof(struct sockaddr_un, sun_path) +
		1 + strlen(OSD_SOCKET_NAME));
	if (bind(fd, (struct sockaddr *)&address, length) != 0) {
		close(fd);
		return -1;
	}
	return fd;
}

/* ---- main ------------------------------------------------------------ */

/* The owner's listening socket, or our own. */
static int listen_display(struct wl_display *display) {
	const char *inherited = getenv("BIRD_KIOSK_LISTEN");
	if (!inherited)
		return wl_display_add_socket(display, WAYLAND_SOCKET);
	int fd = atoi(inherited);
	unsetenv("BIRD_KIOSK_LISTEN");
	if (fd < 3 || fcntl(fd, F_SETFD, FD_CLOEXEC) != 0)
		return -1;
	return wl_display_add_socket_fd(display, fd);
}

static int handle_terminate(int signal_number, void *data) {
	(void)signal_number;
	wl_display_terminate(data);
	return 0;
}

int main(void) {
	struct kiosk kiosk = {0};
	/* Host tests run the real binary on the headless backend. */
	kiosk.panel_name = getenv("BIRD_KIOSK_TEST_OUTPUT");
	if (!kiosk.panel_name)
		kiosk.panel_name = PANEL_OUTPUT;
	kiosk.ready_path = getenv("BIRD_KIOSK_TEST_READY");
	if (!kiosk.ready_path)
		kiosk.ready_path = READY_PATH;
	wlr_log_init(getenv("BIRD_KIOSK_DEBUG") ? WLR_DEBUG : WLR_ERROR, NULL);
	kiosk.commit_lead_ms =
		kiosk_commit_lead_ms(getenv("BIRD_KIOSK_COMMIT_LEAD_MS"));
	unlink(kiosk.ready_path);

	kiosk.display = wl_display_create();
	if (!kiosk.display)
		return 1;
	kiosk.loop = wl_display_get_event_loop(kiosk.display);
	bool test = getenv("BIRD_KIOSK_TEST_OUTPUT");
	if (!test)
		setenv("WLR_BACKENDS", "drm", true); /* keyboards_start() adds libinput */
	kiosk.backend = wlr_backend_autocreate(kiosk.loop, &kiosk.session);
	if (!kiosk.backend)
		return 1;
	kiosk.renderer = wlr_renderer_autocreate(kiosk.backend);
	if (!kiosk.renderer)
		return 1;
	wlr_renderer_init_wl_display(kiosk.renderer, kiosk.display);
	kiosk.allocator = wlr_allocator_autocreate(kiosk.backend, kiosk.renderer);
	if (!kiosk.allocator)
		return 1;

	kiosk.compositor = wlr_compositor_create(kiosk.display, 5, kiosk.renderer);
	wlr_subcompositor_create(kiosk.display);
	wlr_data_device_manager_create(kiosk.display);
	wlr_viewporter_create(kiosk.display);
	// Lets clients learn when a frame reached the panel (scene sends feedback).
	wlr_presentation_create(kiosk.display, kiosk.backend, 1);

	kiosk.output_layout = wlr_output_layout_create(kiosk.display);
	kiosk.scene = wlr_scene_create();
	kiosk.scene_layout =
		wlr_scene_attach_output_layout(kiosk.scene, kiosk.output_layout);
	kiosk.app_layer = wlr_scene_tree_create(&kiosk.scene->tree);
	kiosk.osd_layer = wlr_scene_tree_create(&kiosk.scene->tree);

	kiosk.new_output.notify = new_output;
	wl_signal_add(&kiosk.backend->events.new_output, &kiosk.new_output);

	wl_list_init(&kiosk.keyboards);
	kiosk.seat = wlr_seat_create(kiosk.display, "seat0");
	kiosk.new_input.notify = new_input;
	wl_signal_add(&kiosk.backend->events.new_input, &kiosk.new_input);

	kiosk.xdg_shell = wlr_xdg_shell_create(kiosk.display, 3);
	kiosk.new_toplevel.notify = new_toplevel;
	wl_signal_add(&kiosk.xdg_shell->events.new_toplevel, &kiosk.new_toplevel);
	kiosk.new_popup.notify = new_popup;
	wl_signal_add(&kiosk.xdg_shell->events.new_popup, &kiosk.new_popup);

	kiosk.xwayland = wlr_xwayland_create(kiosk.display, kiosk.compositor, true);
	if (kiosk.xwayland) {
		kiosk.xwayland_ready.notify = xwayland_ready;
		wl_signal_add(&kiosk.xwayland->events.ready, &kiosk.xwayland_ready);
		kiosk.new_xwayland_surface.notify = new_xwayland_surface;
		wl_signal_add(&kiosk.xwayland->events.new_surface,
			&kiosk.new_xwayland_surface);
	}

	wl_event_loop_add_signal(kiosk.loop, SIGTERM, handle_terminate,
		kiosk.display);
	wl_event_loop_add_signal(kiosk.loop, SIGINT, handle_terminate,
		kiosk.display);

	kiosk.osd_timer = wl_event_loop_add_timer(kiosk.loop, osd_timeout, &kiosk);
	kiosk.game = getenv("BIRD_GAME");
	kiosk.menu_slot = -1;
	kiosk.game_kind = getenv("BIRD_GAME_KIND");
	if (!kiosk.game_kind)
		kiosk.game = NULL;
	kiosk.menu_timer = wl_event_loop_add_timer(kiosk.loop, game_menu_look, &kiosk);
	kiosk.left_timer = wl_event_loop_add_timer(kiosk.loop, left_frame, &kiosk);
	kiosk.osd_fd = osd_open();
	if (kiosk.osd_fd >= 0)
		kiosk.osd_source = wl_event_loop_add_fd(kiosk.loop, kiosk.osd_fd,
			WL_EVENT_READABLE, osd_readable, &kiosk);

	if (!wlr_backend_start(kiosk.backend))
		return 1;
	/* Clients are served only once the panel exists. */
	if (listen_display(kiosk.display) != 0) {
		wlr_log(WLR_ERROR, "bird-kiosk: cannot listen on %s", WAYLAND_SOCKET);
		return 1;
	}
	setenv("WAYLAND_DISPLAY", WAYLAND_SOCKET, true);
	publish_ready(&kiosk);
	if (!kiosk.ready_published)
		wlr_log(WLR_ERROR, "bird-kiosk: panel %s missing", kiosk.panel_name);
	if (!test && kiosk.session) {
		kiosk.keyboards_timer = wl_event_loop_add_timer(kiosk.loop,
			keyboards_start, &kiosk);
		wl_event_source_timer_update(kiosk.keyboards_timer, KEYBOARDS_MS);
	}

	wl_display_run(kiosk.display);
	game_menu_close(&kiosk, "");

	unlink(kiosk.ready_path);
	wl_display_destroy_clients(kiosk.display);
	/* Client teardown retires per-surface listeners. Detach the kiosk's
	 * remaining listeners before their wlroots signal owners disappear. */
	wl_list_remove(&kiosk.new_toplevel.link);
	wl_list_remove(&kiosk.new_popup.link);
	wl_list_remove(&kiosk.new_input.link);
	wl_list_remove(&kiosk.new_output.link);
	if (kiosk.xwayland) {
		wl_list_remove(&kiosk.xwayland_ready.link);
		wl_list_remove(&kiosk.new_xwayland_surface.link);
		wlr_xwayland_destroy(kiosk.xwayland);
	}
	wlr_scene_node_destroy(&kiosk.scene->tree.node);
	wlr_allocator_destroy(kiosk.allocator);
	wlr_backend_destroy(kiosk.backend);
	wl_display_destroy(kiosk.display);
	/* The backend has returned the panel and input. Tearing down the GL
	 * context would hold the menu for another 25 ms, so leave that memory
	 * to the kernel, which frees it before the owner sees this exit. */
	_exit(0);
}
