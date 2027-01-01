/* Drive the kernel callbacks with a fake mux, IRQ lines, timer and motor.
 * The test script extracts the callbacks verbatim. No input events or
 * hardware changes can leave this process. */
#include <assert.h>
#include <errno.h>
#include <math.h>
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/types.h>

typedef uint8_t u8;
typedef uint16_t u16;
typedef int irqreturn_t;
typedef int spinlock_t;
struct hrtimer { int held, delay; };
struct work_struct { int pending; };
struct pwm_device { int level; };
struct pwm_state { int duty; bool enabled; };
struct mutex { int held; };
struct gpio_desc { int value, fail, reads; };
struct iio_channel { int raw[4], count; };
struct input_dev { void *data; int abs[6], keys[560], frames; void *grab; bool keybit[768]; };
struct device { void *data; const uint32_t *codes; unsigned count; };
struct device_attribute { int unused; };
struct attribute { int unused; };
struct ff_effect {
	int type;
	struct { struct { unsigned strong_magnitude, weak_magnitude; } rumble; } u;
};
enum hrtimer_restart { HRTIMER_NORESTART };
#define BTN_MODE 316
#define BTN_DPAD_UP 544
#define rcu_access_pointer(p) (p)
enum { ABS_X, ABS_Y, ABS_Z, ABS_RX, ABS_RY, ABS_RZ, FF_RUMBLE };
static struct gpio_desc a, b;
static int spins, irq[18], unseen;
#define dev_info_ratelimited(...) (assert(spins == 1), unseen++)
static inline int gpiod_set_raw_value_cansleep(struct gpio_desc *d, int level)
{
	assert(!spins && (level == 0 || level == 1));
	d->value = level;
	return d->fail;
}
static inline int iio_read_channel_raw(struct iio_channel *adc, int *value)
{
	int raw = adc->raw[a.value * 2 + b.value];
	assert(!spins);
	adc->count++;
	if (raw < 0)
		return -1;
	*value = raw;
	return 1;
}
static inline void input_report_key(struct input_dev *input, int key, int down)
{
	assert(spins == 1 && key > 0 && key < 560);
	input->keys[key] = down;
}
static inline int kstrtobool(const char *s, bool *out)
{
	if (strcmp(s, "0") && strcmp(s, "1"))
		return -1;
	*out = *s == '1';
	return 0;
}
static inline int pwm_apply_might_sleep(struct pwm_device *d, struct pwm_state *p)
{
	assert(!spins && p->enabled);
	d->level = p->duty;
	return 0;
}
#define spin_lock_irqsave(l, f) ((f)=0, assert(!*(l)), ++*(l), ++spins)
#define spin_unlock_irqrestore(l, f) (assert(!(f) && *(l) == 1), --*(l), --spins)
#define mutex_lock(m) (assert(!spins && !(m)->held), ++(m)->held)
#define mutex_unlock(m) (assert(!spins && (m)->held), --(m)->held)
#define READ_ONCE(p) (p)
#define WRITE_ONCE(p,v) ((p) = (v))
#define BIT(i) (1U << (i))
#define clamp(x,l,h) ((x)<(l)?(l):(x)>(h)?(h):(x))
#define int_sqrt(i) ((int)sqrt(i))
#define container_of(p,t,m) ((t *)((char *)(p) - offsetof(t,m)))
#define usleep_range(lo, hi) assert((lo) == 10 && (hi) == 20 && !spins)
#define gpiod_get_value(d) ((d)->reads++, (d)->fail ? -1 : (d)->value)
#define input_abs_get_val(d,k) ((d)->abs[k])
#define input_report_abs(d,k,v) (assert(spins == 1), (d)->abs[k] = (v))
#define input_sync(d) (assert(spins == 1), (d)->frames++)
#define input_get_drvdata(d) ((d)->data)
#define dev_get_drvdata(d) ((d)->data)
#define ms_to_ktime(ms) (ms)
#define HRTIMER_MODE_REL 1
#define hrtimer_start(t,ms,m) ((t)->held=(m), (t)->delay=(ms))
#define hrtimer_cancel(t) (assert(!spins), (t)->held=0)
#define hrtimer_is_queued(t) ((t)->held)
#define IRQ_HANDLED 1
#define enable_irq(i) (assert(!spins && !irq[i]), irq[i]=1)
#define disable_irq(i) (assert(!spins && irq[i]), irq[i]=0)
#define schedule_work(w) (assert(spins), (w)->pending=1)
#define cancel_work_sync(w) (assert(!spins), (w)->pending=0)
#define pwm_disable(m) (assert(!spins), (m)->level=0)
#define pwm_get_state(m,p) ((p)->duty=(m)->level)
#define pwm_set_relative_duty_cycle(p,v,max) (assert((max) == 0xffff), (p)->duty=(v))
#define dev_err_ratelimited(...) abort()
#define sysfs_emit(buf, ...) snprintf(buf, 32, __VA_ARGS__)
#define DEVICE_ATTR_RW(name) struct { struct attribute attr; } dev_attr_##name
#define DEVICE_ATTR_RO(name) DEVICE_ATTR_RW(name)
#define ATTRIBUTE_GROUPS(n) _Static_assert(sizeof(n##_attrs) > 0, #n)
#define DEFINE_SIMPLE_DEV_PM_OPS(n,s,r) int n __attribute__((unused))

