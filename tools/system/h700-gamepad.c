// SPDX-License-Identifier: GPL-2.0-or-later
/*
 * RG34XX-SP input, derived from ROCKNIX singleadc joypad
 * Copyright (C) 2024 ROCKNIX (https://github.com/ROCKNIX)
 * rocknix-joypad 7647fdb0fc89cd69b284903bf7707e861df5dc7e and the
 * birdOS IRQ split in kernel/rocknix/transform-joypad-irq.py.
 *
 * The recipe pins the board tree. Keep the same identity, button codes,
 * stick calibration, radial dead zone, tuning and rumble ABI. Unlike it,
 * a press is reported on its first edge. Only releases wait for bounce.
 * A held button is read again, so a release no edge told of still arrives.
 * With dpad_stick set, the D-pad is the left stick (docs/DPAD_STICK.md).
 */
#include <linux/delay.h>
#include <linux/gpio/consumer.h>
#include <linux/hrtimer.h>
#include <linux/iio/consumer.h>
#include <linux/input.h>
#include <linux/interrupt.h>
#include <linux/module.h>
#include <linux/of.h>
#include <linux/platform_device.h>
#include <linux/pwm.h>
#include "bird-device-contract.h"

#define DRV_NAME BIRD_DEVICE_INPUT_MODULE
#define PAD_KEYS 17
#ifdef BIRD_DEVICE_NO_STICKS
#define BUTTONS (PAD_KEYS - 2)
#else
#define BUTTONS PAD_KEYS
#endif
#define AXES 4
#define LIMIT 1800
#define DEAD_ZONE 128
#define SETTLE_MS 5
#define HELD_MS 50
#define EARLY_READS 4

/* What a button's timer is waiting for. */
enum { EDGE_SETTLES, HELD_LOOK, UNSEEN_SETTLES };

struct button {
	struct gpio_desc *line;
	struct hrtimer debounce;
	struct gamepad *pad;
	int irq;
	u16 code;
	u8 early;	/* line reads the IRQ may still make for a press */
	bool down;
	bool stick;	/* this press of a D-pad button moves the left stick */
	u8 wait;	/* what the timer is for */
};

struct gamepad {
	struct input_dev *input;
	struct gpio_desc *a, *b;
	struct iio_channel *adc;
	struct button buttons[BUTTONS];
	int center[AXES];
	spinlock_t frame;
	bool active;

	struct pwm_device *motor;
	struct work_struct play;
	struct mutex control;
	spinlock_t effects;
	u16 level;
	bool opened, suspended, rumble;

	struct button *menu;
	bool dpad_stick;
	u8 stick_held;	/* D-pad directions down as a stick, one bit a button */
};

/* A real stick's circle: a diagonal is this far along each of its two axes. */
#define DIAGONAL (LIMIT * 1000 / 1414)

static unsigned int dpad_bit(u16 code)
{
	unsigned int which = code - BTN_DPAD_UP;	/* up, down, left, right */

	return which < 4 ? BIT(which) : 0;
}

static void report_dpad_stick(struct gamepad *pad)
{
	unsigned int held = pad->stick_held;
	int x = !!(held & BIT(3)) - !!(held & BIT(2));
	int y = !!(held & BIT(1)) - !!(held & BIT(0));
	int reach = x && y ? DIAGONAL : LIMIT;

	input_report_abs(pad->input, ABS_X, x * reach);
	input_report_abs(pad->input, ABS_Y, y * reach);
}

/* A D-pad press takes its form as it arrives and keeps it until its release,
 * so no change of mode can leave a direction held. It stays a D-pad while Menu
 * is down (zoom) and while a birdOS screen has the pad for itself. Call with
 * the frame lock and end the report with input_sync(). */
static void set_button(struct button *key, bool down)
{
	struct gamepad *pad = key->pad;
	unsigned int bit = dpad_bit(key->code);

	if (bit && down && !key->down)
		key->stick = pad->dpad_stick && !pad->menu->down &&
			     !rcu_access_pointer(pad->input->grab);
	key->down = down;
	if (!bit || !key->stick) {
		input_report_key(pad->input, key->code, down);
		return;
	}
	if (down) {
		pad->stick_held |= bit;
	} else {
		pad->stick_held &= ~bit;
		key->stick = false;
	}
	report_dpad_stick(pad);
}

