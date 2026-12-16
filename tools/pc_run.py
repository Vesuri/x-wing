#!/usr/bin/env python3
"""Run the original under the instrumented DOSBox-X, headless, from a fresh installation.

Copied from Secret Weapons of the Luftwaffe's tools/pc_run.py (commit pinned in
manifest/references.tsv) and adapted. The run directory ref/dosbox/runs/<name> must be
new. It holds c/XWING (a fresh copy of the verified installation configured for the
Sound Blaster), trace/ (hook outputs), dosbox-x.log, stdout.txt and result.txt.

The machine is reference/dosbox-x-sb.conf (P10): a 386 at 30,000 cycles/ms with a Sound
Blaster 2.0 and its OPL2. --adlib: reference/dosbox-x.conf, AdLib only, and the AdLib
installation, kept for the pinned AdLib set and the FM references only (the owner dropped
the AdLib setup 2026-11-27, docs/dos-reference.md). The tracer arms at XWING.EXE's MZ entry and sets the BIOS tick count
(XWING_BIOS_TICKS, default 0) and the DOS date (1993-02-01), so the DOS clock does not
come from the host.

Exit status: 0 success (the --exit-after snapshot was reached), 2 time limit, 3 guest
fault, 4 emulator failure. A time limit is never success.
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
from pathlib import Path

from dos_reference import fresh_game, new_run
from dosbox_x import DOSBOX, verify as verify_emulator
import seeds
from extract_original_data import ROOT

CONF = ROOT / 'reference/dosbox-x.conf'
CONF_SB = ROOT / 'reference/dosbox-x-sb.conf'  # P10, the default
LAUNCH = ['c:', 'cd \\xwing', 'xwing']

EXIT_SUCCESS, EXIT_LIMIT, EXIT_FAULT, EXIT_EMULATOR = 0, 2, 3, 4


def classify(run: Path, returncode: int) -> tuple[int, str]:
    trace = run / 'trace'
    exit_file = trace / 'exit.txt'
    if exit_file.exists():
        return EXIT_SUCCESS, exit_file.read_text().strip()
    events = trace / 'events.csv'
    if events.exists():
        for line in events.read_text(errors='replace').splitlines():
            if ',fault,' in line:
                return EXIT_FAULT, f'guest fault: {line}'
    if not (trace / 'summary.txt').exists():
        return EXIT_EMULATOR, f'emulator exited {returncode} without trace output'
    return EXIT_LIMIT, 'time limit'


def kill(run: Path) -> None:
    """DOSBox-X ignores SIGTERM; the shared helper checks the pid's identity and kills it."""
    subprocess.run(['/bin/bash', '-c',
                    '. amiga/env.sh; . "$FSUAE_COMMON"; fsuae_kill_recorded "$1" dosbox-x',
                    'pc_run', str(run / 'dosbox-x.pid')], cwd=ROOT, check=True)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument('name')
    parser.add_argument('--time-limit', type=int, default=60, help='emulated seconds')
    parser.add_argument('--deadline', type=int, default=0,
                        help='host seconds before the recorded pid is killed (default: 3x limit + 60)')
    parser.add_argument('--snapshots', default='', help='name@MODULE+HEX[#N],...')
    parser.add_argument('--exit-after', default='', help='snapshot name that ends the run')
    parser.add_argument('--keys', default='',
                        help='MODULE+HEX[#N]=key/mx+N/my-N/mb0..7,... (mouse actions are immediate)')
    parser.add_argument('--key-hold', type=int, default=None)
    parser.add_argument('--bios-ticks', type=int, default=0)
    parser.add_argument('--services', action='store_true',
                        help='log every software INT from module code with entry/return registers')
    parser.add_argument('--joystick', action='store_true',
                        help='enable deterministic joystick inputs and record exact gameport accesses')
    parser.add_argument('--retrace', action='store_true',
                        help='record every VGA input status (3DAh) read by module code (trace/retrace.csv)')
    parser.add_argument('--rep-chunks', action='store_true',
                        help='record the decoder slices of every REP at a poll point (trace/rep.csv)')
    parser.add_argument('--adlib', action='store_true',
                        help='the AdLib machine (reference/dosbox-x.conf) and installation '
                             '(tmp/dos/configured), for the pinned AdLib set and the FM '
                             'references only; by default the Sound Blaster machine '
                             '(reference/dosbox-x-sb.conf) and installation '
                             '(tmp/dos/configured-sb), with its DSP and DMA streams '
                             '(trace/sound.csv, trace/dma.csv)')
    parser.add_argument('--fastyes', action='store_true',
                        help='use FASTYES.CFG as OPTIONS.CFG in the fresh run, as amiga/run.sh does')
    parser.add_argument('--opl', action='store_true',
                        help='log every AdLib register write with emulated ms (trace/opl.csv)')
    parser.add_argument('--probes', default='',
                        help='MODULE+HEX:N=name,...: log entry ms and N far-call stack words')
    parser.add_argument('--polls', type=Path,
                        help='translator poll points: hardware interrupts only there, logged')
    parser.add_argument('--bypass', default='',
                        help="MODULE+HEX:LEN:QUESTION: the port's copy-protection bypass at that call")
    parser.add_argument('--set', action='append', default=[], help='extra DOSBox-X setting')
    parser.add_argument('--seed', action='append', default=[], type=Path,
                        help='a pinned file placed in C:\\XWING before the run (tools/seeds.py)')
    args = parser.parse_args()
    args.sb = not args.adlib

    verify_emulator()
    run = new_run('pc', args.name)
    fresh_game(run, configured='sb' if args.sb else True)
    if args.fastyes:
        game = run / 'c/XWING'
        (game / 'OPTIONS.CFG').write_bytes((game / 'FASTYES.CFG').read_bytes())
    seeds.place(args.seed, run / 'c/XWING')
    (run / 'trace').mkdir()
    env = dict(os.environ, SDL_VIDEODRIVER='dummy', SDL_AUDIODRIVER='dummy',
               XWING_TRACE='1', XWING_TRACE_DIR=str(run / 'trace'),
               XWING_FIXED_FILE_CLOCK='1', XWING_BIOS_TICKS=str(args.bios_ticks),
               XWING_SNAPSHOTS=args.snapshots, XWING_EXIT_AFTER=args.exit_after,
               XWING_KEYS=args.keys)
    for var in ('XWING_JOYSTICK', 'XWING_RETRACE', 'XWING_SERVICES', 'XWING_OPL', 'XWING_SB', 'XWING_PROBES', 'XWING_POLLS',
                'XWING_KEY_HOLD', 'XWING_REP_CHUNKS', 'XWING_SCRIPT', 'XWING_BYPASS'):
        env.pop(var, None)
    if args.joystick:
        env['XWING_JOYSTICK'] = '1'
    if args.retrace:
        env['XWING_RETRACE'] = '1'
    if args.rep_chunks:
        env['XWING_REP_CHUNKS'] = '1'
    if args.services:
        env['XWING_SERVICES'] = '1'
    if args.opl:
        env['XWING_OPL'] = '1'
    if args.sb:
        env['XWING_SB'] = '1'
    if args.probes:
        env['XWING_PROBES'] = args.probes
    if args.polls:
        env['XWING_POLLS'] = str(args.polls.resolve())
    if args.bypass:
        env['XWING_BYPASS'] = args.bypass
    if args.key_hold is not None:
        env['XWING_KEY_HOLD'] = str(args.key_hold)
    command = [str(DOSBOX), '-conf', str(CONF_SB if args.sb else CONF), '-nogui', '-nomenu', '-silent', '-fastlaunch',
               '-time-limit', str(args.time_limit),
               '-set', f'log logfile={run / "dosbox-x.log"}',
               '-set', f'dosbox captures={run / "capture"}']
    for setting in args.set:
        command += ['-set', setting]
    command += ['-c', f'mount c "{run / "c"}"']
    for line in LAUNCH:
        command += ['-c', line]
    command += ['-c', 'exit']
    (run / 'clock-inputs.json').write_text(json.dumps({
        'host_file_clock': '1993-02-01T12:00:00', 'basis': 'local calendar',
        'dos_date': '1993-02-01', 'bios_ticks': args.bios_ticks}, indent=2) + '\n')
    deadline = args.deadline or args.time_limit * 3 + 60
    with open(run / 'stdout.txt', 'w') as out:
        proc = subprocess.Popen(command, cwd=run, env=env, stdout=out, stderr=subprocess.STDOUT)
        (run / 'dosbox-x.pid').write_text(f'{proc.pid}\n')
        try:
            returncode = proc.wait(timeout=deadline)
        except BaseException:
            kill(run)
            proc.wait()
            returncode = -1
    status, reason = classify(run, returncode)
    if returncode == -1 and status != EXIT_SUCCESS:
        status, reason = EXIT_EMULATOR, f'host deadline {deadline}s'
    (run / 'result.txt').write_text(f'{status} {reason}\n')
    print(f'{args.name}: {reason}')
    return status


if __name__ == '__main__':
    sys.exit(main())
