"""Host-only classification of boot 19 UFS denials. No device access."""
import re

# Match complete driver messages. A single failure line lacks the flag
# opcode, so require the retry summary and caller before accepting a group.
CALLERS = {
    13: "ufshcd_disable_auto_bkops: failed to enable exception event -1",
    3: "ufshcd_set_active_icc_lvl: Failed configuring bActiveICCLevel = 0 ret = -1",
    14: "ufshcd_wb_toggle: Write Booster enabling failed -1",
    16: "ufshcd_wb_toggle_buf_flush_during_h8: WB-Buf Flush during H8 enabling failed -1",
    15: "ufshcd_wb_toggle_buf_flush: WB-Buf Flush enabling failed -1",
}
PREFIX = "<3> ufshcd-qcom 1d84000.ufshc: "
STORAGE = re.compile(r"\b(?:ufs\w*|scsi\w*|sd [0-9]|sd[a-z]\d*|blk\w*)\b", re.I)
ERROR = re.compile(r"fail|timeout|timed out|error|err =|reset|write protect is off|writable|fault|abort", re.I)


def group(idn):
    if idn in (13, 3):
        attempt = f"ufshcd_query_attr: opcode 0x04 for idn {idn} failed, index 0, err = -1"
        summary = f"ufshcd_query_attr_retry: query attribute, idn {idn},"
    else:
        attempt = f"ufshcd_query_flag: Sending flag query for idn {idn} failed, err = -1"
        summary = f"ufshcd_query_flag_retry: query flag, opcode 6, idn {idn},"
    return [attempt] * 3 + [summary + " failed with error -1 after 3 retries", CALLERS[idn]]


EXPECTED = tuple(PREFIX + msg for i in (13, 13, 3, 14, 16, 15, 14) for msg in group(i))


class DiscoveryEvents:
    """Feed complete ACM lines in order. Require finish before accepting inventory.

    Caller must independently enforce thermal, console, watchdog, log gap,
    kernel warning and deadline checks. Any exception means stop.
    """
    def __init__(self):
        self.count = 0

    def feed(self, line):
        if "K[" not in line:
            return
        message = line.split("K[", 1)[1].partition("] ")[2].rstrip("\r\n")
        if not message:
            raise ValueError("malformed kernel record")
        if STORAGE.search(message) and (ERROR.search(message) or re.match(r"<[0-3]>", message)):
            if self.count >= len(EXPECTED) or message != EXPECTED[self.count]:
                raise ValueError("unexpected storage event")
            self.count += 1

    def finish(self):
        if self.count != len(EXPECTED):
            raise ValueError("incomplete denial sequence")