/* The two selectors are physical address bits. Both DT GPIOs are
 * active low. Logical writes would reverse the four mux channels.
 * There is no third enable line on this board. */
static int sample(struct gamepad *pad, unsigned int axis)
{
	static const u8 channel[AXES] = { 0, 2, 1, 3 };
	unsigned int addr = channel[axis];
	int raw;

	if (gpiod_set_raw_value_cansleep(pad->a, addr >> 1) ||
	    gpiod_set_raw_value_cansleep(pad->b, addr & 1))
		return 0;
	usleep_range(10, 20);
	if (iio_read_channel_raw(pad->adc, &raw) < 0 || raw <= 0 || raw > 4095)
		return 0;
	return raw * 2;
}

/* Keep the driver's two integer roundings. All four axes have the
 * same positive and negative tuning and are inverted on this panel. */
static int scale_axis(int value, int magnitude)
{
	int projected;

	if (magnitude <= DEAD_ZONE)
		return 0;
	projected = ((LIMIT * value) / magnitude) * (magnitude - DEAD_ZONE) /
		    (LIMIT - DEAD_ZONE);
	return -clamp(projected * 70 / 100, -LIMIT, LIMIT);
}

static void report_sticks(struct gamepad *pad, bool publish)
{
	static const u8 code[AXES] = { ABS_RY, ABS_RX, ABS_Y, ABS_X };
	int value[AXES], i;
	unsigned int valid = 0;
	unsigned long flags;
	bool changed = false;

	for (i = 0; i < AXES; i += 2) {
		int x, y, magnitude;

		x = sample(pad, i);
		if (!x)
			continue;
		y = sample(pad, i + 1);
		if (!y || !pad->center[i] || !pad->center[i + 1])
			continue;
		x -= pad->center[i];
		y -= pad->center[i + 1];
		magnitude = int_sqrt(x * x + y * y);
		value[i] = scale_axis(x, magnitude);
		value[i + 1] = scale_axis(y, magnitude);
		valid |= 3U << i;
	}

	spin_lock_irqsave(&pad->frame, flags);
	for (i = 0; i < AXES; i++) {
		int old;

		/* A held D-pad direction stands in for the left stick. */
		if (!(valid & BIT(i)) || (i >= 2 && pad->stick_held))
			continue;
		old = input_abs_get_val(pad->input, code[i]);
		input_report_abs(pad->input, code[i], value[i]);
		changed |= input_abs_get_val(pad->input, code[i]) != old;
	}
	if (publish && changed)
		input_sync(pad->input);
	spin_unlock_irqrestore(&pad->frame, flags);
}

static void poll_sticks(struct input_dev *input)
{
	struct gamepad *pad = input_get_drvdata(input);

	if (READ_ONCE(pad->active))
		report_sticks(pad, true);
}

static void report_button(struct button *key, bool down)
{
	set_button(key, down);
	input_sync(key->pad->input);
}

/* While a button is down, look again in HELD_MS. A timer that an edge has
 * already queued looks sooner and stays. Call with the frame lock. */
static void check_later(struct button *key)
{
	if (hrtimer_is_queued(&key->debounce))
		return;
	key->wait = HELD_LOOK;
	hrtimer_start(&key->debounce, ms_to_ktime(HELD_MS), HRTIMER_MODE_REL);
}

/* The line has been quiet for SETTLE_MS. Report where it settled. Or a held
 * button is due for a look: an edge can be lost, and after a lost release
 * nothing else would ever read the line again. Another core can take an edge
 * while this one waits for the lock. The timer is then queued afresh, and
 * that run reads the line once it has been quiet. */
static enum hrtimer_restart debounce(struct hrtimer *timer)
{
	struct button *key = container_of(timer, struct button, debounce);
	struct gamepad *pad = key->pad;
	unsigned long flags;
	bool settle = false;
	int down;
	u8 wait;

