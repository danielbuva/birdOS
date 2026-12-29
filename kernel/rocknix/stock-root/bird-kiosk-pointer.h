// SPDX-License-Identifier: GPL-2.0-or-later
/* A mouse for ports: gptokeyb's own, or one plugged in. Nothing here exists
 * until a pointer device does, so a program without one starts as it did.
 *
 * The only cursor ever drawn is the program's own picture, and only while the
 * mouse moves: it goes after POINTER_IDLE_MS without movement, so none sits on
 * a game that nobody points at. Included by bird-kiosk.c alone. */

#define POINTER_IDLE_MS 3000

struct kiosk_pointer {
	struct kiosk *kiosk;
	struct wlr_cursor *cursor;
	struct wlr_relative_pointer_manager_v1 *relative;
	struct wlr_pointer_constraints_v1 *constraints;
	struct wlr_pointer_constraint_v1 *active;
	struct wlr_surface *image;	/* the program's cursor */
	int hot_x, hot_y;
	bool shown;
	int devices;
	struct wl_event_source *idle;
	struct wl_listener motion, motion_absolute, button, axis, frame;
	struct wl_listener set_cursor, image_destroy;
	struct wl_listener new_constraint, constraint_destroy;
};

struct kiosk_mouse {
	struct kiosk *kiosk;
	struct wl_listener destroy;
};

static void pointer_hide(struct kiosk_pointer *p) {
	if (p->shown)
		wlr_cursor_unset_image(p->cursor);
	p->shown = false;
}

static int pointer_idle(void *data) {
	pointer_hide(data);
	return 0;
}

static void pointer_moved(struct kiosk_pointer *p) {
	if (!p->shown && p->image) {
		wlr_cursor_set_surface(p->cursor, p->image, p->hot_x, p->hot_y);
		p->shown = true;
	}
	wl_event_source_timer_update(p->idle, POINTER_IDLE_MS);
}

static void pointer_constraint_drop(struct kiosk_pointer *p) {
	if (!p->active)
		return;
	wl_list_remove(&p->constraint_destroy.link);
	p->active = NULL;
}

static void pointer_constraint_destroyed(struct wl_listener *listener, void *data) {
	(void)data;
	struct kiosk_pointer *p = wl_container_of(listener, p, constraint_destroy);
	pointer_constraint_drop(p);
}

/* A program may lock or confine the mouse while its window has it. */
static void pointer_constrain(struct kiosk_pointer *p) {
	struct wlr_seat *seat = p->kiosk->seat;
	struct wlr_surface *surface = seat->pointer_state.focused_surface;
	struct wlr_pointer_constraint_v1 *wanted = surface ?
		wlr_pointer_constraints_v1_constraint_for_surface(p->constraints,
			surface, seat) : NULL;
	if (wanted == p->active)
		return;
	if (p->active) {
		struct wlr_pointer_constraint_v1 *old = p->active;
		pointer_constraint_drop(p);
		wlr_pointer_constraint_v1_send_deactivated(old);
	}
	if (!wanted)
		return;
	p->active = wanted;
	p->constraint_destroy.notify = pointer_constraint_destroyed;
	wl_signal_add(&wanted->events.destroy, &p->constraint_destroy);
	wlr_pointer_constraint_v1_send_activated(wanted);
}

/* Gives the mouse to the surface under it. */
static void pointer_focus(struct kiosk_pointer *p, uint32_t time) {
	struct kiosk *kiosk = p->kiosk;
	double sx, sy;
	struct wlr_scene_node *node = wlr_scene_node_at(&kiosk->app_layer->node,
		p->cursor->x, p->cursor->y, &sx, &sy);
	if (!node || node->type != WLR_SCENE_NODE_BUFFER)
		return;
	struct wlr_scene_surface *found = wlr_scene_surface_try_from_buffer(
		wlr_scene_buffer_from_node(node));
	if (!found)
		return;
	wlr_seat_pointer_notify_enter(kiosk->seat, found->surface, sx, sy);
	wlr_seat_pointer_notify_motion(kiosk->seat, time, sx, sy);
	pointer_constrain(p);
}

/* While the in-game menu is up or the panel is the menu's, the game gets nothing. */
static bool pointer_held(const struct kiosk *kiosk) {
	return kiosk->menu_pid || kiosk->left;
}

