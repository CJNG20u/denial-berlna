"""Host-only fixtures for the berlna system sleep hook."""
import ipaddress
from pathlib import Path
import runpy
import struct
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
HOOK = ROOT / 'denial/phonewave/devices/berlna/rootfs-extras/power/berlna-push-wake'
wake = runpy.run_path(str(HOOK))
addr = ipaddress.ip_address


def matches(rule, packet):
    start, fields = rule.split('+')
    offset = int(start)
    return all(b == '-' or packet[offset + n] == int(b, 16)
               for n, b in enumerate(fields.split(':')))


class TestWake(unittest.TestCase):
    def test_ipv4_return_path(self):
        dst = addr('192.0.2.2')
        src = addr('198.51.100.5')
        rule, = wake['rules']({dst}, '0 0 192.0.2.2:50001 198.51.100.5:443 users:(("app",pid=1))')
        packet = bytearray(14 + 20 + 20)
        packet[14] = 0x45
        packet[23] = 6
        packet[26:38] = src.packed + dst.packed + struct.pack('!HH', 443, 50001)
        self.assertTrue(matches(rule, packet))
        for i in (14, 23, 26, 30, 34, 37):
            packet[i] ^= 1
            self.assertFalse(matches(rule, packet))
            packet[i] ^= 1

    def test_ipv6_push_custom_port(self):
        dst = addr('2001:db8::2')
        src = addr('2001:db8::3')
        rule, = wake['rules']({dst}, '0 0 [2001:db8::2]:50800 [2001:db8::3]:8443 users:(("phonewave-pushd",pid=2))')
        packet = bytearray(14 + 40 + 20)
        packet[14] = 0x60
        packet[20] = 6
        packet[22:58] = src.packed + dst.packed + struct.pack('!HH', 8443, 50800)
        self.assertTrue(matches(rule, packet))
        packet[20] = 17
        self.assertFalse(matches(rule, packet))

    def test_skip_non_wifi_and_unrelated(self):
        rows = ['0 0 192.0.2.3:50100 198.51.100.5:443 app',
                '0 0 192.0.2.2:22 198.51.100.5:50400 ssh',
                '0 0 192.0.2.2:22 198.51.100.5:443',
                '0 0 bad bad app']
        self.assertEqual(wake['rules']({addr('192.0.2.2')}, '\n'.join(rows)), [])

    def test_push_priority_and_cap(self):
        rows = [f'0 0 192.0.2.2:{50000+i} 198.51.100.5:443 app' for i in range(30)]
        rows += ['0 0 [::ffff:192.0.2.2]:60123 [::ffff:198.51.100.5]:5228 app'] * 2
        rules = wake['rules']({addr('192.0.2.2')}, '\n'.join(rows))
        self.assertEqual(len(set(rules)), 22)
        self.assertEqual(len(rules), 22)
        self.assertTrue(rules[0].endswith(struct.pack('!HH', 5228, 60123).hex(':')))

    def test_preserve_foreign_settings_and_restore_own(self):
        main = wake['main']
        with tempfile.TemporaryDirectory() as d:
            marker = Path(d) / 'armed'
            with patch.dict(main.__globals__, STATE=marker), patch('subprocess.check_output') as call:
                call.return_value = 'WoWLAN is disabled.'
                main('pre')
                main('post')
                self.assertEqual(call.call_count, 1)
                call.side_effect = [wake['BASE'], '[{"addr_info":[{"local":"192.0.2.2"}]}]',
                                    '0 0 192.0.2.2:50102 198.51.100.5:443 app', '', '']
                main('pre')
                self.assertTrue(marker.exists())
                main('post')
                self.assertFalse(marker.exists())
                self.assertEqual(list(call.call_args.args[0]), wake['IW'] + ['enable', 'disconnect'])


if __name__ == '__main__':
    unittest.main()