/* One child node per switch in the board tree, one possible IRQ each. */
typedef uint32_t u32;
static struct gpio_desc pins[17];
static struct button *handler[18];
#define KEY_MAX 767
#define BTN_THUMBL 317
#define BTN_THUMBR 318
#define device_for_each_child_node_scoped(dev, child) \
	for (unsigned child = 0; child < (dev)->count; child++)
#define fwnode_property_read_string(child, name, dst) (*(dst) = "button", 0)
#define fwnode_property_read_u32(child, name, dst) (*(dst) = dev->codes[child], 0)
#define devm_fwnode_gpiod_get(dev, child, id, flags, label) ((void)(label), &pins[child])
#define IS_ERR(line) false
#define PTR_ERR(line) (-EINVAL)
#define gpiod_cansleep(line) false
#define gpiod_to_irq(line) ((int)((line) - pins) + 1)
#define hrtimer_setup(timer, callback, clock, mode) ((void)0)
#define devm_request_irq(dev, n, fn, flags, label, key) (handler[n] = (key), 0)
#define input_set_capability(in, type, code) ((in)->keybit[code] = true)
#define test_bit(code, bits) ((bits)[code])

#include "pad-under-test.c"

static int reference(int v, int mag)
{
	/* Original radial dead zone, tuning and clamping, in that order. */
	if (mag <= 128)
		v = 0;
	else
		v = ((1800 * v / mag) * (mag - 128)) / (1800 - 128);
	if (v < 0)
		v = (v * 70) / 100;
	if (v > 0)
		v = (v * 70) / 100;
	if (v > 1800)
		v = 1800;
	if (v < -1800)
		v = -1800;
	return -v;
}

/* Every edge reaches the IRQ. Quiet time lets the timer expire. */
static void edge(struct button *key, int down)
{
	key->line->value = down;
	button_irq(key->irq, key);
	assert(key->debounce.held && key->debounce.delay == 5);
}

static void expire(struct button *key)
{
	assert(key->debounce.held);
	key->debounce.held = 0;
	debounce(&key->debounce);
}

/* Until the edge has settled. A held button then keeps one slow timer, and a
 * released one none. */
static void quiet(struct button *key)
{
	for (int i = 0; key->debounce.held && key->debounce.delay == SETTLE_MS; i++) {
		assert(i < 2);
		expire(key);
	}
	assert(key->debounce.held == key->down);
	assert(!key->down || key->debounce.delay == HELD_MS);
}

