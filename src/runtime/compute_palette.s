; RGB palette spans inside FRONTEND's copy and comparison. The translated
; callers keep the resource locks, range setup and releases. This fast path
; admits whole in-bounds spans in conventional data memory. The translated
; loops also handle clipping, wrapped addresses and EMS-backed palettes.

	include	"equates.i"
	section	.text,code
	xdef	rt_hle_palette_copy
	xdef	rt_hle_palette_compare

P_BYTES		equ	0
P_COUNT		equ	4
P_STEP		equ	8
P_SOURCE		equ	12
P_STACK		equ	16
P_SRC_DESC	equ	20
P_DST_DESC	equ	24
P_SRC_INDEX	equ	28
P_DST_INDEX	equ	32
P_SRC_OFF	equ	36
P_DST_OFF	equ	40
P_DST_DELTA	equ	44
P_LOC		equ	48
P_AX		equ	P_LOC
P_CX		equ	P_LOC+4
P_DX		equ	P_LOC+8
P_BX		equ	P_LOC+12
P_SP		equ	P_LOC+16
P_ES		equ	P_LOC+24
P_SI		equ	P_LOC+36
P_DI		equ	P_LOC+40

; d0 segment, d1 offset, d2 byte length. d1 becomes the linear start;
; a0 is the host pointer just above the first byte.
PAL_WINDOW	macro
	cmp.l	#$32d4,d0
	bcs	pal_decline
	cmp.l	#$9000,d0
	bhi	pal_decline
	move.l	d1,d7
	add.l	d2,d7
	cmp.l	#$10000,d7
	bhi	pal_decline
	lsl.l	#4,d0
	add.l	d0,d1
	lea	-DRV_DS_SLOT(a6),a0
	moveq	#0,d6
	move.w	-1(a0),d6
	lsl.l	#4,d6
	move.l	d6,d7
	add.l	#$10000,d7
	cmp.l	d7,d1
	bcc.s	.apart\@
	move.l	d1,d7
	add.l	d2,d7
	cmp.l	d6,d7
	bhi	pal_decline
.apart\@:
	lea	1(a6),a0
	suba.l	d1,a0
	endm

; Low colour in d3. Validate the entire interval against the descriptor;
; return its first colour relative to the descriptor's lower index in d3.
PAL_BOUNDS	macro
	moveq	#0,d0
	move.w	-\1(a3),d0
	moveq	#0,d1
	move.w	-\2(a3),d1
	moveq	#$38,d2
	PAL_WINDOW
	move.l	d1,\3(a2)
	moveq	#0,d2
	move.w	-$36(a0),d2
	cmp.l	d2,d3
	bcs	pal_decline
	move.l	d3,d7
	add.l	P_COUNT(a2),d7
	subq.l	#1,d7
	cmp.w	-$38(a0),d7
	bgt	pal_decline
	cmp.l	#255,d7
	bhi	pal_decline
	sub.l	d2,d3
	endm

; Reject intersection between [d1,d2) and [d6,d7).
PAL_APART	macro
	cmp.l	d7,d1
	bcc.s	.apart\@
	cmp.l	d6,d2
	bhi	pal_decline
.apart\@:
	endm

PAL_ENTER	macro
	tst.b	G_TF(a6)
	bne	pal_no
	move.w	d5,d7
	eori.w	#$7fff,d7
	cmp.w	#\1,d7
	bcs	pal_no
	cmp.w	#$ffea,d7
	bhi	pal_no
	movem.l	d0-d5/a1-a5,-(sp)
	lea	-P_LOC(sp),sp
	lea	-1(a2,d5.w),a3
	movea.l	sp,a2
	endm

; Palette copy at +0616D. Compute the lowest colour and number of entries
; in the chosen direction, then copy non-overlapping spans as native longs.
rt_hle_palette_copy:
	tst.b	G_DF(a6)
	bne	pal_no
	PAL_ENTER	$1c
	move.w	P_SP+2(a2),d0
	eori.w	#$7fff,d0
	move.w	P_LOC+22(a2),d1		; biased BP
	eori.w	#$7fff,d1
	sub.w	#$1a,d1
	cmp.w	d1,d0
	bne	pal_decline
	moveq	#0,d4
	move.w	$e(a3),d4
	moveq	#0,d5
	move.w	2(a3),d5
	moveq	#0,d3
	move.w	-$e(a3),d3
	moveq	#0,d0
	move.w	-$10(a3),d0
	add.l	d3,d0
	cmp.l	#256,d0
	bhi	pal_decline
	move.w	4(a3),d7
	move.w	d7,P_STEP(a2)
	cmp.w	#1,d7
	beq.s	.forward
	cmp.w	#-1,d7
	bne	pal_decline
	cmp.l	d0,d4
	bcc	pal_decline
	sub.l	d3,d4
	bcs	pal_decline
	sub.l	d4,d5
	bcs	pal_decline
	addq.l	#1,d4
	bra.s	.indices
