; Native compute rows (annotations/hle.csv kind compute; Secret Weapons of the
; Luftwaffe's docs/native-compute.md contract, tools/compute_oracle.py), on the
; generated state-block equates. Owner decision 2026-11-25 (docs/design.md,
; "P8 hand natives").
;
; rt_hle_screen_compare: FRONTEND 1A5E:0119 (FRONTEND.OVL+165D9), the screen
; library's compare-and-copy, for even widths up to 320 pixels. The original compares the source
; rectangle with a copy word by word (REPE CMPSW) and writes each differing
; word to the copy and to the screen. Here: the same stack words, CS:[2] and
; CS:[6]; the copy's range through the EMS guard once (rt_ems_es); longs
; compared in guest address order and each differing word written to the copy
; and the screen; the changed span marked once for a full-width copy, once per
; changed row for a strided copy (rt_vram_mark, D9). Both returns keep the
; original registers and flags: +16685 (d7 = 1) or +166B2 (d7 = 2).
; Other entries decline (d7 = 0) before any mutation: zero, odd or oversized
; widths, height 0 or past 204 (320 x height past
; FFFFh), DF or TF set, SP below 8 or above FFE8h (the frame would wrap), the
; screen segment outside 9001h-AF9Fh (no window of it meets the frame), the
; copy below D001h, the source at D001h or above (its reads would need the
; guard), an offset plus the bytes past 10000h, or any two of the source,
; copy, screen, stack words with the arguments, CS:0002-0007 and the source
; pointer 3A07:5DAA overlapping.
;
; ABI (docs/native-compute.md): d0-d3 AX CX DX BX, d4/d5 SP/BP xor 7FFFh,
; a4/a5 SI/DI, a1/a2/a3 ES/SS/DS bases, a6 TOP (guest byte L at TOP - L);
; d6.l = CS at entry; d6, d7, a0 scratch.

	include	"equates.i"

	xdef	rt_hle_screen_compare
	xref	rt_ems_es
	xref	rt_vram_mark

SAVED	equ	28			; d0-d3/a1/a4/a5
L_CS16	equ	0			; CS * 16
L_SS16	equ	4
L_SP	equ	8
L_BPL	equ	12			; linear SS:BP after the ENTER (SP - 2)
L_N	equ	16			; checked span, 320 * (height - 1) + width
L_SCR	equ	20			; the screen segment, CS:[6]
L_SRC	equ	24
L_SI	equ	28
L_CPY	equ	32			; the copy segment, CS:[2]
L_DI	equ	36
L_P0	equ	40			; the copy's first word's host end
L_WIDTH	equ	44			; words at L_WIDTH and L_ROWS
L_ROWS	equ	46
RNG	equ	48			; NR (lo, hi) linear ranges
NR	equ	7
LOC	equ	RNG+NR*8

; \2.w = the guest word at linear \1 (a data register); a0 its host address + 1
RDW	macro
	move.l	a6,a0
	suba.l	\1,a0
	move.w	-1(a0),\2
	endm
; the guest word at linear \1 = \2.w
WRW	macro
	move.l	a6,a0
	suba.l	\1,a0
	move.w	\2,-1(a0)
	endm
; d7.w = the argument word at [bp+\1]
ARG	macro
	move.l	L_BPL(sp),d7
	add.l	#\1,d7
	RDW	d7,d7
	endm
; d7.l = (\1 + x + 320 * (y & FFh)) & FFFFh, x and y the arguments at [bp+\2], [bp+\3]
GOFF	macro
	ARG	\3
	and.l	#$ff,d7
	mulu.w	#320,d7
	move.l	d7,d3
	ARG	\2
	add.w	d7,d3
	add.w	\1,d3
	moveq	#0,d7
	move.w	d3,d7
	endm
; the range [\1, \1 + \2) at RNG + 8 * \3
RANGE	macro
	move.l	\1,RNG+8*\3(sp)
	add.l	\2,\1
	move.l	\1,RNG+8*\3+4(sp)
	endm

	section	.text,code

rt_hle_screen_compare:
	tst.b	G_DF(a6)
	bne	.no
	tst.b	G_TF(a6)
	bne	.no
	movem.l	d0-d3/a1/a4/a5,-(sp)
	lea	-LOC(sp),sp
	lsl.l	#4,d6
	move.l	d6,L_CS16(sp)
	moveq	#0,d7
	move.w	G_SS(a6),d7
	lsl.l	#4,d7
	move.l	d7,L_SS16(sp)
	moveq	#0,d2
	move.w	d4,d2
	eori.w	#$7fff,d2
	cmp.l	#8,d2
	bcs	.decline
	cmp.l	#$ffe8,d2
	bhi	.decline
	move.l	d2,L_SP(sp)
	add.l	d2,d7
	subq.l	#2,d7
	move.l	d7,L_BPL(sp)
	ARG	$12			; width
	tst.w	d7
	beq	.decline
	cmp.w	#320,d7
	bhi	.decline
	btst	#0,d7
	bne	.decline
	move.w	d7,L_WIDTH(sp)
	ARG	$14			; height
	tst.w	d7
	beq	.decline
	cmp.w	#204,d7
	bhi	.decline
	move.w	d7,L_ROWS(sp)
	subq.w	#1,d7
	mulu.w	#320,d7
	add.w	L_WIDTH(sp),d7
	move.l	d7,L_N(sp)
	ARG	$16			; the screen: (arg >> 4) + CS:[4]
	lsr.w	#4,d7
	move.w	d7,d3
	move.l	L_CS16(sp),d7
	addq.l	#4,d7
	RDW	d7,d7
	add.w	d7,d3
	cmp.w	#$9001,d3
	bcs	.decline
	cmp.w	#$afa0,d3
	bcc	.decline
	and.l	#$ffff,d3
	move.l	d3,L_SCR(sp)
	move.l	#(LOADSEG+$3a07)*16+$5daa,d7	; the source's far pointer
	RDW	d7,d1
	move.w	-3(a0),d7		; its segment
	cmp.w	#$d001,d7
	bcc	.decline
	and.l	#$ffff,d7
	move.l	d7,L_SRC(sp)
	GOFF	d1,$e,$10
	move.l	d7,L_SI(sp)
	add.l	L_N(sp),d7
	cmp.l	#$10000,d7
	bhi	.decline
	ARG	6			; the copy's far pointer
	move.w	d7,d1
	ARG	8
	cmp.w	#$d001,d7
	bcs	.decline
	and.l	#$ffff,d7
	move.l	d7,L_CPY(sp)
	GOFF	d1,$a,$c
	move.l	d7,L_DI(sp)
	add.l	L_N(sp),d7
	cmp.l	#$10000,d7
	bhi	.decline
	; the linear ranges: no two may overlap
	move.l	L_N(sp),d1
	move.l	L_SRC(sp),d0
	lsl.l	#4,d0
	add.l	L_SI(sp),d0
	RANGE	d0,d1,0			; the source
	move.l	L_CPY(sp),d0
	lsl.l	#4,d0
	add.l	L_DI(sp),d0
	RANGE	d0,d1,1			; the copy
	move.l	L_SCR(sp),d0
	lsl.l	#4,d0
	add.l	L_DI(sp),d0
	RANGE	d0,d1,2			; the screen
	move.l	L_SS16(sp),d0
	add.l	L_SP(sp),d0
	subq.l	#8,d0
	moveq	#8,d1
	RANGE	d0,d1,3			; the stack words written
	addq.l	#4,d0
	moveq	#$14,d1
	RANGE	d0,d1,4			; the arguments [bp+6] to [bp+17h]
	move.l	L_CS16(sp),d0
	addq.l	#2,d0
	moveq	#6,d1
	RANGE	d0,d1,5			; CS:0002-0007
	move.l	#(LOADSEG+$3a07)*16+$5daa,d0
	moveq	#4,d1
	RANGE	d0,d1,6			; the source's far pointer
	lea	RNG(sp),a0
	moveq	#NR-2,d6
.outer:	movem.l	(a0)+,d0-d1
	movea.l	a0,a1
	move.w	d6,d2
.inner:	move.l	(a1)+,d3
	move.l	(a1)+,d7
	cmp.l	d1,d3
	bcc.s	.apart			; it starts at or past the end
	cmp.l	d0,d7
	bhi	.decline		; and ends past the start
.apart:	dbra	d2,.inner
	dbra	d6,.outer

	; handled: from here the original's effects, in its order
	movem.l	LOC(sp),d0-d3		; the entry's AX CX DX BX
	move.l	L_SS16(sp),d6
	add.l	L_SP(sp),d6
	subq.l	#2,d6			; ENTER: BP
	move.w	d5,d7
	eori.w	#$7fff,d7
	WRW	d6,d7
	subq.l	#2,d6			; PUSH DS
	move.w	G_DS(a6),d7
	WRW	d6,d7
	subq.l	#2,d6			; PUSH SI
	move.l	LOC+20(sp),d7
	WRW	d6,d7
	subq.l	#2,d6			; PUSH DI
	move.l	LOC+24(sp),d7
	WRW	d6,d7
	move.l	L_CS16(sp),d6
	addq.l	#6,d6
	move.l	L_SCR(sp),d7
	WRW	d6,d7			; CS:[6]
	subq.l	#4,d6
	move.l	L_CPY(sp),d7
	WRW	d6,d7			; CS:[2]
	; ES = the copy: its plain base, then the guard over the copy's bytes
	move.w	d7,G_ES(a6)
	lsl.l	#4,d7
	lea	-$7fff(a6),a1
	suba.l	d7,a1
	move.l	L_DI(sp),d7
	move.l	L_N(sp),d6
	jsr	rt_ems_es
	move.l	L_DI(sp),d7
	adda.l	#$8000,a1
	suba.l	d7,a1			; the copy's first word's host end
	move.l	a1,L_P0(sp)
	move.l	L_SCR(sp),d2
	lsl.l	#4,d2
	add.l	d7,d2
	neg.l	d2
	add.l	a6,d2
	addq.l	#1,d2			; the screen's first word's host end
	sub.l	a1,d2			; screen - copy
	move.l	L_SRC(sp),d7
	lsl.l	#4,d7
	add.l	L_SI(sp),d7
	movea.l	a6,a0
	suba.l	d7,a0
	addq.l	#1,a0			; the source's first word's host end
	cmp.w	#320,L_WIDTH(sp)
	bne	.strided
	move.l	L_N(sp),d0		; AX: the MUL's low word while no word differs
	move.l	d0,d1
	lsr.l	#2,d1
	subq.l	#1,d1			; longs - 1
	suba.l	a4,a4			; the first word written: none
	bsr	.longs
	bsr	.mark
	move.l	L_CPY(sp),d2		; DX = CS:[2]
	move.l	L_SCR(sp),d3		; BX = CS:[6]
	; REPE CMPSW's equal compare or OR CX,CX: ZF, CF clear.
	move.b	#4,G_FL+1(a6)
	moveq	#2,d7			; resume at +166B2
	bra	.return

.strided:
	moveq	#0,d3
	move.w	#320,d3
	sub.w	L_WIDTH(sp),d3		; gap between the rows in both buffers
.row:
	moveq	#0,d0			; AX: AND AX,1, then the last differing word
	suba.l	a4,a4
	move.w	L_WIDTH(sp),d1
	lsr.w	#2,d1
	subq.w	#1,d1
	bmi.s	.tail
	bsr.s	.longs
.tail:
	btst	#1,L_WIDTH+1(sp)
	beq.s	.row_mark
	move.w	-(a0),d6
	cmp.w	-(a1),d6
	beq.s	.row_mark
	move.w	d6,(a1)
	move.w	d6,(a1,d2.l)
	move.w	d6,d0
	movea.l	a1,a5
	cmpa.w	#0,a4
	bne.s	.row_mark
	movea.l	a5,a4
.row_mark:
	move.l	a0,-(sp)
	bsr	.mark_row
	movea.l	(sp)+,a0
	suba.l	d3,a0
	suba.l	d3,a1
	subq.w	#1,L_ROWS(sp)
	bne.s	.row
	; DEC DX: ZF, PF, no SF/OF/AF. CF comes from the preceding ADD SI,BX.
	moveq	#0,d7
	move.w	L_SI+2(sp),d7
	add.w	L_N+2(sp),d7		; 16-bit SI after the last compare
	add.l	d3,d7			; carry out of the guest's final word add
	swap	d7
	or.b	#4,d7
	move.b	d7,G_FL+1(a6)
	moveq	#0,d2			; DX
	moveq	#1,d7			; resume at +16685
	bra	.return

; Compare one contiguous run in guest word order. The caller sets d1 to
; the number of longs minus one, and may follow it with a single word.
.longs:
.loop:	move.l	-(a0),d6
	cmp.l	-(a1),d6
	bne.s	.diff
.next:	dbra	d1,.loop
	rts
.diff:	move.l	(a1),d7
	cmp.w	d6,d7			; the long's low word: the first in guest order
	beq.s	.high
	move.w	d6,2(a1)
	move.w	d6,2(a1,d2.l)
	move.w	d6,d0
	lea	2(a1),a5
	cmpa.w	#0,a4
	bne.s	.high
	movea.l	a5,a4
.high:	swap	d6
	swap	d7
	cmp.w	d6,d7
	beq.s	.next
	move.w	d6,(a1)
	move.w	d6,(a1,d2.l)
	move.w	d6,d0
	movea.l	a1,a5
	cmpa.w	#0,a4
	bne.s	.next
	movea.l	a5,a4
	bra.s	.next

; Both paths mark the span between their first and last stored words.
; The row path preserves a0, the source pointer, above its BSR.
.mark_row:
	lea	8(sp),a0
	bra.s	.mark_span
.mark:
	lea	4(sp),a0
.mark_span:
	cmpa.w	#0,a4
	beq.s	.marked
	move.l	a4,d6
	sub.l	a5,d6
	addq.l	#2,d6
	move.l	L_P0(a0),d7
	subq.l	#2,d7
	sub.l	a4,d7
	add.l	L_DI(a0),d7
	move.l	L_SCR(a0),a0
	suba.l	#$a000,a0		; the segment's distance from A000h
	move.l	a0,d1
	lsl.l	#4,d1
	movea.l	d1,a0
	jsr	rt_vram_mark
.marked:
	rts
.return:
	moveq	#0,d1			; CX
	move.l	L_CPY(sp),d6
	lsl.l	#4,d6
	lea	-$7fff(a6),a1		; ES = DX, its plain base
	suba.l	d6,a1
	clr.b	G_PF(a6)
	clr.b	G_AF(a6)
	lea	LOC(sp),sp
	movem.l	20(sp),a4/a5		; SI DI as at the entry
	lea	SAVED(sp),sp
	rts
.decline:
	lea	LOC(sp),sp
	movem.l	(sp)+,d0-d3/a1/a4/a5
.no:	moveq	#0,d7
	rts
