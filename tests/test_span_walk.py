#!/usr/bin/env python3
"""FLIGHT's scanline walk (annotations/hle.csv service span_walk, FLIGHT.OVL+22780..
+22DD8 with its exits and entries, src/runtime/compute_walk.s) against the original x86.

Each step: the original under tools/compute_oracle.py from an entry (the line's head
or a re-entry after a resolver call) to the first of the row's endpoints it reaches
(the five resolver calls, the line's continuation +22DDC), and the native in the 68k
harness under both EMS harness modes, entered with the entry's d7; it must return the
endpoint's resume (d7 = 1 + its index) with compute_oracle.compare over all RAM,
every register, the status flags, the code and VRAM write-address sets and the video
marks' coverage. A declined case must leave every register, flag and byte untouched
(d7 = 0) and call no runtime.

Chains: from each recorded entry (tools/native_entries.py spanwalk FLIGHT.OVL+22780
1,40,400,3000 --milestones m17-combat-film; missing ones fail) the original runs on
between the steps, the resolver call from an exit to its entry and the next line's
setup from the continuation to the next line's head, for LINES lines or the frame's
end; every step is a case. Declines on the first entry: TF, DF, DS not SS, DS or ES
at 9000h, ES not DS:[CEE0h], the screen segment not A000h, SP below 10h, the
background segment at 9000h, its window meeting the music driver's DOS memory block
(owner decision 2026-11-28), the block without its MCB.

--sabotage: plants in the native's source, each caught.
"""
from __future__ import annotations

import random
import sys
import tempfile
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / 'tests'))
import m68k_diff as D  # noqa: E402
from tools import compute_oracle as O  # noqa: E402
from translator.ir import FLAG_BIT, FLAGS, STATUS  # noqa: E402
from translator.lower import LOADSEG  # noqa: E402
from translator.support import equates  # noqa: E402

SOURCE = ROOT / 'src/runtime/compute_walk.s'
TAG = 'spanwalk'
HITS = 4
LINES = 12                          # lines chained from each recorded entry
CS = LOADSEG + 0x200E
IPB = 0x1B830                       # FLIGHT.OVL offset of CS:0000
HEAD = (CS, 0x22780 - IPB)
RESUMES = [(CS, o - IPB) for o in (0x22893, 0x22BDB, 0x22C43, 0x22C95, 0x22CC5, 0x22DDC)]
CONTINUATION = RESUMES[-1]
ENTRIES = [HEAD] + [(CS, o - IPB) for o in (0x22896, 0x22BDE, 0x22C46, 0x22CC8)]
FRAME_END = (CS, 0x225B1 - IPB)     # FLIGHT.OVL+22541's RETF
PLANE = (CS, 0x231B8 - IPB)         # the resolver's plane test: the native leaves
# each exit's call returns to (the call at +22C95's path goes on to the call at +22C43)
RETURNS = dict(zip(RESUMES[:5], [(CS, o - IPB) for o in (0x22896, 0x22BDE, 0x22C46, 0x22C46, 0x22CC8)]))
MILESTONES = ('m12-training-flight', 'm17-combat-film')