	spin_lock_irqsave(&pad->frame, flags);
	if (pad->active && !hrtimer_is_queued(timer)) {
		wait = key->wait;
		key->wait = EDGE_SETTLES;
		down = gpiod_get_value(key->line);
		if (wait == HELD_LOOK && !down && key->down) {
			/* No edge told of this. Read it once more. */
			key->wait = UNSEEN_SETTLES;
			settle = true;
		} else if (down >= 0 && down != key->down) {
			/* Rare enough to log: only the look found it. */
			if (wait == UNSEEN_SETTLES)
				dev_info_ratelimited(&pad->input->dev,
						     "button %u let go with no edge\n",
						     key->code);
			report_button(key, down);
			key->early = 0;
			/* A late release bounce must not look like a new
			 * press. Stay quiet once more before trusting an edge. */
			settle = !down;
		} else if (!down) {
			key->early = EARLY_READS;
		}
		if (settle)
			hrtimer_start(&key->debounce, ms_to_ktime(SETTLE_MS),
				      HRTIMER_MODE_REL);
		else if (key->down)
			check_later(key);
	}
	spin_unlock_irqrestore(&pad->frame, flags);
	return HRTIMER_NORESTART;
}

/* Report a press at once when the line was quiet and really reads down.
 * A bounce in a held button must not release it, so releases always wait
 * for the timer. That also keeps every press visible for SETTLE_MS.
 * Reading an H616 IRQ line switches its mux for a moment, which can hide
 * an edge. The timer starts after the read and settles that, and while the
 * button stays down it keeps looking. The read limit stops a noisy line
 * from keeping us here. */
static irqreturn_t button_irq(int irq, void *data)
{
	struct button *key = data;
	struct gamepad *pad = key->pad;
	unsigned long flags;

	spin_lock_irqsave(&pad->frame, flags);
	if (pad->active) {
		if (!key->down && key->early) {
			key->early--;
			if (gpiod_get_value(key->line) > 0)
				report_button(key, true);
		}
		key->wait = EDGE_SETTLES;
		hrtimer_start(&key->debounce, ms_to_ktime(SETTLE_MS),
			      HRTIMER_MODE_REL);
	}
	spin_unlock_irqrestore(&pad->frame, flags);
	return IRQ_HANDLED;
}

static void reconcile(struct gamepad *pad, bool initial)
{
	unsigned long flags;
	bool changed = false;
	int i;

	spin_lock_irqsave(&pad->frame, flags);
	/* A first look starts afresh: nothing is held from before the close. */
	if (initial && pad->stick_held) {
		pad->stick_held = 0;
		report_dpad_stick(pad);
		for (i = 0; i < BUTTONS; i++) {
			pad->buttons[i].down = false;
			pad->buttons[i].stick = false;
		}
	}
	for (i = 0; i < BUTTONS; i++) {
		struct button *key = &pad->buttons[i];
		int down = gpiod_get_value(key->line);

		if (down < 0) {
			if (!initial)
				continue;
			down = 0;
		}
		if (initial || down != key->down) {
			set_button(key, down);
			key->early = down ? 0 : EARLY_READS;
			changed = true;
		}
		if (pad->active && key->down)
			check_later(key);
	}
	if (changed)
		input_sync(pad->input);
	spin_unlock_irqrestore(&pad->frame, flags);
}

/* Memless FF can call us from a timer with the input event lock held.
 * Only the work item touches a sleeping PWM. Control operations close
 * the gate before draining it, without sharing a mutex with the worker. */
static void play_motor(struct work_struct *work)
{
	struct gamepad *pad = container_of(work, struct gamepad, play);
	struct pwm_state state;
	u16 level = READ_ONCE(pad->level);

	if (!level) {
		pwm_disable(pad->motor);
		return;
	}
	pwm_get_state(pad->motor, &state);
	pwm_set_relative_duty_cycle(&state, level, 0xffff);
	state.enabled = true;
	if (pwm_apply_might_sleep(pad->motor, &state))
		dev_err_ratelimited(&pad->input->dev, "failed to update rumble\n");
}

static int play_effect(struct input_dev *input, void *unused, struct ff_effect *effect)
{
	struct gamepad *pad = input_get_drvdata(input);
	unsigned long flags;

	if (effect->type != FF_RUMBLE)
		return 0;
	spin_lock_irqsave(&pad->effects, flags);
	if (pad->rumble && pad->opened) {
		WRITE_ONCE(pad->level, effect->u.rumble.strong_magnitude ?:
				       effect->u.rumble.weak_magnitude);
		if (!pad->suspended)
			schedule_work(&pad->play);
	}
	spin_unlock_irqrestore(&pad->effects, flags);
	return 0;
}

static void drain_motor(struct gamepad *pad)
{
	cancel_work_sync(&pad->play);
	pwm_disable(pad->motor);
}

