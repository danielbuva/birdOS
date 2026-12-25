// SPDX-License-Identifier: GPL-2.0-or-later
/* A stand-in for the H700 lines, mux ADC and motor in a virtual machine, so
 * the real gamepad driver runs on the real input core, IRQs and timers.
 * Write "LINE LEVEL" to drive a line and a raw sample to move every axis.
 * Reading sample gives the number of conversions so far. */
#include <linux/delay.h>
#include <linux/gpio/driver.h>
#include <linux/iio/iio.h>
#include <linux/interrupt.h>
#include <linux/irq_sim.h>
#include <linux/irqdomain.h>
#include <linux/mod_devicetable.h>
#include <linux/module.h>
#include <linux/platform_device.h>
#include <linux/pwm.h>

#define LINES 19
static struct irq_domain *irqs;
static unsigned long levels, hidden;
static int sample = 2000;
static unsigned int reads;

/* The H616 switches a pin from interrupt to input to read it, and an edge can
 * be missed meanwhile. A hidden line changes while it is next read: the read
 * still gets the old level and no interrupt follows. */
static int line_get(struct gpio_chip *chip, unsigned int i)
{
	int value = test_bit(i, &levels);

	if (test_and_clear_bit(i, &hidden))
		change_bit(i, &levels);
	return value;
}

static int line_set(struct gpio_chip *chip, unsigned int i, int value)
{
	assign_bit(i, &levels, value);
	return 0;
}

static int line_input(struct gpio_chip *chip, unsigned int i)
{
	return 0;
}

static int line_irq(struct gpio_chip *chip, unsigned int i)
{
	return irq_create_mapping(irqs, i);
}

static struct gpio_chip lines = {
	.label = "gamepad-bench", .owner = THIS_MODULE, .base = -1, .ngpio = LINES,
	.get = line_get, .set = line_set, .direction_input = line_input,
	.direction_output = line_set, .to_irq = line_irq,
};

static int adc_read(struct iio_dev *dev, const struct iio_chan_spec *chan,
		    int *value, int *unused, long mask)
{
	usleep_range(20, 40);
	reads++;
	*value = READ_ONCE(sample);
	return IIO_VAL_INT;
}
static const struct iio_info adc_info = { .read_raw = adc_read };
static const struct iio_chan_spec adc_channel = {
	.type = IIO_VOLTAGE, .indexed = 1, .info_mask_separate = BIT(IIO_CHAN_INFO_RAW),
};

static int motor_apply(struct pwm_chip *chip, struct pwm_device *pwm,
		       const struct pwm_state *state)
{
	return 0;
}
static const struct pwm_ops motor_ops = { .apply = motor_apply };

static ssize_t line_store(struct device *dev, struct device_attribute *attr,
			  const char *buf, size_t count)
{
	unsigned int i, level;

	if (sscanf(buf, "%u %u", &i, &level) != 2 || i >= LINES || level > 1)
		return -EINVAL;
	if (test_bit(i, &levels) == level)
		return count;
	assign_bit(i, &levels, level);
	irq_set_irqchip_state(irq_find_mapping(irqs, i), IRQCHIP_STATE_PENDING, true);
	return count;
}
static DEVICE_ATTR_WO(line);

static ssize_t hide_store(struct device *dev, struct device_attribute *attr,
			  const char *buf, size_t count)
{
	unsigned int i;

	if (kstrtouint(buf, 0, &i) || i >= LINES)
		return -EINVAL;
	set_bit(i, &hidden);
	return count;
}
static DEVICE_ATTR_WO(hide);

static ssize_t sample_store(struct device *dev, struct device_attribute *attr,
			    const char *buf, size_t count)
{
	int err = kstrtoint(buf, 0, &sample);

	return err ?: count;
}

static ssize_t sample_show(struct device *dev, struct device_attribute *attr, char *buf)
{
	return sysfs_emit(buf, "%u\n", reads);
}
static DEVICE_ATTR_RW(sample);

static struct attribute *bench_attrs[] = {
	&dev_attr_line.attr, &dev_attr_hide.attr, &dev_attr_sample.attr, NULL
};
ATTRIBUTE_GROUPS(bench);

static int bench_probe(struct platform_device *pdev)
{
	struct device *dev = &pdev->dev;
	struct pwm_chip *motor = devm_pwmchip_alloc(dev, 1, 0);
	struct iio_dev *adc = devm_iio_device_alloc(dev, 0);
	int err;

	if (IS_ERR(motor))
		return PTR_ERR(motor);
	if (!adc)
		return -ENOMEM;
	irqs = devm_irq_domain_create_sim(dev, dev_fwnode(dev), LINES);
	if (IS_ERR(irqs))
		return PTR_ERR(irqs);
	lines.parent = dev;
	err = devm_gpiochip_add_data(dev, &lines, NULL);
	if (err)
		return err;
	motor->ops = &motor_ops;
	err = devm_pwmchip_add(dev, motor);
	if (err)
		return err;
	adc->name = "gamepad-bench";
	adc->info = &adc_info;
	adc->channels = &adc_channel;
	adc->num_channels = 1;
	return devm_iio_device_register(dev, adc);
}

static const struct of_device_id bench_match[] = {
	{ .compatible = "bird,gamepad-bench" },
	{}
};
static struct platform_driver bench_driver = {
	.probe = bench_probe,
	.driver = { .name = "gamepad-bench", .of_match_table = bench_match,
		    .dev_groups = bench_groups },
};
builtin_platform_driver(bench_driver);
