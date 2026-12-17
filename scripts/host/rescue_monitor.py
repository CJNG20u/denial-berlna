"""Stage the #24 monitor with one dedicated rescue result and stricter binding."""
import hashlib
from pathlib import Path
import sys

SOURCE = Path(__file__).resolve().parent
PINS = {
    'monitor.py':'cea79e13ad50c7b6130346d86e5d6c494f465986e1111865ea092a88b3a4d77e',
    'phase9_events.py':'e0287a845fb0ad0ec304465da31d511c412a3125e34bad3e99606802cfa51708',
    'acm-log.py':'2cd8675ab48e799b9f775d7fabd25fd2b434e02498bf877f000a7c41a1bc2d61',
}
OLD = 'P9-INVENTORY 6 LUNs 77 partitions RO dual-GPT match '
NEW = 'P9-RESCUE tmpfs restored exclusive RO WP0 shadow '


def files():
    for name, pin in PINS.items():
        data = (SOURCE/name).read_bytes()
        if hashlib.sha256(data).hexdigest() != pin:
            raise ValueError('monitor source changed')
        if name == 'monitor.py':
            body = data.decode()
            for old,new in (
                (OLD,NEW),
                ('self.lun = mapping(body)', """self.lun = mapping(body)
                if self.lun != '4':
                    raise ValueError"""),
                ('return self.inventory and self.summary', 'return self.supplies == 2 and self.inventory and self.summary'),
                ('limit = min(state.handoff+55, now+55-elapsed)', 'limit = min(state.handoff+12, now+12-elapsed)'),
                ('(60 if self.sent else 55)', '(17 if self.sent else 12)'),
                ('disconnected-state.start > 60','disconnected-state.start > 17'),
                ('inventory result','rescue result')):
                if body.count(old) != 1:
                    raise ValueError('unknown monitor layout')
                body = body.replace(old,new)
            data = body.encode()
        yield name,data


if __name__ == '__main__':
    directory = Path(sys.argv[1])
    directory.mkdir(mode=0o700)
    with (directory/'SHA256SUMS').open('x') as manifest:
        for name,data in files():
            (directory/name).write_bytes(data)
            print(hashlib.sha256(data).hexdigest(),name,sep='  ',file=manifest)
