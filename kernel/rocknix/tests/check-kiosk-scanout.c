// SPDX-License-Identifier: GPL-2.0-or-later
/* What the kiosk offers programs for buffers, with a made-up renderer and panel on a host.
 * test-bird-kiosk.sh cuts offer_scanout() and its helpers out of bird-kiosk.c as SCANOUT_SOURCE.
 * Use the same wlroots headers as the build for the handheld. That the panel then really shows a
 * program's buffer needs the guest or a handheld (docs/FRAME_PATH.md). */
#define WLR_USE_UNSTABLE 1
#include <assert.h>
#include <fcntl.h>
#include <stdbool.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>
#ifdef __linux__
#include <sys/sysmacros.h>
#endif
#include <wayland-server-core.h>
#include <wlr/render/drm_format_set.h>
#include <wlr/types/wlr_drm.h>
#include <wlr/types/wlr_linux_dmabuf_v1.h>

#define CC(a, b, c, d) ((uint32_t)(a) | (uint32_t)(b) << 8 | (uint32_t)(c) << 16 | (uint32_t)(d) << 24)
#define DRM_FORMAT_XRGB8888 CC('X', 'R', '2', '4')
#define DRM_FORMAT_ARGB8888 CC('A', 'R', '2', '4')
#define DRM_FORMAT_RGB565 CC('R', 'G', '1', '6')
#define DRM_FORMAT_XRGB2101010 CC('X', 'R', '3', '0')
#define DRM_FORMAT_ARGB2101010 CC('A', 'R', '3', '0')
#define DRM_FORMAT_XBGR2101010 CC('X', 'B', '3', '0')
#define DRM_FORMAT_ABGR2101010 CC('A', 'B', '3', '0')
#define DRM_FORMAT_XBGR16161616 CC('X', 'B', '4', '8')
#define DRM_FORMAT_ABGR16161616 CC('A', 'B', '4', '8')
#define DRM_FORMAT_XBGR16161616F CC('X', 'B', '4', 'H')
#define DRM_FORMAT_ABGR16161616F CC('A', 'B', '4', 'H')
#define AFBC 0x800000000000351ULL

struct kiosk {
	struct wl_display *display;
	struct wlr_renderer *renderer;
	struct wlr_output *panel;
};

static int display, renderer, panel;
static struct kiosk kiosk = {(void *)&display, (void *)&renderer, (void *)&panel};
static struct wlr_drm legacy;
static bool no_card, no_legacy, no_feedback;
static int errors, legacies, offers;
static dev_t offered_device;
static struct { uint32_t format; uint64_t modifier; size_t tranche; } offered[16];
static size_t offered_len;

#define wlr_log(...) (errors++)
#define CARD 0xe201
#define GPU 0xe280
static int fake_stat(const char *path, struct stat *st) {
	assert(!strcmp(path, "/dev/dri/card1"));
	st->st_rdev = CARD;
	return no_card ? -1 : 0;
}

/* The few lines of wlroots' format sets that matter here. */
bool wlr_drm_format_set_add(struct wlr_drm_format_set *set, uint32_t format, uint64_t modifier) {
	struct wlr_drm_format *f = NULL;
	for (size_t i = 0; i < set->len; i++)
		if (set->formats[i].format == format)
			f = &set->formats[i];
	if (!f) {
		set->formats = realloc(set->formats, (set->len + 1) * sizeof(*f));
		f = &set->formats[set->len++];
		memset(f, 0, sizeof(*f));
		f->format = format;
	}
	f->modifiers = realloc(f->modifiers, (f->len + 1) * sizeof(uint64_t));
	f->modifiers[f->len++] = modifier;
	return true;
}
void wlr_drm_format_set_finish(struct wlr_drm_format_set *set) {
	for (size_t i = 0; i < set->len; i++)
		free(set->formats[i].modifiers);
	free(set->formats);
	memset(set, 0, sizeof(*set));
}

