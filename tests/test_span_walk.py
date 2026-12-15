#!/usr/bin/env python3
"""FLIGHT's line loop and scanline walk (annotations/hle.csv service span_walk,
FLIGHT.OVL+2259F over the frame's lines to +225A9 with its exits and entries,
src/runtime/compute_walk.s and the span sorts of compute_spans.s) against the original
x86.

Each step: the original under tools/compute_oracle.py from an entry (the line loop's
head, the line's head or a re-entry after a resolver call) to the first of the row's
endpoints it reaches (the frame's end, the INT 3 at +22614, the five resolver calls
unless run through), and the native in the 68k harness under both EMS harness modes,
entered with the entry's d7; it must return the endpoint's resume (d7 = 1 + its
index) with compute_oracle.compare over all RAM, every register, the status flags,
the code and VRAM write-address sets and the video marks' coverage, the marks within
each frame row's hull of the native's writes. A declined case
must leave every register, flag and byte untouched (d7 = 0) and call no runtime.

Chains: from each recorded line head (tools/native_entries.py spanwalk FLIGHT.OVL+22780
1,40,400,3000 --milestones m12-training-flight,m17-combat-film; missing ones fail)
and from the line loop's head after it, to the frame's end, the original running the
resolver call from an exit to its return site between the steps; every step is a
case (the oracle's runs memoized: the plants rerun them). Synthetic cases on the
heads after them (each recorded frame cut to LINES lines past its entry by its line
count [4F29h], `cut`): the span lists at their end, the call at +22C95, overlapping
surfaces whose resolver meets its plane test (each of the five exits), a chunk ending
inside a record (the INT 3), a chunk linking to the next. Declines on the first entry: TF, DF, DS not SS, DS or ES
at 9000h, ES not DS:[CEE0h], the screen segment not A000h, SP below 10h, the edge
list's end below 3F1Ch, past 445Ch or not whole records, the surfaces' records' end
past 3F1Ch, the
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
SORT_SOURCE = ROOT / 'src/runtime/compute_spans.s'    # span_sort, called at +2269C, +2274E
TAG = 'spanwalk'
HITS = 4
STEPS = 4                           # steps chained from a synthetic case
LINES = 12                          # each recorded frame cut to the next LINES lines
CS = LOADSEG + 0x200E
IPB = 0x1B830                       # FLIGHT.OVL offset of CS:0000
LOOP = (CS, 0x2259F - IPB)          # the line loop's head: the row's first
HEAD = (CS, 0x22780 - IPB)          # the line's head (the walk): entry 1
RESUMES = [(CS, o - IPB) for o in (0x225A9, 0x22614, 0x22893, 0x22BDB, 0x22C43, 0x22C95, 0x22CC5)]
FRAME_END = RESUMES[0]              # the frame's end (CMP BX,[4F29h] not below)
INT3 = RESUMES[1]
EXITS = RESUMES[2:]                 # the resolver's five calls
ENTRIES = [LOOP, HEAD] + [(CS, o - IPB) for o in (0x22896, 0x22BDE, 0x22C46, 0x22CC8)]
PLANE = (CS, 0x231B8 - IPB)         # the resolver's plane test: the native leaves
# each exit's call returns to (the call at +22C95's path goes on to the call at +22C43)
RETURNS = dict(zip(EXITS, [(CS, o - IPB) for o in (0x22896, 0x22BDE, 0x22C46, 0x22C46, 0x22CC8)]))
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
    ('a short fill\'s second byte not written', '\tmove.b\td0,-(a0)\t\t; (the second)\n', '\tsubq.l\t#1,a0\n'),
    ('a short fill\'s third byte not written', '\tmove.b\td0,-(a0)\t\t; (the third)\n', '\tsubq.l\t#1,a0\n'),
    ('a four-byte fill taken short', '\tcmp.w\t#4,d1\n\tbcc.s\t.long\n', '\tcmp.w\t#5,d1\n\tbcc.s\t.long\n'),
    ('the line\'s marks not flushed', '\tbsr\tsw_flush\t\t; the line\'s marks\n', '\n'),
    ('the marks not flushed at an exit', '\tbsr\tsw_flush\t\t; a walk\'s exit: its line\'s marks so far\n', '\n'),
    ('the marks\' first byte not lowered by a fill', '\tmove.l\td7,sw_vlo\t\t; (the fill\'s first byte)\n', '\n'),
    ('the marks\' end not raised by a fill', '\tmove.l\td7,sw_vhi\t\t; (the fill\'s end)\n', '\n'),
    ('the marks\' first byte not lowered by a copy', '\tmove.l\td2,sw_vlo\t\t; (the copy\'s first byte)\n', '\n'),
    ('the marks\' end not raised by a copy', '\tmove.l\ta0,sw_vhi\t\t; (the copy\'s end)\n', '\n'),
    ('the line\'s marks not marked', '\tjsr\trt_vram_mark\n\tmovem.l\t(sp)+,d6-d7/a0\n\tmove.l\t#$10000,sw_vlo\n', '\tmovem.l\t(sp)+,d6-d7/a0\n\tmove.l\t#$10000,sw_vlo\n'),
    ('the background read one byte late', '\taddq.l\t#1,a4\n\tbsr\thcopy\n', '\tbsr\thcopy\n'),
    ('the output span list not wrapped', '''w22EC6:\tmove.w\t($7ffe-$2f4a,a3),d6''',
     '''w22EC6:\tmove.w\t($7ffe-$2f48,a3),d6'''),
    ('the input span list not wrapped', '''w22EBA:\tmove.w\t($7ffe-$2f4a,a3),d6''',
     '''w22EBA:\tmove.w\t($7ffe-$2f48,a3),d6'''),
    ('the input span list not wrapped in a same-colour run', '''w22EC0:\tmove.w\t($7ffe-$2f4a,a3),d6''',
     '''w22EC0:\tmove.w\t($7ffe-$2f48,a3),d6'''),
    ('a passed entry\'s bytes not added to CH', '\tadd.b\td3,d1\t\t\t; CH + BL\n', '\n'),
    ('the input entry not re-read after a fill', '\tmove.w\t($7ffe-$2f44,a3),d6\n\tmove.w\td3,d7\t\t\t; CL = BH\n',
     '\tmove.w\td3,d7\t\t\t; CL = BH\n'),
    ('the output entry\'s colour one byte off', '\tsubq.w\t#1,d7\t\t\t; DI + 1, FFFFh wrapping to 0000h\n',
     '\taddq.w\t#1,d7\n'),
    ('the colour from the surface\'s word', 'w22E09:\tIX\td3,$2fcc\n', 'w22E09:\tIX\td3,$2fcb\n'),
    ('a depth not lowered', '\tbcc\tw22AB3\n', '\tbra\tw22AB3\n'),
    ('the edge list\'s end past 445Ch not declined', '\tcmp.w\t#$445c-$3f1c,d6\t\t; words never wrap)\n\tbhi\tsw_no\n', '\n'),
    ('the edge list\'s odd end not declined', '\tand.w\t#3,d6\n\tbne\tsw_no\n', '\n'),
    ('a sort\'s key read one byte off', '\tmove.w\t-1(a0),(a3)+\t\t; its key\n', '\tmove.w\t-2(a0),(a3)+\n'),
    ('the filter\'s kept record one word short', '\tmove.w\td0,(-3,a5)\t\t; SS:[BP+2] = AX\n', '\n'),
    ('the aging not counted down', '\tsubq.b\t#1,(a4)\t\t\t; DEC BYTE [SI]\n', '\ttst.b\t(a4)\n'),
    ('the frame end\'s flags not of its compare', '\tcmp.w\t($7ffe-$4f29,a3),d3\t; (CCRFL uses d7)\n', '\tcmp.w\t($7ffe-$4f29,a3),d0\n'),
    ('the INT 3\'s ZF not set', '\tmove.b\t#4,G_FL+1(a6)\t\t; the INT 3', '\tmove.b\t#0,G_FL+1(a6)\t\t; the INT 3'),
    ('the chunk link not taken', '\tmove.w\td1,d4\t\t\t; above 7Eh: the next chunk\n', '\tclr.w\td4\n'),
    ('a new edge\'s pointer not listed', '\tmove.w\td3,(-1,a3,d7.w)\t\t; DS:[DI] = BX\n', '\n'),
    ('the filter keeps every edge', '\tbcc.s\tls22669\n', '\n'),
    ('one new edge appended', '\tcmp.w\td1,d6\n\tbcs.s\tls22686\n', '\tbra.s\tls22698\n'),
    ('equal keys moved (unstable)', '\tbcs.s\t.l4\t\t\t; key j - 1 above key i: on\n',
     '\tbls.s\t.l4\n'),
    ('equal short records moved (unstable)', '\tbcs.s\t.l3\t\t\t; key j - 1 above key i: on (short records)\n',
     '\tbls.s\t.l3\n'),
    ('a short record\'s byte not moved', '\tmove.b\t(a0)+,(a2)+\t\t; the record\'s byte\n', '\taddq.l\t#1,a0\n\taddq.l\t#1,a2\n'),
    ('a short record\'s word half not moved', '\tmove.b\t(a0)+,(a2)+\t\t; its high byte\n', '\taddq.l\t#1,a0\n\taddq.l\t#1,a2\n'),
    ('a long record not moved', '\tmove.l\t(a0)+,(a2)+\n', '\taddq.l\t#4,a0\n\taddq.l\t#4,a2\n'),
    ('a key not moved with its record', '.l4:\tmove.w\t(a4),2(a4)\n', '.l4:\n'),
    ('a short record\'s key not moved', '.l3:\tmove.w\t(a4),2(a4)\n', '.l3:\n'),
    ('the inserted short record\'s byte not written', '\tswap\td0\n\tmove.b\td0,2(a2)\n', '\n'),
    ('the inserted record not written', '\tmove.l\td0,(a2)\t\t\t; record i to j\'s place\n', '\n'),
    ('the inserted key not written', '.t9:\tmove.w\td7,2(a4)\t\t; key i\n', '.t9:\n'),
    ('the insertion\'s stop not zero', '\tdc.w\t0\t\t\t; the insertion\'s stop', '\tdc.w\t$ffff\t\t\t; the insertion\'s stop'),
    ('DH not cleared after a sort', '\tand.w\t#$00ff,d2\t\t; DH 0\n', '\n'),
    ('an aged record kept at 0', '\tbeq.s\tls22738\n', '\tnop\n'),
    ('a new record\'s surface byte from its word', '\tmove.b\t(-2,a5),d0\n\tmove.b\td0,(a4)\n\tsubq.l\t#3,a4\n\tsubq.l\t#3,a5\n\tcmpa.l\td2,a5\n\tbhi.s\tls22707',
     '\tmove.b\t(-1,a5),d0\n\tmove.b\td0,(a4)\n\tsubq.l\t#3,a4\n\tsubq.l\t#3,a5\n\tcmpa.l\td2,a5\n\tbhi.s\tls22707'),
    ('exit 3\'s PF not set', '\tmove.b\td0,G_PF(a6)\n', '\n'),
    ('DH not restored after the call', '\tmove.b\t(0,a3,d7.w),d2\t\t; DH\n', '\n'),
    ('the background against the driver\'s block not declined', '\tcmp.l\t#-$10001,d6\n\tbgt\tsw_no\n', '\n'),
    ('the guest\'s stack words not restored at the plane test', '\tmove.l\tCK_ST(a0),1(a2)\n', '\n'),
    ('the stack count not restored at the plane test', '\tclr.b\t($7fff-$2f3d,a3)\t\t; (0 at +22C95: CKPT4)\n', '\n'),
    ('the stack count restored as 1 at the plane test', '\tclr.b\t($7fff-$2f3d,a3)\t\t; (0 at +22C95: CKPT4)\n', '\tmove.b\t#1,($7fff-$2f3d,a3)\n'),
    ('the stack top not restored at the plane test', '\tmove.w\tCK_36(a0),($7ffe-$2f36,a3)\t; (exit 4 only: CKPT4)\n', '\n'),
    ('exit 4\'s stack top not saved', '\tmove.w\t($7ffe-$2f36,a3),CK_36(a0)\n', '\n'),
    ('the stack top and count restored at every exit', '\tbne.s\t.n4\n', '\n'),
    ('the write log not emptied at a checkpoint', '\tmove.l\t#sw_logbuf,CK_LOGP(a0)\n', '\n'),
    ('the guest\'s upper stack words not saved', '\tmove.l\t5(a2),CK_ST+4(a0)\n', '\n'),
    ('the edge\'s X shifted by 8', '\tlsr.w\t#7,d0\t\t\t; AX', '\tlsr.w\t#8,d0\t\t\t; AX'),
    ('a span of 256 bytes or more not split', '\tcmp.w\t#$ff,d1\t\t\t; CH 0\n\tbls\tw22E3E\n',
     '\tcmp.w\t#$ff,d1\t\t\t; CH 0\n\tbra\tw22E3E\n'),
    ('the span list\'s colour compared with its count byte',
     'w22E3E:\tmove.w\t($7ffe-$2f44,a3),d6\n\tIX\td6,0\n\tmove.w\t(-1,a1,d7.w),d3\n\tcmp.b\t(-1,a1,d7.w),d0',
     'w22E3E:\tmove.w\t($7ffe-$2f44,a3),d6\n\tIX\td6,0\n\tmove.w\t(-1,a1,d7.w),d3\n\tcmp.b\t(0,a1,d7.w),d0'),
    ('the span list\'s index not formed after a fill', '\tIX\td6,0\t\t\t; (the other entries', '\t; (the other entries'),
    ('a resolver write not logged', '\tbsr\tsw_log\n\tmove.b\td0,(a0)\n', '\tmove.b\td0,(a0)\n'),
    ('the plane test\'s compare unsigned', '\tblt\tsw_back', '\tbcs\tsw_back'),
    ('the stack\'s swap not written', '\tmove.w\td2,(a0)\t\t\t; [BX+324Ch] = DX\n', '\n'),
    ('the background surface not taken', '\tcmp.w\t#$80,d0\n\tbeq\tr1_ffd\n', '\tcmp.w\t#$80,d0\n\tbeq\tr1_ret\n'),
    ('the fifth byte not compared', '\tcmp.b\t(-$16,a0),d0\n', '\tcmp.b\t(-$15,a0),d0\n'),
)


def native_binary(work: Path, text: str, entry: int) -> bytes:
    """The native's source (the walk's and the sort's, `sources()`) as the build
    assembles it, on the test equates and the harness's stubs (rt_stop_unknown a
    halt), after the hook's three lines."""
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


