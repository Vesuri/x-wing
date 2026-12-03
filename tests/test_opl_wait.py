#!/usr/bin/env python3
"""The music driver's waits after its OPL port writes (annotations/hle.csv service
opl_wait: ADLIB_W.IMS+04BE6, +04BF0, +04C0C, +04C16, src/runtime/compute_opl.s)
against the original x86.

Each case: the original under tools/compute_oracle.py from the LOOP to its
continuation, and the native in the 68k harness under both EMS harness modes;
compute_oracle.compare over all RAM, every register, the status flags, the code and
VRAM write-address sets and the video marks' coverage. A declined case must leave
every register, flag and byte untouched (d7 = 0) and call no runtime.

Entries: the recorded ones (tools/native_entries.py oplwaitA ADLIB_W.IMS+04BE6
1,10,100 --milestones m12-training-flight,m17-combat-film and oplwaitB at +04BF0 with
the same; oplwaitC and D at +04C0C and +04C16, the uncached writes, which run at the
driver's start, --milestones m02i-intro-played; missing ones fail), and on the first of
each the counts 0 (65,536 passes), 1, 2, FFFFh and the delays the driver calibrated
([442h], [444h] of its DS), with every status flag set and clear; declined: TF set,
DS at 9001h.

--sabotage: plants in the native's source, each caught.
"""
from __future__ import annotations

import random
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / 'tests'))
import m68k_diff as D  # noqa: E402
from tools import compute_oracle as O  # noqa: E402
from translator.ir import FLAG_BIT, FLAGS, STATUS  # noqa: E402
from translator.support import equates  # noqa: E402

SOURCE = ROOT / 'src/runtime/compute_opl.s'
HITS = 3
HANDLED = 1                         # d7: the row's continuation
FLIGHTS = ('m12-training-flight', 'm17-combat-film')
INTRO = ('m02i-intro-played',)       # the uncached writes run at the driver's start


class Wait:
    def __init__(self, tag, loop, size, milestones):
        self.tag, self.loop, self.resume_ip = tag, loop, loop + size
        self.milestones = milestones

    def dirs(self):
        return [ROOT / f'ref/dosbox/runs/native-{self.tag}-{m}/trace' for m in self.milestones]


WAITS = (Wait('oplwaitA', 0x4BE6, 2, FLIGHTS), Wait('oplwaitB', 0x4BF0, 2, FLIGHTS),
         Wait('oplwaitC', 0x4C0C, 2, INTRO), Wait('oplwaitD', 0x4C16, 2, INTRO))

# plants: (name, the source line, its replacement); each must be caught
PLANTS = (
    ('CX not cleared', '\tclr.w\td1\t\t\t; CX 0: the LOOP\'s end\n', '\n'),
    ('CX one too many', '\tclr.w\td1\t\t\t; CX 0: the LOOP\'s end\n', '\tmoveq\t#-1,d1\n'),
    ('CX left as CL only', '\tclr.w\td1\t\t\t; CX 0: the LOOP\'s end\n', '\tclr.b\td1\n'),
    ('a flag changed', '\tclr.w\td1\t\t\t; CX 0: the LOOP\'s end\n',
     '\tclr.w\td1\n\tmove.b\t#1,G_PF(a6)\n'),
    ('TF not declined', '\ttst.b\tG_TF(a6)\n\tbne.s\tow_no\n', '\n'),
    ('DS above 9000h not declined', '\tcmp.w\t#$9000,G_DS(a6)\n\tbhi.s\tow_no\n', '\n'),
    ('a wrong resume', '\tmoveq\t#1,d7\n', '\tmoveq\t#2,d7\n'),
)


def native_binary(work: Path, text: str, cs: int) -> bytes:
    """The native's source as the build assembles it, on the test equates and the
    harness's stubs, after a two-line caller: d6 = CS, the hook's call."""
    body = [line for line in text.split('\n')
            if not line.strip().startswith(('include', 'xdef', 'xref', 'section'))]
    src = [equates()] + [f'{n}\tequ\t${a:x}' for n, a in D.STUB_AT.items()]
    src += [f'\torg\t${D.CODE:x}', f'\tmove.l\t#${cs:x},d6', '\tjsr\trt_hle_opl_wait',
            '\tjmp\tT_END'] + body
    return D.assemble('\n'.join(src), work / f'native-{cs:04x}.bin')


def native(binary: bytes, ram, regs: dict, mode: str):
    m = D.M68k(ram)
    try:
        m.load(binary)
        O.watch_native(m)
        harness = O.EMSHarness(m, mode, O.entry_live(regs, False))
        flags = {f: regs['flags'] >> FLAG_BIT[f] & 1 for f in FLAGS}
        got, fl, fx, mem, outs, writes, info = m.run(D.CODE,
            (regs, flags, regs['flags'] & 0xf000, regs['ip'], []), random.Random(7), irq=False)
        harness.fold()
        word = fx | sum(fl[f] << FLAG_BIT[f] for f in FLAGS)
        return got, word, writes, m.gread(0, D.X.RAM), info
    finally:
        D.U.uc.uc_close(m.e.h)


