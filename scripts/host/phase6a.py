#!/usr/bin/env python3
"""Read-only host checks for berlna. Never extract or execute candidate bytes."""
import argparse
import hashlib
import json
import re
import struct
import sys
import zlib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts/firmware"))
from memory_contract import Fdt, read_regular_file, parse_fit, verify_fit_hashes

FIXTURE = ROOT / "tests/fixtures/phase5h.json"
SOC = "/soc@0/"
TLMM = SOC + "pinctrl@f100000"
RESERVED = {32, 33, 48, 49, 50, 51, 56, 57, 58, 59}
LIMIT = 128 << 20
REQUIRED = """ARM64 BLK_DEV_INITRD RD_GZIP DEVTMPFS CONFIGFS_FS USB_DWC3
USB_DWC3_QCOM USB_GADGET USB_CONFIGFS USB_CONFIGFS_ACM USB_F_ACM
USB_U_SERIAL PHY_QCOM_USB_SNPS_FEMTO_V2 PINCTRL_SC7280 SC_GCC_7280 SC_DISPCC_7280
QCOM_RPMH REGULATOR_QCOM_RPMH ARM_SMMU DRM_SIMPLEDRM FRAMEBUFFER_CONSOLE""".split()
DORMANT = "SC_GPUCC_7280 SPI_QCOM_GENI DRM_PANEL_NOVATEK_NT36672E BACKLIGHT_QCOM_WLED".split()


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def digest(data):
    return hashlib.sha256(data).hexdigest()


def flatten(root):
    nodes = {}

    def visit(node, path):
        require(path not in nodes, "duplicate node")
        nodes[path] = node.props
        for child in node.children:
            visit(child, path.rstrip("/") + "/" + child.name)
    visit(root, "/")
    return nodes


def cells(raw):
    require(len(raw) % 4 == 0, "malformed cells")
    return struct.unpack(f">{len(raw)//4}I", raw)


def check_gpio(nodes):
    tlmm = nodes[TLMM]
    require(cells(tlmm["gpio-reserved-ranges"]) == (32, 2, 48, 4, 56, 4), "TLMM ranges")
    handle, = cells(tlmm["phandle"])
    states = {p["phandle"]: path for path, p in nodes.items() if "phandle" in p}
    for path, props in nodes.items():
        if not enabled(nodes, path):
            continue
        for key, value in props.items():
            if re.fullmatch(r"pinctrl-\d+", key):
                for ref, in struct.iter_unpack(">4s", value):
                    base = states[ref]
                    if not base.startswith(TLMM + "/"):
                        continue
                    for name, state in nodes.items():
                        if name == base or name.startswith(base + "/"):
                            for pin in state.get("pins", b"").split(b"\0"):
                                if re.fullmatch(rb"gpio\d+", pin):
                                    require(int(pin[4:]) not in RESERVED, "reserved pinctrl")
            if key.endswith(("gpios", "-gpio", "interrupts-extended")):
                args = cells(value)
                if path.startswith(TLMM + "/") and "gpio-hog" in props:
                    require(not RESERVED.intersection(args[::2]), "reserved GPIO hog")
                for provider, pin in zip(args, args[1:]):
                    require(provider != handle or pin not in RESERVED, "reserved GPIO")
        if "interrupts" in props:
            ancestor = path
            while ancestor and "interrupt-parent" not in nodes[ancestor]:
                ancestor = ancestor.rpartition("/")[0]
            if ancestor and nodes[ancestor]["interrupt-parent"] == tlmm["phandle"]:
                require(not RESERVED.intersection(cells(props["interrupts"])[::2]), "reserved IRQ")


def enabled(nodes, path):
    while path:
        if nodes[path].get("status", b"okay\0") not in (b"okay\0", b"ok\0"):
            return False
        path = path.rpartition("/")[0]
    return True


