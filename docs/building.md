# Building X-Wing for the Amiga

The game uses `m68k-amiga-elf-gcc`, `elf2hunk` and vasm; the WHDLoad slave also needs
the WHDLoad SDK includes. The environment comes from AmigaXDev's `make setup`
(`~/.local/share/amiga/env.sh`).

```sh
make release          # dist/X-Wing-$(cat VERSION).lha, audited; clean tree only
make amiga            # standalone executable: amiga/out/XWing.exe
make help             # every target: references, translator gates, replays, sound
```

The tests compare the port with the original running under a scripted DOSBox-X. They
need the inputs below, which you supply yourself, read-only, at these paths. Git
ignores them, and `manifest/` pins their SHA-256. Building the reference also needs
DOSBox-X's build dependencies (`make dos-emulator`); the Macintosh reference
setup needs MAME 0.289, hfsutils and 7zz.

| Path | What |
|---|---|
| `tmp/originals/000110_x-wing.7z` | the DOS floppy release, five 1.44 MB images, 6,868,271 bytes, SHA-256 `c3efc7a4…a60b8c` |
| `tmp/X-Wing-Manual.pdf` | the DOS release's Starfighter Pilot Manual, a 9-page scan holding the copy-protection code-names, SHA-256 `d4596c98…993a61` |
| `ref/films/COMBAT.CLP` | the owner's combat film for m17 (`make dos-play`, X-Wing mission 4), 31,327 bytes, SHA-256 `f88e61a1…100125` |
| `tmp/originals/xwingdemo.sea__1.hqx` | the Macintosh demo, 8,805,322 bytes, SHA-256 `1cd9cf7a…dfd0cb` |
| `ref/mame/roms/macqd700/420dbff3.rom` | Quadra 700/900 ROM, 1 MiB, MAME SHA-1 `7a8ee468d16e64f2ad10cb8d1a45e6f07cc9e212` |
| `ref/mame/roms/adbmodem/342s0440-b.bin` | ADB modem ROM, MAME SHA-1 `4a35a44605073ae6076a0292e2056ee4d938d1bd` |
| `ref/mame/dl/755_2GB_drive.zip` | Steve Taylor's System 7.5.5 2 GB drive archive |

How the port works, its gates and what comes next are in the [port plan](port-plan.md),
[design](design.md) and [phases](phases.md). Remaining work is in
[open-work.md](open-work.md), and [AGENTS.md](../AGENTS.md) indexes the other docs.