.forward:
	sub.l	d4,d0
	bls	pal_decline
	cmp.l	d3,d4
	bcs	pal_decline
	move.l	d0,d4
.indices:
	move.l	d4,P_COUNT(a2)
	move.l	d4,d0
	add.l	d0,d0
	add.l	d4,d0
	move.l	d0,P_BYTES(a2)
	move.l	d3,d0
	cmp.w	#-1,P_STEP(a2)
	beq.s	.store_indices
	add.l	d4,d0
	subq.l	#1,d0
.store_indices:
	move.l	d0,P_SRC_INDEX(a2)
	sub.l	d3,d0
	add.l	d5,d0
	move.l	d0,P_DST_INDEX(a2)
	PAL_BOUNDS	$c,$a,P_SRC_DESC
	move.l	d3,d1
	add.l	d1,d1
	add.l	d3,d1
	moveq	#0,d0
	move.w	$12(a3),d0
	add.l	d0,d1
	move.l	d1,P_SRC_OFF(a2)
	moveq	#0,d0
	move.w	$10(a3),d0
	move.l	P_BYTES(a2),d2
	PAL_WINDOW
	move.l	d1,P_SOURCE(a2)
	movea.l	a0,a4
	move.l	d5,d3
	PAL_BOUNDS	8,6,P_DST_DESC
	move.l	d3,P_DST_DELTA(a2)
	move.l	d3,d1
	add.l	d1,d1
	add.l	d3,d1
	moveq	#0,d0
	move.w	$16(a3),d0
	add.l	d0,d1
	move.l	d1,P_DST_OFF(a2)
	moveq	#0,d0
	move.w	$14(a3),d0
	move.l	P_BYTES(a2),d2
	PAL_WINDOW
	movea.l	a0,a5
	add.l	d1,d2
	move.l	P_SOURCE(a2),d6
	move.l	d6,d7
	add.l	P_BYTES(a2),d7
	PAL_APART
	move.l	P_SRC_DESC(a2),d6
	move.l	d6,d7
	add.l	#$38,d7
	PAL_APART
	move.l	P_DST_DESC(a2),d6
	move.l	d6,d7
	add.l	#$38,d7
	PAL_APART
	moveq	#0,d6
	move.w	G_SS(a6),d6
	lsl.l	#4,d6
	move.l	d6,d7
	add.l	#$10000,d7
	moveq	#0,d0
	move.w	P_SP+2(a2),d0
	eori.w	#$7fff,d0
	cmp.w	#2,d0
	bcs	pal_decline
	add.l	d0,d6
	subq.l	#2,d6
	move.l	d6,P_STACK(a2)
	PAL_APART
	move.l	P_SOURCE(a2),d1
	move.l	d1,d2
	add.l	P_BYTES(a2),d2
	PAL_APART
	move.l	P_STACK(a2),d1
	move.l	d1,d2
	addq.l	#2,d2
	move.l	P_SRC_DESC(a2),d6
	move.l	d6,d7
	add.l	#$38,d7
	PAL_APART
	move.l	P_DST_DESC(a2),d6
	move.l	d6,d7
	add.l	#$38,d7
	PAL_APART

	move.l	P_BYTES(a2),d2
	move.l	d2,d0
	lsr.l	#2,d0
	beq.s	.tail
	subq.w	#1,d0
.long:	move.l	-(a4),-(a5)
	dbra	d0,.long
.tail:	and.w	#3,d2
	beq.s	.copied
	subq.w	#1,d2
.byte:	move.b	-(a4),-(a5)
	dbra	d2,.byte
.copied:
	move.l	P_SRC_INDEX(a2),d0
	add.w	P_STEP(a2),d0
	move.w	d0,$e(a3)
	move.l	P_DST_INDEX(a2),d1
	add.w	P_STEP(a2),d1
	move.w	d1,2(a3)
	move.w	G_DS(a6),d1
	move.l	a6,a0
	suba.l	P_STACK(a2),a0
	move.w	d1,-1(a0)		; the original PUSH DS below SP
	move.w	$10(a3),P_DX+2(a2)
	move.w	$14(a3),d2
	move.w	d2,G_ES(a6)
	bsr	pal_es_base
	move.l	P_DST_DELTA(a2),d3
	moveq	#3,d1
	cmp.w	#1,P_STEP(a2)
	bne.s	.backward
	add.l	P_COUNT(a2),d3
	subq.l	#1,d3
	move.l	P_BYTES(a2),d1
	move.w	d0,P_AX+2(a2)
	bsr	pal_equal_flags
	bra.s	.regs