/* A release that no edge tells of, and what a held button survives. */
static void check_held(struct input_dev *input, struct button *key)
{
	int frames;

	edge(key, 1);
	quiet(key);
	frames = input->frames;
	for (int i = 0; i < 3; i++) {
		expire(key);
		assert(key->debounce.held && key->debounce.delay == HELD_MS);
	}
	assert(input->frames == frames);

	/* Open for one look only: a second read 5 ms later decides. */
	key->line->value = 0;
	expire(key);
	assert(input->keys[key->code] && key->debounce.delay == SETTLE_MS);
	key->line->value = 1;
	expire(key);
	assert(input->keys[key->code] && input->frames == frames);
	assert(key->debounce.delay == HELD_MS);

	/* Let go unseen: two looks, then released and quiet for good. */
	key->line->value = 0;
	expire(key);
	expire(key);
	assert(!input->keys[key->code] && input->frames == ++frames && unseen == 1);
	quiet(key);
	assert(!key->debounce.held && key->early == EARLY_READS);

	/* An edge during the wait goes back to the usual settling. */
	edge(key, 1);
	quiet(key);
	edge(key, 0);
	expire(key);
	assert(!input->keys[key->code]);
	quiet(key);

	/* An edge on another core restarts the timer while the old run waits
	 * for the lock. That run must not take a bounce for a release. */
	edge(key, 1);
	quiet(key);
	frames = input->frames;
	edge(key, 0);
	int reads = key->line->reads;
	debounce(&key->debounce);
	assert(input->keys[key->code] && input->frames == frames);
	assert(key->line->reads == reads && key->debounce.delay == SETTLE_MS);
	key->line->value = 1;
	quiet(key);
	assert(input->keys[key->code] && input->frames == frames);
	edge(key, 0);
	quiet(key);
	assert(!input->keys[key->code]);

	/* An unreadable held line is asked again. */
	edge(key, 1);
	quiet(key);
	key->line->fail = 1;
	expire(key);
	assert(input->keys[key->code] && key->debounce.delay == HELD_MS);
	key->line->fail = 0;
	edge(key, 0);
	quiet(key);
	/* Releases that had their edge are not logged. */
	assert(unseen == 1);
}

/* Presses lead and releases settle, whatever the contact does between. */
static void check_edges(struct input_dev *input, struct button *key)
{
	int frames = input->frames, reads;

	quiet(key);
	assert(!key->down && key->early == EARLY_READS);
	edge(key, 1);
	assert(input->keys[key->code] && input->frames == ++frames);
	/* Bounce after the press, then a blip in the held contact. */
	reads = key->line->reads;
	edge(key, 0);
	edge(key, 1);
	quiet(key);
	edge(key, 0);
	edge(key, 1);
	assert(key->line->reads == reads + 1);
	quiet(key);
	assert(input->keys[key->code] && input->frames == frames);

	/* A release bounces, settles, then bounces once more. */
	edge(key, 0);
	edge(key, 1);
	edge(key, 0);
	assert(input->keys[key->code] && input->frames == frames);
	key->debounce.held = 0;
	debounce(&key->debounce);
	assert(!input->keys[key->code] && input->frames == ++frames);
	assert(key->debounce.held && !key->early);
	edge(key, 1);
	edge(key, 0);
	quiet(key);
	assert(input->frames == frames && key->early == EARLY_READS);

	/* A press inside that window still arrives once it is stable. */
	edge(key, 1);
	edge(key, 0);
	key->debounce.held = 0;
	debounce(&key->debounce);
	frames += 2;
	edge(key, 1);
	assert(input->frames == frames);
	quiet(key);
	assert(input->keys[key->code] && input->frames == ++frames);
	edge(key, 0);
	quiet(key);
	assert(input->frames == ++frames);

	/* A glitch that has already gone, and a line that never rests. */
	reads = key->line->reads;
	for (int i = 0; i < 50; i++)
		edge(key, 0);
	assert(key->line->reads == reads + EARLY_READS && input->frames == frames);
	quiet(key);
	assert(input->frames == frames && key->early == EARLY_READS);

	/* An unreadable line reports nothing and recovers. */
	key->line->fail = 1;
	edge(key, 1);
	quiet(key);
	assert(input->frames == frames);
	key->line->fail = 0;
	edge(key, 1);
	assert(input->frames == ++frames);
	edge(key, 0);
	quiet(key);
	assert(!input->keys[key->code] && input->frames == ++frames);
}

