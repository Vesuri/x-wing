# Release

The Amiga release ships no game data. The user installs it from their own X-Wing DOS 1.0
floppies with `X-WingInstallData` (`tools/install-data`). The installer writes the same
284 files the original `INSTALL.EXE` installs and configures for the Sound Blaster under
DOSBox-X (its "SoundBlaster" entry: `LANDRU.CFG` with `adlib_w`, `OPTIONS.CFG` a copy of
`FASTNO.CFG`; MEASURED: `manifest/dos-configured-sb.sha256`,
`docs/dos-reference.md`), but for `OPTIONS.CFG`: a copy of `FASTYES.CFG`, which differs
from `FASTNO.CFG` only in the byte at offset 12, digital sound effects on (owner decision 2026-12-03,
[design](design.md)).

## Pipeline

The pipeline is copied from Secret Weapons of the Luftwaffe (`manifest/references.tsv`) and
adapted. Its `docs/release.md` holds the converged rules and where each comes from. The slave
is described in [whdload.md](whdload.md).

- **Version:**
  - `VERSION` holds `1.0`.
  - The literal version and date 17.12.2026 appear in the game's `$VER`
    (`src/platform/amiga/version.s`), in the slave's `slv_info` and `$VER`, in the helper's
    `$VER` (`tools/install-data/install_config.h`), in `Install`'s `$VER` and in the ReadMe's
    History.
  - Nothing is stamped at build time, so `tools/check_release.py` asserts all of them.