MEMO = {}          # (ram, registers, ends, skip) -> the oracle's run: the plants rerun them


def memo_run(ram, regs, ends, limit, skip=None):
    key = (ram, tuple(sorted(regs.items())), tuple(ends), tuple(sorted((skip or {}).items())))
    if key not in MEMO:
        try:
            out = O.run(ram, regs, ends[0], limit=limit, returns=ends[1:], skip=skip)
        except ValueError as e:
            out = e
        MEMO[key] = out
    if isinstance(MEMO[key], ValueError):
        raise MEMO[key]
    out = MEMO[key]
    after = O.CapturedRAM(out['ram'], ram.captured_bytes, ram.holes)
    return out, after, dict(out['registers'], flags=out['flags'])


def oracle(ram, regs, ends, limit=2_000_000):
    """The original from (ram, regs) to the first of `ends`: (the end, its ram, regs)."""
    return memo_run(ram, regs, ends, limit)


def sources() -> str:
    """The walk's source and the sort's: the text the plants change."""
    return SOURCE.read_text() + '\n' + SORT_SOURCE.read_text()


def expected_run(ram, regs):
    """The original to the endpoint the native stops at (src/runtime/compute_walk.s
    sw_back): a call at an exit is run through unless its resolver, before
    returning to the call's return site, reaches the plane test at +231B8."""
    skip = {}
    while True:
        out, after, r = oracle(ram, regs, RESUMES, limit=LIMIT) if not skip else \
            run_skipping(ram, regs, skip)
        at = tuple(out['at'])
        if at in (FRAME_END, INT3):
            return out, after, r
        back = oracle(after, r, [PLANE, RETURNS[at]])
        if tuple(back[0]['at']) == PLANE:
            return out, after, r
        if at == EXITS[2] and len(AT_22C46) < 64:
            AT_22C46.append(back[1:])
        skip[at] = skip.get(at, 0) + 1
        if at == EXITS[3]:              # its path's call at +22C43, under the same call
            skip[EXITS[2]] = skip.get(EXITS[2], 0) + 1