static void press(struct button *key, int down)
{
	edge(key, down);
	quiet(key);
}

static void axes(struct input_dev *input, int x, int y)
{
	if (input->abs[ABS_X] != x || input->abs[ABS_Y] != y) fprintf(stderr, "axes %d %d want %d %d\n", input->abs[ABS_X], input->abs[ABS_Y], x, y);
	assert(input->abs[ABS_X] == x && input->abs[ABS_Y] == y);
}

/* The D-pad as the left stick (docs/DPAD_STICK.md). Buttons 4 to 7 are the
 * D-pad here, the last one is Menu. */
static void check_dpad(struct gamepad *pad, struct input_dev *input, struct device *dev)
{
	struct button *up = &pad->buttons[4], *down = up + 1, *left = up + 2, *right = up + 3;
	struct button *menu = pad->menu;
	const int diagonal = 1272;
	char text[32];

	for (int i = 0; i < 4; i++) {
		if (up[i].down)
			press(&up[i], 0);
		up[i].code = BTN_DPAD_UP + i;
	}
	if (menu->down)
		press(menu, 0);
	memset(input->abs, 0, sizeof(input->abs));
	assert(sticks_show(dev, NULL, text) == 2 && !strcmp(text, pad->adc ? "1\n" : "0\n"));
	assert(dpad_stick_store(dev, NULL, "x", 1) < 0 && !pad->dpad_stick);

	/* Off: a D-pad. */
	press(up, 1);
	assert(input->keys[up->code]);
	axes(input, 0, 0);
	/* Turned on while held: it stays what it was until its release. */
	assert(dpad_stick_store(dev, NULL, "1", 1) == 1);
	assert(dpad_stick_show(dev, NULL, text) == 2 && !strcmp(text, "1\n"));
	press(down, 0);
	press(up, 0);
	assert(!input->keys[up->code]);
	axes(input, 0, 0);

	/* On: all four ways and a diagonal, and no D-pad button. */
	press(up, 1);
	axes(input, 0, -LIMIT);
	press(right, 1);
	axes(input, diagonal, -diagonal);
	assert(!input->keys[up->code] && !input->keys[right->code]);
	press(up, 0);
	axes(input, LIMIT, 0);
	press(right, 0);
	axes(input, 0, 0);
	press(left, 1);
	axes(input, -LIMIT, 0);
	press(left, 0);
	press(down, 1);
	axes(input, 0, LIMIT);
	/* Turned off while held: the release still centres the stick. */
	assert(dpad_stick_store(dev, NULL, "0", 1) == 1);
	press(down, 0);
	axes(input, 0, 0);
	assert(!input->keys[down->code] && !pad->stick_held);

	/* While Menu is down, and while somebody has the pad for itself. */
	assert(dpad_stick_store(dev, NULL, "1", 1) == 1);
	press(menu, 1);
	press(up, 1);
	assert(input->keys[up->code]);
	axes(input, 0, 0);
	press(menu, 0);
	press(up, 0);
	assert(!input->keys[up->code]);
	input->grab = pad;
	press(left, 1);
	assert(input->keys[left->code]);
	press(left, 0);
	input->grab = NULL;
	assert(!input->keys[left->code]);

	/* The stick itself waits while a direction is held. */
	if (pad->adc) {
		struct iio_channel *adc = pad->adc;

		press(up, 1);
		adc->raw[2] = 1500;
		adc->raw[3] = 1500;
		poll_sticks(input);
		axes(input, 0, -LIMIT);
		press(up, 0);
		axes(input, 0, 0);
		poll_sticks(input);
		assert(input->abs[ABS_X] || input->abs[ABS_Y]);
		adc->raw[2] = adc->raw[3] = 2010;
		poll_sticks(input);
	}

	/* Let go while nobody has the pad open: nothing is held after. */
	press(right, 1);
	gamepad_close(input);
	right->line->value = 0;
	assert(!gamepad_open(input));
	axes(input, 0, 0);
	assert(!right->down && !pad->stick_held && !input->keys[right->code]);
	/* The same across standby. */
	press(right, 1);
	assert(!gamepad_suspend(dev));
	right->line->value = 0;
	assert(!gamepad_resume(dev));
	axes(input, 0, 0);
	assert(!pad->stick_held);
	assert(dpad_stick_store(dev, NULL, "0", 1) == 1);
}

