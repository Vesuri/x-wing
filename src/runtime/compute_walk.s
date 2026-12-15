; Native compute row (annotations/hle.csv kind compute, resume continue, with exits
; and entries; Secret Weapons of the Luftwaffe's docs/native-compute.md contract,
; tools/compute_oracle.py), on the generated state-block equates. Owner decision
; 2026-11-25 (docs/design.md, "P8 hand natives"): FLIGHT's line loop and scanline walk.
;
; rt_hle_span_walk: FLIGHT.OVL+2259F (in +22541), the frame's line loop, over its
; lines to the frame's end at +225A9 (d7 = 1). Per line (ls2259F..): the edges
; starting on it listed, the line's edge list filtered and sorted (+2269C), the
; surfaces' records aged, merged and sorted (+2274E; span_sort,
; src/runtime/compute_spans.s), in the guest's registers and memory; then the
; walk, +22780..+22DD8, one scanline of the span buffer: it merges the line's
; two sorted edge lists (DS:3F1Ch.. by the word at ES:pointer, DS:39DCh.. the
; same), reads the line's run stream (DS:[2F1Ch]), keeps the surfaces' edge
; counts, depths and the active stack (DS:2F4Ch, 2FCCh, 304Ch, 324Ch, the
; objects at ES:[29C6h + 2 * surface] and ES:[2BD9h + 2 * edge]) and emits each
; finished span through +22DDF and +22E3E: the span lists at ES:[2F44h] and
; ES:[2F46h], and the pixels, a fill of the surface's colour or a copy of the
; background (segment [4F15h]) into the screen (segment [22F2h], A000h) at row
; [2F32h]. Here the same instructions in the same order, on the guest's memory
; and stack (the calls' return words and the pushes, as the original leaves
; them), the registers as the original holds them, without the generated code's
; per-instruction flags, guards and poll points. Its continuation, +22DDC's JMP,
; is the next line's loop head here.
;
; The surface resolver (+22F2C, +22F81) runs here too, up to its rare plane test
; at +231B8, whose far call to FLIGHT.OVL+162A0 (a compiled routine of its own)
; stays generated. Its five call sites are the row's run-through exits (d7 = 3
; +22893, 4 +22BDB, 5 +22C43, 6 +22C95, 7 +22CC5): each is a checkpoint, and a
; call that would reach the plane test is undone to it (sw_back: the logged
; writes, the guest's stack words, the registers) and leaves there. The INT 3 at
; +22614 (a chunk ending inside a record, no next chunk) is an exit (d7 = 2).
; The entries (d7 at the entry): 0 the line loop's head, 1 the line's head
; +22780, 2 +22896, 3 +22BDE, 4 +22C46, 5 +22CC8 (the calls' return sites). At an
; exit and at the frame's end, the flags as the original's last flag-setting
; instruction leaves them. A list a sort declines, or a list's end above FFF0h
; at a line's head, stops loudly.
;
; Declined (d7 = 0) at any entry, before any write: TF or DF set; DS other than
; SS, or at 9000h or above (its window and a word at FFFFh stay below A0000h);
; ES at 9000h or above, or other than the word at DS:CEE0h (the segment the
; emitter reloads); the screen segment DS:[22F2h] other than A000h; SP below 10h
; (the five words the walk pushes at most); the background segment DS:[4F15h]
; at 9000h or above, or its window (and the word past it) meeting the music
; driver's DOS memory block (from DRVSEG, its MCB's size; no valid MCB: declined):
; the IRQ0 footprint's class G, the row's excludes (owner decision 2026-11-27),
; whose handler accesses stay in that block (owner decision 2026-11-28). A run that would find those words
; changed under it (the walk writing its own segment words) stops loudly
; (rt_stop_unknown at the instruction).
;
; ABI (docs/native-compute.md): d0-d3 AX CX DX BX, d4/d5 SP/BP xor 7FFFh,
; a4/a5 SI/DI, a1/a2/a3 ES/SS/DS bases, a6 TOP (guest byte L at TOP - L);
; d6.l = CS at entry; d6, d7, a0 scratch. Here: d4 SI, d5 BP, d6 DI, d7 and a0
; scratch, a2 the host address of the guest's SS:SP, a4 and a5 scratch.

	include	"equates.i"

; the checkpoint's fields from sw_ck (the bss below)
CK_ST	equ	32
CK_LOGP	equ	40
CK_X	equ	44
CK_36	equ	46

	xdef	rt_hle_span_walk
	xref	rt_vram_mark
	xref	rt_stop_unknown
	xref	span_sort

CSW	equ	LOADSEG+$200e		; FLIGHT.OVL's code segment here
IPB	equ	$1b830			; FLIGHT.OVL offset of CSW:0000

; d7.w = (\1 + \2) ^ 7FFFh: the index of the byte at offset \1 + \2 (16 bits,
; wrapping) from a segment base (a1 ES, a3 DS): byte (0,an,d7.w), word
; (-1,an,d7.w)
IX	macro
	move.w	\1,d7
	ifne	\2
	add.w	#\2,d7
	endc
	eor.w	#$7fff,d7
	endm
; a guest push and pop (SS:SP, a2 its host address)
PUSHW	macro
	addq.l	#2,a2
	move.w	\1,-1(a2)
	endm
POPW	macro
	move.w	-1(a2),\1
	subq.l	#2,a2
	endm
; call +22DDF, its return word the offset \1 in FLIGHT.OVL
CALLE	macro
	PUSHW	#\1-IPB
	bsr	w22DDF
	endm
; a resolver call site, exit \1 (sw_back): the registers, SP (the host stack),
; the four guest words below SP (the resolver pushes at most its two return
; words, DI and BX) as here, the write log empty. a0 is dead at every site (the
; resolver clobbers it). The stack's top [2F36h] only at exit 4 (CKPT4): the
; plane test lies in sw_r1, which never writes it or the count [2F3Dh], and sw_r0
; writes both after its last sw_r1 call, so only exit 4's call to sw_r1 after
; sw_r0 can meet the test with them changed. The count is 0 there (+22C69's
; MOV [2F3Dh],0 is the only way to +22C95), so sw_back clears it
; +2269C, +2274E: the records from \1 to \2 (\3 bytes, the pointer at \4) sorted
; (span_sort, src/runtime/compute_spans.s): AX BX DI as the original's last pass
; leaves them, DH 0; a list it declines stops loudly at \5
SORT	macro
	movem.l	d1/d2/d4-d6/a2,-(sp)
	move.w	\2,d2
	move.w	#\1,d1
	moveq	#\3,d3
	moveq	#\4,d4
	jsr	span_sort		; (another object: an absolute call)
	tst.l	d7
	beq	\5
	move.w	d1,d3			; BX
	move.w	d2,d7			; DI
	movem.l	(sp)+,d1/d2/d4-d6/a2
	move.w	d7,d6
	and.w	#$00ff,d2		; DH 0
	endm
CKPT	macro
	lea	sw_ck,a0
	movem.l	d0-d3/d6/a2/a4/sp,(a0)
	move.l	1(a2),CK_ST(a0)
	move.l	5(a2),CK_ST+4(a0)
	move.w	#\1,CK_X(a0)
	move.l	#sw_logbuf,CK_LOGP(a0)
	endm
CKPT4	macro
	CKPT	4
	move.w	($7ffe-$2f36,a3),CK_36(a0)
	endm
; call the resolver's \2, its return word the offset \1 in FLIGHT.OVL
CALLR	macro
	PUSHW	#\1-IPB
	bsr	\2
	endm
; \2 = the host address of ES:\1 (a surface's object, its fields at most 16h
; bytes on: (-k, \2) the byte at k, (-k-1, \2) the word); one nearer the
; segment's end stops loudly. d7 clobbered
REC	macro
	move.w	\1,d7
	cmp.w	#$ffe0,d7
	bhi	sw_s23117
	eor.w	#$7fff,d7
	lea	(0,a1,d7.w),\2
	endm
; d7.w = -\1 (a DS table's index: (T', a3, d7.w) its entry, T' = 7FFEh - T a word,
; 7FFFh - T a byte; the index below 1000h, the tables below F000h)
NIX	macro
	move.w	\1,d7
	neg.w	d7
	endm
; d7.w = DH
GETDH	macro
	move.w	d2,d7
	lsr.w	#8,d7
	endm
; d7.w = CH, Z set when it is 0
GETCH	macro
	move.w	d1,d7
	lsr.w	#8,d7
	endm
; AX = the next run length from the run stream (DI its byte)
GETRUN	macro
	move.w	($7ffe-$2f1c,a3),d6
	addq.w	#1,($7ffe-$2f1c,a3)
	and.w	#$ff,d0
	IX	d6,0
	move.b	(0,a1,d7.w),d0
	bne	.g\@
	or.w	#$100,d0
	IX	d6,1
	move.b	(0,a1,d7.w),d0
	addq.w	#1,($7ffe-$2f1c,a3)
.g\@:
	endm
; flags: the CCR's N Z V C into G_FL (X is no guest state)
CCRFL	macro
	move.w	ccr,d7
	and.w	#$000f,d7
	move.w	d7,G_FL(a6)
	endm

	section	.text,code

rt_hle_span_walk:
	move.w	d7,sw_entry
	tst.b	G_TF(a6)
	bne	sw_no
	tst.b	G_DF(a6)
	bne	sw_no
	move.w	G_DS(a6),d6
	cmp.w	G_SS(a6),d6
	bne	sw_no
	cmp.w	#$9000,d6
	bcc	sw_no
	move.w	G_ES(a6),d6
	cmp.w	#$9000,d6
	bcc	sw_no
	cmp.w	($7ffe-$cee0,a3),d6	; ES = DS:[CEE0h]
	bne	sw_no
	cmp.w	#$a000,($7ffe-$22f2,a3)	; the screen
	bne	sw_no
	move.w	d4,d6
	eori.w	#$7fff,d6
	cmp.w	#$10,d6
	bcs	sw_no			; SP: five pushed words without wrapping
	move.w	($7ffe-$445e,a3),d6	; the lists' ends: [445Eh] 3F1Ch + 4k up to
	sub.w	#$3f1c,d6		; 445Ch, [445Ch] up to 3F1Ch (the line loop's
	bcs	sw_no			; writes stay below them; the walk's cursors'
	cmp.w	#$445c-$3f1c,d6		; words never wrap)
	bhi	sw_no
	and.w	#3,d6
	bne	sw_no
	cmp.w	#$3f1c,($7ffe-$445c,a3)
	bhi	sw_no
	moveq	#0,d6
	move.w	($7ffe-$4f15,a3),d6	; the background
	cmp.w	#$9000,d6
	bcc	sw_no
	movea.l	a6,a0			; the driver's memory block (class G, owner
	suba.l	#(DRVSEG-1)*16,a0	; decision 2026-11-28): its MCB at DRVSEG - 1
	; the check below passed for this background and these MCB bytes: the same
	move.l	-4(a0),d7		; the MCB's bytes 1 to 4 (its size among them)
	cmp.l	sw_okmcb,d7
	bne.s	.check
	move.b	(a0),d7
	cmp.b	sw_oksig,d7
	bne.s	.check
	move.l	d6,d7
	bset	#16,d7			; valid
	cmp.l	sw_okbg,d7
	beq	.apart