static ssize_t rumble_enable_show(struct device *dev, struct device_attribute *attr,
				  char *buf)
{
	struct gamepad *pad = dev_get_drvdata(dev);

	return sysfs_emit(buf, "%u\n", READ_ONCE(pad->rumble));
}

static ssize_t rumble_enable_store(struct device *dev, struct device_attribute *attr,
				   const char *buf, size_t count)
{
	struct gamepad *pad = dev_get_drvdata(dev);
	unsigned long flags;
	bool enabled;
	int err = kstrtobool(buf, &enabled);

	if (err)
		return err;
	mutex_lock(&pad->control);
	spin_lock_irqsave(&pad->effects, flags);
	WRITE_ONCE(pad->rumble, enabled);
	if (!enabled)
		WRITE_ONCE(pad->level, 0);
	spin_unlock_irqrestore(&pad->effects, flags);
	if (!enabled)
		drain_motor(pad);
	mutex_unlock(&pad->control);
	return count;
}
static DEVICE_ATTR_RW(rumble_enable);

static ssize_t dpad_stick_show(struct device *dev, struct device_attribute *attr,
			       char *buf)
{
	struct gamepad *pad = dev_get_drvdata(dev);

	return sysfs_emit(buf, "%u\n", READ_ONCE(pad->dpad_stick));
}

static ssize_t dpad_stick_store(struct device *dev, struct device_attribute *attr,
				const char *buf, size_t count)
{
	struct gamepad *pad = dev_get_drvdata(dev);
	unsigned long flags;
	bool stick;
	int err = kstrtobool(buf, &stick);

	if (err)
		return err;
	spin_lock_irqsave(&pad->frame, flags);
	WRITE_ONCE(pad->dpad_stick, stick);
	spin_unlock_irqrestore(&pad->frame, flags);
	return count;
}
static DEVICE_ATTR_RW(dpad_stick);

/* 0 on a handheld without sticks, such as the RG SP. */
static ssize_t sticks_show(struct device *dev, struct device_attribute *attr,
			   char *buf)
{
	struct gamepad *pad = dev_get_drvdata(dev);

	return sysfs_emit(buf, "%u\n", pad->adc ? 1 : 0);
}
static DEVICE_ATTR_RO(sticks);

static struct attribute *gamepad_attrs[] = {
	&dev_attr_dpad_stick.attr,
	&dev_attr_sticks.attr,
	&dev_attr_rumble_enable.attr,
	NULL
};
ATTRIBUTE_GROUPS(gamepad);

static void buttons(struct gamepad *pad, bool active)
{
	unsigned long flags;
	int i;

	if (pad->active == active)
		return;
	spin_lock_irqsave(&pad->frame, flags);
	WRITE_ONCE(pad->active, active);
	spin_unlock_irqrestore(&pad->frame, flags);
	if (active) {
		for (i = 0; i < BUTTONS; i++)
			enable_irq(pad->buttons[i].irq);
		/* Close the sample-to-enable window. */
		reconcile(pad, false);
	} else {
		for (i = 0; i < BUTTONS; i++)
			disable_irq(pad->buttons[i].irq);
		for (i = 0; i < BUTTONS; i++)
			hrtimer_cancel(&pad->buttons[i].debounce);
	}
}

static int gamepad_open(struct input_dev *input)
{
	struct gamepad *pad = input_get_drvdata(input);
	unsigned long flags;
	int i;

	mutex_lock(&pad->control);
	if (pad->adc) {
		for (i = 0; i < AXES; i++) {
			int center = sample(pad, i);

			if (!center)
				center = sample(pad, i);
			if (center)
				pad->center[i] = center;
		}
		report_sticks(pad, false);
	}
	reconcile(pad, true);
	spin_lock_irqsave(&pad->effects, flags);
	pad->opened = true;
	spin_unlock_irqrestore(&pad->effects, flags);
	buttons(pad, !pad->suspended);
	mutex_unlock(&pad->control);
	return 0;
}

static void gamepad_close(struct input_dev *input)
{
	struct gamepad *pad = input_get_drvdata(input);
	unsigned long flags;

	mutex_lock(&pad->control);
	spin_lock_irqsave(&pad->effects, flags);
	pad->opened = false;
	WRITE_ONCE(pad->level, 0);
	spin_unlock_irqrestore(&pad->effects, flags);
	buttons(pad, false);
	drain_motor(pad);
	mutex_unlock(&pad->control);
}