# plants: (name, the source line, its replacement); each must be caught
PLANTS = (
    ('the run length\'s second byte not read', '\tor.w\t#$100,d0\n\tIX\td6,1\n',
     '\tor.w\t#$100,d0\n\tIX\td6,0\n'),
    ('the merge takes the second list on equal keys', '\tcmp.w\t(-1,a1,d7.w),d0\n\tbls\tw2280A',
     '\tcmp.w\t(-1,a1,d7.w),d0\n\tbcs\tw2280A'),
    ('a call\'s return word not pushed', '\tPUSHW\t#\\1-IPB\n\tbsr\tw22DDF', '\taddq.l\t#2,a2\n\tbsr\tw22DDF'),
    ('a resolver call\'s return word not pushed', '\tPUSHW\t#\\1-IPB\n\tbsr\t\\2', '\taddq.l\t#2,a2\n\tbsr\t\\2'),
    ('the fill one byte short', '\tbsr\thfill\n', '\tsubq.l\t#1,d7\n\tbsr\thfill\n'),
    ('the fill not marked', '\tjsr\trt_vram_mark\n', '\n'),
    ('the background read one byte late', '\taddq.l\t#1,a4\n\tbsr\thcopy\n', '\tbsr\thcopy\n'),
    ('the output span list not wrapped', '''w22EC6:\tmove.w\t($7ffe-$2f4a,a3),d6''',
     '''w22EC6:\tmove.w\t($7ffe-$2f48,a3),d6'''),
    ('the input span list not wrapped', '''w22EBA:\tmove.w\t($7ffe-$2f4a,a3),d6''',
     '''w22EBA:\tmove.w\t($7ffe-$2f48,a3),d6'''),
    ('a depth not lowered', '\tbcc\tw22AB3\n', '\tbra\tw22AB3\n'),
    ('the continuation\'s AF not set', '\teor.b\td7,G_AF(a6)\n', '\n'),
    ('exit 3\'s PF not set', '\tmove.b\td0,G_PF(a6)\n', '\n'),
    ('DH not restored after the call', '\tmove.b\t(0,a3,d7.w),d2\t\t; DH\n', '\n'),
    ('the background against the driver\'s block not declined', '\tcmp.l\t#-$10001,d6\n\tbgt\tsw_no\n', '\n'),
    ('the guest\'s stack words not restored at the plane test', '\tmove.l\tsw_ckst,1(a2)\n', '\n'),
    ('the stack count not restored at the plane test', '\tmove.b\tsw_ck3d,($7fff-$2f3d,a3)\n', '\n'),
    ('a resolver write not logged', '\tbsr\tsw_log\n\tmove.b\td0,(a0)\n', '\tmove.b\td0,(a0)\n'),
    ('the plane test\'s compare unsigned', '\tblt\tsw_back', '\tbcs\tsw_back'),
    ('the stack\'s swap not written', '\tmove.w\td2,(a0)\t\t\t; [BX+324Ch] = DX\n', '\n'),
    ('the background surface not taken', '\tcmp.w\t#$80,d0\n\tbeq\tr1_ffd\n', '\tcmp.w\t#$80,d0\n\tbeq\tr1_ret\n'),
    ('the fifth byte not compared', '\tcmp.b\t(-$16,a0),d0\n', '\tcmp.b\t(-$15,a0),d0\n'),
)


def native_binary(work: Path, text: str, entry: int) -> bytes:
    """The native's source as the build assembles it, on the test equates and the
    harness's stubs (rt_stop_unknown a halt), after the hook's three lines."""
    body = [line for line in text.split('\n')
            if not line.strip().startswith(('include', 'xdef', 'xref', 'section'))]
    src = [equates()] + [f'{n}\tequ\t${a:x}' for n, a in D.STUB_AT.items()]
    src += [f'rt_stop_unknown\tequ\t${D.STUB_AT["T_HALT"]:x}']
    src += [f'\torg\t${D.CODE:x}', f'\tmove.l\t#${CS:x},d6', f'\tmoveq\t#{entry},d7',
            '\tjsr\trt_hle_span_walk', '\tjmp\tT_END'] + body
    return D.assemble('\n'.join(src), work / f'native{entry}.bin')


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


def first_difference(a: bytes, b: bytes):
    for k in range(len(a)):
        if a[k] != b[k]:
            return f'RAM {k:05x}: {a[k]:02x} {b[k]:02x}'
    return None


def oracle(ram, regs, ends, limit=2_000_000):
    """The original from (ram, regs) to the first of `ends`: (the end, its ram, regs)."""
    out = O.run(ram, regs, ends[0], limit=limit, returns=ends[1:])
    after = O.CapturedRAM(out['ram'], ram.captured_bytes, ram.holes)
    return out, after, dict(out['registers'], flags=out['flags'])