static void check_wiring(const u32 *codes, unsigned count, int expected)
{
	struct pwm_device motor = {0};
	struct gamepad pad = { .motor = &motor };
	struct input_dev input = { .data = &pad };
	struct device dev = { .data = &pad, .codes = codes, .count = count };
	const uint64_t bits[] = BIRD_DEVICE_INPUT_KEY_BITMAP_WORDS;

	memset(handler, 0, sizeof(handler));
	memset(pins, 0, sizeof(pins));
	pad.input = &input;
	assert(setup_buttons(&dev, &pad) == expected);
	if (expected)
		return;
	for (int i = 0; i <= KEY_MAX; i++)
		assert(input.keybit[i] == ((bits[i / 64] >> (i % 64)) & 1));

	/* An unwired switch can read high at open or change during Menu. */
	for (unsigned i = 0; i < count; i++)
		pins[i].value = codes[i] == BTN_THUMBL || codes[i] == BTN_THUMBR;
	assert(!gamepad_open(&input));
	edge(pad.menu, 1);
	assert(input.keys[BTN_MODE]);
	for (unsigned i = 0; i < count; i++) {
		bool wired = true;
#ifdef BIRD_DEVICE_NO_STICKS
		wired = codes[i] != BTN_THUMBL && codes[i] != BTN_THUMBR;
#endif
		assert(!!handler[i+1] == wired && !!irq[i+1] == wired);
		assert(!!pins[i].reads == wired);
		if (pins[i].value && codes[i] != BTN_MODE)
			assert(input.keys[codes[i]] == wired);
		if (wired)
			assert(handler[i+1]->code == codes[i]);
	}
	gamepad_close(&input);
	for (unsigned i = 1; i <= count; i++)
		assert(!irq[i]);
}

static void check_board(void)
{
	u32 codes[] = { 544, 545, 546, 547, 305, 304, 307, 308, 314,
			315, 316, 317, 318, 311, 313, 310, 312 };

	check_wiring(codes, 17, 0);
	check_wiring(codes, 16, -EINVAL);
	/* Ignore stick nodes by code, even after all 15 wired buttons. */
	codes[11] = 310; codes[12] = 312;
	codes[15] = 317; codes[16] = 318;
	check_wiring(codes, 17, 0);
#ifdef BIRD_DEVICE_NO_STICKS
	check_wiring(codes, 15, 0);
	codes[15] = 309;
	check_wiring(codes, 17, -EINVAL);
	codes[15] = 317;
	codes[1] = codes[0];
	check_wiring(codes, 17, -EINVAL);
#endif
}

