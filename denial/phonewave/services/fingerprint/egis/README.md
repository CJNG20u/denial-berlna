# Egis ET5xx (Motorola edge 2021, berlna)

Bring-up code for the capacitive Egis sensor behind Motorola's signed
trusted app `egtzappf` (stock `modem_a`, loaded unchanged).

- Transport: `/dev/qseecom_app` with the `QCOM_QSEECOM_IOC_LOAD` and
  `QCOM_QSEECOM_IOC_SEND_DATA` additions (kernel patch 0022) and the SCM
  QSEECOM heap (patch 0021). The QTEE object interface cannot carry this
  app's 0x880/0x840 messages (about 4 KiB inline limit).
- Power, reset and interrupt: `/dev/tee_fp` (`egistec,et516`, patches 0019-0020).
- Message format and command flow were read from Motorola's
  `libets_teeclient`/`libets_fp_et5`; no vendor code is included.
- The app keeps its context through the GP file listener (0x7000) under
  `/data/vendor_de/0/fpdata/`; `egis.c` maps those names, by base name only,
  to `/var/lib/phonewave-fingerprint/egis`.

Status: load, sensor init, prepare, template list and cleanup work.
Enrollment requires a hardware auth token signed by the TEE Gatekeeper
(keymaster64); see the berlna report for the Gatekeeper bring-up.

`egis-tool init|prepare|list|enroll|verify|remove ID|raw CMD` drives the app
step by step for bring-up.

Build (static, aarch64): `cc -O2 -pthread egis.c egis-tool.c -o egis-tool`
against kernel UAPI headers that carry `linux/tee_fp.h` and
`linux/qcom_qseecom.h`.
