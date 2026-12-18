# WHDLoad slave

`whdload/XWingSlave.s` (`make whdload` writes `build/whdload/`), copied from Secret Weapons of
the Luftwaffe's `whdload/SwotlSlave.s` (`manifest/references.tsv`) and adapted. SWOTL's
`docs/whdload.md` holds the reasons behind each rule below; the merged rules are in AmigaXDev's
`docs/playbooks/new-port-playbook.md` §13. Test: `tools/test_whdload.py`
(`make test-whdload`). Packaging: [release.md](release.md).

## Model

- **Kickemu:** `kick31.s` boots Kickstart 3.1 in WHDLoad's space. `BOOTDOS` and `HDINIT`
  mount `slv_CurrentDir` (`data`) through kickfs.
- **Start:** `_bootdos` loads `data/X-Wing` (the stripped release image), locks the current
  drawer as PROGDIR, and runs the image through `RunCommand` with a 16 KiB stack and an empty
  argument line. The same image runs from a Shell.
- **Failure:** a nonzero result, from a failed start or a runtime stop, gives
  `TDREASON_FAILMSG` ("X-Wing stopped"). A missing executable gives `TDREASON_DOSREAD`.
- **Header:**
  - `slv_Version` 17, with `WHDLF_NoError|WHDLF_ReqAGA|WHDLF_Req68020`;
  - `BLACKSCREEN`, `INITAGA`, `SEGTRACKER` and `NO68020`;
  - no `STACKSIZE` (kick31's A600 patch);
  - `slv_config` Custom1, the proportional joystick: `_bootdos` reads it with
    `resload_Control` and puts `ANALOGJOYSTICK` ahead of the argument line's tail.
- **Quit key:** Help (`$5f`), which has no entry in `Input.cpp`'s key table.
- **Caches:** `CACHE`. `_bootdos` reads CACR and, if the instruction cache is off (WHDLoad
  without the MMU), sets `CACHECHIP`'s value.

## Memory

- **Reservation:** `CHIPMEMSIZE` is `$200000`. `FASTMEMSIZE` is `$800000`, so ExpMem is
  8.5 MiB with the Kickstart image.
- **Release image (MEASURED):**
  - `.text` 4,130,108 bytes, `.rodata` 6,508 and `.bss` 420,528;
  - guest RAM 1,114,128 bytes with the state block, and the EMS store 1,048,576.
- **Free low-water marks (MEASURED, 2026-12-09):**
  - Setup: the `MemFree` slave, 68030 without MMU, 8 MiB Zorro II plus 16 MiB Zorro III
    Fast, Kickstart 40.68, 6,000 fields from a fresh drawer, so the effects' prerender
    (its 256 KiB render buffer, `SFXADL.LFD`, the driver's file and the `sfx.cache`
    image) is in it.
  - The lowest largest free chunk was 789,912 bytes Fast and 134,160 bytes Chip, with the
    prerendered effects and the speech cache in Chip, the cache taking all but 128 KiB
    (`SB_CHIP_RESERVE`, translator design, Speech: play). The game used about 7.4 MB of
    the 8 MiB, so the reservation is not padding.
  - Without input, that run covers the logo, the intro and the attract sequence, not a
    flight.
  - The file read-ahead buffers (8 KiB per open handle) come from the top of memory
    (`MEMF_REVERSE`), so freeing them leaves no hole below those large allocations.
- **Host:** 8.5 MiB of ExpMem does not fit in an 8 MiB Zorro II board, so WHDLoad needs more
  than 8 MB Fast RAM; at the game's 7.4 MB peak plus the Kickstart image, 8 MiB less the
  system's own use cannot hold it either. On 8 MiB Zorro II it fails with DOS error 103 at the slave's load
  (MEASURED). The 8 MB target is the start without WHDLoad's (`docs/design.md`, Memory).
- **Without WHDLoad:** the installed `X-Wing.info` reaches m01 from Workbench with
  8 MiB Fast on the emulated 68020, 68030 and 68060 (MEASURED on 0.7's sources,
  `make test-release-workbench`). The 68040 preset used its 32 MiB of Zorro III
  Fast. On the stock 68EC020, the 1.0 release image reaches the logo with 7 MiB
  split across 4, 2 and 1 MiB Zorro II boards. It returns code 20 before the
  logo with 4 + 2 MiB and with an additional 256, 512 or 768 KiB split across
  smaller boards (MEASURED, 2026-12-18). This is a startup measurement on
  Kickstart 40.68 with 2 MiB Chip and the installed Workbench icon. The
  recommendation for direct play is 8 MiB. [Workbench test](release.md#pipeline)

## Tests

`tools/test_whdload.py` uses FS-UAE with WHDLoad, Kickstart 3.1 A1200 and the configured DOS
install as `data/`:

| Mode | Slave | Checks |
|---|---|---|
| `smoke` | AmigaXDev's shared `SmokeSlave.s` | the harness |
| `boot` | `BootTest.slave` | kickemu boots |
| `load` | `LoadTest.slave` | LoadSeg and PROGDIR |
| `run` | `XWing.slave` | see below |

A `run`:

- ends by `TIMEOUT` with `COREDUMP`;
- needs "DEBUG caused" at the CIA-A event count, not a fault;
- needs at least half of the original `XWING.EXE`'s 64-byte blocks in guest RAM,
  byte-reversed;
- needs a CACR that matches the cache policy.

Each mode's options:

- `--setup a1200-030`, the default, is a full 68030 on `$FSUAE_ARM` with data-cache
  emulation. `--whdload-mmu` adds WHDLoad's MMU option; `a1200-040` and `a1200-060` need
  `TC=8000`.
- `--z3 KiB` adds Zorro III Fast RAM, on the 32-bit setups only.

Measured on 2026-11-19 on the 68030 without MMU: smoke, boot, load and run pass, with CACR
2011 and 332 of 608 blocks resident.

The CPU matrix (gate 8), the `run` mode with `--z3 16384`, MEASURED on 2026-12-09 on the
release image of 0.7's sources (`b0d371a`):

| Setup | CACR | Blocks resident |
|---|---|---|
| `a1200-030` | 2011 | 331 of 608 |
| `a1200-030 --whdload-mmu` | 2111 | 331 of 608 |
| `a1200-040` | 80008000 | 332 of 608 |
| `a1200-060` | A0808000 | 332 of 608 |

Each passes: the run ends by the timeout, the CACR matches the slave's cache policy and the
game found no stick. `--setup a1200`, the 68020 with 8 MiB of Fast, cannot run it: WHDLoad
cannot allocate the 8.5 MiB of ExpMem and does not return ([Memory](#memory)).
