"""The footprint proof's facts about the music driver (translator/irq.py, the second
lineage): classes, segment words, constant tables. Each driver address is ADLIB.IMS's,
read from the build's driver at the cited offset (driver.value)."""

from __future__ import annotations

from . import DRIVER
from . import driver


def facts() -> dict:
    """The proof's tables (translator/lineage_b/irq.py, port.irq_facts)."""
    D = driver.value
    GAME_DS_SLOT = (DRIVER, 0x0000, D(0x915, 0x911))  # ADLIB.IMS install +0915/+09C5: mov cs:[0911h],ds
    # Segment words: (class, displacement) -> class of the segment they hold. A word
    # variable is the displacement of the operand that addresses it (indexed: the
    # array). Every handler store through one stores a word of the same class.
    SEGMENT_WORDS = {
        ("A0000", GAME_DS_SLOT[2]): "G",   # the driver's DS (ADLIB.IMS install +0915/+09C5)
        ("G", D(0x7E4, 0x6E4)): "S",       # the song table far pointer's segment (ADLIB.IMS +007E4 les)
        ("S", 0x0002): "S",                # the segments of that table's far pointers (+007EB)
        ("G", D(0x25EC, 0x0E38)): "S",     # the current event's huge song pointer (+025EC, +02658)
        ("G", D(0x22, 0x6D8)): "3A07",     # the API caller's DS (+00022, +001F3), loaded around the
                                           # far callback (+006AA) (MEASURED: 4229h in flight, DGROUP)
        ("3A07", 0xD828): "03DF",          # the segment of the flight's pointer to the driver entry
                                           # pointer (FLIGHT.OVL +02EB4; les bx,[D826h] in its music
                                           # wrappers): 0C01h, root paragraph 03DFh, whose word 01FCh
                                           # holds the driver entry (MEASURED: flight snapshots)
        ("0125", 0x0015): "3A07",          # the root timer callback's DGROUP (XWING.EXE +01356)
                                           # (MEASURED: 4229h at m01 and in flight)
    }
    if DRIVER == "ADLIB_W.IMS":
        SEGMENT_WORDS.update({
            ("A0539", 0x00C4): "G",        # CT-VOICE's status word pointer's segment: the voice
                                           # install's function 5 (+052EF..+052FC) passes 05D5h,
                                           # G (irq-bounds.csv CS:00C2h)
            ("A0539", 0x00CC): "S",        # its voice data pointer's segment (CS:00CAh): function 6
                                           # normalises the caller's ES:DI (+05BDB..+05BE7), the
                                           # sound the driver's resource lookup (+007D8) returns,
                                           # and +05976 advances it block by block (huge pointer
                                           # arithmetic, the 1000h carry rule's sum)
            ("A0539", 0x00C8): "S",        # the block header pointer's segment (CS:00C6h), function
                                           # 7's (+05C87), read only by the stop's dead branch
        })


    # Class aliases for the segment-word table: G is the driver's DS, its
    # load paragraph 04D0 (ADLIB +00BEF mov ax,04D0h; MEASURED: G = DRVSEG + 04D0h)
    GAME_DS_PARA = D(0xBEF, 0x04D0)
    CLASS_ALIAS = {f"A{GAME_DS_PARA:04X}": "G"}

    # Segment loads: (module, offset) -> class of the segment word the instruction loads,
    # where the word's displacement does not type it (an indexed record)
    SEGMENT_LOADS = {
        (DRIVER, driver.carry(0x01DCD)): "S",  # the segment of a track record's huge song pointer (rec+2):
        (DRIVER, driver.carry(0x025E6)): "S",  # loaded into ES and dereferenced as song bytes there or after
        (DRIVER, driver.carry(0x02D7E)): "S",  # the 1000h carry (DERIVED: the code); G words at displacement 2
        (DRIVER, driver.carry(0x031AE)): "S",  # of other records hold counts and pointers, hence per site
        (DRIVER, driver.carry(0x02C65)): "3A07",  # a queued request's DS (+02C4A record at EC0h+16k, +0C), the
                                   # tick's +001EA stores it to G:06D8 (INFERRED: the API caller's
                                   # DS, DGROUP as G:06D8 measures)
    }

    # Dead reads: (module, offset) -> the value given to a read of a word the handler
    # never wrote whose value reaches no use (the analysis does not refine on branches)
    # Segment 0 constants: (module, offset) of the `mov es,ax` with AX = 0 that addresses the
    # interrupt vector table (class IVT, paragraph 0): CT-VOICE's vector install and restore
    # for its IRQ ((IRQ+8)*4, irq-bounds.csv CS:0032h), which its start and stop run at
    # interrupt level (+0566B, +056AD)
    IVT_SEGMENTS = {(DRIVER, 0x05681), (DRIVER, 0x056BE)} if DRIVER == "ADLIB_W.IMS" else set()

    DEAD_READS = {
        (DRIVER, driver.carry(0x119A)): ("c", 0),   # mov di,[bp-2] before any write: DI is returned only
                                      # when exactly one record matched (+011B5 je, DX = 0),
                                      # and that match wrote DI (+011AB) (DERIVED: the code)
    }

    # Constant tables: (class, first, last) of G words the driver image initialises and no
    # code writes (only indexed loads read them). A handler load at a known offset gives
    # the image's word; a call through one keeps that target of its irq-hooks.csv row.
    CONST_TABLES = {
        ("G", D(0x5A, 0x3C), D(0x5A, 0x3C) + 0x25): "the API function table (19 near pointers) the driver entry "
                               "(+0005A) and its far dispatcher (+00114) index by a request's "
                               "low byte (DERIVED: the code; no store addresses it, Proof "
                               "check_const; MEASURED: the image's words in flight, ms-p2c m12)",
        ("G", D(0xD98, 0xA0), D(0xD98, 0xA0) + 0x33): "the voice request functions (26 near pointers) the voice "
                               "function +00D84 indexes by the request code (+00D98)",
        ("G", D(0xDA8, 0xD4), D(0xDA8, 0xD4) + 0x19): "the voice requests' argument kinds (26 bytes, +00DA8) that "
                               "select the case of its switch",
        ("A0000", D(0xDB9, 0xDBE), D(0xDB9, 0xDBE) + 0x0B): "that switch's six cases (jmp cs:[bx+0DBEh] at +00DB9) "
                                   "(all three: DERIVED: the code; MEASURED: the image's bytes in "
                                   "flight and at m01, ms-p2c m01, m12, m14)",
    }
    CONST_BASE = {"G": GAME_DS_PARA * 16, "A0000": 0}   # the classes' offsets in the driver image
    if DRIVER == "ADLIB_W.IMS":
        # CT-VOICE's function table (14 near pointers at CS:0085h): its far entry (0539:0000,
        # a jump to +05AE4) calls the one its BX names, below 0Eh, with DS = CS (call
        # [bx+85h] at +05B0C); every caller passes a constant BX (+052D1..+05386). The word
        # of function 6 (CS:0091h) is the DSP's by DMA, an irq-bounds.csv row, not the image's
        for first, last in ((0x0085, 0x0090), (0x0093, 0x00A0)):
            CONST_TABLES[("A0539", first, last)] = (
                "CT-VOICE's function table at CS:0085h but function 6's word (DERIVED: the code)")
        CONST_BASE["A0539"] = 0x5390
    return {"GAME_DS_SLOT": GAME_DS_SLOT, "SEGMENT_WORDS": SEGMENT_WORDS, "GAME_DS_PARA": GAME_DS_PARA,
            "CLASS_ALIAS": CLASS_ALIAS, "SEGMENT_LOADS": SEGMENT_LOADS, "IVT_SEGMENTS": IVT_SEGMENTS,
            "DEAD_READS": DEAD_READS, "CONST_TABLES": CONST_TABLES, "CONST_BASE": CONST_BASE}
