#!/usr/bin/env python3
"""The gameport: the reference's recording and the runtime's model.

Copied from Secret Weapons of the Luftwaffe's tests/test_joystick_replay.py (commit pinned
in manifest/references.tsv) and adapted. The recording reader, its replay and the key
actions as there; X-Wing's host answers the gameport in Python (tests/host_run.py), so the
C wrapper's controls are not copied. Instead the runtime's model (src/runtime/ports.c
rt_port_in/rt_port_out 201h with rt_joystick) runs on the host 68k core and answers every
trigger-to-trigger cycle of the joystick milestone's reference (trace/joystick.csv), each
cycle's axis counts and buttons set from what the reference read. --sabotage: the model
with buttons 1 and 2 swapped, and a latch one read short, must each be caught."""
import sys
sys.path.insert(0, __import__('os').path.dirname(__file__))
import joystick_replay as J
from pathlib import Path
import tempfile
from joystick_replay import read, Run, Replay

def rejects(fn):
    try:
        fn()
    except ValueError:
        return
    raise AssertionError('invalid input accepted')

with tempfile.TemporaryDirectory() as tmp:
    p = Path(tmp)/'joystick.csv'
    assert read(p) == []
    rejects(lambda: read(p, True))
    head = 'service,write,width,value,repeat\n'
    p.write_text(head)
    rejects(lambda: read(p, True))
    for line in ('0,0,1,256,1', '0,2,1,0,1', '0,0,3,0,1', '0,0,1,0,0',
                 '4294967296,0,1,0,1', '0,0,1,0,4294967296', '-1,0,1,0,1',
                 '0,0,1,0', '0,0,1,0,1,2', '0,0,1,0xFF,1'):
        p.write_text(head + line + '\n')
        rejects(lambda: read(p, True))
    p.write_text(head + '2,1,1,0,1\n1,0,1,255,1\n')
    rejects(lambda: read(p, True))
    p.write_text(head + '0,1,1,0,1\n0,0,1,255,2\n0,0,1,252,1\n1,0,1,236,1\n')
    runs = read(p, True)
    replay = Replay(runs)
    rejects(replay.complete)
    for args in ((0,1,0), (1,2,0,0), (1,1,1,0), (1,1,0,1)):
        rejects(lambda: replay.step(*args))
        assert replay.index == replay.used == 0
    assert replay.step(1,1,0,0) == 0
    assert [replay.step(0,1,0) for _ in range(3)] == [255,255,252]
    rejects(replay.complete)
    assert replay.step(0,1,1) == 236
    replay.complete()
    rejects(lambda: replay.step(0,1,1))
    # Planted lost repetition must be caught by the known original sequence.
    bad = Replay([runs[0], Run(0,0,1,255,1), *runs[2:]])
    bad.step(1,1,0,0)
    assert [bad.step(0,1,0) for _ in range(2)] != [255,255]
print('Joystick record/parser/order/completion controls pass; lost-repeat plant caught')

for key in ('jx-1000','jx+1000','jy-1000','jy+1000','jx+0','jy-0','jb0','jb1','jb2','jb3'):
    assert J.action(key,True)
    try: J.action(key,False)
    except ValueError: pass
    else: raise AssertionError(key)
for key in ('jx','jy','jb','jx1000','jy+','jx+1001','jy-1001','jx+-1','jb-1','jb+1','jb4','jb00','jx+１２','jx+99999'):
    try: J.action(key,True)
    except ValueError: pass
    else: raise AssertionError(key)
for key in ('mx+1','my-2','mb3',None,0x1e61,'a'):
    assert not J.action(key,True)
print('Joystick actions: boundary/range/declaration controls pass')

import struct
import host_run as H
import host_resume
import uc as U

MILESTONE = 'm06j-joystick-calibrated'


def port(h, name, *args):
    """A runtime port call on a fresh stack (the harness's scratch memory)."""
    h.e.reg_write(U.M68K['a7'], host_resume.SCRATCH + 0x80000)
    return host_resume.call(h, U, name, *args)


def cycles(runs):
    """Each trigger and the reads after it, as (value, repeat) runs."""
    out = []
    for r in runs:
        if r.write:
            out.append([])
        elif out:
            out[-1].append((r.value, r.repeat))
    return [c for c in out if c]


def setting(cycle):
    """The axis counts (reads with the bit still 1) and buttons a cycle read."""
    reads, axis = 0, [None, None]
    for value, repeat in cycle:
        for k in (0, 1):
            if value >> k & 1:
                axis[k] = reads + repeat
        reads += repeat
    buttons = ~cycle[0][0] >> 4 & 3
    return [a or 0 for a in axis], buttons


def model(h, cycle, plant=None):
    (x, y), buttons = setting(cycle)
    if plant == 'latch':
        x = max(x - 1, 0)
    if plant == 'buttons':
        buttons = (buttons & 1) << 1 | buttons >> 1
    h.e.write(h.syms['rt_joystick_axis'], struct.pack('>HH', x, y))
    h.e.write(h.syms['rt_joystick_buttons'], bytes([buttons]))
    port(h, 'rt_port_out', 0x201, 0, 8)
    got = []
    for _ in range(sum(n for _, n in cycle)):
        v = port(h, 'rt_port_in', 0x201, 8) & 0xff
        if got and got[-1][0] == v:
            got[-1] = (v, got[-1][1] + 1)
        else:
            got.append((v, 1))
    return got


trace = H.host_reference(MILESTONE, bypassed=True)
runs = read(trace / 'joystick.csv', True)
distinct = []
for c in cycles(runs):
    if c not in distinct:
        distinct.append(c)
h = H.Host(H.INSTALL)
assert port(h, 'rt_port_in', 0x201, 8) & 0xff == 0xff   # no stick: the absent one
h.e.write(h.syms['rt_joystick'], b'\1')
pressed = sum(1 for c in distinct if setting(c)[1])
for c in distinct:
    got = model(h, c)
    assert got == c, (c, got)
print(f'gameport model: {len(distinct)} distinct cycles of {MILESTONE}\'s reference '
      f'({len(runs)} runs, {pressed} with a button) answered exactly; no stick reads FFh')
if '--sabotage' in sys.argv:
    for plant in ('buttons', 'latch'):
        assert any(model(h, c, plant) != c for c in distinct), plant
    print('gameport model plants: buttons swapped and a latch one read short both caught')