AT_22C46 = []      # the original's states at +22C46 (the call at +22C43 returned)
LIMIT = 40_000_000  # x86 instructions to a frame's end


def run_skipping(ram, regs, skip):
    return memo_run(ram, regs, RESUMES, LIMIT, skip)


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
        errors += loose_marks(actual['marks'], writes)
        assert not errors, (where, errors, {k: (hex(v), hex(actual['registers'].get(k, -1)))
                                            for k, v in expected['registers'].items()
                                            if actual['registers'].get(k) != v},
                            first_difference(expected['ram'], after))
        count += 1
    if handled:
        seen[('entry', entry)] += 1
        seen[('resume', RESUMES.index(tuple(expected['at'])))] += 1
    return count


def loose_marks(marks, writes) -> list:
    """The marks no wider than the writes: per frame row, within the first and last
byte the native wrote on it (the line's marks are their hull, flushed per line, so the
C2P converts no rows the walk left alone)."""
    rows = {}
    for a in writes:
        if a in O.VGA:
            r, x = divmod(a - O.VGA.start, 320)
            lo, hi = rows.get(r, (x, x))
            rows[r] = (min(lo, x), max(hi, x))
    out = [a for a in marks if not (lambda r, x: r in rows and rows[r][0] <= x <= rows[r][1])(*divmod(a - O.VGA.start, 320))]
    return [f'{len(out)} marked frame bytes outside the written rows\' hulls, the first {hex(min(out))}'] if out else []


