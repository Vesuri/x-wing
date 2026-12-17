"""Shared anchors and reporting for the complete m02i intro timing fixture."""

from bisect import bisect_right
import csv
from dataclasses import dataclass
from functools import lru_cache
import json
from math import ceil
import re
from statistics import mean, median
import struct

FRONTEND = 'FRONTEND.OVL'
COPY = (0x0E602, 0x0E654)
CALL = (0x0E5FD, 0x0E64F)
END = 0x01C82
DMA = 'ADLIB_W.IMS+05632'
DMA_COUNT = 45
CREDIT_PROFILES = (2344, 2700, 3488)
SCENES = {
    1: 'LucasArts logo', 49: 'A long time ago', 85: 'STAR WARS zoom', 145: 'Opening crawl',
    734: 'Turkana patrol', 1028: 'Imperial bridge', 1185: 'TIE attack', 1446: 'Wide hangar',
    1563: 'Ackbar', 1640: 'Hangar prep', 1741: 'X-Wing launch', 1882: 'X-Wing formation',
    1931: 'TIE launch', 1980: 'First dogfight', 2037: 'Second dogfight', 2076: 'Last dogfight',
    2145: 'X-Wing logo', 2332: 'Rolling credits',
}
# Frame, copy ordinal (last in the frame), preceding DMA setup ordinal, B hits since
# that DMA setup or the previous snapshot. Snapshot triggers count from the last shot.
SHOTS = ((800, 1674, 2, 874), (1400, 3094, 18, 3), (1580, 3557, 20, 13),
         (1690, 3836, 25, 5), (1810, 4076, 25, 120), (2700, 5972, 45, 580))
PROBES = ','.join([f'{FRONTEND}+{offset:05x}:0=frame_{site}' for offset, site in zip(COPY, 'ab')]
                  + [f'{DMA}:0=dma_ready', f'{FRONTEND}+{END:05x}:0=end'])


def snapshot_spec():
    specs = []
    last = 0
    for frame, _, after, hits in SHOTS:
        specs.extend(f'dma-{i}@{DMA}' for i in range(last + 1, after + 1))
        specs.append(f'shot-{frame}@{FRONTEND}+{COPY[1]:05x}#{hits}')
        last = after
    return ','.join(specs + [f'end@{FRONTEND}+{END:05x}'])


@dataclass(frozen=True)
class Copy:
    site: int
    ms: float
    io_ms: float = 0
    clocks: int | None = 0


@dataclass(frozen=True)
class Sample:
    ms: float
    size: int
    rate: int
    hash: int
    replaced: bool = False

    @property
    def identity(self):
        return self.size, self.hash


def fnv(data):
    digest = 0xcbf29ce484222325
    for b in data:
        digest = ((digest ^ b) * 0x100000001b3) & 0xffffffffffffffff
    return digest


def read_dos(trace):
    if (trace / 'exit.txt').read_text().strip() != 'snapshot end':
        raise ValueError(f'{trace}: DOS did not reach the end snapshot')
    with (trace / 'probe.csv').open() as stream:
        rows = list(csv.DictReader(stream))
    events = [Copy('ab'.index(r['name'][-1]), float(r['ms'])) for r in rows
              if r['name'] in {'frame_a', 'frame_b'}]
    dmas = [float(r['ms']) for r in rows if r['name'] == 'dma_ready']
    if len(events) != 7608 or len(dmas) != DMA_COUNT or rows[-1]['name'] != 'end':
        raise ValueError(f'{trace}: incomplete DOS intro probes')
    end = float(rows[-1]['ms'])
    return end, events, dos_samples(trace, dmas)