.check:	move.w	d6,sw_bgseg
	lsl.l	#4,d6
	move.l	d6,sw_bg16		; d6: the background * 16 for the check
	cmp.b	#'M',(a0)
	beq	.mcb
	cmp.b	#'Z',(a0)
	bne	sw_no
.mcb:	moveq	#0,d7
	move.w	-4(a0),d7		; the block's paragraphs (the MCB's word at 3)
	lsl.l	#4,d7			; [g, g + size): the background's window
	sub.l	#DRVSEG*16,d6		; [s, s + 10001h) apart from it
	cmp.l	d7,d6			; s - g
	bge	.ok
	cmp.l	#-$10001,d6
	bgt	sw_no
.ok:	move.l	-4(a0),sw_okmcb		; passed: the background and the MCB bytes it held
	move.b	(a0),sw_oksig
	moveq	#0,d6
	move.w	sw_bgseg,d6
	bset	#16,d6
	move.l	d6,sw_okbg
.apart:	move.l	#$10000,sw_vlo		; the line's marks: none yet
	clr.l	sw_vhi
	movem.l	d4/a2,-(sp)
	moveq	#0,d7			; a2: the host address of SS:SP
	move.w	G_SS(a6),d7
	lsl.l	#4,d7
	moveq	#0,d6
	move.w	d4,d6
	eori.w	#$7fff,d6
	add.l	d6,d7
	movea.l	a6,a2
	suba.l	d7,a2
	move.w	a4,d7
	eor.w	#$7fff,d7
	lea	(0,a3,d7.w),a4		; a4: SI's host address (DS:SI the byte at (a4))
	move.w	a5,d6			; DI
	tst.w	sw_entry
	bne.s	.walk
	move.w	a4,d4			; the line loop: SI, BP and DI as the guest's
	eor.w	#$7fff,d5
	bra	ls2259F
.walk:	lea	(0,a3,d5.w),a5		; a5: BP's (d5 is BP xor 7FFFh)
	move.w	($7ffe-$445e,a3),d7
	eor.w	#$7fff,d7
	lea	(0,a3,d7.w),a0
	move.l	a0,sw_enda		; the first list's end, host
	move.w	($7ffe-$445c,a3),d7
	eor.w	#$7fff,d7
	lea	(0,a3,d7.w),a0
	move.l	a0,sw_endb		; the second's
	move.w	($7ffe-$2f22,a3),d4	; d4: X ([2F22h]) for the line
	move.w	($7ffe-$2f38,a3),d5	; d5: the top surface ([2F38h])
	move.w	sw_entry,d7
	subq.w	#1,d7
	beq	w22780
	subq.w	#1,d7
	beq	w22896
	subq.w	#1,d7
	beq	w22BDE
	subq.w	#1,d7
	beq	w22C46
	subq.w	#1,d7
	beq	w22CC8
	move.l	#$6f50,d7		; no such entry
	bra	sw_stop

sw_no:	moveq	#0,d7
	rts

; d7 = the resume. sw_out: SI the host address a4; sw_outs: SI in d4.w. BP the
; host address a5 either way (d5 = a5 - a3 = BP xor 7FFFh)
sw_out:	move.w	d4,($7ffe-$2f22,a3)	; X and the top surface back to DS
	move.w	d5,($7ffe-$2f38,a3)
	move.l	a4,d4
	sub.l	a3,d4
	eor.w	#$7fff,d4		; SI
sw_outs:
	move.l	a5,d5
	sub.l	a3,d5			; BP xor 7FFFh
	movea.w	d4,a4
	movea.w	d6,a5
	bsr	sw_flush		; a walk's exit: its line's marks so far
	movem.l	(sp)+,d4/a2
	rts

; a loud stop at the guest IP in d7
sw_stop:
	move.l	#CSW,d6
	jmp	rt_stop_unknown