def check_tree(nodes, diagnostic):
    check_gpio(nodes)
    for name in ("ufshc@1d84000", "phy@88e8000", "gpu@3d00000", "efuse@784000",
                 "display-subsystem@ae00000", "geniqup@ac0000/spi@a94000"):
        require(nodes[SOC + name].get("status") == b"disabled\0", name)
    for path, props in nodes.items():
        require("firmware-name" not in props, "unapproved firmware")
        if re.search(rb"ufs|sdhci|mmc|nvme|qspi|spi-nor|nand|wled|lcdb|novatek|dsi-",
                     props.get("compatible", b"").lower()):
            require(props.get("status") == b"disabled\0", "unapproved peripheral " + path)
    require(nodes[SOC + "watchdog@17c10000"]["status"] == b"reserved\0", "watchdog")
    gcc = nodes[SOC + "clock-controller@100000"]
    require(sorted(cells(gcc["protected-clocks"])) ==
            [166, 167, 168, 169, 171, 172, 173, 174, 175, 180, 181, 182, 184], "GCC")
    fb = nodes["/chosen/framebuffer@e1000000"]
    require(fb["status"] == (b"okay\0" if diagnostic else b"disabled\0"), "framebuffer")
    usb = nodes[SOC + "usb@a600000"]
    phy = nodes[SOC + "phy@88e3000"]
    require(usb["status"] == phy["status"] == b"okay\0" and usb["phys"] == phy["phandle"]
            and usb["dr_mode"] == b"peripheral\0", "ACM transport")
    for supply, node, uv in (("vdda-pll", "1/ldo10", 880000), ("vdda18", "1/ldo1", 1800000),
                             ("vdda33", "0/ldo2", 3072000)):
        rail = nodes[SOC + "rsc@18200000/regulators-" + node]
        require(phy.get(supply + "-supply") == rail["phandle"] and
                rail["regulator-min-microvolt"] == rail["regulator-max-microvolt"]
                == struct.pack(">I", uv), supply)
    gpu = nodes[SOC + "gpu@3d00000"]
    gmu = nodes[SOC + "gmu@3d6a000"]
    smmu = nodes[SOC + "iommu@3da0000"]
    cc = nodes[SOC + "clock-controller@3d90000"]
    rpmh = nodes[SOC + "rsc@18200000/clock-controller"]
    require(cc.get("clocks") == rpmh["phandle"] + struct.pack(">I", 0) +
            gcc["phandle"] + struct.pack(">I", 34) +
            gcc["phandle"] + struct.pack(">I", 35), "GPUCC parents")
    require(nodes[SOC + "gpu@3d00000/zap-shader"].get("memory-region") ==
            nodes["/reserved-memory/zap@8b71a000"]["phandle"], "ZAP reservation")
    require(gpu.get("qcom,gmu") == gmu["phandle"], "GMU")
    for node, streams in ((gpu, (0, 1)), (gmu, (5,))):
        require(node.get("iommus") == b"".join(smmu["phandle"] + struct.pack(">II", s, 0x400)
                                               for s in streams), "Adreno SMMU")
    for node, domains in ((gmu, (0, 1)), (smmu, (0,))):
        require(node.get("power-domains") == b"".join(cc["phandle"] + struct.pack(">I", i)
                                                     for i in domains), "GPU power")
    for node, ids in ((gmu, (5, 8, 2, 15, 11)), (smmu, (2, 11, 5, 15, 13))):
        clocks = tuple(i for h, i in struct.iter_unpack(">4sI", node["clocks"]) if h == cc["phandle"])
        require(clocks == ids, "GPUCC votes")


