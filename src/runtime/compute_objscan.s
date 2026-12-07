; Native compute row (annotations/hle.csv kind compute, resume continue; Secret
; Weapons of the Luftwaffe's docs/native-compute.md contract, tools/compute_oracle.py),
; on the generated state-block equates. Owner decision 2026-12-03 (docs/design.md,
; "P8 hand natives"): the object scan of FLIGHT's per-object update +06344.
;
; rt_hle_object_scan: FLIGHT.OVL+06B1D (entry 0: j = 0) and +06B54 (entry 1: j =
; [BP-18h] + 1, after a proximity test that found no contact) to the endpoints
; +06B39 (d7 = 1: the scan done, j at or past the limit) and +06C44 (d7 = 2: a
; candidate; the proximity test's call and what follows stay generated).
;
; The scan, for object i ([BP-16h]): j ([BP-18h]) from the entry while below the
; limit [BP-10h], over the object records (DS:9810h + 54h j: the type byte, the
; class byte before it, the side byte at +2Fh, the target word at +2Ch, six
; position dwords from +2), each record's type to [BP-0Ch]; j skipped when its type
; is 0; when j is 1Ch or above, when j = i, its type is neither 19h nor 18h, or its
; target word is [BP-6]; then when j = [BP-6]; its class is 0Dh; j is the player's
; object [BE56] and [464] is set; or j is not the player's, its side is [BP-0Eh]
; and [BP-6] is not the player's. A j that passes: its six position dwords to
; [D56C], [D59C], [D5A4], [D010], [D1AE], [D3B8].
;
; Here: j in d7 and its record as a host pointer in a1 (the next record 54h bytes
; lower), the limit, i, [BP-6], [BP-0Eh] and [BE56] in registers, read once (no
; write of the scan meets them before its end: the declines); [BP-18h] and
; [BP-0Ch] written once at the endpoint. The registers as the original leaves
; them: AX j (+06B39) or the last position word (+06C44, DX its high word); after
; any pass BX = 54h times the last pass's j, CX = 54h, DX = 0 (the pass's MUL);
; with no pass (the entry's j at the limit) BX, CX and DX as they came. The status
; flags are dead at both endpoints (the CMP at +06B39, the SUB SP in +06D3C).
;
; Declined (d7 = 0) before any write: TF set; DS above 9000h or below CS + 1000h;
; SS other than DS; the limit above 4Ch (the records then end below B100h); BP
; below D5A8h + 18h (the frame's words [BP-18h, BP-4) above every variable the scan
; reads or writes, and above the records).
;
; ABI (docs/native-compute.md): d0-d3 AX CX DX BX, d4/d5 SP/BP xor 7FFFh,
; a4/a5 SI/DI, a1/a2/a3 ES/SS/DS bases, a6 TOP (guest byte L at TOP - L);
; d6.l = CS at entry, d7 the entry (0: +06B1D, 1: +06B54); d6, d7, a0 scratch.

	include	"equates.i"

	xdef	rt_hle_object_scan

OS_DONE		equ	1		; +06B39: the scan done
OS_FOUND	equ	2		; +06C44: a candidate
OS_REC		equ	$54		; a record's size
OS_LIMIT	equ	$4c		; the largest limit the original sets
OS_VARS_END	equ	$d5a8		; past [D3B8..D5A7], the highest variables

	section	.text,code

rt_hle_object_scan:
	tst.b	G_TF(a6)
	bne	os_no
	move.l	d7,a0			; the entry
	moveq	#0,d7
	move.w	G_DS(a6),d7
	cmp.w	#$9000,d7
	bhi	os_no
	cmp.w	G_SS(a6),d7
	bne	os_no
	sub.l	d6,d7
	cmp.l	#$1000,d7
	blt	os_no
	move.w	d5,d7
	eor.w	#$7fff,d7		; BP
	cmp.w	#OS_VARS_END+$18,d7
	bcs	os_no
	move.l	a0,d6			; the entry
	lea	(-1,a2,d5.w),a0		; the frame: the word at BP-k is (k,a0)
	cmp.w	#OS_LIMIT,($10,a0)
	bhi	os_no
	movem.l	d4/d5/a1/a4/a5,-(sp)
	moveq	#0,d7			; j: 0, or [BP-18h] + 1
	tst.l	d6
	beq.s	.j
	move.w	($18,a0),d7
	addq.w	#1,d7
.j:	move.w	($10,a0),d4		; the limit
	cmp.w	d4,d7
	bcc	os_none			; no pass
	move.w	($16,a0),a4		; i
	move.w	(6,a0),a5		; [BP-6]
	move.w	($0e,a0),d5		; [BP-0Eh]: the side
	move.w	($7ffe-$be56,a3),d6	; the player's object
	moveq	#OS_REC,d0
	mulu.w	d7,d0
	lea	($7fff-$9810,a3),a1
	suba.l	d0,a1			; j's type byte
	bra.s	.test
; a skipped j: the next record
.next:	addq.w	#1,d7
	lea	(-OS_REC,a1),a1
	cmp.w	d4,d7
	bcc	os_done
.test:	moveq	#0,d0
	move.b	(a1),d0			; the type
	beq.s	.next
	cmp.w	#$1c,d7
	bcs.s	.low
	cmp.w	a4,d7			; j = i
	beq.s	.next
	cmp.b	#$19,d0
	beq.s	.ship
	cmp.b	#$18,d0
	bne.s	.next
.ship:	cmp.w	(-$2d,a1),a5		; its target word = [BP-6]
	beq.s	.next
.low:	cmp.w	a5,d7			; j = [BP-6]
	beq.s	.next
	cmp.b	#$0d,(1,a1)		; class 0Dh
	beq.s	.next
	cmp.w	d6,d7
	bne.s	.other
	tst.b	($7fff-$464,a3)		; the player's, with [464] set
	bne.s	.next
	bra.s	os_found
.other:	moveq	#0,d1			; its side = [BP-0Eh], [BP-6] not the player's
	move.b	(-$2f,a1),d1
	cmp.w	d5,d1
	bne.s	os_found
	cmp.w	a5,d6
	beq.s	os_found
	bra.s	.next

; j passed: its position to the proximity test's variables; AX, DX the last word's
os_found:
	move.w	d0,($0c,a0)		; [BP-0Ch] = the type
	move.w	d7,($18,a0)		; [BP-18h] = j
	move.w	(-3,a1),($7ffe-$d56c,a3)
	move.w	(-5,a1),($7ffe-$d56e,a3)
	move.w	(-7,a1),($7ffe-$d59c,a3)
	move.w	(-9,a1),($7ffe-$d59e,a3)
	move.w	(-$b,a1),($7ffe-$d5a4,a3)
	move.w	(-$d,a1),($7ffe-$d5a6,a3)
	move.w	(-$f,a1),($7ffe-$d010,a3)
	move.w	(-$11,a1),($7ffe-$d012,a3)
	move.w	(-$13,a1),($7ffe-$d1ae,a3)
	move.w	(-$15,a1),($7ffe-$d1b0,a3)
	move.w	(-$17,a1),d0
	move.w	d0,($7ffe-$d3b8,a3)
	move.w	(-$19,a1),d2
	move.w	d2,($7ffe-$d3ba,a3)
	moveq	#OS_REC,d1
	move.w	d7,d3
	mulu.w	d1,d3			; BX = 54h j
	moveq	#OS_FOUND,d7
	movem.l	(sp)+,d4/d5/a1/a4/a5
	rts

; j at the limit after a pass: the last pass's record 54h bytes above
os_done:
	moveq	#0,d0
	move.b	(OS_REC,a1),d0
	move.w	d0,($0c,a0)		; [BP-0Ch] = the last pass's type
	moveq	#OS_REC,d1		; CX
	moveq	#0,d2			; DX
	move.w	d7,d3
	subq.w	#1,d3
	mulu.w	d1,d3			; BX = 54h (j - 1)
os_none:
	move.w	d7,d0			; AX = j
	move.w	d7,($18,a0)		; [BP-18h] = j
	moveq	#OS_DONE,d7
	movem.l	(sp)+,d4/d5/a1/a4/a5
	rts

os_no:	moveq	#0,d7
	rts