int main(void)
{
	struct gamepad pad = { .a = &a, .b = &b, .rumble = true };
	struct input_dev input = { .data = &pad };
	struct device dev = { .data = &pad };
	struct gpio_desc lines[BUTTONS] = {0};
	struct iio_channel adc = { .raw = { 2021, 2010, 2030, 2000 } };
	struct pwm_device motor = {0};
	struct ff_effect ff = { .type = FF_RUMBLE, .u.rumble = { 65000, 9 } };
	char text[32];

	check_board();
	for (int x = -8190; x <= 8190; x += 2)
		for (int y = 0; y <= 8190; y += 30) {
			int mag = int_sqrt(x*x + y*y);
			assert(scale_axis(x, mag) == reference(x, mag));
		}

	pad.adc = &adc;
	pad.input = &input;
	pad.motor = &motor;
	for (int i = 0; i < BUTTONS; i++)
		pad.buttons[i] = (struct button) {
			.pad = &pad, .line = &lines[i], .irq = i + 1, .code = i + 1,
		};

	pad.menu = &pad.buttons[BUTTONS - 1];
	lines[0].value = 1;
	assert(!gamepad_open(&input) && input.frames == 1);
	assert(input.keys[1] && pad.center[0] == 4042 && pad.center[1] == 4060 &&
	       pad.center[2] == 4020 && pad.center[3] == 4000);
	poll_sticks(&input);
	assert(input.frames == 1 && adc.count == 12);
	adc.raw[0] += 64; /* inclusive boundary */
	poll_sticks(&input);
	assert(input.frames == 1);
	adc.raw[0] += 256;
	adc.raw[2] -= 240;
	adc.raw[1] = 4095;
	adc.raw[3] = 1;
	poll_sticks(&input);
	assert(input.frames == 2 && input.abs[ABS_RY] == reference(640, 800));
	assert(input.abs[ABS_RX] == reference(-480, 800));
	assert(input.abs[ABS_Y] == -1800 && input.abs[ABS_X] == 1800);
	adc.raw[0] = -1;
	adc.raw[2] = 1030;
	poll_sticks(&input);
	assert(input.frames == 2);
	a.fail = 1;
	adc.raw[3] = 2000;
	poll_sticks(&input);
	assert(input.frames == 2);
	a.fail = 0;
	adc.raw[3] = 1;
	for (int i = 0; i < BUTTONS; i++) {
		struct button *key = &pad.buttons[i];
		assert(irq[key->irq]);
		edge(key, !lines[i].value);
		quiet(key);
		assert(input.keys[key->code] == lines[i].value);
		assert(input.frames == 3 + i);
	}

	check_edges(&input, &pad.buttons[0]);
	check_held(&input, &pad.buttons[0]);

	assert(!play_effect(&input, NULL, &ff) && pad.play.pending);
	play_motor(&pad.play);
	assert(motor.level == 65000);
	ff.u.rumble.strong_magnitude = 0;
	assert(!play_effect(&input, NULL, &ff) && pad.level == 9);
	assert(!gamepad_suspend(&dev) && !motor.level && !pad.play.pending);
	int count = adc.count;
	poll_sticks(&input);
	assert(adc.count == count && !pad.active);
	for (int i = 0; i < BUTTONS; i++) {
		button_irq(0, &pad.buttons[i]);
		assert(!irq[i + 1] && !pad.buttons[i].debounce.held);
	}
	lines[1].value = 0;
	assert(!gamepad_resume(&dev) && pad.play.pending && !input.keys[2]);
	play_motor(&pad.play);
	assert(motor.level == 9);
	assert(rumble_enable_store(&dev, NULL, "?", 1) < 0 && pad.rumble);
	assert(rumble_enable_store(&dev, NULL, "0", 1) == 1);
	assert(!motor.level && !pad.play.pending);
	assert(!play_effect(&input, NULL, &ff) && !pad.play.pending);
	assert(rumble_enable_show(&dev, NULL, text) == 2 && !strcmp(text, "0\n"));
	assert(rumble_enable_store(&dev, NULL, "1", 1) == 1);
	assert(!play_effect(&input, NULL, &ff) && pad.play.pending);
	gamepad_close(&input);
	assert(!pad.play.pending && !pad.level && !pad.active);
	assert(!gamepad_suspend(&dev) && !gamepad_resume(&dev));
	assert(!pad.active && !spins && !pad.control.held);
	assert(!gamepad_open(&input));
	assert(pad.active && pad.center[0] == 4042);
	check_dpad(&pad, &input, &dev);
	assert(!gamepad_suspend(&dev));
	gamepad_close(&input);
	assert(!gamepad_resume(&dev) && !pad.active);

	/* Without sticks (the RG SP) the buttons work and no axis ever moves. */
	pad.adc = NULL;
	pad.a = pad.b = NULL;
	memset(input.abs, 0, sizeof(input.abs));
	assert(!gamepad_open(&input) && pad.active);
	edge(&pad.buttons[4], !lines[4].value);
	quiet(&pad.buttons[4]);
	assert(input.keys[pad.buttons[4].code] == lines[4].value);
	for (int i = 0; i < 6; i++)
		assert(!input.abs[i]);
	check_dpad(&pad, &input, &dev);
	gamepad_close(&input);
	puts("fixed H700 input and rumble callbacks passed");
}
