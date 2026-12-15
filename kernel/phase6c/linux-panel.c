// SPDX-License-Identifier: GPL-2.0-only
/* Type-check the proposed DRM interface without registering or attaching it. */
#include <drm/display/drm_dsc.h>
#include <drm/drm_connector.h>
#include <drm/drm_mipi_dsi.h>
#include <drm/drm_modes.h>
#include <drm/drm_panel.h>
#include "panel.h"

struct mock_panel {
	struct drm_panel base;
	struct berlna state;
	struct drm_dsc_config dsc;
};

static int prepare(struct drm_panel *panel)
{
	return berlna_prepare(&container_of(panel, struct mock_panel, base)->state);
}

static int unprepare(struct drm_panel *panel)
{
	return berlna_unprepare(&container_of(panel, struct mock_panel, base)->state);
}

static int get_modes(struct drm_panel *panel, struct drm_connector *connector)
{
	static const struct drm_display_mode fixed = {
		.clock = CLOCK_KHZ,
		.hdisplay = WIDTH_PX, .hsync_start = WIDTH_PX + HFP,
		.hsync_end = WIDTH_PX + HFP + HSW, .htotal = HTOTAL,
		.vdisplay = HEIGHT_PX, .vsync_start = HEIGHT_PX + VFP,
		.vsync_end = HEIGHT_PX + VFP + VSW, .vtotal = VTOTAL,
		.type = DRM_MODE_TYPE_DRIVER | DRM_MODE_TYPE_PREFERRED,
	};
	struct drm_display_mode *mode = drm_mode_duplicate(connector->dev, &fixed);

	if (!mode)
		return -ENOMEM;
	drm_mode_set_name(mode);
	drm_mode_probed_add(connector, mode);
	connector->display_info.width_mm = 69;
	connector->display_info.height_mm = 157;
	connector->display_info.bpc = INPUT_BPC;
	return 1;
}

static const struct drm_panel_funcs funcs = {
	.prepare = prepare, .unprepare = unprepare, .get_modes = get_modes,
};

/* No probe, of_match, panel_add, DSI attach or real supplier. */
static __used struct mock_panel *candidate(struct device *dev,
					  struct mipi_dsi_device *mock, struct pm6_ram *ram)
{
	struct mock_panel *m;
	int ret;

	m = devm_drm_panel_alloc(dev, struct mock_panel, base, &funcs,
				 DRM_MODE_CONNECTOR_DSI);
	if (IS_ERR(m))
		return m;
	ret = pm6_probe(&m->state.pm, ram);
	if (ret)
		return ERR_PTR(ret);
	m->dsc = (struct drm_dsc_config)BERLNA_DSC;
	mock->lanes = LANES;
	mock->channel = 0;
	mock->format = MIPI_DSI_FMT_RGB888;
	mock->mode_flags = BERLNA_FLAGS;
	mock->dsc = &m->dsc;
	return m;
}
