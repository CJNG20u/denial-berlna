"""Synthetic post-handoff records. No access to the physical ACM port."""
import os
from pathlib import Path
import sys
import time
import tty
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts/host'))
from standalone_guard import Guard, ZONES

assert __debug__ and sys.flags.isolated


def row(phase='running', up=12):
    return ('P10 GUARD %s %.2f %s\r\n' % (
        phase,up,' '.join(k+'=37000' for k in sorted(ZONES)))).encode()


def refused(call,*args):
    try:
        call(*args)
    except ValueError:
        return
    raise AssertionError('unsafe input accepted')


entry = row('entry',11)
for data,now in [(row(),5.01),(row(up=11),3),(row(up=14.01),3),(entry,3),
                 (row().replace(b'gpuss1',b'gpuss0'),3),(row()[:-2],3),
                 (b'K[12] unexpected UFS activity\n',3)] + [
        (row().replace(k.encode()+b'=37000',k.encode()+b'=80000'),3) for k in ZONES]:
    state = Guard(1,10)
    state.feed(entry,2)
    refused(state.feed,data,now)
    refused(state.feed,row(),3)
for first in (entry.replace(b'37000',b'ERR'),entry.replace(b'gpuss1-thermal=37000',b'gpuss1-thermal=55001')):
    refused(Guard(1,10).feed,first,2)
master,slave = os.openpty()
try:
    tty.setraw(slave)
    state = Guard(time.monotonic()-1.25,10)
    os.write(master,entry+row()+row(up=13)+b'unexpected\n')
    refused(state.receive,slave)
    assert state.failed and state.rows == 3
    with patch('select.select',return_value=([],[],[])):
        refused(Guard(time.monotonic(),10).receive,slave)
finally:
    os.close(master)
    os.close(slave)
print('PASS post-handoff PTY, eight zones, host/device freshness, silence and fault latch')
limit = b'P10 GUARD limit\n'
refused(Guard(1,10).feed,limit,2)
state = Guard(1,10)
state.feed(entry,2)
for i in range(1,91):
    state.feed(row(up=11+i),2+i)
state.feed(limit,92)
assert state.limit_seen and not state.failed
refused(state.feed,limit,92)
print('PASS bounded session limit and early/duplicate refusal')
refused(Guard(1,10).feed,entry,4.01)
for zone,bound in [('gpuss0-thermal',55000),('qcom-battmgr-bat',40000),('xo-thermal',40961)]:
    state = Guard(1,10)
    state.feed(entry,2)
    refused(state.feed,row().replace((zone+'=37000').encode(),f'{zone}={bound}'.encode()),3)
state = Guard(1,10)
state.feed(entry,2)
for i in (1,2,3):
    sample = row(up=11+i).replace(b'gpuss1-thermal=37000',f'gpuss1-thermal={37000+i}'.encode())
    if i < 3:
        state.feed(sample,2+i)
    else:
        refused(state.feed,sample,2+i)
print('PASS discovery thermal ceilings, initial freshness and rising GPU refusal')
# Both adjacent intervals are valid. A backlog must latch failure before
# a later burst can catch up, in either direction.
for interval in (0.5,1.5):
    state = Guard(1,10)
    state.feed(entry,2)
    for i in range(1,5):
        state.feed(row(up=11+i),2+i*interval)
    refused(state.feed,row(up=16),2+5*interval)
    refused(state.feed,row(up=17),8)
print('PASS cumulative clock skew refusal in both directions')