- **Release image:**
  - `make amiga-release` builds `build/amiga-release` with `RELEASE=1`. The `XWING_RELEASE`
    build takes no diagnostic arguments or tool types, and has no listing; its one option
    is `ANALOGJOYSTICK` (Shell template `ANALOGJOYSTICK/S`, or the icon's tool type).
  - Since 0.2 it is the Sound Blaster build (`RELEASE_DRIVER`, `XWING_DRIVER=ADLIB_W.IMS`:
    speech, P10); `build/gen` is regenerated for that driver when it holds the other.
  - It is stripped with `elf2hunk -s` to `amiga/out/XWing-release.exe`, and its RELOC32
    blocks are split (`tools/hunk_relocs.py`).
  - `hunk_relocs.py --release-of` checks that no symbol or debug hunk remains, and that every
    other record, header included, equals the unstripped `build/amiga-release/out/XWing.exe`.
  - `make release-repro` makes a second clean build in its own directory and `cmp`s the
    stripped images.
- **Package:**
  - `tools/package_release.py` takes an explicit allowlist: `X-Wing` (the stripped image),
    `X-Wing.slave`, `X-Wing.inf`, `X-WingInstallData`, `Install`, `Install.info`, `ReadMe`,
    `ReadMe.info` and `LICENSE.LGPL.txt`, under `X-Wing Install/` with the drawer icon.
    User-visible names keep the dash (owner, 2026-11-22); the build outputs keep theirs.
  - It packs them with AmigaXDev's `amigaxdev.release`: LH5, level-0 headers, sorted
    members and the DOS stamp of 17.12.2026. `tools/_amigaxdev.py` checks the module against
    `manifest/mac-helpers.sha256`.
  - It refuses any member whose SHA-256 is an original's: the five volumes in
    `release/originals.sha256`, and every manifest that pins original material.
  - It refuses to overwrite an archive.
- **Audit:** `tools/check_release.py`:
  - decodes every member with Lhasa, and checks the CRCs, the exact member set and identity
    with the build outputs;
  - checks the HUNK and icon magics and the version strings;
  - checks the ReadMe's sections, including its notice, which from 1.0 no longer says beta, partly optimized or slow;
  - checks the slave header: flags, 2 MiB Chip, 8.5 MiB ExpMem and Help;
  - refuses original file names;
  - scans every member for any 64-byte block, forward or byte-reversed, of the 284 files of
    the configured DOS install and of the five floppy images: 568,966 blocks.
  - Sabotage: a block of `FLIGHT.OVL` planted in the image is caught in either direction.
- **Installer:**
  - `release/Install` is the Installer 43 script, with SWOTL's flow: ReadMe first, the
    WHDLoad and Kickstart checks, `WHDLInstPath`, Remove/Keep and Use existing/Replace.
  - It installs an `X-Wing` drawer: `data/` with the game files and the program
    `data/X-Wing`, `X-Wing.slave`, the ReadMe and two copies of the game icon (a project
    icon), both with a 16 KiB stack. `X-Wing.info` starts the program directly: its
    default tool is `data/X-Wing`, and on a Workbench start the program makes the tool
    file's own drawer current (`amiga_platform.c`, `wb_options`). `X-Wing (WHDLoad).info`
    has WHDLoad as its default tool and the tool types `Slave=X-Wing.slave` and `PreLoad`.
  - 0.1 installed into `XWing`, set up for AdLib. Beside an `XWing/data`, the script says
    so, installs the game files from the disks and copies the old drawer's `#?.PLT` and
    `#?.CLP` (pilots and films) that `X-Wing/data` lacks; the old drawer stays.
  - The helper unpacks into `InstallStaging`, and its output is copied into `data/` only
    after it succeeds.
  - `tools/test_release_installer.py` drives real Installer 43 in FS-UAE on a 68020, with
    the Amiga helper. Modes:
    - `fresh`: images;
    - `files`: `XWING.001`–`005` with disk 1's files;
    - `keep` and `replace`: pilots survive;
    - `upgrade`: beside 0.1's `XWing` drawer with the AdLib setup, the images are
      installed and its pilot and film are copied;
    - `remove`;
    - `bad-disks`: a refused source leaves the install unchanged.
  - The installed tree must equal the configured DOS install, and the two icons must have
    their default tools, tool types and stack.
  - `make test-release-workbench` installs the package (`fresh --keep`) and Workbench
    starts the installed `X-Wing.info` from `SYS:WBStartup` (`amiga/debug.sh`
    `XWING_WORKBENCH`) on the 68030 preset with its 8 MiB Fast (`WORKBENCH_CPU`: 68020, the
    stock 68EC020 A1200 with `WORKBENCH_FAST_KB`, default 8192; 68040, its preset's
    32 MiB of Zorro III; or 68060, 8 MiB). `WORKBENCH_MILESTONE` (default m01-logo)
    names the label.
    The release image must reach it with the Workbench message held
    (`amiga/workbench.gdb.in`). MEASURED 2026-12-09 on 0.7's sources: it passes on all four.
    For the 7 MiB startup check use `WORKBENCH_CPU=68020 WORKBENCH_FAST_KB=4096`
    with `EXTRA_ARGS='--uae_fastmem2_size=2 --uae_fastmem3_size=1'`. Use separate
    boards because FS-UAE rejects a single 6 or 7 MiB Zorro II board. With the
    second board only, the release image still loads and GDB catches return code
    20 before the logo. [Memory results](whdload.md#memory)
  - `make test-save-exit` (`tools/test_save_exit.py`, `amiga/save_exit.gdb`): a save
    and an exit on the 68030. The release image has no `KEYS`, so the non-release image
    runs from a Shell on the configured DOS install. Its `KEYS` script registers the
    pilot LUKE, clicks at the concourse, where m06 saves the pilot, then leaves as m16
    does. It must reach m16's exit point (the INT 21h at XWING.EXE+1660), `plat_exit`
    with the reference's exit code 3 (AX 4C03h, MEASURED) and the program's return of 0
    to the Shell. The `LUKE.PLT` it wrote must equal the reference's m06 file
    (`manifest/milestones.sha256`). It prints the ticks counted onto a ring entry
    (`rt_irq_counted`) and posted. MEASURED on 2026-11-23 with the counted ring: two runs
    passed, with 1,938 and 1,947 ticks counted of about 21,650 posted.
- **Make:**
  - `make release` refuses a tree with uncommitted changes. It builds the release image,
    the slaves and the helper, then packages and audits `dist/X-Wing-$(cat VERSION).lha`
    and writes its `.sha256`.
  - `make release-check` audits that archive again.

## Publishing

`make publish` follows the WHDLoad project's `make release PUBLISH=1`
(`tools/publish_release.py`, adapted from its `common/tools/publish_release.py`).

- **Dry run:** without `PUBLISH=1` it prints the tag, title, files and notes.
- **Checks:** it needs a clean tree. It remakes the build outputs at HEAD, audits the
  archive against them and checks the `.sha256`.
- **Publishing:** with `PUBLISH=1` it also checks the GitHub account (Vesuri) and that HEAD
  is on `main` on GitHub. It pushes a lightweight tag, the version (`0.1`), on HEAD, and
  creates the GitHub release `X-Wing <version> (dd.mm.yyyy)`, a normal release marked
  latest, as the WHDLoad project's (a prerelease is not shown as the latest release).
- **Notes:** the notice (from 1.0; the beta one to 0.9, the early-alpha one to 0.6), then the version's ReadMe
  history items.
- **Assets:** it uploads the archive and its `.sha256`, then downloads the archive again
  to compare.

### 0.1 early alpha

Released ahead of P8 with a reduced gate (`docs/design.md`, "Early alpha 0.1"):

- the archive allowlist and the original-bytes scan;
- matching version strings;
- a reproducible stripped image;
- the WHDLoad slave and the start without WHDLoad, both run on the 68030;
- an installer test;
- a ReadMe that says the port is an unoptimized early alpha.

The rest of gate 8 stays open (`docs/port-plan.md`, P9). The 8 MB Fast RAM target is not met
under WHDLoad ([whdload.md](whdload.md#memory)).

Built by `make release` from `1dfb2a5` on 19.11.2026:

| Artifact | SHA-256 |
|---|---|
| `XWing-0.1.lha`, 1,284,645 bytes | `d335939aad6790fc89a78d68a6fb1dcce478c83492a3822a4535337d5cb0cf93` |
| `XWing` (exe) | `d0db4f9f9ff6956d98481a2bc13c17e2e8462b4946378a4cfd733fb07b4ce847` |
| `XWing.slave` | `d45ad54d7f09911d5e7dea037b0238616b43ed609d46b12855dd38a831c07fbc` |
| `XWingInstallData` | `6beb192d17c1fd67ab6d69b3f8a64d564f8b0d9d37042cfc67b2fb00712bbeb0` |

### 0.2

The Sound Blaster build with its speech, the direct start beside WHDLoad and the `X-Wing`
drawer (`docs/design.md`, "Release 0.2's starts and names"), on 0.1's gate with
`make test-release-workbench` added. Built by `make release` on 23.11.2026, the source
equal to `871ea0a`'s:

| Artifact | SHA-256 |
|---|---|
| `X-Wing-0.2.lha`, 1,345,637 bytes | `91721e729768b0a2fcab4414b5ebdbd06a3db87ec2fd5bd491e6dacc6f8b654b` |
| `X-Wing` (exe) | `15223aa8b6a27587a364ed5af719c727d857ef9a4da29b82d899c0679bcc6e2e` |
| `X-Wing.slave` | `47a42c876410566e6785955bd09c7578a3a50af62e0b80caa4ee182eed55801f` |
| `X-WingInstallData` | `183256f446bf994ce293fdba069cd7eaf8b7eaac10fa66e64eec35cd06e9f112` |

### 0.3

P8 to step 11, partly optimized (`docs/design.md`, "Release 0.3"), on 0.2's gate:
`make release-repro`, `make test-whdload` (on the a1200-030 preset), the installer's
seven modes and `make test-release-workbench`. Built by `make release` on 25.11.2026, the
source equal to `aff4f24`'s:

| Artifact | SHA-256 |
|---|---|
| `X-Wing-0.3.lha`, 1,472,568 bytes | `a08309f83cf71708652ed5fea6e17b44d446ff96ae7e0c27a304ba42310b2b7f` |
| `X-Wing` (exe) | `ebfd06e0e4c2d95debd458c591e9c1de7fa5080f62dcc833cc873e76821b4780` |
| `X-Wing.slave` | `96c93b424a8ab6a6abbb6804c831f5d85cfa4be7ed4ce8b923f28227d644a378` |
| `X-WingInstallData` | `115af9814ad76f04d35bc6eab99f08151f30fdb5fdcb9214e03c935f49f3a5ed` |

### 0.4

P8 to step 14, partly optimized (`docs/design.md`, "Release 0.4"), on 0.3's gate:
`make release-repro`, `make test-whdload` (on the a1200-030 preset), the installer's
seven modes and `make test-release-workbench`. Built by `make release` on 01.12.2026, the
source equal to `cd36b08`'s:

| Artifact | SHA-256 |
|---|---|
| `X-Wing-0.4.lha`, 1,503,061 bytes | `085b2b3df0b4338f7ab81c848a316d20b5a68c69ec9015d258a3aeaea6067867` |
| `X-Wing` (exe) | `0f28648d165bed149b061bcae58ea3cfbf9e5d7363f920eb661d5f6f7b71a61d` |
| `X-Wing.slave` | `43adaca6175c25be78f0b3b0c62aa9463b2a1c17346c580e1dfc1fb7a8d3d803` |
| `X-WingInstallData` | `314c2db932344d8cf618f08882d64e7804f5faae43c5d36a1b15ce1318ef8034` |

### 0.5

P8 to step 17, the fade and IRQ 7 fixes (`docs/design.md`, "Release 0.5"), on 0.4's gate:
`make release-repro`, `make test-whdload` (on the a1200-030 preset), the installer's
seven modes and `make test-release-workbench`. Built by `make release` on 02.12.2026, the
source equal to `149d927`'s:

| Artifact | SHA-256 |
|---|---|
| `X-Wing-0.5.lha`, 1,506,667 bytes | `7c1cf36ade48f000482e1e094a1ddb8f50ba880d805ddc891d529ed773da26c5` |
| `X-Wing` (exe) | `d7df2676026f9d9b67ae5a0f71a04b426ad9433cbb9a522d65ef1add931df18f` |
| `X-Wing.slave` | `f62ce247be9003b4fc272a6119b7fa09deef92fca99fc81e936917efa679e609` |
| `X-WingInstallData` | `4dfd82db994883aa0767a2c60975a06a0caf1bf1768ebd9aea0bfa92a2ffa29c` |

### 0.6

What there is on 08.12.2026, P8's step 13 natives since 0.5 (`docs/design.md`, "Release
0.6"), on 0.5's gate: `make release-repro`, `make test-whdload` (on the a1200-030 preset),
the installer's seven modes and `make test-release-workbench`. Built by `make release` on
08.12.2026, the source equal to `4c8c47d`'s:

| Artifact | SHA-256 |
|---|---|
| `X-Wing-0.6.lha`, 1,514,416 bytes | `6d8a30a4a30c2b86afb11776a73da46c02000faa617049167ed95835fe730362` |
| `X-Wing` (exe) | `9ad8e5598ce57a062cd540d6ed4c1af8d0ef4dd02bd98ebc057cd413039a4d9b` |
| `X-Wing.slave` | `0a5766bfb099a28eaca4394b65d4315cd77f0cac114bf9a7364b246ddd8f0f28` |
| `X-WingInstallData` | `3184649dde4448e8ddd5dbac35e4fa810290a1532c6615422d7c8281b35b39e5` |

### 0.7

The beta (`docs/design.md`, "Release 0.7"): the joystick, the speech cache in the Chip
the game leaves and the platform's data in Fast RAM since 0.6, on 0.6's gate: `make
release-repro`, `make test-whdload` (on the a1200-030 preset, the analog run included),
the installer's seven modes and `make test-release-workbench`. Built by `make release` on
09.12.2026, the source equal to `b698bf7`'s:

| Artifact | SHA-256 |
|---|---|
| `X-Wing-0.7.lha`, 1,515,646 bytes | `711bab718d149c708e0f28c990f832b28ecc5bd656ba76f959b0e4e262f31a3e` |
| `X-Wing` (exe) | `a850bd9222158607c76da4759b47e50c59a258bc7b5d11aa9225f665d1b5be9f` |
| `X-Wing.slave` | `1cb0dbb04ac289febb3a23d8f97f45d7a6796114b69a4cde65a56ac5d3d01824` |
| `X-WingInstallData` | `68bc98e63b9db2cb94879d1c39f2be728e836cbe7d1f41e6f9f38f2f937b9ef5` |

### 0.8

A beta (`docs/design.md`, "Release 0.8"): the scaled sprite draw's clipped loop native (P8
step 31) and AmigaXDev's shared audio since 0.7, its noise and fast-attack fixes (01dcf2b)
included when 0.8 was republished on 12.12.2026, on 0.7's gate: `make release-repro`, `make
test-whdload` (on the a1200-030 preset, the analog run included), the installer's seven modes
and `make test-release-workbench`. Built by `make release` on 12.12.2026, dated 11.12.2026, the
source equal to `7a2ef31`'s:

| Artifact | SHA-256 |
|---|---|
| `X-Wing-0.8.lha`, 1,526,665 bytes | `ce5f207675cb42a1117ce8444c0ca068a957efa3f387ca2cad9048597c2922b6` |
| `X-Wing` (exe) | `0797c87f1736e981542a52d37ad91af2515f8dd14a6ea75273946ca761781c38` |
| `X-Wing.slave` | `7a05fa5179458cf65c20f64ed3b890bce9bbc7cfb475d170eaad2a347f2ee805` |
| `X-WingInstallData` | `8cc30304d5268341a35eaf9b7884d4e9ecab713672becb4d3db86e23ee6ca032` |

### 0.9

A beta (`docs/design.md`, "Release 0.9"): the scaled sprite draw's decode and clipped loop
(P8 steps 32 to 34), the hyperspace streaks' walk and span sort (steps 35 to 39) and
AmigaXDev's shared audio since 0.8 (to 66dbcf8), on 0.8's gate: `make release-repro`, `make
test-whdload` (on the a1200-030 preset, the analog run included), the installer's seven modes
and `make test-release-workbench`. Built by `make release` on 15.12.2026, the source equal to
`40bd475`'s:

| Artifact | SHA-256 |
|---|---|
| `X-Wing-0.9.lha`, 1,528,708 bytes | `d023c4568fae7ad5f807030919ac9829c3d59ede56122c0d45a74980bdba33a2` |
| `X-Wing` (exe) | `3f83dc9d4a9e971837efab2e7d0f04a93b19f96a2d1f5fbeb55ec0a3b348c239` |
| `X-Wing.slave` | `261d23b18c18b341acb3764812f898a234b8dfa599b868ca81815bfb50ae7508` |
| `X-WingInstallData` | `ef4b5dbf83738874b1982512429acf6f64b0ba53b87237c1d8394f713a6de7b0` |

### 1.0

The first release out of beta (`docs/design.md`, "Release 1.0"). It improves
intro and credits playback and picture-relative speech timing, and fixes lost
keyboard input when joystick port 2 is empty. Built by `make release` on
17.12.2026 from `034eec6`; the stripped build reproduced byte for byte and the
archive audit passed, its notice check catching 0.9's ReadMe. On this archive,
`make test-whdload` (smoke, boot, load and game runs, the analog run included),
the installer's seven modes from the archive and `make test-release-workbench`
passed on 18.12.2026. Published on 18.12.2026, tag `1.0` on `23509de`.

| Artifact | SHA-256 |
|---|---|
| `X-Wing-1.0.lha`, 1,532,560 bytes | `c00eff5d9e4cd03f5c3bb86453647ec43c6105bb4502ddf4824daa6de2e5bc7a` |
| `X-Wing` (exe) | `98080a14b49d57e0cec826f1a2026a5d6a01f3b6b7860bc782a98ce5434b83cb` |
| `X-Wing.slave` | `697c7f22b9742c9eb7e0f41e3468ee9a7b9ad6fb3dbf9c1817b6e964bba1befc` |
| `X-WingInstallData` | `5b11eb68469fc753aad74c78e7b8a658aa3da8e3dcda5605629053df58931f37` |

## Original data

The floppies' files are pinned in `manifest/dos-disks.sha256` and their tree in
`manifest/dos-installed.sha256`. All sizes and offsets below are MEASURED on those disks,
and the decoders are checked by `tools/install-data/test_install.py`.

- **Volumes:** `XWING.001`..`005` on disks 1..5, with sizes:

  | Volume | Size (bytes) |
  |---|---|
  | `XWING.001` | 1,270,992 |
  | `XWING.002`..`004` | 1,457,152 each |
  | `XWING.005` | 1,176,599 |

  - The archive data is `XWING.001` up to offset 1,256,066, then the other volumes
    whole. A file's data may run on into the next volume.
  - At offset 1,256,066 of `XWING.001` is the catalog: `05 '[PVM]'`, then 279 records of
    47 bytes.
- **Catalog record:**

  | Offset | Field |
  |---|---|
  | +0 | 1Ah |
  | +1 | LE32 offset in the volume of +30 |
  | +5 | method: C8h stored, D0h tree-coded LZ (254 files), E0h LZW (18 files) |
  | +6 | name (13 bytes, NUL-padded) |
  | +19 | DOS attributes |
  | +20 | LE32 stored size |
  | +24 | DOS date, then time |
  | +28 | a 16-bit value, not used |
  | +30 | disk |
  | +33 | LE32 size |
  | +43 | directory: 1 the game directory, 2 `RESOURCE`, 3 `MISSION`, 4 `CP` |

- **Files outside the archive:** disk 1's `INSTALL.EXE`, `DETECT.EXE` and `READ.ME` are
  copied as they are. Configuring for AdLib writes:
  - `LANDRU.CFG`: `adlib`, `FAST`, `ems` and `diff`, CR LF each;
  - `OPTIONS.CFG`, a copy of `FASTYES.CFG`.
- **Bits:** both compressed methods read bits least significant first.
- **Method D0h:**
  - **Tree:** N (LE16, at most 275h) and W (a byte), then N tree entries of W bits. An
    entry below N is a node base; any other entry is a leaf with symbol entry−N.
  - **Symbols:** decoding starts at node N−2 and takes `node = tree[node + bit]` until it
    reaches a leaf. Symbols below 256 are literals, 256 is the end, and anything larger
    is a match of symbol−254 bytes.
  - **Match position:** a high part from a fixed 64-value prefix code, with LZHUF's
    lengths (1×3, 3×4, 8×5, 12×6, 24×7 and 16×8 bits). The code's value order is the
    original installer's own (`docs/design.md`, "Installer's position code").
    - The low bits follow: 7 once the output count + 3Ch reaches 2000h, else
      bit_length((count + 3Ch) >> 5) − 1, and 0 when that shift gives 1 or less.
    - The distance is (high << low bits | low) + 1, in an 8 KiB window that starts as
      spaces.
- **Method E0h (read from INSTALL.EXE's decoder in memory, checked on the 18 files):**
  - **Codes:** LZW over the entries 1..1EFFh. Codes start 1 bit wide and widen when the
    next entry reaches 2^width.
  - **Flag bit:** each code is preceded by a bit, where 0 means an 8-bit literal follows.
  - **End and new entries:** entry 0 ends the stream. Each symbol after the first adds
    the previous symbol plus its own first byte.
  - **Runs:** the output is run-length coded. 90h n repeats the previous byte n−1 more
    times, and 90h 0 is 90h itself.
  - **Not reached:** the original also drops the flag bit once 375 of the last 500
    symbols were entries, and reuses aged entries when the table is full. None of the 18
    files reaches either, so `xwunpack.c` refuses both.
