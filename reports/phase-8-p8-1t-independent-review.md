# P8-1T independent host review at 0c140a6

**NO-GO for packaging.** Packet §10, sixth-boot report §3 and
`kernel/phase8/refgen.config` rely on an incorrect no-write assumption.

**Verified** in kernel `0c4e7e76fc3d54fdea38b6994f89443a24aa73b8`.
`fdtget -p` on the pinned thermal DTB at `/soc@0/regulator@88e7000`
shows only compatible, reg and phandle. The driver calls
`of_get_regulator_init_data` and registers SM8250 regmap enable/disable
operations (drivers/regulator/qcom-refgen-regulator.c:148–241).
Without regulator-always-on, of_regulator.c:131–134 **grants**
REGULATOR_CHANGE_STATUS. DSI bulk enable can switch an off supply on,
and unwind or power-off can switch it off (dsi_host.c:2795,2845,2870,
regulator/core.c:3159–3186,3274). With DT full constraints and the pinned
cmdline, cleanup scheduled after 30 s can disable an enabled refgen with
zero users (core.c:6812–6910), including during deferred takeover.

**Inaccessible** on host are actual rail state and panel effects. Before
approval, assess switching during takeover, failure and cleanup against
the inherited display's needs and correct the cited claims. If state
preservation is required, enforce it and review the resulting pins.

**Verified** by `tests/check-phase8-package-variant.sh 20261216T003124Z-434ceb1962b2 20261216T020458Z-60a2584eac9d-thermal`
(rc 0). Cross-variant authorization failed as intended, P8-1 stayed
unchanged and all eleven draft digests matched pins and cmdline.
Reused both 60a2584 run manifests, configs and supplier logs. Refgen is
built in only for T. The four 1 s zones map 45000 passive trips to three
CPU domains with 60000 critical trips and a 5000 ms emergency fallback.
No separate thermal blocker identified. Actual sensing, shutdown and MSM
binding remain unverified. No rebuild, owner signature, package or device access.
