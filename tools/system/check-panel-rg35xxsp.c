// SPDX-License-Identifier: GPL-2.0-or-later
/* Run the SP kernel's actual handoff checks, wake and prepare with a clock in ms. */
#include <assert.h>
#include <errno.h>
#include <stdbool.h>
#include <string.h>

typedef unsigned int u32;
typedef long long s64;
struct device_node { bool sp, held, awake; int cells; u32 age; };
struct device { struct device_node *of_node; };
static bool early_wake = true, loader_wake_used;
#define of_device_is_compatible(n, s) ((n)->sp && !strcmp(s, "anbernic,rg35xx-sp-v2-panel"))
#define of_parse_phandle(n, s, i) (n)
#define of_node_put(n) ((void)(n))
#define of_property_count_u32_elems(n, s) ((n)->cells)
static bool of_property_present(struct device_node *n, const char *name)
{
	if (!strcmp(name, "bird,reset-ms")) return n->cells != 0;
	if (!strcmp(name, "bird,awake-ms")) return n->awake;
	assert(!strcmp(name, "regulator-boot-on"));
	return n->held;
}
#define of_property_read_u32(n, s, p) (of_property_present(n, s) ? (*(p) = (n)->age, 0) : -1)

struct panel_mipi {
	int reset_age, reset, early;
	unsigned int reset_delay, init_delay, sleep_delay, backlight_delay;
	s64 woke, first_woke, lit, light_ready;
	const char *first_source;
	unsigned int first_wake_wait, first_light_wait;
	bool reported, start_waits;
};
struct drm_panel { struct panel_mipi *dev; bool backlight, prepared; };
static struct panel_mipi fixture(int age)
{
	return (struct panel_mipi){ .reset_age = age, .reset = 1, .reset_delay = 1,
		.init_delay = 120, .sleep_delay = 120, .backlight_delay = 120 };
}
static int init_ms = -1, wake_ms = -1, light_ms = -1, reset_ms = -1;
static int reports;
#define READ_ONCE(x) (x)
#define msecs_to_jiffies(ms) (ms)
#define schedule_delayed_work(work, delay) do { assert((delay) == 500); reports++; } while (0)
static s64 now;
static int resets, commands, wakes, power, fail;
#define to_panel_mipi(p) ((p)->dev)
#define flush_work(w) ((void)0)
#define regulator_bulk_enable(n, s) (fail == 1 ? -1 : (++power, 0))
#define regulator_bulk_disable(n, s) (--power)
#define PANEL_MIPI_TRANSACTION(m, body) do body while (0)
#define gpiod_set_value_cansleep(pin, level) (resets += (level))
#define wait_ms(ms) (now += (ms))
#define msleep(ms) wait_ms(ms)
#define ktime_get() now
#define ktime_to_ms(t) (t)
#define ktime_ms_delta(a, b) ((a) - (b))
#define panel_mipi_write_commands(m, d, s) (++commands, fail == 2 ? -1 : 0)
enum { MIPI_DCS_EXIT_SLEEP_MODE, MIPI_DCS_SET_DISPLAY_ON };
static int displays;
#define panel_mipi_write(m, c) ((c) == MIPI_DCS_SET_DISPLAY_ON ? \
	(++displays, fail == 4 ? -1 : 0) : (++wakes, fail == 3 ? -1 : 0))
#define dev_err(...) ((void)0)
#include "panel-sp.inc"