/* Either the window or the mouse can appear first, even while paused.
 * A click or lock should work on return without an extra move. */
static inline void pointer_ready(struct kiosk *kiosk) {
	struct kiosk_pointer *p = kiosk->pointer;
	if (p && p->devices && !kiosk->seat->pointer_state.focused_surface && !pointer_held(kiosk))
		pointer_focus(p, 0);
}

static void pointer_motion(struct wl_listener *listener, void *data) {
	struct kiosk_pointer *p = wl_container_of(listener, p, motion);
	const struct wlr_pointer_motion_event *event = data;
	if (pointer_held(p->kiosk))
		return;
	wlr_relative_pointer_manager_v1_send_relative_motion(p->relative,
		p->kiosk->seat, (uint64_t)event->time_msec * 1000,
		event->delta_x, event->delta_y,
		event->unaccel_dx, event->unaccel_dy);
	if (p->active && p->active->type == WLR_POINTER_CONSTRAINT_V1_LOCKED)
		return;
	wlr_cursor_move(p->cursor, &event->pointer->base,
		event->delta_x, event->delta_y);
	pointer_focus(p, event->time_msec);
	pointer_moved(p);
}

static void pointer_motion_absolute(struct wl_listener *listener, void *data) {
	struct kiosk_pointer *p = wl_container_of(listener, p, motion_absolute);
	const struct wlr_pointer_motion_absolute_event *event = data;
	if (pointer_held(p->kiosk) ||
			(p->active && p->active->type == WLR_POINTER_CONSTRAINT_V1_LOCKED))
		return;
	wlr_cursor_warp_absolute(p->cursor, &event->pointer->base,
		event->x, event->y);
	pointer_focus(p, event->time_msec);
	pointer_moved(p);
}

static void pointer_button(struct wl_listener *listener, void *data) {
	struct kiosk_pointer *p = wl_container_of(listener, p, button);
	const struct wlr_pointer_button_event *event = data;
	/* A release still goes through, or the button stays down in the game. */
	if (pointer_held(p->kiosk) && event->state == WL_POINTER_BUTTON_STATE_PRESSED)
		return;
	wlr_seat_pointer_notify_button(p->kiosk->seat, event->time_msec,
		event->button, event->state);
}

static void pointer_axis(struct wl_listener *listener, void *data) {
	struct kiosk_pointer *p = wl_container_of(listener, p, axis);
	const struct wlr_pointer_axis_event *event = data;
	if (pointer_held(p->kiosk))
		return;
	wlr_seat_pointer_notify_axis(p->kiosk->seat, event->time_msec,
		event->orientation, event->delta, event->delta_discrete,
		event->source, event->relative_direction);
}

static void pointer_frame(struct wl_listener *listener, void *data) {
	(void)data;
	struct kiosk_pointer *p = wl_container_of(listener, p, frame);
	wlr_seat_pointer_notify_frame(p->kiosk->seat);
}

static void pointer_image_set(struct kiosk_pointer *p, struct wlr_surface *image) {
	if (p->image)
		wl_list_remove(&p->image_destroy.link);
	p->image = image;
	if (image)
		wl_signal_add(&image->events.destroy, &p->image_destroy);
}

static void pointer_image_destroyed(struct wl_listener *listener, void *data) {
	(void)data;
	struct kiosk_pointer *p = wl_container_of(listener, p, image_destroy);
	pointer_hide(p);
	pointer_image_set(p, NULL);
}

/* The program's picture for the mouse, or none. It is kept while hidden. */
static void pointer_set_cursor(struct wl_listener *listener, void *data) {
	struct kiosk_pointer *p = wl_container_of(listener, p, set_cursor);
	const struct wlr_seat_pointer_request_set_cursor_event *event = data;
	if (event->seat_client != p->kiosk->seat->pointer_state.focused_client)
		return;
	pointer_image_set(p, event->surface);
	p->hot_x = event->hotspot_x;
	p->hot_y = event->hotspot_y;
	if (p->shown)
		wlr_cursor_set_surface(p->cursor, p->image, p->hot_x, p->hot_y);
}

static void pointer_new_constraint(struct wl_listener *listener, void *data) {
	(void)data;
	struct kiosk_pointer *p = wl_container_of(listener, p, new_constraint);
	pointer_constrain(p);
}

