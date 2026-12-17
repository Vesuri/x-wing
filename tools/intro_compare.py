#!/usr/bin/env python3
"""Report full PAL intro A/B runs against the same DOS copy and PCM tape."""

import argparse
from collections import defaultdict
import json
from pathlib import Path
import re
import struct

from dos_reference import CONFIGURED_SB, ROOT, pins, sha256
from intro_display_phases import elapsed, mean_ms
import intro_timing as intro
from reference import frame


def speech_names(trace):
    member = 'RESOURCE/SPEECH.LFD'
    archive = CONFIGURED_SB / 'XWING' / member
    if sha256(archive) != pins(ROOT / 'manifest/dos-installed.sha256')[member]:
        raise ValueError(f'{archive}: original speech archive differs from its pin')
    data = archive.read_bytes()
    clips = []
    offset = 0
    while offset < len(data):
        kind, name, length = struct.unpack_from('<4s8sI', data, offset)
        start = offset + 16
        offset = start + length
        if offset > len(data) or kind != (b'RMAP' if start == 16 else b'BLAS'):
            raise ValueError(f'{archive}: unexpected resource header at {start - 16}')
        if kind == b'BLAS':
            if length < 34 or data[start:start + 4] != b'SBL ':
                raise ValueError(f'{archive}: invalid Sound Blaster block at {start}')
            # The PCM follows the 33-byte header and precedes the terminator.
            clips.append((name.rstrip(b'\0').decode('ascii'), data[start + 33:offset - 1]))
    found = {}
    for block in intro.dma_blocks(trace):
        if len(block) > 1:
            names = [name for name, clip in clips if block in clip]
            if names:
                found[f'{len(block)}:{intro.fnv(block):016x}'] = names
    return found


def add_ready_intervals(directory, rows, indices, copy_count):
    log = (directory / 'gdb.log').read_text()
    if len(re.findall(r'^INTRO_PHASES [1-9]\d*$', log, re.M)) != 1:
        raise ValueError(f'{directory}: missing display phase endpoint')
    ready = intro.records(directory, 'ready', '>II', copy_count)
    # A frame's ready stamp belongs to its last copy, before the next anchor.
    by_frame = [ready[copy - 1] for copy in (*indices[1:], copy_count)]
    for row in rows:
        stamps = by_frame[row['first'] - 1:row['last']]
        clocks = []
        rejected = sum(not elapsed(before, after, clocks)
                       for before, after in zip(stamps, stamps[1:]) if before[0] and after[0])
        row.update(ready_interval_ms=mean_ms(clocks), ready_intervals=len(clocks),
                   ready_rejected=rejected, ready_possible=len(stamps) - 1)


def compare(trace, baselines, candidates):
    dos_end, dos, dos_audio = intro.read_dos(trace)
    indices = intro.anchors(dos)
    dos_frames = [dos[i].ms for i in indices]
    speech = speech_names(trace)
    _, _, _, _, baseline_screens = intro.read_amiga(baselines[0])
    checkpoints = []
    for i, (number, _, _, _) in enumerate(intro.SHOTS):
        actual = baseline_screens[i * 64768:(i + 1) * 64768]
        original = frame(trace / f'snap-shot-{number}')
        checkpoints.append(dict(frame=number, dos_pixels_match=actual[:64000] == original[:64000],
                                dos_dac_match=actual[64000:] == original[64000:]))

    presets = defaultdict(lambda: dict(baseline=[], candidate=[]))
    for arm, directories in (('baseline', baselines), ('candidate', candidates)):
        for directory in directories:
            meta = json.loads((directory / 'intro.json').read_text())
            if meta['setup'] not in ('a1200-030', 'a1200-040') or meta['extra'] or meta['profile']:
                raise ValueError(f'{directory}: expected the unprofiled PAL preset')
            end, copies, _, samples, screens = intro.read_amiga(directory)
            intro.check_sequence(dos, copies)
            if screens != baseline_screens:
                raise ValueError(f'{directory}: screen or DAC checkpoint differs from {baselines[0]}')
            cues = intro.cue_rows(dos_audio, samples, dos_frames, [copies[i].ms for i in indices])
            if any('dos' in cue and 'amiga' not in cue for cue in cues):
                raise ValueError(f'{directory}: missing DOS PCM payload')
            for cue in cues:
                if 'dos' in cue and cue['identity'] in speech:
                    cue['speech_clips'] = speech[cue['identity']]
            scenes = intro.scene_rows(copies, indices)
            add_ready_intervals(directory, scenes, indices, len(copies))
            presets[meta['setup']][arm].append(dict(directory=str(directory), intro_ms=end - copies[0].ms,
                                                   scenes=scenes, cues=cues, **meta))

    for preset, arms in presets.items():
        if not arms['baseline'] or not arms['candidate']:
            raise ValueError(f'{preset}: both arms are required')
        if len({run['fs_uae'] for runs in arms.values() for run in runs}) != 1:
            raise ValueError(f'{preset}: emulator changed between runs')
        for arm, runs in arms.items():
            if len({run['image'] for run in runs}) != 1 or len({run['directory'] for run in runs}) != len(runs):
                raise ValueError(f'{preset}: {arm} needs distinct runs of the same image')
    speech_payloads = sum(f'{sample.size}:{sample.hash:016x}' in speech for sample in dos_audio)
    return dict(dos=dict(intro_ms=dos_end - dos[0].ms, scenes=intro.scene_rows(dos, indices)),
                copies=len(dos), dos_payloads=len(dos_audio), speech_payloads=speech_payloads,
                checkpoints=checkpoints, presets=presets)


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('trace', type=Path)
    ap.add_argument('--baseline', type=Path, nargs='+', required=True)
    ap.add_argument('--candidate', type=Path, nargs='+', required=True)
    args = ap.parse_args()
    print(json.dumps(compare(args.trace, args.baseline, args.candidate), indent=2))


if __name__ == '__main__':
    main()