def case(wait: Wait, binary: bytes, ram, regs: dict, handled: bool, label: str) -> int:
    resume = (regs['cs'], wait.resume_ip)
    expected = O.run(ram, regs, resume, limit=1_000_000) if handled else None
    count = 0
    for mode in ('live', 'store'):
        got, word, writes, after, info = native(binary, ram, regs, mode)
        where = (wait.tag, label, mode)
        assert not info['err'] and info['stop'] == 'T_END', (where, info['stop'])
        assert info['a7'] == D.STACK - 0x100, (where, 'native stack')
        d7 = info['d7.l']
        bases = {a: D.TOP - got[s] * 16 - 0x7fff for s, a in (('es', 'a1'), ('ss', 'a2'), ('ds', 'a3'))}
        assert info['segbase'] == bases, (where, 'segment bases')
        if not handled:
            assert d7 == 0, (where, 'not declined', d7)
            got.update(cs=regs['cs'], ip=regs['ip'])
            assert got == {k: v for k, v in regs.items() if k != 'flags'}, (where, 'registers changed')
            entry = regs['flags'] & 0xf000 | sum(regs['flags'] & 1 << FLAG_BIT[f] for f in FLAGS)
            assert word == entry, (where, 'flags changed', hex(word), hex(entry))
            assert not writes and after == bytes(ram), (where, 'memory changed')
            assert not info['ems'], (where, 'runtime called', info['ems'])
            count += 1
            continue
        assert d7 == HANDLED, (where, 'declined or wrong resume', d7)
        got.update(cs=resume[0], ip=resume[1])
        actual = dict(registers=got, flags=word, writes=writes, ram=after,
                      marks=O.marked(info['ems'], False))
        errors = O.compare(expected, actual, STATUS, CODE)
        assert not errors, (where, errors, {k: (hex(v), hex(actual['registers'].get(k, -1)))
                                            for k, v in expected['registers'].items()
                                            if actual['registers'].get(k) != v})
        assert not info['ems'], (where, 'runtime called', info['ems'])
        count += 1
    return count


def word_at(ram: bytes, linear: int) -> int:
    return ram[linear] | ram[linear + 1] << 8


def synthetic(ram: bytes, regs: dict):
    """Counts and flags on a recorded entry, then the declines."""
    ds = regs['ds'] * 16
    counts = [0, 1, 2, 0xFFFF, word_at(ram, ds + 0x442), word_at(ram, ds + 0x444)]
    status = sum(1 << FLAG_BIT[f] for f in STATUS)
    handled = []
    for cx in counts:
        for fl, name in ((status, 'set'), (0, 'clear')):
            r = dict(regs, cx=cx, flags=regs['flags'] & ~status | fl)
            handled.append((f'CX {cx:04X}, flags {name}', r))
    declined = [('TF set', dict(regs, flags=regs['flags'] | 1 << 8)),
                ('DS at 9001h', dict(regs, ds=0x9001))]
    return handled, declined


def recorded(wait: Wait):
    snaps = [d / f'snap-entry{k}' for d in wait.dirs() for k in range(HITS)]
    missing = [p for p in snaps if not (p / 'ram.bin').exists()]
    if missing:
        raise SystemExit(f'missing entries (tools/native_entries.py {wait.tag} ADLIB_W.IMS+{wait.loop:05X} '
                         f'1,10,100 --milestones {",".join(wait.milestones)}): {missing}')
    out = []
    for p in snaps:
        ram, regs = O.load_entry(p)
        if regs['ip'] != wait.loop:
            raise SystemExit(f'{p}: not at the LOOP {wait.loop:04X} ({regs["cs"]:04X}:{regs["ip"]:04X})')
        out.append((f'{p.parent.parent.name}/{p.name}', ram, regs))
    return out


CODE = frozenset()


def code_set():
    global CODE
    import m68k_blocks as B
    from translator import emit
    CODE = O.code_addresses(emit.Program(), B.SEG0)


def check(text: str, entries) -> int:
    count = 0
    with tempfile.TemporaryDirectory(prefix='opl-wait-') as d:
        binaries = {}
        for wait in WAITS:
            for name, ram, regs in entries[wait.tag]:
                cs = regs['cs']
                if cs not in binaries:
                    binaries[cs] = native_binary(Path(d), text, cs)
                count += case(wait, binaries[cs], ram, regs, True, name)
            name, ram, regs = entries[wait.tag][0]
            handled, declined = synthetic(ram, regs)
            for kind, cases in ((True, handled), (False, declined)):
                for label, r in cases:
                    count += case(wait, binaries[regs['cs']], ram, r, kind, label)
    return count


def main() -> int:
    code_set()
    entries = {w.tag: recorded(w) for w in WAITS}
    text = SOURCE.read_text()
    print('OPL waits:', check(text, entries), 'runs pass', flush=True)
    if '--sabotage' in sys.argv:
        for name, old, new in PLANTS:
            assert text.count(old) == 1, f'plant {name}: its line is not in the source once'
            try:
                check(text.replace(old, new), entries)
            except AssertionError as e:
                print(f'plant {name} caught: {str(e)[:160]}', flush=True)
            else:
                raise AssertionError(f'plant {name} escaped')
        print(f'{len(PLANTS)} plants caught', flush=True)
    return 0


if __name__ == '__main__':
    sys.exit(main())