def dos_samples(trace, dmas):
    """Read programmed block identity before DMA, including samples cut short.

    At ADLIB_W.IMS+05632 BX is the DMA offset, DL the page, CX the count minus
    one. The snapshots precede the DSP's start command. Clock starts at the
    final write of 14h's length to the DSP, not at the first mixer read.
    """
    programmed = []
    for i in range(1, len(dmas) + 1):
        shot = trace / f'snap-dma-{i}'
        regs = {key: int(word, 16) for key, word in re.findall(
            r'\b(bx|cx|dx)=([0-9a-f]+)', (shot / 'regs.txt').read_text())}
        start = ((regs['dx'] & 0xff) << 16) | regs['bx']
        size = regs['cx'] + 1
        data = (shot / 'ram.bin').read_bytes()[start:start + size]
        if len(data) != size:
            raise ValueError(f'{shot}: DMA bytes outside snapshot')
        programmed.append((size, fnv(data)))

    with (trace / 'sound.csv').open() as stream:
        writes = [(float(r['ms']), int(r['value'], 16)) for r in csv.DictReader(stream)
                  if (r['module'], r['offset'], r['direction'], r['port']) ==
                  ('ADLIB_W.IMS', '0x054b2', 'out', '0x22c')]
    samples = []
    rate = 0
    writes = iter(writes)
    for ms, cmd in writes:
        if cmd == 0x40:
            _, tc = next(writes)
            rate = 1000000 // (256 - tc)
        elif cmd in {0xe2, 0xe4}:
            next(writes)  # DSP initialization, one argument
        elif cmd == 0x14:
            _, lo = next(writes)
            start_ms, hi = next(writes)
            size = 1 + lo + (hi << 8)
            dma = bisect_right(dmas, ms) - 1
            if dma < 0 or programmed[dma][0] != size or (size > 1 and not rate):
                raise ValueError(f'{trace}: DSP start at {ms} ms lacks its DMA setup or time constant')
            if size > 1:
                samples.append(Sample(start_ms, size, rate, programmed[dma][1]))
        elif cmd not in {0xd0, 0xd1, 0xd3, 0xd4, 0xe1, 0xe8}:
            raise ValueError(f'{trace}: unrecognized DSP command {cmd:02x} at {ms} ms')
    if not samples:
        raise ValueError(f'{trace}: no intro sound samples')
    return samples


def records(directory, name, fmt, count):
    data = (directory / f'{name}.bin').read_bytes()
    if len(data) != struct.calcsize(fmt) * count or not count:
        raise ValueError(f'{directory}: incomplete {name} buffer')
    return list(struct.iter_unpack(fmt, data))


def beam_clocks(field0, beam0, field1, beam1):
    def offset(beam):
        return ((beam >> 8) & 0x1ff) * 227 + (beam & 0xff)

    fields = field1 - field0
    long0, long1 = bool(beam0 & 0x80000000), bool(beam1 & 0x80000000)
    long_fields = fields * long0 if long0 == long1 else fields // 2 + (fields % 2) * long0
    elapsed = (fields * 312 + long_fields) * 227 + offset(beam1) - offset(beam0)
    if fields < 0 or elapsed < 0:
        raise ValueError(f'inconsistent PAL beam stamps at fields {field0} and {field1}')
    return elapsed


def copy_stamp(f0, b0, field, beam, io, site):
    try:
        clocks = beam_clocks(f0, b0, field, beam)
    except ValueError:
        # A sample across beam rollover can combine the old VPOSR with the new
        # VHPOSR. The game field counter still dates the copy for cadence.
        clocks = None
    return Copy(site, field * 20, io * 20, clocks)


def read_amiga(directory, allow_prefix=False):
    text = (directory / 'gdb.log').read_text()
    matches = re.findall(r'^INTRO_OK (\d+) (\d+) (\d+) (\d+) (\d+)$', text, re.M)
    if len(matches) != 1:
        raise ValueError(f'{directory}: missing unique Amiga endpoint')
    end, copies, shows, samples, shots = map(int, matches[0])
    if shots != len(SHOTS) and not (allow_prefix and shots == len(SHOTS) - 1):
        raise ValueError(f'{directory}: missing shot captures')
    events = [copy_stamp(*row) for row in records(directory, 'copies', '>IIIIHH', copies)]
    display = records(directory, 'shows', '>IIII', shows)
    audio = [Sample(field * 20, n, rate, (hi << 32) | lo, bool(replaced))
             for field, n, rate, replaced, hi, lo in records(directory, 'samples', '>IIIIII', samples)
             if n > 1]
    screens = (directory / 'screens.bin').read_bytes()
    if len(screens) != shots * 64768 or not audio or not end:
        raise ValueError(f'{directory}: missing screens or sound')
    if any(b.ms < a.ms for a, b in zip(events, events[1:])) or events[-1].ms >= end * 20:
        raise ValueError(f'{directory}: copy stamps outside the recorded intro')
    if any(queued >= shown or copy > copies for _, queued, shown, copy in display):
        raise ValueError(f'{directory}: invalid display handoff')
    return end * 20, events, display, audio, screens