def check_config(text):
    options = {}
    for line in text.splitlines():
        if line.startswith("CONFIG_"):
            key, value = line[7:].split("=", 1)
            require(key not in options, "duplicate kernel option")
            options[key] = value
    for key in REQUIRED:
        require(options.get(key) == "y", "missing built-in " + key)
    for key in DORMANT:
        require(options.get(key) == "m", "changed dormant driver " + key)
    for key in ("DRM_MSM", "TOUCHSCREEN_NT36536_SPI", "SCSI_UFSHCD", "SCSI_UFS_QCOM",
                "MMC", "MTD", "BLK_DEV_NVME", "USB_CONFIGFS_MASS_STORAGE", "USB_STORAGE"):
        require(options.get(key, "n") == "n", "forbidden " + key)
    for key in ("INITRAMFS_SOURCE", "EXTRA_FIRMWARE"):
        require(options.get(key) == '""', "unreviewed " + key)


def expand_archive(data, limit=LIMIT):
    require(0 < len(data) <= limit, "compressed ramdisk budget")
    decoder = zlib.decompressobj(31)
    archive = decoder.decompress(data, limit + 1)
    require(len(archive) <= limit, "expanded ramdisk budget")
    require(decoder.eof and not decoder.unused_data, "truncated or appended gzip data")
    return archive


def check_archive(data):
    # Freeze all 5H entries including applet links, modes and file contents.
    require(digest(expand_archive(data)) == "203dbd767ecf0dc5b9e8c655d3255845de97a537ace133e0ef47fb837ee2eae1",
            "unreviewed initramfs closure")


def check_capture(data):
    fixture = json.loads(FIXTURE.read_text())
    # Match only the allowlisted fields. Never print unmatched input.
    text = data.decode("utf-8", "replace")
    for marker, us in fixture["markers"]:
        prefix = f"[{us//1000000:5}.{us%1000000:06}] BERLNA-DIAG: "
        require(prefix + marker in text, marker)
    late = fixture["late_smmu"]
    us = late["time_us"]
    for needle in (
        f'Linux (none) {fixture["kernel"]} ', f' {fixture["arch"]} GNU/Linux',
        f'soc_id {fixture["soc_id"]} machine {fixture["soc"]}',
        f'cpus 8 memtotal {fixture["memtotal_kb"]}kB',
        f'] {fixture["online"]}\n', f'cpuidle driver: {fixture["idle"]}',
        f'pm7325-thermal: {fixture["pm7325_millicelsius"]}\n',
        f'ufshc@1d84000 status={fixture["ufs"]}',
        f'display-subsystem@ae00000 status={fixture["mdss"]}',
        f'Initialized {fixture["console"]} ', 'Console: switching to colour frame buffer',
        f'DIAG-SUMMARY errors={fixture["init_errors"]} ', f'SHELL-READY {fixture["shell"]} (USB ACM)',
        f'{late["node"]}\tplatform: supplier {late["supplier"]} not ready',
        f'[{us//1000000:5}.{us%1000000:06}] arm-smmu {late["node"]}: probe with driver arm-smmu failed with error {late["errno"]}',
    ):
        require(needle in text, "missing diagnostic evidence")
    policies = re.findall(r'\] policy(\d+): .*?gov=schedutil', text)
    require(list(map(int, policies)) == fixture["schedutil_policies"], "CPU policies")
    pending = set(re.findall(r'amba (\w+)\.etm: deferred probe pending', text))
    require(len(pending) == fixture["pending_etm"], "ETM deferrals")
    require(digest(data) == "50817fd406dd5ff2fb0c12814f6f08626eb3de16c0b2d013a3660f6a101c1bb0",
            "capture identity")


