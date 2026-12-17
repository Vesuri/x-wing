# X-Wing — Amiga

An unofficial Amiga port of the 1993 PC space combat simulator **X-Wing 1.0** by
LucasArts and Totally Games. It runs the original game, translated from PC to Amiga
code, as the PC's VGA version on AGA, with the music, sound effects and speech of a
Sound Blaster on Paula.

Current release: **1.0 (17.12.2026)**. Download it from
[Releases](https://github.com/Vesuri/x-wing/releases).

## What to expect from 1.0

- The whole game runs: training, historical missions, the Tour of Duty, the tech room
  and the film room, with music, sound effects and speech.
- Partly optimized: busy flight scenes and nebulae still slow down, most on a 68030.
- Where the game does something the port does not support, it stops rather than
  guessing: WHDLoad shows "X-Wing stopped", a Shell shows a line starting with
  `XWING_STOP`. Please [report it](https://github.com/Vesuri/x-wing/issues) with that
  line and what you were doing.
- Saving under WHDLoad has not been tested yet; keep copies of pilots you care about.
- The first start takes longer while the sound effects are prepared.
- Roland and General MIDI music are not supported.
- The copy-protection question is skipped.

## Requirements

- An AGA Amiga with Kickstart 3.0+ and a 68020 or better; **68030 or better
  recommended**.
- **2 MB Chip RAM and 8 MB Fast RAM**; with WHDLoad, more than 8 MB Fast RAM, WHDLoad 17+
  and a Kickstart 3.1 image.
- Installer 43+.
- The five PC floppies of **X-Wing 1.0** as disk images or files. CD-ROM editions are
  not supported.

No original game files, Kickstart image or WHDLoad are included.

## Installation

Extract the archive, open the **X-Wing Install** drawer and run **Install**. Choose
where to install and where the disks are. Updating keeps your pilots and films.

Start **X-Wing** directly, or **X-Wing (WHDLoad)**, where **Help** quits at any time.

The [ReadMe](release/ReadMe) has the full instructions.

## Controls

Keyboard and mouse work as in the PC original (keys at their US keyboard positions);
see the original manual. A joystick in port 2 works as the cursor keys and its buttons
as the mouse buttons. For a proportional joystick, set the tool type `ANALOGJOYSTICK`
(WHDLoad: Custom1).

## Building

See [building](docs/building.md).

## Credits and licensing

X-Wing and its original assets belong to their respective copyright holders. This is an
unofficial fan port, not affiliated with or endorsed by them. Amiga port by Vesa
Halttunen (Vesuri).

The install helper uses the AmigaXDev installer helpers (LGPL-2.1-or-later; see
[its README](tools/install-data/README.md)). That licence applies to the helper only,
not to the original game.
