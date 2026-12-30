// SPDX-License-Identifier: GPL-2.0-or-later
/* Run the SP kernel's actual handoff checks, wake and prepare with a clock in ms. */
#include <assert.h>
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
	unsigned int reset_delay, init_delay, sleep_delay;
	s64 woke;
};
struct drm_panel { struct panel_mipi *dev; };
static s64 now;
static int resets, commands, wakes, power, fail;
#define to_panel_mipi(p) ((p)->dev)
#define flush_work(w) ((void)0)
#define regulator_bulk_enable(n, s) (fail == 1 ? -1 : (++power, 0))
#define regulator_bulk_disable(n, s) (--power)
#define PANEL_MIPI_TRANSACTION(m, body) do body while (0)
#define gpiod_set_value_cansleep(pin, level) (resets += (level))
#define trial_ms(t, d) (d)
#define wait_ms(ms) (now += (ms))
#define msleep(ms) wait_ms(ms)
#define ktime_get() now
#define ktime_to_ms(t) (t)
#define ktime_ms_delta(a, b) ((a) - (b))
#define panel_mipi_write_commands(m, d, s) (++commands, fail == 2 ? -1 : 0)
#define panel_mipi_write(m, c) (++wakes, fail == 3 ? -1 : 0)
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
			struct panel_mipi m = { age, 1, 0, 1, 120, 120, 0 };
			struct drm_panel panel = { &m };

			now = probe;
			commands = wakes = resets = power = 0;
			assert(!panel_mipi_wake(&m));
			assert(m.woke == (probe + age < 120 ? 120 - age : probe));
			m.early = true;
			assert(!panel_mipi_prepare(&panel) && now == m.woke + 120);
			assert(!resets && power == 1 && commands == 1 && wakes == 1);
			/* A subsequent prepare after power down always resets. */
			power = 0;
			assert(!panel_mipi_prepare(&panel) && resets == 1 && wakes == 2);
		}
	}
	for (int failure = 1; failure <= 3; failure++) {
		struct panel_mipi m = { 30, 1, 0, 1, 120, 120, 0 };

		now = 49;
		resets = power = 0;
		fail = failure;
		assert(panel_mipi_wake(&m) && !power && !resets);
		fail = 0;
		assert(!panel_mipi_wake(&m) && resets == 1 && power == 1);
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