def expected_run(ram, regs):
    """The original to the endpoint the native stops at (src/runtime/compute_walk.s
    sw_back): a call at an exit is run through unless its resolver, before
    returning to the call's return site, reaches the plane test at +231B8."""
    skip = {}
    while True:
        out, after, r = oracle(ram, regs, RESUMES, limit=1_000_000) if not skip else \
            run_skipping(ram, regs, skip)
        at = tuple(out['at'])
        if at == CONTINUATION:
            return out, after, r
        back = oracle(after, r, [PLANE, RETURNS[at]])
        if tuple(back[0]['at']) == PLANE:
            return out, after, r
        if at == RESUMES[2] and len(AT_22C46) < 64:
            AT_22C46.append(back[1:])
        skip[at] = skip.get(at, 0) + 1
        if at == RESUMES[3]:            # its path's call at +22C43, under the same call
            skip[RESUMES[2]] = skip.get(RESUMES[2], 0) + 1


AT_22C46 = []      # the original's states at +22C46 (the call at +22C43 returned)


def run_skipping(ram, regs, skip):
    out = O.run(ram, regs, RESUMES[0], limit=1_000_000, returns=RESUMES[1:], skip=skip)
    after = O.CapturedRAM(out['ram'], ram.captured_bytes, ram.holes)
    return out, after, dict(out['registers'], flags=out['flags'])


def case(binaries, ram, regs: dict, entry: int, handled: bool, label, seen: Counter):
    expected = expected_run(ram, regs)[0] if handled else None
    count = 0
    for mode in ('live', 'store'):
        got, word, writes, after, info = native(binaries[entry], ram, regs, mode)
        where = (label, entry, mode)
        assert not info['err'] and info['stop'] == 'T_END', (where, info['stop'], hex(info.get('d7.l', -1)), {k: hex(v) for k, v in got.items()})
        assert info['a7'] == D.STACK - 0x100, (where, 'native stack')
        d7 = info['d7.l']
        bases = {a: D.TOP - got[s] * 16 - 0x7fff for s, a in (('es', 'a1'), ('ss', 'a2'), ('ds', 'a3'))}
        assert info['segbase'] == bases, (where, 'segment bases')
        if not handled:
            assert d7 == 0, (where, 'not declined', d7)
            got.update(cs=regs['cs'], ip=regs['ip'])
            assert got == {k: v for k, v in regs.items() if k != 'flags'}, (where, 'registers changed')
            entry_word = regs['flags'] & 0xf000 | sum(regs['flags'] & 1 << FLAG_BIT[f] for f in FLAGS)
            assert word == entry_word, (where, 'flags changed', hex(word), hex(entry_word))
            assert not writes and after == bytes(ram), (where, 'memory changed')
            assert not info['ems'], (where, 'runtime called', info['ems'])
            count += 1
            continue
        at = tuple(expected['at'])
        assert d7 == 1 + RESUMES.index(at), (where, 'declined or wrong resume', d7, at)
        got.update(cs=at[0], ip=at[1])
        actual = dict(registers=got, flags=word, writes=writes, ram=after,
                      marks=O.marked(info['ems'], False))
        errors = O.compare(expected, actual, STATUS, CODE)
        assert not errors, (where, errors, {k: (hex(v), hex(actual['registers'].get(k, -1)))
                                            for k, v in expected['registers'].items()
                                            if actual['registers'].get(k) != v},
                            first_difference(expected['ram'], after))
        count += 1
    if handled:
        seen[('entry', entry)] += 1
        seen[('resume', RESUMES.index(tuple(expected['at'])))] += 1
    return count


