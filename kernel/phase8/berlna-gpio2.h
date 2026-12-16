/* SPDX-License-Identifier: GPL-2.0-only */
/* P8-1T-GPIO only. The berlna SID 3 mapping is board-specific.
 * Caller has checked the ADC parent, controller and read the GPIO2
 * signature. No retries or fallback writes, even on ambiguous failure.
 */
static int berlna_gpio2_unbias(struct adc5_chip *adc, struct spmi_device *target,
			       const u8 id[2],
			       u8 mode, u8 pull, u8 enable)
{
	unsigned int i, matches = 0;
	u8 after[2], value, expected;
	int ret;

	for (i = 0; i < adc->nchannels; i++)
		if (adc->chan_props[i].sid == 3 && adc->chan_props[i].channel == 0x4b)
			matches++;
	if (matches != 1 || target->usid != 3 || id[0] != 0x10 || id[1] != 0x11 ||
	    mode != 0 || pull != 0x04 || enable != 0x80)
		return -ENODEV;

	/* DIG_PULL_CTL[2:0] only. Recheck the full byte immediately before
	 * writing. SPMI provides no atomic compare-and-exchange here.
	 */
	ret = spmi_ext_register_readl(target, 0x8942, &value, 1);
	if (ret || value != pull)
		return ret ? ret : -EIO;
	expected = (value & ~0x07) | 0x05;
	ret = spmi_ext_register_writel(target, 0x8942, &expected, 1);
	if (ret)
		return ret;

	ret = spmi_ext_register_readl(target, 0x8942, &value, 1);
	if (ret || value != expected)
		return ret ? ret : -EIO;
	ret = spmi_ext_register_readl(target, 0x8904, after, sizeof(after));
	if (ret || after[0] != id[0] || after[1] != id[1])
		return ret ? ret : -EIO;
	ret = spmi_ext_register_readl(target, 0x8940, &value, 1);
	if (ret || value != mode)
		return ret ? ret : -EIO;
	ret = spmi_ext_register_readl(target, 0x8946, &value, 1);
	if (ret || value != enable)
		return ret ? ret : -EIO;
	return 0;
}
