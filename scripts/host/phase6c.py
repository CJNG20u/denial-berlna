"""Extract verified LP packets into scratch. Never send them to a transport."""
import re
import struct
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import phase6a as gate
from phase6a import cells, require

LINEAGE = "78ec2cb07da62f0828ee33b28d98ed8a7d40d43c"
PERPETUA = "0c4e7e76fc3d54fdea38b6994f89443a24aa73b8"
PUBLIC = ("arch/arm64/boot/dts/vendor/qcom/"
          "dsi-panel-mot-tiamma-nt36672e-678-1080p-video-common.dtsi")
HASH = {
    "on": "5e3cb53e620870310e1b8f0ec5230a531a75d853c7f558b530b7221f6dec0b32",
    "off": "13a7314a83fa91a92f1f4b39bea174b3bf3b69d8cb3ebac9583353ac7deb3bc5",
}
PANEL = "/soc/qcom,mdss_mdp@ae00000/qcom,mdss_dsi_nt36672e_fhd_plus_144_video"


def source(repo, commit, path):
    # Use immutable local git objects, never a worktree's executable content.
    return subprocess.check_output(
        ["git", "--no-lazy-fetch", "--no-replace-objects", "-C", repo,
         "cat-file", "blob", commit + ":" + path],
        text=True)


def parse(raw, kind):
    packets = []
    pos = 0
    while pos < len(raw):
        require(len(raw) - pos >= 7, "short header")
        dtype, last, vc, ack, wait, size = struct.unpack_from(">5BH", raw, pos)
        pos += 7
        require((last, vc, ack) == (1, 0, 0), "packet flags")
        require(size in {0x29: (2, 3, 6), 0x15: (2,), 0x39: (3,), 5: (1,)}.get(dtype, ()),
                "packet type or length")
        require(size <= len(raw) - pos, "short payload")
        packets.append((dtype, last, vc, ack, wait, size, raw[pos:pos + size]))
        pos += size
    require(len(packets) == (46 if kind == "on" else 2), "packet count")
    require(gate.digest(raw) == HASH[kind], "payload, delay or order changed")
    return packets


def stock(raw, public):
    tree = gate.flatten(gate.Fdt(raw).root)
    gate.check_stock(tree)
    p = tree[PANEL]
    t = tree[PANEL + "/qcom,mdss-dsi-display-timings/timing@0"]
    tlmm = tree["/soc/pinctrl@f000000"]["phandle"]
    require(p["qcom,platform-reset-gpio"] == tlmm + struct.pack(">II", 44, 0), "reset")
    for name, value in {
        "panel-name": "mipi_mot_vid_tianma_1080p_dsc_678",
        "panel-type": "dsi_video_mode", "traffic-mode": "burst_mode",
        "pan-fps-update": "dfps_immediate_porch_mode_vfp",
    }.items():
        require(p["qcom,mdss-dsi-" + name] == value.encode() + b"\0", name)
    for name in ("lp11-init", "tx-eot-append", "pan-enable-dynamic-fps"):
        require(p["qcom,mdss-dsi-" + name] == b"", name)
    require(cells(p["qcom,mdss-dsi-virtual-channel-id"]) == (0,), "VC")
    require(p["qcom,tp_state_check_enable"] == b"" and
            p["qcom,mdss-dsi-no-panel-on-read-support"] == b"", "touch hold or panel read")
    require(cells(p["qcom,mdss-pan-physical-width-dimension"]) == (69,) and
            cells(p["qcom,mdss-pan-physical-height-dimension"]) == (157,), "dimensions")
    require(t["qcom,compression-mode"] == b"dsc\0" and
            t["qcom,mdss-dsc-block-prediction-enable"] == b"" and
            "qcom,mdss-dsc-version" not in t and "qcom,mdss-dsc-scr-version" not in t and
            cells(t["qcom,display-topology"]) == (1, 1, 1) and
            cells(t["qcom,default-topology-index"]) == (0,), "DSC defaults or topology")
    streams = {}
    for kind in HASH:
        name = f"qcom,mdss-dsi-{kind}-command"
        require(t[name + "-state"] == b"dsi_lp_mode\0", "LP mode")
        match, = re.findall(name + r"\s*=\s*\[([^\]]+)\]\s*;", public)
        data = bytes.fromhex(match)
        require(t[name] == data, "stock and Lineage differ")
        streams[kind] = data
        parse(data, kind)
    require(gate.digest(raw) == "bf1af45a4403889250d50598c88cdb7b55f2a8c0960a43f505a43ec1edb6abbd",
            "stock identity")
    return streams