def chain(binaries, name, ram, regs, seen: Counter, states: dict, limit=LINES, entry=0) -> int:
    """The steps of up to LINES lines from a line's head (or from `entry`); states:
    the first 64 states met at each entry."""
    count, lines = 0, 0
    while True:
        if len(states.setdefault(entry, [])) < 64:
            states[entry].append((ram, regs))
        count += case(binaries, ram, regs, entry, True, (name, lines), seen)
        out, ram, regs = expected_run(ram, regs)
        if tuple(out['at']) == CONTINUATION:
            lines += 1
            if lines == limit:
                return count
            out, ram, regs = oracle(ram, regs, [HEAD, FRAME_END])
            if out['at'] == FRAME_END:
                return count
            entry = 0
        else:
            try:
                out, ram, regs = oracle(ram, regs, ENTRIES[1:])
            except ValueError as e:     # the far call past the plane test maps EMS
                if 'external effect' not in str(e) or tuple(out['at']) not in (RESUMES[:5]):
                    raise
                seen[('ended', 'at the far call')] += 1
                return count
            entry = ENTRIES.index(out['at'])


def put(ram, linear, value):
    ram[linear] = value & 0xff
    ram[linear + 1] = value >> 8 & 0xff


def declines(ram, regs):
    """(label, ram, regs) on the first recorded entry, each declined."""
    ds = regs['ds']
    out = []

    def with_(label, words=(), **r):
        b = bytearray(ram)
        for off, v in words:
            put(b, ds * 16 + off, v)
        rr = dict(regs, **r)
        out.append((label, O.CapturedRAM(bytes(b), ram.captured_bytes, ram.holes), rr))

    with_('TF set', flags=regs['flags'] | 1 << 8)
    with_('DF set', flags=regs['flags'] | 1 << 10)
    with_('DS not SS', ss=regs['ss'] + 1)
    with_('ES not DS:[CEE0h]', es=regs['es'] + 1)
    with_('ES at 9000h', words=((0xCEE0, 0x9000),), es=0x9000)
    with_('the screen not A000h', words=((0x22F2, 0xA001),))
    with_('SP below 10h', sp=0x000F)
    with_('the background at 9000h', words=((0x4F15, 0x9000),))
    mcb = (DRVSEG - 1) * 16
    size = ram[mcb + 3] | ram[mcb + 4] << 8
    with_('the background meeting the driver\'s block from below', words=((0x4F15, DRVSEG - 0x1000),))
    with_('the background meeting the driver\'s block from above',
          words=((0x4F15, DRVSEG + size - 1),))
    b = bytearray(ram)
    b[mcb] = 0x4E
    out.append(('the driver\'s block without its MCB',
                O.CapturedRAM(bytes(b), ram.captured_bytes, ram.holes), dict(regs)))
    return out


