/* SPDX-License-Identifier: GPL-2.0-only */
/* P8-1T diagnostic build only. Included after adc5_read(). No user API. */
static void berlna_adc_config(struct adc5_chip *adc, const char *phase)
{
	u8 sid, cfg[4];
	int ret;

	ret = adc5_read(adc, ADC_APP_SID, &sid, 1);
	if (!ret)
		ret = adc5_read(adc, ADC5_USR_DIG_PARAM, cfg, sizeof(cfg));
	if (ret) {
		dev_info(adc->dev, "BERLNA-ADC %s config unavailable rc=%d\n", phase, ret);
		return;
	}

	dev_info(adc->dev, "BERLNA-ADC %s sid=%02x dig=%02x avg=%02x mux=%02x settle=%02x\n",
		 phase, sid, cfg[0], cfg[1], cfg[2], cfg[3]);
}

/* PM7325B GPIO2 only. No device_add, pinctrl, write, scan or retry.
 * Reject unknown hardware before accessing the three configuration bytes.
 */
static void berlna_adc_probe_snapshot(struct adc5_chip *adc)
{
	struct device *parent = adc->dev->parent;
	struct spmi_device *pmk, *target;
	u8 id[2], mode, pull, enable;
	int ret;

	if (adc->base != 0x3100 || !of_machine_is_compatible("motorola,berlna") ||
	    !of_device_is_compatible(adc->dev->of_node, "qcom,spmi-adc7") ||
	    !of_device_is_compatible(parent->of_node, "qcom,pmk8350"))
		return;

	adc->berlna_diag = true;
	berlna_adc_config(adc, "inherited");
	pmk = spmi_find_device_by_of_node(parent->of_node);
	if (!pmk || &pmk->dev != parent || pmk->usid != 0) {
		spmi_device_put(pmk);
		dev_info(adc->dev, "BERLNA-ADC gpio2 unavailable parent\n");
		return;
	}
	target = spmi_device_alloc(pmk->ctrl);
	spmi_device_put(pmk);
	if (!target) {
		dev_info(adc->dev, "BERLNA-ADC gpio2 unavailable allocation\n");
		return;
	}
	target->usid = 3;
	ret = spmi_ext_register_readl(target, 0x8904, id, sizeof(id));
	if (ret)
		goto out;
	if (id[0] != 0x10 || (id[1] != 0x01 && id[1] != 0x05 &&
			      id[1] != 0x09 && id[1] != 0x0d &&
			      id[1] != 0x10 && id[1] != 0x11)) {
		dev_info(adc->dev, "BERLNA-ADC gpio2 unknown type=%02x subtype=%02x\n",
			 id[0], id[1]);
		goto out;
	}
	ret = spmi_ext_register_readl(target, 0x8940, &mode, 1);
	if (!ret)
		ret = spmi_ext_register_readl(target, 0x8942, &pull, 1);
	if (!ret)
		ret = spmi_ext_register_readl(target, 0x8946, &enable, 1);
	if (!ret)
		dev_info(adc->dev, "BERLNA-ADC gpio2 type=%02x subtype=%02x mode=%02x pull=%02x enable=%02x\n",
			 id[0], id[1], mode, pull, enable);
out:
	if (ret)
		dev_info(adc->dev, "BERLNA-ADC gpio2 unavailable rc=%d\n", ret);
	spmi_device_put(target);
}

/* Under adc->lock, after the driver's normal result read. Never dereference
 * a failed result, never change the return code or trigger another sample.
 */
static void berlna_adc_sample(struct adc5_chip *adc, struct adc5_channel_prop *prop,
			       int ret, u8 status, const u16 *raw)
{
	unsigned int i, channel = (prop->sid << 8) | prop->channel;

	if (!adc->berlna_diag)
		return;
	switch (channel) {
	case 0x044: i = 0; break;
	case 0x144: i = 1; break;
	case 0x146: i = 2; break;
	case 0x34b: i = 3; break;
	default: return;
	}
	if (adc->berlna_count[i] >= 2)
		return;
	adc->berlna_count[i]++;
	if (ret) {
		dev_info(adc->dev, "BERLNA-ADC channel=%03x attempt=%u rc=%d\n",
			 channel, adc->berlna_count[i], ret);
		return;
	}
	dev_info(adc->dev, "BERLNA-ADC channel=%03x attempt=%u status=%02x raw=%u\n",
		 channel, adc->berlna_count[i], status, *raw);
	if (channel == 0x34b)
		berlna_adc_config(adc, "post-charge");
}