def check_stock(nodes):
    """Cross-check selected electrical facts against the effective, merged DT."""
    def node(suffix):
        matches = [v for path, v in nodes.items() if path.endswith("/" + suffix)]
        require(len(matches) == 1, suffix)
        return matches[0]

    def expect(props, **values):
        for key, value in values.items():
            name = "qcom," + key.replace("_", "-")
            require(cells(props[name]) == value, name)

    pmic = "qcom,pm7325b@3/"
    wled = node(pmic + "qcom,wled@d800")
    require(cells(wled["reg"]) == (0xfb00, 0xfc00), "WLED register bases")
    expect(wled, string_cfg=(7,), fs_current_limit=(25000,), ovp=(23500,),
           boost_current_limit=(1050,), wled_bl_step_sequence=(490, 5, 2047, 6))
    bias = pmic + "qcom,lcdb@fd00"
    expect(node(bias), pwrup_delay_ms=(8,), pwrdn_delay_ms=(8,))
    primary = node("qcom,dsi-display-primary")
    panel = node("qcom,mdss_dsi_nt36672e_fhd_plus_144_video")
    power = "dsi_panel_pwr_supply_labibb"
    require(primary["qcom,dsi-default-panel"] == panel["phandle"] and
            panel["qcom,panel-supply-entries"] == node(power)["phandle"], "panel selection")
    for idx, (name, rail, low, high, delay) in enumerate((
            ("vddio", "regulator-pm8350c-l12", 1800000, 1800000, 20),
            ("lab", bias + "/ldo", 5600000, 6000000, 0),
            ("ibb", bias + "/ncp", 5600000, 6000000, 20))):
        entry = node(f"{power}/qcom,panel-supply-entry@{idx}")
        require(primary[name + "-supply"] == node(rail)["phandle"] and
                entry["qcom,supply-name"] == name.encode() + b"\0", name)
        expect(entry, supply_min_voltage=(low,), supply_max_voltage=(high,))
        require(int.from_bytes(entry.get("qcom,supply-post-on-sleep", b""), "big") == delay, name)
    for consumer, prop, rail in (
            ("qcom,mdss_dsi_ctrl0@ae94000", "vdda-1p2", "regulator-pm7325-l6"),
            ("qcom,mdss_dsi_phy0@ae94900", "vdda-0p9", "regulator-pm8350c-l10"),
            ("hsphy@88e3000", "vdd", "regulator-pm8350c-l10")):
        require(node(consumer)[prop + "-supply"] == node(rail)["phandle"], prop)
    expect(panel, mdss_dsi_reset_sequence=(1, 10, 0, 2, 1, 10), mdss_dsi_bpp=(24,),
           dsi_supported_dfps_list=(144, 120, 90, 60, 50, 48))
    require(all(f"qcom,mdss-dsi-lane-{i}-state" in panel for i in range(4)), "DSI lanes")
    timing = node("qcom,mdss_dsi_nt36672e_fhd_plus_144_video/qcom,mdss-dsi-display-timings/timing@0")
    expect(timing, mdss_dsi_panel_width=(1080,), mdss_dsi_panel_height=(2460,),
           mdss_dsi_h_front_porch=(32,), mdss_dsi_h_pulse_width=(4,), mdss_dsi_h_back_porch=(16,),
           mdss_dsi_v_front_porch=(60,), mdss_dsi_v_pulse_width=(10,), mdss_dsi_v_back_porch=(10,),
           mdss_dsi_panel_framerate=(144,), mdss_dsc_slice_width=(540,), mdss_dsc_slice_height=(20,),
           mdss_dsc_slice_per_pkt=(2,), mdss_dsc_bit_per_component=(8,), mdss_dsc_bit_per_pixel=(8,))
    touch = node("spi@a94000/novatek@0")
    require(cells(touch["novatek,swrst-n8-addr"]) == (0x3f0fe,) and
            cells(touch["novatek,spi-rd-fast-addr"]) == (0x3f310,), "touch registers")
    tlmm, = cells(node("pinctrl@f000000")["phandle"])
    require(touch["panel"] == panel["phandle"] and cells(touch["spi-max-frequency"]) == (9600000,),
            "touch panel or clock")
    for owner, key, pin, flags in ((panel, "qcom,platform-reset-gpio", 44, 0),
                                  (touch, "novatek,irq-gpio", 81, 0x2001),
                                  (touch, "novatek,reset-gpio", 105, 0)):
        require(cells(owner[key]) == (tlmm, pin, flags), key)
    expect(node("qcom,kgsl-3d0@3d00000"), chipid=(0x06030500,))


