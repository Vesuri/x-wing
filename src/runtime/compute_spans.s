; FLIGHT's span sorts, the two bubble sorts in FLIGHT.OVL+22541's line loop (owner
; decision 2026-11-25, docs/design.md, "P8 hand natives"), replaced by a stable sort
; with the same comparator; called by the line loop's native (span_walk,
; src/runtime/compute_walk.s) at +2269C and +2274E.
;
; +2269C..+226CC: the records from DS:3F1Ch to BP, four bytes each (a word, then a
; pointer word), sorted by the word at ES:pointer, unsigned, ascending: a pass swaps
; two adjacent records when the first's key is above the second's and the passes
; repeat until one swaps none. +2274E..+2277E: the records from DS:39DCh to SI, three
; bytes each (a byte, then a pointer word), the same way.
;
; Bubble sorting with a strict comparison is stable from any state, a later pass's
; entry included, so its result is the stable sort of the records as they stand: here
; an insertion sort in place, moving each record past the keys above its own, with the
; keys read once into KEYS. The registers as the original's last pass leaves them,
; which swaps none: BX the first record offset past the end (at least one step past
; the first), DI the last record's pointer (with fewer than two records the word
; after the first's byte or word, as the original loads it before its first step),
; AX the next to last record's key (fewer than two: unchanged); the caller clears DH.
;
; Declined (d7 = 0) before any write: DS at A000h or above; the end below the first
; record or not a whole record past it; more records than KEYS holds; the records
; past A0000h; a pointer FFFFh (the key word would wrap its segment), a key word at
; 9FFFFh or above (a key in the EMS frame included) or meeting the records (the swaps
; would change it).

	include	"equates.i"

	xdef	span_sort

NMAX	equ	448			; KEYS: records at most (39DCh..3F1Bh: 448 of three bytes)

	section	.text,code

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
	; ES's window (each key word in it) apart from the records and below 9FFFFh
	; (ES * 16 at 90000h at most): only a pointer FFFFh checked per key
	move.l	a2,d0
	cmp.l	#$90000,d0
	bhi.s	.k1
	cmp.l	d7,d0
	bcc.s	.fast			; ES:0 at or past the records' end
	add.l	#$10000,d0
	cmp.l	d1,d0
	bhi.s	.k1			; ES:FFFFh at or past their start: meets them
.fast:	movea.l	a6,a4
	suba.l	a2,a4			; ES:0's host address (ES:k at a4 - k)
	bra.s	.f1
.f0:	movea.l	d6,a0
	suba.l	d4,a0
	moveq	#0,d0
	move.w	-1(a0),d0		; the pointer
	cmp.w	#$ffff,d0
	beq	.kn
	movea.l	a4,a0
	suba.l	d0,a0
	move.w	-1(a0),(a3)+		; its key
	sub.l	d3,d6
	addq.w	#1,d5
.f1:	cmp.w	d2,d5
	bcs.s	.f0
	bra.s	.ins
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
.ins:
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
	; records i - 1 down to j moved up one place, a copy upwards in host memory (record
	; j + 1 lies d3 below record j): a0 the source, a2 the target, each record's low
	; byte; a4 key j, the keys moved with them; the word before KEYS (0) stops the scan
	movea.l	d6,a0
	addq.l	#1,a0			; record i - 1's low byte
	movea.l	a3,a4			; key i - 1
	cmp.w	#4,d3
	bne.s	.t3
	lea	-4(a0),a2		; record i
	move.l	(a2),d0
.l4:	move.w	(a4),2(a4)
	move.l	(a0)+,(a2)+
	cmp.w	-(a4),d7
	bcs.s	.l4			; key j - 1 above key i: on
	move.l	d0,(a2)			; record i to j's place
	bra.s	.t9
.t3:	lea	-3(a0),a2		; record i: its byte << 16 | its word
	moveq	#0,d0
	move.b	2(a2),d0
	swap	d0
	move.w	(a2),d0
.l3:	move.w	(a4),2(a4)
	move.b	(a0)+,(a2)+		; the word's low byte
	move.b	(a0)+,(a2)+		; its high byte
	move.b	(a0)+,(a2)+		; the record's byte
	cmp.w	-(a4),d7
	bcs.s	.l3			; key j - 1 above key i: on (short records)
	move.w	d0,(a2)			; record i to j's place
	swap	d0
	move.b	d0,2(a2)
.t9:	move.w	d7,2(a4)		; key i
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

	section	.data,data		; (the stop and KEYS adjacent: one section)
	dc.w	0			; the insertion's stop, before KEYS (no key below it)
KEYS:	ds.w	NMAX