def chain(binaries, name, ram, regs, seen: Counter, states: dict, limit=None, entry=1) -> int:
    """The steps from `entry` to the frame's end (or `limit` steps): the native from
    each entry to the endpoint it stops at, the original running the resolver's call
    from an exit to its return site between them; states: the first 64 states met at
    each entry."""
    count, steps = 0, 0
    while True:
        if len(states.setdefault(entry, [])) < 64:
            states[entry].append((ram, regs))
        count += case(binaries, ram, regs, entry, True, (name, steps), seen)
        steps += 1
        out, ram, regs = expected_run(ram, regs)
        if tuple(out['at']) in (FRAME_END, INT3) or steps == limit:
            return count
        try:
            out, ram, regs = oracle(ram, regs, ENTRIES[2:])
        except ValueError as e:     # the far call past the plane test maps EMS
            if 'external effect' not in str(e) or tuple(out['at']) not in EXITS:
                raise
            seen[('ended', 'at the far call')] += 1
            return count
        entry = ENTRIES.index(out['at'])


def heads(ram, regs, n):
    """The original's states at the next n line heads (+22780, the first the given
    state, a head) and at the line loop's head (+2259F) after the first:
    (heads, the loop's state or None)."""
    out, first = [(ram, regs)], (ram, regs)
    for _ in range(n - 1):
        o, ram, regs = memo_run(ram, regs, [HEAD, FRAME_END], LIMIT, {HEAD: 1})
        if tuple(o['at']) == FRAME_END:
            break
        out.append((ram, regs))
    o, ram, regs = oracle(*first, [LOOP, FRAME_END], limit=LIMIT)
    return out, (ram, regs) if tuple(o['at']) == LOOP else None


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
    with_('the edge list\'s end below 3F1Ch', words=((0x445E, 0x3F18),))
    with_('the edge list\'s end past 445Ch', words=((0x445E, 0x4460),))
    with_('the edge list\'s end not whole records', words=((0x445E, 0x3F1E),))
    with_('the surfaces\' records\' end past 3F1Ch', words=((0x445C, 0x3F1D),))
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