def anchors(events):
    indices = []
    for i, event in enumerate(events):
        if not indices or event.ms - events[indices[-1]].ms >= 5:
            indices.append(i)
    if len(indices) != 3518:
        raise ValueError(f'original frame count changed ({len(indices)} instead of 3518)')
    for frame, call, _, _ in SHOTS:
        if indices[frame] != call or events[call - 1].site != 1:
            raise ValueError(f'original screenshot anchor moved at frame {frame}')
    return indices


def check_sequence(dos, amiga):
    for i, (expected, actual) in enumerate(zip(dos, amiga), 1):
        if expected.site != actual.site:
            raise ValueError(f'copy site mismatch at call {i}')
    if len(dos) != len(amiga):
        raise ValueError(f'copy stream length mismatch: DOS {len(dos)}, Amiga {len(amiga)}')


def scene_rows(events, indices):
    times = [events[i].ms for i in indices]
    copy_times = [[p.clocks for p in events[a:b]]
                  for a, b in zip(indices, [*indices[1:], len(events)])]
    rows = []
    starts = [*SCENES, len(times) + 1]
    for first, stop in zip(starts, starts[1:]):
        iv = [times[i] - times[i - 1] for i in range(first, stop - 1)]
        cut = times[first - 1] - times[first - 2] if first > 1 else 0
        brackets = copy_times[first - 1:stop - 1]
        complete = [sum(frame) for frame in brackets if None not in frame]
        rows.append(dict(scene=SCENES[first], first=first, last=stop - 1, ms=sum(iv),
                         mean=mean(iv), median=median(iv), p95=sorted(iv)[ceil(.95 * len(iv)) - 1],
                         cut_ms=cut, copy_ms_per_frame=mean(complete) / 3546.895 if complete else None,
                         copy_frames_sampled=len(complete), rejected_copy_brackets=sum(f.count(None) for f in brackets),
                         cut_io_ms=events[indices[first - 1]].io_ms - events[indices[first - 2]].io_ms
                         if first > 1 else 0))
    return rows


def match_samples(dos, amiga, dos_frames, amiga_frames):
    # Longest in-order identity match, using the nearest picture position to
    # choose between equal matches for repeated clips. Unpaired cues stay visible.
    before = [bisect_right(dos_frames, s.ms) for s in dos]
    after = [bisect_right(amiga_frames, s.ms) for s in amiga]

    @lru_cache(None)
    def match(i, j):
        if i == len(dos) or j == len(amiga):
            return 0, 0, ()
        candidates = [match(i + 1, j), match(i, j + 1)]
        if dos[i].identity == amiga[j].identity:
            n, cost, pairs = match(i + 1, j + 1)
            candidates.insert(0, (n + 1, cost - abs(before[i] - after[j]), ((i, j), *pairs)))
        return max(candidates, key=lambda m: m[:2])

    return match(0, 0)[2]


def cue_rows(dos, amiga, dframes, aframes):
    pairs = dict(match_samples(dos, amiga, dframes, aframes))
    used = set(pairs.values())

    def describe(samples, i):
        cue = samples[i]
        overlap = 0
        if i:
            previous = samples[i - 1]
            overlap = max(0, previous.ms + 1000 * previous.size / previous.rate - cue.ms)
        return dict(ms=cue.ms, rate=cue.rate, replaced=cue.replaced, nominal_overlap_ms=overlap)

    rows = []
    for i, cue in enumerate(dos):
        frame = max(1, bisect_right(dframes, cue.ms))
        row = dict(identity=f'{cue.size}:{cue.hash:016x}', dos=describe(dos, i), dos_frame=frame)
        if i in pairs:
            j = pairs[i]
            row['amiga'] = describe(amiga, j)
            row['amiga_frame'] = bisect_right(aframes, amiga[j].ms)
            row['picture_offset_delta_ms'] = (amiga[j].ms - aframes[frame - 1]) - (cue.ms - dframes[frame - 1])
        rows.append(row)
    for j, cue in enumerate(amiga):
        if j not in used:
            rows.append(dict(identity=f'{cue.size}:{cue.hash:016x}', amiga=describe(amiga, j),
                             amiga_frame=bisect_right(aframes, cue.ms)))
    return rows