static int gamepad_suspend(struct device *dev)
{
	struct gamepad *pad = dev_get_drvdata(dev);
	unsigned long flags;

	mutex_lock(&pad->control);
	spin_lock_irqsave(&pad->effects, flags);
	pad->suspended = true;
	spin_unlock_irqrestore(&pad->effects, flags);
	buttons(pad, false);
	drain_motor(pad);
	mutex_unlock(&pad->control);
	return 0;
}

static int gamepad_resume(struct device *dev)
{
	struct gamepad *pad = dev_get_drvdata(dev);
	unsigned long flags;

	mutex_lock(&pad->control);
	buttons(pad, pad->opened);
	spin_lock_irqsave(&pad->effects, flags);
	pad->suspended = false;
	if (pad->opened && pad->rumble && pad->level)
		schedule_work(&pad->play);
	spin_unlock_irqrestore(&pad->effects, flags);
	mutex_unlock(&pad->control);
	return 0;
}
static DEFINE_SIMPLE_DEV_PM_OPS(gamepad_pm, gamepad_suspend, gamepad_resume);

static int setup_buttons(struct device *dev, struct gamepad *pad)
{
	unsigned int i = 0;

#ifdef BIRD_DEVICE_NO_STICKS
	/* Keep the input identity. The upstream tree names two unwired
	 * switches whose edges can interrupt a Menu press. */
	input_set_capability(pad->input, EV_KEY, BTN_THUMBL);
	input_set_capability(pad->input, EV_KEY, BTN_THUMBR);
#endif
	device_for_each_child_node_scoped(dev, child) {
		struct button *key;
		const char *label;
		u32 code;
		int err;

		if (i >= PAD_KEYS ||
		    fwnode_property_read_string(child, "label", &label) ||
		    fwnode_property_read_u32(child, "linux,code", &code) ||
		    code > KEY_MAX)
			return -EINVAL;

#ifdef BIRD_DEVICE_NO_STICKS
		if (code == BTN_THUMBL || code == BTN_THUMBR)
			continue;
		if (i >= BUTTONS || test_bit(code, pad->input->keybit))
			return -EINVAL;
#endif
		key = &pad->buttons[i++];
		key->line = devm_fwnode_gpiod_get(dev, child, NULL, GPIOD_IN, label);
		if (IS_ERR(key->line))
			return PTR_ERR(key->line);
		if (gpiod_cansleep(key->line))
			return -EINVAL;
		key->pad = pad;
		key->code = code;
		if (code == BTN_MODE)
			pad->menu = key;
		key->irq = gpiod_to_irq(key->line);
		if (key->irq < 0)
			return key->irq;
		hrtimer_setup(&key->debounce, debounce, CLOCK_MONOTONIC, HRTIMER_MODE_REL);
		err = devm_request_irq(dev, key->irq, button_irq,
				       IRQF_TRIGGER_RISING | IRQF_TRIGGER_FALLING |
				       IRQF_NO_AUTOEN, label, key);
		if (err)
			return err;
		input_set_capability(pad->input, EV_KEY, key->code);
	}
	return i == BUTTONS && pad->menu ? 0 : -EINVAL;
}

static int setup_sticks(struct device *dev, struct gamepad *pad)
{
	enum iio_chan_type type;
	int err;

	/* Programs know the pad by its four axes, so it has them without sticks too. */
	input_set_abs_params(pad->input, ABS_X, -LIMIT, LIMIT, 32, 32);
	input_set_abs_params(pad->input, ABS_Y, -LIMIT, LIMIT, 32, 32);
	input_set_abs_params(pad->input, ABS_RX, -LIMIT, LIMIT, 32, 32);
	input_set_abs_params(pad->input, ABS_RY, -LIMIT, LIMIT, 32, 32);

	pad->adc = devm_iio_channel_get(dev, "amux_adc");
	if (IS_ERR(pad->adc)) {
		err = PTR_ERR(pad->adc);
		if (device_property_present(dev, "io-channels"))
			return err;
		/* The RG SP has no sticks (sun50i-h700-bird-rg-sp.dts).
		 * Its axes rest at 0 and nothing is polled. */
		pad->adc = NULL;
		return 0;
	}
	if (iio_get_channel_type(pad->adc, &type) || type != IIO_VOLTAGE)
		return -EINVAL;

	pad->a = devm_gpiod_get(dev, "amux-a", GPIOD_ASIS);
	if (IS_ERR(pad->a))
		return PTR_ERR(pad->a);
	err = gpiod_direction_output_raw(pad->a, 0);
	if (err)
		return err;
	pad->b = devm_gpiod_get(dev, "amux-b", GPIOD_ASIS);
	if (IS_ERR(pad->b))
		return PTR_ERR(pad->b);
	err = gpiod_direction_output_raw(pad->b, 0);
	if (err)
		return err;

	err = input_setup_polling(pad->input, poll_sticks);
	if (err)
		return err;
	/* Poll work sleeps in whole ticks and one more, so at 300 Hz a
	 * request for 10 ms scanned every 13.3. This is the shortest, 6.7.
	 * Users may slow it to 10 or pause it at 0 through sysfs. */
	input_set_poll_interval(pad->input, 3);
	input_set_max_poll_interval(pad->input, 10);
	return 0;
}