int main(void)
{
	struct device_node node = { .sp = true, .held = true, .cells = 1 };
	struct device dev = { &node };
	u32 ms;

	for (int age = 0; age <= 120; age++) {
		node.age = age;
		assert(panel_mipi_loader_reset(&dev) == age && !panel_mipi_loader_woke(&dev, &ms));
		for (int probe = 0; probe <= 130; probe++) {
			struct panel_mipi m = fixture(age);
			struct drm_panel panel = { &m, true, true };

			now = probe;
			commands = wakes = resets = power = reports = 0;
			assert(!panel_mipi_wake(&m) && m.start_waits);
			assert(m.woke == (probe + age < 50 ? 50 - age : probe));
			m.early = true;
			assert(!panel_mipi_prepare(&panel) && now == m.woke + 40);
			assert(!resets && power == 1 && commands == 1 && wakes == 1);
			assert(!panel_mipi_enable(&panel) && reports == 1 && !m.start_waits);
			if (m.woke > 0) assert(!strcmp(m.first_source, " at probe"));
			assert(m.first_woke == m.woke && m.lit == m.woke + 40);
			assert(m.first_wake_wait == 40 && m.first_light_wait == 20);
			assert(m.light_ready == m.lit + 20 && now == m.light_ready);

			/* A later enable after power down uses all three firmware
			 * waits. Its timestamps must not replace the first report.
			 */
			s64 first = now;
			power = 0;
			assert(!panel_mipi_prepare(&panel) && resets == 1 && !m.start_waits);
			assert(m.woke == first + 1 + 120 && now == m.woke + 120);
			assert(!panel_mipi_enable(&panel) && now == m.woke + 240);
			assert(m.first_woke == first - 60 && m.lit == first - 20);
			assert(m.light_ready == first && reports == 1);
			assert(m.first_wake_wait == 40 && m.first_light_wait == 20);
		}
	}
	/* Trial overrides still win. A late prepare must not wait twice. */
	for (int age = -1; age <= 1; ++age) {
		struct panel_mipi m = fixture(age);
		struct drm_panel panel = { &m, true, true };

		init_ms = 80; wake_ms = 65; light_ms = 31;
		now = 20;
		assert(!panel_mipi_wake(&m));
		assert(now == (age < 0 ? 101 : 80 - age));
		m.early = true;
		now += 70;
		assert(!panel_mipi_prepare(&panel) && now == m.woke + 70);
		assert(!panel_mipi_enable(&panel) && now == m.woke + 101);
		assert(m.first_wake_wait == 65 && m.first_light_wait == 31);
	}
	init_ms = wake_ms = light_ms = -1;
	for (int failure = 1; failure <= 3; failure++) {
		struct panel_mipi m = fixture(30);

		now = 49;
		resets = power = 0;
		fail = failure;
		assert(panel_mipi_wake(&m) && !power && !resets);
		fail = 0;
		assert(!m.start_waits);
		s64 retry = now;
		assert(!panel_mipi_wake(&m) && resets == 1 && power == 1);
		assert(now == retry + 121 && !m.start_waits);
	}
	/* The loader may hand over a zero age. It did not wake at probe. */
	{
		struct panel_mipi m = fixture(-1);
		struct drm_panel panel = { &m, true, true };

		m.early = true;
		now = m.woke = 0;
		assert(!panel_mipi_prepare(&panel) && now == 120);
		assert(!strcmp(m.first_source, " in the loader"));
		assert(!panel_mipi_enable(&panel) && now == 240);
	}
	/* A failed prepare cannot enable the light. Failure of display-on
	 * also consumes the first short light wait, including on retry.
	 */
	{
		struct panel_mipi m = fixture(21);
		struct drm_panel panel = { &m, true, false };

		reports = displays = power = 0;
		fail = 2;
		assert(panel_mipi_prepare(&panel) && !power);
		assert(panel_mipi_enable(&panel) == -EIO && !displays && !reports);
		fail = 0;
		assert(!panel_mipi_prepare(&panel) && !m.start_waits);
		assert(!strcmp(m.first_source, " at prepare"));
		panel.prepared = true;
		assert(!panel_mipi_enable(&panel) && reports == 1);
		assert(m.first_wake_wait == 120 && m.first_light_wait == 120);
	}
	{
		struct panel_mipi m = fixture(21);
		struct drm_panel panel = { &m, true, true };

		now = 43;
		reports = displays = 0;
		assert(!panel_mipi_wake(&m));
		m.early = true;
		assert(!panel_mipi_prepare(&panel) && m.start_waits);
		fail = 4;
		assert(panel_mipi_enable(&panel) && !m.start_waits && !reports);
		assert(displays == 1 && !m.reported);
		fail = 0;
		assert(!panel_mipi_enable(&panel) && reports == 1 && displays == 2);
		assert(m.lit == m.woke + 40 && m.light_ready == m.lit + 120);
	}
	node.age = 121;
	assert(panel_mipi_loader_reset(&dev) < 0);
	node.age = 30;
	node.cells = 2;
	assert(panel_mipi_loader_reset(&dev) < 0);
	node.cells = 1;
	node.held = false;
	assert(panel_mipi_loader_reset(&dev) < 0);
	node.held = true;
	node.sp = false;
	assert(panel_mipi_loader_reset(&dev) < 0);
	node.sp = true;
	early_wake = false;
	assert(panel_mipi_loader_reset(&dev) < 0);
	early_wake = loader_wake_used = true;
	assert(panel_mipi_loader_reset(&dev) < 0);
	loader_wake_used = false;
	node.awake = true;
	assert(panel_mipi_loader_reset(&dev) < 0 && !panel_mipi_loader_woke(&dev, &ms));
	node.cells = 0;
	assert(panel_mipi_loader_reset(&dev) < 0 && panel_mipi_loader_woke(&dev, &ms) && ms == 30);
	return 0;
}
