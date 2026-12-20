# Primary plane format check

**Verified on host** against [Denial v0.7.5](https://github.com/denialwm/denial/tree/ea1385fefc956e647e1fc55b0f7e963ad343bb20).
Apply the patch with `git apply` at the root of that release. From
`compositor`, run `cargo test --locked --features flutter --bin deniald`.

The direct path converts AB4H to opaque XB4H before framebuffer creation.
The patch checks the selected primary plane's advertised format and
modifier before import, using the same check as the individual plane probe.
Unsupported shapes use Denial's existing composition fallback. The new
test covers a linear client buffer with only implicit modifier support
for its opaque format, and the matching linear case.

**Pending** Build and test an ARM64 package against the phone's matching
userspace. Check the DSI primary plane inventory and compare new XB4H
errors and supported direct frames before and after the same workload.
The host test binary is not a phone package.