static int gamepad_probe(struct platform_device *pdev)
{
	struct device *dev = &pdev->dev;
	struct gamepad *pad;
	struct input_dev *input;
	struct pwm_state state;
	int err;

	static_assert(BIRD_DEVICE_INPUT_BUS == BUS_HOST);
	static_assert(BIRD_DEVICE_INPUT_ABS_BITMAP ==
		      (BIT(ABS_X) | BIT(ABS_Y) | BIT(ABS_RX) | BIT(ABS_RY)));
	static_assert(BIRD_DEVICE_INPUT_EV_BITMAP ==
		      (BIT(EV_SYN) | BIT(EV_KEY) | BIT(EV_ABS) | BIT(EV_FF)));
	pad = devm_kzalloc(dev, sizeof(*pad), GFP_KERNEL);
	if (!pad)
		return -ENOMEM;
	input = devm_input_allocate_device(dev);
	if (!input)
		return -ENOMEM;

	pad->input = input;
	platform_set_drvdata(pdev, pad);
	input_set_drvdata(input, pad);
	input->name = BIRD_DEVICE_INPUT_NAME;
	input->phys = DRV_NAME "/input0";
	input->id.bustype = BUS_HOST;
	input->id.vendor = BIRD_DEVICE_INPUT_VENDOR;
	input->id.product = BIRD_DEVICE_INPUT_PRODUCT;
	input->id.version = BIRD_DEVICE_INPUT_VERSION;
	input->open = gamepad_open;
	input->close = gamepad_close;
	mutex_init(&pad->control);
	spin_lock_init(&pad->effects);
	spin_lock_init(&pad->frame);

	err = setup_sticks(dev, pad);
	if (err)
		return dev_err_probe(dev, err, "analog mux\n");
	err = setup_buttons(dev, pad);
	if (err)
		return dev_err_probe(dev, err, "buttons\n");

	/* Finish PWM setup before publishing the input device. ff-memless
	 * frees its private argument on destroy. The pad is devres-owned. */
	pad->motor = devm_pwm_get(dev, "enable");
	if (IS_ERR(pad->motor))
		return dev_err_probe(dev, PTR_ERR(pad->motor), "rumble\n");
	pwm_init_state(pad->motor, &state);
	state.enabled = false;
	err = pwm_apply_might_sleep(pad->motor, &state);
	if (err)
		return err;
	INIT_WORK(&pad->play, play_motor);
	pad->rumble = BIRD_DEVICE_RUMBLE_DEFAULT_ENABLED;
	input_set_capability(input, EV_FF, FF_RUMBLE);
	err = input_ff_create_memless(input, NULL, play_effect);
	if (err)
		return err;
	return input_register_device(input);
}

static const struct of_device_id gamepad_match[] = {
	{ .compatible = DRV_NAME },
	{}
};
MODULE_DEVICE_TABLE(of, gamepad_match);

static struct platform_driver gamepad_driver = {
	.probe = gamepad_probe,
	.driver = {
		.name = DRV_NAME,
		.pm = pm_sleep_ptr(&gamepad_pm),
		.dev_groups = gamepad_groups,
		.of_match_table = gamepad_match,
	},
};

/* Match the verified built-in registration order. */
static int __init gamepad_init(void)
{
	return platform_driver_register(&gamepad_driver);
}
late_initcall(gamepad_init);

MODULE_DESCRIPTION("RG34XX-SP H700 gamepad");
MODULE_LICENSE("GPL");
MODULE_ALIAS("platform:" DRV_NAME);