static struct kiosk_pointer *pointer_start(struct kiosk *kiosk) {
	struct kiosk_pointer *p = calloc(1, sizeof(*p));
	if (!p)
		return NULL;
	p->kiosk = kiosk;
	p->cursor = wlr_cursor_create();
	p->relative = wlr_relative_pointer_manager_v1_create(kiosk->display);
	p->constraints = wlr_pointer_constraints_v1_create(kiosk->display);
	p->idle = wl_event_loop_add_timer(kiosk->loop, pointer_idle, p);
	if (!p->cursor || !p->relative || !p->constraints || !p->idle) {
		wlr_log(WLR_ERROR, "bird-kiosk: no pointer");
		return NULL;	/* the display frees what was made, at its end */
	}
	wlr_cursor_attach_output_layout(p->cursor, kiosk->output_layout);
	wlr_cursor_warp_closest(p->cursor, NULL,
		kiosk->width / 2.0, kiosk->height / 2.0);
#define POINTER_HEAR(signal, name, handler) \
	p->name.notify = handler; \
	wl_signal_add(&(signal), &p->name)
	POINTER_HEAR(p->cursor->events.motion, motion, pointer_motion);
	POINTER_HEAR(p->cursor->events.motion_absolute, motion_absolute,
		pointer_motion_absolute);
	POINTER_HEAR(p->cursor->events.button, button, pointer_button);
	POINTER_HEAR(p->cursor->events.axis, axis, pointer_axis);
	POINTER_HEAR(p->cursor->events.frame, frame, pointer_frame);
	POINTER_HEAR(kiosk->seat->events.request_set_cursor, set_cursor,
		pointer_set_cursor);
	POINTER_HEAR(p->constraints->events.new_constraint, new_constraint,
		pointer_new_constraint);
#undef POINTER_HEAR
	p->image_destroy.notify = pointer_image_destroyed;
	return p;
}

/* Before the backend and the seat go. */
static void pointer_end(struct kiosk *kiosk) {
	struct kiosk_pointer *p = kiosk->pointer;
	if (!p)
		return;
	kiosk->pointer = NULL;
	pointer_image_set(p, NULL);
	pointer_constraint_drop(p);
	wl_list_remove(&p->motion.link);
	wl_list_remove(&p->motion_absolute.link);
	wl_list_remove(&p->button.link);
	wl_list_remove(&p->axis.link);
	wl_list_remove(&p->frame.link);
	wl_list_remove(&p->set_cursor.link);
	wl_list_remove(&p->new_constraint.link);
	wl_event_source_remove(p->idle);
	wlr_cursor_destroy(p->cursor);
	free(p);
}

static void seat_capabilities(struct kiosk *kiosk) {
	uint32_t has = wl_list_empty(&kiosk->keyboards) ? 0 :
		WL_SEAT_CAPABILITY_KEYBOARD;
	if (kiosk->pointer && kiosk->pointer->devices)
		has |= WL_SEAT_CAPABILITY_POINTER;
	wlr_seat_set_capabilities(kiosk->seat, has);
}

static void mouse_destroy(struct wl_listener *listener, void *data) {
	(void)data;
	struct kiosk_mouse *mouse = wl_container_of(listener, mouse, destroy);
	struct kiosk *kiosk = mouse->kiosk;
	wl_list_remove(&mouse->destroy.link);
	free(mouse);
	if (!kiosk->pointer || --kiosk->pointer->devices)
		return;
	pointer_hide(kiosk->pointer);
	wlr_seat_pointer_notify_clear_focus(kiosk->seat);
	pointer_constrain(kiosk->pointer);
	seat_capabilities(kiosk);
}

static void new_mouse(struct kiosk *kiosk, struct wlr_input_device *device) {
	if (!kiosk->pointer)
		kiosk->pointer = pointer_start(kiosk);
	struct kiosk_mouse *mouse = kiosk->pointer ?
		calloc(1, sizeof(*mouse)) : NULL;
	if (!mouse)
		return;
	mouse->kiosk = kiosk;
	mouse->destroy.notify = mouse_destroy;
	wl_signal_add(&device->events.destroy, &mouse->destroy);
	wlr_cursor_attach_input_device(kiosk->pointer->cursor, device);
	kiosk->pointer->devices++;
	seat_capabilities(kiosk);
	pointer_ready(kiosk);
}