def synthetic(hs, loops):
    """Handled cases on recorded states: the first line with either span
    list's pointer ([2F46h], [2F44h]) at the buffer's end [2F48h] (the wraps to
    [2F4Ah], in no recorded run), the first line drawn again on the spans it wrote,
    the line's screen offset [2F32h] at FEC0h and FF00h (its fills ending at 10000h and
    wrapping), the lists' end inside them (the input list's wrap inside a same-colour run, +22E95) and with the background row [2F34h] 10h on (its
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
    ram, regs = hs[0]                   # the span lists at their buffer's end
    ds = regs['ds'] * 16
    end = ram[ds + 0x2F48] | ram[ds + 0x2F49] << 8
    for off, label in ((0x2F46, 'the output span list at its end'),
                       (0x2F44, 'the input span list at its end')):
        b = bytearray(ram)
        put(b, ds + off, end)
        out.append((label, 1, O.CapturedRAM(bytes(b), ram.captured_bytes, ram.holes), dict(regs)))
    # the line's screen offset [2F32h] near the segment's end (in no recorded run: a
    # line starts at 199 * 140h at most): a line ending at 10000h, and one past it
    # (its fills wrapping at FFFFh)
    for base, label in ((0xFEC0, 'the line ending at 10000h'),
                        (0xFF00, 'the line past FFFFh')):
        b = bytearray(ram)
        put(b, ds + 0x2F32, base)
        out.append((label, 1, O.CapturedRAM(bytes(b), ram.captured_bytes, ram.holes), dict(regs)))
    # the line drawn again (+22E95's wrap inside a same-colour run): the spans the
    # original's line wrote from [2F46h] as the input list at [2F44h], every span
    # then its entry's, the lists' end [2F48h] at a coloured entry in its middle
    o, after, _ = memo_run(ram, regs, [HEAD, FRAME_END], LIMIT, {HEAD: 1})
    es = regs['es'] * 16
    out0 = ram[ds + 0x2F46] | ram[ds + 0x2F47] << 8
    out1 = after[ds + 0x2F46] | after[ds + 0x2F47] << 8
    spans = bytes(after[es + out0:es + out1])
    ptr = ram[ds + 0x2F44] | ram[ds + 0x2F45] << 8
    mid = [k for k in range(len(spans) // 4, len(spans) // 2) if spans[2 * k + 1]]
    assert tuple(o['at']) == HEAD and out1 > out0 and mid, 'no coloured span in the first line'
    b = bytearray(ram)
    b[es + ptr:es + ptr + len(spans)] = spans
    put(b, ds + 0x2F48, ptr + 2 * mid[0])
    out.append(('the line drawn again, the input list ending inside it', 1,
                O.CapturedRAM(bytes(b), ram.captured_bytes, ram.holes), dict(regs)))
    b = bytearray(ram)                  # the background row 10h bytes on: the
    row = ram[ds + 0x2F34] | ram[ds + 0x2F35] << 8    # continuation's ADD sets AF
    put(b, ds + 0x2F34, row + 0x10)
    out.append(('the background row offset by 10h', 1,
                O.CapturedRAM(bytes(b), ram.captured_bytes, ram.holes), dict(regs)))
    for ram, regs in AT_22C46:
        ds = regs['ds'] * 16
        top = ram[ds + 0x2F38] | ram[ds + 0x2F39] << 8
        depth = ram[ds + 0x2F36] | ram[ds + 0x2F37] << 8
        if top != 0xFFFF and depth != 0:
            out.append(('the call at +22C95', 4, ram, dict(regs, bx=0x80, ax=top)))
            break
    else:
        raise AssertionError('no state at +22C46 can reach +22C95')
    for k, (ram, regs) in enumerate(hs[::8]):
        out.append((f'the plane test, line {k}', -1, overlapping(ram, regs), dict(regs)))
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
        out.append((f'two surfaces stacked, line {k}', -4, stacked, dict(regs)))
        es = regs['es'] * 16                # surface 1's object names 2 in its fifth
        obj = es + (b[ds + 0x29C8] | b[ds + 0x29C9] << 8)   # byte: no plane test
        named = bytearray(b)
        named[obj + 0x16] = 2
        out.append((f'two surfaces stacked, one named in the other\'s fifth byte, line {k}', -4,
                    O.CapturedRAM(bytes(named), ram.captured_bytes, ram.holes), dict(regs)))
        out.append((f'two surfaces stacked, the call at +22C95, line {k}', -4, stacked,
                    dict(regs, bx=0x80, ax=top)))
        # one surface stacked, BX the background: the stack resolver ends normally
        # (its swap, [2F36h] and [2F3Dh] written), then the call at +22C43 meets the
        # plane test and the native leaves at +22C95
        b = bytearray(overlapping(ram, regs))
        put(b, ds + 0x2F36, 2)
        put(b, ds + 0x324E, 1)
        b[ds + 0x2F3D] = 1
        out.append((f'one surface stacked, the call at +22C95, line {k}', -4,
                    O.CapturedRAM(bytes(b), ram.captured_bytes, ram.holes),
                    dict(regs, bx=0x80, ax=top)))
        # none counted, only the two overlapping: the top leaving leaves FFFFh, and
        # the stack resolver at +22893 or +22CC5 folds them
        b = bytearray(overlapping(ram, regs, (1, 2)))
        put(b, ds + 0x2F36, 4)
        put(b, ds + 0x324E, 1)
        put(b, ds + 0x3250, 2)
        b[ds + 0x2F3D] = 0
        out.append((f'two surfaces stacked uncounted, line {k}', -4,
                    O.CapturedRAM(bytes(b), ram.captured_bytes, ram.holes), dict(regs)))
        b[ds + 0x2F3C] = -b[ds + 0x2F3C] & 0xff      # the run's phase turned: the top
        out.append((f'two surfaces stacked uncounted, the phase turned, line {k}', -4,
                    O.CapturedRAM(bytes(b), ram.captured_bytes, ram.holes), dict(regs)))
    # the merge meeting equal keys as the line's last events: the smaller of the
    # two lists' last keys set to the larger (both lists stay sorted), the frame
    # cut to end after the line, so DI there is the pointer the merge took last
    for k, (ram, regs) in enumerate(hs):
        ds, es = regs['ds'] * 16, regs['es'] * 16
        word = lambda a: ram[a] | ram[a + 1] << 8
        end_a, end_b = word(ds + 0x445E), word(ds + 0x445C)
        if end_a < 0x3F1C + 4 or end_b < 0x39DC + 3:
            continue
        ptr_a, ptr_b = word(ds + end_a - 2), word(ds + end_b - 2)
        key_a, key_b = word(es + ptr_a), word(es + ptr_b)
        if key_a == key_b or (max(key_a, key_b) >> 7 & 0x1FF) >= word(ds + 0x4F1D):
            continue            # equal already, or past the line's width
        b = bytearray(ram)
        put(b, es + (ptr_a if key_a < key_b else ptr_b), max(key_a, key_b))
        put(b, ds + 0x4F29, (word(ds + 0x2F30) + 1) & 0xFFFF)
        out.append((f'the merge meeting equal keys last, line {k}', -1,
                    O.CapturedRAM(bytes(b), ram.captured_bytes, ram.holes), dict(regs)))
    if not any(o[0].startswith('the merge meeting equal keys') for o in out):
        raise AssertionError('no head with both edge lists')
    # a chunk ending inside a record (FFFFh, then its surface byte) with no next
    # chunk: the INT 3 at +22614
    ram, regs = loops[0]
    ds, es = regs['ds'] * 16, regs['es'] * 16
    line = ram[ds + 0x2F30] | ram[ds + 0x2F31] << 8
    b = bytearray(ram)
    put(b, ds + ((0xD016 + 2 * line) & 0xFFFF), 0xFFF0)
    put(b, es + 0xFFF0, 3)
    put(b, es + 0xFFF2, 0xFFFF)
    b[es + 0xFFF4] = 5
    out.append(('a chunk ending inside a record: the INT 3', 0,
                O.CapturedRAM(bytes(b), ram.captured_bytes, ram.holes), dict(regs)))
    # DH as a sort leaves it, seen at the frame's end: a line with new edges (so
    # +2269C runs) whose walk writes no DX: its first run (80h, then 1FFh) past
    # the width and no edge to reset ([2D5Fh] 0), the frame cut after it
    for lram, lregs in loops:
        lds, les = lregs['ds'] * 16, lregs['es'] * 16
        word = lambda a: lram[a] | lram[a + 1] << 8
        lline = word(lds + 0x2F30)
        if not word(lds + ((0xD016 + 2 * lline) & 0xFFFF)):
            continue
        c = bytearray(lram)
        run = les + word(lds + 0x2F1C)
        c[run:run + 3] = b'\x80\x00\xff'
        c[lds + 0x2D5F] = 0
        put(c, lds + 0x4F29, (lline + 1) & 0xFFFF)
        out.append(('a line with new edges whose walk writes no DX', 0,
                    O.CapturedRAM(bytes(c), lram.captured_bytes, lram.holes), dict(lregs)))
        break
    else:
        raise AssertionError('no line loop head with new edges')
    # a chunk of 7Eh bytes (42 records of 0) whose header above 7Eh links to the
    # one above: its records listed, then the INT 3 there
    put(b, ds + ((0xD016 + 2 * line) & 0xFFFF), 0xFE00)
    put(b, es + 0xFE00, 0xFFF0)
    b[es + 0xFE02:es + 0xFE80] = bytes(0x7E)
    out.append(('a chunk linking to the next: its records, then the INT 3', 0,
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
        out.append((f'{p.parts[-3]}/{p.name}', cut(ram, regs), regs))
    return out


def cut(ram, regs):
    """The frame's line count [4F29h] at most LINES past the line [2F30h]: the
    original and the native both end the frame there (a state like any other)."""
    ds = regs['ds'] * 16
    line = ram[ds + 0x2F30] | ram[ds + 0x2F31] << 8
    count = ram[ds + 0x4F29] | ram[ds + 0x4F2A] << 8
    b = bytearray(ram)
    put(b, ds + 0x4F29, min(count, line + LINES))
    return O.CapturedRAM(bytes(b), ram.captured_bytes, ram.holes)


def check(text: str, entries, prepared, report=False) -> int:
    hs, loops = prepared
    count, seen = 0, Counter()
    with tempfile.TemporaryDirectory(prefix='span-walk-') as d:
        binaries = [native_binary(Path(d), text, k) for k in range(len(ENTRIES))]
        states = {}
        for name, ram, regs in entries:
            count += chain(binaries, name, ram, regs, seen, states, entry=1)
        for k, (ram, regs) in enumerate(loops):
            count += chain(binaries, f'the line loop after {entries[k][0]}', ram, regs, seen, states, entry=0)
        for label, entry, ram, regs in synthetic(hs, loops):
            if entry < 0:       # its steps chained (from entry -k: k)
                count += chain(binaries, label, ram, regs, seen, {}, limit=STEPS, entry=-entry)
            else:
                count += case(binaries, ram, regs, entry, True, label, seen)
        for label, ram, regs in declines(entries[0][1], entries[0][2]):
            count += case(binaries, ram, regs, 0, False, label, seen)
    left = sorted(set(range(len(RESUMES))) - {k[1] for k in seen if k[0] == 'resume'})
    assert not left, f'endpoints never reached: {[hex(RESUMES[k][1] + IPB) for k in left]}'
    if report:
        print('steps by entry:', {k[1]: v for k, v in sorted(seen.items()) if k[0] == 'entry'},
              'by resume:', {k[1] + 1: v for k, v in sorted(seen.items()) if k[0] == 'resume'},
              'ended:', seen[('ended', 'at the far call')])
    return count


def prepare(entries):
    """The line heads after each recorded entry (the first 12) and the line loop's
    head after it."""
    hs, loops = [], []
    for name, ram, regs in entries:
        h, loop = heads(ram, regs, 12)
        hs += h
        if loop is None:
            raise AssertionError(f'{name}: no line loop head after it')
        loops.append(loop)
    return hs, loops


def main() -> int:
    setup()
    entries = recorded()
    prepared = prepare(entries)
    text = sources()
    print('span walk:', check(text, entries, prepared, report=True), 'runs pass', flush=True)
    if '--sabotage' in sys.argv:
        only = [a for a in sys.argv[1:] if not a.startswith('--')]
        for name, old, new in PLANTS:
            if only and not any(o in name for o in only):
                continue
            assert text.count(old) == 1, f'plant {name}: its line is not in the source once'
            try:
                check(text.replace(old, new), entries, prepared)
            except AssertionError as e:
                print(f'plant {name} caught: {str(e)[:160]}', flush=True)
            else:
                raise AssertionError(f'plant {name} escaped')
    return 0


if __name__ == '__main__':
    sys.exit(main())