def images(trace, directory, screens, display):
    import reference
    from snap_png import write_png

    def save(label, data):
        pixels, dac = data[:64000], data[64000:]
        palette = [bytes(c * 255 // 63 for c in dac[i:i + 3]) for i in range(0, 768, 3)]
        write_png(directory / label, 320, 200, b''.join(palette[p] for p in pixels))

    shots = []
    for i, (frame, call, _, _) in enumerate(SHOTS):
        start = i * 64768
        save(f'frame-{frame}-amiga.png', screens[start:start + 64768])
        save(f'frame-{frame}-dos.png', reference.frame(trace / f'snap-shot-{frame}'))
        serial, queued, shown, copies = next(entry for entry in display if entry[3] >= call)
        shots.append(dict(frame=frame, copy=call, next_shown_serial=serial,
                          queued_field=queued, shown_field=shown, copies_at_queue=copies))
    return shots


def report(trace, directories):
    dend, dos, dsamples = read_dos(trace)
    indices = anchors(dos)
    dframes = [dos[i].ms for i in indices]
    drows = scene_rows(dos, indices)
    print(f'DOS {trace.parent.name}: {len(dos)} copy passes, {len(indices)} frames, '
          f'{len(dsamples)} SB requests, {(dend - dos[0].ms) / 1000:.3f} s to m02i')
    if not directories:
        for row in drows:
            print(f"{row['scene']:20} {row['ms'] / 1000:7.3f} s, "
                  f"median {row['median']:5.1f} ms, p95 {row['p95']:5.1f} ms")
    for directory in directories:
        meta = json.loads((directory / 'intro.json').read_text())
        aend, amiga, display, asamples, screens = read_amiga(directory)
        check_sequence(dos, amiga)
        arows = scene_rows(amiga, indices)
        atotal = aend - amiga[0].ms
        print(f"\n{meta['setup']} {meta['extra']} ({directory}): {atotal / 1000:.3f} s to m02i")
        print('Scene                   DOS s  Amiga s     Δ s   median/p95 ms       cut DOS/Amiga s')
        for d, a in zip(drows, arows):
            print(f"{d['scene']:20} {d['ms']/1000:8.3f} {a['ms']/1000:8.3f} "
                  f"{(a['ms']-d['ms'])/1000:+7.3f}  {a['median']:6.1f}/{a['p95']:<6.1f} "
                  f" {d['cut_ms']/1000:5.2f}/{a['cut_ms']/1000:5.2f}")
        aframes = [amiga[i].ms for i in indices]
        cues = cue_rows(dsamples, asamples, dframes, aframes)
        paired = sum('dos' in cue and 'amiga' in cue for cue in cues)
        if not paired:
            raise ValueError(f'{directory}: no Sound Blaster identities matched the DOS trace')
        print(f'SB requests matched by sample bytes: {paired}/{len(dsamples)} DOS, {paired}/{len(asamples)} Amiga')
        rejected = sum(row['rejected_copy_brackets'] for row in arows)
        if rejected:
            print(f'Rejected {rejected} inconsistent beam brackets; their field stamps remain in the cadence report')
        shots = images(trace, directory, screens, display)
        (directory / 'intro-report.json').write_text(json.dumps(dict(
            metadata=meta, dos_trace=str(trace), dos_ms=dend-dos[0].ms, amiga_ms=atotal,
            dos=drows, amiga=arows, cues=cues, shots=shots), indent=2) + '\n')
