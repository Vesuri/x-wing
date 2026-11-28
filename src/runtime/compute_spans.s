; Native compute rows (annotations/hle.csv kind compute, resume continue; Secret
; Weapons of the Luftwaffe's docs/native-compute.md contract, tools/compute_oracle.py),
; on the generated state-block equates. Owner decision 2026-11-25 (docs/design.md,
; "P8 hand natives"): FLIGHT's span sorts, the two bubble sorts in FLIGHT.OVL+22541's
; frame setup, replaced by a stable sort with the same comparator.
;
; rt_hle_span_sort4: FLIGHT.OVL+2269C..+226CC, to its continuation at +226CE. The
; records from DS:3F1Ch to BP, four bytes each (a word, then a pointer word), sorted
; by the word at ES:pointer, unsigned, ascending: a pass swaps two adjacent records
; when the first's key is above the second's and the passes repeat until one swaps
; none.
; rt_hle_span_sort3: FLIGHT.OVL+2274E..+2277E, to its continuation at +22780. The
; records from DS:39DCh to SI, three bytes each (a byte, then a pointer word), the
; same way.
;
; Bubble sorting with a strict comparison is stable from any state, a later pass's
; entry included, so its result is the stable sort of the records as they stand: here
; an insertion sort in place, moving each record past the keys above its own, with the
; keys read once into KEYS. The registers as the original's last pass leaves them,
; which swaps none: BX the first record offset past the end (at least one step past
; the first), DI the last record's pointer (with fewer than two records the word
; after the first's byte or word, as the original loads it before its first step),
; AX the next to last record's key (fewer than two: unchanged), DH 0; the flags of
; OR DH,DH (ZF, PF; CF OF SF clear, AF 0, undefined after the OR).
;
; Declined (d7 = 0) before any write: TF set; DS at A000h or above; the end below
; the first record or not a whole record past it; more records than KEYS holds; the
; records past A0000h; a pointer FFFFh (the key word would wrap its segment), a key
; word at 9FFFFh or above (a key in the EMS frame included, which the generated code
; guards) or meeting the records (the swaps would change it).
;
; ABI (docs/native-compute.md): d0-d3 AX CX DX BX, d4/d5 SP/BP xor 7FFFh,
; a4/a5 SI/DI, a1/a2/a3 ES/SS/DS bases, a6 TOP (guest byte L at TOP - L);
; d6.l = CS at entry; d6, d7, a0 scratch.

	include	"equates.i"

	xdef	rt_hle_span_sort4
	xdef	rt_hle_span_sort3

NMAX	equ	448			; KEYS: records at most (39DCh..3F1Bh: 448 of three bytes)

	section	.text,code

rt_hle_span_sort4:
	tst.b	G_TF(a6)
	bne.s	span_no
	movem.l	d1-d4/a2,-(sp)
	move.w	d5,d2
	eori.w	#$7fff,d2		; BP: the end
	move.w	#$3f1c,d1
	moveq	#4,d3
	moveq	#2,d4
	bsr	span_sort
	bra.s	span_out

rt_hle_span_sort3:
	tst.b	G_TF(a6)
	bne.s	span_no
	movem.l	d1-d4/a2,-(sp)
	move.w	a4,d2			; SI: the end
	move.w	#$39dc,d1
	moveq	#3,d3
	moveq	#1,d4
	bsr	span_sort

span_out:
	tst.l	d7
	beq.s	.d
	move.w	d1,d3			; BX
	movea.w	d2,a5			; DI
	movem.l	(sp)+,d1-d2		; CX, DX
	addq.l	#4,sp			; BX's entry value
	move.l	(sp)+,d4
	movea.l	(sp)+,a2
	and.w	#$00ff,d2		; DH 0
	move.b	#4,G_FL+1(a6)		; OR DH,DH: ZF; CF OF SF clear
	clr.b	G_PF(a6)		; the result byte 0: PF
	clr.b	G_AF(a6)
	moveq	#1,d7			; the continuation
	rts
.d:	movem.l	(sp)+,d1-d4/a2
span_no:
	moveq	#0,d7
	rts

; d1.w the first record's offset, d2.w the end, d3 the record size, d4 the pointer's
; displacement in a record. Returns d7 = 0 (declined, nothing written) or d7 = 1 with
; d0 AX, d1 BX, d2 DI. Uses d1-d4 d6 a0 a2; keeps d5 a3 a4.
span_sort:
	moveq	#0,d6
	move.w	G_DS(a6),d6
	cmp.w	#$a000,d6
	bcc	.no
	lsl.l	#4,d6			; DS * 16
	moveq	#0,d7
	move.w	G_ES(a6),d7
	lsl.l	#4,d7
	movea.l	d7,a2			; ES * 16
	sub.w	d1,d2			; the end - the first
	bcs	.no
	and.l	#$ffff,d2
	divu.w	d3,d2
	swap	d2
	tst.w	d2
	bne	.no			; not whole records
	swap	d2			; d2: the count
	cmp.w	#NMAX,d2
	bhi	.no
	move.l	d1,-(sp)		; the first record's offset
	and.l	#$ffff,d1
	add.l	d6,d1			; the first record, linear
	moveq	#0,d7
	move.w	d2,d7
	mulu.w	d3,d7
	add.l	d1,d7			; the records' end, linear
	cmp.l	#$a0000,d7
	bhi	.no1
	movem.l	d0/d5/a3-a4,-(sp)
	; the keys, each checked: d6 the record's host address, d5 its index
	lea	KEYS,a3
	move.l	a6,d6
	sub.l	d1,d6
	moveq	#0,d5
	bra.s	.k1
.k0:	movea.l	d6,a0
	suba.l	d4,a0
	moveq	#0,d0
	move.w	-1(a0),d0		; the pointer
	cmp.w	#$ffff,d0
	beq	.kn
	add.l	a2,d0			; its key word, linear
	cmp.l	#$9ffff,d0
	bcc	.kn
	movea.l	d0,a4
	addq.l	#1,d0
	cmp.l	d1,d0
	bcs.s	.k2			; it ends below the records
	cmpa.l	d7,a4
	bcs	.kn			; and starts below their end
.k2:	movea.l	a6,a0
	suba.l	a4,a0
	move.w	-1(a0),(a3)+
	sub.l	d3,d6
	addq.w	#1,d5
.k1:	cmp.w	d2,d5
	bcs.s	.k0
	; the insertion sort: d5 i, d6 record i's host address, a3 KEYS + 2(i - 1)
	moveq	#1,d5
	move.l	a6,d6
	sub.l	d1,d6
	sub.l	d3,d6
	lea	KEYS,a3
	bra.s	.s4
.s0:	move.w	2(a3),d7		; key i
	cmp.w	(a3),d7
	bcc.s	.s3			; not below key i - 1: in place
	movea.l	d6,a0
	cmp.w	#4,d3
	bne.s	.r3
	move.l	-3(a0),d0		; record i
	bra.s	.r4
.r3:	moveq	#0,d0
	move.b	(a0),d0
	swap	d0
	move.w	-2(a0),d0		; record i: its byte << 16 | its word
.r4:	movea.l	a3,a4			; key j, j = i - 1
.s1:	adda.l	d3,a0			; record j, moved to j + 1 (d3 below it)
	cmp.w	#4,d3
	bne.s	.m3
	move.l	-3(a0),-7(a0)
	bra.s	.m4
.m3:	move.b	(a0),-3(a0)
	move.w	-2(a0),-5(a0)
.m4:	move.w	(a4),2(a4)
	cmpa.l	#KEYS,a4
	beq.s	.s2			; j = 0
	cmp.w	-2(a4),d7
	bcc.s	.s2			; key j - 1 not above key i
	subq.l	#2,a4
	bra.s	.s1
.s2:	cmp.w	#4,d3			; record i to j's place
	bne.s	.w3
	move.l	d0,-3(a0)
	bra.s	.w4
.w3:	move.w	d0,-2(a0)
	swap	d0
	move.b	d0,(a0)
.w4:	move.w	d7,(a4)
.s3:	addq.l	#2,a3
	sub.l	d3,d6
	addq.w	#1,d5
.s4:	cmp.w	d2,d5
	bcs	.s0
	movem.l	(sp)+,d0/d5/a3-a4
	; AX: the next to last key (fewer than two records: unchanged)
	cmp.w	#2,d2
	bcs.s	.a1
	lea	KEYS,a0
	move.w	d2,d7
	subq.w	#2,d7
	add.w	d7,d7
	move.w	(a0,d7.w),d0
.a1:	move.w	d2,d7			; the steps: the count, at least one
	bne.s	.a2
	moveq	#1,d7
.a2:	mulu.w	d3,d7
	move.l	(sp)+,d1		; the first record's offset
	add.w	d4,d1
	add.w	d7,d1			; BX: the first + the displacement + the steps
	move.w	d1,d2
	sub.w	d3,d2			; DI's word: the last record's pointer
	moveq	#0,d6
	move.w	G_DS(a6),d6
	lsl.l	#4,d6
	and.l	#$ffff,d2
	add.l	d2,d6
	movea.l	a6,a0
	suba.l	d6,a0
	move.w	-1(a0),d2
	moveq	#1,d7
	rts
.kn:	movem.l	(sp)+,d0/d5/a3-a4
.no1:	addq.l	#4,sp
.no:	moveq	#0,d7
	rts

	section	.bss,bss
KEYS:	ds.w	NMAX
