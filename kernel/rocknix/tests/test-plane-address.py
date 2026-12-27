#!/usr/bin/env python3
"""No refresh shows a plane with another picture's address (tools/system/h700-plane-address.patch).
The patch's own lines run against a small display engine: it takes the address with the next
refresh and everything else as it is written, as read on a handheld."""
import subprocess
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
patch = (ROOT / "tools/system/h700-plane-address.patch").read_text()
lines = [line[1:] for line in patch[patch.index("--- a/"):].split("\n") if line[:1] in ("+", " ")]
code = "\n".join(lines)
waits = code[code.index("void sun4i_crtc_wait_one_vblank"):code.index("EXPORT_SYMBOL")]
code = waits + code[code.index("static bool sun8i_ui_layer_waits"):code.index("static const struct drm_plane_helper_funcs")]

TEST = r'''
#include <assert.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>
typedef uint32_t u32;
struct drm_rect { int x1, y1, x2, y2; };
struct drm_format_info { uint8_t cpp[4]; };
struct drm_framebuffer { const struct drm_format_info *format; u32 pitches[4], at; };
struct drm_pending_vblank_event { int sent; };
struct drm_device { int event_lock; };
struct drm_crtc { struct drm_device *dev; };
struct sun4i_crtc { struct drm_crtc crtc; struct drm_pending_vblank_event *event; };
#define drm_crtc_to_sun4i_crtc(c) ((struct sun4i_crtc *)(c))
#define spin_lock_irq(l) assert(!(*(l))++)
#define spin_unlock_irq(l) assert(!--(*(l)))
struct drm_crtc_state { bool active, mode; };
struct drm_plane_state { struct drm_crtc *crtc; struct drm_framebuffer *fb; struct drm_rect src, dst; bool visible; };
struct drm_plane { struct drm_plane_state *state; };
struct drm_atomic_state { struct drm_plane_state *old, *new; struct drm_crtc_state *crtc; };
struct cfg { int de_type; };
struct sun8i_layer { struct drm_plane plane; void *regs; int overlay; const struct cfg *cfg; };
enum { SUN8I_MIXER_DE2, SUN8I_MIXER_DE33 };
#define SUN8I_MIXER_CHAN_UI_LAYER_TOP_LADDR(base, layer) (0x10)
#define sun8i_channel_base(layer) 0
#define plane_to_sun8i_layer(p) ((struct sun8i_layer *)(p))
#define drm_atomic_get_old_plane_state(s, p) ((s)->old)
#define drm_atomic_get_new_plane_state(s, p) ((s)->new)
#define drm_atomic_get_new_crtc_state(s, c) ((s)->crtc)
#define drm_atomic_crtc_needs_modeset(c) ((c)->mode)
static int drm_rect_width(const struct drm_rect *r) { return r->x2 - r->x1; }
static int drm_rect_height(const struct drm_rect *r) { return r->y2 - r->y1; }
static bool drm_rect_equals(const struct drm_rect *a, const struct drm_rect *b) { return !memcmp(a, b, sizeof(*a)); }

/* The engine: what was written, and the address that counts. */
static struct { bool on, seen; int w, h; u32 pitch, address, counts; } de;
static int refreshes, wrong;
static bool any_model;          /* another engine takes everything together */
static struct drm_plane_state *shows;

static u32 address_of(const struct drm_plane_state *s)
{
    return s->fb->at + (u32)(s->src.x1 >> 16) * 4 + (u32)(s->src.y1 >> 16) * s->fb->pitches[0];
}
/* The panel gets this. Right is the old picture as it was, or the new one, never a mixture. */
static void look(const struct drm_plane_state *a, const struct drm_plane_state *b)
{
    const struct drm_plane_state *both[] = { a, b };
    if (!de.on || !de.seen)
        return;
    for (int i = 0; i < 2; i++)
        if (both[i]->visible && de.counts == address_of(both[i]) && de.pitch == both[i]->fb->pitches[0] &&
            de.w == drm_rect_width(&both[i]->src) >> 16 && de.h == drm_rect_height(&both[i]->src) >> 16)
            return;
    wrong++;
}
static struct drm_atomic_state *running;
static struct drm_device device;
static struct sun4i_crtc panel = { { &device }, NULL };
/* The program hears that its old pictures are free with the refresh that takes the new ones. */
static void refresh(void)
{
    de.counts = de.address;
    refreshes++;
    if (panel.event)
        panel.event->sent = refreshes;
    panel.event = NULL;
}
static void drm_crtc_wait_one_vblank(struct drm_crtc *crtc)
{
    assert(crtc == &panel.crtc && !device.event_lock);
    look(running->old, running->new);   /* the rest of this refresh */
    refresh();
}
static int regmap_read(void *regs, u32 at, u32 *value) { (void)regs; assert(at == 0x10); *value = de.address; return 0; }
static int regmap_write(void *regs, u32 at, u32 value) { (void)regs; assert(at == 0x10); de.address = value; return 0; }
static void sun8i_ui_layer_disable(struct sun8i_layer *l) { (void)l; de.on = false; }
static u32 sun8i_ui_layer_address(struct drm_plane *p) { return address_of(p->state); }
static void sun8i_ui_layer_update_attributes(struct sun8i_layer *l, struct drm_plane *p) { (void)l; (void)p; de.on = true; }
static void sun8i_ui_layer_update_coord(struct sun8i_layer *l, struct drm_plane *p)
{
    (void)l;
    de.w = drm_rect_width(&p->state->src) >> 16, de.h = drm_rect_height(&p->state->src) >> 16;
}
static void sun8i_ui_layer_update_buffer(struct sun8i_layer *l, struct drm_plane *p, u32 address)
{
    (void)l;
    de.pitch = p->state->fb->pitches[0], de.address = address;
}
@CODE@

static const struct drm_format_info rgb = { { 4 } }, small = { { 2 } };
static struct drm_plane_state picture(struct drm_framebuffer *fb, int x, int y, int w, int h)
{
    struct drm_plane_state s = { &panel.crtc, fb, { x << 16, y << 16, (x + w) << 16, (y + h) << 16 }, { x, y, x + w, y + h }, true };
    return s;
}
/* One change, as the kernel does it: the planes, then the mixer, then it waits for a refresh. */
static int change(struct drm_plane_state *new, bool mode)
{
    static const struct cfg de33 = { SUN8I_MIXER_DE33 }, de2 = { SUN8I_MIXER_DE2 };
    static struct drm_plane_state none;
    struct drm_crtc_state crtc = { true, mode };
    struct drm_atomic_state state = { shows ? shows : &none, new ? new : &none, &crtc };
    struct sun8i_layer layer = { { state.new }, NULL, 0, any_model ? &de2 : &de33 };
    int before = refreshes;
    struct drm_pending_vblank_event event = { 0 };
    running = &state;
    panel.event = &event;
    sun8i_ui_layer_atomic_update(&layer.plane, &state);
    de.seen = state.new->visible;
    int waited = refreshes - before;
    assert(!event.sent && panel.event == &event);   /* a plane written after this one may still show its old picture */
    if (!mode) {
        /* Written in the gap between two refreshes: this one shows it already, with the address it has. */
        look(state.old, state.new);
        refresh();
        look(state.new, state.new);
    } else
        refresh();
    assert(event.sent == before + waited + 1);
    shows = new;
    return waited;
}

int main(void)
{
    struct drm_framebuffer menu = { &rgb, { 2880 }, 0xbe515000 }, other = { &rgb, { 2880 }, 0xbe100000 },
        frame = { &small, { 1472 }, 0xbe300000 };
    struct drm_plane_state box = picture(&menu, 140, 31, 440, 418), page = picture(&menu, 0, 0, 720, 480),
        next = picture(&other, 0, 0, 720, 480), bezel = picture(&frame, 0, 0, 720, 480);

    /* The first opening after a start: it waits, and nothing wrong is seen. */
    assert(change(&box, false) == 1 && !wrong);
    assert(!change(NULL, false) && !wrong);
    /* From then on the address is the same, and nothing waits. */
    for (int i = 0; i < 3; i++)
        assert(!change(&box, false) && !change(NULL, false) && !wrong);
    /* From the box to a whole page and back, as the guide does. */
    assert(!change(&box, false) && change(&page, false) == 1 && change(&box, false) == 1 && !wrong);
    /* A game's next picture is never held up. */
    assert(change(&next, false) == 1 && !wrong);
    for (int i = 0; i < 4; i++)
        assert(!change(i & 1 ? &next : &page, false) && !wrong);
    /* A frame around the game after the menu. */
    assert(!change(NULL, false) && change(&bezel, false) == 1 && !wrong);
    /* Nothing is on the panel while its mode is set. */
    assert(!change(NULL, false) && !change(&page, true) && !wrong);
    /* An engine that takes everything together stays as it was. */
    any_model = true;
    assert(!change(NULL, false) && !change(&box, false));
    puts("ok - a plane is seen with its own address or not at all, and only a new one waits");
    return 0;
}
'''

with tempfile.TemporaryDirectory() as tmp:
    source = Path(tmp, "plane.c")
    source.write_text(TEST.replace("@CODE@", code))
    program = Path(tmp, "plane")
    subprocess.run(["cc", "-std=gnu11", "-O1", "-g", "-Wall", "-Wextra", "-Werror", "-fsanitize=address,undefined",
                    "-fno-sanitize-recover=all", str(source), "-o", str(program)], check=True)
    subprocess.run([str(program)], check=True, timeout=60)

recipe = (ROOT / "tools/system/kernel.sh").read_text()
first, second = (recipe.index(name) for name in ("h700-plane-address.patch", "h700-plane.patch"))
assert first < second, "the video planes' patch goes on top of it"