def check_bundle(directory, abl):
    import memory_contract

    art = directory / "artifacts"
    diag = directory / "UNSAFE-chainload-diag-5h"
    paths = {
        "control-dtb": art / "sm7325-motorola-berlna.dtb",
        "payload-dtb": diag / "sm7325-motorola-berlna-payload.dtb",
        "kernel": art / "Image",
        "initramfs": art / "initramfs-berlna-stage1.cpio.gz",
        "uboot": art / "u-boot-berlna-diag.bin",
        "uboot-config": art / "config-u-boot-berlna-diag",
        "fit": diag / "payload.itb",
    }
    data = {k: read_regular_file(v) for k, v in paths.items()}
    config = read_regular_file(art / "config-berlna-stage1")
    data["kernel-gz"] = read_regular_file(art / "Image.gz")
    check_config(config.decode())
    for name in ("control-dtb", "payload-dtb"):
        check_tree(flatten(Fdt(data[name]).root), name == "payload-dtb")
    check_archive(data["initramfs"])
    fit = Fdt(data["fit"])
    images = parse_fit(fit)
    verify_fit_hashes(fit, images)
    for key, name in (("kernel-1", "kernel-gz"), ("ramdisk-1", "initramfs"), ("fdt-1", "payload-dtb")):
        require(images[key].data == data[name], "FIT " + name)
    # A semantic check alone cannot rule out new nodes or alternate storage
    # paths. Freeze all unreviewed bytes, including command lines and FIT config.
    hashes = {
        "control-dtb": "7e63884287bac7f844252ec694c16ee94f22e2b4fc2160ef681ee6b30d615ac8",
        "payload-dtb": "fb8f691f4631cb02c2619d7a1a03e0b606af7e3665578744b527edcbb4294944",
        "kernel": "ce2bda4b0573763d1226bfb215fc9e4f805995c355b71fe9fced0b7411903c0d",
        "uboot": "0f403ed2de8b83d6adf1be7326aaf87013fa856df230abe8feba242ff9ae2620",
        "uboot-config": "cd47e17189a4f63961bf268543a3090346f9a6ed5ab5b4501460f7bb467e41fc",
        "fit": "b3cf057e8ff35415a222b3cecb618db810e133caa198c73b622e0b1a156ae721",
        "config": "457be80857f709fca603fa584ae12aa00920b34dab76678df03e27d447322193",
        "image": "f41bdd3a44926d0801cb1a18c63954cb6a15e81b3bdab252efba5436c8c77ae1",
    }
    data["config"] = config
    data["image"] = read_regular_file(diag / "chainload-diag-5h-UNSAFE.img")
    for name, expected in hashes.items():
        require(digest(data[name]) == expected, "unreviewed " + name)
    args = ["--abl-fdt", str(abl), "--runtime-reloc-guard"]
    for key, path in paths.items():
        args.extend(["--" + key, str(path)])
    require(memory_contract.main(args) == 0, "placement")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path, help="private 5H-format output tree")
    parser.add_argument("--abl-fdt", required=True, type=Path)
    parser.add_argument("--stock-dtb", required=True, type=Path)
    parser.add_argument("--capture", required=True, type=Path)
    args = parser.parse_args()
    stock = read_regular_file(args.stock_dtb)
    check_stock(flatten(Fdt(stock).root))
    require(digest(stock) == "bf1af45a4403889250d50598c88cdb7b55f2a8c0960a43f505a43ec1edb6abbd",
            "stock identity")
    check_capture(read_regular_file(args.capture))
    check_bundle(args.directory, args.abl_fdt)
    print("PASS Phase 6A offline evidence only. No hardware authorization.")


if __name__ == "__main__":
    try:
        main()
    except (ValueError, OSError, KeyError, struct.error, zlib.error) as error:
        sys.exit(f"FAIL {error}")