def synthetic(states):
    """Handled cases on recorded states: the first line with either span
    list's pointer ([2F46h], [2F44h]) at the buffer's end [2F48h] (the wraps to
    [2F4Ah], in no recorded run) and with the background row [2F34h] 10h on (its
    steps of 140h leave AF clear in every recorded run); the call at +22C95 (in no
    recorded run), from the first of the original's states at +22C46 (entry 3) whose
    top surface [2F38h] is not FFFFh and whose stack [2F36h] is not empty, with BX the
    background surface 80h and AX the top surface, so +22C69 pushes it and goes on to
    the resolver; one surface stacked under it, the stack resolver ending and the call
    at +22C43 after it meeting the plane test; and the resolver's plane test (in no recorded run), which the native
    leaves at: every eighth line head with all surfaces' objects overlapping (the
    call at +22C43), and from +22C46 two overlapping surfaces stacked under the top,
    counted (+22BDB), with BX the background (+22C95), and uncounted with the run's
    phase turned (+22893, +22CC5)."""
    out = []
    ram, regs = states[0][0]            # the span lists at their buffer's end
    ds = regs['ds'] * 16
    end = ram[ds + 0x2F48] | ram[ds + 0x2F49] << 8
    for off, label in ((0x2F46, 'the output span list at its end'),
                       (0x2F44, 'the input span list at its end')):
        b = bytearray(ram)
        put(b, ds + off, end)
        out.append((label, 0, O.CapturedRAM(bytes(b), ram.captured_bytes, ram.holes), dict(regs)))
    b = bytearray(ram)                  # the background row 10h bytes on: the
    row = ram[ds + 0x2F34] | ram[ds + 0x2F35] << 8    # continuation's ADD sets AF
    put(b, ds + 0x2F34, row + 0x10)
    out.append(('the background row offset by 10h', 0,
                O.CapturedRAM(bytes(b), ram.captured_bytes, ram.holes), dict(regs)))
    for ram, regs in AT_22C46:
        ds = regs['ds'] * 16
        top = ram[ds + 0x2F38] | ram[ds + 0x2F39] << 8
        depth = ram[ds + 0x2F36] | ram[ds + 0x2F37] << 8
        if top != 0xFFFF and depth != 0:
            out.append(('the call at +22C95', 3, ram, dict(regs, bx=0x80, ax=top)))
            break
    else:
        raise AssertionError('no state at +22C46 can reach +22C95')
    for k, (ram, regs) in enumerate(states[0][::8]):
        out.append((f'the plane test, line {k}', 0, overlapping(ram, regs), dict(regs)))
    # the stack resolver's loop meeting the plane test: two surfaces below 80h
    # stacked under the top at +22C46, the line chained on from there; and with BX
    # the background, the call at +22C95
    for k, (ram, regs) in enumerate(AT_22C46[:8]):
        ds = regs['ds'] * 16
        top = ram[ds + 0x2F38] | ram[ds + 0x2F39] << 8
        if top == 0xFFFF:
            continue
        b = bytearray(overlapping(ram, regs))
        put(b, ds + 0x2F36, 4)
        put(b, ds + 0x324E, 1)
        put(b, ds + 0x3250, 2)
        b[ds + 0x2F3D] = 2
        stacked = O.CapturedRAM(bytes(b), ram.captured_bytes, ram.holes)
        out.append((f'two surfaces stacked, line {k}', -3, stacked, dict(regs)))
        es = regs['es'] * 16                # surface 1's object names 2 in its fifth
        obj = es + (b[ds + 0x29C8] | b[ds + 0x29C9] << 8)   # byte: no plane test
        named = bytearray(b)
        named[obj + 0x16] = 2
        out.append((f'two surfaces stacked, one named in the other\'s fifth byte, line {k}', -3,
                    O.CapturedRAM(bytes(named), ram.captured_bytes, ram.holes), dict(regs)))
        out.append((f'two surfaces stacked, the call at +22C95, line {k}', -3, stacked,
                    dict(regs, bx=0x80, ax=top)))
        # one surface stacked, BX the background: the stack resolver ends normally
        # (its swap, [2F36h] and [2F3Dh] written), then the call at +22C43 meets the
        # plane test and the native leaves at +22C95
        b = bytearray(overlapping(ram, regs))
        put(b, ds + 0x2F36, 2)
        put(b, ds + 0x324E, 1)
        b[ds + 0x2F3D] = 1
        out.append((f'one surface stacked, the call at +22C95, line {k}', -3,
                    O.CapturedRAM(bytes(b), ram.captured_bytes, ram.holes),
                    dict(regs, bx=0x80, ax=top)))
        # none counted, only the two overlapping: the top leaving leaves FFFFh, and
        # the stack resolver at +22893 or +22CC5 folds them
        b = bytearray(overlapping(ram, regs, (1, 2)))
        put(b, ds + 0x2F36, 4)
        put(b, ds + 0x324E, 1)
        put(b, ds + 0x3250, 2)
        b[ds + 0x2F3D] = 0
        out.append((f'two surfaces stacked uncounted, line {k}', -3,
                    O.CapturedRAM(bytes(b), ram.captured_bytes, ram.holes), dict(regs)))
        b[ds + 0x2F3C] = -b[ds + 0x2F3C] & 0xff      # the run's phase turned: the top
        out.append((f'two surfaces stacked uncounted, the phase turned, line {k}', -3,
                    O.CapturedRAM(bytes(b), ram.captured_bytes, ram.holes), dict(regs)))
    return out


