/* SPDX-License-Identifier: GPL-2.0-only */
/* Included by the AXP717 battery driver. Health, uevent and diagnostic
 * reads must never acknowledge PMU_FAULT, even on the first read. */
#define AXP717_VOLTAGE_FAULTS (BIT(5) | BIT(3) | AXP717_BATT_UVLO_2_5V)

static int axp717_charge_faults(struct axp20x_batt_ps *batt)
{
	unsigned int faults;
	int ret = regmap_read(batt->regmap, AXP717_PMU_FAULT, &faults);

	if (ret)
		return ret;
	return faults & AXP717_CHARGE_FAULTS;
}

/* Check presence and VBUS_GOOD together, at the point of use. */
static int axp717_supplies_ready(struct axp20x_batt_ps *batt)
{
	const unsigned int ready = AXP717_PWR_OP_BATT_PRESENT | BIT(5);
	unsigned int reg;
	int ret = regmap_read(batt->regmap, AXP717_ON_INDICATE, &reg);

	if (ret)
		return ret;
	/* Defer during thermal regulation. */
	return (reg & (ready | BIT(1))) == ready ? 0 : -EBUSY;
}

/* Both STATUS and CHARGE_BEHAVIOUR reach the same gate. Inhibit is
 * unconditional, including after a fault-register read failure. */
static int axp717_charge(struct axp20x_batt_ps *batt, bool enable)
{
	int ret;

	mutex_lock(&batt->charge_lock);
	batt->review_mask = 0;
	if (enable) {
		ret = axp717_supplies_ready(batt);
		if (ret)
			goto out;
		ret = axp717_charge_faults(batt);
		if (ret) {
			if (ret > 0)
				ret = -EBUSY;
			goto out;
		}
	}
	ret = regmap_update_bits(batt->regmap, AXP717_MODULE_EN_CONTROL_2,
				 AXP717_CHRG_ENABLE, enable ? AXP717_CHRG_ENABLE : 0);
out:
	mutex_unlock(&batt->charge_lock);
	return ret;
}

static int axp717_voltage_sample(struct axp20x_batt_ps *batt)
{
	const unsigned int channels = BIT(0) | BIT(2) | BIT(3);
	unsigned int reg, cell, vbus, vsys;
	u8 adc[6];
	int ret;

	ret = regmap_read(batt->regmap, AXP717_MODULE_EN_CONTROL_2, &reg);
	if (ret)
		return ret;
	if (reg & AXP717_CHRG_ENABLE)
		return -EBUSY;
	ret = axp717_supplies_ready(batt);
	if (ret)
		return ret;
	ret = regmap_read(batt->regmap, AXP717_ADC_CH_EN_CONTROL, &reg);
	if (ret)
		return ret;
	if ((reg & channels) != channels)
		return -EAGAIN;
	ret = regmap_bulk_read(batt->regmap, AXP717_BATT_V_H, adc, sizeof(adc));
	if (ret)
		return ret;
	/* Dedicated channels at C4..C9, 14 bits, 1 mV per count. These are
	 * recovery margins only. Never change the PMIC protection settings. */
	cell = get_unaligned_be16(adc) & GENMASK(13, 0);
	vbus = get_unaligned_be16(adc + 2) & GENMASK(13, 0);
	vsys = get_unaligned_be16(adc + 4) & GENMASK(13, 0);
	if (cell < 3400 || cell > 4200 || vbus < 4750 || vbus > 5250 ||
	    vsys < 3400 || vsys > 4800)
		return -EAGAIN;
	return 0;
}

/* Review the policy owner's exact observation while inhibited. Require
 * two fresh samples at least a powered tick apart. Never clear a battery
 * temperature indication from a voltage sample or SoC temperature. */
static int axp717_review_faults(struct axp20x_batt_ps *batt, unsigned int mask)
{
	u64 now;
	int ret;

	mutex_lock(&batt->charge_lock);
	if (!mask || (mask & ~AXP717_VOLTAGE_FAULTS)) {
		ret = -EINVAL;
		goto forget;
	}
	ret = axp717_voltage_sample(batt);
	if (ret)
		goto forget;
	ret = axp717_charge_faults(batt);
	if (ret < 0)
		goto forget;
	if ((unsigned int)ret != mask) {
		ret = -EAGAIN;
		goto forget;
	}
	now = ktime_get_boottime_ns();
	if (batt->review_mask != mask || now - batt->review_ns > 30 * NSEC_PER_SEC) {
		batt->review_mask = mask;
		batt->review_ns = now;
	}
	if (now - batt->review_ns < 10 * NSEC_PER_SEC) {
		ret = -EAGAIN;
		goto out;
	}
	/* W1C. Never write the unmasked register or use read-modify-write. */
	ret = regmap_write(batt->regmap, AXP717_PMU_FAULT, mask);
forget:
	batt->review_mask = 0;
out:
	mutex_unlock(&batt->charge_lock);
	return ret;
}
