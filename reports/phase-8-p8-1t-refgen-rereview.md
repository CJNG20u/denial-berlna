# P8-1T refgen lifecycle re-review at cbdc312

**Reviewer:** Claude Code. It reviews Codex's correction (`regulator-always-on` on
the DSI refgen) and the revised P8-1T pins. It does not re-review its own earlier
P8-1T work. Codex reviewed that work at 0c140a6
([review](phase-8-p8-1t-independent-review.md)).

**Verdict: PASS for P8-1T host packaging.** This is not approval to boot. The
owner signs the review record, runs `package` and gives written approval per
operation (AGENTS.md §1).

## Regulator behavior

**Verified** in pinned Perpetua `0c4e7e76fc3d54fdea38b6994f89443a24aa73b8`:

- `of_regulator.c:131–134`: with `regulator-always-on`, `always_on` is set and
  `REGULATOR_CHANGE_STATUS` is **not** granted.
- `core.c:1662–1697` (`set_machine_constraints`): an always-on regulator calls
  `_regulator_do_enable` at registration and gets `use_count++`. Refgen has no
  supply, so the supply branch does not run.
- `qcom-refgen-regulator.c:148–161`: the SM8250 fallback (the berlna node is
  `qcom,sc7280-refgen-regulator`, `qcom,sm8250-refgen-regulator`) uses
  `regulator_enable_regmap` on register 0x80, bit 0. MMIO regmap has no
  `reg_update_bits`, so `regmap.c:3264–3281` reads, modifies and writes only if
  the value changes. If ABL left refgen on, nothing is written. If it was off,
  bit 0 is set at probe, before DSI.
- `core.c:3159–3186` (enable): `use_count` is never 0 after registration, so a
  DSI enable takes no register path.
- `core.c:3270–3271` (disable): the last-user disable requires
  `!always_on`. A DSI bulk disable on unwind or power-off cannot switch refgen off.
- `core.c:6816–6817` (`regulator_late_cleanup`): always-on regulators are
  skipped.
- `drivers/gpu/drm/msm/dsi`: no `regulator_force_disable` call (grep).

The fix addresses all three paths that Codex's NO-GO named: switching on enable,
unwind or power-off disable, and the 30 s unused-regulator cleanup.

## Artifacts

**Verified** on the host. No kernel build and no device access.

| Check | Result |
|---|---|
| Run `20261216T023300Z-60a2584eac9d-refgen` against `…-60a2584eac9d-thermal` | `UNREVIEWED-Image`, `config-phase8`, `System.map` and masked build-ID byte-identical. Image `353ed214…` |
| Decompiled DTB diff (`dtc -s`), both thermal compositions | Exactly one added line each: `regulator-always-on;` in `regulator@88e7000` |
| DTBs rebuilt from the committed sources (cpp and dtc as in `check-phase8-thermal.sh`) | Byte-identical to both run DTBs. Display-thermal `daf2c522…` |
| `fdtget -p` on refgen | compatible, reg, regulator-always-on, phandle. DSI `refgen-supply` is that phandle |
| Supplier gate (`phase8-supplier-gate.py`, run config) on both DTBs | PASS, 14 display suppliers built in. `qcom_refgen_driver` in System.map, `CONFIG_REGULATOR_QCOM_REFGEN=y` |
| `tests/check-phase8-thermal.sh` | rc 0. 25 rejected mutations per pair, including the three new refgen cases. Schema adds no diagnostic. 5H snapshot unchanged |
| `P8_VARIANT=p8-1t phase8-package.sh validate …-refgen` | rc 0. Derived payload.dtb `f2e26ace…`, kernel.gz `1d1b9f45…`, payload.itb `f6712e5e…` equal pins |
| Same validate on the old `…-thermal` run | rc 1, `input dtb differs` (expected) |
| `tests/check-phase8-package-variant.sh 20261216T003124Z-434ceb1962b2 20261216T023300Z-60a2584eac9d-refgen` | rc 0. Cross-variant refusals hold. P8-1 package unchanged |
| Draft record `$OUT_DIR/p8-1t-refgen-review-DRAFT` | All 11 digests equal `p8-1t.inputs` and the cmdline SHA-256 `2e578f2c…` |

## Observations, not blockers

1. **Run provenance.** The refgen run directory holds only the reused Image and
   config, the rebuilt DTBs and the two diffs. Unlike a full `check-phase8.sh` run,
   it has no RESULT, schema or supplier-gate logs. This review supplies the
   missing evidence: the DTB rebuild comparison, the schema check through the
   thermal test, and the supplier gate.
2. **New possible hardware write.** If ABL left refgen off, registration now sets
   it on at probe. The packet discloses this. Stock behaves the same way through
   its proxy consumer.
3. **Gate wording.** cbdc312 removed "Not Claude Code" from prerequisite 5 of the
   seventh-boot procedure. Independence here depends on a split: Codex reviewed
   Claude Code's P8-1T work at 0c140a6, and Claude Code reviewed Codex's
   correction. The owner accepted this split on 2026-12-15.

## Still open

**Assumption:** the inherited display needs refgen continuously. The cost is
power after DSI stops. **Inaccessible** on the host: the actual rail state, MSM
binding, panel continuity and the H1–H6 takeover risks (packet §3). Still
required: owner signature (prerequisite 6), `package` (7), the owner's recovery
decision and a fresh baseline (8), and written approval for the exact image
digest. No package, key use or device operation was performed.