def overlapping(ram, regs, surfaces=range(0x80)):
    """Every surface below 80h with its object's bounds (words 0 to 0Ah, the low ones
    negative: signed compares) overlapping every other's, their words at 0Ch distinct and no surface among their bytes at
    12h: two such surfaces in the resolver reach its plane test at +231B8."""
    b = bytearray(ram)
    ds, es = regs['ds'] * 16, regs['es'] * 16
    for s in surfaces:
        obj = es + (b[ds + 0x29C6 + 2 * s] | b[ds + 0x29C7 + 2 * s] << 8)
        for k, v in enumerate((-0x10, -0x10, -0x10, 0x10, 0x10, 0x10, 0x100 + s)):
            put(b, obj + 2 * k, v)
        b[obj + 0x12:obj + 0x17] = b'\xfe' * 5
    return O.CapturedRAM(bytes(b), ram.captured_bytes, ram.holes)


DRVSEG = None
CODE = frozenset()


def setup():
    global CODE, DRVSEG
    import m68k_blocks as B
    from translator import emit
    CODE = O.code_addresses(emit.Program(), B.SEG0)
    DRVSEG = next(int(line.split()[-1].lstrip('$'), 16) for line in equates().split('\n')
                  if line.startswith('DRVSEG'))


def recorded():
    snaps = [ROOT / f'ref/dosbox/runs/native-{TAG}-{m}/trace/snap-entry{k}'
             for m in MILESTONES for k in range(HITS)]
    missing = [p for p in snaps if not (p / 'ram.bin').exists()]
    if missing:
        raise SystemExit(f'missing entries (tools/native_entries.py {TAG} FLIGHT.OVL+22780 '
                         f'1,40,400,3000 --milestones {",".join(MILESTONES)}): {missing}')
    out = []
    for p in snaps:
        ram, regs = O.load_entry(p)
        if (regs['cs'], regs['ip']) != HEAD:
            raise SystemExit(f'{p}: not at {HEAD[0]:04X}:{HEAD[1]:04X}')
        out.append((f'{p.parts[-3]}/{p.name}', ram, regs))
    return out


def check(text: str, entries, report=False) -> int:
    count, seen = 0, Counter()
    with tempfile.TemporaryDirectory(prefix='span-walk-') as d:
        binaries = [native_binary(Path(d), text, k) for k in range(len(ENTRIES))]
        states = {}
        for name, ram, regs in entries:
            count += chain(binaries, name, ram, regs, seen, states)
        for label, entry, ram, regs in synthetic(states):
            if entry <= 0:      # a whole line, its steps chained (from entry -k: k)
                count += chain(binaries, label, ram, regs, seen, {}, limit=1, entry=-entry)
            else:
                count += case(binaries, ram, regs, entry, True, label, seen)
        for label, ram, regs in declines(entries[0][1], entries[0][2]):
            count += case(binaries, ram, regs, 0, False, label, seen)
    left = sorted(set(range(5)) - {k[1] for k in seen if k[0] == 'resume'})
    assert not left, f'exits never left at: {[hex(RESUMES[k][1] + IPB) for k in left]}'
    if report:
        print('steps by entry:', {k[1]: v for k, v in sorted(seen.items()) if k[0] == 'entry'},
              'by resume:', {k[1] + 1: v for k, v in sorted(seen.items()) if k[0] == 'resume'})
    return count


def main() -> int:
    setup()
    entries = recorded()
    text = SOURCE.read_text()
    print('span walk:', check(text, entries, report=True), 'runs pass', flush=True)
    if '--sabotage' in sys.argv:
        only = [a for a in sys.argv[1:] if not a.startswith('--')]
        for name, old, new in PLANTS:
            if only and not any(o in name for o in only):
                continue
            assert text.count(old) == 1, f'plant {name}: its line is not in the source once'
            try:
                check(text.replace(old, new), entries)
            except AssertionError as e:
                print(f'plant {name} caught: {str(e)[:160]}', flush=True)
            else:
                raise AssertionError(f'plant {name} escaped')
    return 0


if __name__ == '__main__':
    sys.exit(main())