def commands(streams):
    lines = []
    for kind, data in streams.items():
        lines.append("static const struct packet " + kind + "_table[] = {")
        for *header, payload in parse(data, kind):
            fields = ", ".join(map(str, header))
            values = ", ".join(map(str, payload))
            lines.append("{" + fields + ", {" + values + "}},")
        lines.append("};")
    return "\n".join(lines) + "\n"


def fixture(nodes):
    panel = "/dsi/panel@0"
    for path in ("/dsi", panel, "/io", "/positive", "/negative", "/gpio"):
        require(nodes[path]["status"] == b"disabled\0", "active fixture node")
    p = nodes[panel]
    require(cells(p["reg"]) == (0,) and
            p["compatible"] == b"motorola,berlna-tianma-nt36672e\0", "panel identity")
    require(cells(p["reset-gpios"]) == (*cells(nodes["/gpio"]["phandle"]), 44, 0), "reset")
    a, b = nodes["/dsi/port/endpoint"], nodes[panel + "/port/endpoint"]
    require(a["remote-endpoint"] == b["phandle"] and b["remote-endpoint"] == a["phandle"]
            and cells(a["data-lanes"]) == (0, 1, 2, 3), "DSI link")
    supplies = {(path, k): v for path, props in nodes.items()
                for k, v in props.items() if k.endswith("-supply")}
    require(supplies == {(panel, k + "-supply"): nodes[path]["phandle"] for k, path in
                         (("vddio", "/io"), ("lab", "/positive"), ("ibb", "/negative"))},
            "unexpected supply or owner")


def helpers(lineage, perpetua):
    """Project the actual pure DSC calculations into the host test's C shim."""
    def upstream(path):
        return source(perpetua, PERPETUA, path)

    h = upstream("include/drm/display/drm_dsc.h")
    enums = upstream("include/drm/display/drm_dsc_helper.h")
    p = upstream("drivers/gpu/drm/display/drm_dsc_helper.c")
    l = source(lineage, LINEAGE, "techpack/display/msm/sde_dsc_helper.c")
    # No locally reimplemented RC tables, PPS packing, or register code.
    return (h[h.index("#define DSC_NUM_BUF_RANGES"):h.index("struct drm_dsc_pps_infoframe {")]
            + enums[enums.index("enum drm_dsc_params_type"):enums.index("struct drm_printer;")]
            + p[p.index("void drm_dsc_pps_payload_pack("):
                p.index("EXPORT_SYMBOL(drm_dsc_initial_scale_value);")]
            + '\n#include "lineage-shim.h"\n' + l[l.index("#define SDE_DSC_PPS_SIZE"):])


def link_helpers(lineage, perpetua):
    """Select whole, pinned functions. All types and I/O are test doubles."""
    def function(data, signature):
        start = data.index(signature)
        return data[start:data.index("\n}", start) + 2] + "\n"

    def msm(path):
        return source(perpetua, PERPETUA, "drivers/gpu/drm/msm/" + path)

    display = source(lineage, LINEAGE, "techpack/display/msm/dsi/dsi_display.c")
    dsi = msm("dsi/dsi_host.c")
    enc = msm("disp/dpu1/dpu_encoder.c")
    plane = msm("disp/dpu1/dpu_plane.c")
    perf = msm("disp/dpu1/dpu_core_perf.c")
    rm = msm("disp/dpu1/dpu_rm.c")
    return "".join([
        function(display, "static int dsi_display_dfps_calc_front_porch("),
        function(dsi, "static unsigned long\ndsi_adjust_pclk_for_compression("),
        function(dsi, "static unsigned long dsi_get_pclk_rate("),
        function(dsi, "unsigned long dsi_byte_clk_get_rate("),
        function(dsi, "static void dsi_update_dsc_timing("),
        function(dsi, "enum drm_mode_status msm_dsi_host_check_dsc("),
        function(msm("msm_dsc_helper.h"), "static inline u32 msm_dsc_get_bytes_per_line("),
        function(dsi, "static u32 dsi_line_pclks("),
        function(rm, "static inline bool reserved_by_other("),
        function(rm, "static int _dpu_rm_pingpong_next_index("),
        function(rm, "static int _dpu_rm_pingpong_dsc_check("),
        function(rm, "static int _dpu_rm_dsc_alloc("),
        function(enc, "static u32\ndpu_encoder_dsc_initial_line_calc("),
        function(plane, "static u64 _dpu_plane_calc_bw("),
        function(plane, "static u64 _dpu_plane_calc_clk("),
        function(perf, "u64 dpu_core_perf_adjusted_mode_clk("),
    ])