; --- the frame's line loop (+2259F..+2277F) -----------------------------------
; Per line: the edges starting on it (the chain of chunks from DS:[D016h + 2 *
; line], ES records of three bytes, a word FFFFh before an edge's surface byte)
; listed at DS:334Ch (their pointers) and SS:35ECh (their surfaces); the line's
; edges DS:3F1Ch.. kept while their pointers stay below the new list's end, the
; new ones appended, sorted (+2269C); the surfaces' records DS:39DCh.. aged (a
; count byte each) and the new ones merged in, sorted (+2274E); then the walk.
; Here the registers as the guest's: d0-d3 AX CX DX BX, d4 SI, d5 BP, d6 DI, the
; memory through IX (each offset 16 bits, as the original's); d7 a0 scratch.
ls2259F:
	move.w	($7ffe-$2f30,a3),d3	; BX = [2F30h], the line
	cmp.w	($7ffe-$4f29,a3),d3
	bcs	ls225B2
	; the frame's end, +225A9: the flags of CMP BX,[4F29h]
	move.w	($7ffe-$4f29,a3),d7
	move.b	d3,G_AF(a6)
	eor.b	d7,G_AF(a6)
	neg.w	d7
	add.w	d3,d7			; the result
	move.b	d7,G_PF(a6)
	eor.b	d7,G_AF(a6)
	cmp.w	($7ffe-$4f29,a3),d3	; (CCRFL uses d7)
	CCRFL
	moveq	#1,d7
	bra	ls_out
ls225B2:
	add.w	d3,d3
	IX	d3,$d016
	move.w	(-1,a3,d7.w),d3		; BX = [BX+D016h]
	move.w	d3,d4			; SI = BX
	bne	ls225D0
	move.w	#$3f1c,d0
	move.w	d0,($7ffe-$445e,a3)
	move.w	#$35ec,d0
	move.w	d0,($7ffe-$4460,a3)
	move.w	#$39dc,d4
	bra	ls_age
ls225D0:
	move.w	#$35ec,d5		; BP
	move.w	#$334c,d6		; DI
ls225D6:
	clr.w	d4			; SI = 0
	IX	d3,0
	move.w	(-1,a1,d7.w),d1		; CX = ES:[BX], the chunk's bytes
	addq.w	#2,d3
	cmp.w	#$7e,d1
	bls	ls225E8
	move.w	d1,d4			; above 7Eh: the next chunk
	move.w	#$7e,d1
ls225E8:
	IX	d3,0
	cmpi.w	#$ffff,(-1,a1,d7.w)
	beq	ls22604
	IX	d6,0
	move.w	d3,(-1,a3,d7.w)		; DS:[DI] = BX
	addq.w	#3,d3
	addq.w	#2,d6
	subq.w	#3,d1
	bne	ls225E8
	move.w	d4,d3			; BX = SI
	tst.w	d4
	bne	ls225D6
	bra	ls22640
ls22604:
	IX	d3,2
	move.b	(0,a1,d7.w),d0		; AL = ES:[BX+2]
	addq.w	#3,d3
	subq.w	#3,d1
	bne	ls22629
	tst.w	d4
	bne	ls22615
	move.b	#4,G_FL+1(a6)		; the INT 3 at +22614: OR SI,SI, ZF
	clr.b	G_PF(a6)
	clr.b	G_AF(a6)
	moveq	#2,d7
	bra	ls_out
ls22615:
	move.w	d4,d3			; BX = SI
	clr.w	d4
	IX	d3,0
	move.w	(-1,a1,d7.w),d1
	addq.w	#2,d3
	cmp.w	#$7e,d1
	bls	ls22629
	move.w	d1,d4
	move.w	#$7e,d1
ls22629:
	IX	d5,0
	move.w	d3,(-1,a3,d7.w)		; SS:[BP] = BX
	IX	d5,2
	move.b	d0,(0,a3,d7.w)		; SS:[BP+2] = AL
	addq.w	#3,d5
	addq.w	#3,d3
	subq.w	#3,d1
	bne	ls225E8
	move.w	d4,d3
	tst.w	d4
	bne	ls225D6
ls22640:
	move.w	d5,($7ffe-$4460,a3)
	move.w	d6,($7ffe-$4462,a3)
	cmp.w	#$39dc,d5
	bhi	sw_s22640		; the surfaces' new records past 39DCh
	move.w	#$334c,d4		; SI
	; the filter: the records DS:3F1Ch..[445Eh] (BX, a4) kept in place (BP, a5)
	; while their pointer (DI) is below [4462h] (d2; DX dead until the walk sets
	; DL and the sort clears DH); [445Eh] = 3F1Ch + 4k <= 445Ch (declined at the
	; entry, kept by the stop at +22698), so the writes stay below 445Ch
	lea	($7fff-$3f1c,a3),a4
	movea.l	a4,a5
	move.w	($7ffe-$445e,a3),d3	; BX at the loop's end: [445Eh]
	move.w	d3,d7
	eor.w	#$7fff,d7
	lea	(0,a3,d7.w),a0		; its host address
	move.w	($7ffe-$4462,a3),d2
	cmpa.l	a0,a4
	beq.s	ls22672
ls22656:
	move.w	(-1,a4),d6		; DI = [BX]
	cmp.w	d2,d6
	bcc.s	ls22669
	IX	d6,0
	move.w	(-1,a3,d7.w),d0		; AX = [DI]
	move.w	d6,(-1,a5)		; SS:[BP] = DI
	move.w	d0,(-3,a5)		; SS:[BP+2] = AX
	subq.l	#4,a5
ls22669:
	subq.l	#4,a4
	cmpa.l	a0,a4
	bne.s	ls22656
ls22672:
	move.l	a5,d6			; DI = (BP - 3F1Ch) / 2 + 334Ch
	sub.l	a3,d6
	eor.w	#$7fff,d6
	sub.w	#$3f1c,d6
	lsr.w	#1,d6
	add.w	#$334c,d6
	move.w	d2,d1			; CX = [4462h]
	cmp.w	d1,d6
	bcc.s	ls22698
	move.w	d6,d7			; the edges' pointers DS:DI.. (a4) appended
	eor.w	#$7fff,d7
	lea	(0,a3,d7.w),a4
ls22686:
	move.w	(-1,a4),d0
	move.w	d6,(-1,a5)
	move.w	d0,(-3,a5)
	subq.l	#4,a5
	subq.l	#2,a4
	addq.w	#2,d6
	cmp.w	d1,d6
	bcs.s	ls22686
ls22698:
	move.l	a5,d5			; BP
	sub.l	a3,d5
	eor.w	#$7fff,d5
	cmp.w	#$445c,d5
	bhi	sw_s22698		; the edge list past 445Ch
	move.w	d5,($7ffe-$445e,a3)
	SORT	$3f1c,d5,4,2,sw_s2269C	; +2269C: DS:3F1Ch..BP
	move.w	#$39dc,d4		; +226CE: SI
	move.w	#$35ec,d6		; DI
	bsr	ls_ends
	lea	($7fff-$35ec,a3),a5	; DI
	cmpa.l	d2,a5
	bls.s	ls2271F			; DI not below [4460h]
	; the aging and the merge: SI (a4) and DI (a5) host pointers, [445Ch] (a0)
	; and [4460h] (d2) theirs; the writes stay below both ([445Ch] at 3F1Ch at
	; most, declined at the entry and kept by the stop at +22741, [4460h] at
	; 39DCh, kept by the stop at +22640: SI's records grow by 336 at most, to
	; 430Ch)
ls226DA:
	cmpa.l	a0,a4
	bls.s	ls22707			; SI not below [445Ch]
ls226E0:
	subq.b	#1,(a4)			; DEC BYTE [SI]
	beq.s	ls226EF
	subq.l	#3,a4
	cmpa.l	a0,a4
	bhi.s	ls226E0
	bra.s	ls22707
ls226EF:
	move.w	(-1,a5),d0		; [SI] = the record at [DI]
	move.w	d0,(-2,a4)
	move.b	(-2,a5),d0
	move.b	d0,(a4)
	subq.l	#3,a4
	subq.l	#3,a5
	cmpa.l	d2,a5
	bls.s	ls2271F
	bra.s	ls226DA
ls22707:
	move.w	(-1,a5),d0
	move.w	d0,(-2,a4)
	move.b	(-2,a5),d0
	move.b	d0,(a4)
	subq.l	#3,a4
	subq.l	#3,a5
	cmpa.l	d2,a5
	bhi.s	ls22707
	bra.s	ls22741
ls_age:	bsr	ls_ends			; no new edges: the aging alone
ls2271F:
	movea.l	a4,a5			; DI = SI
	cmpa.l	a0,a5
	bls.s	ls22741
ls22727:
	subq.b	#1,(a5)
	beq.s	ls22738
	move.w	(-2,a5),d0		; AX = [DI+1]
	move.w	d0,(-2,a4)		; [SI+1] = AX
	move.b	(a5),d0			; AL = [DI]
	move.b	d0,(a4)			; [SI] = AL
	subq.l	#3,a4
ls22738:
	subq.l	#3,a5
	cmpa.l	a0,a5
	bhi.s	ls22727
ls22741:
	move.l	a4,d4			; SI
	sub.l	a3,d4
	eor.w	#$7fff,d4
	move.l	a5,d6			; DI
	sub.l	a3,d6
	eor.w	#$7fff,d6
	cmp.w	#$3f1c,d4
	bhi	sw_s22741		; the surfaces' records past 3F1Ch
	move.w	d4,($7ffe-$445c,a3)
	move.w	#$35ec,d3		; BX
	cmp.w	($7ffe-$4460,a3),d3
	beq.s	ls22780
	SORT	$39dc,d4,3,1,sw_s2274E	; +2274E: DS:39DCh..SI
; the walk's line head: SI and BP its host pointers, the lists' ends
ls22780:
	move.w	($7ffe-$445e,a3),d7
	cmp.w	#$fff0,d7
	bhi	sw_s22780
	eor.w	#$7fff,d7
	lea	(0,a3,d7.w),a0
	move.l	a0,sw_enda
	move.w	($7ffe-$445c,a3),d7
	cmp.w	#$fff0,d7
	bhi	sw_s22780
	eor.w	#$7fff,d7
	lea	(0,a3,d7.w),a0
	move.l	a0,sw_endb
	move.w	d4,d7
	eor.w	#$7fff,d7
	lea	(0,a3,d7.w),a4		; SI
	move.w	d5,d7
	eor.w	#$7fff,d7
	lea	(0,a3,d7.w),a5		; BP
	bra	w22780

; a4 = SI's host address (d4), a0 = [445Ch]'s, d2 = [4460h]'s (DX dead here)
ls_ends:
	move.w	d4,d7
	eor.w	#$7fff,d7
	lea	(0,a3,d7.w),a4
	move.w	($7ffe-$445c,a3),d7
	eor.w	#$7fff,d7
	lea	(0,a3,d7.w),a0
	move.w	($7ffe-$4460,a3),d7
	eor.w	#$7fff,d7
	ext.l	d7
	move.l	a3,d2
	add.l	d7,d2
	rts

; out of the line loop, d7 the resume: the guest's SI, DI, BP to the ABI
ls_out:	movea.w	d4,a4
	movea.w	d6,a5
	eor.w	#$7fff,d5		; (no marks here: the line loop runs after a
	movem.l	(sp)+,d4/a2		; line's flush or from the entry)
	rts

; --- the line's head ------------------------------------------------------
w22780:	clr.w	($7ffe-$2f36,a3)
	clr.w	($7ffe-$2f26,a3)
	clr.w	d5
	clr.b	($7fff-$2f3d,a3)
	move.w	($7ffe-$2f1c,a3),d3	; BX = [2F1Ch]
	addq.w	#2,($7ffe-$2f1c,a3)
	IX	d3,0
	move.b	(0,a1,d7.w),d2		; DL = ES:[BX]
	move.b	d2,($7fff-$2f3c,a3)
	and.w	#$ff,d0
	IX	d3,1
	move.b	(0,a1,d7.w),d0
	bne	w227BB
	or.w	#$100,d0
	IX	d3,2
	move.b	(0,a1,d7.w),d0
	addq.w	#1,($7ffe-$2f1c,a3)
w227BB:	move.w	d0,d4
	tst.b	d2
	bpl	w227CE
	move.w	d0,($7ffe-$2f26,a3)
	cmp.w	($7ffe-$4f1d,a3),d0
	bcc	w22D32
w227CE:	lea	($7fff-$39dc,a3),a5	; BP = 39DCh
	lea	($7fff-$3f1c,a3),a4	; SI = 3F1Ch

; --- the event loop: the next edge of the two lists -------------------------
w227D4:	cmpa.l	sw_enda,a4
	bhi	w227E3			; SI below the first list's end
	cmpa.l	sw_endb,a5
	bhi	w227FF
	bra	w22CBD
w227E3:	cmpa.l	sw_endb,a5
	bhi	w227F1
	move.w	(-3,a4),d6		; DI = [SI+2]
	IX	d6,0
	move.w	(-1,a1,d7.w),d0		; AX = ES:[DI]
	bra	w2280A
w227F1:	move.w	(-3,a4),d6
	IX	d6,0
	move.w	(-1,a1,d7.w),d0
	move.w	(-2,a5),d3		; BX = SS:[BP+1]
	IX	d3,0
	cmp.w	(-1,a1,d7.w),d0
	bls	w2280A
w227FF:	move.w	(-2,a5),d6		; DI = SS:[BP+1]
	IX	d6,0
	move.w	(-1,a1,d7.w),d0
	subq.l	#3,a5			; BP + 3
	bra	w2280D
w2280A:	subq.l	#4,a4			; SI + 4
w2280D:	move.b	d0,d3
	and.b	#$7f,d3
	move.b	d3,($7fff-$2f1e,a3)
	IX	d6,2
	move.b	(0,a1,d7.w),d3
	and.w	#$ff,d3
	move.w	d3,($7ffe-$2f20,a3)
	lsr.w	#7,d0			; AX = (AX ROL 9) & 1FFh: AX >> 7
	move.w	d0,($7ffe-$2f28,a3)
	cmp.w	d4,d0
	bcs	w228CE
	move.w	d0,($7ffe-$2f24,a3)
w22836:	neg.b	($7fff-$2f3c,a3)
	bpl	w2288B
	move.w	d4,d0
	move.w	d0,($7ffe-$2f28,a3)
	CALLE	$22845
	move.w	d4,d0
	cmp.w	($7ffe-$4f1d,a3),d0
	bcc	w22D32
	GETRUN
	add.w	d0,($7ffe-$2f26,a3)
	add.w	d0,d4
	move.w	d4,d0
	cmp.w	($7ffe-$4f1d,a3),d0
	bcc	w22D32
	move.w	($7ffe-$2f24,a3),d0
	cmp.w	d4,d0
	bcc	w22836
	move.w	d0,($7ffe-$2f28,a3)
	bra	w228CE
w2288B:	move.w	d5,d0
	cmp.w	#-1,d0
	bne	w22896
w22893:	CKPT	1
	CALLR	$22896,sw_r0
w22896:	move.w	d0,d5
	move.w	d0,d3
	IX	d3,$304c
	move.b	#$ff,(0,a3,d7.w)
	GETRUN
	add.w	d0,d4
	move.w	($7ffe-$2f24,a3),d0
	cmp.w	d4,d0
	bcc	w22836
	move.w	d0,($7ffe-$2f28,a3)
w228CE:	move.w	($7ffe-$2f20,a3),d6
	cmp.w	#$f8,d6
	bhi	w228F2
	cmp.w	#$80,d6
	bcs	w229D5
	move.w	d6,d3
	IX	d6,$304c
	tst.b	(0,a3,d7.w)
	bne	w22BA2
	bra	w22C2F

; an edge of a polygon's outline (DI = -[2F20h] & FFh)
w228F2:	neg.w	d6
	and.w	#$ff,d6
	move.w	d6,d0
	move.w	($7ffe-$2f1e,a3),d3
	add.w	d3,d3
	IX	d3,$2bd9
	move.w	(-1,a3,d7.w),d3
	add.w	d3,d6
	IX	d3,0
	move.w	(-1,a1,d7.w),d2		; DX = ES:[BX]
	IX	d3,$a
	cmp.b	(0,a1,d7.w),d0
	beq	w22935
	bhi	w22965
w22911:	addq.w	#1,d3
	IX	d3,$a
	lea	(0,a1,d7.w),a0
	cmp.b	(a0),d0
	bcs	w22911
	beq	w22925
	move.b	(a0),d7			; XCHG ES:[BX+0Ah],AL
	move.b	d0,(a0)
	move.b	d7,d0
	tst.b	d0
	bne	w22911
	bra	w227D4
w22925:	IX	d3,$b
	move.b	(0,a1,d7.w),d0
	IX	d3,$a
	move.b	d0,(0,a1,d7.w)
	addq.w	#1,d3
	tst.b	d0
	bne	w22925
	bra	w227D4
w22935:	IX	d3,$b
	move.b	(0,a1,d7.w),d1		; CL
	bne	w22950
	IX	d3,$a
	move.b	d1,(0,a1,d7.w)
	move.w	($7ffe-$2f1e,a3),d3
	IX	d3,$2cd9
	clr.b	(0,a3,d7.w)
	subq.b	#1,($7fff-$2d5f,a3)
	bra	w22999
w22950:	IX	d3,$b
	lea	(0,a1,d7.w),a0		; ES:[BX+0Bh]
	ror.w	#8,d1
	move.b	(a0),d1			; CH
	ror.w	#8,d1
	IX	d3,$a
	move.b	(a0),(0,a1,d7.w)
	addq.w	#1,d3
	tst.b	(a0)
	bne	w22950
	move.w	d6,d3
	sub.w	d0,d3
	add.w	d1,d3
	bra	w2298D
w22965:	IX	d3,$a
	move.b	(0,a1,d7.w),d1		; CL
	ror.w	#8,d1
	move.b	d0,d1			; CH = AL
	ror.w	#8,d1
w2296B:	IX	d3,$a
	lea	(0,a1,d7.w),a0
	ror.w	#8,d1
	move.b	(a0),d7
	move.b	d1,(a0)			; XCHG ES:[BX+0Ah],CH
	move.b	d7,d1
	ror.w	#8,d1
	addq.w	#1,d3
	GETCH
	bne	w2296B
	tst.b	d1
	bne	w22987
	move.w	($7ffe-$2f1e,a3),d3
	IX	d3,$2cd9
	move.b	#1,(0,a3,d7.w)
	addq.b	#1,($7fff-$2d5f,a3)
	bra	w22999
w22987:	move.w	d6,d3
	sub.w	d0,d6
	add.w	d1,d6
w2298D:	IX	d6,1			; AL = ES:[DI+1], XCHG ES:[BX+1],AL,
	lea	(0,a1,d7.w),a0		; ES:[DI+1] = AL
	IX	d3,1
	move.b	(0,a1,d7.w),d0		; AL = the second's old byte
	move.b	(a0),(0,a1,d7.w)
	move.b	d0,(a0)
w22999:	move.b	d2,d3
	and.w	#$ff,d3
	cmp.w	d5,d3
	bne	w229B6
	IX	d3,$2fcc
	lea	(0,a3,d7.w),a0
	GETDH
	cmp.b	(a0),d7
	bne	w229B6
	PUSHW	d6
	CALLE	$229ad
	POPW	d6
	move.w	d5,d3
	IX	d3,$2fcc
	ror.w	#8,d2
	move.b	(0,a3,d7.w),d2		; DH
	ror.w	#8,d2
w229B6:	add.w	d3,d3
	IX	d3,$29c6
	move.w	(-1,a3,d7.w),d3
	GETDH
	add.w	d7,d3
	add.w	d7,d3
	IX	d6,1			; AL = ES:[DI+1], XCHG ES:[BX+25h],AL,
	lea	(0,a1,d7.w),a0		; ES:[DI+1] = AL
	IX	d3,$25
	move.b	(0,a1,d7.w),d0		; AL = the second's old byte
	move.b	(a0),(0,a1,d7.w)
	move.b	d0,(a0)
	bra	w227D4

; an edge of a surface (DI = [2F20h] below 80h): its edge count and depths
w229D5:	IX	d6,$2f4c
	move.b	(0,a3,d7.w),d1		; CL = [DI+2F4Ch]
	add.w	d6,d6
	IX	d6,$29c6
	move.w	(-1,a3,d7.w),d6		; DI = [DI+29C6h]
	move.w	($7ffe-$2f1e,a3),d3
	add.w	d3,d3
	IX	d6,$10
	move.w	(-1,a1,d7.w),d7
	add.w	d7,d3
	add.w	d7,d3
	add.w	d6,d3
	IX	d3,$27
	move.w	(-1,a1,d7.w),d2		; DX = ES:[BX+27h]
	move.w	($7ffe-$2f20,a3),d3
	tst.b	d1
	bne	w22A18
	IX	d6,$17
	move.w	d2,(-1,a1,d7.w)
	IX	d3,$2f4c
	lea	(0,a3,d7.w),a0
	addq.b	#1,(a0)
	GETDH
	beq	w22A11
	addq.b	#1,(a0)
	cmp.b	d7,d2
	bls	w22A11
	ror.w	#8,d2			; XCHG DH,DL
w22A11:	IX	d3,$2fcc
	move.b	d2,(0,a3,d7.w)
	bra	w22C2F
w22A18:	cmp.b	#1,d1
	bne	w22AB6
	IX	d6,$17
	cmp.b	(0,a1,d7.w),d2
	bne	w22A54
	GETDH
	bne	w22A31
	IX	d3,$2f4c
	clr.b	(0,a3,d7.w)		; [BX+2F4Ch] = DH, 0
	bra	w22BA2
w22A31:	cmp.w	d5,d3
	bne	w22A49
	tst.b	($7fff-$2f3c,a3)
	bmi	w22A49
	PUSHW	d6
	PUSHW	d2
	CALLE	$22a43
	POPW	d2
	POPW	d6
	move.w	($7ffe-$2f20,a3),d3
w22A49:	IX	d3,$2fcc
	lea	(0,a3,d7.w),a0
	GETDH
	move.b	d7,(a0)
	IX	d6,$17
	lea	(0,a1,d7.w),a0
	GETDH
	move.b	d7,(a0)
	bra	w227D4
w22A54:	IX	d6,$17
	lea	(0,a1,d7.w),a0
	GETDH
	cmp.b	(a0),d7
	bne	w22A7D
	cmp.w	d5,d3
	bne	w22A72
	tst.b	($7fff-$2f3c,a3)
	bmi	w22A72
	PUSHW	d6
	PUSHW	d2
	CALLE	$22a6c
	POPW	d2
	POPW	d6
	move.w	($7ffe-$2f20,a3),d3
w22A72:	IX	d3,$2fcc
	move.b	d2,(0,a3,d7.w)
	IX	d6,$17
	move.b	d2,(0,a1,d7.w)
	bra	w227D4
w22A7D:	IX	d6,$18
	move.w	d2,(-1,a1,d7.w)
	IX	d3,$2f4c
	lea	(0,a3,d7.w),a0
	addq.b	#1,(a0)
	GETDH
	beq	w22A93
	addq.b	#1,(a0)
	cmp.b	d7,d2
	bls	w22A93
	ror.w	#8,d2
w22A93:	IX	d3,$2fcc
	cmp.b	(0,a3,d7.w),d2
	bcc	w22AB3
	cmp.w	d5,d3
	bne	w22AAF
	tst.b	($7fff-$2f3c,a3)
	bmi	w22AAF
	PUSHW	d2
	CALLE	$22aaa
	POPW	d2
	move.w	($7ffe-$2f20,a3),d3
w22AAF:	IX	d3,$2fcc
	move.b	d2,(0,a3,d7.w)
w22AB3:	bra	w227D4
w22AB6:	IX	d6,$17
	cmp.b	(0,a1,d7.w),d2
	beq	w22AFC
	addq.w	#1,d6
	subq.b	#1,d1
	bne	w22AB6
	IX	d3,$2f4c
	lea	(0,a3,d7.w),a0
	cmp.b	#$10,(a0)
	beq	w22AF2
	addq.b	#1,(a0)
	IX	d6,$17
	move.b	d2,(0,a1,d7.w)
	IX	d3,$2fcc
	cmp.b	(0,a3,d7.w),d2
	bcc	w22AF2
	cmp.w	d5,d3
	bne	w22AEE
	tst.b	($7fff-$2f3c,a3)
	bmi	w22AEE
	PUSHW	d6
	PUSHW	d2
	CALLE	$22ae8
	POPW	d2
	POPW	d6
	move.w	($7ffe-$2f20,a3),d3
w22AEE:	IX	d3,$2fcc
	move.b	d2,(0,a3,d7.w)
w22AF2:	GETDH
	bne	w22B8F
	bra	w227D4
w22AFC:	IX	d6,$18
	move.b	(0,a1,d7.w),d0
	IX	d6,$17
	move.b	d0,(0,a1,d7.w)
	addq.w	#1,d6
	subq.b	#1,d1
	bne	w22AFC
	IX	d3,$2f4c
	subq.b	#1,(0,a3,d7.w)
	subq.w	#1,d6
	IX	d3,$2fcc
	cmp.b	(0,a3,d7.w),d2
	bne	w22AF2
	cmp.w	d5,d3
	bne	w22B2C
	tst.b	($7fff-$2f3c,a3)
	bmi	w22B2C
	PUSHW	d6
	PUSHW	d2
	CALLE	$22b26
	POPW	d2
	POPW	d6
	move.w	($7ffe-$2f20,a3),d3
w22B2C:	GETDH
	beq	w22B43
	cmp.b	d2,d7
	bhi	w22B43
	IX	d3,$2fcc
	lea	(0,a3,d7.w),a0
	GETDH
	move.b	d7,(a0)
	IX	d6,$17
	lea	(0,a1,d7.w),a0
	GETDH
	move.b	d7,(a0)
	IX	d3,$2f4c
	addq.b	#1,(0,a3,d7.w)
	bra	w227D4
w22B43:	IX	d3,$2f4c
	move.b	(0,a3,d7.w),d1
	subq.w	#1,d6
	IX	d6,$17
	move.b	(0,a1,d7.w),d0
w22B4C:	subq.w	#1,d6
	subq.b	#1,d1
	beq	w22B60
w22B51:	IX	d6,$17
	cmp.b	(0,a1,d7.w),d0
	bls	w22B4C
	move.b	(0,a1,d7.w),d0
	subq.w	#1,d6
	subq.b	#1,d1
	bne	w22B51
w22B60:	IX	d3,$2fcc
	move.b	d0,(0,a3,d7.w)
	GETDH
	bne	w22B6B
	bra	w227D4
w22B6B:	cmp.b	d0,d7			; DH (GETDH above)
	bcc	w22B8F
	IX	d3,$2fcc
	lea	(0,a3,d7.w),a0
	GETDH
	move.b	d7,(a0)
	move.w	d3,d6
	add.w	d6,d6
	IX	d6,$29c6
	move.w	(-1,a3,d7.w),d3
	lsr.w	#1,d6
	IX	d6,$2f4c
	move.b	(0,a3,d7.w),d7
	and.w	#$ff,d7
	add.w	d7,d3
	IX	d3,$17
	lea	(0,a1,d7.w),a0
	GETDH
	move.b	d7,(a0)
	IX	d6,$2f4c
	addq.b	#1,(0,a3,d7.w)
	bra	w227D4
w22B8F:	GETDH				; DL = DH, DH = 0
	move.w	d7,d2
	IX	d3,$2f4c
	move.b	(0,a3,d7.w),d1
	add.w	d3,d3
	IX	d3,$29c6
	move.w	(-1,a3,d7.w),d6
	lsr.w	#1,d3
	bra	w22A18

; the active stack: a surface leaves (BX)
w22BA2:	clr.b	d0
	IX	d3,$304c
	lea	(0,a3,d7.w),a0
	move.b	(a0),d0			; XCHG [BX+304Ch],AL (AL 0)
	clr.b	(a0)
	and.w	#$ff,d0
	cmp.w	d5,d3
	bne	w22BE1
	tst.b	($7fff-$2f3d,a3)
	beq	w22BCB
	move.w	($7ffe-$2f36,a3),d3
	subq.w	#2,($7ffe-$2f36,a3)
	subq.b	#1,($7fff-$2f3d,a3)
	IX	d3,$324c
	move.w	(-1,a3,d7.w),d0
	bra	w22CA4
w22BCB:	tst.b	($7fff-$2f3c,a3)
	bpl	w22BDB
	move.w	#-1,d0
	move.w	d0,d5
	bra	w227D4
w22BDB:	CKPT	2
	CALLR	$22bde,sw_r0
w22BDE:	bra	w22CA4
w22BE1:	cmp.w	#$80,d3
	bne	w22BFF
	move.w	d5,d3
	cmp.w	#-1,d3
	beq	w22BFF
	tst.w	d3
	beq	w22BFF
	IX	d3,$304c
	move.b	d0,(0,a3,d7.w)
	exg	d3,d0
	IX	d3,$324c
	move.w	d0,(-1,a3,d7.w)
	bra	w22BCB
w22BFF:	move.w	($7ffe-$2f36,a3),d3
	subq.w	#2,($7ffe-$2f36,a3)
	cmp.w	d0,d3
	beq	w22C21
	IX	d3,$324c
	move.w	(-1,a3,d7.w),d2
	move.w	d0,d3
	IX	d3,$324c
	move.w	d2,(-1,a3,d7.w)
	exg	d2,d3
	IX	d3,$304c
	move.b	d2,(0,a3,d7.w)
	move.b	#1,($7fff-$2f3d,a3)
w22C21:	subq.b	#1,($7fff-$2f3d,a3)
	bpl	w22C2C
	clr.b	($7fff-$2f3d,a3)
w22C2C:	bra	w227D4
; a surface enters (BX)
w22C2F:	move.w	d5,d0
	cmp.w	#-1,d0
	beq	w22C69
	tst.w	d0
	bne	w22C43
	exg	d3,d0
	IX	d3,$304c
	clr.b	(0,a3,d7.w)
	bra	w22CA4
w22C43:	CKPT	3
w22C43c:
	CALLR	$22c46,sw_r1
w22C46:	cmp.w	d5,d0
	beq	w22C69
	addq.w	#2,($7ffe-$2f36,a3)
	move.w	($7ffe-$2f36,a3),d3
	addq.b	#1,($7fff-$2f3d,a3)
	move.w	d5,d2
	IX	d3,$324c
	move.w	d2,(-1,a3,d7.w)
	exg	d2,d3
	IX	d3,$304c
	move.b	d2,(0,a3,d7.w)
	bra	w22CA4
w22C69:	clr.b	($7fff-$2f3d,a3)
	addq.w	#2,($7ffe-$2f36,a3)
	move.w	($7ffe-$2f36,a3),d0
	IX	d3,$304c
	move.b	d0,(0,a3,d7.w)
	exg	d3,d0
	IX	d3,$324c
	move.w	d0,(-1,a3,d7.w)
	cmp.w	#$80,d0
	beq	w22C87
	bra	w227D4
w22C87:	cmp.w	#2,($7ffe-$2f36,a3)
	beq	w227D4
	move.w	d5,d7
	cmp.w	#-1,d7
	beq	w227D4
w22C95:	CKPT4
	CALLR	$22c98,sw_r0
	move.w	d0,d3			; BX = AX
	move.b	#$ff,($7fff-$2f3d,a3)
	move.w	d5,d0			; AX = [2F38h]
	bra	w22C43c			; the call at +22C43, under this checkpoint
w22CA4:	tst.b	($7fff-$2f3c,a3)
	bmi	w22CB0
	PUSHW	d0
	CALLE	$22caf
	POPW	d0
w22CB0:	move.w	d0,d5
	move.w	d0,d3
	IX	d3,$304c
	move.b	#$ff,(0,a3,d7.w)
	bra	w227D4

; --- both lists done: the rest of the line ---------------------------------
w22CBD:	move.w	d5,d0
	cmp.w	#-1,d0
	bne	w22CCB
w22CC5:	CKPT	5
	CALLR	$22cc8,sw_r0
w22CC8:	move.w	d0,d5
w22CCB:	neg.b	($7fff-$2f3c,a3)
	bmi	w22CFB
	move.w	d4,d0
	cmp.w	($7ffe-$4f1d,a3),d0
	bcc	w22D32
	GETRUN
	add.w	d0,d4
	bra	w22CCB
w22CFB:	move.w	d4,d0
	move.w	d0,($7ffe-$2f28,a3)
	CALLE	$22d04
	move.w	d4,d0
	cmp.w	($7ffe-$4f1d,a3),d0
	bcc	w22D32
	GETRUN
	add.w	d0,d4
	add.w	d0,($7ffe-$2f26,a3)
	bra	w22CCB

; --- the line's end ---------------------------------------------------------
w22D32:	move.w	d4,($7ffe-$2f22,a3)	; X and the top surface back to DS
	move.w	d5,($7ffe-$2f38,a3)
	clr.w	d0
	tst.b	($7fff-$2d5f,a3)
	beq	w22D95
	clr.b	($7fff-$2d5f,a3)
	move.w	($7ffe-$2d59,a3),d1
w22D42:	move.w	d1,d3
	IX	d3,$2cd9
	tst.b	(0,a3,d7.w)
	beq	w22D93
	clr.b	(0,a3,d7.w)
	add.w	d3,d3
	IX	d3,$2bd9
	move.w	(-1,a3,d7.w),d3
	IX	d3,0
	move.w	(-1,a1,d7.w),d2		; DX = ES:[BX]
	IX	d3,$a
	move.w	(-1,a1,d7.w),d6
	and.w	#$ff,d6
	add.w	d3,d6
	move.w	d0,(-1,a1,d7.w)		; ES:[BX+0Ah..11h] = 0
	IX	d3,$c
	move.w	d0,(-1,a1,d7.w)
	IX	d3,$e
	move.w	d0,(-1,a1,d7.w)
	IX	d3,$10
	move.w	d0,(-1,a1,d7.w)
	move.b	d2,d3
	and.w	#$ff,d3
	add.w	d3,d3
	IX	d3,$29c6
	move.w	(-1,a3,d7.w),d3
	GETDH
	add.w	d7,d3
	add.w	d7,d3
	IX	d6,1			; DL = ES:[DI+1], XCHG ES:[BX+25h],DL,
	lea	(0,a1,d7.w),a0		; ES:[DI+1] = DL
	IX	d3,$25
	move.b	(0,a1,d7.w),d2		; DL = the second's old byte
	move.b	(a0),(0,a1,d7.w)
	move.b	d2,(a0)
w22D93:	subq.w	#1,d1
	bne	w22D42
w22D95:	move.w	($7ffe-$2f38,a3),d4
	cmp.w	#-1,d4
	beq	w22DAC
	IX	d4,$304c
	move.b	d0,(0,a3,d7.w)
	cmp.w	#$80,d4
	bcc	w22DAC
	IX	d4,$2f4c
	move.b	d0,(0,a3,d7.w)
w22DAC:	move.w	($7ffe-$2f36,a3),d4
	beq	w22DCB
w22DB4:	IX	d4,$324c
	move.w	(-1,a3,d7.w),d3
	IX	d3,$304c
	move.b	d0,(0,a3,d7.w)
	cmp.w	#$80,d3
	bcc	w22DC6
	IX	d3,$2f4c
	move.b	d0,(0,a3,d7.w)
w22DC6:	subq.w	#2,d4
	bne	w22DB4
w22DCB:	bsr	sw_flush		; the line's marks
	addq.w	#1,($7ffe-$2f30,a3)
	add.w	#$140,($7ffe-$2f32,a3)
	move.w	($7ffe-$4f1d,a3),d0
	add.w	d0,($7ffe-$2f34,a3)	; ADD [2F34h],AX (its flags dead: the CMP
	move.l	a5,d5			; at +225A3 next), and +22DDC's JMP to
	sub.l	a3,d5			; the line loop, BP the guest's (SI in d4)
	eor.w	#$7fff,d5
	bra	ls2259F

; --- +22DDF: the span from [2F26h] to [2F28h], if any, in the top surface's
; colour; a guest call (its return word pushed by CALLE), RET pops it --------
w22DDF:	move.w	($7ffe-$2f28,a3),d1
	move.w	($7ffe-$2f26,a3),d2
	sub.w	d2,d1
	bhi	w22DEC
	subq.l	#2,a2
	rts
w22DEC:	move.b	($7fff-$4f14,a3),d0
	and.w	#$ff,d0
	move.w	d5,d3
	beq	w22E1B
	cmp.w	#$80,d3
	bcs	w22E09
	sub.w	#$80,d3
	IX	d3,$4764
	move.b	(0,a3,d7.w),d0
	bra	w22E1B
w22E09:	IX	d3,$2fcc
	move.b	(0,a3,d7.w),d0
	add.w	d3,d3
	IX	d3,$29c6
	move.w	(-1,a3,d7.w),d6
	add.w	d0,d6
	add.w	d0,d6
	IX	d6,$25
	move.b	(0,a1,d7.w),d0
w22E1B:	move.w	d0,d7			; AH = AL (AH 0)
	lsl.w	#8,d7
	or.w	d7,d0
	cmp.w	#$ff,d1			; CH 0
	bls	w22E3E
	sub.w	#$ff,d1
	sub.w	#$ff,($7ffe-$2f28,a3)
	PUSHW	#$22e2e-IPB
	bsr	w22E3E
	add.w	#$ff,($7ffe-$2f28,a3)
	move.w	($7ffe-$2f28,a3),d1
	move.w	($7ffe-$2f26,a3),d2
	sub.w	d2,d1
; +22E3E: the span list at ES:[2F44h] (a byte count, a colour) merged with the
; span (CX bytes from DX, colour AL), the pixels drawn where it differs
w22E3E:	move.w	($7ffe-$2f44,a3),d6
	IX	d6,0
	move.w	(-1,a1,d7.w),d3
	cmp.b	(-1,a1,d7.w),d0		; BH: ES:[DI+1] (d7 kept: DI's index)
	bne	w22E4D
	tst.b	d0
	bne	w22E95
w22E4D:	sub.b	d1,(0,a1,d7.w)		; (every entry with d7 DI's index)
	bcc	w22ECC
	cmp.w	($7ffe-$2f48,a3),d6
	beq	w22EBA
	addq.w	#2,d6
w22E5B:	move.w	d6,($7ffe-$2f44,a3)
	addq.b	#1,d3
	ror.w	#8,d1
	add.b	d3,d1			; CH + BL
	ror.w	#8,d1
	sub.b	d3,d1			; CL - BL
	beq	w22ECC
	IX	d6,0
	move.w	(-1,a1,d7.w),d3
	cmp.b	(-1,a1,d7.w),d0		; BH: ES:[DI+1] (d7 kept: DI's index)
	bne	w22E4D
	tst.b	d0
	beq	w22E4D
	ror.w	#8,d3			; BH = CL
	move.b	d1,d3
	ror.w	#8,d3
	GETCH				; CL = CH, CH = 0
	move.w	d7,d1
	cmpi.w	#$a000,($7ffe-$22f2,a3)
	bne	sw_s22E78
	move.w	($7ffe-$2f32,a3),d6
	add.w	d2,d6
	add.w	d1,d2
	bsr	sw_fill
	move.w	($7ffe-$cee0,a3),d7
	cmp.w	G_ES(a6),d7
	bne	sw_s22E8B
	move.w	($7ffe-$2f44,a3),d6
	move.w	d3,d7			; CL = BH
	lsr.w	#8,d7
	move.b	d7,d1
	IX	d6,0			; (the other entries with d7 DI's index)
w22E95:	sub.b	d1,(0,a1,d7.w)
	bcc	w22F02
	cmp.w	($7ffe-$2f48,a3),d6
	beq	w22EC0
	addq.w	#2,d6
w22EA3:	move.w	d6,($7ffe-$2f44,a3)
	addq.b	#1,d3
	sub.b	d3,d1
	beq	w22F02
	and.w	#$ff,d3
	add.w	d3,d2
	IX	d6,0
	move.w	(-1,a1,d7.w),d3
	cmp.b	(-1,a1,d7.w),d0		; BH: ES:[DI+1] (d7 kept: DI's index)
	bne	w22E4D
	bra	w22E95
w22EBA:	move.w	($7ffe-$2f4a,a3),d6
	bra	w22E5B
w22EC0:	move.w	($7ffe-$2f4a,a3),d6
	bra	w22EA3
w22EC6:	move.w	($7ffe-$2f4a,a3),d6
	bra	w22F1F
w22ECC:	GETCH				; CL + CH, CH = 0
	add.b	d7,d1
	and.w	#$ff,d1
	cmpi.w	#$a000,($7ffe-$22f2,a3)
	bne	sw_s22ED0
	move.w	($7ffe-$2f32,a3),d6
	add.w	d2,d6
	tst.b	d0
	bne	w22EF7
	move.l	d4,-(sp)		; X, while d4 is the copy's source
	move.l	a4,d3			; colour 0: the background, DS:SI from
	sub.l	a3,d3
	eor.w	#$7fff,d3		; BX = SI
	PUSHW	G_DS(a6)		; [4F15h]:[2F34h] + DX
	move.w	($7ffe-$2f34,a3),d4
	add.w	d2,d4
	move.w	($7ffe-$4f15,a3),d7
	cmp.w	sw_bgseg,d7
	bne	sw_s22EE7
	bsr	sw_copy
	subq.l	#2,a2			; POP DS: the DS pushed
	move.l	(sp)+,d4		; X
	bra	w22EFE			; (SI = BX: a4 unchanged)
w22EF7:	bsr	sw_fill
w22EFE:	move.w	($7ffe-$cee0,a3),d7
	cmp.w	G_ES(a6),d7
	bne	sw_s22EFE
w22F02:	move.w	($7ffe-$2f46,a3),d6
	move.w	($7ffe-$2f28,a3),d1
	sub.w	($7ffe-$2f26,a3),d1
	subq.w	#1,d1
	IX	d6,0
	move.b	d1,(0,a1,d7.w)
	subq.w	#1,d7			; DI + 1, FFFFh wrapping to 0000h
	move.b	d0,(0,a1,d7.w)
	cmp.w	($7ffe-$2f48,a3),d6
	beq	w22EC6
	addq.w	#2,d6
w22F1F:	move.w	d6,($7ffe-$2f46,a3)
	move.w	($7ffe-$2f28,a3),d1
	move.w	d1,($7ffe-$2f26,a3)
	subq.l	#2,a2
	rts

sw_s22E78:
	move.l	#$22e78-IPB,d7
	bra	sw_stop
sw_s22E8B:
	move.l	#$22e8b-IPB,d7
	bra	sw_stop
sw_s22ED0:
	move.l	#$22ed0-IPB,d7
	bra	sw_stop
sw_s22EE7:
	move.l	#$22ee7-IPB,d7
	bra	sw_stop
sw_s22EFE:
	move.l	#$22efe-IPB,d7
	bra	sw_stop

; REP STOSB/STOSW of AL (AH = AL) at A000h:DI, CX bytes (d1.w; the odd byte
; first, then words): DI + CX, CX 0, the bytes marked (rt_vram_mark). A word
; at FFFFh writes A0000h + FFFFh and B0000h (docs/x86-notes.md). d7 a0 a4 a5
; clobbered.
sw_fill:
	tst.w	d1
	beq	.done
	moveq	#0,d7
	move.w	d6,d7			; DI
	movea.l	a6,a0
	suba.l	#$a0000-1,a0
	suba.l	d7,a0			; one past DI's byte (the bytes go down)
	cmp.l	sw_vlo,d7		; the line's marks (sw_flush): [DI, DI + CX)
	bcc.s	.lo
	move.l	d7,sw_vlo		; (the fill's first byte)
.lo:	add.w	d1,d7			; DI + CX
	bcs.s	.c			; at or past 10000h
.e:	cmp.l	sw_vhi,d7
	bls.s	.hi
	move.l	d7,sw_vhi		; (the fill's end)
.hi:	move.w	d7,d6			; DI + CX (read only at the stops +22E8B and +22EFE,
					; which a fill cannot reach: DS below 9000h keeps
					; DS:[CEE0h] off the screen)
	cmp.w	#4,d1
	bcc.s	.long
	move.b	d0,-(a0)		; one to three bytes
	subq.w	#1,d1
	beq.s	.done
	move.b	d0,-(a0)		; (the second)
	subq.w	#1,d1
	beq.s	.done
	move.b	d0,-(a0)		; (the third)
	clr.w	d1
.done:	rts
.c:	bne.s	.wrap			; past 10000h
	move.l	#$10000,d7		; (ends at 10000h: a line's fill, past the frame)
	bra.s	.e
.long:	movem.l	d2-d3,-(sp)
	moveq	#0,d7
	move.w	d1,d7
	bsr	hfill
	movem.l	(sp)+,d2-d3
	clr.w	d1
	rts
.wrap:	movem.l	d2-d3,-(sp)		; past FFFFh: marked at once, a word at a time
	moveq	#0,d2
	move.w	d6,d2			; DI
	moveq	#0,d7
	move.w	d1,d7
	bsr	sw_mark
	move.w	d7,d3
	lsr.w	#1,d3
	bcc	.w3
	bsr	vga_at
	move.b	d0,(a0)
	addq.w	#1,d2
	bra	.w3
.w2:	bsr	vga_at
	move.b	d0,(a0)
	move.b	d0,-1(a0)
	addq.w	#2,d2
.w3:	dbf	d3,.w2
	movem.l	(sp)+,d2-d3
	add.w	d1,d6
	clr.w	d1
	rts

; MOVSB, REP MOVSW from [4F15h]:SI (sw_bg16) to A000h:DI, CX bytes (d1.w): DI
; and SI + CX, CX 0, the bytes marked. A word at offset FFFFh reads or writes
; its segment's FFFFh and 10000h. d7 a0 a4 a5 clobbered.
sw_copy:
	moveq	#0,d7
	move.w	d1,d7
	beq	.done
	movem.l	d2-d3/a4,-(sp)
	moveq	#0,d2
	move.w	d6,d2			; DI
	moveq	#0,d3
	move.w	d4,d3			; SI
	movea.l	d2,a0
	adda.l	d7,a0
	cmpa.l	#$10000,a0
	bhi	.wrap
	movea.l	d3,a0
	adda.l	d7,a0
	cmpa.l	#$10000,a0
	bhi	.wrap
	cmp.l	sw_vlo,d2		; the line's marks (sw_flush): [DI, DI + CX)
	bcc.s	.lo
	move.l	d2,sw_vlo		; (the copy's first byte)
.lo:	movea.l	d2,a0
	adda.l	d7,a0
	cmpa.l	sw_vhi,a0
	bls.s	.hi
	move.l	a0,sw_vhi		; (the copy's end)
.hi:	movea.l	a6,a0
	suba.l	#$a0000-1,a0
	suba.l	d2,a0
	movea.l	a6,a4
	suba.l	sw_bg16,a4
	suba.l	d3,a4
	addq.l	#1,a4
	bsr	hcopy
	bra	.next
.wrap:	bsr	sw_mark			; past FFFFh: marked at once
	move.l	d1,-(sp)
	move.w	d7,d1
	lsr.w	#1,d1
	bcc	.w3
	bsr	bg_at
	bsr	vga_at
	move.b	(a4),(a0)
	addq.w	#1,d2
	addq.w	#1,d3
	bra	.w3
.w2:	bsr	bg_at
	bsr	vga_at
	move.b	(a4),(a0)
	move.b	-1(a4),-1(a0)
	addq.w	#2,d2
	addq.w	#2,d3
.w3:	dbf	d1,.w2
	move.l	(sp)+,d1
.next:	movem.l	(sp)+,d2-d3/a4
	add.w	d1,d6
	add.w	d1,d4
	clr.w	d1
.done:	rts

; a0 = the host address of A000h:d2.w
vga_at:	moveq	#0,d7
	move.w	d2,d7
	movea.l	a6,a0
	suba.l	#$a0000,a0
	suba.l	d7,a0
	rts
; a4 = the host address of the background's segment:d3.w
bg_at:	moveq	#0,d7
	move.w	d3,d7
	movea.l	a6,a4
	suba.l	sw_bg16,a4
	suba.l	d7,a4
	rts

; The line's marks: the fills' and copies' bytes on a line are one row's, [2F32h] +
; DX, so their hull [sw_vlo, sw_vhi) is the bytes written between, a cover of the
; stores (D9); marked by sw_flush at the line's end and at a walk's exit. A run past
; FFFFh is marked at once (sw_mark).
; the line's marks, if any (rt_vram_mark), then none; every register kept
sw_flush:
	tst.l	sw_vhi
	beq.s	.none
	movem.l	d6-d7/a0,-(sp)
	move.l	sw_vlo,d7
	move.l	sw_vhi,d6
	sub.l	d7,d6			; the bytes
	suba.l	a0,a0
	jsr	rt_vram_mark
	movem.l	(sp)+,d6-d7/a0
	move.l	#$10000,sw_vlo
	clr.l	sw_vhi
.none:	rts

; mark A000h:DI (d6.w), d7.l bytes (rt_vram_mark); d6 d7 kept
sw_mark:
	movem.l	d6-d7,-(sp)
	move.l	d7,d6
	move.w	2(sp),d7
	suba.l	a0,a0
	jsr	rt_vram_mark
	movem.l	(sp)+,d6-d7
	rts

; d7.l bytes of AL at a0 - 1 downwards (the guest's ascending bytes); d2 d3 d7
; a0 clobbered
hfill:	moveq	#0,d2
	move.b	d0,d2
	move.w	d2,d3
	lsl.w	#8,d3
	or.w	d3,d2
	move.w	d2,d3
	swap	d2
	move.w	d3,d2
	move.w	d7,d3
	lsr.w	#2,d3
	bra	.l1
.l0:	move.l	d2,-(a0)
.l1:	dbf	d3,.l0
	and.w	#3,d7
	bra	.b1
.b0:	move.b	d2,-(a0)
.b1:	dbf	d7,.b0
	rts

; d7.l bytes from a4 - 1 to a0 - 1 downwards; d3 d7 a0 a4 clobbered
hcopy:	move.w	d7,d3
	lsr.w	#2,d3
	bra	.l1
.l0:	move.l	-(a4),-(a0)
.l1:	dbf	d3,.l0
	and.w	#3,d7
	bra	.b1
.b0:	move.b	-(a4),-(a0)
.b1:	dbf	d7,.b0
	rts

; --- the surface resolver -----------------------------------------------------
; +22F2C (sw_r0) and +22F81 (sw_r1), called from the five sites above with their
; return words on the guest's stack as the original's; each RET pops its word.
; AX BX CX DX DI: d0 d3 d1 d2 d6; d7 a0 scratch. The surfaces (AX, BX, the
; stack's words) below 1000h, else a loud stop. At +231B8 (the plane test and
; its far call to FLIGHT.OVL+162A0, generated code) sw_back undoes the writes
; since the call site's checkpoint and leaves at that site instead: the exit the
; call is, its flags as the original's last flag-setting instruction there.

; +22F2C: the active stack [2F36h] (words at 324Ch) folded by sw_r1 into AX,
; that surface swapped to the stack's top, the stack popped
sw_r0:	move.w	($7ffe-$2f36,a3),d6	; DI = [2F36h]
	beq	.none
	cmp.w	#$1000,d6
	bcc	sw_s22F2C
	NIX	d6
	move.w	($7ffe-$324c,a3,d7.w),d0	; AX = [DI+324Ch]
.next:	subq.w	#2,d6
	beq	.done
	NIX	d6
	move.w	($7ffe-$324c,a3,d7.w),d3	; BX = [DI+324Ch]
	PUSHW	d6
	CALLR	$22f45,sw_r1
	POPW	d6
	bra	.next
.done:	move.w	d0,d3			; BX = AX
	cmp.w	#$1000,d3
	bcc	sw_s22F2C
	NIX	d3
	moveq	#0,d3
	move.b	($7fff-$304c,a3,d7.w),d3	; BX = [BX+304Ch], a byte
	cmp.w	($7ffe-$2f36,a3),d3
	beq	.same
	move.w	($7ffe-$2f36,a3),d6	; DI = [2F36h]
	NIX	d6
	move.w	($7ffe-$324c,a3,d7.w),d2	; DX = [DI+324Ch]
	NIX	d3
	lea	($7ffe-$324c,a3,d7.w),a0
	bsr	sw_log2
	move.w	d2,(a0)			; [BX+324Ch] = DX
	exg	d2,d3
	cmp.w	#$1000,d3
	bcc	sw_s22F2C
	NIX	d3
	lea	($7fff-$304c,a3,d7.w),a0
	bsr	sw_log
	move.b	d2,(a0)			; [BX+304Ch] = DL
	move.b	#1,($7fff-$2f3d,a3)
.same:	subq.w	#2,($7ffe-$2f36,a3)
	subq.b	#1,($7fff-$2f3d,a3)
	bpl	.r
	clr.b	($7fff-$2f3d,a3)
.r:	POPW	d7
	rts
.none:	clr.w	d0			; AX = 0
	POPW	d7
	rts

; +22F81: of the surfaces AX and BX, the one in front in AX
sw_r1:	cmp.w	#$1000,d0
	bcc	sw_s22F81
	cmp.w	#$1000,d3
	bcc	sw_s22F81
	cmp.w	#$80,d0
	beq	r1_ffd
	bcs	r1_306c
	cmp.w	#$80,d3			; +22F8B: AX above 80h
	beq	r1_ret
	bhi	r1_fd2
	move.w	d3,d7
	add.w	d7,d7
	neg.w	d7
	move.w	($7ffe-$29c6,a3,d7.w),d6	; DI = [BX*2+29C6h]
	IX	d6,$c
	move.w	(-1,a1,d7.w),d1		; CX = ES:[DI+0Ch]
	move.w	d0,d6
	sub.w	#$80,d6
	add.w	d6,d6			; DI = (AX - 80h) * 2
	NIX	d6
	cmp.w	#$8000,($7ffe-$4664,a3,d7.w)
	beq	r1_ffd
	tst.b	($7fff-$30cc,a3)
	beq.s	.n
	move.w	d1,d7
	lsr.w	#8,d7
	cmp.b	#$10,d7			; CH
	beq	r1_ret
	NIX	d6
.n:	cmp.w	#$8001,($7ffe-$4664,a3,d7.w)
	beq	r1_ffd
	cmp.w	($7ffe-$47e4,a3,d7.w),d1
	bne	r1_3000
	lsr.w	#1,d6
	NIX	d6
	cmp.b	($7fff-$48e4,a3,d7.w),d3
	bcs	r1_ffd
	bra	r1_ret
r1_fd2:	tst.b	($7fff-$30cc,a3)	; +22FD2: both above 80h
	beq	r1_ff9
	move.w	d3,d6
	sub.w	#$80,d6
	add.w	d6,d6
	NIX	d6
	cmp.w	#$1000,($7ffe-$47e4,a3,d7.w)
	beq	r1_ret
	move.w	d0,d6
	sub.w	#$80,d6
	add.w	d6,d6
	NIX	d6
	cmp.w	#$1000,($7ffe-$47e4,a3,d7.w)
	beq	r1_ffd
r1_ff9:	cmp.w	d3,d0
	bcc	r1_ret
r1_ffd:	move.w	d3,d0
r1_ret:	POPW	d7
	rts
r1_3000:
	PUSHW	d3			; +23000: BX's object against DI's bounds
r1_3001:
	move.w	d3,d2			; DX = BX
	add.w	d3,d3
	NIX	d3
	move.w	($7ffe-$29c6,a3,d7.w),d3	; BX = [BX*2+29C6h]
	REC	d3,a0
	NIX	d6
	move.w	(-1,a0),d1		; CX = ES:[BX]
	cmp.w	($7ffe-$4464,a3,d7.w),d1
	blt.s	.a
	tst.w	d1
	bpl.s	.pop
.ax:	move.w	d2,d0
.pop:	POPW	d3
	POPW	d7
	rts
.a:	move.w	(-7,a0),d1		; ES:[BX+6]
	cmp.w	($7ffe-$4464,a3,d7.w),d1
	bgt.s	.b
	tst.w	d1
	bpl.s	.ax
	bra.s	.pop
.b:	move.w	(-3,a0),d1		; ES:[BX+2]
	cmp.w	($7ffe-$4564,a3,d7.w),d1
	blt.s	.c
	tst.w	d1
	bmi.s	.ax
	bra.s	.pop
.c:	move.w	(-9,a0),d1		; ES:[BX+8]
	cmp.w	($7ffe-$4564,a3,d7.w),d1
	bgt.s	.d
	tst.w	d1
	bpl.s	.ax
	bra.s	.pop
.d:	move.w	(-5,a0),d1		; ES:[BX+4]
	cmp.w	($7ffe-$4664,a3,d7.w),d1
	blt.s	.e
	tst.w	d1
	bmi.s	.ax
	bra.s	.pop
.e:	move.w	(-$b,a0),d1		; ES:[BX+0Ah]
	cmp.w	($7ffe-$4664,a3,d7.w),d1
	bgt.s	.pop
	tst.w	d1
	bpl.s	.ax
	bra.s	.pop
r1_306c:
	cmp.w	#$80,d3			; +2306C: AX below 80h
	bcs	r1_30b6
	move.w	d0,d7
	add.w	d7,d7
	neg.w	d7
	move.w	($7ffe-$29c6,a3,d7.w),d6	; DI = [AX*2+29C6h]
	IX	d6,$c
	move.w	(-1,a1,d7.w),d1		; CX = ES:[DI+0Ch]
	move.w	d3,d6
	sub.w	#$80,d6
	add.w	d6,d6			; DI = (BX - 80h) * 2
	NIX	d6
	cmp.w	#$8000,($7ffe-$4664,a3,d7.w)
	beq	r1_ret
	tst.b	($7fff-$30cc,a3)
	beq.s	.n
	move.w	d1,d7
	lsr.w	#8,d7
	cmp.b	#$10,d7			; CH
	beq	r1_30ae
	NIX	d6
.n:	cmp.w	#$8001,($7ffe-$4664,a3,d7.w)
	beq	r1_ret
	cmp.w	($7ffe-$47e4,a3,d7.w),d1
	bne	r1_30b1
	NIX	d3
	cmp.b	($7fff-$48e4,a3,d7.w),d0	; AL against [BX+48E4h]
	bcs	r1_ret
r1_30ae:
	move.w	d3,d0
	POPW	d7
	rts
r1_30b1:
	PUSHW	d3
	exg	d3,d0
	bra	r1_3001
r1_30b6:
	move.w	d3,d7			; +230B6: both below 80h
	add.w	d7,d7
	neg.w	d7
	move.w	($7ffe-$29c6,a3,d7.w),d6	; DI = BX's object
	IX	d6,$c
	move.w	(-1,a1,d7.w),d1		; CX = its word at 0Ch
	move.w	d6,d2			; DX = DI
	move.w	d0,d7
	add.w	d7,d7
	neg.w	d7
	move.w	($7ffe-$29c6,a3,d7.w),d6	; DI = AX's object
	IX	d6,$c
	cmp.w	(-1,a1,d7.w),d1
	bne.s	r1_30d7
	cmp.w	d3,d0
	bcc	r1_30ae
	bra	r1_ret
r1_30d7:
	exg	d2,d6			; DI = BX's object, DX = AX's
	REC	d6,a0
	cmp.b	(-$12,a0),d0		; AL among its five bytes at 12h
	beq	r1_30ae
	cmp.b	(-$13,a0),d0
	beq	r1_30ae
	cmp.b	(-$14,a0),d0
	beq	r1_30ae
	cmp.b	(-$15,a0),d0
	beq	r1_30ae
	cmp.b	(-$16,a0),d0
	beq	r1_30ae
	exg	d2,d6
	REC	d6,a0			; AX's object: BL among its five
	cmp.b	(-$12,a0),d3
	beq	r1_ret
	cmp.b	(-$13,a0),d3
	beq	r1_ret
	cmp.b	(-$14,a0),d3
	beq	r1_ret
	cmp.b	(-$15,a0),d3
	beq	r1_ret
	cmp.b	(-$16,a0),d3
	beq	r1_ret
	PUSHW	d3			; +23117: the two objects' bounds
	move.w	d2,d3			; BX = BX's object
	move.l	a4,-(sp)
	REC	d3,a4
	move.w	(-7,a4),d1		; CX = ES:[BX+6]
	move.w	(-1,a0),d2		; DX = ES:[DI]
	cmp.w	d2,d1
	bgt.s	.1
	tst.w	d2
	bmi	r1_1a6
	tst.w	d1
	bpl	r1_192
.1:	move.w	(-1,a4),d1		; [BX], [DI+6]
	move.w	(-7,a0),d2
	cmp.w	d2,d1
	blt.s	.2
	tst.w	d1
	bmi	r1_192
	tst.w	d2
	bpl	r1_1a6
.2:	move.w	(-9,a4),d1		; [BX+8], [DI+2]
	move.w	(-3,a0),d2
	cmp.w	d2,d1
	bgt.s	.3
	tst.w	d2
	bmi	r1_1a6
	tst.w	d1
	bpl	r1_192
.3:	move.w	(-3,a4),d1		; [BX+2], [DI+8]
	move.w	(-9,a0),d2
	cmp.w	d2,d1
	blt.s	.4
	tst.w	d1
	bmi	r1_192
	tst.w	d2
	bpl	r1_1a6
.4:	move.w	(-$b,a4),d1		; [BX+0Ah], [DI+4]
	move.w	(-5,a0),d2
	cmp.w	d2,d1
	bgt.s	.5
	tst.w	d2
	bmi	r1_1a6
	tst.w	d1
	bpl	r1_192
.5:	move.w	(-5,a4),d1		; [BX+4], [DI+0Ah]
	move.w	(-$b,a0),d2
	cmp.w	d2,d1
	blt	sw_back			; +231B8: the plane test
	tst.w	d1
	bmi	r1_192
	tst.w	d2
	bpl	r1_1a6
	bra	sw_back
r1_192:	move.w	#4,d1			; +23192: AL into BX's first free byte at 12h
.l:	tst.b	(-$12,a4)
	beq.s	.w
	addq.w	#1,d3
	subq.l	#1,a4
	subq.w	#1,d1
	bne.s	.l
.w:	lea	(-$12,a4),a0
	bsr	sw_log
	move.b	d0,(a0)
	movea.l	(sp)+,a4
	POPW	d3
	move.w	d3,d0
	POPW	d7
	rts
r1_1a6:	movea.l	(sp)+,a4		; +231A6: BL into DI's first free byte at 12h
	POPW	d3
	move.w	#4,d1
.l:	tst.b	(-$12,a0)
	beq.s	.w
	addq.w	#1,d6
	subq.l	#1,a0
	subq.w	#1,d1
	bne.s	.l
.w:	lea	(-$12,a0),a0
	bsr	sw_log
	move.b	d3,(a0)
	POPW	d7
	rts

; the log of the resolver's writes since the checkpoint: the byte at (a0) and
; its address; sw_log2 the word at (a0). d7 clobbered
sw_log2:
	addq.l	#1,a0
	bsr.s	sw_log
	subq.l	#1,a0
sw_log:	move.l	a4,-(sp)
	movea.l	sw_logp,a4
	cmpa.l	#sw_logend,a4
	bcc	sw_s23192
	move.l	a0,(a4)+
	move.b	(a0),(a4)+
	addq.l	#1,a4
	move.l	a4,sw_logp
	movea.l	(sp)+,a4
	rts

; the plane test met: the writes undone, the state at the checkpoint's call
; site, out at that exit
sw_back:
	movea.l	sw_logp,a0
	bra.s	.t
.u:	subq.l	#6,a0
	movea.l	(a0),a4
	move.b	4(a0),(a4)
.t:	cmpa.l	#sw_logbuf,a0
	bne.s	.u
	lea	sw_ck,a0
	movem.l	(a0),d0-d3/d6/a2/a4/sp
	move.l	CK_ST(a0),1(a2)
	move.l	CK_ST+4(a0),5(a2)
	move.w	CK_X(a0),d7
	cmp.w	#4,d7
	bne.s	.n4
	move.w	CK_36(a0),($7ffe-$2f36,a3)	; (exit 4 only: CKPT4)
	clr.b	($7fff-$2f3d,a3)		; (0 at +22C95: CKPT4)
.n4:
	subq.w	#1,d7
	beq.s	sw_x1
	subq.w	#1,d7
	beq.s	sw_x2
	subq.w	#1,d7
	beq.s	sw_x3
	subq.w	#1,d7
	beq.s	sw_x4
sw_x5:	; exit 5, the call at +22CC5: CMP AX,FFFFh equal
	move.b	#4,G_FL+1(a6)
	clr.b	G_PF(a6)
	clr.b	G_AF(a6)
	moveq	#7,d7
	bra	sw_out
sw_x1:	; exit 1, the call at +22893: CMP AX,FFFFh equal
	move.b	#4,G_FL+1(a6)
	clr.b	G_PF(a6)
	clr.b	G_AF(a6)
	moveq	#3,d7
	bra	sw_out
sw_x2:	; exit 2, the call at +22BDB: TEST BYTE [2F3Ch],FFh, SF clear
	move.b	($7fff-$2f3c,a3),d7
	move.b	d7,G_PF(a6)
	clr.b	G_AF(a6)
	tst.b	d7
	CCRFL
	moveq	#4,d7
	bra	sw_out
sw_x3:	; exit 3, the call at +22C43: OR AX,AX, not 0
	move.b	d0,G_PF(a6)
	clr.b	G_AF(a6)
	tst.w	d0
	CCRFL
	moveq	#5,d7
	bra	sw_out
sw_x4:	; exit 4, the call at +22C95: CMP WORD [2F38h],-1, not equal
	move.w	d5,d7
	move.l	d6,-(sp)
	move.w	d7,d6
	addq.w	#1,d6			; the result
	move.b	d6,G_PF(a6)
	eor.b	d7,d6
	eor.b	#$ff,d6
	move.b	d6,G_AF(a6)
	move.l	(sp)+,d6
	cmp.w	#-1,d7
	CCRFL
	moveq	#6,d7
	bra	sw_out

sw_s2269C:
	move.l	#$2269c-IPB,d7
	bra	sw_stop
sw_s22640:
	move.l	#$22640-IPB,d7
	bra	sw_stop
sw_s22698:
	move.l	#$22698-IPB,d7
	bra	sw_stop
sw_s22741:
	move.l	#$22741-IPB,d7
	bra	sw_stop
sw_s2274E:
	move.l	#$2274e-IPB,d7
	bra	sw_stop
sw_s22780:
	move.l	#$22780-IPB,d7
	bra	sw_stop
sw_s22F2C:
	move.l	#$22f2c-IPB,d7
	bra	sw_stop
sw_s22F81:
	move.l	#$22f81-IPB,d7
	bra	sw_stop
sw_s23117:
	move.l	#$23117-IPB,d7
	bra	sw_stop
sw_s23192:
	move.l	#$23192-IPB,d7
	bra	sw_stop

	section	.bss,bss

sw_bg16:	ds.l	1		; the background segment * 16
sw_enda:	ds.l	1		; the lists' ends, host addresses (at each entry)
sw_endb:	ds.l	1
sw_vlo:	ds.l	1		; the line's marks: their first byte (10000h: none)
sw_vhi:	ds.l	1		; one past their last (0: none)
sw_okbg:	ds.l	1		; the background the check passed for, bit 16 set
sw_okmcb:	ds.l	1		; and the MCB's bytes 1 to 4 then
sw_oksig:	ds.b	1		; and its signature
sw_bgseg:	ds.w	1
sw_entry:	ds.w	1
	cnop	0,4
sw_ck:	ds.l	8		; the checkpoint: d0-d3 d6 a2 a4 sp
	ds.l	2		; CK_ST: the guest's 8 bytes below SP
sw_logp:	ds.l	1		; CK_LOGP: the write log's end
	ds.w	1		; CK_X: its exit
	ds.w	1		; CK_36: [2F36h] (exit 4)
sw_logbuf:	ds.b	6*64		; address, byte, pad
sw_logend:
