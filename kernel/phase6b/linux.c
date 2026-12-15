// SPDX-License-Identifier: GPL-2.0-only
/*
 * Linux API adapter for an explicitly supplied RAM fixture. No SPMI match,
 * regmap, IRQ request, real supply handles, or automatically created device.
 */
#include <linux/backlight.h>
#include <linux/module.h>
#include <linux/mutex.h>
#include <linux/of.h>
#include <linux/platform_device.h>
#include <linux/regulator/driver.h>
#include <linux/regulator/machine.h>
#include <linux/regulator/of_regulator.h>

#include "pm7325b.h"

struct pm6_device {
	struct mutex lock;
	struct pm6 state;
	struct pm6_ram ram;
	struct regulator_desc desc[2];
	bool vote[2];
};

static int bias_vote(struct regulator_dev *rdev, bool on)
{
	struct pm6_device *d = rdev_get_drvdata(rdev);
	int id = rdev_get_id(rdev);
	int ret = 0;

	mutex_lock(&d->lock);
	/* The regulator core aggregates its own consumers on each output.
	 * Never let late cleanup drop another owner's vote.
	 */
	if (d->vote[id] != on) {
		ret = on ? pm6_get(&d->state, id) : pm6_put(&d->state, id);
		if (!ret)
			d->vote[id] = on;
	}
	mutex_unlock(&d->lock);
	return ret;
}

static int bias_enable(struct regulator_dev *rdev)
{
	return bias_vote(rdev, true);
}

static int bias_disable(struct regulator_dev *rdev)
{
	return bias_vote(rdev, false);
}

static int bias_enabled(struct regulator_dev *rdev)
{
	struct pm6_device *d = rdev_get_drvdata(rdev);
	int enabled;

	mutex_lock(&d->lock);
	/* Reporting the common EN bit alone would skip the second vote. */
	enabled = d->vote[rdev_get_id(rdev)] || d->state.inherited;
	mutex_unlock(&d->lock);
	return enabled;
}

static const struct regulator_ops bias_ops = {
	.enable = bias_enable,
	.disable = bias_disable,
	.is_enabled = bias_enabled,
	.list_voltage = regulator_list_voltage_linear,
};

static int light_update(struct backlight_device *bl)
{
	struct pm6_device *d = bl_get_data(bl);
	int ret;

	mutex_lock(&d->lock);
	ret = pm6_brightness(&d->state, backlight_get_brightness(bl));
	mutex_unlock(&d->lock);
	return ret;
}

static int light_get(struct backlight_device *bl)
{
	struct pm6_device *d = bl_get_data(bl);
	int value;

	mutex_lock(&d->lock);
	value = d->state.brightness;
	mutex_unlock(&d->lock);
	return value;
}

static const struct backlight_ops light_ops = {
	.update_status = light_update,
	.get_brightness = light_get,
};

static int register_bias(struct device *dev, struct device_node *node,
			 struct pm6_device *d, int id)
{
	struct regulator_config cfg = { .dev = dev, .driver_data = d };
	struct regulator_desc *desc = &d->desc[id];
	struct regulation_constraints *limits;
	struct regulator_init_data *init;
	struct regulator_dev *rdev;

	desc->name = id == LAB ? "pm7325b-lab" : "pm7325b-ibb";
	desc->id = id;
	desc->type = REGULATOR_VOLTAGE;
	desc->owner = THIS_MODULE;
	desc->ops = &bias_ops;
	/* Only the validated, preconfigured magnitude is offered. */
	desc->n_voltages = 1;
	desc->fixed_uV = desc->min_uV = d->state.uv[id];
	cfg.of_node = of_get_child_by_name(node, id == LAB ? "lab" : "ibb");
	if (!cfg.of_node)
		return -EINVAL;
	init = of_get_regulator_init_data(dev, cfg.of_node, desc);
	if (!init) {
		of_node_put(cfg.of_node);
		return -EINVAL;
	}
	cfg.init_data = init;
	limits = &init->constraints;
	if (limits->min_uV != 5600000 || limits->max_uV != 6000000 ||
	    limits->always_on || limits->boot_on) {
		of_node_put(cfg.of_node);
		return -EINVAL;
	}
	limits->valid_ops_mask = REGULATOR_CHANGE_STATUS;
	rdev = devm_regulator_register(dev, desc, &cfg);
	of_node_put(cfg.of_node);
	return PTR_ERR_OR_ZERO(rdev);
}

static bool exact(struct device_node *np, const char *name, u32 expected)
{
	u32 v;

	return of_property_count_u32_elems(np, name) == 1 &&
	       !of_property_read_u32(np, name, &v) && v == expected;
}

static bool valid_fixture(struct device_node *bias, struct device_node *light)
{
	u32 strings[3], base[2];

	return bias && light && of_device_is_compatible(bias, "qcom,pm7325b-lcdb") &&
	       of_device_is_compatible(light, "qcom,pm7325b-wled") &&
	       of_property_match_string(bias, "status", "disabled") == 0 &&
	       of_property_match_string(light, "status", "disabled") == 0 &&
	       exact(bias, "reg", LCDB) &&
	       exact(bias, "qcom,power-up-delay-ms", 8) &&
	       exact(bias, "qcom,power-down-delay-ms", 8) &&
	       of_property_count_u32_elems(light, "reg") == 2 &&
	       !of_property_read_u32_array(light, "reg", base, 2) &&
	       base[0] == CTRL && base[1] == SINK &&
	       exact(light, "qcom,current-limit-microamp", 25000) &&
	       exact(light, "qcom,current-boost-limit", 1050) &&
	       exact(light, "qcom,ovp-millivolt", 23500) &&
	       exact(light, "max-brightness", MAX_LEVEL) &&
	       of_property_count_u32_elems(light, "qcom,enabled-strings") == 3 &&
	       !of_property_read_u32_array(light, "qcom,enabled-strings", strings, 3) &&
	       !strings[0] && strings[1] == 1 && strings[2] == 2;
}

static void release_mock_panel(void *data)
{
	struct pm6_device *d = data;

	mutex_lock(&d->lock);
	pm6_unprepare(&d->state);
	mutex_unlock(&d->lock);
}

static int pm6_mock_probe(struct platform_device *pdev)
{
	struct device *dev = &pdev->dev;
	const struct pm6_fixture *fixture = dev_get_platdata(dev);
	struct device_node *bias, *light;
	struct pm6_device *d;
	struct backlight_properties props = {
		.type = BACKLIGHT_RAW,
		.max_brightness = MAX_LEVEL,
		.power = BACKLIGHT_POWER_OFF,
	};
	int ret;

	if (!fixture || !dev->of_node)
		return -ENODEV;
	d = devm_kzalloc(dev, sizeof(*d), GFP_KERNEL);
	if (!d)
		return -ENOMEM;
	mutex_init(&d->lock);
	d->ram = fixture->initial;
	ret = pm6_probe(&d->state, &d->ram);
	if (ret)
		return ret;

	bias = of_get_child_by_name(dev->of_node, "regulator");
	light = of_get_child_by_name(dev->of_node, "backlight");
	ret = valid_fixture(bias, light) ? 0 : -EINVAL;
	if (!ret && fixture->simulate_scanout) {
		ret = pm6_prepare(&d->state);
		if (!ret) {
			d->state.scanout = true;
			ret = devm_add_action_or_reset(dev, release_mock_panel, d);
		}
	}
	if (!ret)
		ret = register_bias(dev, bias, d, LAB);
	if (!ret)
		ret = register_bias(dev, bias, d, IBB);
	of_node_put(bias);
	of_node_put(light);
	if (ret)
		return ret;
	props.brightness = d->state.brightness;
	if (d->state.inherited_light)
		props.power = BACKLIGHT_POWER_ON;
	/* Only the explicit RAM fixture can supply a simulated scanout. */
	return PTR_ERR_OR_ZERO(devm_backlight_device_register(dev, "pm7325b-mock",
							      dev, d, &light_ops, &props));
}

static struct platform_driver pm6_driver = {
	.probe = pm6_mock_probe,
	.driver.name = "berlna-pm6-mock",
};
module_platform_driver(pm6_driver);
MODULE_LICENSE("GPL");