static struct wlr_linux_dmabuf_feedback_v1_tranche tranches[2];
bool wlr_linux_dmabuf_feedback_v1_init_with_options(struct wlr_linux_dmabuf_feedback_v1 *feedback,
		const struct wlr_linux_dmabuf_feedback_v1_init_options *options) {
	assert(options->main_renderer == kiosk.renderer);
	if (no_feedback)
		return false;
	size_t n = 0;
	memset(tranches, 0, sizeof(tranches));
	if (options->scanout_primary_output) {
		assert(options->scanout_primary_output == kiosk.panel);
		wlr_drm_format_set_add(&tranches[n].formats, DRM_FORMAT_XRGB2101010, 0);
		wlr_drm_format_set_add(&tranches[n].formats, DRM_FORMAT_XRGB8888, 0);
		wlr_drm_format_set_add(&tranches[n++].formats, DRM_FORMAT_RGB565, 0);
	}
	wlr_drm_format_set_add(&tranches[n].formats, DRM_FORMAT_ABGR16161616F, 0);
	wlr_drm_format_set_add(&tranches[n].formats, DRM_FORMAT_ARGB8888, AFBC);
	wlr_drm_format_set_add(&tranches[n].formats, DRM_FORMAT_ARGB8888, 0);
	wlr_drm_format_set_add(&tranches[n++].formats, DRM_FORMAT_ABGR2101010, AFBC);
	*feedback = (struct wlr_linux_dmabuf_feedback_v1){.main_device = GPU,
		.tranches = {.size = n * sizeof(tranches[0]), .alloc = sizeof(tranches), .data = tranches}};
	return true;
}
void wlr_linux_dmabuf_feedback_v1_finish(struct wlr_linux_dmabuf_feedback_v1 *feedback) {
	for (size_t i = 0; i < feedback->tranches.size / sizeof(tranches[0]); i++)
		wlr_drm_format_set_finish(&tranches[i].formats);
}
struct wlr_linux_dmabuf_v1 *wlr_linux_dmabuf_v1_create(struct wl_display *d, uint32_t version,
		const struct wlr_linux_dmabuf_feedback_v1 *feedback) {
	assert(d == kiosk.display && version == 4);
	offers++;
	offered_device = feedback->main_device;
	offered_len = 0;
	for (size_t t = 0; t < feedback->tranches.size / sizeof(tranches[0]); t++)
		for (size_t i = 0; i < tranches[t].formats.len; i++)
			for (size_t j = 0; j < tranches[t].formats.formats[i].len; j++) {
				offered[offered_len].tranche = t;
				offered[offered_len].format = tranches[t].formats.formats[i].format;
				offered[offered_len++].modifier = tranches[t].formats.formats[i].modifiers[j];
			}
	return (void *)&offers;
}
struct wlr_drm *wlr_drm_create(struct wl_display *d, struct wlr_renderer *r) {
	assert(d == kiosk.display && r == kiosk.renderer);
	if (no_legacy)
		return NULL;
	legacies++;
	memset(&legacy, 0, sizeof(legacy));
	legacy.WLR_PRIVATE.node_name = strdup("/dev/dri/renderD128");
	wlr_drm_format_set_add(&legacy.WLR_PRIVATE.formats, DRM_FORMAT_XRGB2101010, 0);
	return &legacy;
}

#define stat(path, st) fake_stat(path, st)
#include SCANOUT_SOURCE
#undef stat

static bool offers_it(size_t i, size_t tranche, uint32_t format, uint64_t modifier) {
	return offered[i].tranche == tranche && offered[i].format == format && offered[i].modifier == modifier;
}
static void ask(const char *test) {
	if (test)
		setenv("BIRD_KIOSK_TEST_SCANOUT", test, 1);
	else
		unsetenv("BIRD_KIOSK_TEST_SCANOUT");
	errors = legacies = offers = 0;
	assert(offer_scanout(&kiosk) == !no_feedback);
}
static void panel_first(void) {
	/* The panel's own formats first, no deep color in either list, nothing else lost. */
	assert(offers == 1 && offered_len == 4);
	assert(offers_it(0, 0, DRM_FORMAT_XRGB8888, 0) && offers_it(1, 0, DRM_FORMAT_RGB565, 0));
	assert(offers_it(2, 1, DRM_FORMAT_ARGB8888, AFBC) && offers_it(3, 1, DRM_FORMAT_ARGB8888, 0));
}

int main(void) {
	ask(NULL);
	panel_first();
	/* Both ways to ask name the display device, the only one with memory in one piece. */
	assert(offered_device == CARD && legacies == 1 && errors == 0);
	assert(!strcmp(legacy.WLR_PRIVATE.node_name, "/dev/dri/card1"));
	assert(legacy.WLR_PRIVATE.formats.len == 0);
	free(legacy.WLR_PRIVATE.node_name);

	/* Without the card or the older protocol programs still get buffers, from the graphics chip. */
	no_card = true;
	ask(NULL);
	panel_first();
	assert(offered_device == GPU && legacies == 0);
	no_card = false;
	no_legacy = true;
	ask(NULL);
	panel_first();
	assert(offered_device == GPU);
	no_legacy = false;

	/* The comparison: the renderer's list as it is. */
	ask("0");
	assert(offers == 1 && legacies == 0 && offered_device == GPU && offered_len == 4);
	assert(offers_it(0, 0, DRM_FORMAT_ABGR16161616F, 0));

	no_feedback = true;
	ask(NULL);
	assert(offers == 0 && legacies == 0);
	puts("kiosk buffers: PASS");
	return 0;
}