.backward:
	move.w	-$e(a3),d2
	move.w	d2,P_AX+2(a2)
	sub.w	d2,d0
	move.w	ccr,d7
	and.b	#$f,d7
	move.b	d7,G_FL+1(a6)
	move.b	d0,G_PF(a6)
	and.b	#$f,d2
	sne	d7
	and.b	#$10,d7
	move.b	d7,G_AF(a6)
.regs:	move.w	d3,P_CX+2(a2)
	move.l	d3,d7
	add.l	d3,d3
	add.l	d7,d3
	move.w	d3,P_BX+2(a2)
	add.w	d1,P_SRC_OFF+2(a2)
	add.w	d1,P_DST_OFF+2(a2)
	move.w	P_SRC_OFF+2(a2),P_SI+2(a2)
	move.w	P_DST_OFF+2(a2),P_DI+2(a2)
	bra	pal_accept

; Palette equality at +06342. Read both pointers in host order up to and
; including the first differing triple. The original tests all three bytes
; of that triple before leaving, so both indexes advance through it.
rt_hle_palette_compare:
	PAL_ENTER	$28
	cmp.w	#1,$16(a3)
	bne	pal_decline
	moveq	#0,d3
	move.w	P_CX+2(a2),d3
	moveq	#0,d4
	move.w	$28(a3),d4
	cmp.l	#256,d4
	bhi	pal_decline
	sub.l	d3,d4
	bls	pal_decline
	move.l	d4,P_COUNT(a2)
	move.l	d4,d0
	add.l	d0,d0
	add.l	d4,d0
	move.l	d0,P_BYTES(a2)
	PAL_BOUNDS	$c,$a,P_SRC_DESC
	moveq	#0,d0
	move.w	$12(a3),d0
	moveq	#0,d1
	move.w	a5,d1
	move.l	P_BYTES(a2),d2
	PAL_WINDOW
	movea.l	a0,a5
	move.l	d1,P_SOURCE(a2)
	moveq	#0,d3
	move.w	$c(a3),d3
	PAL_BOUNDS	8,6,P_DST_DESC
	moveq	#0,d0
	move.w	$e(a3),d0
	moveq	#0,d1
	move.w	a4,d1
	move.l	P_BYTES(a2),d2
	PAL_WINDOW
	movea.l	a0,a4
	move.l	a6,d6
	sub.l	a3,d6
	sub.l	#$29,d6
	move.l	d6,d7
	add.l	#$3c,d7
	add.l	d1,d2
	PAL_APART
	move.l	P_SOURCE(a2),d1
	move.l	d1,d2
	add.l	P_BYTES(a2),d2
	PAL_APART
	move.l	P_SRC_DESC(a2),d1
	move.l	d1,d2
	add.l	#$38,d2
	PAL_APART
	move.l	P_DST_DESC(a2),d1
	move.l	d1,d2
	add.l	#$38,d2
	PAL_APART
	move.l	P_COUNT(a2),d1
	move.l	d1,d3
	subq.w	#1,d1
.next:	move.w	-(a4),d7
	cmp.w	-(a5),d7
	bne.s	.different
	move.b	-(a4),d7
	cmp.b	-(a5),d7
	dbne	d1,.next
	beq.s	.same
.different:
	subq.w	#1,d1
	clr.w	$16(a3)
.same:	subq.w	#1,d3
	sub.w	d1,d3
	add.w	d3,P_CX+2(a2)
	add.w	d3,$c(a3)
	move.w	d3,d1
	add.w	d1,d1
	add.w	d3,d1
	add.w	d1,P_DI+2(a2)
	add.w	d1,P_SI+2(a2)
	move.w	-6(a3),P_BX+2(a2)
	move.w	$e(a3),P_AX+2(a2)
	move.w	$12(a3),d2
	move.w	d2,G_ES(a6)
	bsr.s	pal_es_base
	bsr.s	pal_equal_flags
pal_accept:
	moveq	#1,d7
	bra.s	pal_return
pal_decline:
	moveq	#0,d7
pal_return:
	lea	P_LOC(sp),sp
	movem.l	(sp)+,d0-d5/a1-a5
	rts
pal_no:	moveq	#0,d7
	rts
pal_es_base:
	and.l	#$ffff,d2
	lsl.l	#4,d2
	lea	-$7fff(a6),a0
	suba.l	d2,a0
	move.l	a0,P_ES(a2)
	rts
pal_equal_flags:
	move.b	#4,G_FL+1(a6)
	clr.b	G_PF(a6)
	clr.b	G_AF(a6)
	rts
